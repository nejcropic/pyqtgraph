import warnings
from unittest.mock import patch

import numpy as np
import pytest

import pyqtgraph as pg
from pyqtgraph.Qt import QtGui

pg.mkQApp()


def test_bool():
    truths = np.random.randint(0, 2, size=(100,)).astype(bool)
    pdi = pg.PlotDataItem(truths)
    xdata, ydata = pdi.getData()
    assert ydata.dtype == np.uint8

def test_bound_formats():
    for datatype in (bool, np.uint8, np.int16, float):
        truths = np.random.randint(0, 2, size=(100,)).astype(datatype)
        pdi_scatter = pg.PlotDataItem(truths, symbol='o', pen=None)
        pdi_line    = pg.PlotDataItem(truths)
        bounds = pdi_scatter.dataBounds(1)
        assert isinstance(bounds[0], float), 'bound 0 is not float for scatter plot of '+str(datatype)
        assert isinstance(bounds[0], float), 'bound 1 is not float for scatter plot of '+str(datatype)
        bounds = pdi_line.dataBounds(1)
        assert isinstance(bounds[0], float), 'bound 0 is not float for line plot of '+str(datatype)
        assert isinstance(bounds[0], float), 'bound 1 is not float for line plot of '+str(datatype)

def test_fft():
    f = 20.
    x = np.linspace(0, 1, 1000)
    y = np.sin(2 * np.pi * f * x)
    pd = pg.PlotDataItem(x, y)
    pd.setFftMode(True)
    x, y = pd.getData()
    assert abs(x[np.argmax(y)] - f) < 0.03

    x = np.linspace(0, 1, 1001)
    y = np.sin(2 * np.pi * f * x)
    pd.setData(x, y)
    x, y = pd.getData()
    assert abs(x[np.argmax(y)]- f) < 0.03

    pd.setLogMode(True, False)
    x, y = pd.getData()
    assert abs(x[np.argmax(y)] - np.log10(f)) < 0.01

def test_setData():
    pdi = pg.PlotDataItem()

    #test empty data
    pdi.setData([])

    #test y data
    y = list(np.random.normal(size=100))
    pdi.setData(y)
    assert len(pdi.xData) == 100
    assert len(pdi.yData) == 100

    #test x, y data
    y += list(np.random.normal(size=50))
    x = np.linspace(5, 10, 150)

    pdi.setData(x, y)
    assert len(pdi.xData) == 150
    assert len(pdi.yData) == 150
    
    #test clear by empty call
    pdi.setData()
    assert pdi.xData is None
    assert pdi.yData is None

    #test dict of x, y list
    y += list(np.random.normal(size=50))
    x = list(np.linspace(5, 10, 200))
    pdi.setData({'x': x, 'y': y})
    assert len(pdi.xData) == 200
    assert len(pdi.yData) == 200

    #test clear by zero length arrays call
    pdi.setData([],[])
    assert pdi.xData is None
    assert pdi.yData is None

    # recarray (issue #3275)
    data = np.recarray((10,), dtype=[('x', float), ('y', float)])
    data["x"] = np.linspace(0, 1, len(data))
    data["y"] = np.linspace(10, 20, len(data))
    pdi.setData(data)
    assert all(pdi.xData == data["x"])
    assert all(pdi.yData == data["y"])

    # array with named fields
    data = np.array([(1, 2), (3, 4), (5, 6)], dtype=[("x", float), ("y", float)])
    pdi.setData(data)
    assert all(pdi.xData == data["x"])
    assert all(pdi.yData == data["y"])

