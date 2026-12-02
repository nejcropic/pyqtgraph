"""Compare rendering and data updates for a layout and separate plot views.

Run from the checkout with python -m benchmarks.plot_layout_streaming.
Each step delivers a timer timeout synchronously and records a raster frame.
"""

import argparse
import hashlib
import json
from time import perf_counter_ns

import numpy as np

import pyqtgraph as pg
from pyqtgraph.Qt import QT_LIB, QtCore, QtGui, QtWidgets


def timings(values):
    p50, p95 = np.percentile(values, (50, 95)) / 1e6
    return {'median_ms': float(p50), 'p95_ms': float(p95)}


def run(app, mode, panels, frames, points):
    if mode == 'layout':
        host = pg.GraphicsLayoutWidget()
        plots = [host.addPlot(row=row, col=0) for row in range(panels)]
        views = [host]
    else:
        host = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        views = [pg.PlotWidget() for _ in range(panels)]
        for view in views:
            layout.addWidget(view)
        plots = [view.getPlotItem() for view in views]

    host.resize(900, 200 * panels)
    batch = 128
    x = np.arange(points, dtype=float)
    curves = []
    for channel, plot in enumerate(plots):
        plot.setRange(xRange=(0, points + batch * (frames + 16)), yRange=(-1.5, 1.5), padding=0)
        if mode == 'legacy':
            curve = plot.plot(x, np.sin(x / 20 + channel))
        else:
            curve = pg.StreamingPlotDataItem(points)
            plot.addItem(curve)
            curve.buffer.extend(x, np.sin(x / 20 + channel))
        curves.append(curve)

    host.show()
    app.processEvents()
    timers = []
    if mode != 'legacy':
        for view in views:
            view.startStreaming(1)
            timers.append(view._streamingTimer)

    image = QtGui.QImage(host.size(), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    updates, paints = [], []
    for frame in range(frames + 16):
        if mode == 'legacy':
            # Each setData call receives a new array owned by that frame.
            batches = [np.sin(x / 20 + channel + frame / 10) for channel in range(panels)]
        else:
            samples = points + frame * batch + np.arange(batch)
            for channel, curve in enumerate(curves):
                curve.buffer.extend(samples, np.sin(samples / 20 + channel))
        started = perf_counter_ns()
        if mode == 'legacy':
            for curve, y in zip(curves, batches):
                curve.setData(x, y)
        else:
            for timer in timers:
                timer.timeout.emit()
        updated = perf_counter_ns()
        QtWidgets.QWidget.render(host, image)
        painted = perf_counter_ns()
        if frame >= 16:
            updates.append(updated - started)
            paints.append(painted - updated)

    digest = hashlib.sha256()
    for curve in curves:
        for array in curve.getData():
            digest.update(np.asarray(array, dtype=np.float64).tobytes())
    for view in views:
        view.close()
    if mode != 'layout':
        host.close()
    host.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    return {'mode': mode, 'views': len(views), 'refresh_timers': len(timers),
            'display_sha256': digest.hexdigest(), 'update': timings(updates), 'paint': timings(paints)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('layout', 'widgets', 'legacy'), nargs='+',
                        default=('layout', 'widgets', 'legacy'))
    parser.add_argument('--panels', type=int, default=4)
    parser.add_argument('--frames', type=int, default=120)
    parser.add_argument('--points', type=int, default=20_000)
    args = parser.parse_args()
    if min(args.panels, args.frames, args.points) <= 0:
        parser.error('panels, frames and points must be positive')
    app = pg.mkQApp('Plot layout streaming benchmark')
    runs = [run(app, mode, args.panels, args.frames, args.points) for mode in args.mode]
    streams = {result['display_sha256'] for result in runs if result['mode'] != 'legacy'}
    if len(streams) > 1:
        raise RuntimeError('streaming display data differs between layouts')
    print(json.dumps({'qt': QT_LIB, 'platform': app.platformName(),
                      'panels': args.panels, 'frames': args.frames, 'points': args.points,
                      'runs': runs}, indent=2))


if __name__ == '__main__':
    main()
