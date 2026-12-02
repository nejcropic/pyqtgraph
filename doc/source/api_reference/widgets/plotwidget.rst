PlotWidget
==========

Pass ``theme='light'`` or ``theme='dark'`` for coordinated plot styling
and a palette of distinguishable default curve colors. Use
``theme='system'`` to follow Qt's color scheme, with the application
palette as a fallback where Qt cannot report a scheme. Omitting the
theme, passing ``None`` or using ``'legacy'`` selects the standard
PyQtGraph appearance. Each theme is local to its plot.

Use ``toolbar=True`` to show the optional toolbar. Start with either theme::

    light = pg.PlotWidget(toolbar=True, theme='light')
    widget = pg.plot([0, 1, 2], [1, 3, 2], toolbar=True, theme='dark')
    widget.setTheme('light')

Pass an iterable of action names to display a subset, in the standard toolbar
order. The default names are ``fit``, ``pan_zoom``, ``crosshair``, ``measure``, ``region``,
``results``, ``export``, ``light`` and ``dark``. Add ``curves`` for the
**Measurement curves** menu, ``sample_rate`` for a sample rate readout,
and ``system`` for a **System theme** button::

    widget = pg.PlotWidget(
        theme='system',
        toolbar=('crosshair', 'measure', 'region', 'results', 'curves', 'sample_rate', 'system'),
    )

The sun, moon and system icons select themes on the same plot.
Data, view ranges and tool positions are retained. Explicitly
supplied backgrounds, axes, plot items and curve and legend styles take
precedence. For example, pass ``pen=pg.mkPen(width=2, color='c')`` to
``plot()`` for a fixed line color and width. Run **Modern Plot** in the
examples browser to try both themes and the inspection tools.

Hover over an icon to see its command name. The toolbar controls can also
be reached with Tab and activated with Space. The toolbar's overflow menu
contains controls that do not fit and can show the last crosshair reading.

**Fit to data** fits the visible plot items once using
:meth:`ViewBox.autoRange <pyqtgraph.ViewBox.autoRange>`.

**Rectangle zoom** switches the left mouse drag between panning and selecting
a zoom rectangle. The checked state indicates rectangle zoom and follows
changes made through the ViewBox context menu or ``setMouseMode()``.

**Crosshair** follows the mouse inside the plotting area. The readout shows
the current :class:`~pyqtgraph.ViewBox` coordinates at the pointer by default.
On logarithmic axes it reports log10 coordinates.

**Measure A/B** adds two labeled cursors within the current view. Drag each
cursor's vertical or horizontal line to position it. The cursors stay at
their coordinates while panning or zooming. Toggle the button off and on
to place a fresh pair within the current view.

**X statistics** adds a draggable X interval.

**Sample rate** can measure the rate from original X timestamps. Enable
``sample_rate`` in the toolbar and call
``plot.setSampleRateSource(curve, secondsPerUnit=1)`` for timestamps in
seconds. Use ``secondsPerUnit=0.001`` for milliseconds. The widget reports
the reciprocal of the median interval and shows the shortest and longest
intervals in the tooltip. It checks up to 1,025 recent timestamps about once
per second. The timestamps must be finite and strictly increasing. Use actual
device timestamps to measure timing variation. Generated timestamps describe
the generated sample grid. ``plot.setSampleRate(rate)`` can show a configured
rate when that is all the source supplies.

For live throughput diagnostics, call ``plot.setSampleRateSource(curve.buffer)``
for a streaming curve to show the **Incoming** rate in the same position.
The widget reads the buffer's cumulative count about
once a second and divides the change by elapsed time. It includes samples that
have expired from the retained history. You can also pass a fast callable
returning a cumulative integer count for a source outside ``StreamingBuffer``.
The label shows an em dash while waiting for a measurement, and zero when the
counter stops advancing. Pass ``None`` to clear the source and stop polling.

**Measurement curves** selects the snap curve and the curves used for A/B
sample readings and region statistics. These settings are also available via
``setCursorSnapCurve(curve)`` and ``setMeasurementCurves(curves)`` on a
widget with a toolbar. Snap mode chooses the closest X in view coordinates
and uses that sample's Y. Drag the vertical A/B lines to reposition snapped
cursors. Ties choose the lower X. Duplicate X values use the first valid
sample at that X in input order. Snap mode skips invalid samples, requires
a visible curve, and reports unavailable if it has no eligible samples.
Pass ``None`` to restore free coordinates or the default measurement selection.

**Results** toggles a floating readout. Drag its header to move it within
the plot. It shows cursor coordinates and
the signed differences ΔX and ΔY (B minus A), using axis label units when
available. Logarithmic axes report log10 coordinates. Linear axes also
show slope when ΔX is nonzero. The reciprocal interval ``1/abs(ΔX)`` is shown
on a linear time axis labeled in seconds, milliseconds, microseconds
or nanoseconds. Explicitly selected curves also show their A and B Y values
and ΔY in original Y units. Each curve is evaluated at the cursor X positions
independently. Between distinct sample X values, the readout interpolates
linearly in data units using the neighboring valid samples. Invalid samples
are skipped, including nonpositive coordinates on log axes. Outside the
curve's X extent the reading is unavailable. Center-step data uses bin centers
in view coordinates.

For the selected interval, the readout shows count, minimum, maximum,
mean, peak-to-peak, RMS and population standard deviation for each selected,
visible curve. The default selection includes all visible
:class:`~pyqtgraph.PlotDataItem`. The interval includes both endpoints and
counts finite original samples, including samples omitted by display
downsampling. Center-step samples are selected by the center of each bin
in the view. On a logarithmic X axis the selection is in log10 coordinates.
Reported Y values use the original data units. Curves with FFT, derivative,
phase-map or custom item transformations are marked unavailable.
Region statistics refresh when the overlay opens, a region drag finishes,
or the measured data or selection changes while the readout is open.

**Export...** opens the export dialog with the current plot selected.
Image and SVG exports include visible plot graphics, including cursor lines
and the region, and exclude the toolbar. In the image exporter, enable
**Include measurement results** to include the visible floating readout in
the image or clipboard copy. SVG exports omit the floating readout. CSV and
other data exporters use their usual plot data.

.. autoclass:: pyqtgraph.PlotWidget
    :members:

    .. automethod:: pyqtgraph.PlotWidget.__init__
    .. automethod:: pyqtgraph.PlotWidget.setTheme
    .. automethod:: pyqtgraph.PlotWidget.startStreaming
    .. automethod:: pyqtgraph.PlotWidget.pauseStreaming
    .. automethod:: pyqtgraph.PlotWidget.resumeStreaming
    .. automethod:: pyqtgraph.PlotWidget.stopStreaming
