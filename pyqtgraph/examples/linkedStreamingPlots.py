"""Refresh two bounded streams on one GraphicsLayoutWidget timer."""

import numpy as np

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore


app = pg.mkQApp('Linked Streaming Plots')
window = pg.GraphicsLayoutWidget(
    title='Linked Streaming Plots', size=(900, 620), theme='dark', toolbar=True,
)
reference = window.addPlot(row=0, col=0, title='Reference', labels={'left': 'Amplitude'})
response = window.addPlot(
    row=1, col=0, title='Response', toolbar=('fit', 'crosshair', 'sample_rate'),
    labels={'left': 'Amplitude', 'bottom': ('Time', 's')},
)
response.setXLink(reference)
curves = [pg.StreamingPlotDataItem(20_000, pen=color) for color in ('#60A5FA', '#2DD4BF')]
for plot, curve in zip((reference, response), curves):
    plot.addItem(curve)
    plot.setClipToView(True)
    plot.setYRange(-1.4, 1.4, padding=0)
response.setSampleRateSource(curves[1].buffer)

sample_rate = 2_000
batch_size = 40
sample = 0


def acquire():
    global sample
    x = (sample + np.arange(batch_size)) / sample_rate
    sample += batch_size
    phase = 2 * np.pi * 3 * x
    curves[0].buffer.extend(x, np.sin(phase))
    curves[1].buffer.extend(x, 0.8 * np.sin(phase - 0.6) + 0.1 * np.sin(7 * phase))
    reference.setXRange(x[-1] - 2, x[-1], padding=0)


acquisition = QtCore.QTimer(window)
acquisition.timeout.connect(acquire)
acquire()
window.show()
acquisition.start(20)
window.startStreaming(30)

if __name__ == '__main__':
    pg.exec()
