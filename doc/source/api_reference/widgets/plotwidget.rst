PlotWidget
==========

Pass ``theme='light'`` or ``theme='dark'`` to coordinate the appearance of
the plot, legend, toolbar, context menus and export dialog. The theme is
local to the plot. Explicit plot styles take precedence. Run the **Modern
Plot** example to compare both themes with the measurement tools.

Use ``toolbar=True`` to show the plot toolbar::

    widget = pg.plot([0, 1, 2], [1, 3, 2], toolbar=True, theme='dark')

**Fit to data** fits the visible plot items once using
:meth:`ViewBox.autoRange <pyqtgraph.ViewBox.autoRange>`.

**Crosshair** follows the mouse inside the plotting area. The readout shows
the current :class:`~pyqtgraph.ViewBox` coordinates at the pointer, with no
snapping to data samples. On logarithmic axes it reports log10 coordinates.

**Measure A/B** adds two labeled cursors within the current view. Drag each
cursor's vertical or horizontal line to position it. The readout reports
the signed differences ΔX and ΔY (B minus A) in ViewBox coordinates. The
cursors stay at their coordinates while panning or zooming. Toggle the
button off and on to place a fresh pair within the current view.

**X statistics** adds a draggable X interval. Open **Results** to compute
count, minimum, maximum, mean, peak-to-peak and RMS for each visible
:class:`~pyqtgraph.PlotDataItem`. The interval includes both endpoints and
counts finite original samples, including samples omitted by display
downsampling. Center-step samples are selected by the center of each bin
in the view. On a logarithmic X axis the selection is in log10 coordinates.
Reported Y values use the original data units. Curves with FFT, derivative,
phase-map or custom item transformations are marked unavailable.
Open **Results** again to use the latest data and interval.

**Export...** opens the export dialog with the current plot selected.
Choose a format and use the dialog's export or copy controls.

.. autoclass:: pyqtgraph.PlotWidget
    :members:

    .. automethod:: pyqtgraph.PlotWidget.__init__
