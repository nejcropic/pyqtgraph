from importlib import import_module

import numpy as np
import pytest

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtWidgets
from tests.ui_testing import mouseDrag, mouseMove


def test_plot_toolbar_is_opt_in(qtbot):
    widget = pg.PlotWidget()
    qtbot.addWidget(widget)

    assert widget.findChild(QtWidgets.QToolBar) is None


def test_incoming_sample_rate_counts_batches_and_stops_cleanly(qtbot, monkeypatch):
    plot_tools = import_module('pyqtgraph.widgets._plotTools')
    now = 10.0
    monkeypatch.setattr(plot_tools, 'monotonic', lambda: now)
    widget = pg.PlotWidget(toolbar=('sample_rate', 'light', 'dark'))
    qtbot.addWidget(widget)
    buffer = pg.StreamingPlotDataItem(2).buffer
    widget.setSampleRateSource(buffer)
    toolbar = widget.findChild(QtWidgets.QToolBar)
    readout = next(action for action in toolbar.actions()
                   if isinstance(action, QtWidgets.QWidgetAction) and action.text().startswith('Incoming'))
    assert toolbar.actions().index(readout) < toolbar.actions().index(widget._toolActions['light'])

    buffer.extend(np.arange(3000), np.arange(3000))
    now += 1.5
    widget._sampleRateTimer.timeout.emit()
    assert readout.text() == 'Incoming: 2 kS/s'
    now += 1.5
    widget._sampleRateTimer.timeout.emit()
    assert readout.text() == 'Incoming: 0 S/s'

    widget.setSampleRateSource(lambda: 0)
    assert readout.text() == 'Incoming: —'
    widget.setSampleRate(1_000_000)
    assert readout.text() == 'Sample rate: 1 MS/s'
    assert not widget._sampleRateTimer.isActive()
    widget.setSampleRateSource(buffer)
    widget.close()
    assert not widget._sampleRateTimer.isActive()


@pytest.mark.parametrize('streaming', [False, True])
def test_sample_rate_uses_original_timestamps_and_updates_stability(qtbot, streaming):
    widget = pg.PlotWidget(toolbar=('sample_rate',))
    qtbot.addWidget(widget)
    curve = pg.StreamingPlotDataItem(5) if streaming else pg.PlotDataItem()
    widget.addItem(curve)
    append = curve.buffer.extend if streaming else curve.setData
    widget.setSampleRateSource(curve, secondsPerUnit=1e-6)
    readout = widget._sampleRateReadout
    assert readout.text() == 'Sample rate: —'

    append([0, 50, 100, 150, 200], np.zeros(5))
    widget._sampleRateTimer.timeout.emit()
    assert readout.text() == 'Sample rate: 20 kS/s'
    assert '50 µs – 50 µs' in readout.toolTip()

    append([250, 300, 375, 400, 450], np.zeros(5))
    widget._sampleRateTimer.timeout.emit()
    assert readout.text() == 'Sample rate: 20 kS/s'
    assert '25 µs – 75 µs' in readout.toolTip()

    append([500, 500, 550, 600, 650], np.zeros(5))
    widget._sampleRateTimer.timeout.emit()
    assert readout.text() == 'Sample rate: —'
    assert 'strictly increasing' in readout.toolTip()


@pytest.mark.parametrize('theme', [None, 'light', 'dark'])
def test_plot_toolbar_buttons_show_icons_with_tooltips(qtbot, theme):
    widget = pg.PlotWidget(toolbar=True, theme=theme)
    qtbot.addWidget(widget)
    toolbar = widget.findChild(QtWidgets.QToolBar)

    assert 32 <= widget.viewportMargins().top() <= 40
    actions = [action for action in toolbar.actions() if action.text()]
    for action, label in zip(actions, (
        'Fit to data', 'Rectangle zoom', 'Crosshair', 'Measure A/B', 'X statistics', 'Results',
        'Export...', 'Light theme', 'Dark theme',
    ), strict=True):
        button = toolbar.widgetForAction(action)
        assert not button.icon().isNull()
        assert button.toolButtonStyle() == QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly
        assert button.toolTip().split('\n')[0].removesuffix(f' ({action.shortcut().toString()})') == label
        assert button.accessibleName() == label


def test_toolbar_switches_viewbox_mouse_mode(qtbot):
    widget = pg.PlotWidget(toolbar=('pan_zoom',), theme='dark')
    qtbot.addWidget(widget)
    widget.show()
    view = widget.getViewBox()
    view.setMouseMode(view.RectMode)
    action = widget._toolActions['pan_zoom']
    button = widget.findChild(QtWidgets.QToolBar).widgetForAction(action)
    assert action.isChecked() and button.isChecked()

    qtbot.mouseClick(button, QtCore.Qt.MouseButton.LeftButton)
    assert view.state['mouseMode'] == view.PanMode
    qtbot.keyClick(button, QtCore.Qt.Key.Key_Space)
    assert view.state['mouseMode'] == view.RectMode

    view.menu.mouseModes[0].trigger()
    assert not action.isChecked() and not button.isChecked()
    widget.setTheme('light')
    assert view.state['mouseMode'] == view.PanMode


