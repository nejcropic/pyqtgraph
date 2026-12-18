# PyQtGraph fork user guide

This fork adds bounded streaming plots and optional tools for inspecting signals.
It uses the `pyqtgraph` package name. The examples below use the `develop` branch.

## What changed

| Area | What the fork adds |
| --- | --- |
| Streaming | A thread-safe, fixed-capacity X/Y ring, a viewport-aware streaming curve, and an optional refresh timer per widget or graphics layout. |
| Plot appearance | Local light, dark, and system themes for `PlotWidget`, with themed axes, grid, legend, and controls. Call `setTheme()` to switch at runtime. |
| Navigation | An optional toolbar with Fit to data, a Pan / Rectangle zoom toggle, and a crosshair with a coordinate readout in axis units. The zoom toggle follows the ViewBox context menu. Keyboard shortcuts F, Z, C, M, R and T act on the focused plot. |
| Measurements | Movable A/B cursors, optional snapping to original samples, curve selection, and a draggable X interval. A floating readout shows cursor differences and interval statistics, including the X positions of the extrema. |
| Export | The toolbar opens the existing export dialog. Image export can also include the floating measurement results. CSV export can read the original retained streaming samples. |
| Parameter editing | `ParameterTree` supports local light and dark themes for the tree, column headers, and editors. |
| Plotting internals | Less copying and repeated work when preparing visible data, with fixes for center-step clipping and for preserving extrema, steps, and gaps during reduction. |

## Compatibility

- The package requires **Python 3.11+**, **NumPy 2.2+**, `colorama`, and a supported Qt binding. The fork's focused checks covered **PyQt6 and PySide6 on Windows**. The upstream base also lists PyQt5 support. The fork-specific features have been verified with the Qt 6 bindings above.
- Existing imports and ordinary plots still use `import pyqtgraph as pg` and `plot()`, `PlotWidget`, or `PlotDataItem`. The toolbar is off by default. A `PlotWidget` or `ParameterTree` created without a theme uses its legacy appearance.
- An explicitly styled curve, axis, legend, or plot background keeps precedence over the theme. Each widget's theme applies locally.
- Use a separate virtual environment if you also work with the released PyQtGraph package. `pip install pyqtgraph` from PyPI installs the upstream release. Install this checkout to use the fork's additions.

## Install and try the examples

From the root of this PyQtGraph checkout, use the following commands in Windows PowerShell. Substitute `PySide6` in the install command if that is your Qt binding.

```powershell
uv venv --python 3.11
uv pip install -e . PyQt6
.\.venv\Scripts\python.exe -m pyqtgraph.examples
```

Choose **Modern Plot** for the toolbar and themes, **Live 50 kHz Sine** for a moving signal, or **Parameter Tree** to see two themed views of the same parameters. In the `pyqtgraph-upg` workspace, option **3** of `zazeni-primere.bat` launches **Live 50 kHz Sine**. Its **Sample rate** label measures **1 MS/s** from the original simulated timestamps. Hover over the label to see the range of recent sample intervals.

## Inspect a signal

```python
import pyqtgraph as pg

app = pg.mkQApp()
plot = pg.PlotWidget(
    theme='light',
    toolbar=('fit', 'pan_zoom', 'crosshair', 'measure', 'region', 'results',
             'curves', 'export', 'light', 'dark', 'system'),
    labels={'bottom': ('Time', 's'), 'left': ('Signal', 'V')},
)
curve = plot.plot([0, 1, 2, 3], [0, 2, -1, 1], name='Signal')
plot.setMeasurementCurves([curve])
plot.setCursorSnapCurve(curve)
plot.show()
pg.exec()
```

Use **Measure A/B** and **Results** for the cursor coordinates and differences. Type an exact X position, such as `2.5` or `250 ms`, in the toolbar's **A** and **B** fields. Use **X statistics** to select an interval. The results count finite original samples in that interval, including samples omitted from the drawing by downsampling. Statistics include minimum, maximum, mean, peak-to-peak, RMS, population standard deviation, and the X positions of the minimum and maximum. Non-finite samples are excluded and counted. The readout shows logarithmic axis coordinates in log10 units. See the [PlotWidget API reference](source/api_reference/widgets/plotwidget.rst) for the rules on units, interpolation, invalid samples, and export.

For a standard set of controls, pass `toolbar=True`. Pass an iterable of action names to choose the controls. The `curves` and `system` actions are optional additions to the default set.

