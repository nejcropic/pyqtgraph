"""
PlotWidget.py -  Convenience class--GraphicsView widget displaying a single PlotItem
Copyright 2010  Luke Campagnola
Distributed under MIT/X11 license. See license.txt for more information.
"""

from ..graphicsItems.PlotItem import PlotItem
from ..Qt import QtCore, QtWidgets
from .GraphicsView import GraphicsView
from ._plotTools import _PlotTools, makePlotToolbar, placeTopToolbar, toolbarTools
from ._plotViewTheme import _PlotViewTheme
from ._streamingScheduler import _StreamingScheduler

__all__ = ['PlotWidget']


class PlotWidget(_StreamingScheduler, _PlotViewTheme, GraphicsView):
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
        tools = toolbarTools(toolbar)
        self.plotItem = None
        self._plotTools = None
        self._plotToolbar = None
        self._managePlotTheme = plotItem is None
        GraphicsView.__init__(self, parent, background=self._themedBackground(theme, background))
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
            self._plotTools = _PlotTools(self.plotItem, self, tools, themeOnHost=True)
            self._plotToolbar = makePlotToolbar(self)
            self._applyPlotThemes(self._plotTheme)
            self._plotTools.attachToolbar(self._plotToolbar, tools)
            self._placeToolbar()
        self._initSystemTheme()

    def _applyPlotThemes(self, theme):
        if self._managePlotTheme and self.plotItem._themeName is None:
            self.plotItem._setPlotTheme(theme)
        if self._plotTools is not None:
            self._plotTools.setAppearance(theme, self._themeName)
            self._placeToolbar()

    def setSampleRate(self, rate):
        """Show a configured sample rate in samples per second on the toolbar."""
        self._requirePlotTools().setSampleRate(rate)

    def setSampleRateSource(self, source, *, secondsPerUnit=None):
        """Measure timestamp spacing or incoming throughput on the toolbar."""
        self._requirePlotTools().setSampleRateSource(source, secondsPerUnit=secondsPerUnit)

    def setMeasurementCurves(self, curves=None):
        """Select the curves used for A/B readings and region statistics."""
        self._requirePlotTools().setMeasurementCurves(curves)

    def setCursorSnapCurve(self, curve=None):
        """Snap the crosshair and A/B cursors to a curve, or use free coordinates."""
        self._requirePlotTools().setCursorSnapCurve(curve)

    def _requirePlotTools(self):
        if self._plotTools is None or self.plotItem is None:
            raise RuntimeError('an open plot with the optional toolbar is required')
        return self._plotTools

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() in (QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange):
            self._placeToolbar()

    def mouseMoveEvent(self, ev):
        super().mouseMoveEvent(ev)
        tools = self._plotTools
        if tools is not None and tools._crosshairLines:
            tools._updateCrosshair()

    def viewportEvent(self, ev):
        if ev.type() == QtCore.QEvent.Type.Leave:
            tools = self._plotTools
            if tools is not None and tools._crosshairLines:
                tools._hideCrosshair()
        return super().viewportEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._placeToolbar()

    def _placeToolbar(self):
        toolbar = self._plotToolbar
        if toolbar is not None and not self.closed:
            placeTopToolbar(self, toolbar)
            self._plotTools._plotResults.place()

    def _measurementControllers(self):
        if self._plotTools is not None and self.plotItem is not None:
            return (self._plotTools,)
        return ()

    def _streamingPlots(self):
        return () if self.plotItem is None else (self.plotItem,)

    def _canRefreshPlot(self, plot):
        return self.plotItem is plot

    def close(self):
        if self.plotItem is None:
            return
        self.stopStreaming()
        self._disconnectTheme()
        if self._plotTools is not None:
            self._plotTools.dispose()
            view = self.plotItem.getViewBox()
            for axis in (view.XAxis, view.YAxis):
                if view.linkedView(axis) is not None:
                    view.linkView(axis, None)
                for other in tuple(view.AllViews):
                    if other.linkedView(axis) is view:
                        other.linkView(axis, None)
            if view in view.AllViews:
                view.unregister()
            self.plotItem.sigRangeChanged.disconnect(self.viewRangeChanged)
        self.plotItem.close()
        self.plotItem = None
        self.setParent(None)
        super().close()

    def closeEvent(self, event):
        self.stopStreaming()
        if self._plotTools is not None:
            self._plotTools.stopSampleRate()
        super().closeEvent(event)

    def __getattr__(self, attr):
        if attr.startswith('_'):
            tools = self.__dict__.get('_plotTools')
            if tools is not None and hasattr(tools, attr):
                return getattr(tools, attr)
        plot = self.__dict__.get('plotItem')
        method = getattr(plot, attr, None)
        if callable(method):
            return method
        raise AttributeError(attr)

    @QtCore.Slot(object, object)
    def viewRangeChanged(self, view, range):
        tools = self._plotTools
        if tools is not None and tools._crosshairInside:
            tools._updateCrosshair()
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