@pytest.mark.parametrize('use_factory', [False, True])
def test_fit_to_data(qtbot, use_factory):
    if use_factory:
        widget = pg.plot([0, 10], [0, 20], toolbar=True)
    else:
        widget = pg.PlotWidget(plotItem=pg.PlotItem(), toolbar=True)
        widget.plot([0, 10], [0, 20])
    qtbot.addWidget(widget)
    widget.show()

    toolbar = widget.findChild(QtWidgets.QToolBar)
    assert toolbar is not None
    assert toolbar.isVisible()
    for width, height in [(400, 300), (520, 380)]:
        widget.resize(width, height)
        viewport = widget.viewport()
        assert toolbar.geometry().bottom() + 1 == viewport.geometry().top()
        assert toolbar.width() == viewport.width()
        assert widget.getPlotItem().size() == QtCore.QSizeF(viewport.size())

    button = toolbar.widgetForAction(toolbar.actions()[0])
    assert button.focusPolicy() == QtCore.Qt.FocusPolicy.StrongFocus
    widget.setRange(xRange=(2, 4), yRange=(5, 8), padding=0)
    qtbot.mouseClick(button, QtCore.Qt.MouseButton.LeftButton)
    x_range, y_range = widget.viewRange()
    assert x_range[0] <= 0 and x_range[1] >= 10
    assert y_range[0] <= 0 and y_range[1] >= 20
    assert not any(widget.getViewBox().autoRangeEnabled())

    widget.setRange(xRange=(2, 4), yRange=(5, 8), padding=0)
    qtbot.keyClick(button, QtCore.Qt.Key.Key_Space)
    assert widget.viewRange() == [x_range, y_range]


def test_fit_to_data_covers_full_range_with_clipping(qtbot):
    widget = pg.PlotWidget(toolbar=('fit',))
    qtbot.addWidget(widget)
    x = np.arange(100_000, dtype=float)
    curve = widget.plot(x, x)
    curve.setClipToView(True)
    widget.show()
    widget.setRange(xRange=(10_000, 11_000), yRange=(10_000, 11_000), padding=0)
    assert len(curve.getData()[0]) < x.size

    widget._toolActions['fit'].trigger()
    assert all(lo <= 0 and hi >= x[-1] for lo, hi in widget.viewRange())
    assert curve.opts['clipToView'] and not any(widget.getViewBox().autoRangeEnabled())


def test_crosshair_tracks_view_coordinates(qtbot):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    widget.plot([4, 6], [4, 6])
    widget.resize(500, 300)
    widget.show()

    toolbar = widget.findChild(QtWidgets.QToolBar)
    actions = {action.text(): action for action in toolbar.actions() if action.text()}
    fit, crosshair = actions['Fit to data'], actions['Crosshair']
    readout = toolbar.findChildren(QtWidgets.QLabel)[0]
    assert crosshair.isCheckable() and not crosshair.isChecked()

    view = widget.getViewBox()
    widget.setRange(xRange=(0, 100), yRange=(0, 100), padding=0)
    crosshair.trigger()
    lines = {item.angle: item for item in view.allChildren() if isinstance(item, pg.InfiniteLine)}
    vertical, horizontal = lines[90], lines[0]
    assert not vertical.isVisible() and not horizontal.isVisible()

    position = widget.mapFromScene(view.mapViewToScene(QtCore.QPointF(25, 75)))
    mouseMove(widget, QtCore.QPointF(position))
    assert (widget.lastMousePos - QtCore.QPointF(position)).manhattanLength() <= 2
    scene_pos = widget.viewportTransform().inverted()[0].map(widget.lastMousePos)
    expected = view.mapSceneToView(scene_pos)
    assert vertical.isVisible() and horizontal.isVisible()
    assert vertical.value() == pytest.approx(expected.x())
    assert horizontal.value() == pytest.approx(expected.y())
    assert readout.text() == f'X: {expected.x():.6g}  Y: {expected.y():.6g}'

    fit.trigger()
    x_range, y_range = widget.viewRange()
    assert 3 < x_range[0] <= 4 and 6 <= x_range[1] < 7
    assert 3 < y_range[0] <= 4 and 6 <= y_range[1] < 7
    expected = view.mapSceneToView(scene_pos)
    assert vertical.value() == pytest.approx(expected.x())
    assert horizontal.value() == pytest.approx(expected.y())

    QtWidgets.QApplication.sendEvent(widget.viewport(), QtCore.QEvent(QtCore.QEvent.Type.Leave))
    assert not vertical.isVisible() and not horizontal.isVisible()
    assert readout.text() == ''

    crosshair.trigger()
    assert not any(isinstance(item, pg.InfiniteLine) for item in view.allChildren())
    crosshair.trigger()
    assert crosshair.isChecked()


