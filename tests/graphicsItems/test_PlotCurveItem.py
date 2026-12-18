import numpy as np

import pyqtgraph as pg


def test_PlotCurveItem():
    p = pg.GraphicsLayoutWidget()
    p.resize(200, 150)
    p.ci.setContentsMargins(4, 4, 4, 4)  # default margins vary by platform
    p.show()
    v = p.addViewBox()
    data = np.array([1,4,2,3,np.inf,5,7,6,-np.inf,8,10,9,np.nan,-1,-2,0])
    c = pg.PlotCurveItem(data)
    v.addItem(c)
    v.autoRange()
    
    # Check auto-range works. Some platform differences may be expected.
    checkRange = np.array([[-1.1457564053237301, 16.145756405323731], [-3.076811473165955, 11.076811473165955]])
    assert np.allclose(v.viewRange(), checkRange)


def test_step_fill_with_connect_array_closes_to_baseline():
    curve = pg.PlotCurveItem(x=[0, 1, 2, 3], y=[1, 2, 1], stepMode='center', fillLevel=0,
                             connect=np.array([True, True, False]))
    path = curve.getPath()
    points = [(path.elementAt(i).x, path.elementAt(i).y, path.elementAt(i).isLineTo())
              for i in range(path.elementCount())]
    assert points[-1] == (3, 0, True)
