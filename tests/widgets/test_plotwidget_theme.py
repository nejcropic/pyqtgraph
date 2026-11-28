import pytest

import pyqtgraph as pg
from pyqtgraph.Qt import QtGui, QtWidgets


@pytest.mark.parametrize(('theme', 'background', 'foreground', 'line_color'), [
    ('light', '#f8fafc', '#334155', '#2563eb'),
    ('dark', '#10151e', '#dce4ee', '#60a5fa'),
])
def test_plot_widget_theme(qtbot, theme, background, foreground, line_color):
    legacy_background = pg.getConfigOption('background')
    legacy_foreground = pg.getConfigOption('foreground')
    widget = pg.PlotWidget(theme=theme, title='Example', labels={'bottom': 'Time'})
    qtbot.addWidget(widget)
    plot = widget.getPlotItem()

    assert widget.backgroundBrush().color().name() == background
    assert plot.getAxis('bottom').textPen().color().name() == foreground
    assert foreground in plot.getAxis('bottom').labelString()
    plot.setLabel('bottom', 'Time', **{'font-size': '10pt'})
    assert plot.getAxis('bottom').label.defaultTextColor().name() == foreground
    assert plot.getAxis('left').grid > 0
    assert plot.titleLabel.opts['color'].lower() == foreground
    legend = plot.addLegend()
    assert pg.mkColor(legend.labelTextColor()).name() == foreground
    curve = plot.plot([1, 2], name='Signal')
    assert curve.curve.opts['pen'].color().name() == line_color
    assert curve.opts['symbol'] is None

    legacy = pg.PlotWidget()
    qtbot.addWidget(legacy)
    assert legacy.backgroundBrush().color() == pg.mkColor(legacy_background)
    assert legacy.getAxis('left').textPen().color() == pg.mkColor(legacy_foreground)
    assert not legacy.getAxis('left').grid
    assert pg.getConfigOption('background') == legacy_background
    assert pg.getConfigOption('foreground') == legacy_foreground


def test_plot_widget_theme_respects_explicit_styles(qtbot):
    axis = pg.AxisItem('bottom', pen='r', textPen='m')
    axis.setGrid(37)
    widget = pg.PlotWidget(theme='light', background='k', axisItems={'bottom': axis})
    qtbot.addWidget(widget)
    assert widget.backgroundBrush().color() == pg.mkColor('k')
    assert widget.getAxis('bottom') is axis
    assert axis.pen().color() == pg.mkColor('r')
    assert axis.textPen().color() == pg.mkColor('m')
    assert axis.grid == 37

    plot = widget.getPlotItem()
    plot.setTitle('Custom', color='m', bold=False)
    plot.setLabel('left', 'Custom', color='#880088')
    assert plot.titleLabel.opts['color'] == 'm'
    assert not plot.titleLabel.opts['bold']
    assert '#880088' in plot.getAxis('left').labelString()
    curve = plot.plot([1, 2], pen=None, symbol='o', symbolBrush='r')
    assert curve.opts['pen'] is None
    assert pg.mkBrush(curve.opts['symbolBrush']).color() == pg.mkColor('r')
    legend = plot.addLegend(pen='r', brush='k', labelTextColor='w')
    assert legend.pen().color() == pg.mkColor('r')
    assert legend.brush().color() == pg.mkColor('k')
    assert pg.mkColor(legend.labelTextColor()) == pg.mkColor('w')


def test_plot_widget_theme_rejects_unknown_name(qapp):
    with pytest.raises(ValueError, match='Unknown plot theme'):
        pg.PlotWidget(theme='sepia')


def test_plot_widget_theme_keeps_existing_plot_item(qtbot):
    plot = pg.PlotItem()
    plot.getAxis('left').setTextPen('g')
    widget = pg.PlotWidget(plotItem=plot, theme='dark')
    qtbot.addWidget(widget)
    assert widget.getPlotItem() is plot
    assert plot.getAxis('left').textPen().color() == pg.mkColor('g')
    assert widget.backgroundBrush().color().name() == '#10151e'


@pytest.mark.qt_log_ignore(r'^This plugin does not support (propagateSizeHints|raise)\(\)$')
def test_dark_plot_themes_controls_without_changing_application(qtbot, qapp):
    original_palette = qapp.palette()
    widget = pg.plot([1, 2], toolbar=True, theme='dark')
    qtbot.addWidget(widget)
    widget.resize(850, 420)
    toolbar = widget.findChild(QtWidgets.QToolBar)
    next(action for action in toolbar.actions() if action.text() == 'Measure A/B').trigger()
    next(action for action in toolbar.actions() if action.text() == 'Export...').trigger()
    dialog = widget.scene().exportDialog
    menu = widget.getViewBox().getMenu(None)
    roles = QtGui.QPalette.ColorRole

    readout = next(label for label in toolbar.findChildren(QtWidgets.QLabel) if label.text())
    assert readout.palette().color(roles.WindowText).name() == '#dce4ee'
    assert menu.palette().color(roles.WindowText).name() == '#dce4ee'
    assert dialog.ui.itemTree.palette().color(roles.Base).name() == '#192231'
    assert dialog.ui.itemTree.currentItem().gitem is widget.getPlotItem()
    assert qapp.palette() == original_palette
