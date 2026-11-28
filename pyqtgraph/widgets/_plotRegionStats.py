import numpy as np

from ..graphicsItems.LinearRegionItem import LinearRegionItem
from ..graphicsItems.PlotDataItem import PlotDataItem
from ..Qt import QtCore, QtWidgets


class _PlotRegionStats(QtWidgets.QToolButton):
    """Show an on-demand report for the selected interval of a PlotItem."""

    def __init__(self, plot, parent):
        super().__init__(parent)
        self._plot = plot
        self._region = None
        self.setText(self.tr('Results'))
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(self)
        self._report = QtWidgets.QPlainTextEdit(menu)
        self._report.setReadOnly(True)
        self._report.setAccessibleName(self.tr('X interval statistics'))
        report_action = QtWidgets.QWidgetAction(menu)
        report_action.setDefaultWidget(self._report)
        menu.addAction(report_action)
        menu.aboutToShow.connect(self._updateReport)
        self.setMenu(menu)

    @QtCore.Slot(bool)
    def setSelectionEnabled(self, enabled):
        view = self._plot.getViewBox()
        if enabled:
            lower, upper = view.viewRange()[0]
            inset = (upper - lower) / 4
            self._region = LinearRegionItem((lower + inset, upper - inset))
            view.addItem(self._region, ignoreBounds=True)
            self._region.setZValue(-1)
        else:
            self.menu().hide()
            view.removeItem(self._region)
            self._region = None

    @QtCore.Slot()
    def _updateReport(self):
        lower, upper = self._region.getRegion()
        sections = [self.tr('X interval {lower:.6g} to {upper:.6g}').format(lower=lower, upper=upper)]
        view = self._plot.getViewBox()
        for index, curve in enumerate(self._plot.listDataItems(), 1):
            if not isinstance(curve, PlotDataItem) or not curve.isVisible():
                continue
            name = curve.name() or self.tr('Curve {index}').format(index=index)
            transform, _ = curve.itemTransform(view.childGroup)
            if not transform.isIdentity() or any(curve.opts[key] for key in ('fftMode', 'derivativeMode', 'phasemapMode')):
                stats = self.tr('Statistics unavailable for this transformation.')
            else:
                stats = self._curveStats(curve, lower, upper)
            sections.append(f'{name}\n{stats}')
        if len(sections) == 1:
            sections.append(self.tr('No visible PlotDataItem curves.'))
        self._report.setPlainText('\n\n'.join(sections))

    def _curveStats(self, curve, lower, upper):
        x, y = curve.getOriginalDataset()
        if x is None:
            return self.tr('n = 0')
        if curve.opts['logMode'][0]:
            with np.errstate(divide='ignore', invalid='ignore'):
                x = np.log10(x)
        if curve.opts['stepMode'] == 'center':
            x = 0.5 * x[:-1] + 0.5 * x[1:]
        selected = np.isfinite(x) & (lower <= x) & (x <= upper) & np.isfinite(y)
        values = y[selected].astype(np.float64, copy=False)
        if not values.size:
            return self.tr('n = 0')
        minimum, maximum = float(values.min()), float(values.max())
        scale = max(abs(minimum), abs(maximum)) or 1.0
        scaled = values / scale
        return self.tr(
            'n = {count}\nmin = {minimum:.6g}   max = {maximum:.6g}\n'
            'mean = {mean:.6g}   peak-to-peak = {peak:.6g}\nRMS = {rms:.6g}'
        ).format(count=values.size, minimum=minimum, maximum=maximum,
                 mean=scale * scaled.mean(), peak=maximum - minimum,
                 rms=scale * np.sqrt(np.mean(scaled ** 2)))
