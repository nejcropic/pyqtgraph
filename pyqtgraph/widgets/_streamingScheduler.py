"""GUI-thread refresh scheduling shared by plot views."""

import math

from ..graphicsItems.StreamingPlotDataItem import StreamingPlotDataItem
from ..Qt import QtCore


class _StreamingScheduler:
    _streamingTimer = None
    _streamingPaused = False
    _streamingWasShown = False

    def showEvent(self, event):
        self._streamingWasShown = True
        super().showEvent(event)

    def _checkStreamingThread(self):
        if QtCore.QThread.currentThread() != self.thread():
            raise RuntimeError('streaming controls must be called on the GUI thread')

    def startStreaming(self, refreshHz=30):
        """Start or restart automatic refresh for the widget's streaming curves.

        The cadence is rounded to milliseconds. Curves keep accepting batches
        independently of the timer. Ticks are skipped while a view that has been
        displayed is hidden, for example in an inactive tab.
        """
        self._checkStreamingThread()
        if self.closed:
            raise RuntimeError('the plot view is closed')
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
        if not self.isVisible() and self._streamingWasShown:
            # A view hidden after display (e.g. an inactive tab) catches up when shown again.
            # Views never shown, such as offscreen export scripts, keep refreshing.
            return
        for plot in self._streamingPlots():
            for item in plot.listDataItems():
                if not self._streamingTimer.isActive():
                    return
                if not self._canRefreshPlot(plot):
                    break
                if isinstance(item, StreamingPlotDataItem) and item.isVisible() and item in plot.dataItems:
                    item.refresh()
