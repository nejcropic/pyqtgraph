Streaming plots
===============

Create and configure the item on the GUI thread. Give acquisition workers
only the buffer and append batches of equal-length, one-dimensional arrays.
The item requires finite, nondecreasing X values. Y may contain gaps.

.. code-block:: python

    curve = pg.StreamingPlotDataItem(1_000_000, name="Signal")
    widget.addItem(curve)
    curve.setClipToView(True)
    curve.setDownsampling(auto=True, method="peak")
    buffer = curve.buffer

    # Acquisition thread
    buffer.extend(x_batch, y_batch)

    # GUI thread, for example in a button handler
    curve.refresh()

With clip-to-view enabled and a fixed X axis in a ``ViewBox``, the item copies the visible
interval and neighbors for reduction. X auto-range, log X, pair connections
and whole-history transformations can require the full retained history.
After the first refresh a viewport change can read the latest history.
The buffer replaces its oldest samples as it fills.

Symbols use one shape, size, pen, and brush across the stream. Per-sample
styles and metadata need a data source that keeps them aligned with samples
as the viewport and retained history change.

``curve.getOriginalDataset()`` and tabular exporters use the current retained
samples. ``curve.getData()`` returns the mapped and reduced display arrays,
which correspond to ``curve.displayedGeneration``. ``buffer.state()`` reports
the live generation and the retained and expired sample counts. Snapshots
remain independent of subsequent appends.

Call ``widget.startStreaming(60)`` on a PlotWidget or GraphicsLayoutWidget
to refresh all visible streaming items at a target of 60 Hz. One timer
serves the widget, including plots in nested layouts. Unchanged
generations are skipped when the viewport is unchanged. Call
``pauseStreaming()`` and ``resumeStreaming()`` to suspend and restore automatic
refresh at the same cadence. Use ``stopStreaming()`` and ``startStreaming()``
to stop and start the timer. Manual refresh and viewport changes still work
while the timer is paused or stopped. Each widget controls its own timer.

.. autoclass:: pyqtgraph.StreamingPlotDataItem
    :members: buffer, displayedGeneration, refresh

.. autoclass:: pyqtgraph.streaming.StreamingBuffer
    :members:
