"""Bounded storage for streaming plots."""

import math
from operator import index
from threading import Lock
from typing import NamedTuple

import numpy as np


class StreamingState(NamedTuple):
    """Generation and sample counts captured under the buffer lock."""

    generation: int
    retained: int
    expired: int


class StreamingBuffer:
    """Thread-safe, fixed-capacity history of float64 x/y samples.

    A successful nonempty batch or a :meth:`clear` call advances the generation
    once. Expired counts samples discarded by the retention limit since the
    last clear, including the prefix of oversized batches. Acquisition loss
    upstream of this buffer requires source sequence information and cannot be
    inferred from these counts.

    Input arrays must stay stable for the duration of :meth:`extend`.
    Storage uses 16 bytes per retained slot, plus 16 bytes per copied sample
    in each independently owned snapshot.
    """

    def __init__(self, capacity, *, ordered=False):
        """Require finite, nondecreasing x values when `ordered` is true."""
        self._capacity = self._size_arg(capacity, 'capacity', 1)
        self._ordered = ordered
        self._data = np.empty((2, self._capacity), dtype=np.float64)
        self._size = self._end = self._generation = self._received = 0
        self._lock = Lock()

    @property
    def capacity(self):
        """Maximum number of retained samples."""
        return self._capacity

    @staticmethod
    def _size_arg(value, name, minimum):
        if isinstance(value, (bool, np.bool_)):
            raise TypeError(f'{name} must be an integer')
        value = index(value)
        if value < minimum:
            raise ValueError(f'{name} must be at least {minimum}')
        return value

    def extend(self, x, y):
        """Append a batch of equally sized, one-dimensional real arrays."""
        x, y = np.asarray(x), np.asarray(y)
        if x.ndim != 1 or y.ndim != 1 or x.shape != y.shape:
            raise ValueError('x and y must be one-dimensional and have the same length')
        if any(np.iscomplexobj(axis) or (
            axis.dtype.kind == 'O' and any(isinstance(value, (complex, np.complexfloating)) for value in axis)
        ) for axis in (x, y)):
            raise TypeError('x and y must be real')
        x, y = x.astype(np.float64, copy=False), y.astype(np.float64, copy=False)
        count = len(x)
        if count == 0:
            return
        if self._ordered and (not np.isfinite(x).all() or np.any(x[1:] < x[:-1])):
            raise ValueError('ordered x batches must be finite and nondecreasing')

        with self._lock:
            if self._ordered and self._size and x[0] < self._data[0, self._end - 1]:
                raise ValueError('ordered x must not precede the latest sample')
            if count >= self.capacity:
                self._data[0] = x[-self.capacity:]
                self._data[1] = y[-self.capacity:]
                self._size, self._end = self.capacity, 0
            else:
                tail = min(count, self.capacity - self._end)
                self._data[0, self._end:self._end + tail] = x[:tail]
                self._data[1, self._end:self._end + tail] = y[:tail]
                self._data[0, :count - tail] = x[tail:]
                self._data[1, :count - tail] = y[tail:]
                self._end = (self._end + count) % self.capacity
                self._size = min(self._size + count, self.capacity)
            self._generation += 1
            self._received += count

    def clear(self):
        """Discard retained samples while keeping capacity and storage.

        Every call advances the generation and zeros the retained and expired
        counts. The next batch may restart X at an earlier value. A concurrent
        append is either discarded or retained according to lock order.
        """
        with self._lock:
            self._size = self._end = self._received = 0
            self._generation += 1

    def state(self):
        """Return generation, retained count and expired count atomically."""
        with self._lock:
            return self._state()

    def _state(self):
        return StreamingState(self._generation, self._size, self._received - self._size)

    def snapshot(self, *, limit=None):
        """Copy up to the latest `limit` samples in chronological order."""
        return self.snapshotWithState(limit=limit)[0]

    def snapshotWithState(self, *, limit=None):
        """Return ``((x, y), state)`` from the same instant."""
        if limit is not None:
            limit = self._size_arg(limit, 'limit', 0)
        with self._lock:
            size = self._size if limit is None else min(self._size, limit)
            return self._copy((self._end - size) % self.capacity, size), self._state()

    def latestX(self):
        """Return the most recently appended x value, or None."""
        with self._lock:
            return float(self._data[0, self._end - 1]) if self._size else None

    def _xBounds(self, *, positive=False):
        """Return the first and last retained x, or the first positive x when `positive`."""
        with self._lock:
            if not self._size:
                return np.empty(0)
            start = (self._end - self._size) % self.capacity
            first = start
            if positive:
                tail = min(self._size, self.capacity - start)
                head = self._data[0, start:start + tail]
                index = int(head.searchsorted(0.0, 'right'))
                if index == tail:
                    index += int(self._data[0, :self._size - tail].searchsorted(0.0, 'right'))
                if index == self._size:
                    return np.empty(0)
                first = (start + index) % self.capacity
            return self._data[0, [first, self._end - 1]]

    def _yBounds(self, *, positive=False):
        """Return the finite y range of retained samples without copying them.

        With `positive`, only finite y > 0 count, as for a log axis.
        """
        lows, highs = [], []
        with self._lock:
            start = (self._end - self._size) % self.capacity
            tail = min(self._size, self.capacity - start)
            for part in (self._data[1, start:start + tail], self._data[1, :self._size - tail]):
                if not part.size:
                    continue
                if positive:
                    # The mask costs one byte per sample, against 16 for a snapshot.
                    valid = (part > 0) & (part < math.inf)
                    low = float(part.min(where=valid, initial=math.inf))
                    if low < math.inf:
                        lows.append(low)
                        highs.append(float(part.max(where=valid, initial=-math.inf)))
                    continue
                # fmin/fmax skip NaN without the all-NaN warning of nanmin/nanmax.
                low, high = float(np.fmin.reduce(part)), float(np.fmax.reduce(part))
                if math.isinf(low) or math.isinf(high):
                    part = part[np.isfinite(part)]
                    if not part.size:
                        continue
                    low, high = float(part.min()), float(part.max())
                elif math.isnan(low):
                    continue
                lows.append(low)
                highs.append(high)
        return (min(lows), max(highs)) if lows else (None, None)

    def snapshotWindow(self, lower, upper, *, padding=1):
        """Copy a closed x interval plus up to `padding` neighbors on each side.

        Returns ``((x, y), state)``. Requires an ordered buffer.
        """
        padding = self._size_arg(padding, 'padding', 0)
        if math.isnan(lower) or math.isnan(upper) or lower > upper:
            raise ValueError('invalid x interval')
        if not self._ordered:
            raise ValueError('window snapshots require an ordered buffer')
        return self._snapshotWindow(lower, upper, padding, None)[:2]

    def _snapshotWindow(self, lower, upper, padding, target, *, previous=None, align=1):
        """Return ``((x, y), state, left)``, where `left` indexes the retained samples.

        With `align`, the window starts at a multiple of `align` and holds a
        multiple of `align` samples where the retained samples allow it.
        """
        with self._lock:
            size = self._size
            start = (self._end - size) % self.capacity
            tail = min(size, self.capacity - start)
            first = self._data[0, start:start + tail]
            second = self._data[0, :size - tail]
            if target and size > 1:
                span = float(self._data[0, self._end - 1]) - float(first[0])
                if span > 0:
                    factor = (upper - lower) / span * (size - 1) / target
                    if math.isfinite(factor):
                        padding = max(padding, int(factor))
            # Each physical segment is sorted, and every first-segment x is
            # less than or equal to every second-segment x.
            left = int(first.searchsorted(lower, 'left') + second.searchsorted(lower, 'left'))
            right = int(first.searchsorted(upper, 'right') + second.searchsorted(upper, 'right'))
            left = max(0, left - padding)
            right = min(size, right + padding)
            if align > 1:
                left -= left % align
                right = min(size, right + (right - left) % align)
            # A caller's owned full snapshot also covers this selection.
            if left == 0 and right == size and previous is not None:
                generation, x, y = previous
                if generation == self._generation and x.size == size:
                    return (x, y), self._state(), 0
            return self._copy((start + left) % self.capacity, right - left), self._state(), left

    def _copy(self, start, size):
        tail = min(size, self.capacity - start)
        x, y = np.empty(size), np.empty(size)
        x[:tail], y[:tail] = self._data[:, start:start + tail]
        x[tail:], y[tail:] = self._data[:, :size - tail]
        return x, y