def test_nonfinite():
    def _assert_equal_arrays(a1, a2):
        assert a1.shape == a2.shape
        for ( xtest, xgood ) in zip( a1, a2 ):
            assert( (xtest == xgood) or (np.isnan(xtest) and np.isnan(xgood) ) ) 
        
    x = np.array([-np.inf, 0.0, 1.0,  2.0  , np.nan,   4.0 , np.inf])
    y = np.array([    1.0, 0.0,-1.0, np.inf,   2.0 , np.nan,   0.0 ])
    pdi = pg.PlotDataItem(x, y)
    dataset = pdi._getDisplayDataset()
    _assert_equal_arrays( dataset.x, x )
    _assert_equal_arrays( dataset.y, y )
   
    with warnings.catch_warnings(): 
        warnings.simplefilter("ignore")
        x_log = np.log10(x)
        y_log = np.log10(y)
    x_log[ ~np.isfinite(x_log) ] = np.nan
    y_log[ ~np.isfinite(y_log) ] = np.nan

    pdi.setLogMode(True, True)
    dataset = pdi._getDisplayDataset()
    _assert_equal_arrays( dataset.x, x_log )
    _assert_equal_arrays( dataset.y, y_log )

def test_opts():
    # test that curve and scatter plot properties get updated from PlotDataItem methods
    y = list(np.random.normal(size=100))
    x = np.linspace(5, 10, 100)
    pdi = pg.PlotDataItem(x, y)
    pen = QtGui.QPen( QtGui.QColor('#FF0000') )
    pen2 = QtGui.QPen( QtGui.QColor('#FFFF00') )
    brush = QtGui.QBrush( QtGui.QColor('#00FF00'))
    brush2 = QtGui.QBrush( QtGui.QColor('#00FFFF'))
    float_value = 1.0 + 20*np.random.random()
    pen2.setWidth( int(float_value) )
    pdi.setPen(pen)
    assert pdi.curve.opts['pen'] == pen
    pdi.setShadowPen(pen2)
    assert pdi.curve.opts['shadowPen'] == pen2
    pdi.setFillLevel( float_value )
    assert pdi.curve.opts['fillLevel'] == float_value
    pdi.setFillBrush(brush2)
    assert pdi.curve.opts['brush'] == brush2

    pdi.setSymbol('t')
    assert pdi.scatter.opts['symbol'] == 't'
    pdi.setSymbolPen(pen)
    assert pdi.scatter.opts['pen'] == pen
    pdi.setSymbolBrush(brush)
    assert pdi.scatter.opts['brush'] == brush
    pdi.setSymbolSize( float_value )
    assert pdi.scatter.opts['size'] == float_value

def test_clear():
    y = list(np.random.normal(size=100))
    x = np.linspace(5, 10, 100)
    pdi = pg.PlotDataItem(x, y)
    pdi.clear()

    assert pdi.xData is None
    assert pdi.yData is None

def test_clear_in_step_mode():
    w = pg.PlotWidget()
    c = pg.PlotDataItem([1,4,2,3], [5,7,6], stepMode="center")
    w.addItem(c)
    c.clear()

def test_clipping():
    y = np.random.normal(size=150)
    x = np.exp2(np.linspace(5, 10, 150))  # non-uniform spacing

    w = pg.PlotWidget(autoRange=True, downsample=5)
    c = pg.PlotDataItem(x, y)
    w.addItem(c)

    c.setClipToView(True)
    for x_min in range(-200, 2**10 - 100, 100):
        x_max = x_min + 100
        w.setXRange(x_min, x_max, padding=0)
        xDisp, _ = c.getData()
        # vr = c.viewRect()
        if len(xDisp) > 3: # check that all points except the first and last are on screen
            assert( xDisp[ 1] >= x_min and xDisp[ 1] <= x_max )
            assert( xDisp[-2] >= x_min and xDisp[-2] <= x_max )

    c.setDownsampling(ds=1) # disable downsampling
    for x_min in range(-200, 2**10 - 100, 100):
        x_max = x_min + 100
        w.setXRange(x_min, x_max, padding=0)
        xDisp, _ = c.getData()
        # vr = c.viewRect() # this tends to be out of data, so we check against the range that we set
        if len(xDisp) > 3: # check that all points except the first and last are on screen
            assert( xDisp[ 0] == x[ 0] or xDisp[ 0] < x_min ) # first point should be unchanged, or off-screen
            assert( xDisp[ 1] >= x_min and xDisp[ 1] <= x_max )
            assert( xDisp[-2] >= x_min and xDisp[-2] <= x_max )
            assert( xDisp[-1] == x[-1] or xDisp[-1] > x_max ) # last point should be unchanged, or off-screen

    c.setData(x=np.zeros_like(y), y=y) # test zero width data set:
    # test center and expected number of remaining data points
    for center, num in ((-100.,1), (100.,1), (0.,len(y)) ):
        # when all elements are off-screen, only one will be kept
        # when all elements are on-screen, all should be kept
        # and the code should not crash for zero separation
        w.setXRange( center-50, center+50, padding=0 )
        xDisp, yDisp = c.getData()
        assert len(xDisp) == num
        assert len(yDisp) == num

    w.close()