def test_measurement_cursors(qtbot, monkeypatch):
    monkeypatch.setitem(pg.CONFIG_OPTIONS, 'mouseRateLimit', -1)
    widget = pg.PlotWidget(toolbar=True, theme='light', labels={'bottom': ('Time', 's'), 'left': ('Voltage', 'V')})
    qtbot.addWidget(widget)
    widget.plot([4, 6], [4, 6])
    widget.resize(760, 300)
    widget.show()
    widget.scene().minDragTime = 0
    widget.setRange(xRange=(0, 90), yRange=(0, 30), padding=0)
    view = widget.getViewBox()
    toolbar = widget.findChild(QtWidgets.QToolBar)
    measure = next(action for action in toolbar.actions() if action.text() == 'Measure A/B')
    results = next(action for action in toolbar.actions() if action.text() == 'Results')
    assert measure.isCheckable() and not measure.isChecked()
    assert not results.isEnabled()

    measure.trigger()
    lines = {
        (line.label.format, line.angle): line
        for line in view.allChildren() if isinstance(line, pg.InfiniteLine)
    }
    assert len(lines) == 4
    assert all(line.movable and line.isVisible() for line in lines.values())
    assert lines['A', 90].pen.color().name() == '#d97706'
    assert lines['B', 0].pen.color().name() == '#0d9488'
    assert all(line.pen.style() == QtCore.Qt.PenStyle.DashLine for line in lines.values())
    readout = widget.findChild(QtWidgets.QPlainTextEdit)
    assert not readout.isVisible()
    results.trigger()
    qtbot.waitUntil(readout.isVisible)
    assert widget.viewport().geometry().contains(readout.geometry())
    values = dict(tuple(part.strip() for part in row.split(':', 1))
                  for row in readout.toPlainText().splitlines()[1:])
    assert values['ΔX'] == '30 s'
    assert values['ΔY'] == '10 V'
    assert values['Slope'] == '0.333333 V/s'
    assert values['Reciprocal interval'] == '0.0333333 Hz'
    results.trigger()

    for start, end in [((60, 15), (12, 15)), ((45, 10), (45, 24))]:
        start, end = (
            widget.viewportTransform().map(view.mapViewToScene(QtCore.QPointF(*point)))
            for point in (start, end)
        )
        mouseDrag(widget, start, end, QtCore.Qt.MouseButton.LeftButton)
    bx, ay = lines['B', 90].value(), lines['A', 0].value()
    assert bx == pytest.approx(12, abs=0.25)
    assert ay == pytest.approx(24, abs=0.25)
    results.trigger()
    report = readout.toPlainText()
    assert f'{bx - 30:.6g} s' in report and f'{20 - ay:.6g} V' in report

    toolbar.actions()[0].trigger()
    for lower, upper in widget.viewRange():
        assert 3 < lower <= 4 and 6 <= upper < 7
    assert readout.toPlainText() == report

    measure.trigger()
    assert not any(isinstance(item, pg.InfiniteLine) for item in view.allChildren())
    qtbot.waitUntil(lambda: not readout.isVisible())

    measure.trigger()
    assert len([item for item in view.allChildren() if isinstance(item, pg.InfiniteLine)]) == 4
    results.trigger()
    qtbot.waitUntil(readout.isVisible)
    measurement = widget._measurementLines
    measurement[2].setValue(measurement[0].value())
    assert 'Slope' not in readout.toPlainText()
    assert 'Reciprocal interval' not in readout.toPlainText()


def test_x_statistics_uses_original_samples(qtbot):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    curve = widget.plot([0, 1, 2, 3, 4, 5], [100, 1, 2, float('nan'), 2, 200], name='Sensor')
    curve.setDownsampling(ds=2, method='subsample')
    widget.plot([0, 5], [600, 900], name='Hidden').hide()
    widget.setXRange(0, 5, padding=0)
    widget.resize(620, 300)
    widget.show()

    toolbar = widget.findChild(QtWidgets.QToolBar)
    action = next(action for action in toolbar.actions() if action.text() == 'X statistics')
    assert not action.isChecked()
    action.trigger()
    region, = (item for item in widget.getViewBox().allChildren() if isinstance(item, pg.LinearRegionItem))
    assert region.isVisible() and region.movable
    region.setRegion((1, 4))

    results = next(action for action in toolbar.actions() if action.text() == 'Results')
    report = widget.findChild(QtWidgets.QPlainTextEdit)
    results.trigger()
    assert report.isVisible()
    values = dict(tuple(part.strip() for part in row.split('=', 1))
                  for row in report.toPlainText().splitlines()[3:])
    assert 'Sensor' in report.toPlainText()
    assert values == {'n': '3', 'min': '1', 'max': '2', 'peak-to-peak': '1',
                      'mean': '1.66667', 'RMS': '1.73205', 'Std. dev.': '0.471405',
                      'X at min': '1', 'X at max': '2', 'non-finite': '1 skipped'}
    assert 'Hidden' not in report.toPlainText()

    curve.setData([0, 1, 2, 3, 4, 5], [100, 9, 9, 9, 9, 200])
    qtbot.waitUntil(lambda: 'mean         = 9' in report.toPlainText())
    assert 'n            = 4' in report.toPlainText() and 'mean         = 9' in report.toPlainText()
    widget.autoRange()
    assert widget.viewRange()[0][1] < 6

    region.setRegion((10, 12))
    assert 'n = 0' in report.toPlainText()
    widget.autoRange()
    assert widget.viewRange()[0][1] < 6
    action.trigger()
    assert region.scene() is None


def test_x_statistics_log_axis_and_center_steps(qtbot):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    widget.plot([100, 1, 10], [8, 2, 4], name='Unordered')
    widget.plot([1, 10, 100, 1000], [3, 6, 12], stepMode='center', name='Steps')
    widget.plot([1, 10, 100], [1, 2, 3], name='Offset').setPos(2, 0)
    widget.setLogMode(x=True)
    widget.show()

    toolbar = widget.findChild(QtWidgets.QToolBar)
    next(action for action in toolbar.actions() if action.text() == 'X statistics').trigger()
    region, = (item for item in widget.getViewBox().allChildren() if isinstance(item, pg.LinearRegionItem))
    region.setRegion((0.5, 1.5))
    next(action for action in toolbar.actions() if action.text() == 'Results').trigger()
    _, unordered, steps, offset = widget.findChild(QtWidgets.QPlainTextEdit).toPlainText().split('\n\n')
    assert unordered.startswith('Unordered\nn            = 1\n') and 'mean         = 4\n' in unordered
    assert steps.startswith('Steps\nn            = 2\n') and 'mean         = 4.5\n' in steps
    assert offset == 'Offset\nStatistics unavailable for this transformation.'


def test_select_curves_and_snap_to_original_samples(qtbot):
    widget = pg.PlotWidget(toolbar=('measure', 'region', 'results', 'curves'))
    qtbot.addWidget(widget)
    first = widget.plot([4, 2, 2, float('nan'), 0], [40, float('nan'), 20, 100, 0], name='First')
    first.setDownsampling(ds=2, method='subsample')
    second = widget.plot([0, 4, 8], [0, 4, 8], name='Second')
    widget.setRange(xRange=(0, 6), yRange=(0, 50), padding=0)
    widget.show()
    actions = widget._toolActions
    assert {name for name, action in actions.items() if action.isVisible()} == {
        'measure', 'region', 'results', 'curves',
    }
    widget.setCursorSnapCurve(first)
    widget.setMeasurementCurves([second])
    actions['measure'].trigger()
    actions['region'].trigger()
    actions['results'].trigger()
    widget._plotResults._region.setRegion((0, 4))
    ax, ay, bx, by = widget._measurementLines
    ax.setValue(1)  # A tie goes to the lower X.
    bx.setValue(2.25)
    assert (ax.value(), ay.value(), bx.value(), by.value()) == (0, 0, 2, 20)
    cursor, region = widget._plotResults.toPlainText().split('X interval')
    assert 'Second' in cursor and 'B Y :          2' in cursor
    assert 'Second' in region and 'First' not in region

    with qtbot.assertNotEmitted(first.sigPlotChanged):
        first.clear()
    qtbot.waitUntil(lambda: not ay.isVisible())
    assert 'Snap sample unavailable' in widget._plotResults.toPlainText()
    widget.setCursorSnapCurve(None)
    assert ay.isVisible() and ay.movable
    widget.removeItem(second)
    qtbot.waitUntil(lambda: 'Second' not in widget._plotResults.toPlainText())


def test_curve_menu_snaps_crosshair_and_interpolates_log_coordinates(qtbot):
    widget = pg.PlotWidget(toolbar=('crosshair', 'measure', 'results', 'curves', 'system'), theme='system')
    qtbot.addWidget(widget)
    reference = widget.plot([1, 10, 100], [2, 20, 200], name='Reference')
    widget.plot([1, 100], [1, 100], name='Other')
    widget.setLogMode(x=True, y=True)
    widget.resize(700, 300)
    widget.show()
    widget.setRange(xRange=(0, 2), yRange=(0, 3), padding=0)
    widget._populateCurveMenu()
    snap, measure = (action.menu() for action in widget._curveMenu.actions())
    assert widget._toolActions['system'].isChecked()
    assert snap.actions()[0].isChecked()
    snap.actions()[1].trigger()
    measure.actions()[1].trigger()
    measure.actions()[2].trigger()
    assert widget._snapCurve is reference
    actions = widget._toolActions
    for name in ('crosshair', 'measure', 'results'):
        actions[name].trigger()
    view = widget.getViewBox()
    widget.lastMousePos = widget.viewportTransform().map(view.mapViewToScene(QtCore.QPointF(1.1, 2)))
    widget._updateCrosshair()
    assert widget._crosshairLines[0].value() == 1
    assert widget._crosshairLines[1].value() == pytest.approx(1.30103)
    snap.actions()[0].trigger()
    ax, _, bx, _ = widget._measurementLines
    ax.setValue(0.5)
    bx.setValue(2.1)
    cursor = widget._plotResults.toPlainText()
    assert 'Reference (data values)\nA Y :    6.32456\nB Y : unavailable' in cursor
    assert 'Other (data values)\nA Y :    3.16228\nB Y : unavailable' in cursor


