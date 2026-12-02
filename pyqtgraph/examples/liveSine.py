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
window = pg.GraphicsLayoutWidget(
    theme='light',
    toolbar=('fit', 'pan_zoom', 'crosshair', 'measure', 'region', 'results', 'curves',
             'export', 'sample_rate', 'light', 'dark', 'system'),
)
window.setWindowTitle('PyQtGraph · Live 50 kHz Sine')
window.resize(900, 620)
clean = window.addPlot(row=0, col=0, title='50 kHz sine wave',
                       labels={'left': ('Amplitude', 'V')})
noisy = window.addPlot(row=1, col=0, title='50 kHz sine wave + noise',
                       labels={'left': ('Amplitude', 'V'), 'bottom': ('Time from latest sample', 's')})
noisy.setXLink(clean)
sine_curve = clean.plot(name='Sine')
noisy_curve = noisy.plot(name='Sine + noise')

offsets = np.arange(1 - 8 * SAMPLES_PER_CYCLE, 1)
x = offsets / SAMPLE_RATE
clean.setXRange(x[0], x[-1])
clean.setYRange(-1.6, 1.6, padding=0)
noisy.setYRange(-1.6, 1.6, padding=0)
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
clean.setSampleRateSource(sine_curve, secondsPerUnit=1)
noisy.setSampleRateSource(noisy_curve, secondsPerUnit=1)
window.show()
timer = QtCore.QTimer(window)
timer.timeout.connect(update)
timer.start(REFRESH_MS)

if __name__ == '__main__':
    pg.exec()
