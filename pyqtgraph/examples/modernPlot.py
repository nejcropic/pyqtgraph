"""Compare light and dark plots with a legend and measurement tools."""

import numpy as np

import pyqtgraph as pg
from pyqtgraph._plotTheme import PLOT_THEMES
from pyqtgraph.Qt import QtWidgets


app = pg.mkQApp('Modern Plot')
window = QtWidgets.QTabWidget()
window.setObjectName('modernPlotPreview')
window.setWindowTitle('PyQtGraph · Modern Plot')
window.resize(900, 540)

x = np.linspace(0, 3, 1200)
reference = np.sin(2 * np.pi * x)
signal = reference + 0.14 * np.sin(18 * np.pi * x)
for theme, reference_color in [('Light', '#0F766E'), ('Dark', '#5EEAD4')]:
    plot = pg.PlotWidget(
        title='Signal inspection', theme=theme.lower(), toolbar=True,
        labels={'bottom': ('Time', 's'), 'left': ('Amplitude', 'V')},
    )
    plot.addLegend(offset=(-12, 12))
    plot.plot(x, signal, name='Measured signal')
    plot.plot(x, reference, pen=pg.mkPen(reference_color, width=2), name='Reference')
    window.addTab(plot, theme)


def match_tabs_to_plot(index):
    theme = PLOT_THEMES[window.tabText(index).lower()]
    window.setStyleSheet('''
        QTabWidget#modernPlotPreview {{ background: {legend}; }}
        QTabWidget::pane {{ border: 1px solid {border}; }}
        QTabBar::tab {{ background: {legend}; color: {foreground}; padding: 7px 16px; }}
        QTabBar::tab:selected {{ background: {checked}; border-bottom: 2px solid {curve}; }}
    '''.format_map(theme))


window.currentChanged.connect(match_tabs_to_plot)
match_tabs_to_plot(window.currentIndex())
window.show()

if __name__ == '__main__':
    pg.exec()
