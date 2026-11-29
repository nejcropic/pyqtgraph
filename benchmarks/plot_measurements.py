"""Benchmark GUI-thread plot measurements with a fixed display budget.

From the checkout, run with the desired Qt binding and platform, for example:
    python -m benchmarks.plot_measurements --output measurements.json

Timings cover synchronous event handling and readout updates, excluding setup
and painting. Cursor events are delivered to the viewport. The A/B and region
workloads drive the same graphics-item setters and signals used by the tools.
"""

import argparse
import cProfile
import hashlib
import json
import math
import pstats
from pathlib import Path
from time import perf_counter_ns

import numpy as np

import pyqtgraph as pg
from pyqtgraph.Qt import QT_LIB, QtCore, QtGui, QtWidgets


def measure(callback, args, warmup=8):
    for arg in args[:warmup]:
        callback(arg)
    elapsed = []
    for arg in args:
        start = perf_counter_ns()
        callback(arg)
        elapsed.append((perf_counter_ns() - start) / 1e6)
    median, tail = np.percentile(elapsed, (50, 95))
    return {'median_ms': float(median), 'p95_ms': float(tail), 'iterations': len(elapsed)}


def run(app, size, count, mode, profile=False):
    widget = pg.PlotWidget(toolbar=True, theme='light')
    widget.resize(820, 450)
    widget.setDownsampling(ds=math.ceil(size / 1200), mode='subsample')
    curves = []
    for index in range(count):
        x = np.arange(size, dtype=np.float64)
        x *= (1 + 0.125 * index) / size
        y = np.sin(x * (23 + index))
        curves.append(widget.plot(x, y, name=f'Curve {index + 1}', skipFiniteCheck=True))
    widget.setRange(xRange=(0, 1), yRange=(-1.1, 1.1), padding=0)
    widget.show()
    app.processEvents()
    viewport = widget.viewport()
    view = widget.getViewBox()
    actions = widget._toolActions

    def move(position):
        QtWidgets.QApplication.sendEvent(viewport, position)

    local = [widget.viewportTransform().map(view.mapViewToScene(QtCore.QPointF(x, 0.8)))
             for x in np.linspace(0.32, 0.61, 200)]
    no_button = QtCore.Qt.MouseButton.NoButton
    events = [QtGui.QMouseEvent(
        QtCore.QEvent.Type.MouseMove, point, QtCore.QPointF(viewport.mapToGlobal(point.toPoint())),
        no_button, no_button, QtCore.Qt.KeyboardModifier.NoModifier,
    ) for point in local]
    timings = {'mouse_inactive': measure(move, events)}
    if mode == 'snapped':
        widget.setCursorSnapCurve(curves[0])
        widget.setMeasurementCurves(curves)
    actions['crosshair'].trigger()
    start = perf_counter_ns()
    actions['measure'].trigger()
    timings['enable_ab_ms'] = (perf_counter_ns() - start) / 1e6
    actions['region'].trigger()
    region = widget._plotResults._region
    narrow = [(x, x + 0.01) for x in np.linspace(0.22, 0.41, 48)]
    wide = [(x, x + 0.5) for x in np.linspace(0.18, 0.37, 48)]
    timings['region_results_closed'] = measure(region.setRegion, narrow)
    start = perf_counter_ns()
    actions['results'].trigger()
    timings['open_results_ms'] = (perf_counter_ns() - start) / 1e6
    timings['mouse_active'] = measure(move, events)
    ab = widget._measurementLines[0]
    positions = np.linspace(0.32, 0.61, 160)
    timings['ab_active'] = measure(ab.setValue, positions)
    timings['region_narrow'] = measure(region.setRegion, narrow)
    narrow_report = widget._plotResults._regionText
    timings['region_wide'] = measure(region.setRegion, wide)
    reports = narrow_report + '\n\n' + widget._plotResults._regionText
    timings['region_digest'] = hashlib.sha256(reports.encode()).hexdigest()
    if profile:
        profiler = cProfile.Profile()
        for limits in narrow[:8]:
            profiler.runcall(region.setRegion, limits)
        pstats.Stats(profiler).strip_dirs().sort_stats('cumulative').print_stats(18)
        profiler = cProfile.Profile()
        for position in positions[:20]:
            profiler.runcall(ab.setValue, position)
        pstats.Stats(profiler).strip_dirs().sort_stats('cumulative').print_stats(18)
    widget.close()
    widget.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    return timings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sizes', nargs='+', type=int, default=(10_000, 100_000, 1_000_000, 10_000_000))
    parser.add_argument('--curves', nargs='+', type=int, default=(1, 3))
    parser.add_argument('--modes', nargs='+', choices=('free', 'snapped'), default=('free', 'snapped'))
    parser.add_argument('--output', type=Path)
    parser.add_argument('--profile', action='store_true')
    args = parser.parse_args()
    app = pg.mkQApp('Plot measurement benchmark')
    pg.setConfigOption('mouseRateLimit', -1)
    results = {'qt': QT_LIB, 'platform': app.platformName(), 'numpy': np.__version__, 'runs': []}
    for size in args.sizes:
        for count in args.curves:
            for mode in args.modes:
                timings = run(app, size, count, mode, args.profile)
                results['runs'].append({'samples': size, 'curves': count, 'mode': mode, **timings})
    output = json.dumps(results, indent=2)
    if args.output:
        args.output.write_text(output + '\n', encoding='utf-8')
    else:
        print(output)


if __name__ == '__main__':
    main()
