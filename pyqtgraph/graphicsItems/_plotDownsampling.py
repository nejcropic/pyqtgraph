"""Reduction of plot samples and step edges."""

import numpy as np


def _reduceRun(x, y, factor, method, center, offset=0):
    """Reduce one connected finite run, including incomplete first and last bins.

    Bins start at multiples of `factor` in absolute sample index, where `offset`
    is the absolute index of ``y[0]``. Fixed bin edges keep the reduced curve
    unchanged when a window over the same samples starts at another index.
    """
    if len(y) <= 1:
        return x, y
    head = -offset % factor
    if 0 < head < len(y):
        # Reduce the partial bin before the first absolute bin edge on its own.
        first_x, first_y = _reduceRun(x[:head + center], y[:head], factor, method, center)
        rest_x, rest_y = _reduceRun(x[head:], y[head:], factor, method, center)
        return np.r_[first_x[:len(first_x) - center], rest_x], np.r_[first_y, rest_y]
    starts = np.arange(0, len(y), factor)
    if method == 'subsample':
        return (x[::factor] if not center else np.r_[x[starts], x[-1]]), y[::factor]

    complete, remainder = divmod(len(y), factor)
    bins = y[:complete * factor].reshape(complete, factor)
    if method == 'mean':
        reduced = bins.mean(axis=1)
        if remainder:
            reduced = np.append(reduced, y[-remainder:].mean())
        if center:
            return np.r_[x[starts], x[-1]], reduced
        return x[starts + np.minimum(factor, len(y) - starts) // 2], reduced

    minima = bins.argmin(axis=1)
    maxima = bins.argmax(axis=1)
    if remainder:
        minima = np.append(minima, y[-remainder:].argmin())
        maxima = np.append(maxima, y[-remainder:].argmax())
    indices = np.empty(2 * len(starts), dtype=np.intp)
    indices[::2] = starts + np.minimum(minima, maxima)
    indices[1::2] = starts + np.maximum(minima, maxima)
    distinct = minima != maxima
    keep = slice(None)
    if not distinct.all():
        keep = np.ones(indices.size, dtype=bool)
        keep[1::2] = distinct
    selected = indices[keep]
    values = y[selected]
    if center:
        # A centered step starts at the bin edge, even if its first extremum is later.
        indices[::2] = starts
        return np.r_[x[indices[keep]], x[-1]], values
    return x[selected], values


def reducePlotData(x, y, factor, method, step, mode, connect, x_finite, y_finite, offset=0):
    """Reduce bins within each connected run and preserve breaks between runs.

    `offset` is the absolute sample index of ``y[0]`` and fixes the bin edges.
    """
    if (isinstance(mode, str) and mode == 'pairs') or not len(y):
        return x, y, connect
    if method not in ('subsample', 'mean', 'peak'):
        return x, y, connect
    center = step == 'center'
    if isinstance(mode, str) and mode == 'all' and method == 'subsample':
        return (*_reduceRun(x, y, factor, method, center, offset), connect)
    valid = True if x_finite else np.isfinite(x)
    if not y_finite:
        y_valid = np.isfinite(y)
        if center and not x_finite:
            valid = valid[:-1] & valid[1:]
        valid = valid & y_valid
    elif center and not x_finite:
        valid = valid[:-1] & valid[1:]
    all_valid = np.all(valid)
    connected = connect is None or np.all(connect[:-1])
    if all_valid and connected:
        out_x, out_y = _reduceRun(x, y, factor, method, center, offset)
        if connect is not None:
            last = connect[-1]
            connect = np.ones(len(out_y), dtype=bool)
            connect[-1] = last
        return out_x, out_y, connect
    if step:
        # Keep exact interval geometry at step discontinuities.
        return x, y, connect
    if isinstance(mode, str) and mode == 'all':
        return (*_reduceRun(x[valid], y[valid], factor, method, False), None)

    edges = np.ones(len(y) - 1, dtype=bool) if connect is None else connect[:-1].astype(bool)
    if not all_valid:
        edges &= valid[:-1] & valid[1:]
    cuts = np.flatnonzero(~edges) + 1
    if len(cuts) > len(y) // 4 and len(cuts) > 256:
        # Dense breaks already leave little room for reduction.
        return x, y, np.r_[edges, False]
    starts = np.r_[0, cuts]
    ends = np.r_[cuts, len(y)]
    chunks_x, chunks_y = [], []
    for begin, end in zip(starts, ends):
        if all_valid or valid[begin]:
            # Later runs start at fixed gaps; only the first run moves with a clip window.
            out_x, out_y = _reduceRun(x[begin:end], y[begin:end], factor, method, False, 0 if begin else offset)
            chunks_x.append(out_x)
            chunks_y.append(out_y)
    if not chunks_y:
        return x, y, np.zeros(len(y), dtype=bool)
    out_x, out_y = np.concatenate(chunks_x), np.concatenate(chunks_y)
    out_connect = np.ones(len(out_y), dtype=bool)
    out_connect[np.cumsum([len(chunk) for chunk in chunks_y])[:-1] - 1] = False
    out_connect[-1] = connect[-1] if connect is not None else True
    return out_x, out_y, out_connect
