import pytest

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore

pg.mkQApp()

def test_legend_item_basics():

    legend = pg.LegendItem()

    assert legend.opts['pen'] == pg.mkPen(None)
    assert legend.opts['brush'] == pg.mkBrush(None)
    assert legend.opts['labelTextColor'] is None
    assert legend.opts['labelTextSize'] == '9pt'
    assert legend.opts['offset'] is None

    assert legend.columnCount == 1
    assert legend.rowCount == 1

    assert legend.labelTextColor() is None
    assert legend.labelTextSize() == '9pt'
    assert legend.brush() == pg.mkBrush(None)
    assert legend.pen() == pg.mkPen(None)
    assert legend.sampleType is pg.ItemSample

    # Set brush
    # ----------------------------------------------------

    brush = pg.mkBrush('b')
    legend.setBrush(brush)
    assert legend.brush() == brush
    assert legend.opts['brush'] == brush

    # Set pen
    # ----------------------------------------------------

    pen = pg.mkPen('b')
    legend.setPen(pen)
    assert legend.pen() == pen
    assert legend.opts['pen'] == pen

    # Set labelTextColor
    # ----------------------------------------------------

    text_color = pg.mkColor('b')
    legend.setLabelTextColor(text_color)
    assert legend.labelTextColor() == text_color
    assert legend.opts['labelTextColor'] == text_color

    # Set labelTextSize
    # ----------------------------------------------------

    text_size = '12pt'
    legend.setLabelTextSize(text_size)
    assert legend.labelTextSize() == text_size
    assert legend.opts['labelTextSize'] == text_size

    # Add items
    # ----------------------------------------------------

    assert len(legend.items) == 0
    plot = pg.PlotDataItem(name="Plot")
    legend.addItem(plot, name="Plot")
    assert len(legend.items) == 1

    scatter = pg.PlotDataItem(name="Scatter")
    legend.addItem(scatter, name="Scatter")
    assert len(legend.items) == 2
    assert legend.columnCount == 1
    assert legend.rowCount == 2

    curve = pg.PlotDataItem(name="Curve")
    legend.addItem(curve, name="Curve")
    assert len(legend.items) == 3
    assert legend.rowCount == 3

    scrabble = pg.PlotDataItem(name="Scrabble")
    legend.addItem(scrabble, name="Scrabble")
    assert len(legend.items) == 4

    assert legend.layout().rowCount() == 4
    assert legend.rowCount == 4
    legend.setColumnCount(2)
    assert legend.columnCount == 2
    assert legend.rowCount == 2

    assert legend.layout().rowCount() == 2

    # Remove items
    # ----------------------------------------------------

    legend.removeItem(scrabble)
    assert legend.rowCount == 2
    assert legend.layout().rowCount() == 2
    assert scrabble not in legend.items
    assert len(legend.items) == 3

    legend.removeItem(curve)
    assert legend.rowCount == 2 # rowCount will never decrease when removing
    assert legend.layout().rowCount() == 1
    assert curve not in legend.items
    assert len(legend.items) == 2

    legend.clear()
    assert legend.items == []


# GraphicsScene handles clicks after Qt's native mouse dispatch ignores them.
@pytest.mark.qt_log_ignore(r'Mouse event "Mouse(Press|Release)" not accepted by receiving widget')
@pytest.mark.parametrize('theme', [None, 'dark'])
def test_legend_sample_visibility_hint(qtbot, theme):
    widget = pg.PlotWidget(theme=theme)
    qtbot.addWidget(widget)
    legend = widget.addLegend()
    curve = widget.plot([1, 2], name='Curve')
    sample, label = legend.items[0]
    widget.show()
    pg.mkQApp().processEvents()

    assert sample.toolTip()
    assert label.toolTip() == ''

    position = widget.mapFromScene(sample.sceneBoundingRect().center())
    for visible in (False, True):
        with qtbot.waitSignal(legend.sigSampleClicked, timeout=1000) as signal:
            qtbot.mouseClick(widget.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=position)
        assert signal.args == [curve]
        assert curve.isVisible() == visible
        assert label.opacity() == (0.55 if theme and not visible else 1)

    curve.hide()
    assert label.opacity() == (0.55 if theme else 1)
    widget.setTheme('legacy')
    assert label.opacity() == 1
