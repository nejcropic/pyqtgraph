__all__ = ['GraphicsLayoutWidget']

from ..graphicsItems.GraphicsLayout import GraphicsLayout
from ..graphicsItems.PlotItem import PlotItem
from ..Qt import QtCore, mkQApp
from .GraphicsView import GraphicsView
from ._plotTools import _PlotTools, makePlotToolbar, placeTopToolbar, toolbarTools
from ._plotViewTheme import _PlotViewTheme
from ._streamingScheduler import _StreamingScheduler

class GraphicsLayoutWidget(_StreamingScheduler, _PlotViewTheme, GraphicsView):
    r"""
    Convenience class consisting of a :class:`GraphicsView 
    <pyqtgraph.GraphicsView>` with a single :class:`GraphicsLayout
    <pyqtgraph.GraphicsLayout>` as its central item. 

    This widget is an easy starting point for generating multi-panel figures.
    Example::
    
        w = pg.GraphicsLayoutWidget()
        p1 = w.addPlot(row=0, col=0)
        p2 = w.addPlot(row=0, col=1)
        v = w.addViewBox(row=1, col=0, colspan=2)
    
    =========  =================================================================
    parent     (QWidget or None) The parent widget.
    show       (bool) If True, then immediately show the widget after it is
               created. If the widget has no parent, then it will be shown
               inside a new window.
    size       (width, height) tuple. Optionally resize the widget. Note: if
               this widget is placed inside a layout, then this argument has no
               effect.
    title      (str or None) If specified, then set the window title for this
               widget.
    \**kwargs  All extra arguments are passed to :meth:`GraphicsLayout.__init__
               <pyqtgraph.GraphicsLayout.__init__>`
    =========  =================================================================
        

    This class wraps several methods from its internal GraphicsLayout:
    :func:`nextRow <pyqtgraph.GraphicsLayout.nextRow>`
    :func:`nextColumn <pyqtgraph.GraphicsLayout.nextColumn>`
    :func:`addPlot <pyqtgraph.GraphicsLayout.addPlot>`
    :func:`addViewBox <pyqtgraph.GraphicsLayout.addViewBox>`
    :func:`addItem <pyqtgraph.GraphicsLayout.addItem>`
    :func:`getItem <pyqtgraph.GraphicsLayout.getItem>`
    :func:`addLabel <pyqtgraph.GraphicsLayout.addLabel>`
    :func:`addLayout <pyqtgraph.GraphicsLayout.addLayout>`
    :func:`removeItem <pyqtgraph.GraphicsLayout.removeItem>`
    :func:`itemIndex <pyqtgraph.GraphicsLayout.itemIndex>`
    :func:`clear <pyqtgraph.GraphicsLayout.clear>`
    """
    def __init__(self, parent=None, show=False, size=None, title=None, *,
                 background='default', theme=None, toolbar=False, **kwargs):
        """Create a layout with an optional theme and shared plot toolbar.

        Click a plot to target it, or call :meth:`setActivePlot`. Pass
        ``toolbar=True`` for the default controls or use a list of action names
        as in :class:`~pyqtgraph.PlotWidget`. To add a toolbar to a specific
        plot, pass ``toolbar`` to :meth:`~pyqtgraph.GraphicsLayout.addPlot`.
        """
        mkQApp()
        self._sharedTools = toolbarTools(toolbar)
        self._sharedToolbar = None
        self._activePlot = None
        self._controllers = {}
        self._crosshairPlot = None
        self._crosshairControllers = set()
        self._sampleRateControllers = set()
        self._sampleRateTimer = None
        GraphicsView.__init__(self, parent, background=self._themedBackground(theme, background))
        self.ci = GraphicsLayout(**kwargs)
        for n in ['nextRow', 'nextCol', 'nextColumn', 'addPlot', 'addViewBox', 'addItem', 'getItem', 'addLayout', 'addLabel', 'removeItem', 'itemIndex', 'clear']:
            setattr(self, n, getattr(self.ci, n))
        self.setCentralItem(self.ci)
        self.ci._sigItemsChanged.connect(self._layoutChanged)
        if self._sharedTools:
            self._sharedToolbar = makePlotToolbar(self)
            self._sharedToolbar.hide()
        self._initSystemTheme()
        
        if size is not None:
            self.resize(*size)
            
        if title is not None:
            self.setWindowTitle(title)
            
        if show is True:
            self.show()

    @staticmethod
    def _plotsIn(item):
        if isinstance(item, PlotItem):
            yield item
        elif isinstance(item, GraphicsLayout):
            for child in item.items:
                yield from GraphicsLayoutWidget._plotsIn(child)

    def _streamingPlots(self):
        # Snapshot the plot order because refresh signals may change the layout.
        return tuple(self._plotsIn(self.ci))

    def _canRefreshPlot(self, plot):
        return plot.scene() is self.sceneObj and plot.getViewBox() is not None

    def _applyPlotTheme(self, plot, theme):
        if plot._themeName is None and plot.getViewBox() is not None:
            plot._setPlotTheme(theme)
        tools = self._controllers.get(plot)
        if tools is not None:
            tools.setAppearance(plot._theme, plot._themeName or self._themeName)

    def _applyPlotThemes(self, theme):
        for plot in self._plotsIn(self.ci):
            self._applyPlotTheme(plot, theme)
        self._placePlotTools()

    @QtCore.Slot(object, bool)
    def _layoutChanged(self, item, added):
        plots = tuple(self._plotsIn(item))
        if added:
            for plot in plots:
                if plot.getViewBox() is None:
                    continue
                tools = self._sharedTools.union(plot._toolbarTools)
                if tools:
                    controller = self._controllers[plot] = plot._plotTools = _PlotTools(plot, self, tools)
                    plot.sigRangeChanged.connect(controller._plotRangeChanged)
                    if plot._toolbarTools:
                        controller.createLocalToolbar(plot._toolbarTools)
                    plot.visibleChanged.connect(self._plotVisibilityChanged)
                self._applyPlotTheme(plot, self._plotTheme)
            if self._sharedToolbar is not None and self._activePlot is None:
                self._activateFirstPlot()
            return

        if self._activePlot in plots:
            self._setActivePlot(None)
        for plot in plots:
            self._removePlotTools(plot)
            if plot._themeName is None and plot.getViewBox() is not None:
                plot._setPlotTheme(None)
        if self._sharedToolbar is not None and self._activePlot is None:
            self._activateFirstPlot(excluding=plots)

    def _removePlotTools(self, plot):
        controller = self._controllers.pop(plot, None)
        if controller is not None:
            self._crosshairControllers.discard(controller)
            if self._crosshairPlot is plot:
                self._crosshairPlot = None
            plot.visibleChanged.disconnect(self._plotVisibilityChanged)
            controller.dispose()
            controller.deleteLater()
            plot._plotTools = None

    @QtCore.Slot()
    def _plotVisibilityChanged(self):
        plot = self.sender()
        controller = self._controllers[plot]
        controller.syncVisibility()
        if plot is self._activePlot and not plot.isVisible():
            self._setActivePlot(None)
        if self._sharedToolbar is not None and self._activePlot is None:
            self._activateFirstPlot()

    def _activateFirstPlot(self, excluding=()):
        self._setActivePlot(next((plot for plot in self._controllers
                                  if plot not in excluding and plot.isVisible()), None))

    def getActivePlot(self):
        """Return the active plot, or None when no plot has been selected."""
        return self._activePlot

    def setActivePlot(self, plot):
        """Target a visible PlotItem in this layout, or clear the target with None."""
        if QtCore.QThread.currentThread() != self.thread():
            raise RuntimeError('setActivePlot must be called on the GUI thread')
        if plot is not None and (not plot.isVisible() or plot.getViewBox() is None
                                 or plot not in self._streamingPlots()):
            raise ValueError('the active plot must be visible in this layout')
        self._setActivePlot(plot)

    def _setActivePlot(self, plot):
        previous = self._activePlot
        if previous is plot:
            return
        self._activePlot = plot
        toolbar = self._sharedToolbar
        if toolbar is None:
            return
        if previous is not None:
            self._controllers[previous].detachToolbar(toolbar)
        if plot is not None:
            self._controllers[plot].attachToolbar(toolbar, self._sharedTools)
            placeTopToolbar(self, toolbar)
        else:
            self.setViewportMargins(0, 0, 0, 0)

    def _plotAt(self, pos):
        for item in self.items(pos):
            while item is not None:
                if isinstance(item, PlotItem) and item in self._controllers:
                    return item
                item = item.parentItem()
        return None

    def mousePressEvent(self, ev):
        if self._sharedToolbar is not None:
            point = ev.position().toPoint() if hasattr(ev, 'position') else ev.pos()
            plot = self._plotAt(point)
            if plot is not None:
                self._setActivePlot(plot)
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        super().mouseMoveEvent(ev)
        if self._crosshairControllers:
            plot = self._plotAt(self.lastMousePos.toPoint())
            if self._crosshairPlot is not None and self._crosshairPlot is not plot:
                self._controllers[self._crosshairPlot]._hideCrosshair()
            controller = self._controllers.get(plot)
            if controller in self._crosshairControllers:
                controller._updateCrosshair()
                self._crosshairPlot = plot
            else:
                self._crosshairPlot = None

    def viewportEvent(self, ev):
        if ev.type() == QtCore.QEvent.Type.Leave and self._crosshairPlot is not None:
            self._controllers[self._crosshairPlot]._hideCrosshair()
            self._crosshairPlot = None
        return super().viewportEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._placePlotTools()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() in (QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange):
            for controller in self._controllers.values():
                controller.updateLocalToolbarHeight()
            self._placePlotTools()

    def _placePlotTools(self):
        if self.closed:
            return
        if self._sharedToolbar is not None and self._activePlot is not None:
            placeTopToolbar(self, self._sharedToolbar)
        for controller in self._controllers.values():
            controller.placeLocalToolbar()
            controller._plotResults.place()

    def _measurementControllers(self):
        return tuple(self._controllers.values())

    def _setSampleRatePolling(self, controller, enabled):
        if enabled:
            self._sampleRateControllers.add(controller)
            if self._sampleRateTimer is None:
                self._sampleRateTimer = QtCore.QTimer(self)
                self._sampleRateTimer.setInterval(1000)
                self._sampleRateTimer.timeout.connect(self._pollSampleRates)
            if not self._sampleRateTimer.isActive():
                self._sampleRateTimer.start()
        else:
            self._sampleRateControllers.discard(controller)
            if not self._sampleRateControllers and self._sampleRateTimer is not None:
                self._sampleRateTimer.stop()

    @QtCore.Slot()
    def _pollSampleRates(self):
        for controller in tuple(self._sampleRateControllers):
            if controller in self._sampleRateControllers:
                controller._updateSampleRate()

    def closeEvent(self, ev):
        self.stopStreaming()
        for controller in tuple(self._sampleRateControllers):
            controller.stopSampleRate()
        super().closeEvent(ev)

    def close(self):
        if self.closed:
            return
        self.stopStreaming()
        self._disconnectTheme()
        self.ci._sigItemsChanged.disconnect(self._layoutChanged)
        self._setActivePlot(None)
        for plot in tuple(self._controllers):
            self._removePlotTools(plot)
        super().close()
