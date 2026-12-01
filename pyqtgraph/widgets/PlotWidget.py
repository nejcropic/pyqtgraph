"""
PlotWidget.py -  Convenience class--GraphicsView widget displaying a single PlotItem
Copyright 2010  Luke Campagnola
Distributed under MIT/X11 license. See license.txt for more information.
"""

import math
from operator import index
from time import monotonic

import numpy as np

from .. import functions as fn, getConfigOption
from .._plotTheme import PLOT_THEMES, apply_plot_theme
from ..graphicsItems.InfiniteLine import InfiniteLine
from ..graphicsItems.PlotDataItem import PlotDataItem
from ..graphicsItems.PlotItem import PlotItem
from ..graphicsItems.StreamingPlotDataItem import StreamingPlotDataItem
from ..Qt import QtCore, QtGui, QtSvg, QtWidgets
from ..streaming import StreamingBuffer
from .GraphicsView import GraphicsView
from ._plotRegionStats import _CursorSamples, _PlotRegionStats, _curveCanMeasure

__all__ = ['PlotWidget']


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


class PlotWidget(GraphicsView):
    """
    :class:`GraphicsView <pyqtgraph.GraphicsView>` widget with a single
    :class:`PlotItem <pyqtgraph.PlotItem>` inside.

    The following methods are wrapped directly from PlotItem:
    :func:`addItem <pyqtgraph.PlotItem.addItem>`,
    :func:`removeItem <pyqtgraph.PlotItem.removeItem>`,
    :func:`clear <pyqtgraph.PlotItem.clear>`,
    :func:`setAxisItems <pyqtgraph.PlotItem.setAxisItems>`,
    :func:`setXRange <pyqtgraph.ViewBox.setXRange>`,
    :func:`setYRange <pyqtgraph.ViewBox.setYRange>`,
    :func:`setRange <pyqtgraph.ViewBox.setRange>`,
    :func:`autoRange <pyqtgraph.ViewBox.autoRange>`,
    :func:`setXLink <pyqtgraph.ViewBox.setXLink>`,
    :func:`setYLink <pyqtgraph.ViewBox.setYLink>`,
    :func:`viewRect <pyqtgraph.ViewBox.viewRect>`,
    :func:`setMouseEnabled <pyqtgraph.ViewBox.setMouseEnabled>`,
    :func:`enableAutoRange <pyqtgraph.ViewBox.enableAutoRange>`,
    :func:`disableAutoRange <pyqtgraph.ViewBox.disableAutoRange>`,
    :func:`setAspectLocked <pyqtgraph.ViewBox.setAspectLocked>`,
    :func:`setLimits <pyqtgraph.ViewBox.setLimits>`,
    :func:`register <pyqtgraph.ViewBox.register>`,
    :func:`unregister <pyqtgraph.ViewBox.unregister>`

    For all other methods, use :func:`getPlotItem <pyqtgraph.PlotWidget.getPlotItem>`.
    """

    # signals wrapped from PlotItem / ViewBox
    sigRangeChanged = QtCore.Signal(object, object)
    sigTransformChanged = QtCore.Signal(object)

    def __init__(self, parent=None, background='default', plotItem=None, *, toolbar=False, theme=None, **kwargs):
        """Create a plot widget, optionally with a toolbar above the plot.

        Set ``toolbar=True`` for the default controls or pass an iterable
        of action names to choose which controls are visible.
        Set ``theme='light'``, ``'dark'`` or ``'system'`` for a coordinated plot and
        controls. An explicit background, axis or preconstructed plot item
        keeps its styling.
        ``parent`` and ``background`` are passed to :class:`~pyqtgraph.GraphicsView`.
        Other keyword arguments are passed to :class:`~pyqtgraph.PlotItem` when
        the widget creates it.
        """
        tools = frozenset(_DEFAULT_TOOLS if toolbar is True else (toolbar or ()))
        unknown = tools - _TOOLBAR_ICON_PATHS.keys() - {'sample_rate'}
        if unknown:
            raise ValueError(f'Unknown plot toolbar actions: {sorted(unknown)!r}')
        ## start by instantiating the plotItem attribute in order to avoid recursive 
        ## calls of PlotWidget.__getattr__ - which access self.plotItem!
        self.plotItem = None
        self._streamingTimer = None
        self._streamingPaused = False
        self._sampleRateTimer = None
        self._plotToolbar = None
        self._crosshairLines = ()
        self._crosshairInside = False
        self._measurementLines = []
        self._regionStatsAction = None
        self._plotResults = None
        self._snapCurve = None
        self._watchedCurves = set()
        self._cursorSamples = {}
        self._placingMeasurement = False
        self._regionDirty = False
        self._managePlotTheme = plotItem is None
        self._manageBackground = isinstance(background, str) and background == 'default'
        self._themeName = self._validateTheme(theme)
        self._plotTheme = self._resolveTheme(self._themeName)
        if self._plotTheme is not None and self._manageBackground:
            background = self._plotTheme['background']
        GraphicsView.__init__(self, parent, background=background)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.enableMouse(False)
        if plotItem is None:
            self.plotItem = PlotItem(_theme=self._plotTheme, **kwargs)
        else:
            self.plotItem = plotItem
        self.setCentralItem(self.plotItem)
        ## Explicitly wrap methods from plotItem
        ## NOTE: If you change this list, update the documentation above as well.
        for m in ['addItem', 'removeItem', 'autoRange', 'clear', 'setAxisItems', 'setXRange', 
                  'setYRange', 'setRange', 'setAspectLocked', 'setMouseEnabled', 
                  'setXLink', 'setYLink', 'enableAutoRange', 'disableAutoRange', 
                  'setLimits', 'register', 'unregister', 'viewRect']:
            setattr(self, m, getattr(self.plotItem, m))
        #QtCore.QObject.connect(self.plotItem, QtCore.SIGNAL('viewChanged'), self.viewChanged)
        self.plotItem.sigRangeChanged.connect(self.viewRangeChanged)

        if tools:
            self._createToolbar(tools)
        if self._themeName == 'system':
            self._connectSystemTheme(True)

    @staticmethod
    def _validateTheme(theme):
        if theme is None:
            return 'legacy'
        if theme not in ('legacy', 'light', 'dark', 'system'):
            raise ValueError(f"Unknown plot theme {theme!r}; expected 'legacy', 'light', 'dark' or 'system'")
        return theme

    @staticmethod
    def _resolveTheme(theme):
        if theme == 'system':
            hints = QtWidgets.QApplication.styleHints()
            if hasattr(hints, 'colorScheme'):
                scheme = hints.colorScheme().name
                if scheme in ('Light', 'Dark'):
                    return PLOT_THEMES[scheme.lower()]
            palette = QtWidgets.QApplication.palette()
            theme = 'dark' if palette.window().color().lightness() < 128 else 'light'
        return PLOT_THEMES.get(theme)

    def _connectSystemTheme(self, enabled):
        hints = QtWidgets.QApplication.styleHints()
        signals = [QtWidgets.QApplication.instance().paletteChanged]
        if hasattr(hints, 'colorSchemeChanged'):
            signals.append(hints.colorSchemeChanged)
        for signal in signals:
            if enabled:
                signal.connect(self._updateSystemTheme)
            else:
                signal.disconnect(self._updateSystemTheme)

    def setTheme(self, theme):
        """Apply a local theme: ``'legacy'``, ``'light'``, ``'dark'`` or ``'system'``.

        ``None`` is an alias for ``'legacy'``. The plot and measurement items
        stay in place. An explicitly supplied PlotItem retains its styling.
        """
        name = self._validateTheme(theme)
        if self._themeName != name:
            if self._themeName == 'system':
                self._connectSystemTheme(False)
            self._themeName = name
            if name == 'system':
                self._connectSystemTheme(True)
        self._applyTheme(self._resolveTheme(name))

    @QtCore.Slot()
    def _updateSystemTheme(self):
        self._applyTheme(self._resolveTheme('system'))

    def _applyTheme(self, theme):
        previous = self._plotTheme
        if previous is theme:
            self._syncThemeButtons()
            return
        self._plotTheme = theme
        if self._manageBackground:
            old = previous['background'] if previous else 'default'
            brush = fn.mkBrush(previous['background'] if previous else getConfigOption('background'))
            if isinstance(self._background, str) and self._background == old and self.backgroundBrush() == brush:
                self.setBackground(theme['background'] if theme else 'default')
            else:
                self._manageBackground = False
        if self._managePlotTheme:
            self.plotItem._setPlotTheme(theme)
        apply_plot_theme(self.scene().exportDialog, theme)
        if self._plotToolbar is not None:
            self._styleToolbar()
            self._styleCursorLines()

    def _createToolbar(self, tools):
        toolbar = self._plotToolbar = QtWidgets.QToolBar(self)
        toolbar.setIconSize(QtCore.QSize(20, 20))
        toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._toolActions = {}
        self._addTool('fit', self.tr('Fit to data'), self._fitToData)
        if 'pan_zoom' in tools:
            view = self.plotItem.getViewBox()
            self._addTool('pan_zoom', self.tr('Rectangle zoom'),
                          lambda enabled: view.setMouseMode(view.RectMode if enabled else view.PanMode),
                          toggle=True)
            view.sigStateChanged.connect(self._syncPanZoomButton)
            self._syncPanZoomButton(view)
        separator = toolbar.addSeparator()
        measurements = tools & {'crosshair', 'measure', 'region', 'results', 'curves'}
        navigation = tools & {'fit', 'pan_zoom'}
        separator.setVisible(bool(navigation and measurements))
        self._addTool('crosshair', self.tr('Crosshair'), self._setCrosshairEnabled, toggle=True)
        self._measurementAction = self._addTool(
            'measure', self.tr('Measure A/B'), self._setMeasurementEnabled, toggle=True)
        self._plotResults = _PlotRegionStats(self.plotItem, self)
        self.plotItem.getViewBox().geometryChanged.connect(self._plotResults.place)
        self._regionStatsAction = self._addTool(
            'region', self.tr('X statistics'), self._plotResults.setSelectionEnabled, toggle=True)
        self._regionStatsAction.toggled.connect(self._updateResultsAvailability)
        self._regionStatsAction.toggled.connect(self._plotResults.refreshRegion)
        self._resultsAction = self._addTool(
            'results', self.tr('Results'), self._showResults, toggle=True)
        self._resultsAction.setEnabled(False)
        if 'curves' in tools:
            action = self._addTool('curves', self.tr('Measurement curves'), lambda: None)
            self._curveMenu = QtWidgets.QMenu(toolbar)
            self._curveMenu.aboutToShow.connect(self._populateCurveMenu)
            action.setMenu(self._curveMenu)
            toolbar.widgetForAction(action).setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        separator = toolbar.addSeparator()
        separator.setVisible('export' in tools and bool(navigation or measurements))
        self._addTool('export', self.tr('Export...'), self._exportPlot)
        self._crosshairReadout = _CrosshairReadout(toolbar)
        toolbar.addAction(self._crosshairReadout)
        self._crosshairReadout.setVisible('crosshair' in tools)
        spacer = QtWidgets.QWidget(toolbar)
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        if 'sample_rate' in tools:
            self._sampleRateReadout = _SampleRateReadout(toolbar)
            self._sampleRateReadout.setRate(None)
            toolbar.addAction(self._sampleRateReadout)
            self._sampleRateTimer = QtCore.QTimer(self)
            self._sampleRateTimer.setInterval(1000)
            self._sampleRateTimer.timeout.connect(self._updateSampleRate)
        separator = toolbar.addSeparator()
        separator.setVisible(bool(tools & {'light', 'dark', 'system'}) and bool(tools - {'light', 'dark', 'system'}))
        self._addTool('light', self.tr('Light theme'), lambda: self.setTheme('light'), toggle=True,
                      theme_button=True)
        self._addTool('dark', self.tr('Dark theme'), lambda: self.setTheme('dark'), toggle=True,
                      theme_button=True)
        if 'system' in tools:
            self._addTool('system', self.tr('System theme'), lambda: self.setTheme('system'), toggle=True,
                          theme_button=True)
        for name, action in self._toolActions.items():
            action.setVisible(name in tools)
        self._measurementTimer = QtCore.QTimer(self)
        self._measurementTimer.setSingleShot(True)
        self._measurementTimer.timeout.connect(self._flushMeasurements)
        self.plotItem._sigMeasurementCurvesChanged.connect(self._curveListChanged)
        for toggle in self._measurementModeControls():
            toggle.toggled.connect(self._queueMeasurements)
        self._styleToolbar()
        toolbar.show()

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
        if self._sampleRateTimer is None or self.plotItem is None:
            raise RuntimeError('an open plot with the sample_rate toolbar control is required')
        timestamps = isinstance(source, PlotDataItem)
        if timestamps:
            if secondsPerUnit is None or not math.isfinite(secondsPerUnit) or secondsPerUnit <= 0:
                raise ValueError('timestamp sources require a positive secondsPerUnit')
        elif secondsPerUnit is not None:
            raise ValueError('secondsPerUnit requires a plot data item with X timestamps')
        elif source is not None and not isinstance(source, StreamingBuffer) and not callable(source):
            raise TypeError('sample rate source must be a PlotDataItem, StreamingBuffer, callable or None')
        self._sampleRateTimer.stop()
        self._sampleRateSource = source
        self._sampleRateSecondsPerUnit = secondsPerUnit
        self._sampleRatePrevious = None
        if source is not None:
            self._updateSampleRate()
            self._sampleRateTimer.start()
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
            self._sampleRatePrevious = None
            self._sampleRateReadout.setRate(None, incoming=True)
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

    def _measurementModeControls(self):
        controls = self.plotItem.ctrl
        return (controls.logXCheck, controls.logYCheck, controls.fftCheck,
                controls.derivativeCheck, controls.phasemapCheck)

    def _measurementCurves(self):
        return [curve for curve in self.plotItem.listDataItems() if isinstance(curve, PlotDataItem)]

    def setMeasurementCurves(self, curves=None):
        """Set the curves used for sample-based A/B readings and region statistics.

        Pass an iterable of this plot's PlotDataItems. With None (the default),
        region statistics include all visible curves and A/B reports coordinates.
        Requires the optional toolbar.
        """
        if self._plotResults is None:
            raise RuntimeError('Measurement curve selection requires a plot toolbar')
        selection = None if curves is None else tuple(dict.fromkeys(curves))
        if selection is not None and set(selection) - set(self._measurementCurves()):
            raise ValueError('Measurement curves must be PlotDataItems in this plot')
        self._plotResults.curves = selection
        self._watchMeasurementCurves()
        self._refreshMeasurements()

    def setCursorSnapCurve(self, curve=None):
        """Snap the crosshair and A/B cursors to a curve, or restore free mode with None."""
        if self._plotResults is None:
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
        x, y = curve.getOriginalDataset()
        options = (*curve.opts['logMode'], curve.opts['stepMode'])
        samples = self._cursorSamples.get(curve)
        if samples is None or samples.originalX is not x or samples.originalY is not y or samples.options != options:
            self._cursorSamples[curve] = samples = _CursorSamples(x, y, options)
        return samples

    def _addTool(self, icon, label, slot, *, toggle=False, theme_button=False):
        action = self._plotToolbar.addAction(label)
        self._toolActions[icon] = action
        action.setCheckable(toggle)
        signal = action.toggled if toggle and not theme_button else action.triggered
        signal.connect(slot)
        action.setToolTip(label)
        button = self._plotToolbar.widgetForAction(action)
        button.setAccessibleName(label)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        button.setProperty('plotControl', True)
        return action

    def _syncThemeButtons(self):
        if self._plotToolbar is not None:
            for name, theme in PLOT_THEMES.items():
                self._toolActions[name].setChecked(self._plotTheme is theme and (
                    self._themeName != 'system' or 'system' not in self._toolActions))
            if 'system' in self._toolActions:
                self._toolActions['system'].setChecked(self._themeName == 'system')

    @QtCore.Slot(object)
    def _syncPanZoomButton(self, view):
        action = self._toolActions['pan_zoom']
        with QtCore.QSignalBlocker(action):
            action.setChecked(view.state['mouseMode'] == view.RectMode)

    def _styleToolbar(self):
        toolbar = self._plotToolbar
        apply_plot_theme(toolbar, self._plotTheme)
        if 'curves' in self._toolActions:
            apply_plot_theme(self._curveMenu, self._plotTheme)
        apply_plot_theme(self._plotResults, self._plotTheme)
        self._plotResults.setTheme(self._plotTheme)
        palette = toolbar.palette()
        role = QtGui.QPalette.ColorRole.ButtonText
        if self._plotTheme is None:
            color = palette.color(role)
            disabled = palette.color(QtGui.QPalette.ColorGroup.Disabled, role)
        else:
            color = fn.mkColor(self._plotTheme['foreground'])
            disabled = fn.mkColor(self._plotTheme['axis'])
        try:
            QtSvg.QSvgRenderer
        except ImportError:
            toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextOnly)
        else:
            for icon, action in self._toolActions.items():
                action.setIcon(QtGui.QIcon(_ToolbarIcon(icon, color, disabled)))
        self._syncThemeButtons()
        self._updateToolbarHeight()
        self._placeToolbar()

    def _updateToolbarHeight(self):
        height = max(36, self._plotToolbar.sizeHint().height())
        if self.viewportMargins().top() != height:
            self.setViewportMargins(0, height, 0, 0)

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if self._plotToolbar is not None and not self.closed and ev.type() in (
            QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange,
        ):
            self._updateToolbarHeight()
            self._placeToolbar()

    @QtCore.Slot(bool)
    def _showResults(self, enabled):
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
            self.autoRange()
        finally:
            for item in unclipped:
                item.setClipToView(True)

    @QtCore.Slot()
    def _exportPlot(self):
        self.scene().showExportDialog(self.plotItem)

    @QtCore.Slot(bool)
    def _setMeasurementEnabled(self, enabled):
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
            self._styleCursorLines()
            self._updateMeasurementReadout()
        else:
            for line in self._measurementLines:
                line.sigPositionChanged.disconnect(self._updateMeasurementReadout)
                view.removeItem(line)
            self._measurementLines.clear()
            self._plotResults.setCursorText('')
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

    @QtCore.Slot(bool)
    def _setCrosshairEnabled(self, enabled):
        view = self.plotItem.getViewBox()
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
        scene_pos = self.viewportTransform().inverted()[0].map(self.lastMousePos)
        if not view.rect().contains(view.mapFromScene(scene_pos)):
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
        self._crosshairReadout.setText(
            self.tr('X: {x:.6g}  Y: {y:.6g}').format(x=x, y=y)
        )

    def mouseMoveEvent(self, ev):
        super().mouseMoveEvent(ev)
        if self._crosshairLines:
            self._updateCrosshair()

    def viewportEvent(self, ev):
        if ev.type() == QtCore.QEvent.Type.Leave and self._crosshairLines:
            self._hideCrosshair()
        return super().viewportEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._placeToolbar()

    def _placeToolbar(self):
        if self._plotToolbar is not None and not self.closed:
            viewport = self.viewport().geometry()
            height = self.viewportMargins().top()
            self._plotToolbar.setGeometry(viewport.x(), viewport.y() - height, viewport.width(), height)
            if self._plotResults is not None:
                self._plotResults.place()

    def _renderMeasurementResults(self, painter, target, source):
        results = self._plotResults
        if not results.isVisible() or source.isEmpty():
            return
        transform, invertible = self.viewportTransform().inverted()
        if not invertible:
            return
        scale = min(target.width() / source.width(), target.height() / source.height())
        offset = results.pos() - self.viewport().pos()
        painter.save()
        try:
            painter.setClipRect(target)
            painter.translate(target.x(), target.y())
            painter.scale(scale, scale)
            painter.translate(-source.x(), -source.y())
            painter.setTransform(transform, True)
            results.render(painter, offset)
        finally:
            painter.restore()
    
    def _checkStreamingThread(self):
        if QtCore.QThread.currentThread() != self.thread():
            raise RuntimeError('streaming controls must be called on the GUI thread')

    def startStreaming(self, refreshHz=30):
        """Start or restart automatic refresh for the widget's streaming curves.

        The cadence is rounded to milliseconds. Curves keep accepting batches
        independently of the timer.
        """
        self._checkStreamingThread()
        if self.plotItem is None:
            raise RuntimeError('the plot widget is closed')
        if not math.isfinite(refreshHz) or not 1000 / (2**31 - 1) <= refreshHz <= 1000:
            raise ValueError('refreshHz must correspond to a positive Qt timer interval')
        if self._streamingTimer is None:
            self._streamingTimer = QtCore.QTimer(self)
            self._streamingTimer.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
            self._streamingTimer.timeout.connect(self._refreshStreamingCurves)
        self._streamingPaused = False
        self._streamingTimer.start(round(1000 / refreshHz))

    def pauseStreaming(self):
        """Suspend automatic refresh while keeping the current cadence."""
        self._checkStreamingThread()
        if self._streamingTimer is not None and self._streamingTimer.isActive():
            self._streamingTimer.stop()
            self._streamingPaused = True

    def resumeStreaming(self):
        """Resume a paused timer at its configured cadence."""
        self._checkStreamingThread()
        if self._streamingTimer is not None and self._streamingTimer.isActive():
            return
        if not self._streamingPaused:
            raise RuntimeError('call startStreaming() to start a stopped scheduler')
        self._streamingPaused = False
        self._streamingTimer.start()

    def stopStreaming(self):
        """Stop automatic refresh. Call :meth:`startStreaming` to restart."""
        self._checkStreamingThread()
        if self._streamingTimer is not None:
            self._streamingTimer.stop()
        self._streamingPaused = False

    @QtCore.Slot()
    def _refreshStreamingCurves(self):
        plot = self.plotItem
        if plot is None:
            return
        for item in plot.listDataItems():
            if self.plotItem is not plot or not self._streamingTimer.isActive():
                break
            if isinstance(item, StreamingPlotDataItem) and item.isVisible() and item in plot.dataItems:
                item.refresh()

    def close(self):
        if self.plotItem is None:
            return
        self.stopStreaming()
        if self._themeName == 'system':
            self._connectSystemTheme(False)
        if self._plotResults is not None:
            self._resultsAction.setChecked(False)
        if self._regionStatsAction is not None:
            self._regionStatsAction.setChecked(False)
        if self._measurementLines:
            self._measurementAction.setChecked(False)
        if self._crosshairLines:
            self._setCrosshairEnabled(False)
        if self._plotToolbar is not None:
            self._measurementTimer.stop()
            self.plotItem._sigMeasurementCurvesChanged.disconnect(self._curveListChanged)
            view = self.plotItem.getViewBox()
            view.geometryChanged.disconnect(self._plotResults.place)
            for axis in (view.XAxis, view.YAxis):
                if view.linkedView(axis) is not None:
                    view.linkView(axis, None)
                for other in tuple(view.AllViews):
                    if other.linkedView(axis) is view:
                        other.linkView(axis, None)
            if view in view.AllViews:
                view.unregister()
            for toggle in self._measurementModeControls():
                toggle.toggled.disconnect(self._queueMeasurements)
            self._snapCurve = None
            self._plotResults.curves = None
            self._cursorSamples.clear()
            if 'curves' in self._toolActions:
                self._curveMenu.clear()
            self.plotItem.sigRangeChanged.disconnect(self.viewRangeChanged)
        self.plotItem.close()
        self.plotItem = None
        #self.scene().clear()
        #self.mPlotItem.close()
        self.setParent(None)
        super(PlotWidget, self).close()

    def closeEvent(self, event):
        self.stopStreaming()
        if self._sampleRateTimer is not None:
            self._sampleRateTimer.stop()
            self._sampleRateSource = None
            self._sampleRatePrevious = None
        super().closeEvent(event)

    def __getattr__(self, attr):  ## implicitly wrap methods from plotItem
        if hasattr(self.plotItem, attr):
            m = getattr(self.plotItem, attr)
            if hasattr(m, '__call__'):
                return m
        raise AttributeError(attr)
    
    @QtCore.Slot(object, object)
    def viewRangeChanged(self, view, range):
        if self._crosshairInside:
            self._updateCrosshair()
        #self.emit(QtCore.SIGNAL('viewChanged'), *args)
        self.sigRangeChanged.emit(self, range)

    def widgetGroupInterface(self):
        return (None, PlotWidget.saveState, PlotWidget.restoreState)

    def saveState(self):
        return self.plotItem.saveState()
        
    def restoreState(self, state):
        return self.plotItem.restoreState(state)
        
    def getPlotItem(self):
        """Return the PlotItem contained within."""
        return self.plotItem
