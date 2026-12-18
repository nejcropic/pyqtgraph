import numpy as np
import pytest

import pyqtgraph as pg
import pyqtgraph.functions as fn
from pyqtgraph.exporters import CSVExporter, ImageExporter, SVGExporter
from pyqtgraph.Qt import QtGui

app = pg.mkQApp()


def test_ImageExporter_filename_dialog():
    """
    Tests ImageExporter code path that opens a file dialog.
    Regression test for pull request 1133.
    """
    p = pg.PlotWidget()
    p.show()
    exp = ImageExporter(p.getPlotItem())
    exp.export()


def test_ImageExporter_toBytes():
    p = pg.PlotWidget()
    p.show()
    p.hideAxis('bottom')
    p.hideAxis('left')
    exp = ImageExporter(p.getPlotItem())
    qimg = exp.export(toBytes=True)
    qimg = qimg.convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
    data = fn.ndarray_from_qimage(qimg)
    black = (0, 0, 0, 255)
    assert np.all(data == black), "Exported image should be entirely black."


@pytest.mark.parametrize(('theme', 'background', 'cursor'), [
    ('light', '#ffffff', '#d97706'), ('dark', '#111827', '#fbbf24'),
])
def test_modern_plot_exports(qtbot, tmp_path, theme, background, cursor):
    widget = pg.PlotWidget(toolbar=True, theme=theme)
    qtbot.addWidget(widget)
    widget.resize(720, 420)
    widget.show()
    widget.plot([0, 1, 2], [0, 1, 0], name='Signal')
    widget.setRange(xRange=(0, 2), yRange=(-1, 2), padding=0)
    for name in ('measure', 'region', 'results'):
        widget._toolActions[name].trigger()
    qtbot.waitUntil(widget._plotResults.isVisible)
    plot = widget.getPlotItem()
    svg = SVGExporter(plot).export(toBytes=True).decode()
    assert background in svg and cursor in svg.lower()
    assert 'Measurement results' not in svg and 'Fit to data' not in svg
    csv = tmp_path / 'plot.csv'
    CSVExporter(plot).export(str(csv))
    assert csv.read_text().splitlines()[0] == 'Signal_x,Signal_y'
    np.testing.assert_array_equal(np.loadtxt(csv, delimiter=',', skiprows=1), [[0, 0], [1, 1], [2, 0]])

    for item in (plot, widget.scene()):
        exporter = ImageExporter(item)
        image = exporter.export(toBytes=True)
        assert image.size() == widget.viewport().size()
        assert image.pixelColor(0, 0).name() == background
        overlay = widget._plotResults
        offset = overlay.pos() - widget.viewport().pos()
        assert not exporter.parameters()['includeMeasurementResults']
        exporter.parameters()['includeMeasurementResults'] = True
        with_results = exporter.export(toBytes=True)
        assert image != with_results
        assert image.pixelColor(0, 0) == with_results.pixelColor(0, 0)
        assert image.copy(offset.x(), offset.y(), overlay.width(), overlay.height()) != with_results.copy(
            offset.x(), offset.y(), overlay.width(), overlay.height())


def test_exported_measurement_results_include_all_rows(qtbot):
    widget = pg.PlotWidget(toolbar=True)
    qtbot.addWidget(widget)
    for index in range(4):
        widget.plot([0, 1, 2], [index, index + 1, index], name=f'Curve {index}')
    widget.resize(500, 420)
    widget.show()
    widget._toolActions['region'].trigger()
    widget._toolActions['results'].trigger()
    overlay = widget._plotResults
    assert overlay.verticalScrollBar().maximum() > 0  # on screen the readout scrolls
    screen_geometry = overlay.geometry()
    rendered = []
    render = overlay.render

    def record(*args):
        rendered.append((overlay.height(), overlay.verticalScrollBar().isVisible()))
        return render(*args)

    overlay.render = record
    exporter = ImageExporter(widget.getPlotItem())
    exporter.parameters()['includeMeasurementResults'] = True
    exporter.export(toBytes=True)
    (height, scrollbar_visible), = rendered
    assert height > screen_geometry.height() and not scrollbar_visible
    assert overlay.geometry() == screen_geometry
