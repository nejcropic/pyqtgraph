"""
PlotWidget.py -  Convenience class--GraphicsView widget displaying a single PlotItem
Copyright 2010  Luke Campagnola
Distributed under MIT/X11 license. See license.txt for more information.
"""

import math

from .. import functions as fn, getConfigOption
from .._plotTheme import PLOT_THEMES, apply_plot_theme
from ..graphicsItems.InfiniteLine import InfiniteLine
from ..graphicsItems.PlotItem import PlotItem
from ..Qt import QtCore, QtGui, QtSvg, QtWidgets
from .GraphicsView import GraphicsView
from ._plotRegionStats import _PlotRegionStats

__all__ = ['PlotWidget']


_TOOLBAR_ICON_PATHS = {
    'fit': 'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5m3 0 4-5 3 3 5-6',
    'crosshair': 'M12 3v6m0 6v6M3 12h6m6 0h6',
    'measure': 'M3 6v12m18-12v12M5 12h14M8 9l-3 3 3 3m8-6 3 3-3 3',
    'region': 'M5 4v16M19 4v16M5 4h14M5 20h14M9 9v6m3-8v10m3-8v6',
    'results': 'M5 3h14v18H5zM8 8h2m3 0h3m-8 4h2m3 0h3m-8 4h2m3 0h3',
    'export': 'M12 15V3M8 7l4-4 4 4M4 13v7h16v-7',
    'light': 'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
    'dark': 'M20.5 15A8.5 8.5 0 1 1 9 3.5 7 7 0 0 0 20.5 15Z',
}
_SECONDS_PER_UNIT = {'s': 1, 'ms': 1e-3, 'µs': 1e-6, 'us': 1e-6, 'ns': 1e-9}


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

        Set ``toolbar=True`` for fitting, crosshair, measurement,
        interval statistics and export controls.
        Set ``theme='light'``, ``'dark'`` or ``'system'`` for a coordinated plot and
        controls. An explicit background, axis or preconstructed plot item
        keeps its styling.
        ``parent`` and ``background`` are passed to :class:`~pyqtgraph.GraphicsView`.
        Other keyword arguments are passed to :class:`~pyqtgraph.PlotItem` when
        the widget creates it.
        """
        ## start by instantiating the plotItem attribute in order to avoid recursive 
        ## calls of PlotWidget.__getattr__ - which access self.plotItem!
        self.plotItem = None
        self._plotToolbar = None
        self._crosshairLines = ()
        self._measurementLines = []
        self._regionStatsAction = None
        self._plotResults = None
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

        if toolbar:
            self._createToolbar()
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

    def _createToolbar(self):
        toolbar = self._plotToolbar = QtWidgets.QToolBar(self)
        toolbar.setIconSize(QtCore.QSize(20, 20))
        toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._toolActions = {}
        self._addTool('fit', self.tr('Fit to data'), self._fitToData)
        toolbar.addSeparator()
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
        toolbar.addSeparator()
        self._addTool('export', self.tr('Export...'), self._exportPlot)
        self._crosshairReadout = QtWidgets.QLabel()
        self._crosshairReadout.setContentsMargins(6, 0, 6, 0)
        toolbar.addWidget(self._crosshairReadout)
        spacer = QtWidgets.QWidget(toolbar)
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        toolbar.addSeparator()
        self._addTool('light', self.tr('Light theme'), lambda: self.setTheme('light'), toggle=True,
                      theme_button=True)
        self._addTool('dark', self.tr('Dark theme'), lambda: self.setTheme('dark'), toggle=True,
                      theme_button=True)
        self._styleToolbar()
        toolbar.show()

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
                self._toolActions[name].setChecked(self._plotTheme is theme)

    def _styleToolbar(self):
        toolbar = self._plotToolbar
        apply_plot_theme(toolbar, self._plotTheme)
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
        self.setViewportMargins(0, 36, 0, 0)
        self._placeToolbar()

    @QtCore.Slot(bool)
    def _showResults(self, enabled):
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

    @QtCore.Slot()
    def _fitToData(self):
        self.autoRange()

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
        if not self._resultsAction.isChecked():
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
                rows.append((self.tr('Frequency'), 1 / period, 'Hz'))
        width = max(len(label) for label, _, _ in rows)
        values = [f'{label:<{width}} : {value:>10.6g} {unit}'.rstrip() for label, value, unit in rows]
        self._plotResults.setCursorText('\n'.join([title, *values]))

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
            for line in self._crosshairLines:
                view.removeItem(line)
            self._crosshairLines = ()

    def _hideCrosshair(self):
        for line in self._crosshairLines:
            line.hide()
        self._crosshairReadout.clear()

    def _updateCrosshair(self):
        view = self.plotItem.getViewBox()
        scene_pos = self.viewportTransform().inverted()[0].map(self.lastMousePos)
        if not view.rect().contains(view.mapFromScene(scene_pos)):
            self._hideCrosshair()
            return
        point = view.mapSceneToView(scene_pos)
        vertical, horizontal = self._crosshairLines
        vertical.setValue(point.x())
        horizontal.setValue(point.y())
        vertical.show()
        horizontal.show()
        self._crosshairReadout.setText(
            self.tr('X: {x:.6g}  Y: {y:.6g}').format(x=point.x(), y=point.y())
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
    
    def close(self):
        if self.plotItem is None:
            return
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
        self.plotItem.close()
        self.plotItem = None
        #self.scene().clear()
        #self.mPlotItem.close()
        self.setParent(None)
        super(PlotWidget, self).close()

    def __getattr__(self, attr):  ## implicitly wrap methods from plotItem
        if hasattr(self.plotItem, attr):
            m = getattr(self.plotItem, attr)
            if hasattr(m, '__call__'):
                return m
        raise AttributeError(attr)
    
    @QtCore.Slot(object, object)
    def viewRangeChanged(self, view, range):
        if self._crosshairLines and self._crosshairLines[0].isVisible():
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
