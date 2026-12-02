from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
from pyqtgraph.exporters import ImageExporter


pytestmark = pytest.mark.qt_log_ignore(r'^fromIccProfile: Failed to parse description$')


def test_layout_theme_inheritance_and_links(qtbot):
    widget = pg.GraphicsLayoutWidget(theme='light', background='k')
    qtbot.addWidget(widget)
    first = widget.addPlot()
    nested = widget.addLayout()
    second = nested.addPlot(theme='dark')
    second.setXLink(first)
    implicit = first.plot([1, 2])
    explicit = first.plot([2, 1], pen='r')
    widget.setTheme('legacy')
    assert implicit.opts['pen'].color() == pg.mkColor(200, 200, 200)
    widget.setTheme('light')
    assert implicit.opts['pen'].color() == pg.mkColor('#2563EB')
    assert pg.mkPen(explicit.opts['pen']).color() == pg.mkColor('r')
    assert second.getAxis('bottom').pen().color() == pg.mkColor('#94A3B8')
    assert second.autoFillBackground()
    second.setTheme(None)
    assert not second.autoFillBackground()
    assert second.getViewBox().linkedView(0) is first.getViewBox()
    assert widget.backgroundBrush().color() == pg.mkColor('k')
    assert widget.scene().views() == [widget]


@pytest.mark.qt_log_ignore(r'^Mouse event "Mouse(Press|Release)" not accepted by receiving widget$')
def test_shared_toolbar_and_independent_measurements(qtbot):
    widget = pg.GraphicsLayoutWidget(toolbar=('measure', 'region', 'results', 'sample_rate'))
    qtbot.addWidget(widget)
    first = widget.addPlot()
    second = widget.addPlot(toolbar=('fit',))
    first.plot(np.arange(20))
    second.plot(np.arange(20) * 2)
    widget.show()
    toolbar = widget._sharedToolbar
    assert widget.getActivePlot() is first
    first.setSampleRate(1000)
    first._plotTools._measurementAction.trigger()
    first._plotTools._resultsAction.trigger()
    lines = tuple(first._plotTools._measurementLines)
    assert lines
    point = widget.mapFromScene(second.getViewBox().sceneBoundingRect().center())
    qtbot.mouseClick(widget.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=point)
    assert widget.getActivePlot() is second
    assert widget._sharedToolbar is toolbar
    assert not second._plotTools._measurementAction.isChecked()
    second._plotTools._regionStatsAction.trigger()
    assert second._plotTools._plotResults._region is not None
    assert tuple(first._plotTools._measurementLines) == lines
    for item in (first, widget.ci, widget.scene()):
        exporter = ImageExporter(item)
        default = exporter.export(toBytes=True)
        exporter.parameters()['includeMeasurementResults'] = True
        assert exporter.export(toBytes=True) != default
    widget.removeItem(second)
    assert second._plotTools is None
    assert widget.getActivePlot() is first


def test_local_toolbar_and_crosshair_routing(qtbot):
    widget = pg.GraphicsLayoutWidget(size=(640, 450), toolbar=('crosshair', 'sample_rate'))
    qtbot.addWidget(widget)
    first = widget.addPlot()
    nested = widget.addLayout()
    second = nested.addPlot(toolbar=('fit', 'crosshair', 'sample_rate'))
    with qtbot.waitExposed(widget):
        widget.show()

    def move(plot):
        point = widget.mapFromScene(plot.getViewBox().sceneBoundingRect().center())
        viewport = widget.viewport()
        event = QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseMove, QtCore.QPointF(point),
            QtCore.QPointF(viewport.mapToGlobal(point)),
            QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.NoButton,
            QtCore.Qt.KeyboardModifier.NoModifier,
        )
        QtWidgets.QApplication.sendEvent(viewport, event)

    primary = first._plotTools
    secondary = second._plotTools
    local = secondary._localToolbar
    shared = widget._sharedToolbar
    primary._toolActions['crosshair'].trigger()
    local.widgetForAction(secondary._toolActions['crosshair']).click()
    move(first)
    assert primary._crosshairInside and not secondary._crosshairInside
    move(second)
    assert secondary._crosshairInside and not primary._crosshairInside
    assert widget.getActivePlot() is first
    widget.setActivePlot(second)
    assert shared.widgetForAction(secondary._toolActions['crosshair']).isChecked()
    assert local.widgetForAction(secondary._toolActions['crosshair']).isChecked()

    first.setSampleRateSource(lambda: 0)
    second.setSampleRateSource(lambda: 0)
    assert widget._sampleRateTimer.isActive()
    assert len(widget._sampleRateControllers) == 2
    nested.hide()
    assert not local.isVisible()
    assert widget.getActivePlot() is first
    widget.removeItem(nested)
    assert second._plotTools is None
    assert widget._sampleRateControllers == {primary}
    first.setSampleRateSource(None)
    assert not widget._sampleRateTimer.isActive()


def test_layout_scheduler_handles_removal_during_tick(qtbot, monkeypatch):
    widget = pg.GraphicsLayoutWidget()
    qtbot.addWidget(widget)
    first, second = widget.addPlot(), widget.addPlot()
    first_curve, second_curve = pg.StreamingPlotDataItem(32), pg.StreamingPlotDataItem(32)
    refresh = first_curve.refresh
    first.addItem(first_curve)
    second.addItem(second_curve)
    monkeypatch.setattr(first_curve, 'refresh', lambda: widget.removeItem(second))
    calls = []
    monkeypatch.setattr(second_curve, 'refresh', lambda: calls.append(True))
    widget.startStreaming(1)
    widget._streamingTimer.timeout.emit()
    assert not calls

    with ThreadPoolExecutor(max_workers=1) as worker:
        with pytest.raises(RuntimeError, match='GUI thread'):
            worker.submit(widget.startStreaming).result()
        with pytest.raises(RuntimeError, match='GUI thread'):
            worker.submit(refresh).result()
        worker.submit(first_curve.buffer.extend, [0, 1], [1, 2]).result()
    assert first_curve.buffer.state().retained == 2


def test_one_layout_scheduler_skips_hidden_and_removed_curves(qtbot, monkeypatch):
    widget = pg.GraphicsLayoutWidget()
    qtbot.addWidget(widget)
    first = widget.addPlot()
    nested = widget.addLayout()
    second = nested.addPlot()
    curves = [pg.StreamingPlotDataItem(32) for _ in range(3)]
    calls = []
    for index, (plot, curve) in enumerate(zip((first, second, second), curves)):
        plot.addItem(curve)
        monkeypatch.setattr(curve, 'refresh', lambda index=index: calls.append(index))
    curves[-1].hide()
    widget.startStreaming(1)
    timer = widget._streamingTimer
    timer.timeout.emit()
    assert calls == [0, 1]
    nested.hide()
    timer.timeout.emit()
    assert calls == [0, 1, 0]
    widget.removeItem(nested)
    widget.pauseStreaming()
    assert not timer.isActive()
    widget.resumeStreaming()
    timer.timeout.emit()
    assert calls == [0, 1, 0, 0]
    assert widget._streamingTimer is timer
    widget.close()
    assert not timer.isActive()


def test_foreign_active_plot_is_rejected(qtbot):
    widget = pg.GraphicsLayoutWidget(toolbar=True)
    qtbot.addWidget(widget)
    with pytest.raises(ValueError, match='layout'):
        widget.setActivePlot(pg.PlotItem())