def test_clip_to_view_keeps_center_step_edges():
    w = pg.PlotWidget()
    w.disableAutoRange()
    w.setXRange(-1, 11, padding=0)
    x = np.array([0., 1., 3., 6., 10.])
    y = np.array([2., 4., 6., 8.])
    item = w.plot(x, y, stepMode='center', symbol='o')
    item.setClipToView(True)

    for left, right, start, stop in (
        (1.25, 2.75, 1, 3),
        (6.25, 9, 3, 4),
        (-3, -2, 0, 1),
        (12, 13, 3, 4),
    ):
        w.setXRange(left, right, padding=0)
        display_x, display_y = item.getData()
        np.testing.assert_array_equal(display_x, x[start:stop + 1])
        np.testing.assert_array_equal(display_y, y[start:stop])
        scatter_x, scatter_y = item.scatter.getData()
        np.testing.assert_array_equal(scatter_x, (x[start:stop] + x[start + 1:stop + 1]) / 2)
        np.testing.assert_array_equal(scatter_y, display_y)
        assert not item.curve.getPath().isEmpty()

    item.setData(x, y + 10)
    np.testing.assert_array_equal(item.getData()[1], [18.])
    w.close()

def test_downsampling_with_connect():
    # Test that down sampling and view clipping works correctly when using the connect vector
    x = np.linspace(0.0, 7.0, num=1000)
    x = np.concatenate((x[:300], x[700:]))
    y = np.sin(x)
    connect = np.ones(len(x), dtype=bool)
    connect[299] = False
    nc = (x[~connect].item(), y[~connect].item())
    w = pg.PlotWidget()
    c = pg.PlotDataItem(x, y, connect=connect)
    w.addItem(c)
    c.setClipToView(True)
    w.setXRange(1.0, 6.0)

    # verify that the connect vector is clipped correctly
    xs, ys = c.getData()
    cs = c.curve.opts['connect']
    assert len(xs) == len(cs)
    assert nc == (xs[~cs].item(), ys[~cs].item())

    c.setClipToView(False)
    w.setXRange(0.0, 7.0)
    for method in ['subsample', 'mean', 'peak']:
        c.setDownsampling(5, method=method)
        # verify that the connect vector is downsampled to the same size
        xs, _ = c.getData()
        cs = c.curve.opts['connect']
        assert len(xs) == len(cs)

    w.close()


def test_peak_retains_partial_bin_and_original_extrema_order():
    item = pg.PlotDataItem(np.arange(7), [1, -5, 4, 2, 3, 8, -9])
    item.setDownsampling(4, method='peak')
    x, y = item.getData()
    np.testing.assert_array_equal(x, [1, 2, 5, 6])
    np.testing.assert_array_equal(y, [-5, 4, 8, -9])


@pytest.mark.parametrize('connect', ['auto', 'finite', np.array([1, 0, 0, 1, 1, 1], dtype=bool)])
def test_peak_keeps_finite_extrema_on_both_sides_of_gap(connect):
    item = pg.PlotDataItem(np.arange(6), [1, 9, np.nan, -8, 4, 1], connect=connect)
    item.setDownsampling(10, method='peak')
    x, y = item.getData()
    np.testing.assert_array_equal(x, [0, 1, 3, 4])
    np.testing.assert_array_equal(y, [1, 9, -8, 4])
    assert not item.curve.opts['connect'][1]
    assert sum(item.curve.getPath().elementAt(i).isMoveTo()
               for i in range(item.curve.getPath().elementCount())) == 2


