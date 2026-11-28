"""
PlotWidget.py -  Convenience class--GraphicsView widget displaying a single PlotItem
Copyright 2010  Luke Campagnola
Distributed under MIT/X11 license. See license.txt for more information.
"""

from .._plotTheme import PLOT_THEMES, apply_plot_theme
from ..graphicsItems.InfiniteLine import InfiniteLine
from ..graphicsItems.PlotItem import PlotItem
from ..Qt import QtCore, QtWidgets
from .GraphicsView import GraphicsView
from ._plotRegionStats import _PlotRegionStats

__all__ = ['PlotWidget']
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
        Set ``theme='light'`` or ``theme='dark'`` for a coordinated plot and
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
        if theme is not None and theme not in PLOT_THEMES:
            raise ValueError(f"Unknown plot theme {theme!r}; expected 'light' or 'dark'")
        self._plotTheme = PLOT_THEMES.get(theme)
        if self._plotTheme is not None and background == 'default':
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
            self._plotToolbar = QtWidgets.QToolBar(self)
            action = self._plotToolbar.addAction(self.tr('Fit to data'))
            action.triggered.connect(self._fitToData)
            crosshair = self._plotToolbar.addAction(self.tr('Crosshair'))
            crosshair.setCheckable(True)
            crosshair.toggled.connect(self._setCrosshairEnabled)
            self._measurementAction = self._plotToolbar.addAction(self.tr('Measure A/B'))
            self._measurementAction.setCheckable(True)
            self._measurementAction.toggled.connect(self._setMeasurementEnabled)
            self._regionStatsAction = self._plotToolbar.addAction(self.tr('X statistics'))
            self._regionStatsAction.setCheckable(True)
            export = self._plotToolbar.addAction(self.tr('Export...'))
            export.triggered.connect(self._exportPlot)
            results = _PlotRegionStats(self.plotItem, self._plotToolbar)
            results_action = self._plotToolbar.addWidget(results)
            results_action.setVisible(False)
            self._regionStatsAction.toggled.connect(results.setSelectionEnabled)
            self._regionStatsAction.toggled.connect(results_action.setVisible)
            for control in (action, crosshair, self._measurementAction, self._regionStatsAction, export):
                button = self._plotToolbar.widgetForAction(control)
                button.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
                button.setProperty('plotControl', True)
            results.setProperty('plotControl', True)
            self._crosshairReadout = QtWidgets.QLabel()
            self._crosshairReadout.setContentsMargins(6, 0, 6, 0)
            self._plotToolbar.addWidget(self._crosshairReadout)
            self._measurementReadout = QtWidgets.QLabel()
            self._measurementReadout.setContentsMargins(6, 0, 6, 0)
            self._measurementReadoutAction = self._plotToolbar.addWidget(self._measurementReadout)
            self._measurementReadoutAction.setVisible(False)
            apply_plot_theme(self._plotToolbar, self._plotTheme)
            apply_plot_theme(results.menu(), self._plotTheme)
            self.setViewportMargins(0, self._plotToolbar.sizeHint().height(), 0, 0)
            self._plotToolbar.show()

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
            axis = self.plotItem.getAxis('bottom')
            ranges = view.viewRange()
            for label, fraction, style in (
                ('A', 1 / 3, QtCore.Qt.PenStyle.SolidLine),
                ('B', 2 / 3, QtCore.Qt.PenStyle.DashLine),
            ):
                pen = axis.pen()
                pen.setStyle(style)
                for angle, (lower, upper) in zip((90, 0), ranges):
                    line = InfiniteLine(
                        pos=lower + fraction * (upper - lower),
                        angle=angle, pen=pen, movable=True, label=label,
                        labelOpts={'color': axis.textPen().color(), 'position': 0.9},
                    )
                    view.addItem(line, ignoreBounds=True)
                    self._measurementLines.append(line)
                    line.sigPositionChanged.connect(self._updateMeasurementReadout)
            self._updateMeasurementReadout()
        else:
            for line in self._measurementLines:
                line.sigPositionChanged.disconnect(self._updateMeasurementReadout)
                view.removeItem(line)
            self._measurementLines.clear()
        self._measurementReadoutAction.setVisible(enabled)

    @QtCore.Slot()
    def _updateMeasurementReadout(self):
        ax, ay, bx, by = self._measurementLines
        self._measurementReadout.setText(
            self.tr('ΔX: {x:.6g}  ΔY: {y:.6g}').format(
                x=bx.value() - ax.value(), y=by.value() - ay.value(),
            )
        )

    @QtCore.Slot(bool)
    def _setCrosshairEnabled(self, enabled):
        view = self.plotItem.getViewBox()
        if enabled:
            pen = self.plotItem.getAxis('bottom').pen()
            self._crosshairLines = (
                InfiniteLine(angle=90, pen=pen),
                InfiniteLine(angle=0, pen=pen),
            )
            for line in self._crosshairLines:
                line.hide()
                view.addItem(line, ignoreBounds=True)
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
        if self._plotToolbar is not None and not self.closed:
            viewport = self.viewport().geometry()
            height = self.viewportMargins().top()
            self._plotToolbar.setGeometry(viewport.x(), viewport.y() - height, viewport.width(), height)
    
    def close(self):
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
