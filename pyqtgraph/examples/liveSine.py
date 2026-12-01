"""Display the latest simulated samples of a 50 kHz sine wave."""

from time import perf_counter_ns

import numpy as np

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore


FREQUENCY = 50_000  # Hz
SAMPLE_RATE = 1_000_000  # samples per second
REFRESH_MS = 33
SAMPLES_PER_CYCLE = SAMPLE_RATE // FREQUENCY

app = pg.mkQApp('Live 50 kHz Sine')
window = pg.PlotWidget(
    title='50 kHz sine wave', theme='light',
    toolbar=('fit', 'pan_zoom', 'crosshair', 'measure', 'region', 'results', 'curves',
             'export', 'sample_rate', 'light', 'dark', 'system'),
    labels={'bottom': ('Time from latest sample', 's'), 'left': ('Amplitude', 'V')},
)
window.setWindowTitle('PyQtGraph · Live 50 kHz Sine')
window.resize(900, 540)
window.addLegend(offset=(-12, 12))
noisy_curve = window.plot(name='Sine + noise')
sine_curve = window.plot(name='Sine')

offsets = np.arange(1 - 8 * SAMPLES_PER_CYCLE, 1)
x = offsets / SAMPLE_RATE
window.setXRange(x[0], x[-1])
window.setYRange(-1.6, 1.6, padding=0)
rng = np.random.default_rng()
start_ns = perf_counter_ns()


def update():
    # Sample the latest eight cycles on the simulation clock at each GUI refresh.
    latest = (perf_counter_ns() - start_ns) * SAMPLE_RATE // 1_000_000_000
    phase = (offsets + latest % SAMPLES_PER_CYCLE) * (2 * np.pi / SAMPLES_PER_CYCLE)
    sine = np.sin(phase)
    noisy_curve.setData(x, sine + rng.normal(0, 0.15, size=sine.size))
    sine_curve.setData(x, sine)


update()
window.setSampleRateSource(sine_curve, secondsPerUnit=1)
window.show()
timer = QtCore.QTimer(window)
timer.timeout.connect(update)
timer.start(REFRESH_MS)

if __name__ == '__main__':
    pg.exec()
