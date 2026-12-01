from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import numpy as np
import pytest

from pyqtgraph.streaming import StreamingBuffer


def test_ring_wrap_overflow_and_snapshot_ownership():
    ring = StreamingBuffer(4)
    ring.extend([0, 1, 2], [10, 11, 12])
    old_x, old_y = ring.snapshot()
    ring.extend([3, 4], [13, 14])
    x, y = ring.snapshot(limit=3)
    np.testing.assert_array_equal(x, [2, 3, 4])
    np.testing.assert_array_equal(y, [12, 13, 14])
    assert x.flags.owndata and y.flags.owndata
    x[:] = -1
    ring.extend(np.arange(5, 12), np.arange(15, 22))
    np.testing.assert_array_equal(ring.snapshot(), [range(8, 12), range(18, 22)])
    np.testing.assert_array_equal(old_x, [0, 1, 2])
    np.testing.assert_array_equal(old_y, [10, 11, 12])
    assert tuple(ring.state()) == (3, 4, 8)
    ring.extend([], [])
    assert tuple(ring.state()) == (3, 4, 8)
    assert all(axis.size == 0 for axis in ring.snapshot(limit=0))


@pytest.mark.parametrize('capacity', [0, -1, True, 3.5])
def test_invalid_capacity(capacity):
    with pytest.raises((ValueError, TypeError)):
        StreamingBuffer(capacity)


def test_invalid_batches_and_limits_are_atomic():
    ring = StreamingBuffer(2)
    ring.extend([1, 2], [3, 4])
    for x, y in [
        ([5, 6], [7]), ([[5, 6]], [7, 8]), (5, [7]),
        ([5, 6], [7, 'bad']), ([5, 6], np.array([7, 8j])),
        ([5, 6], np.array([7, np.complex128(8j)], dtype=object)),
        (['bad', 5, 6], [7, 8, 9]),
    ]:
        with pytest.raises((ValueError, TypeError)):
            ring.extend(x, y)
    for limit in [-1, 1.5, True]:
        with pytest.raises((ValueError, TypeError)):
            ring.snapshot(limit=limit)
    assert tuple(ring.state()) == (1, 2, 0)
    np.testing.assert_array_equal(ring.snapshot(), [[1, 2], [3, 4]])


def test_concurrent_ingestion_and_snapshots():
    ring = StreamingBuffer(127)

    def produce():
        for i in range(600):
            x = np.arange(i * 19, (i + 1) * 19)
            ring.extend(x, -x)

    with ThreadPoolExecutor(max_workers=1) as pool:
        writer = pool.submit(produce)
        for _ in range(600):
            x, y = ring.snapshot()
            np.testing.assert_array_equal(y, -x)
            np.testing.assert_array_equal(np.diff(x), np.ones(max(0, len(x) - 1)))
        writer.result()
    assert tuple(ring.state()) == (600, 127, 600 * 19 - 127)


def test_batch_ingestion_sustains_acquisition_budget():
    ring = StreamingBuffer(1_000_000)
    x = np.arange(400, dtype=np.float64)
    started = perf_counter()
    for _ in range(2500):
        ring.extend(x, x)
    # One million values represent 50 seconds at the target acquisition rate.
    assert perf_counter() - started < 5
    assert ring.state().retained == 1_000_000


def test_streaming_curve_manual_refresh_and_pan(qtbot, tmp_path):
    import pyqtgraph as pg
    from pyqtgraph.exporters import CSVExporter

    plot = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(plot)
    plot.disableAutoRange()
    plot.setXRange(90, 100, padding=0)
    curve = pg.StreamingPlotDataItem(1000)
    plot.addItem(curve)
    curve.setClipToView(True)
    plot.show()
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(curve.buffer.extend, np.arange(200), -np.arange(200)).result()
        with pytest.raises(RuntimeError, match='GUI thread'):
            pool.submit(curve.refresh).result()
    assert curve.displayedGeneration is None
    assert curve.refresh()
    assert not curve.refresh()
    assert curve.displayedGeneration == 1
    x, y = curve.getData()
    assert len(x) < 20 and x[0] < 90 <= x[-1]
    np.testing.assert_array_equal(y, -x)
    np.testing.assert_array_equal(curve.getOriginalDataset()[0], np.arange(200))
    assert curve.dataBounds(0) == (0, 199)
    assert plot._samplesFor(curve).nearest(2.1) == (2, -2)
    path = tmp_path / 'history.csv'
    CSVExporter(plot.getPlotItem()).export(str(path))
    np.testing.assert_array_equal(
        np.loadtxt(path, delimiter=',', skiprows=1), np.column_stack((np.arange(200), -np.arange(200)))
    )
    plot.autoRange(padding=0)
    lower, upper = plot.getViewBox().viewRange()[0]
    assert lower <= 0 and upper >= 199
    plot.setXRange(10, 20, padding=0)
    assert curve.getData()[0][0] < 10
    curve.buffer.extend(np.arange(200, 1200), -np.arange(200, 1200))
    assert curve.displayedGeneration == 1
    np.testing.assert_array_equal(y, -x)
    assert curve.refresh()
    assert curve.displayedGeneration == 2


def test_streaming_window_search_across_wrap_and_validation():
    ring = StreamingBuffer(8, ordered=True)
    ring.extend(np.arange(6), -np.arange(6))
    ring.extend(np.arange(6, 11), -np.arange(6, 11))
    (x, y), state = ring.snapshotWindow(6, 9)
    np.testing.assert_array_equal(x, [5, 6, 7, 8, 9, 10])
    np.testing.assert_array_equal(y, -x)
    assert state.generation == 2
    for invalid in [[11, 10], [9, 11], [11, np.nan], [np.inf]]:
        with pytest.raises(ValueError, match='ordered'):
            ring.extend(invalid, invalid)
    assert ring.state() == state


def test_streaming_view_keeps_duplicate_samples_at_right_edge(qtbot):
    import pyqtgraph as pg

    plot = pg.PlotWidget()
    qtbot.addWidget(plot)
    plot.disableAutoRange()
    plot.setXRange(0, 1, padding=0)
    curve = pg.StreamingPlotDataItem(12)
    plot.addItem(curve)
    curve.setClipToView(True)
    curve.buffer.extend([0, 1, 1, 1, 2], [0, 1, 2, 3, 4])
    curve.refresh()
    np.testing.assert_array_equal(curve.getData()[1], [0, 1, 2, 3, 4])


def test_widget_scheduler_pause_restart_and_independence(qtbot):
    import pyqtgraph as pg
    from pyqtgraph.Qt import QtCore

    plots = [pg.PlotWidget(toolbar=True), pg.PlotWidget()]
    qtbot.addWidget(plots[1])
    curves = []
    for plot in plots:
        plot.disableAutoRange()
        curve = pg.StreamingPlotDataItem(10)
        plot.addItem(curve)
        curve.buffer.extend([0, 1], [1, 2])
        curves.append(curve)
        plot.show()
    first, second = plots
    a, b = curves
    second.setXLink(first)
    first.startStreaming(60)
    qtbot.waitUntil(lambda: a.displayedGeneration == 1)
    assert b.displayedGeneration is None
    second.startStreaming(30)
    qtbot.waitUntil(lambda: b.displayedGeneration == 1)
    first.pauseStreaming()
    a.buffer.extend([2], [3])
    b.buffer.extend([2], [3])
    qtbot.waitUntil(lambda: b.displayedGeneration == 2)
    assert a.displayedGeneration == 1
    first.resumeStreaming()
    qtbot.waitUntil(lambda: a.displayedGeneration == 2)
    first.stopStreaming()
    a.buffer.extend([3], [4])
    with pytest.raises(RuntimeError, match='startStreaming'):
        first.resumeStreaming()
    first.startStreaming(60)
    qtbot.waitUntil(lambda: a.displayedGeneration == 3)
    destroyed = []
    first.destroyed.connect(lambda: destroyed.append(True))
    first.close()
    first.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    assert destroyed
    b.buffer.extend([3], [4])
    qtbot.waitUntil(lambda: b.displayedGeneration == 3)


def test_region_statistics_read_only_requested_stream_interval(qtbot, monkeypatch):
    import pyqtgraph as pg

    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    widget.disableAutoRange()
    curve = pg.StreamingPlotDataItem(100, name='history')
    widget.addItem(curve)
    x = np.arange(80)
    y = x.astype(float)
    y[12] = np.nan
    curve.buffer.extend(x, y)

    def full_snapshot():
        raise AssertionError('a finite linear interval can be selected inside the ring')

    monkeypatch.setattr(curve, 'getOriginalDataset', full_snapshot)
    stats = widget._plotResults._curveStats(curve, 10, 14)
    assert 'n ' in stats and '= 4' in stats
    assert '= 10' in stats and '= 14' in stats
