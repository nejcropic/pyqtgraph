import pytest

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets


@pytest.mark.parametrize(('theme', 'background', 'foreground', 'line_color'), [
    ('light', '#ffffff', '#334155', '#2563eb'),
    ('dark', '#111827', '#e2e8f0', '#60a5fa'),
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
    explicit_legacy = pg.PlotWidget(theme='legacy')
    qtbot.addWidget(explicit_legacy)
    assert legacy.backgroundBrush() == explicit_legacy.backgroundBrush()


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
    assert widget.backgroundBrush().color().name() == '#111827'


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

    assert toolbar.palette().color(roles.WindowText).name() == '#e2e8f0'
    assert menu.palette().color(roles.WindowText).name() == '#e2e8f0'
    assert dialog.ui.itemTree.palette().color(roles.Base).name() == '#1c2533'
    assert dialog.ui.itemTree.currentItem().gitem is widget.getPlotItem()
    assert qapp.palette() == original_palette
    widget.setTheme('light')
    widget.scene().contextMenuItem = widget.getPlotItem()
    widget.scene().contextMenu[0].trigger()
    assert widget.scene().exportDialog is dialog
    assert dialog.ui.itemTree.palette().color(roles.Base).name() == '#ffffff'
    assert menu.palette().color(roles.WindowText).name() == '#334155'
    widget.close()
    assert not dialog.isVisible()


def test_system_theme_follows_qt_and_disconnects_on_close(qtbot, qapp):
    hints = qapp.styleHints()
    can_override = hasattr(hints, 'setColorScheme')
    previous_scheme = hints.colorScheme() if can_override else None
    palette = qapp.palette()

    def set_scheme(scheme, color):
        if can_override:
            hints.setColorScheme(scheme)
        new_palette = QtGui.QPalette(palette)
        new_palette.setColor(QtGui.QPalette.ColorRole.Window, pg.mkColor(color))
        qapp.setPalette(new_palette)

    scheme = getattr(QtCore.Qt, 'ColorScheme', None)
    light = scheme.Light if scheme else None
    dark = scheme.Dark if scheme else None
    widget = None
    destroyed = []
    try:
        set_scheme(light, 'w')
        widget = pg.PlotWidget(theme='system', toolbar=True)
        widget.destroyed.connect(lambda: destroyed.append(True))
        assert widget.backgroundBrush().color().name() == '#ffffff'
        set_scheme(dark, 'k')
        qtbot.waitUntil(lambda: widget.backgroundBrush().color().name() == '#111827')
        toolbar = widget.findChild(QtWidgets.QToolBar)
        for action in toolbar.actions():
            if action.text() in ('Measure A/B', 'X statistics'):
                action.trigger()
        widget.close()
        set_scheme(light, 'w')
        assert widget.getPlotItem() is None
    finally:
        if widget is not None:
            widget.close()
            widget.deleteLater()
        if can_override:
            hints.setColorScheme(previous_scheme)
        qapp.setPalette(palette)
    qtbot.waitUntil(lambda: bool(destroyed))


def test_theme_switch_preserves_plot_state_and_overrides(qtbot):
    widget = pg.PlotWidget(theme='light', toolbar=True, title='Signal')
    qtbot.addWidget(widget)
    widget.resize(640, 400)
    widget.show()
    legend = widget.addLegend()
    first = widget.plot([1, 2, 3], [4, 7, 6], name='First')
    second = widget.plot([1, 2, 3], [2, 3, 5], name='Second')
    explicit = widget.plot([1, 2], pen='#2563eb')
    legend.setBrush('m')
    widget.setLabel('left', 'Amplitude', color='#881188')
    widget.getAxis('left').setTickPen('g')
    widget.setRange(xRange=(0, 4), yRange=(1, 8), padding=0)
    actions = {action.text(): action for action in widget.findChild(QtWidgets.QToolBar).actions()}
    for name in ('Measure A/B', 'X statistics', 'Results'):
        actions[name].trigger()
    items = widget.getViewBox().allChildren()
    cursors = [item for item in items if isinstance(item, pg.InfiniteLine) and hasattr(item, 'label')]
    assert len(cursors) == 4
    region, = (item for item in items if isinstance(item, pg.LinearRegionItem))
    region.setRegion((0.5, 3.5))
    cursor_positions = [line.value() for line in cursors]
    ranges = widget.viewRange()
    data = first.getOriginalDataset()
    assert first.opts['pen'] != second.opts['pen']

    actions['Dark theme'].trigger()
    assert widget.backgroundBrush().color().name() == '#111827'
    assert widget.viewRange() == ranges
    assert all(before is after for before, after in zip(data, first.getOriginalDataset()))
    assert [line.value() for line in cursors] == cursor_positions
    assert all(line in widget.getViewBox().allChildren() for line in cursors)
    assert {line.pen.color().name() for line in cursors} == {'#fbbf24', '#2dd4bf'}
    assert region.getRegion() == (0.5, 3.5)
    assert region.brush.color().alphaF() == pytest.approx(0.10, abs=0.001)
    assert region.lines[0].pen.color().name() == '#2dd4bf'
    assert first.curve.opts['pen'].color().name() == '#60a5fa'
    assert explicit.curve.opts['pen'].color().name() == '#2563eb'
    assert legend.brush().color() == pg.mkColor('m')
    assert pg.mkColor(legend.labelTextColor()).name() == '#e2e8f0'
    assert '#881188' in widget.getAxis('left').labelString()
    assert widget.getAxis('left').tickPen().color() == pg.mkColor('g')

    widget.setTheme('legacy')
    assert widget.backgroundBrush().color() == pg.mkColor(pg.getConfigOption('background'))
    assert not widget.getAxis('bottom').grid
    widget.setTheme('light')
    assert widget.backgroundBrush().color().name() == '#ffffff'
    assert widget.getAxis('bottom').grid > 0


def test_theme_switch_respects_changed_styles(qtbot):
    widget = pg.PlotWidget(theme='light')
    qtbot.addWidget(widget)
    axis = widget.getAxis('bottom')
    axis.setPen(axis.pen())
    original_pen = axis.pen()
    widget.showGrid(x=False, y=False)
    widget.setTitle('Explicit', color='#334155', bold=True)
    curve = widget.plot([1, 2], symbol='o')
    curve.setPen('#2563eb', width=2)
    curve.setData([1, 2], symbolBrush=['r', 'g'])

    widget.setTheme('dark')
    assert axis.pen() == original_pen
    assert not axis.grid
    assert widget.getPlotItem().titleLabel.opts['color'] == '#334155'
    assert curve.opts['pen'].widthF() == 2
    assert curve.opts['pen'].color().name() == '#2563eb'
    assert curve.opts['symbolBrush'] == ['r', 'g']

    widget.setTheme('legacy')
    widget.setTheme('light')
    assert not axis.grid
