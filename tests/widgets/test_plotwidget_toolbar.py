import pytest

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtWidgets
from tests.ui_testing import mouseDrag


def test_plot_toolbar_is_opt_in(qtbot):
    widget = pg.PlotWidget()
    qtbot.addWidget(widget)

    assert widget.findChild(QtWidgets.QToolBar) is None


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


def test_crosshair_tracks_view_coordinates(qtbot):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    widget.plot([4, 6], [4, 6])
    widget.resize(500, 300)
    widget.show()

    toolbar = widget.findChild(QtWidgets.QToolBar)
    fit, crosshair = toolbar.actions()[:2]
    readout = toolbar.findChildren(QtWidgets.QLabel)[0]
    assert crosshair.isCheckable() and not crosshair.isChecked()

    view = widget.getViewBox()
    widget.setRange(xRange=(0, 100), yRange=(0, 100), padding=0)
    crosshair.trigger()
    lines = {item.angle: item for item in view.allChildren() if isinstance(item, pg.InfiniteLine)}
    vertical, horizontal = lines[90], lines[0]
    assert not vertical.isVisible() and not horizontal.isVisible()

    position = widget.mapFromScene(view.mapViewToScene(QtCore.QPointF(25, 75)))
    qtbot.mouseMove(widget.viewport(), position)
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
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    widget.plot([4, 6], [4, 6])
    widget.resize(760, 300)
    widget.show()
    widget.scene().minDragTime = 0
    widget.setRange(xRange=(0, 90), yRange=(0, 30), padding=0)
    view = widget.getViewBox()
    toolbar = widget.findChild(QtWidgets.QToolBar)
    measure = next(action for action in toolbar.actions() if action.text() == 'Measure A/B')
    assert measure.isCheckable() and not measure.isChecked()

    measure.trigger()
    lines = {
        (line.label.format, line.angle): line
        for line in view.allChildren() if isinstance(line, pg.InfiniteLine)
    }
    assert len(lines) == 4
    assert all(line.movable and line.isVisible() for line in lines.values())
    readout = toolbar.findChildren(QtWidgets.QLabel)[-1]
    qtbot.waitUntil(readout.isVisible)
    assert readout.text() == 'ΔX: 30  ΔY: 10'

    for start, end in [((60, 15), (12, 15)), ((45, 10), (45, 24))]:
        start, end = (
            widget.viewportTransform().map(view.mapViewToScene(QtCore.QPointF(*point)))
            for point in (start, end)
        )
        mouseDrag(widget, start, end, QtCore.Qt.MouseButton.LeftButton)
    bx, ay = lines['B', 90].value(), lines['A', 0].value()
    assert bx == pytest.approx(12, abs=0.25)
    assert ay == pytest.approx(24, abs=0.25)
    delta = f'ΔX: {bx - 30:.6g}  ΔY: {20 - ay:.6g}'
    assert readout.text() == delta

    toolbar.actions()[0].trigger()
    for lower, upper in widget.viewRange():
        assert 3 < lower <= 4 and 6 <= upper < 7
    assert readout.text() == delta

    measure.trigger()
    assert not any(isinstance(item, pg.InfiniteLine) for item in view.allChildren())
    qtbot.waitUntil(lambda: not readout.isVisible())

    measure.trigger()
    assert len([item for item in view.allChildren() if isinstance(item, pg.InfiniteLine)]) == 4
    qtbot.waitUntil(readout.isVisible)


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

    results = next(button for button in toolbar.findChildren(QtWidgets.QToolButton)
                   if button.text() == 'Results')
    menu = results.menu()
    report = menu.findChild(QtWidgets.QPlainTextEdit)
    menu.aboutToShow.emit()
    assert 'Sensor' in report.toPlainText()
    assert 'n = 3' in report.toPlainText()
    assert 'min = 1' in report.toPlainText() and 'max = 2' in report.toPlainText()
    assert 'mean = 1.66667' in report.toPlainText()
    assert 'peak-to-peak = 1' in report.toPlainText() and 'RMS = 1.73205' in report.toPlainText()
    assert 'Hidden' not in report.toPlainText()

    curve.setData([0, 1, 2, 3, 4, 5], [100, 9, 9, 9, 9, 200])
    menu.aboutToShow.emit()
    assert 'n = 4' in report.toPlainText() and 'mean = 9' in report.toPlainText()
    widget.autoRange()
    assert widget.viewRange()[0][1] < 6

    region.setRegion((10, 12))
    menu.aboutToShow.emit()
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
    results = next(button for button in toolbar.findChildren(QtWidgets.QToolButton)
                   if button.text() == 'Results')
    menu = results.menu()
    menu.aboutToShow.emit()
    _, unordered, steps, offset = menu.findChild(QtWidgets.QPlainTextEdit).toPlainText().split('\n\n')
    assert unordered.startswith('Unordered\nn = 1\n') and 'mean = 4 ' in unordered
    assert steps.startswith('Steps\nn = 2\n') and 'mean = 4.5 ' in steps
    assert offset == 'Offset\nStatistics unavailable for this transformation.'
