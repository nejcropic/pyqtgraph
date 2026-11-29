"""Bounded storage for streaming plots."""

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

    A successful nonempty batch advances the generation once. Expired counts
    samples discarded by the retention limit, including the prefix of oversized
    batches. Acquisition loss upstream of this buffer requires source sequence
    information and cannot be inferred from these counts.

    Input arrays must stay stable for the duration of :meth:`extend`.
    Storage uses 16 bytes per retained slot, plus 16 bytes per copied sample
    in each independently owned snapshot.
    """

    def __init__(self, capacity):
        self._capacity = self._size_arg(capacity, 'capacity', 1)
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
        if np.iscomplexobj(x) or np.iscomplexobj(y):
            raise TypeError('x and y must be real')
        x, y = x.astype(np.float64, copy=False), y.astype(np.float64, copy=False)
        count = len(x)
        if count == 0:
            return

        with self._lock:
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

    def _copy(self, start, size):
        tail = min(size, self.capacity - start)
        x, y = np.empty(size), np.empty(size)
        x[:tail], y[:tail] = self._data[:, start:start + tail]
        x[tail:], y[tail:] = self._data[:, :size - tail]
        return x, y
