GraphicsLayoutWidget
====================

A layout can share one toolbar across its plots. Click a plot to target it,
or call :meth:`~pyqtgraph.GraphicsLayoutWidget.setActivePlot` from your application.
The first visible plot is selected initially. When the target is hidden or
removed, the toolbar selects the next available plot. It hides when there
are no visible plots.

.. code-block:: python

    layout = pg.GraphicsLayoutWidget(theme='light', toolbar=True)
    clean = layout.addPlot(row=0, col=0, title='Clean signal')
    noisy = layout.addPlot(row=1, col=0, title='Noisy signal',
                           toolbar=('fit', 'crosshair', 'sample_rate'))
    noisy.setXLink(clean)
    noisy.setSampleRate(1_000)
    layout.show()

The shared toolbar and the optional controls below an individual plot accept
the same action names as :class:`~pyqtgraph.PlotWidget`. Both control the same
tools when they target the same plot. A/B cursors, region selections, results,
snap curves, and sample-rate sources belong to their individual PlotItems.
Switching the toolbar target preserves their settings. A crosshair follows the
mouse only within its plot. Use the PlotItem methods to select measurement
curves or configure sample rates.

:meth:`~pyqtgraph.GraphicsLayoutWidget.setTheme` changes the layout background
and styles plots that inherit the layout theme, including plots in nested
layouts. A constructor theme or :meth:`~pyqtgraph.PlotItem.setTheme` selects
an explicit theme for one panel. The toolbar's theme buttons target that
panel. Explicit curve pens, custom axes, and ViewBox backgrounds keep
their settings.

Call ``layout.startStreaming(30)`` to refresh visible streaming curves across
the layout, independent of the selected plot. Buffer writers can keep
appending from acquisition threads. Call the scheduler controls on the GUI
thread. See :doc:`../streaming`.

The toolbar's **Export** command selects the active plot in the export
dialog. Image export can also include visible measurement reports for the
exported plot or the whole layout. The toolbars are outside the exported
scene. Run **Live 50 kHz Sine** and **Linked Streaming Plots** in the examples
browser to try both types of controls.

.. autoclass:: pyqtgraph.GraphicsLayoutWidget
    :members:

    .. automethod:: pyqtgraph.GraphicsLayoutWidget.__init__
    .. automethod:: pyqtgraph.GraphicsLayoutWidget.setTheme
    .. automethod:: pyqtgraph.GraphicsLayoutWidget.startStreaming
    .. automethod:: pyqtgraph.GraphicsLayoutWidget.pauseStreaming
    .. automethod:: pyqtgraph.GraphicsLayoutWidget.resumeStreaming
    .. automethod:: pyqtgraph.GraphicsLayoutWidget.stopStreaming
