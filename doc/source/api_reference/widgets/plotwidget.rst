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

The sun and moon icons switch between the light and dark themes on the
same plot. Data, view ranges and tool positions are retained. Explicitly
supplied backgrounds, axes, plot items and curve and legend styles take
precedence. For example, pass ``pen=pg.mkPen(width=2, color='c')`` to
``plot()`` for a fixed line color and width. Run **Modern Plot** in the
examples browser to try both themes and the inspection tools.

Hover over an icon to see its command name. The toolbar controls can also
be reached with Tab and activated with Space.

**Fit to data** fits the visible plot items once using
:meth:`ViewBox.autoRange <pyqtgraph.ViewBox.autoRange>`.

**Crosshair** follows the mouse inside the plotting area. The readout shows
the current :class:`~pyqtgraph.ViewBox` coordinates at the pointer, with no
snapping to data samples. On logarithmic axes it reports log10 coordinates.

**Measure A/B** adds two labeled cursors within the current view. Drag each
cursor's vertical or horizontal line to position it. The cursors stay at
their coordinates while panning or zooming. Toggle the button off and on
to place a fresh pair within the current view.

**X statistics** adds a draggable X interval.

**Results** toggles a floating readout. It shows cursor coordinates and
the signed differences ΔX and ΔY (B minus A), using axis label units when
available. Logarithmic axes report log10 coordinates. Linear axes also
show slope when ΔX is nonzero. Frequency is shown for nonzero intervals
on a linear time axis labeled in seconds, milliseconds, microseconds
or nanoseconds. Cursor positions are free coordinates.

For the selected interval, the readout shows count, minimum, maximum,
mean, peak-to-peak, RMS and population standard deviation for each visible
:class:`~pyqtgraph.PlotDataItem`. The interval includes both endpoints and
counts finite original samples, including samples omitted by display
downsampling. Center-step samples are selected by the center of each bin
in the view. On a logarithmic X axis the selection is in log10 coordinates.
Reported Y values use the original data units. Curves with FFT, derivative,
phase-map or custom item transformations are marked unavailable.
Region statistics refresh when the overlay opens or the interval changes
and the drag finishes. To read the latest samples after a data update,
close and reopen **Results**.

**Export...** opens the export dialog with the current plot selected.
Choose a format and use the dialog's export or copy controls.

.. autoclass:: pyqtgraph.PlotWidget
    :members:

    .. automethod:: pyqtgraph.PlotWidget.__init__