@pytest.mark.parametrize('method', ['subsample', 'mean', 'peak'])
def test_center_step_downsampling_keeps_terminal_edge(method):
    item = pg.PlotDataItem(
        np.arange(6), [0, -3, 4, 5, -6], stepMode='center', symbol='o'
    )
    item.setDownsampling(3, method=method)
    x, y = item.getData()
    assert x[0] == 0 and x[-1] == 5
    assert len(x) == len(y) + 1
    assert np.all(np.diff(x) > 0)
    assert not item.curve.getPath().isEmpty()
    np.testing.assert_array_equal(item.scatter.getData()[0], (x[:-1] + x[1:]) / 2)


def test_subsampling_does_not_bridge_connection_mask():
    item = pg.PlotDataItem(np.arange(8), np.arange(8),
                           connect=np.array([1, 0, 1, 1, 1, 1, 1, 1], dtype=bool))
    item.setDownsampling(3, method='subsample')
    x, _ = item.getData()
    assert x[0] == 0 and x[1] == 2
    assert not item.curve.opts['connect'][0]


def test_center_step_mask_breaks_between_intervals():
    item = pg.PlotDataItem(np.arange(4), [2, 5, 8], stepMode='center',
                           connect=np.array([False, True, True]))
    item.setDownsampling(4, method='peak')
    path = item.curve.getPath()
    assert path.elementCount() == 6
    assert path.elementAt(2).isMoveTo()
    assert path.elementAt(2).x == 1 and path.elementAt(2).y == 5


def test_dynamic_range_limit_keeps_infinite_gap():
    widget = pg.PlotWidget()
    widget.disableAutoRange()
    widget.setYRange(-1, 1, padding=0)
    item = widget.plot(np.arange(5), [0., 1e8, np.inf, -1e8, 0.])
    item.setDynamicRangeLimit(10)
    assert np.isposinf(item.getData()[1][2])
    assert item.curve.opts['connect'] == 'finite'
    widget.close()

def test_auto_downsampling_uses_finite_x_for_spacing():
    w = pg.PlotWidget()
    w.disableAutoRange()
    w.setXRange(0, w.getViewBox().width() * 20.5, padding=0)
    item = w.plot()
    item.setDownsampling(auto=True, method='subsample')

    finite_x = np.arange(16, dtype=float)
    with_gaps = np.insert(finite_x, [0, 7, len(finite_x)], [-np.inf, np.nan, np.inf])
    for x, selected in (
        (finite_x, np.arange(0, 16, 4)),
        (with_gaps, [1, 5, 9, 13, 17]),
        (np.full(16, np.nan), np.arange(16)),
    ):
        y = np.arange(len(x), dtype=float)
        item.setData(x, y)
        actual_x, actual_y = item.getData()
        np.testing.assert_array_equal(actual_x, x[selected])
        np.testing.assert_array_equal(actual_y, y[selected])

    w.close()

def test_auto_downsampling_and_dynamic_range_check_finite_x_once():
    w = pg.PlotWidget()
    w.disableAutoRange()
    w.setXRange(0, w.getViewBox().width() * 20.5, padding=0)
    item = w.plot()
    item.setDownsampling(auto=True, method='subsample')
    x = np.arange(16, dtype=float)
    y = -x

    with patch.object(np, 'isfinite', wraps=np.isfinite) as isfinite:
        item.setData(x, y)
    raw_x, _ = item.getOriginalDataset()
    assert sum(call.args[0] is raw_x for call in isfinite.call_args_list) == 1
    display_x, display_y = item.getData()
    np.testing.assert_array_equal(display_x, x[::4])
    np.testing.assert_array_equal(display_y, y[::4])

    w.close()

