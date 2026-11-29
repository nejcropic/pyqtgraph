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

With clip-to-view enabled and a fixed X axis, the item copies the visible
interval and neighbors for reduction. X auto-range, log X, pair connections
and whole-history transformations can require the full retained history.
After the first refresh a viewport change can read the latest history.
The buffer replaces its oldest samples as it fills.

``curve.getOriginalDataset()`` and tabular exporters use the current retained
samples. ``curve.getData()`` returns the mapped and reduced display arrays,
which correspond to ``curve.displayedGeneration``. ``buffer.state()`` reports
the live generation and the retained and expired sample counts. Snapshots
remain independent of subsequent appends.

.. autoclass:: pyqtgraph.StreamingPlotDataItem
    :members: buffer, displayedGeneration, refresh

.. autoclass:: pyqtgraph.streaming.StreamingBuffer
    :members:
