from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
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


@pytest.mark.parametrize('batches', [[], [[0, 1]], [[0, 1, 2], [3, 4]]])
def test_clear_reuses_storage_and_starts_a_new_history(batches):
    ring = StreamingBuffer(3, ordered=True)
    storage = ring._data
    for batch in batches:
        ring.extend(batch, batch)
    previous, state = ring.snapshotWithState()

    ring.clear()
    assert ring._data is storage
    assert ring.capacity == 3
    assert ring.state() == (state.generation + 1, 0, 0)
    assert ring.latestX() is None
    assert all(axis.size == 0 for axis in ring.snapshot())
    assert all(axis.size == 0 for axis in ring.snapshotWindow(-10, 10)[0])

    ring.extend([-2, -1], [4, 5])
    assert ring.state() == (state.generation + 2, 2, 0)
    np.testing.assert_array_equal(ring.snapshot(), [[-2, -1], [4, 5]])
    history = [sample for batch in batches for sample in batch][-3:]
    np.testing.assert_array_equal(previous, [history, history])


def test_clear_serializes_with_active_producer():
    ring = StreamingBuffer(2, ordered=True)

    def append(ready):
        ready.wait(timeout=5)
        ring.extend([2, 3], [20, 30])

    with ThreadPoolExecutor(max_workers=1) as worker:
        for _ in range(20):
            ring.clear()
            ring.extend([1], [10])
            generation = ring.state().generation
            ready = Barrier(2)
            pending = worker.submit(append, ready)
            ready.wait(timeout=5)
            ring.clear()
            pending.result(timeout=5)
            (x, y), state = ring.snapshotWithState()
            assert state == (generation + 2, len(x), 0)
            assert x.tolist() in ([], [2, 3])
            np.testing.assert_array_equal(y, x * 10)


@pytest.mark.parametrize('scheduler', ['running', 'paused', 'stopped'])
@pytest.mark.parametrize('shared', [False, True], ids=['widget', 'shared-layout'])
def test_streaming_buffer_clear_refreshes_plot_and_measurements(qtbot, scheduler, shared):
    import pyqtgraph as pg
    from pyqtgraph.widgets._plotRegionStats import _PlotRegionStats

    if shared:
        if not hasattr(pg.GraphicsLayoutWidget, 'startStreaming'):
            pytest.skip('the shared scheduler is available on develop')
        widget = pg.GraphicsLayoutWidget()
        plot = widget.addPlot()
    else:
        widget = pg.PlotWidget()
        plot = widget.getPlotItem()
    qtbot.addWidget(widget)
    curve = pg.StreamingPlotDataItem(4, symbol='o')
    plot.addItem(curve)
    plot.plot([-4, -3], [-5, -4])
    measurements = _PlotRegionStats(plot, widget)
    widget.startStreaming(60)
    if scheduler == 'paused':
        widget.pauseStreaming()
    elif scheduler == 'stopped':
        widget.stopStreaming()

    buffer = curve.buffer

    def sync():
        if scheduler == 'running':
            qtbot.waitUntil(lambda: curve.displayedGeneration == buffer.state().generation)
        else:
            assert curve.refresh()
        plot.getViewBox().updateAutoRange()

    with ThreadPoolExecutor(max_workers=1) as worker:
        for x in ([20, 21], [10, 11]):
            worker.submit(buffer.extend, x, x).result()
            sync()
            np.testing.assert_array_equal(curve.getData(), [x, x])
            assert plot.viewRange()[1][1] >= x[-1]
            assert measurements._curveStats(curve, *x).splitlines()[0].split() == ['n', '=', '2']

            with qtbot.waitSignal(curve.sigPlotChanged):
                worker.submit(buffer.clear).result()
                sync()
            assert curve.buffer is buffer
            assert curve.getData() == curve.curve.getData() == (None, None)
            assert not len(curve.scatter.getData()[0])
            assert curve.dataBounds(1) == (None, None)
            assert plot.viewRange()[1][1] < 0
            assert measurements._curveStats(curve, *x) == 'n = 0'
            assert not curve.refresh()


def test_streaming_item_clear_keeps_buffer_history(qtbot):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    curve = pg.StreamingPlotDataItem(4)
    widget.addItem(curve)
    curve.buffer.extend([1, 2], [3, 4])
    assert curve.refresh()
    curve.clear()
    assert curve.getData() == (None, None)
    assert curve.refresh()
    np.testing.assert_array_equal(curve.getData(), [[1, 2], [3, 4]])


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
    assert curve.dataBounds(1) == (-199, 0)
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


def test_streaming_auto_range_reuses_current_full_snapshot(qtbot, monkeypatch):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    curve = pg.StreamingPlotDataItem(3)
    widget.addItem(curve)
    curve.buffer.extend([1, 2, 3], [10, 20, 30])
    assert curve.refresh()

    calls = []
    snapshot = curve.buffer.snapshot

    def counted_snapshot():
        calls.append(True)
        return snapshot()

    monkeypatch.setattr(curve.buffer, 'snapshot', counted_snapshot)
    widget.getViewBox().updateAutoRange()
    assert widget.viewRange()[1][0] <= 10
    assert widget.viewRange()[1][1] >= 30
    assert not calls

    # Bounds still see the latest retained samples between GUI refreshes.
    curve.buffer.extend([4], [40])
    assert curve.dataBounds(1) == (20, 40)
    assert not calls  # the full-history y range is read from the ring without a copy


@pytest.mark.parametrize('shared', [False, True], ids=['widgets', 'shared-layout'])
def test_linked_streaming_refresh_preserves_bounds_and_measurements(qtbot, monkeypatch, shared):
    import pyqtgraph as pg
    from pyqtgraph.Qt import QtWidgets
    from pyqtgraph.widgets._plotRegionStats import _PlotRegionStats

    if shared:
        if not hasattr(pg.GraphicsLayoutWidget, 'startStreaming'):
            pytest.skip('the shared scheduler is available on develop')
        host = pg.GraphicsLayoutWidget()
        views = [host]
        plots = [host.addPlot(row=row, col=0) for row in range(2)]
    else:
        host = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(host)
        views = [pg.PlotWidget() for _ in range(2)]
        for view in views:
            layout.addWidget(view)
        plots = [view.getPlotItem() for view in views]
    qtbot.addWidget(host)
    host.resize(640, 480)
    plots[1].setXLink(plots[0])
    curves = [pg.StreamingPlotDataItem(8) for _ in plots]
    for plot, curve in zip(plots, curves):
        plot.addItem(curve)
        curve.setClipToView(True)
        curve.buffer.extend(np.arange(8), np.arange(8))
    with qtbot.waitExposed(host):
        host.show()
    for view in views:
        view.startStreaming(1)

    leader = curves[0]
    full_snapshot = leader.buffer.snapshot
    copies = []

    def counted_snapshot():
        copies.append(True)
        return full_snapshot()

    monkeypatch.setattr(leader.buffer, 'snapshot', counted_snapshot)
    measurements = _PlotRegionStats(plots[1], host)
    with ThreadPoolExecutor(max_workers=1) as worker:
        for start in (8, 12):
            batch = np.arange(start, start + 4)
            for curve in curves:
                worker.submit(curve.buffer.extend, batch, batch).result()
            for view in views:
                view._streamingTimer.timeout.emit()
            for plot in plots:
                plot.getViewBox().prepareForPaint()

            for plot, curve in zip(plots, curves):
                assert curve.displayedGeneration == start // 4
                lower, upper = plot.viewRange()[1]
                assert lower <= start - 4 < start + 3 <= upper
                x, y = curve.getData()
                np.testing.assert_array_equal(x, y)
                assert x[-1] == start + 3
            assert plots[1].getViewBox().linkedView(0) is plots[0].getViewBox()
            np.testing.assert_allclose(plots[1].viewRange()[0], plots[0].viewRange()[0])
            stats = measurements._curveStats(curves[1], start, start + 3).splitlines()
            assert [line.split() for line in stats[:3]] == [
                ['n', '=', '4'], ['min', '=', str(start)], ['max', '=', str(start + 3)],
            ]
    assert not copies


def test_streaming_reuses_full_window_on_pan_and_auto_range(qtbot, monkeypatch):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    widget.setXRange(-10, 20, padding=0)
    curve = pg.StreamingPlotDataItem(8)
    widget.addItem(curve)
    curve.setClipToView(True)
    curve.buffer.extend(np.arange(12), np.arange(12))
    assert curve.refresh()
    snapshot = curve.buffer._copy
    copied_sizes = []

    def counted_copy(start, size):
        copied_sizes.append(size)
        return snapshot(start, size)

    monkeypatch.setattr(curve.buffer, '_copy', counted_copy)
    displayed = curve._datasetDisplay
    widget.setXRange(-9, 21, padding=0)
    assert curve.dataBounds(1) == (4, 11)
    np.testing.assert_array_equal(curve.getData(), [np.arange(4, 12)] * 2)
    assert not copied_sizes
    assert curve._datasetDisplay is displayed

    widget.setXRange(-9, 25, padding=0)
    assert curve._datasetDisplay is not displayed
    assert not copied_sizes

    widget.setXRange(6, 8, padding=0)
    np.testing.assert_array_equal(curve.getData(), [np.arange(5, 10)] * 2)
    assert curve.dataBounds(1) == (4, 11)
    assert copied_sizes == [5]  # y bounds of the full history need no copy

    curve.buffer.extend([12], [20])
    assert curve.dataBounds(1) == (5, 20)
    widget.setXRange(-9, 21, padding=0)
    x, y = curve.getData()
    np.testing.assert_array_equal(x, np.arange(5, 13))
    assert y[-1] == 20

    curve.buffer.extend([13], [22])
    widget.setXRange(-8, 22, padding=0)
    x, y = curve.getData()
    np.testing.assert_array_equal(x, np.arange(6, 14))
    assert y[-1] == 22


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


def test_streaming_log_x_clips_to_positive_samples(qtbot):
    import pyqtgraph as pg

    plot = pg.PlotWidget()
    qtbot.addWidget(plot)
    plot.disableAutoRange()
    plot.setLogMode(x=True)
    plot.setXRange(0, 2, padding=0)
    curve = pg.StreamingPlotDataItem(20)
    plot.addItem(curve)
    curve.setClipToView(True)
    raw_x = np.r_[np.arange(-9, 1), [1, 10, 100, 100, 1000, 10000]]
    curve.buffer.extend(raw_x, np.arange(len(raw_x)))
    assert curve.refresh()
    np.testing.assert_array_equal(curve.getData(), [[0, 1, 2, 2, 3], [10, 11, 12, 13, 14]])
    plot.setXRange(3, 4, padding=0)
    np.testing.assert_array_equal(curve.getData(), [[2, 3, 4], [13, 14, 15]])
    curve.setSubtractMeanMode(True)
    plot.setXRange(0, 2, padding=0)
    np.testing.assert_array_equal(curve.getData()[0], [0, 1, 2, 2, 3])
    np.testing.assert_array_equal(curve.getOriginalDataset()[0], raw_x)


@pytest.mark.parametrize('clip', [False, True])
def test_streaming_manual_refresh_in_graphics_view(qtbot, clip):
    import pyqtgraph as pg

    view = pg.GraphicsView()
    qtbot.addWidget(view)
    curve = pg.StreamingPlotDataItem(3, clipToView=clip)
    view.addItem(curve)
    curve.buffer.extend([1, 2], [4, 5])
    assert curve.refresh()
    np.testing.assert_array_equal(curve.getData(), [[1, 2], [4, 5]])


@pytest.mark.parametrize(('option', 'values'), [
    ('symbol', ['o', 't']), ('symbolSize', np.array([4, 8])),
    ('symbolPen', ['r', 'g']), ('symbolBrush', ['r', 'g']), ('data', [1, 2]),
])
def test_streaming_rejects_per_sample_symbol_options(qtbot, option, values):
    import pyqtgraph as pg

    with pytest.raises(ValueError, match=option):
        pg.StreamingPlotDataItem(3, **{option: values})


def test_streaming_symbol_style_stays_valid_after_append(qtbot):
    import pyqtgraph as pg

    curve = pg.StreamingPlotDataItem(3, symbol='o', symbolSize=4)
    curve.buffer.extend([1, 2], [4, 5])
    assert curve.refresh()
    with pytest.raises(ValueError, match='symbolSize'):
        curve.setSymbolSize([4, 8])
    with pytest.raises(ValueError, match='symbol'):
        curve.setSymbol(['o', 't'])
    curve.buffer.extend([3], [6])
    assert curve.refresh()
    assert len(curve.scatter.points()) == 3


def test_streaming_retries_failed_refresh(qtbot, monkeypatch):
    import pyqtgraph as pg

    curve = pg.StreamingPlotDataItem(3, symbol='o')
    curve.buffer.extend([1, 2], [4, 5])
    assert curve.refresh()
    curve.buffer.extend([3], [6])

    def fail_update(**kwargs):
        raise RuntimeError('test display update failure')

    with monkeypatch.context() as patch:
        patch.setattr(curve.scatter, 'setData', fail_update)
        with pytest.raises(RuntimeError, match='test display update failure'):
            curve.refresh()
    assert curve.displayedGeneration == 1
    np.testing.assert_array_equal(curve.getData(), [[1, 2], [4, 5]])
    assert curve.refresh()
    assert curve.displayedGeneration == 2
    assert len(curve.scatter.points()) == 3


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


@pytest.mark.parametrize('shared', [False, True], ids=['widget', 'shared-layout'])
def test_scheduler_skips_views_hidden_after_display(qtbot, shared):
    import pyqtgraph as pg

    widget = pg.GraphicsLayoutWidget() if shared else pg.PlotWidget()
    qtbot.addWidget(widget)
    plot = widget.addPlot() if shared else widget.getPlotItem()
    curve = pg.StreamingPlotDataItem(8)
    plot.addItem(curve)
    buffer = curve.buffer
    buffer.extend([0, 1], [0, 1])
    widget.startStreaming(1)
    timer = widget._streamingTimer
    timer.timeout.emit()
    assert curve.displayedGeneration == buffer.state().generation  # never shown: offscreen use
    widget.show()
    widget.hide()
    buffer.extend([2], [2])
    timer.timeout.emit()
    assert curve.displayedGeneration == buffer.state().generation - 1
    widget.show()
    timer.timeout.emit()
    assert curve.displayedGeneration == buffer.state().generation


def test_streaming_y_bounds_skip_invalid_samples_across_wraparound():
    from pyqtgraph.streaming import StreamingBuffer

    ring = StreamingBuffer(5, ordered=True)
    assert ring._yBounds() == (None, None)
    ring.extend([0, 1, 2], [np.nan, np.nan, np.nan])
    assert ring._yBounds() == (None, None)
    ring.extend([3, 4, 5, 6], [np.inf, -3, 7, -np.inf])  # wraps around the ring
    assert ring._yBounds() == (-3, 7)
    x, y = ring.snapshot()
    finite = y[np.isfinite(y)]
    assert ring._yBounds() == (finite.min(), finite.max())


def test_scrolling_peak_envelope_is_stable_across_wraparound(qtbot):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    widget.resize(400, 200)
    widget.disableAutoRange()
    curve = pg.StreamingPlotDataItem(30_000)
    widget.addItem(curve)
    curve.setClipToView(True)
    curve.setDownsampling(auto=True, method='peak')

    def samples(start, count):
        i = np.arange(start, start + count, dtype=float)
        return i, np.sin(2 * np.pi * i / 20) + np.sin(i / 700)

    count, frames = 0, []
    for batch in (30_000, 1234, 1234, 977, 1234):  # the ring wraps after the first frame
        curve.buffer.extend(*samples(count, batch))
        count += batch
        widget.setXRange(count - 20_000, count, padding=0)
        curve.refresh()
        assert curve.displayedGeneration == curve.buffer.state().generation
        x, y = curve.getData()
        frames.append({(px, py) for px, py in zip(x, y) if count - 15_000 < px < count - 6_000})
    assert curve.buffer.state().expired > 0
    for first, second in zip(frames[1:], frames[2:]):
        overlap = {point for point in first if point[0] > min(px for px, _ in second)}
        assert len(overlap) > 100 and overlap <= second


@pytest.mark.parametrize('mode', ['log', 'pairs'])
def test_log_x_and_pairs_window_without_full_history_copies(qtbot, monkeypatch, mode):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    widget.disableAutoRange()
    curve = pg.StreamingPlotDataItem(1000, connect='pairs' if mode == 'pairs' else 'all')
    widget.addItem(curve)
    curve.setClipToView(True)
    x = np.arange(1, 1001, dtype=float)
    curve.buffer.extend(x[:-1], np.arange(999.0))
    if mode == 'log':
        widget.setLogMode(x=True)
        widget.setXRange(np.log10(400), np.log10(500), padding=0)
    else:
        widget.setXRange(400.5, 500.5, padding=0)
    assert curve.refresh()
    copy = curve.buffer._copy
    copied = []
    monkeypatch.setattr(curve.buffer, '_copy', lambda start, size: copied.append(size) or copy(start, size))
    curve.buffer.extend([1000], [999])  # expires the oldest sample: pairs keep their retained order
    assert curve.refresh()
    assert copied and max(copied) < 200
    assert curve.dataBounds(0) and curve.dataBounds(1) and max(copied) < 200
    shown_x, shown_y = curve.getData()
    retained_x, retained_y = curve.getOriginalDataset()
    if mode == 'log':
        np.testing.assert_allclose(10 ** shown_x, shown_y + 1)
        assert shown_x[0] <= np.log10(400) and shown_x[-1] >= np.log10(500)
    else:
        start = int(np.flatnonzero(retained_x == shown_x[0])[0])
        assert start % 2 == 0 and shown_x.size % 2 == 0  # same pairs as the full snapshot
        np.testing.assert_array_equal(shown_x, retained_x[start:start + shown_x.size])
        assert shown_x[0] <= 400.5 and shown_x[-1] >= 500.5


def test_log_bounds_skip_nonpositive_samples_without_copies(qtbot, monkeypatch):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    curve = pg.StreamingPlotDataItem(6)
    widget.addItem(curve)
    curve.buffer.extend([-1, 0, 0.1, 1], [5, -2, 0, np.inf])
    curve.buffer.extend([10, 100, 1000], [0.01, 100, np.nan])  # wraps around the ring
    widget.setLogMode(x=True, y=True)
    assert curve.refresh()
    monkeypatch.setattr(curve.buffer, '_copy', lambda *args: pytest.fail('full-history copy'))
    assert curve.dataBounds(0) == pytest.approx((-1, 3))
    assert curve.dataBounds(1) == pytest.approx((-2, 2))
    curve.buffer.clear()
    curve.buffer.extend([-2, -1], [-3, -4])
    assert curve.dataBounds(0) == (None, None) and curve.dataBounds(1) == (None, None)


def test_log_x_orthogonal_bounds_use_a_raw_window(qtbot):
    import pyqtgraph as pg

    widget = pg.PlotWidget()
    qtbot.addWidget(widget)
    curve = pg.StreamingPlotDataItem(10)
    widget.addItem(curve)
    curve.buffer.extend([1, 10, 100, 1000], [4, 1, 9, 2])
    widget.setLogMode(x=True)
    assert curve.refresh()
    assert curve.dataBounds(1, orthoRange=(0.5, 2.5)) == (1, 9)
    assert curve.dataBounds(1, orthoRange=(400, 500)) == (None, None)
