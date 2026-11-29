# Plot measurement latency

Windows, Python 3.12, NumPy 2.2.6 and PyQt6 on Qt's offscreen platform.
Each run used one or three curves, with the indicated number of samples
**per curve**. The curves used different, sorted float64 X grids. Display
downsampling limited the painted data to about 1,200 points per curve.
Measurements used the original arrays.

Each cell is **median / p95 in milliseconds**, before → after. The tables
compare identical inputs and events. The free-coordinate baseline is
`4dc8ade`. The snapped baseline is `a857d1c`, which added snapping before
the performance changes. Snapped runs selected all curves for the A/B
readings and region report.

The driver sent 200 mouse moves to the viewport and 160 A/B position
updates through the line setter. It issued 48 completed region changes
for each interval width. Narrow and wide intervals covered 1% and 50%
of the X view. Closed-panel region timings include region line changes
with statistics deferred. The timings cover synchronous Qt event
handling and readout updates. They exclude painting, display
presentation and new datasets arriving during a drag.

## Free coordinates

| Samples | Curves | Mouse inactive | Crosshair active | A/B active | Region, Results closed | Narrow, Results open | Wide, Results open |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 1 | .103/.139 → .113/.131 | .212/.326 → .216/.276 | .403/.458 → .311/.389 | .031/.035 → .021/.022 | .540/.565 → .473/.544 | .542/.597 → .440/.677 |
| 10,000 | 3 | .129/.147 → .129/.143 | .246/.377 → .244/.295 | .534/.711 → .336/.374 | .021/.022 → .021/.024 | .813/.917 → .602/.696 | .811/.977 → .552/.813 |
| 100,000 | 1 | .104/.178 → .106/.162 | .218/.288 → .217/.267 | .414/.500 → .314/.388 | .021/.022 → .021/.021 | .690/.801 → .473/.609 | .803/.983 → .498/.633 |
| 100,000 | 3 | .129/.142 → .125/.135 | .238/.294 → .246/.293 | .505/.559 → .335/.380 | .021/.022 → .021/.021 | .941/1.169 → .614/.749 | 1.286/1.557 → .690/.767 |
| 1,000,000 | 1 | .102/.120 → .100/.119 | .217/.263 → .217/.274 | .405/.450 → .318/.399 | .022/.022 → .021/.022 | 3.741/4.899 → .485/.609 | 8.232/9.991 → 2.461/3.838 |
| 1,000,000 | 3 | .129/.146 → .128/.152 | .250/.303 → .243/.315 | .519/.589 → .341/.387 | .021/.022 → .021/.022 | 8.868/10.762 → .676/.748 | 19.753/23.834 → 6.195/7.905 |
| 10,000,000 | 1 | .110/.141 → .103/.117 | .220/.267 → .219/.278 | .412/.514 → .316/.368 | .021/.033 → .021/.023 | 27.462/28.428 → .612/.758 | 90.948/97.962 → 31.613/35.356 |
| 10,000,000 | 3 | .137/.163 → .127/.152 | .258/.320 → .239/.301 | .567/.919 → .341/.428 | .023/.025 → .021/.022 | 80.596/86.941 → 1.033/1.310 | 253.193/263.759 → 83.678/90.135 |

## Snapped with per-curve A/B readings

| Samples | Curves | Mouse inactive | Crosshair active | A/B active | Region, Results closed | Narrow, Results open | Wide, Results open |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 1 | .111/.228 → .100/.192 | .264/.360 → .254/.454 | .578/.790 → .482/.608 | .021/.022 → .021/.022 | .568/.689 → .460/.611 | .569/.635 → .442/.494 |
| 10,000 | 3 | .126/.151 → .128/.142 | .296/.501 → .271/.329 | .763/.845 → .576/.812 | .021/.034 → .021/.022 | .841/.941 → .670/.796 | .869/.939 → .630/1.866 |
| 100,000 | 1 | .102/.109 → .103/.124 | .242/.295 → .240/.316 | .552/.639 → .467/.577 | .021/.022 → .025/.026 | .631/.838 → .464/.521 | .708/.811 → .491/.683 |
| 100,000 | 3 | .128/.203 → .131/.152 | .289/.376 → .277/.334 | .778/.951 → .558/.640 | .021/.022 → .021/.024 | 1.054/1.862 → .639/.707 | 1.241/1.552 → .734/1.085 |
| 1,000,000 | 1 | .104/.119 → .103/.118 | .264/.324 → .238/.292 | .554/.674 → .463/.526 | .021/.022 → .021/.023 | 3.146/3.938 → .474/.531 | 7.845/8.888 → 2.108/2.645 |
| 1,000,000 | 3 | .140/.167 → .129/.147 | .294/.381 → .272/.321 | .775/.877 → .544/.621 | .022/.025 → .021/.022 | 6.671/7.584 → .683/.889 | 19.146/23.036 → 5.562/7.411 |
| 10,000,000 | 1 | .108/.181 → .108/.139 | .309/.530 → .258/.348 | .614/.846 → .489/.644 | .021/.023 → .031/.052 | 27.088/28.048 → .601/.682 | 91.595/103.299 → 31.464/34.723 |
| 10,000,000 | 3 | .131/.148 → .132/.149 | .281/.350 → .272/.340 | .760/.874 → .566/.659 | .021/.029 → .021/.022 | 81.227/89.745 → 1.137/1.730 | 256.506/264.265 → 83.497/89.918 |

## Profile and limits

- Across eight narrow updates with three 10M-sample curves, `_curveStats`
  used 630 ms of 651 ms profiled before. It used 5 ms of 11 ms after.
  Ordered, finite, contiguous float64 X arrays are verified once per dataset.
  Subsequent updates binary-search the closed interval and reduce the
  selected Y slice. RMS reuses the scaled mean and standard deviation.
- Across 20 snapped A/B updates in the same configuration, overlay
  placement dropped from about 6 ms to 3 ms total by reusing unchanged
  line widths. Crosshair dispatch changed little. The region report
  digests matched across all comparable cases at the final narrow and
  wide intervals.
- Opening Results for three 10M-sample curves took 80.2 → 17.9 ms in
  free mode and 111.5 → 46.2 ms in snapped mode. These are individual
  observations that include initial data checks or cursor preparation.
  Wide selections still spend time proportional to the selected samples
  on the GUI thread. Unsorted, log-X, center-step, non-contiguous and
  other X dtypes use the general region path.

## Reproduce

Run from the repository root with the same virtual environment and Qt
settings for each revision. Copy the driver to a shared path and set
`PYTHONPATH` to the checkout being measured when running older revisions.
Use `--modes free` for `4dc8ade`. Each JSON result includes the workload
parameters, latencies and report digest.

```powershell
$env:PYQTGRAPH_QT_LIB = 'PyQt6'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
python -m benchmarks.plot_measurements --output measurements.json
python -m benchmarks.plot_measurements --sizes 10000000 --curves 3 --modes snapped --profile
```
