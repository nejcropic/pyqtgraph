"""Viewport-aware plotting of a bounded acquisition history."""

from bisect import bisect_left, bisect_right
import math

import numpy as np

from .PlotDataItem import PlotDataItem, PlotDataset
from ..Qt import QtCore
from ..streaming import StreamingBuffer

__all__ = ['StreamingPlotDataItem']


def _pow10(value):
    """Map a log10 view coordinate to data units, saturating instead of overflowing."""
    try:
        return 10.0 ** value
    except OverflowError:
        return math.inf


class StreamingPlotDataItem(PlotDataItem):
    """Plot an ordered :class:`~pyqtgraph.streaming.StreamingBuffer`.

    Pass `buffer` to acquisition workers and call :meth:`refresh` on the
    GUI thread. With clip-to-view enabled, panning and zooming refresh from
    retained history after the first manual refresh. `getOriginalDataset()`
    returns the latest full retained snapshot, while `getData()` returns
    display coordinates from `displayedGeneration`.

    Symbols use a single style for the whole item. Center steps, per-sample
    styling, and per-sample connection masks require a different input
    representation from paired streaming samples.
    """

    def __init__(self, capacity, **style):
        if style.keys() & {'x', 'y'}:
            raise TypeError('append samples through buffer.extend()')
        if style.get('stepMode') == 'center' or isinstance(style.get('connect'), np.ndarray):
            raise ValueError('streaming requires paired samples and a named connection mode')
        for option in ('symbol', 'symbolSize', 'symbolPen', 'symbolBrush', 'data'):
            self._validateSymbolOption(option, style.get(option))
        self._streamBuffer = StreamingBuffer(capacity, ordered=True)
        self._displayedGeneration = None
        self._windowKey = None
        self._windowStart = 0
        self._streamInitialized = False
        super().__init__(**style)
        self._streamInitialized = True

    @property
    def buffer(self):
        """The plain Python acquisition handle."""
        return self._streamBuffer

    @property
    def displayedGeneration(self):
        """Generation used for display, or None before the first refresh."""
        return self._displayedGeneration

    @property
    def xData(self):
        return self.getOriginalDataset()[0]

    @property
    def yData(self):
        return self.getOriginalDataset()[1]

    def setData(self, *args, **kwargs):
        if self._streamInitialized:
            raise TypeError('append samples through buffer.extend() and call refresh()')
        super().setData(*args, **kwargs)

    @staticmethod
    def _validateSymbolOption(option, value):
        if isinstance(value, (list, np.ndarray)):
            raise ValueError(f'{option} must be a single value for streaming samples')

    def setSymbol(self, symbol):
        self._validateSymbolOption('symbol', symbol)
        super().setSymbol(symbol)

    def setSymbolSize(self, size):
        self._validateSymbolOption('symbolSize', size)
        super().setSymbolSize(size)

    def clear(self):
        """Clear display until the next refresh. Use ``buffer.clear()`` to discard history."""
        self._displayedGeneration = None
        self._windowKey = None
        super().clear()

    def getOriginalDataset(self):
        """Return an independent snapshot of the latest retained samples."""
        x, y = self.buffer.snapshot()
        return (x, y) if x.size else (None, None)

    def dataRect(self):
        x, y = self.getOriginalDataset()
        return None if x is None else PlotDataset(x, y, xAllFinite=True).dataRect()

    def _fullMapping(self):
        return any(self.opts[name] for name in (
            'fftMode', 'subtractMeanMode', 'derivativeMode', 'phasemapMode',
        ))

    def dataBounds(self, ax, frac=1.0, orthoRange=None):
        if self._displayedGeneration is None or self._fullMapping():
            return super().dataBounds(ax, frac, orthoRange)
        if not (self.curve.isVisible() or self.scatter.isVisible()):
            return None, None
        log_x, log_y = self.opts['logMode']
        if frac >= 1 and orthoRange is None:
            # Full-history bounds come from the ring without a copy, also on log axes.
            if ax == 0:
                x = self.buffer._xBounds(positive=log_x)
                if log_x and x.size:
                    x = np.log10(x)
                return self.curve._dataBoundsForData(x, x, ax, frac, orthoRange)
            low, high = self.buffer._yBounds(positive=log_y)
            if log_y and low is not None:
                low, high = math.log10(low), math.log10(high)
            return low, high
        elif ax == 1 and orthoRange is not None:
            lower, upper = orthoRange
            if log_x:
                lower, upper = _pow10(lower), _pow10(upper)
            x, y = self.buffer.snapshotWindow(lower, upper, padding=0)[0]
        elif (self._dataset is not None
              and (state := self.buffer.state()).generation == self._displayedGeneration
              and self._dataset.x.size == state.retained):
            # Auto-range can use the full, owned snapshot from this refresh.
            x, y = self._dataset.x, self._dataset.y
        else:
            x, y = self.buffer.snapshot()
        if log_x or log_y:
            dataset = PlotDataset(x, y)
            dataset.applyLogMapping(self.opts['logMode'])
            x, y = dataset.x, dataset.y
        bounds = self.curve._dataBoundsForData(x, y, ax, frac, orthoRange)
        return (None, None) if bounds[0] is not None and np.isnan(bounds[0]) else bounds

    def _window(self):
        view = self.getViewBox()
        if (not self.opts['clipToView'] or not hasattr(view, 'autoRangeEnabled') or view.autoRangeEnabled()[0]
                or self._fullMapping()):
            return None
        rect = view.viewRect()
        left, right = rect.left(), rect.right()
        if self.opts['logMode'][0]:
            # Ordered, finite x lets a log view select its raw window directly.
            left, right = _pow10(left), _pow10(right)
        ds = self.opts['downsample']
        padding = max(1, ds) if isinstance(ds, int) else 1
        target = view.width() * self.opts['autoDownsampleFactor'] if self.opts['autoDownsample'] else 0
        connect = self.opts['connect']
        pairs = isinstance(connect, str) and connect == 'pairs'
        # Keep the exact width used by auto-downsampling for comparisons after a pan.
        return left, right, padding, target, rect.width(), pairs

    def _sampleIndexOffset(self):
        return 0 if self.opts['fftMode'] else self._windowStart

    def _clipDisplayInput(self):
        return (self._windowKey is None and super()._clipDisplayInput()
                and hasattr(self.getViewBox(), 'autoRangeEnabled'))

    def _clipDisplayRange(self, x, left, right, sample_count, padding):
        if not self.opts['logMode'][0] or self.opts['fftMode'] or self.opts['phasemapMode']:
            return super()._clipDisplayRange(x, left, right, sample_count, padding)
        # Log mapping turns the nonpositive prefix of the ordered X array into NaNs.
        first = bisect_right(self._dataset.x, 0, hi=sample_count)
        return (
            max(first, bisect_left(x, left, lo=first, hi=sample_count) - padding),
            bisect_right(x, right, lo=first, hi=sample_count) + padding,
        )

    def _updateStream(self, styleUpdate, *, refresh=False):
        key = self._window()
        if self._displayedGeneration is not None and key == self._windowKey:
            if not refresh or self.buffer.state().generation == self._displayedGeneration:
                return False
        dataset = self._dataset
        if key is None:
            (x, y), state = self.buffer.snapshotWithState()
            left = 0
        else:
            cached = None if dataset is None else (self._displayedGeneration, dataset.x, dataset.y)
            (x, y), state, left = self.buffer._snapshotWindow(
                *key[:4], previous=cached, align=2 if key[5] else 1)
            if self.opts['logMode'][0] and x.size and x[0] <= 0:
                # Padding must not reach the nonpositive prefix, which has no log coordinate.
                first = int(x.searchsorted(0.0, 'right'))
                first += first % 2 if key[5] else 0
                x, y, left = x[first:], y[first:], left + first
        previous = (self._windowKey, self._dataset, self._datasetMapped, self._datasetDisplay, self._windowStart)
        self._windowKey = key
        # Absolute sample index of x[0], counted since the last buffer clear.
        self._windowStart = state.expired + left
        if dataset is None or x is not dataset.x:
            self._dataset = PlotDataset(x, y, xAllFinite=True) if x.size else None
            self._datasetMapped = None
        self._datasetDisplay = None
        try:
            if state.retained == 0 and previous[1] is not None:
                self.curve.clear()
                self.scatter.clear()
            super().updateItems(styleUpdate)
        except Exception:
            (self._windowKey, self._dataset, self._datasetMapped, self._datasetDisplay,
             self._windowStart) = previous
            raise
        self._displayedGeneration = state.generation
        return True

    def refresh(self):
        """Refresh from retained data on the GUI thread. Return whether it updated."""
        if QtCore.QThread.currentThread() != self.thread():
            raise RuntimeError('refresh must be called on the GUI thread')
        if not self._updateStream(styleUpdate=False, refresh=True):
            return False
        self.informViewBoundsChanged()
        self.sigPlotChanged.emit(self)
        return True

    def updateItems(self, styleUpdate=True):
        previous = self._displayedGeneration
        if previous is None or not self._updateStream(styleUpdate):
            super().updateItems(styleUpdate)
        if self._displayedGeneration != previous:
            self.informViewBoundsChanged()
            self.sigPlotChanged.emit(self)

    @QtCore.Slot(object, object)
    @QtCore.Slot(object, object, object)
    def viewRangeChanged(self, vb=None, ranges=None, changed=None):
        if (changed is not None and changed[0] and not changed[1]
                and self._windowKey is not None and self._datasetDisplay is not None):
            key = self._window()
            x = self._dataset.x
            if (key is not None and key[2:] == self._windowKey[2:]
                    and key[0] <= x[0] and x[-1] <= key[1]):
                state = self.buffer.state()
                if state.generation == self._displayedGeneration and state.retained == x.size:
                    # The translated viewport still shows the same samples at the same scale.
                    self._windowKey = key
                    return
        super().viewRangeChanged(vb, ranges, changed)

    @QtCore.Slot()
    def viewTransformChanged(self):
        super().viewTransformChanged()
        if self._displayedGeneration is not None and self._window() != self._windowKey:
            self.updateItems(styleUpdate=False)
