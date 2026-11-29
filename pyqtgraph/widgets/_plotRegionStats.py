import numpy as np

from ..graphicsItems.LinearRegionItem import LinearRegionItem
from ..graphicsItems.PlotDataItem import PlotDataItem
from ..Qt import QtCore, QtGui, QtWidgets
from .. import functions as fn


class _PlotRegionStats(QtWidgets.QPlainTextEdit):
    """Floating readout for cursor measurements and on-demand region statistics."""

    def __init__(self, plot, parent):
        super().__init__(parent)
        self._plot = plot
        self._region = None
        self._theme = None
        self._cursorText = ''
        self._regionText = ''
        self.setProperty('plotResults', True)
        self.setReadOnly(True)
        self.setAccessibleName(self.tr('Measurement results'))
        self.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.hide()

    @QtCore.Slot(bool)
    def setSelectionEnabled(self, enabled):
        view = self._plot.getViewBox()
        if enabled:
            lower, upper = view.viewRange()[0]
            inset = (upper - lower) / 4
            self._region = LinearRegionItem((lower + inset, upper - inset))
            view.addItem(self._region, ignoreBounds=True)
            self._region.setZValue(-1)
            self._region.sigRegionChangeFinished.connect(self.refreshRegion)
            self.setTheme(self._theme)
        else:
            self._region.sigRegionChangeFinished.disconnect(self.refreshRegion)
            view.removeItem(self._region)
            self._region = None

    def setTheme(self, theme):
        self._theme = theme
        if self._region is None:
            return
        color = fn.mkColor(theme['secondary'] if theme else self._plot.getAxis('bottom').textPen().color())
        pen = fn.mkPen(color)
        hover = fn.mkPen(color, width=2)
        for line in self._region.lines:
            line.setPen(pen)
            line.setHoverPen(hover)
        color.setAlphaF(0.10)
        self._region.setBrush(color)
        color.setAlphaF(0.16)
        self._region.setHoverBrush(color)

    def setCursorText(self, text):
        self._cursorText = text
        self._updateText()

    def _updateText(self):
        if self.isHidden():
            return
        text = '\n\n'.join(section for section in (self._cursorText, self._regionText) if section)
        if self.toPlainText() != text:
            scroll = self.verticalScrollBar().value()
            self.setPlainText(text)
            self.place()
            self.verticalScrollBar().setValue(scroll)

    @QtCore.Slot()
    def place(self):
        if self.isHidden():
            return
        widget = self.parentWidget()
        view = self._plot.getViewBox()
        bounds = widget.mapFromScene(view.sceneBoundingRect()).boundingRect()
        bounds.translate(widget.viewport().pos())
        bounds = bounds.intersected(widget.viewport().geometry()).adjusted(8, 8, -8, -8)
        if bounds.isEmpty():
            return
        metrics = self.fontMetrics()
        lines = self.toPlainText().splitlines()
        width = max((metrics.horizontalAdvance(line) for line in lines), default=0) + 30
        width = min(max(160, width), bounds.width())
        height_limit = min(max(40, bounds.height() // 2), bounds.height())
        line_height = metrics.lineSpacing()
        visible_lines = max(1, (height_limit - 10) // line_height)
        height = min(height_limit, min(max(1, len(lines)), visible_lines) * line_height + 10)
        self.setGeometry(bounds.left(), bounds.bottom() - height + 1, width, height)

    @QtCore.Slot()
    def refreshRegion(self):
        if self.isHidden():
            return
        self._regionText = self._regionReport() if self._region is not None else ''
        self._updateText()

    def _regionReport(self):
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
        return '\n\n'.join(sections)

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
        axis = self._plot.getAxis('left')
        unit = f' {axis.labelUnits}' if axis.labelUnits else ''
        stats = (
            (self.tr('n'), str(values.size)),
            (self.tr('min'), f'{minimum:.6g}{unit}'),
            (self.tr('max'), f'{maximum:.6g}{unit}'),
            (self.tr('peak-to-peak'), f'{maximum - minimum:.6g}{unit}'),
            (self.tr('mean'), f'{scale * scaled.mean():.6g}{unit}'),
            (self.tr('RMS'), f'{scale * np.sqrt(np.mean(scaled ** 2)):.6g}{unit}'),
            (self.tr('Std. dev.'), f'{scale * scaled.std():.6g}{unit}'),
        )
        width = max(len(label) for label, _ in stats)
        return '\n'.join(f'{label:<{width}} = {value}' for label, value in stats)