@pytest.mark.parametrize('with_mask', [False, True])
def test_dynamic_range_reuses_peak_geometry_within_hysteresis(with_mask):
    w = pg.PlotWidget()
    w.disableAutoRange()
    w.setYRange(-1, 1, padding=0)
    x = np.arange(24, dtype=float)
    y = np.tile([-1e8, 1e8], 12)
    connect = np.ones(len(y), dtype=bool)
    connect[3] = False
    item = w.plot(x, y, connect=connect if with_mask else 'auto')
    item.setDownsampling(ds=4, method='peak')
    item.setDynamicRangeLimit(10)
    previous_x, previous_y = item.getData()
    np.testing.assert_array_equal(previous_y, np.tile([-19, 19], 6))

    with patch.object(np, 'empty', wraps=np.empty) as empty:
        w.setYRange(-1.1, 1.1, padding=0)
    display_x, display_y = item.getData()
    np.testing.assert_array_equal(display_x, previous_x)
    np.testing.assert_array_equal(display_y, previous_y)
    if with_mask:
        expected_connect = np.ones(len(display_x), dtype=bool)
        expected_connect[1] = False
        np.testing.assert_array_equal(item.curve.opts['connect'], expected_connect)
    else:
        assert not any(call.args == ((6, 2),) for call in empty.call_args_list)

    # A large zoom crosses the hysteresis threshold and needs fresh geometry.
    w.setYRange(-0.01, 0.01, padding=0)
    np.testing.assert_allclose(item.getData()[1], np.tile([-0.19, 0.19], 6))
    np.testing.assert_array_equal(item.getOriginalDataset()[1], y)
    w.close()

def test_dataBounds_curve_and_scatter():
    # in step mode the scatter sits at the bin centres while the curve spans
    # the bin edges; the merged upper bound must come from the curve
    w = pg.PlotWidget()
    x = np.arange(11.)
    y = np.arange(10.)
    item = pg.PlotDataItem(x, y, stepMode='center', symbol='o')
    w.addItem(item)

    assert item.curve.dataBounds(0)[1] == 10
    assert item.scatter.dataBounds(0)[1] == 9.5
    assert item.dataBounds(0)[1] == 10

    w.close()


@pytest.mark.parametrize('method', ['subsample', 'mean', 'peak'])
@pytest.mark.parametrize('center', [False, True])
def test_reduction_bins_follow_absolute_sample_index(method, center):
    from pyqtgraph.graphicsItems._plotDownsampling import reducePlotData

    rng = np.random.default_rng(3)
    y = rng.normal(size=500)
    x = np.arange(len(y) + center, dtype=float)
    step = 'center' if center else None
    full_x, full_y, _ = reducePlotData(x, y, 7, method, step, 'all', None, True, True)
    for start in (1, 6, 7, 30):
        # A window starting at another sample keeps the bins of the full reduction.
        part_x, part_y, _ = reducePlotData(x[start:], y[start:], 7, method, step, 'all', None, True, True, start)
        edge = -(-start // 7) * 7  # first absolute bin edge in the window
        keep_full, keep_part = full_x[:len(full_y)] >= edge, part_x[:len(part_y)] >= edge
        np.testing.assert_array_equal(part_x[:len(part_y)][keep_part], full_x[:len(full_y)][keep_full])
        np.testing.assert_array_equal(part_y[keep_part], full_y[keep_full])
        if method == 'peak':
            assert part_y.min() == y[start:].min() and part_y.max() == y[start:].max()
    # Without an offset, reduction is unchanged.
    np.testing.assert_array_equal(reducePlotData(x, y, 7, method, step, 'all', None, True, True, 0)[1], full_y)


def test_peak_envelope_is_stable_while_panning_clipped_data():
    w = pg.PlotWidget()
    w.resize(400, 200)
    w.disableAutoRange()
    i = np.arange(200_000, dtype=float)
    item = w.plot(i, np.sin(2 * np.pi * i / 20) + np.sin(i / 3e3))
    item.setClipToView(True)
    item.setDownsampling(auto=True, method='peak')
    frames = []
    for lo in (10_000, 11_234, 12_468):
        w.setXRange(lo, lo + 50_000, padding=0)
        x, y = item.getData()
        frames.append({(px, py) for px, py in zip(x, y) if 13_000 < px < 59_000})
    for first, second in zip(frames, frames[1:]):
        assert len(first) > 100 and first == second
    w.close()
