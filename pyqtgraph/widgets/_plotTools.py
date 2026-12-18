"""
Plot tools shared by single-plot and multi-plot views
Copyright 2010  Luke Campagnola
Distributed under MIT/X11 license. See license.txt for more information.
"""

import math
from operator import index
import re
from time import monotonic

import numpy as np

from .. import functions as fn
from .._plotTheme import PLOT_THEMES, apply_plot_theme
from ..graphicsItems.InfiniteLine import InfiniteLine
from ..graphicsItems.PlotDataItem import PlotDataItem
from ..graphicsItems.StreamingPlotDataItem import StreamingPlotDataItem
from ..Qt import QtCore, QtGui, QtSvg, QtWidgets
from ..streaming import StreamingBuffer
from ._plotRegionStats import _CursorSamples, _PlotRegionStats, _curveCanMeasure


_TOOLBAR_ICON_PATHS = {
    'fit': 'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5m3 0 4-5 3 3 5-6',
    'pan_zoom': 'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5m4-9h10v10H7z',
    'crosshair': 'M12 3v6m0 6v6M3 12h6m6 0h6',
    'measure': 'M3 6v12m18-12v12M5 12h14M8 9l-3 3 3 3m8-6 3 3-3 3',
    'region': 'M5 4v16M19 4v16M5 4h14M5 20h14M9 9v6m3-8v10m3-8v6',
    'results': 'M5 3h14v18H5zM8 8h2m3 0h3m-8 4h2m3 0h3m-8 4h2m3 0h3',
    'curves': 'M3 17l5-7 4 4 8-9M3 21l5-3 4 2 8-7',
    'export': 'M12 15V3M8 7l4-4 4 4M4 13v7h16v-7',
    'light': 'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
    'dark': 'M20.5 15A8.5 8.5 0 1 1 9 3.5 7 7 0 0 0 20.5 15Z',
    'system': 'M3 4h18v13H3zM8 21h8m-4-4v4',
}
_DEFAULT_TOOLS = ('fit', 'pan_zoom', 'crosshair', 'measure', 'region', 'results', 'export', 'light', 'dark')
_SECONDS_PER_UNIT = {'s': 1, 'ms': 1e-3, 'µs': 1e-6, 'us': 1e-6, 'ns': 1e-9}
_SAMPLE_RATE_WINDOW = 1025
# Active while focus is in the plot view that shows the action on its main toolbar.
_TOOL_SHORTCUTS = {
    'fit': 'F', 'pan_zoom': 'Z', 'crosshair': 'C', 'measure': 'M', 'region': 'R', 'results': 'T',
}


class _ToolbarIcon(QtGui.QIconEngine):
    def __init__(self, name, color, disabled_color):
        super().__init__()
        self._args = name, color, disabled_color
        path = _TOOLBAR_ICON_PATHS[name]
        self._renderers = [QtSvg.QSvgRenderer(QtCore.QByteArray(
            (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
             f'<path d="{path}" fill="none" stroke="{stroke.name()}" stroke-width="1.75" '
             'stroke-linecap="round" stroke-linejoin="round"/></svg>').encode()
        )) for stroke in (color, disabled_color)]

    def clone(self):
        return _ToolbarIcon(*self._args)

    def paint(self, painter, rect, mode, state):
        renderer = self._renderers[mode == QtGui.QIcon.Mode.Disabled]
        renderer.render(painter, QtCore.QRectF(rect))

    def pixmap(self, size, mode, state):
        pixmap = QtGui.QPixmap(size)
        pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        return pixmap


class _CrosshairReadout(QtWidgets.QWidgetAction):
    def __init__(self, parent):
        super().__init__(parent)
        self._text = ''
        self._lastText = ''

    def createWidget(self, parent):
        overflow = isinstance(parent, QtWidgets.QMenu)
        label = QtWidgets.QLabel(self._lastText if overflow else self._text, parent)
        label.setContentsMargins(6, 0, 6, 0)
        label.setAccessibleName(self.tr('Last crosshair coordinates' if overflow else 'Crosshair coordinates'))
        return label

    def setText(self, text, *, reset=False):
        if text != self._text or reset:
            self._text = text
            if text or reset:
                self._lastText = text
            for label in self.createdWidgets():
                label.setText(self._lastText if isinstance(label.parentWidget(), QtWidgets.QMenu) else text)


class _SampleRateReadout(QtWidgets.QWidgetAction):
    def createWidget(self, parent):
        label = QtWidgets.QLabel(self.text(), parent)
        label.setContentsMargins(6, 0, 6, 0)
        label.setToolTip(self.toolTip())
        return label

    def setRate(self, rate, *, incoming=False, tooltip=None):
        value = fn.siFormat(rate, suffix='S/s') if rate is not None else '—'
        template = self.tr('Incoming: {rate}') if incoming else self.tr('Sample rate: {rate}')
        if tooltip is None:
            tooltip = (self.tr('Samples received per second from the selected source') if incoming
                       else self.tr('Configured sample rate'))
        text = template.format(rate=value)
        if self.text() != text or self.toolTip() != tooltip:
            self.setText(text)
            self.setToolTip(tooltip)
            for label in self.createdWidgets():
                label.setText(text)
                label.setToolTip(tooltip)


_CURSOR_NUMBER = re.compile(r'([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([' + fn.SI_PREFIXES_INPUT + r']?)')


def parseCursorValue(text, units=''):
    """Parse a cursor X position such as ``'2.5'``, ``'2,5'`` or ``'250 ms'``.

    A unit, when typed, must match `units`, and an SI prefix requires it.
    Return a finite float, or None for invalid text.
    """
    text = text.strip()
    if ',' in text and '.' not in text:
        text = text.replace(',', '.')  # decimal comma, as in many locales
    has_units = bool(units) and text.endswith(units)
    if has_units:
        text = text[:-len(units)].rstrip()
    match = _CURSOR_NUMBER.fullmatch(text)
    if match is None or (match.group(2).strip() and not has_units):
        return None
    value = fn.siApply(float(match.group(1)), match.group(2).strip())
    return value if math.isfinite(value) else None


