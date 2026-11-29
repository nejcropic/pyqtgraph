"""Inspect a signal in one plot with switchable light and dark themes."""

import numpy as np

import pyqtgraph as pg


def make_plot(theme='light'):
    plot = pg.PlotWidget(
        title='Signal inspection', theme=theme, toolbar=True,
        labels={'bottom': ('Time', 's'), 'left': ('Amplitude', 'V')},
    )
    x = np.linspace(0, 3, 1200)
    reference = np.sin(2 * np.pi * x)
    signal = reference + 0.14 * np.sin(18 * np.pi * x)
    plot.addLegend(offset=(-12, 12))
    plot.plot(x, signal, name='Measured signal')
    plot.plot(x, reference, name='Reference')
    plot.setWindowTitle('PyQtGraph · Modern Plot')
    plot.resize(900, 540)
    return plot


app = pg.mkQApp('Modern Plot')
window = make_plot()
window.show()

if __name__ == '__main__':
    pg.exec()