def test_region_data_refresh_is_deferred_while_dragging(qtbot):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    curve = widget.plot([0, 1, 2], [1, 1, 1])
    widget.show()
    widget._toolActions['region'].trigger()
    region = widget._plotResults._region
    region.setRegion((0, 2))
    widget._toolActions['results'].trigger()
    assert 'mean         = 1' in widget._plotResults.toPlainText()
    region.moving = True
    curve.setData([0, 1, 2], [3, 3, 3])
    qtbot.waitUntil(lambda: not widget._measurementTimer.isActive())
    assert 'mean         = 1' in widget._plotResults.toPlainText()
    region.moving = False
    region.sigRegionChangeFinished.emit(region)
    assert 'mean         = 3' in widget._plotResults.toPlainText()


def test_toolbar_overflow_in_a_dynamic_layout(qtbot):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    layout = QtWidgets.QVBoxLayout(parent)
    widget = pg.PlotWidget(toolbar=('fit', 'crosshair', 'measure', 'region', 'results',
                                    'curves', 'export', 'light', 'dark', 'system'), theme='dark')
    layout.addWidget(widget)
    parent.resize(190, 220)
    parent.show()
    toolbar = widget._plotToolbar
    extension = toolbar.findChild(QtWidgets.QToolButton, 'qt_toolbar_ext_button')
    assert extension.isVisible()
    assert widget._toolActions['system'] in extension.menu().actions()
    assert widget._crosshairReadout in extension.menu().actions()
    widget._toolActions['crosshair'].trigger()
    widget._crosshairReadout.setText('X: 12  Y: 5')
    widget._hideCrosshair()
    label = widget._crosshairReadout.requestWidget(extension.menu())
    assert label.text() == 'X: 12  Y: 5'
    widget._crosshairReadout.releaseWidget(label)
    parent.resize(960, 300)
    qtbot.waitUntil(lambda: not extension.isVisible())
    assert toolbar.geometry().bottom() + 1 == widget.viewport().geometry().top()


def test_drag_results_and_close_linked_widgets(qtbot):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    layout = QtWidgets.QVBoxLayout(parent)
    first = pg.PlotWidget(toolbar=True, theme='light')
    second = pg.PlotWidget(toolbar=True, theme='dark')
    for widget in (first, second):
        layout.addWidget(widget)
        widget.plot([0, 3, 6], [0, 5, 10], name='Samples')
    parent.resize(760, 640)
    parent.show()
    second.setXLink(first)
    first.setRange(xRange=(1, 5), yRange=(0, 10), padding=0)
    for widget in (first, second):
        for name in ('measure', 'region', 'results'):
            widget._toolActions[name].trigger()
    first.setCursorSnapCurve(first.listDataItems()[0])
    first.setMeasurementCurves([])
    first._plotResults._region.setRegion((1, 3))
    assert second.viewRange()[0] == pytest.approx(first.viewRange()[0])
    assert second._plotResults._region.getRegion() != (1, 3)
    assert second._snapCurve is None and second._plotResults.curves is None
    assert second.backgroundBrush().color().name() == '#111827'

    overlay = first._plotResults
    origin = overlay.pos()
    start = QtCore.QPointF(20, 6)
    mouseDrag(overlay._handle, start, start + QtCore.QPointF(100, -65), QtCore.Qt.MouseButton.LeftButton)
    moved = overlay.pos()
    assert moved == origin + QtCore.QPoint(100, -65)
    first.setTheme('dark')
    first._toolActions['results'].trigger()
    first._toolActions['results'].trigger()
    assert overlay.pos() == moved
    parent.resize(200, 180)
    qtbot.waitUntil(lambda: first.viewport().geometry().contains(overlay.geometry()))
    parent.resize(760, 640)
    qtbot.waitUntil(lambda: overlay.pos() == moved)

    source = first.getViewBox()
    curve = first.listDataItems()[0]
    curve.setData([0, 3, 6], [2, 4, 6])
    assert first._measurementTimer.isActive()
    first.close()
    assert not first._measurementTimer.isActive()
    assert not first._watchedCurves
    assert second.getViewBox().linkedView(0) is None
    assert source not in source.AllViews
    curve.setData([0, 3, 6], [1, 3, 5])
    assert not first._measurementTimer.isActive()
    assert second._plotResults.isVisible()