def formatCursorValue(value, units=''):
    if not math.isfinite(value):
        return str(value)
    if not units:
        return f'{value:.12g}'
    scale, prefix = fn.siScale(value)
    if prefix.startswith('e'):  # beyond the SI prefixes
        return f'{value:.12g} {units}'
    return f'{value * scale:.12g} {prefix}{units}'


class _CursorInputs(QtWidgets.QWidgetAction):
    """Line edits for the X positions of cursors A and B in data units."""

    def __init__(self, tools):
        super().__init__(tools)
        self._tools = tools

    def createWidget(self, parent):
        widget = QtWidgets.QWidget(parent)
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(4)
        for cursor, name in enumerate('AB'):
            label = QtWidgets.QLabel(name, widget)
            edit = QtWidgets.QLineEdit(widget)
            label.setBuddy(edit)
            edit.cursorIndex = cursor
            edit.setMinimumWidth(edit.fontMetrics().horizontalAdvance('-0.000000000000 ms') + 12)
            edit.setAccessibleName(self.tr('Cursor {name} X position').format(name=name))
            edit.setToolTip(self.tr('X position of cursor {name} in data units, '
                                    'for example 2.5 or 250 ms. Press Enter to apply.').format(name=name))
            edit.editingFinished.connect(self._tools._applyCursorInput)
            layout.addWidget(label)
            layout.addWidget(edit)
        self._tools._syncCursorInputs()
        return widget

    def lineEdits(self):
        return [edit for widget in self.createdWidgets() for edit in widget.findChildren(QtWidgets.QLineEdit)]


def toolbarTools(toolbar):
    tools = frozenset(_DEFAULT_TOOLS if toolbar is True else (toolbar or ()))
    unknown = tools - _TOOLBAR_ICON_PATHS.keys() - {'sample_rate'}
    if unknown:
        raise ValueError(f'Unknown plot toolbar actions: {sorted(unknown)!r}')
    return tools


def makePlotToolbar(parent):
    toolbar = QtWidgets.QToolBar(parent)
    toolbar.setIconSize(QtCore.QSize(20, 20))
    toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
    return toolbar


