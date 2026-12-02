# Plot layout streaming benchmark

Run from the PyQtGraph checkout with either Qt binding.

```powershell
$env:PYQTGRAPH_QT_LIB = 'PyQt6'  # or 'PySide6'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = "$env:WINDIR\Fonts"
python -m benchmarks.plot_layout_streaming --frames 90 --points 12000
```

The benchmark runs four stacked plots with 12,000 samples per plot. **Legacy**
measures ordinary `PlotWidget` data updates. **Separate streaming** uses four
`PlotWidget` schedulers. **Shared layout** uses a single
`GraphicsLayoutWidget` and one scheduler. Each streaming frame appends 128
samples per curve outside the measured interval. The benchmark delivers timer
timeouts synchronously, records update and raster rendering time separately,
and verifies that the two streaming modes display identical arrays. It excludes
wall-clock timer jitter and physical display presentation.

## Windows offscreen results

Each cell is the median of three run medians in milliseconds. The baseline
was `develop` at `76898a2` with the same local downsampling code. The runs used
Python 3.12 and Qt 6.12.

| Qt | Workload | Update before | Update after | Paint before | Paint after |
|---|---|---:|---:|---:|---:|
| PyQt6 | Legacy | 1.09 | 1.08 | 7.31 | 7.35 |
| PyQt6 | Separate streaming | 1.36 | 1.37 | 6.96 | 6.87 |
| PyQt6 | Shared layout | — | 1.19 | — | 7.84 |
| PySide6 | Legacy | 1.23 | 1.23 | 8.28 | 8.29 |
| PySide6 | Separate streaming | 1.45 | 1.26 | 7.68 | 7.03 |
| PySide6 | Shared layout | — | 1.24 | — | 8.21 |

The shared layout used one view and one refresh timer. It updated slightly
faster than the separate views and took longer to rasterize the four panels in
this workload. Both modes produced the same displayed-data digest in all runs.

The workspace's existing production streaming replay also ran twice per
binding before and after the change with four channels, two widgets,
100,000 retained samples per channel, and 120 replay frames. Each run
completed 120 paints and produced identical input and display geometry digests.