def test_delete_widget_leaves_link_safe(qtbot):
    first = pg.PlotWidget(toolbar=True, theme='system')
    second = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(second)
    curve = first.plot([0, 1], [2, 3])
    first.setCursorSnapCurve(curve)
    first._toolActions['measure'].trigger()
    second.setXLink(first)
    source = first.getViewBox()
    first.deleteLater()
    qtbot.waitUntil(lambda: not pg.Qt.isQObjectAlive(first))
    assert second.getViewBox().linkedView(0) is None
    assert not pg.Qt.isQObjectAlive(source)


def test_sorted_region_limits_finiteness_checks_to_selected_samples(qtbot, monkeypatch):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    x = np.arange(10_000, dtype=float)
    y = x.copy()
    y[1000] = np.nan
    curve = widget.plot(x, y)
    widget.show()
    widget._toolActions['region'].trigger()
    results = widget._plotResults
    results._region.setRegion((100, 110))
    widget._toolActions['results'].trigger()
    finite = np.isfinite
    inspected = []

    def record(values, *args, **kwargs):
        inspected.append(np.size(values))
        return finite(values, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(np, 'isfinite', record)
        results._region.setRegion((999, 1001))
    assert max(inspected) == 3
    assert 'n            = 2' in results.toPlainText()
    x = x[::-1].copy()
    x[5000] = 1000
    curve.setData(x, 2 * x)
    qtbot.waitUntil(lambda: 'n            = 4' in results.toPlainText())
    assert 'mean         = 2000' in results.toPlainText()


def test_unselected_snap_curve_update_skips_region_stats(qtbot, monkeypatch):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    snap = widget.plot([0, 2], [1, 3])
    measured = widget.plot([0, 1, 2], [6, 5, 4])
    widget.show()
    widget.setCursorSnapCurve(snap)
    widget.setMeasurementCurves([measured])
    for name in ('measure', 'region', 'results'):
        widget._toolActions[name].trigger()
    assert widget._measurementTimer is None

    def unexpected_region_report():
        pytest.fail('Changing a snap-only curve should not recompute region statistics.')

    monkeypatch.setattr(widget._plotResults, '_regionReport', unexpected_region_report)
    snap.setData([0, 2], [4, 6])
    qtbot.waitUntil(lambda: not widget._measurementTimer.isActive())
    assert widget._measurementLines[1].value() in (4, 6)


def test_cursor_readout_does_not_interpolate_across_gaps(qtbot):
    widget = pg.PlotWidget(toolbar=('measure', 'results'))
    qtbot.addWidget(widget)
    curve = widget.plot(np.arange(10.0), [0, 1, 2, np.nan, np.nan, np.nan, 6, 7, 8, 9], name='Gap')
    widget.show()
    widget.setMeasurementCurves([curve])
    for name in ('measure', 'results'):
        widget._toolActions[name].trigger()
    ax, _, bx, _ = widget._measurementLines
    ax.setValue(1.5)
    bx.setValue(4.5)
    cursor = widget._plotResults.toPlainText()
    assert 'Gap\nA Y :        1.5\nB Y : unavailable' in cursor
    bx.setValue(6.5)
    assert 'B Y :        6.5' in widget._plotResults.toPlainText()


def test_subtract_mean_curves_are_not_measured_on_raw_samples(qtbot):
    widget = pg.PlotWidget(toolbar=('measure', 'region', 'results'))
    qtbot.addWidget(widget)
    curve = widget.plot([0, 1, 2], [10, 11, 12], name='Offset')
    widget.show()
    widget.setCursorSnapCurve(curve)
    widget._toolActions['region'].trigger()
    widget._plotResults._region.setRegion((0, 2))
    widget._toolActions['results'].trigger()
    assert 'mean         = 11' in widget._plotResults.toPlainText()
    widget.getPlotItem().ctrl.subtractMeanCheck.setChecked(True)
    widget._plotResults.refreshRegion()
    assert 'Statistics unavailable' in widget._plotResults.toPlainText()
    assert widget._samplesFor(curve) is None


def test_streaming_cursor_samples_are_reused_until_new_data(qtbot):
    widget = pg.PlotWidget(toolbar=('crosshair',))
    qtbot.addWidget(widget)
    curve = pg.StreamingPlotDataItem(100)
    widget.addItem(curve)
    curve.buffer.extend([0, 1, 2], [0, 1, 4])
    samples = widget._samplesFor(curve)
    assert widget._samplesFor(curve) is samples
    curve.buffer.extend([3], [9])
    updated = widget._samplesFor(curve)
    assert updated is not samples and updated.nearest(3.2) == (3, 9)


def test_unnamed_curves_use_the_same_number_in_all_readouts(qtbot):
    widget = pg.PlotWidget(toolbar=('region', 'results'))
    qtbot.addWidget(widget)
    widget.addItem(pg.ScatterPlotItem([0, 1], [0, 1]))
    widget.plot([0, 1, 2], [1, 1, 1])
    widget.show()
    widget._toolActions['region'].trigger()
    widget._plotResults._region.setRegion((0, 2))
    widget._toolActions['results'].trigger()
    assert 'Curve 1\nn' in widget._plotResults.toPlainText()


def test_cursors_and_interval_keep_data_values_when_log_mode_changes(qtbot):
    widget = pg.PlotWidget(toolbar=('measure', 'region', 'results'))
    qtbot.addWidget(widget)
    widget.plot([1, 10, 100, 1000], [1, 10, 100, 1000])
    widget.show()
    widget.setRange(xRange=(0, 1000), yRange=(0, 1000), padding=0)
    widget._toolActions['measure'].trigger()
    widget._toolActions['region'].trigger()
    ax, ay, bx, by = widget._measurementLines
    region = widget._plotResults._region
    ax.setValue(10)
    ay.setValue(100)
    bx.setValue(0)
    region.setRegion((10, 100))
    widget.setLogMode(x=True, y=True)
    assert (ax.value(), ay.value()) == pytest.approx((1, 2))
    assert 0 <= bx.value() <= 3  # nonpositive X moves inside the log data bounds
    assert region.getRegion() == pytest.approx((1, 2))
    widget.setLogMode(x=False, y=False)
    assert (ax.value(), ay.value()) == pytest.approx((10, 100))
    assert region.getRegion() == pytest.approx((10, 100))


def test_toolbar_shortcuts_follow_the_focused_view(qtbot):
    window = QtWidgets.QWidget()
    qtbot.addWidget(window)
    layout = QtWidgets.QHBoxLayout(window)
    first, second = pg.PlotWidget(toolbar=True), pg.PlotWidget(toolbar=True)
    for widget in (first, second):
        widget.plot([0, 1, 2], [0, 1, 0])
        layout.addWidget(widget)
    window.show()
    qtbot.waitExposed(window)
    window.activateWindow()
    second.setFocus()
    qtbot.waitUntil(second.hasFocus)
    qtbot.keyClick(second, QtCore.Qt.Key.Key_M)
    assert second._toolActions['measure'].isChecked()
    assert not first._toolActions['measure'].isChecked()
    assert '(M)' in second._toolActions['measure'].toolTip()


def test_layout_shortcuts_follow_the_active_plot(qtbot):
    widget = pg.GraphicsLayoutWidget(toolbar=True)
    qtbot.addWidget(widget)
    first, second = widget.addPlot(), widget.addPlot()
    widget.show()
    qtbot.waitExposed(widget)
    widget.activateWindow()
    widget.setFocus()
    qtbot.waitUntil(widget.hasFocus)
    widget.setActivePlot(second)
    qtbot.keyClick(widget, QtCore.Qt.Key.Key_C)
    assert second._plotTools._toolActions['crosshair'].isChecked()
    assert not first._plotTools._toolActions['crosshair'].isChecked()


def test_x_statistics_report_extremum_positions_and_skipped_samples(qtbot):
    widget = pg.PlotWidget(toolbar=('region', 'results'), labels={'bottom': ('Time', 's')})
    qtbot.addWidget(widget)
    widget.plot([0, 1, 2, 3, 4], [5, np.nan, -2, np.inf, 9], name='Signal')
    widget.plot([1, 10, 100], [3, 1, 2], name='Log')
    widget.show()
    widget._toolActions['region'].trigger()
    widget._plotResults._region.setRegion((0, 4))
    widget._toolActions['results'].trigger()
    report = widget._plotResults.toPlainText()
    assert 'X at min     = 2 s\nX at max     = 4 s\nnon-finite   = 2 skipped' in report
    widget._plotResults._region.setRegion((1, 1))
    assert 'Signal\nn = 0 (1 non-finite)' in widget._plotResults.toPlainText()
    widget.setLogMode(x=True)
    widget._plotResults._region.setRegion((0.5, 2.5))
    assert 'X at min     = 10 s' in widget._plotResults.toPlainText()


def test_crosshair_readout_shows_axis_units(qtbot):
    widget = pg.PlotWidget(toolbar=('crosshair',), labels={'bottom': ('Time', 's'), 'left': ('Signal', 'V')})
    qtbot.addWidget(widget)
    widget.show()
    widget.setRange(xRange=(0, 10), yRange=(0, 10), padding=0)
    widget._toolActions['crosshair'].trigger()
    view = widget.getViewBox()
    widget.lastMousePos = widget.viewportTransform().map(view.mapViewToScene(QtCore.QPointF(2, 3)))
    widget._updateCrosshair()
    x, y = (line.value() for line in widget._crosshairLines)
    assert widget._crosshairReadout._text == f'X: {x:.6g} s  Y: {y:.6g} V'


def _cursor_edits(widget):
    edits = widget._cursorInputs.lineEdits()
    assert [edit.cursorIndex for edit in edits] == [0, 1]
    return edits


def _type(qtbot, edit, text):
    edit.setFocus()
    edit.selectAll()
    qtbot.keyClicks(edit, text)
    qtbot.keyClick(edit, QtCore.Qt.Key.Key_Return)


@pytest.mark.parametrize(('text', 'units', 'value'), [
    ('2.5', '', 2.5), ('2,5', '', 2.5), (' -1e-3 ', '', -1e-3), ('.5', 's', 0.5),
    ('250 ms', 's', 0.25), ('250ms', 's', 0.25), ('3 µs', 's', 3e-6), ('3 us', 's', 3e-6),
    ('1.5 s', 's', 1.5), ('0.1234567890123', 'V', 0.1234567890123),
    ('abc', '', None), ('', 's', None), ('1 s', '', None), ('2 m', '', None), ('5 Hz', 's', None),
    ('nan', '', None), ('inf', '', None), ('1e999', '', None), ('1,000.5', '', None),
])
def test_parse_cursor_value(text, units, value):
    from pyqtgraph.widgets._plotTools import parseCursorValue

    assert parseCursorValue(text, units) == value


def test_cursor_value_text_round_trips():
    from pyqtgraph.widgets._plotTools import formatCursorValue, parseCursorValue

    cases = ((0.25, 's'), (-1.23456789012e-7, 's'), (1234.5678901, ''), (0, 'V'), (3e9, 'Hz'),
             (1e30, 's'), (-2e-30, 's'))
    for value, units in cases:
        assert parseCursorValue(formatCursorValue(value, units), units) == pytest.approx(value, rel=1e-12)
    assert formatCursorValue(0.25, 's') == '250 ms'


def test_numeric_cursor_positions_follow_lines_units_and_log_axis(qtbot):
    widget = pg.PlotWidget(toolbar=True, labels={'bottom': ('Time', 's')})
    qtbot.addWidget(widget)
    widget.plot([1, 10, 100, 1000], [1, 2, 3, 4])
    widget.show()
    qtbot.waitExposed(widget)
    widget.setRange(xRange=(0, 1000), padding=0)
    toolbar = widget.findChild(QtWidgets.QToolBar)
    assert not widget._cursorInputs.isVisible()
    widget._toolActions['measure'].trigger()
    assert widget._cursorInputs.isVisible()
    actions = toolbar.actions()
    assert actions.index(widget._cursorInputs) == actions.index(widget._toolActions['measure']) + 1
    edit_a, edit_b = _cursor_edits(widget)
    ax, _, bx, _ = widget._measurementLines

    ax.setValue(0.25)  # dragging updates the text
    assert edit_a.text() == '250 ms'
    _type(qtbot, edit_b, '1234.5678901')  # outside the view: no range change
    assert bx.value() == 1234.5678901
    assert widget.viewRange()[0] == [0, 1000]
    assert edit_b.text() == '1.2345678901 ks'

    widget.setLogMode(x=True)
    assert ax.value() == pytest.approx(np.log10(0.25)) and edit_a.text() == '250 ms'
    _type(qtbot, edit_a, '100 s')
    assert ax.value() == pytest.approx(2) and edit_a.text() == '100 s'
    _type(qtbot, edit_a, '-5')  # no log coordinate: the text reverts
    assert ax.value() == pytest.approx(2) and edit_a.text() == '100 s'

    widget._toolActions['measure'].trigger()
    assert not widget._cursorInputs.isVisible()


def test_numeric_cursor_entry_snaps_and_rejects_invalid_text(qtbot):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    curve = widget.plot([0, 1, 2, 3], [0, 10, 20, 30])
    widget.show()
    qtbot.waitExposed(widget)
    widget.setCursorSnapCurve(curve)
    widget._toolActions['measure'].trigger()
    edit_a, _ = _cursor_edits(widget)
    ax = widget._measurementLines[0]
    _type(qtbot, edit_a, '2,2')
    assert ax.value() == 2 and edit_a.text() == '2'  # snapped to the nearest sample
    _type(qtbot, edit_a, 'abc')
    assert ax.value() == 2 and edit_a.text() == '2'
    ax.setValue(1)  # a drag while the field is not being edited updates it
    assert edit_a.text() == '1'


def test_numeric_cursor_entry_in_the_toolbar_overflow_menu(qtbot):
    widget = pg.PlotWidget(toolbar=True, labels={'bottom': ('Time', 's')})
    qtbot.addWidget(widget)
    widget.plot([0, 10], [0, 1])
    widget.resize(330, 300)
    widget.show()
    qtbot.waitExposed(widget)
    widget._toolActions['measure'].trigger()
    extension = widget._plotToolbar.findChild(QtWidgets.QToolButton, 'qt_toolbar_ext_button')
    qtbot.waitUntil(extension.isVisible)
    assert widget._cursorInputs in extension.menu().actions()
    menu_widget = widget._cursorInputs.requestWidget(extension.menu())
    menu_a = menu_widget.findChildren(QtWidgets.QLineEdit)[0]
    _type(qtbot, menu_a, '7.5 s')
    assert widget._measurementLines[0].value() == 7.5
    assert all(edit.text() == '7.5 s' for edit in widget._cursorInputs.lineEdits() if edit.cursorIndex == 0)
    widget._cursorInputs.releaseWidget(menu_widget)