class _PlotTools(QtCore.QObject):
    """Own actions, cursor state and statistics for one PlotItem."""

    def __init__(self, plot, host, tools, *, themeOnHost=False):
        super().__init__(host)
        self.plotItem = plot
        self._themeOnHost = themeOnHost
        self._toolbars = {}
        self._toolActions = {}
        self._crosshairLines = ()
        self._crosshairInside = False
        self._measurementLines = []
        self._snapCurve = None
        self._watchedCurves = set()
        self._cursorSamples = {}
        self._placingMeasurement = False
        self._regionDirty = False
        self._measurementTimer = None
        self._sampleRateTimer = None
        self._sampleRateReadout = None
        self._sampleRateSource = None
        self._sampleRatePrevious = None
        self._sampleRateLocal = False
        self._plotTheme = None
        self._iconColors = None
        self._localToolbar = None

        self._addTool('fit', self.tr('Fit to data'), self._fitToData,
                      description=self.tr('Show all data, including samples outside the view'))
        view = plot.getViewBox()
        if 'pan_zoom' in tools:
            self._addTool('pan_zoom', self.tr('Rectangle zoom'), self._setPanZoom, toggle=True,
                          description=self.tr('Drag a rectangle to zoom; turn off to pan'))
            view.sigStateChanged.connect(self._syncPanZoomButton)
            self._syncPanZoomButton(view)
        self._addTool('crosshair', self.tr('Crosshair'), self._setCrosshairEnabled, toggle=True,
                      description=self.tr('Show the coordinates under the mouse pointer'))
        self._measurementAction = self._addTool(
            'measure', self.tr('Measure A/B'), self._setMeasurementEnabled, toggle=True,
            description=self.tr('Movable cursors with differences between A and B'))
        self._plotResults = _PlotRegionStats(plot, host)
        view.geometryChanged.connect(self._plotResults.place)
        self._regionStatsAction = self._addTool(
            'region', self.tr('X statistics'), self._plotResults.setSelectionEnabled, toggle=True,
            description=self.tr('Statistics of the original samples in a draggable X interval'))
        self._regionStatsAction.toggled.connect(self._updateResultsAvailability)
        self._regionStatsAction.toggled.connect(self._plotResults.refreshRegion)
        self._resultsAction = self._addTool('results', self.tr('Results'), self._showResults, toggle=True,
                                            description=self.tr('Show or hide the measurement results'))
        self._resultsAction.setEnabled(False)
        if 'curves' in tools:
            action = self._addTool('curves', self.tr('Measurement curves'), None)
            self._curveMenu = QtWidgets.QMenu(host)
            self._curveMenu.aboutToShow.connect(self._populateCurveMenu)
            action.setMenu(self._curveMenu)
        self._addTool('export', self.tr('Export...'), self._exportPlot)
        self._crosshairReadout = _CrosshairReadout(self)
        self._cursorInputs = _CursorInputs(self)
        self._cursorInputs.setVisible(False)
        self._cursorInputSource = None
        if 'sample_rate' in tools:
            self._sampleRateReadout = _SampleRateReadout(self)
            self._sampleRateReadout.setRate(None)
        for name, label in (('light', self.tr('Light theme')), ('dark', self.tr('Dark theme')),
                            ('system', self.tr('System theme'))):
            if name != 'system' or name in tools:
                action = self._addTool(name, label, None, toggle=True)
                action.triggered.connect(lambda checked=False, name=name: self._selectTheme(name))
        for name, action in self._toolActions.items():
            action.setVisible(name in tools)

        plot._sigMeasurementCurvesChanged.connect(self._curveListChanged)
        for toggle in self._measurementModeControls():
            toggle.toggled.connect(self._queueMeasurements)
        plot.ctrl.logXCheck.toggled.connect(self._logXToggled)
        plot.ctrl.logYCheck.toggled.connect(self._logYToggled)

    def _addTool(self, name, label, slot, *, toggle=False, description=None):
        action = QtGui.QAction(label, self)
        self._toolActions[name] = action
        action.setCheckable(toggle)
        if slot is not None:
            (action.toggled if toggle else action.triggered).connect(slot)
        tooltip = label
        if name in _TOOL_SHORTCUTS:
            action.setShortcut(QtGui.QKeySequence(_TOOL_SHORTCUTS[name]))
            action.setShortcutContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
            tooltip = f'{label} ({action.shortcut().toString(QtGui.QKeySequence.SequenceFormat.NativeText)})'
        if description:
            tooltip = f'{tooltip}\n{description}'
        action.setToolTip(tooltip)
        return action


    def attachToolbar(self, toolbar, tools):
        extras = []
        groups = (
            ('fit', 'pan_zoom'), ('crosshair', 'measure', 'region', 'results', 'curves'), ('export',),
        )
        for group in (tuple(name for name in group if name in tools) for group in groups):
            if not group:
                continue
            if toolbar.actions():
                extras.append(toolbar.addSeparator())
            for name in group:
                self._installAction(toolbar, name)
        if 'crosshair' in tools:
            toolbar.addAction(self._crosshairReadout)
        spacer = QtWidgets.QWidget(toolbar)
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        extras.append(toolbar.addWidget(spacer))
        if 'sample_rate' in tools:
            toolbar.addAction(self._sampleRateReadout)
        themes = ('light', 'dark', 'system')
        if tools.intersection(themes) and tools.difference(themes):
            extras.append(toolbar.addSeparator())
        for name in themes:
            if name in tools:
                self._installAction(toolbar, name)
        if 'measure' in tools:
            # Added after the other actions, next to Measure A/B, so the readout keeps the first label.
            actions = toolbar.actions()
            toolbar.insertAction(actions[actions.index(self._toolActions['measure']) + 1], self._cursorInputs)
        self._toolbars[toolbar] = extras
        if toolbar is not self._localToolbar:
            # Keyboard shortcuts follow the plot that owns the view's main toolbar.
            host = self.parent()
            host.addActions([self._toolActions[name] for name in _TOOL_SHORTCUTS if name in tools])
        self._styleToolbar(toolbar)
        toolbar.show()

    def _installAction(self, toolbar, name):
        action = self._toolActions[name]
        toolbar.addAction(action)
        button = toolbar.widgetForAction(action)
        button.setAccessibleName(action.text())
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        button.setProperty('plotControl', True)
        if name == 'curves':
            button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)

    def detachToolbar(self, toolbar):
        extras = self._toolbars.pop(toolbar)
        toolbar.hide()
        if 'curves' in self._toolActions:
            self._curveMenu.hide()
        for action in toolbar.actions():
            toolbar.removeAction(action)
        if toolbar is not self._localToolbar and all(other is self._localToolbar for other in self._toolbars):
            host = self.parent()
            for name in _TOOL_SHORTCUTS.keys() & self._toolActions.keys():
                host.removeAction(self._toolActions[name])
        for action in extras:
            action.deleteLater()

    def _selectTheme(self, name):
        target = self.parent() if self._themeOnHost else self.plotItem
        target.setTheme(name)

    @QtCore.Slot(bool)
    def _setPanZoom(self, enabled):
        view = self.plotItem.getViewBox()
        view.setMouseMode(view.RectMode if enabled else view.PanMode)

    def setAppearance(self, theme, name):
        changed = self._plotTheme is not theme
        self._plotTheme = theme
        for key, palette in PLOT_THEMES.items():
            self._toolActions[key].setChecked(theme is palette and (
                name != 'system' or 'system' not in self._toolActions))
        if 'system' in self._toolActions:
            self._toolActions['system'].setChecked(name == 'system')
        if changed:
            if 'curves' in self._toolActions:
                apply_plot_theme(self._curveMenu, theme)
            apply_plot_theme(self._plotResults, theme)
            self._plotResults.setTheme(theme)
            self._styleCursorLines()
            for toolbar in self._toolbars:
                self._styleToolbar(toolbar)
            self.updateLocalToolbarHeight()

    def _styleToolbar(self, toolbar):
        theme = self._plotTheme
        apply_plot_theme(toolbar, theme)
        palette = toolbar.palette()
        role = QtGui.QPalette.ColorRole.ButtonText
        color = fn.mkColor(theme['foreground']) if theme else palette.color(role)
        disabled = (fn.mkColor(theme['axis']) if theme else
                    palette.color(QtGui.QPalette.ColorGroup.Disabled, role))
        try:
            QtSvg.QSvgRenderer
        except ImportError:
            toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextOnly)
        else:
            if self._iconColors != (color, disabled):
                self._iconColors = (color, disabled)
                for name, action in self._toolActions.items():
                    action.setIcon(QtGui.QIcon(_ToolbarIcon(name, color, disabled)))

    def createLocalToolbar(self, tools):
        plot = self.plotItem
        self._localToolbar = makePlotToolbar(self.parent())
        self._toolbarSlot = QtWidgets.QGraphicsWidget(plot)
        grid = plot.layout_
        grid.addItem(self._toolbarSlot, grid.rowCount(), 0, 1, grid.columnCount())
        self._toolbarSlot.geometryChanged.connect(self.placeLocalToolbar)
        plot.geometryChanged.connect(self.placeLocalToolbar)
        self.attachToolbar(self._localToolbar, tools)
        self.updateLocalToolbarHeight()
        self.syncVisibility()

    def updateLocalToolbarHeight(self):
        if self._localToolbar is not None:
            height = max(36, self._localToolbar.sizeHint().height())
            self._toolbarSlot.setMinimumHeight(height)
            self._toolbarSlot.setMaximumHeight(height)

    @QtCore.Slot()
    def placeLocalToolbar(self):
        if self._localToolbar is not None:
            host = self.parent()
            rect = host.mapFromScene(self._toolbarSlot.sceneBoundingRect()).boundingRect()
            self._localToolbar.setGeometry(rect.translated(host.viewport().pos()))

    @QtCore.Slot(object, object)
    def _plotRangeChanged(self, view, ranges):
        if self._crosshairInside:
            self._updateCrosshair()

    def syncVisibility(self):
        visible = self.plotItem.isVisible()
        if self._localToolbar is not None:
            self._localToolbar.setVisible(visible)
            self.placeLocalToolbar()
        if not visible and self._crosshairInside:
            self._hideCrosshair()
        self._showResults(visible and self._resultsAction.isChecked())

    def stopSampleRate(self):
        if self._sampleRateTimer is not None:
            self._sampleRateTimer.stop()
        if not self._themeOnHost and self._sampleRateSource is not None:
            self.parent()._setSampleRatePolling(self, False)
        self._sampleRateSource = None
        self._sampleRatePrevious = None
        self._sampleRateLocal = False

    def dispose(self):
        self.stopSampleRate()
        for action in (self._resultsAction, self._regionStatsAction, self._measurementAction,
                       self._toolActions['crosshair']):
            action.setChecked(False)
        if self._measurementTimer is not None:
            self._measurementTimer.stop()
        plot = self.plotItem
        plot._sigMeasurementCurvesChanged.disconnect(self._curveListChanged)
        view = plot.getViewBox()
        view.geometryChanged.disconnect(self._plotResults.place)
        if 'pan_zoom' in self._toolActions:
            view.sigStateChanged.disconnect(self._syncPanZoomButton)
        for toggle in self._measurementModeControls():
            toggle.toggled.disconnect(self._queueMeasurements)
        plot.ctrl.logXCheck.toggled.disconnect(self._logXToggled)
        plot.ctrl.logYCheck.toggled.disconnect(self._logYToggled)
        self._snapCurve = None
        self._plotResults.curves = None
        self._cursorSamples.clear()
        if 'curves' in self._toolActions:
            self._curveMenu.clear()
            self._curveMenu.deleteLater()
        for toolbar in tuple(self._toolbars):
            self.detachToolbar(toolbar)
        if self._localToolbar is not None:
            self._toolbarSlot.geometryChanged.disconnect(self.placeLocalToolbar)
            plot.geometryChanged.disconnect(self.placeLocalToolbar)
            plot.layout_.removeItem(self._toolbarSlot)
            plot.scene().removeItem(self._toolbarSlot)
            self._toolbarSlot.deleteLater()
            self._localToolbar.deleteLater()
            self._localToolbar = None
        if not self._themeOnHost:
            plot.sigRangeChanged.disconnect(self._plotRangeChanged)
        self._plotResults.deleteLater()
        self.plotItem = None

    def setSampleRate(self, rate):
        """Show a configured sample rate in samples per second on the toolbar."""
        if rate is not None and (not math.isfinite(rate) or rate <= 0):
            raise ValueError('sample rate must be finite and positive')
        self.setSampleRateSource(None)
        self._sampleRateReadout.setRate(rate)

    def setSampleRateSource(self, source, *, secondsPerUnit=None):
        """Measure timestamp spacing or incoming throughput about once per second.

        Pass a PlotDataItem with original X timestamps and specify the number
        of seconds per X unit. Alternatively, pass a StreamingBuffer or a fast
        cumulative-count callable to measure incoming throughput. Enable
        ``'sample_rate'`` in the toolbar and call this on the GUI thread.
        Pass ``None`` to clear the source.
        """
        if QtCore.QThread.currentThread() != self.thread():
            raise RuntimeError('setSampleRateSource must be called on the GUI thread')
        if self._sampleRateReadout is None or self.plotItem is None:
            raise RuntimeError('an open plot with the sample_rate toolbar control is required')
        timestamps = isinstance(source, PlotDataItem)
        if timestamps:
            if secondsPerUnit is None or not math.isfinite(secondsPerUnit) or secondsPerUnit <= 0:
                raise ValueError('timestamp sources require a positive secondsPerUnit')
        elif secondsPerUnit is not None:
            raise ValueError('secondsPerUnit requires a plot data item with X timestamps')
        elif source is not None and not isinstance(source, StreamingBuffer) and not callable(source):
            raise TypeError('sample rate source must be a PlotDataItem, StreamingBuffer, callable or None')
        self.stopSampleRate()
        self._sampleRateSource = source
        self._sampleRateLocal = timestamps and source in self.plotItem.dataItems
        self._sampleRateSecondsPerUnit = secondsPerUnit
        self._sampleRatePrevious = None
        if source is not None:
            self._updateSampleRate()
            if self._sampleRateSource is source:
                if self._themeOnHost:
                    if self._sampleRateTimer is None:
                        self._sampleRateTimer = QtCore.QTimer(self)
                        self._sampleRateTimer.setInterval(1000)
                        self._sampleRateTimer.timeout.connect(self._updateSampleRate)
                    self._sampleRateTimer.start()
                else:
                    self.parent()._setSampleRatePolling(self, True)
        else:
            self._sampleRateReadout.setRate(None)

    @QtCore.Slot()
    def _updateSampleRate(self):
        source = self._sampleRateSource
        if isinstance(source, PlotDataItem):
            self._updateTimestampRate(source)
            return
        try:
            if isinstance(source, StreamingBuffer):
                state = source.state()
                count = state.retained + state.expired
            else:
                count = index(source())
        except Exception:
            if self._sampleRateSource is source:
                self._sampleRatePrevious = None
                self._sampleRateReadout.setRate(None, incoming=True)
            return
        if self._sampleRateSource is not source:
            return
        now = monotonic()
        previous = self._sampleRatePrevious
        self._sampleRatePrevious = (now, count)
        rate = None
        if previous is not None:
            elapsed = now - previous[0]
            received = count - previous[1]
            if elapsed > 0 and received >= 0:
                rate = received / elapsed
        self._sampleRateReadout.setRate(rate, incoming=True)

    def _updateTimestampRate(self, curve):
        if isinstance(curve, StreamingPlotDataItem):
            x, _ = curve.buffer.snapshot(limit=_SAMPLE_RATE_WINDOW)
        else:
            x, _ = curve.getOriginalDataset()
            if x is not None:
                x = x[-_SAMPLE_RATE_WINDOW:]
        readout = self._sampleRateReadout
        if x is None or len(x) < 2:
            readout.setRate(None, tooltip=self.tr('At least two X timestamps are needed'))
            return
        if x.dtype.kind not in 'iuf' or not np.isfinite(x).all() or not (x[1:] > x[:-1]).all():
            readout.setRate(None, tooltip=self.tr('X timestamps must be finite and strictly increasing'))
            return
        with np.errstate(over='ignore', under='ignore', invalid='ignore'):
            timestamps = x.astype(float, copy=False) if x.dtype.kind == 'f' else x
            intervals = np.diff(timestamps).astype(float, copy=False) * self._sampleRateSecondsPerUnit
            typical = float(np.median(intervals))
        shortest, longest = float(intervals.min()), float(intervals.max())
        rate = 1 / typical if typical > 0 else 0
        if shortest <= 0 or not math.isfinite(longest) or rate <= 0 or not math.isfinite(rate):
            readout.setRate(None, tooltip=self.tr('X timestamp intervals are out of range'))
            return
        scale, prefix = fn.siScale(longest)
        tooltip = self.tr('Sample intervals {first} – {last} ({count} recent intervals)').format(
            first=f'{shortest * scale:.4g} {prefix}s', last=f'{longest * scale:.4g} {prefix}s',
            count=len(intervals),
        )
        readout.setRate(rate, tooltip=tooltip)

    @QtCore.Slot(bool)
    def _logXToggled(self, enabled):
        region = self._plotResults._region
        self._remapLogAxis(0, enabled, self._measurementLines[::2], region)
        self._syncCursorInputs()

    @QtCore.Slot(bool)
    def _logYToggled(self, enabled):
        self._remapLogAxis(1, enabled, self._measurementLines[1::2], None)

    def _remapLogAxis(self, axis, enabled, lines, region):
        """Keep cursors and the X interval on the same data values when log mode changes."""
        def remap(value):
            try:
                value = math.log10(value) if enabled else 10.0 ** value
            except (ValueError, OverflowError):
                return None
            return value if math.isfinite(value) else None

        values = [remap(line.value()) for line in lines]
        bounds = None if region is None else [remap(value) for value in region.getRegion()]
        if None in values or (bounds is not None and None in bounds):
            # Positions without a counterpart on the new scale move inside the data bounds.
            lower, upper = self.plotItem.getViewBox().childrenBounds()[axis] or (None, None)
            if lower is None or upper is None:
                return
            span = upper - lower
            values = [lower + span * (index + 1) / 3 if value is None else value
                      for index, value in enumerate(values)]
            if bounds is not None and None in bounds:
                bounds = (lower + span / 4, upper - span / 4)
        for line, value in zip(lines, values):
            line.setValue(value)
        if bounds is not None:
            region.setRegion(bounds)

    def _measurementModeControls(self):
        controls = self.plotItem.ctrl
        return (controls.logXCheck, controls.logYCheck, controls.fftCheck, controls.subtractMeanCheck,
                controls.derivativeCheck, controls.phasemapCheck)

    def _measurementCurves(self):
        return [curve for curve in self.plotItem.listDataItems() if isinstance(curve, PlotDataItem)]

    def setMeasurementCurves(self, curves=None):
        """Set the curves used for sample-based A/B readings and region statistics.

        Pass an iterable of this plot's PlotDataItems. With None (the default),
        region statistics include all visible curves and A/B reports coordinates.
        Requires the optional toolbar.
        """
        if QtCore.QThread.currentThread() != self.thread():
            raise RuntimeError('setMeasurementCurves must be called on the GUI thread')
        if self.plotItem is None:
            raise RuntimeError('Measurement curve selection requires a plot toolbar')
        selection = None if curves is None else tuple(dict.fromkeys(curves))
        if selection is not None and set(selection) - set(self._measurementCurves()):
            raise ValueError('Measurement curves must be PlotDataItems in this plot')
        self._plotResults.curves = selection
        self._watchMeasurementCurves()
        self._refreshMeasurements()

    def setCursorSnapCurve(self, curve=None):
        """Snap the crosshair and A/B cursors to a curve, or restore free mode with None."""
        if QtCore.QThread.currentThread() != self.thread():
            raise RuntimeError('setCursorSnapCurve must be called on the GUI thread')
        if self.plotItem is None:
            raise RuntimeError('Cursor snapping requires a plot toolbar')
        if curve is not None and curve not in self._measurementCurves():
            raise ValueError('The snap curve must be a PlotDataItem in this plot')
        self._snapCurve = curve
        self._watchMeasurementCurves()
        self._refreshMeasurements(refreshRegion=False)

    @QtCore.Slot()
    def _populateCurveMenu(self):
        menu = self._curveMenu
        menu.clear()
        snap = menu.addMenu(self.tr('Snap cursors to'))
        measure = menu.addMenu(self.tr('Measure curves'))
        free = snap.addAction(self.tr('Free coordinates'), lambda: self.setCursorSnapCurve())
        free.setCheckable(True)
        free.setChecked(self._snapCurve is None)
        measure.addAction(self.tr('Restore default selection'), lambda: self.setMeasurementCurves())
        selection = self._plotResults.curves or ()
        for index, curve in enumerate(self._measurementCurves(), 1):
            name = curve.name() or self.tr('Curve {index}').format(index=index)
            action = snap.addAction(name, lambda checked=False, curve=curve: self.setCursorSnapCurve(curve))
            action.setCheckable(True)
            action.setChecked(curve is self._snapCurve)
            action = measure.addAction(name, lambda checked=False, curve=curve: self._toggleMeasurementCurve(curve))
            action.setCheckable(True)
            action.setChecked(curve in selection)

    def _toggleMeasurementCurve(self, curve):
        selection = list(self._plotResults.curves or ())
        if curve in selection:
            selection.remove(curve)
        else:
            selection.append(curve)
        self.setMeasurementCurves(selection)

    @QtCore.Slot()
    def _curveListChanged(self):
        current = set(self._measurementCurves())
        if self._sampleRateLocal and self._sampleRateSource not in current:
            self.setSampleRateSource(None)
        if self._snapCurve not in current:
            self._snapCurve = None
        if self._plotResults.curves is not None:
            self._plotResults.curves = tuple(curve for curve in self._plotResults.curves if curve in current)
        if 'curves' in self._toolActions:
            if self._curveMenu.isVisible():
                self._populateCurveMenu()
            else:
                self._curveMenu.clear()
        self._watchMeasurementCurves()
        self._queueMeasurements()

    @QtCore.Slot()
    def _watchMeasurementCurves(self):
        curves = set()
        if self._snapCurve is not None and (self._crosshairLines or self._measurementLines):
            curves.add(self._snapCurve)
        if self._resultsAction.isChecked():
            selected = self._plotResults.curves
            if self._regionStatsAction.isChecked():
                curves.update(self._measurementCurves() if selected is None else selected)
            elif self._measurementLines and selected is not None:
                curves.update(selected)
        for curve in self._watchedCurves - curves:
            curve.sigPlotChanged.disconnect(self._queueMeasurements)
            curve._sigOriginalDataCleared.disconnect(self._queueMeasurements)
            curve.visibleChanged.disconnect(self._queueMeasurements)
            self._cursorSamples.pop(curve, None)
        for curve in curves - self._watchedCurves:
            curve.sigPlotChanged.connect(self._queueMeasurements)
            curve._sigOriginalDataCleared.connect(self._queueMeasurements)
            curve.visibleChanged.connect(self._queueMeasurements)
        self._watchedCurves = curves

    @QtCore.Slot()
    def _queueMeasurements(self):
        if self._watchedCurves or self._resultsAction.isChecked() or self._measurementLines or self._crosshairInside:
            sender = self.sender()
            selected = self._plotResults.curves
            if self._regionStatsAction.isChecked() and (
                selected is None or not isinstance(sender, PlotDataItem) or sender in selected
            ):
                self._regionDirty = True
            if self._measurementTimer is None:
                self._measurementTimer = QtCore.QTimer(self)
                self._measurementTimer.setSingleShot(True)
                self._measurementTimer.timeout.connect(self._flushMeasurements)
            self._measurementTimer.start(0)

    @QtCore.Slot()
    def _flushMeasurements(self):
        dirty = self._regionDirty
        self._regionDirty = False
        self._refreshMeasurements(refreshRegion=dirty)

    def _refreshMeasurements(self, *, refreshRegion=True):
        if self._measurementLines:
            self._updateMeasurementReadout()
        if self._crosshairInside:
            self._updateCrosshair()
        if refreshRegion:
            self._plotResults.refreshRegion()

    def _samplesFor(self, curve):
        if not curve.isVisible() or not _curveCanMeasure(curve, self.plotItem.getViewBox()):
            return None
        options = (*curve.opts['logMode'], curve.opts['stepMode'])
        samples = self._cursorSamples.get(curve)
        generation = None
        if isinstance(curve, StreamingPlotDataItem):
            # Each streaming snapshot is a new copy, so compare buffer generations instead.
            generation = curve.buffer.state().generation
            if samples is not None and samples.generation == generation and samples.options == options:
                return samples
        x, y = curve.getOriginalDataset()
        if samples is None or samples.originalX is not x or samples.originalY is not y or samples.options != options:
            self._cursorSamples[curve] = samples = _CursorSamples(x, y, options)
            samples.generation = generation
        return samples

    @QtCore.Slot(object)
    def _syncPanZoomButton(self, view):
        action = self._toolActions['pan_zoom']
        with QtCore.QSignalBlocker(action):
            action.setChecked(view.state['mouseMode'] == view.RectMode)

    @QtCore.Slot(bool)
    def _showResults(self, enabled):
        enabled = enabled and self.plotItem.isVisible()
        self._watchMeasurementCurves()
        if enabled and self._measurementLines:
            self._updateMeasurementReadout()
        self._plotResults.setVisible(enabled)
        if enabled:
            self._plotResults.refreshRegion()
            self._plotResults.place()
            self._plotResults.raise_()

    @QtCore.Slot()
    def _updateResultsAvailability(self):
        enabled = self._measurementAction.isChecked() or self._regionStatsAction.isChecked()
        self._resultsAction.setEnabled(enabled)
        if not enabled:
            self._resultsAction.setChecked(False)
        self._watchMeasurementCurves()

    @QtCore.Slot()
    def _fitToData(self):
        # Regular curves calculate bounds from their displayed data.
        unclipped = []
        try:
            for item in self.plotItem.listDataItems():
                if (isinstance(item, PlotDataItem) and not isinstance(item, StreamingPlotDataItem)
                        and item.isVisible() and item.opts['clipToView']):
                    unclipped.append(item)
                    item.setClipToView(False)
            self.plotItem.autoRange()
        finally:
            for item in unclipped:
                item.setClipToView(True)

    @QtCore.Slot()
    def _exportPlot(self):
        self.plotItem.scene().showExportDialog(self.plotItem)

    @QtCore.Slot(bool)
    def _setMeasurementEnabled(self, enabled):
        if enabled == bool(self._measurementLines):
            return
        view = self.plotItem.getViewBox()
        if enabled:
            ranges = view.viewRange()
            for label, fraction in (('A', 1 / 3), ('B', 2 / 3)):
                for angle, (lower, upper) in zip((90, 0), ranges):
                    line = InfiniteLine(
                        pos=lower + fraction * (upper - lower),
                        angle=angle, movable=True, label=label, labelOpts={'position': 0.92},
                    )
                    line.setZValue(10)
                    view.addItem(line, ignoreBounds=True)
                    self._measurementLines.append(line)
                    line.sigPositionChanged.connect(self._updateMeasurementReadout)
            for line in self._measurementLines[::2]:
                line.sigPositionChanged.connect(self._syncCursorInputs)
            self._styleCursorLines()
            self._updateMeasurementReadout()
            self._syncCursorInputs()
        else:
            for line in self._measurementLines:
                line.sigPositionChanged.disconnect(self._updateMeasurementReadout)
                view.removeItem(line)
            for line in self._measurementLines[::2]:
                line.sigPositionChanged.disconnect(self._syncCursorInputs)
            self._measurementLines.clear()
            self._plotResults.setCursorText('')
        self._cursorInputs.setVisible(enabled)
        self._updateResultsAvailability()

    def _styleCursorLines(self):
        theme = self._plotTheme
        axis = self.plotItem.getAxis('bottom')
        for line in self._crosshairLines:
            line.setPen(theme['axis'] if theme else axis.pen())
        for index, line in enumerate(self._measurementLines):
            if theme:
                color = theme['cursor_a' if index < 2 else 'cursor_b']
                style = QtCore.Qt.PenStyle.DashLine
                label_color = color
            else:
                color = axis.pen().color()
                style = QtCore.Qt.PenStyle.SolidLine if index < 2 else QtCore.Qt.PenStyle.DashLine
                label_color = axis.textPen().color()
            line.setPen(color, style=style)
            line.setHoverPen(color, width=3, style=style)
            line.label.setColor(label_color)
            line.label.fill = fn.mkBrush(theme['background'] if theme else None)
            line.label.update()

    @QtCore.Slot()
    def _updateMeasurementReadout(self):
        if self._placingMeasurement:
            return
        snap_available = True
        if self._snapCurve is not None:
            samples = self._samplesFor(self._snapCurve)
            snap_available = samples is not None
            self._placingMeasurement = True
            try:
                for vertical, horizontal in zip(self._measurementLines[::2], self._measurementLines[1::2]):
                    point = samples.nearest(vertical.value()) if samples is not None else None
                    if horizontal.movable:
                        horizontal.setMovable(False)
                    horizontal.setVisible(point is not None)
                    if point is None:
                        snap_available = False
                    else:
                        vertical.setValue(point[0])
                        horizontal.setValue(point[1])
            finally:
                self._placingMeasurement = False
        elif not self._measurementLines[1].movable:
            for horizontal in self._measurementLines[1::2]:
                horizontal.setMovable(True)
                horizontal.show()
        if not self._resultsAction.isChecked():
            return
        if not snap_available:
            self._plotResults.setCursorText(self.tr('Snap sample unavailable'))
            return
        ax, ay, bx, by = (line.value() for line in self._measurementLines)
        dx, dy = bx - ax, by - ay
        x_axis, y_axis = (self.plotItem.getAxis(side) for side in ('bottom', 'left'))
        x_unit = x_axis.labelUnits if not x_axis.logMode else ''
        y_unit = y_axis.labelUnits if not y_axis.logMode else ''
        log = x_axis.logMode or y_axis.logMode
        title = self.tr('Cursor measurements (log view)' if log else 'Cursor measurements')

        rows = [
            ('A X', ax, x_unit), ('A Y', ay, y_unit),
            ('B X', bx, x_unit), ('B Y', by, y_unit),
            ('ΔX', dx, x_unit), ('ΔY', dy, y_unit),
        ]
        if dx:
            slope_unit = f'{y_unit or "1"}/{x_unit}' if x_unit else y_unit
            if not log:
                rows.append((self.tr('Slope'), dy / dx, slope_unit))
            period = abs(dx) * _SECONDS_PER_UNIT.get(x_unit, 0)
            if period and math.isfinite(period):
                rows.append((self.tr('Reciprocal interval'), 1 / period, 'Hz'))
        width = max(len(label) for label, _, _ in rows)
        values = [f'{label:<{width}} : {value:>10.6g} {unit}'.rstrip() for label, value, unit in rows]
        sections = ['\n'.join([title, *values])]
        selected = self._plotResults.curves
        if selected:
            for index, curve in enumerate(self._measurementCurves(), 1):
                if curve not in selected or not curve.isVisible():
                    continue
                name = curve.name() or self.tr('Curve {index}').format(index=index)
                if y_axis.logMode:
                    # Curve rows interpolate original data values, not log10 view coordinates.
                    name = self.tr('{name} (data values)').format(name=name)
                samples = self._samplesFor(curve)
                a, b = (tuple(samples.interpolate(x) for x in (ax, bx)) if samples is not None
                        else (None, None))
                unit = y_axis.labelUnits
                rows = (('A Y', a), ('B Y', b), ('ΔY', b - a if a is not None and b is not None else None))
                sections.append('\n'.join([name, *(
                    f'{label} : {value:>10.6g} {unit}'.rstrip() if value is not None
                    else f'{label} : {self.tr("unavailable")}' for label, value in rows
                )]))
        self._plotResults.setCursorText('\n\n'.join(sections))

    @QtCore.Slot()
    def _syncCursorInputs(self):
        """Show the A and B line positions in X data units."""
        lines = self._measurementLines[::2]
        if not lines or self.plotItem is None:
            return
        axis = self.plotItem.getAxis('bottom')
        for edit in self._cursorInputs.lineEdits():
            if edit.hasFocus() and edit.isModified():
                continue  # keep the text the user is typing
            value = lines[edit.cursorIndex].value()
            edit.setText(formatCursorValue(_pow10(value) if axis.logMode else value, axis.labelUnits or ''))
            edit.setCursorPosition(0)

    @QtCore.Slot()
    def _applyCursorInput(self):
        edit = self.sender()
        lines = self._measurementLines[::2]
        if lines and isinstance(edit, QtWidgets.QLineEdit) and edit.isModified():
            axis = self.plotItem.getAxis('bottom')
            value = parseCursorValue(edit.text(), axis.labelUnits or '')
            if value is not None and axis.logMode:
                # A log axis positions the line at log10 of the data value.
                value = math.log10(value) if value > 0 else None
            edit.setModified(False)
            if value is not None:
                lines[edit.cursorIndex].setValue(value)
        self._syncCursorInputs()  # show the applied, possibly snapped value or revert invalid text

    @QtCore.Slot(bool)
    def _setCrosshairEnabled(self, enabled):
        if enabled == bool(self._crosshairLines):
            return
        view = self.plotItem.getViewBox()
        controllers = getattr(self.parent(), '_crosshairControllers', None)
        if controllers is not None:
            if enabled:
                controllers.add(self)
            else:
                controllers.discard(self)
        if enabled:
            self._crosshairLines = (
                InfiniteLine(angle=90),
                InfiniteLine(angle=0),
            )
            for line in self._crosshairLines:
                line.hide()
                view.addItem(line, ignoreBounds=True)
            self._styleCursorLines()
        else:
            self._hideCrosshair()
            self._crosshairReadout.setText('', reset=True)
            for line in self._crosshairLines:
                view.removeItem(line)
            self._crosshairLines = ()
        self._watchMeasurementCurves()

    def _hideCrosshair(self):
        self._crosshairInside = False
        for line in self._crosshairLines:
            line.hide()
        self._crosshairReadout.setText('')

    def _updateCrosshair(self):
        view = self.plotItem.getViewBox()
        host = self.parent()
        if host.lastMousePos is None:
            return
        scene_pos = host.viewportTransform().inverted()[0].map(host.lastMousePos)
        if not self.plotItem.isVisible() or not view.rect().contains(view.mapFromScene(scene_pos)):
            self._hideCrosshair()
            return
        point = view.mapSceneToView(scene_pos)
        vertical, horizontal = self._crosshairLines
        self._crosshairInside = True
        x, y = point.x(), point.y()
        if self._snapCurve is not None:
            samples = self._samplesFor(self._snapCurve)
            snapped = samples.nearest(x) if samples is not None else None
            if snapped is None:
                vertical.hide()
                horizontal.hide()
                self._crosshairReadout.setText(self.tr('Snap sample unavailable'))
                return
            x, y = snapped
        vertical.setValue(x)
        horizontal.setValue(y)
        vertical.show()
        horizontal.show()
        units = []
        for side in ('bottom', 'left'):
            axis = self.plotItem.getAxis(side)
            # Log axes show log10 coordinates, which have no unit.
            units.append(f' {axis.labelUnits}' if axis.labelUnits and not axis.logMode else '')
        self._crosshairReadout.setText(
            self.tr('X: {x:.6g}{xUnit}  Y: {y:.6g}{yUnit}').format(x=x, y=y, xUnit=units[0], yUnit=units[1])
        )

    def renderResults(self, painter, target, source):
        results = self._plotResults
        if not results.isVisible() or source.isEmpty():
            return
        host = self.parent()
        transform, invertible = host.viewportTransform().inverted()
        if not invertible:
            return
        scale = min(target.width() / source.width(), target.height() / source.height())
        painter.save()
        try:
            painter.setClipRect(target)
            painter.translate(target.x(), target.y())
            painter.scale(scale, scale)
            painter.translate(-source.x(), -source.y())
            painter.setTransform(transform, True)
            results.renderForExport(painter, host.viewport().pos())
        finally:
            painter.restore()


def _pow10(value):
    try:
        return 10.0 ** value
    except OverflowError:
        return math.inf


def placeTopToolbar(host, toolbar):
    height = max(36, toolbar.sizeHint().height())
    if host.viewportMargins().top() != height:
        host.setViewportMargins(0, height, 0, 0)
    viewport = host.viewport().geometry()
    toolbar.setGeometry(viewport.x(), viewport.y() - height, viewport.width(), height)