For several plots, use `pg.GraphicsLayoutWidget(theme='light', toolbar=True)`. Click a plot to target it with the shared toolbar. Pass `toolbar=True` or a list of actions to `addPlot()` to place controls under an individual plot. Measurement and sample-rate settings belong to each plot. A plot can inherit the layout theme or set its own. See the [GraphicsLayoutWidget reference](source/api_reference/widgets/graphicslayoutwidget.rst) and try **Live 50 kHz Sine** or **Linked Streaming Plots** in the examples browser.

The [layout benchmark](../benchmarks/plot_layout_streaming.md) measures ordinary plot updates and streaming in separate widgets and a shared layout.

## Display a bounded stream

```python
import numpy as np
import pyqtgraph as pg

app = pg.mkQApp()
plot = pg.PlotWidget(theme='dark', toolbar=True)
curve = pg.StreamingPlotDataItem(100_000, name='Stream')
plot.addItem(curve)
curve.setClipToView(True)
curve.setDownsampling(auto=True, method='peak')

buffer = curve.buffer
x = np.arange(20_000) / 10_000
buffer.extend(x, np.sin(2 * np.pi * 5 * x))
plot.setXRange(1, 2, padding=0)
plot.show()
plot.startStreaming(30)
pg.exec()
```

The example seeds the buffer with two seconds of data. For live acquisition, give the producer only `buffer` and call `buffer.extend(x_batch, y_batch)` as batches arrive. Keep both arrays stable until `extend()` returns. Batches must contain equally sized, one-dimensional real arrays, and X must be finite and nondecreasing across batches. Older samples expire as the buffer fills.

Create the plot, control its timers, and update the viewport on the Qt GUI thread. Set the X range when you want the view to follow incoming data. Call `curve.refresh()` on that thread for a manual update. The timer skips refreshes while a displayed widget is hidden, for example in an inactive tab. Use `pauseStreaming()` and `resumeStreaming()` to suspend and resume the timer, or `stopStreaming()` and `startStreaming()` to stop and restart it. Acquisition can continue while the timer is paused or stopped.

To measure sample timing, add `sample_rate` to a custom toolbar and call `plot.setSampleRateSource(curve, secondsPerUnit=1)` on the GUI thread for X timestamps in seconds. The label shows the live rate from the median interval and the tooltip shows the interval range. To measure throughput when timestamps are unavailable, pass `curve.buffer` in place of `curve` and omit `secondsPerUnit`. In that mode, **Incoming** counts received samples per second, including samples that have already expired from the buffer.

`curve.getOriginalDataset()` copies the retained X/Y history. `curve.getData()` returns the displayed, potentially reduced arrays. `buffer.state()` reports the generation and retained and expired sample counts. History uses 16 bytes per sample slot, plus display and snapshot memory. Fixed-X clipping limits copies to the visible window and nearby samples, also on a log X axis and with `connect='pairs'`. Downsampling bins follow the absolute sample index, so the envelope stays stable while the view scrolls. X auto-ranging and some transforms, such as FFT, can require full-history copies. Streaming curves use uniform symbol styles and paired X/Y samples. See the [streaming API reference](source/api_reference/streaming.rst) for details.

## Theme a ParameterTree

```python
import pyqtgraph as pg
from pyqtgraph.parametertree import Parameter, ParameterTree

app = pg.mkQApp()
settings = Parameter.create(name='Settings', type='group', children=[
    {'name': 'Gain', 'type': 'float', 'value': 1.0},
])
tree = ParameterTree(theme='light')
tree.setParameters(settings, showTop=False)
tree.setTheme('dark')
tree.show()
pg.exec()
```

Use `setTheme(None)` to restore the native appearance. Theme changes preserve the existing parameters and editors. See the [ParameterTree API reference](source/api_reference/parametertree/parametertree.rst).

## Measured streaming performance

In a matched offscreen Windows test on PyQt6, the fork at `b10e2be` reached about **28.2 completed paints/s** with eight channels, two widgets, and 500,000 sample slots per channel. Stable PyQtGraph 0.14.0 reached **22.0–22.7 paints/s** with windowed input and **12.6–13.2 paints/s** with full-history input under the same workload. This measures Qt paint completion. The fork's median paint time was about 22 ms across both widgets, so the workload still fell short of the requested 60 Hz. Results depend on the machine, renderer, and workload.
