import numpy as np

from ..graphicsItems.LinearRegionItem import LinearRegionItem
from ..graphicsItems.PlotDataItem import PlotDataItem
from ..Qt import QtCore, QtGui, QtWidgets
from .. import functions as fn


def _curveCanMeasure(curve, view):
    transform, _ = curve.itemTransform(view.childGroup)
    return transform.isIdentity() and not any(
        curve.opts[key] for key in ('fftMode', 'derivativeMode', 'phasemapMode')
    )


class _CursorSamples:
    """Sorted original samples for repeated lookup on an active cursor curve."""

    def __init__(self, x, y, options):
        self.originalX, self.originalY = x, y
        self.options = options
        log_x, log_y, step = options
        if x is None or not y.size:
            self.x = self.y = self.viewX = np.empty(0)
            return
        x, y = x.astype(np.float64, copy=False), y.astype(np.float64, copy=False)
        valid = np.isfinite(y)
        if log_y:
            valid &= y > 0
        if step == 'center':
            if log_x:
                with np.errstate(invalid='ignore', divide='ignore'):
                    x = np.log10(x)
            x = 0.5 * x[:-1] + 0.5 * x[1:]
            if log_x:
                x = 10 ** x
        valid &= np.isfinite(x)
        if log_x:
            valid &= x > 0
        if not valid.all():
            x, y = x[valid], y[valid]
        if np.any(x[1:] < x[:-1]):
            order = np.argsort(x, kind='stable')
            x, y = x[order], y[order]
        self.x, self.y = x, y
        self.viewX = np.log10(x) if log_x else x

    def nearest(self, position):
        x = self.viewX
        if not x.size or not np.isfinite(position):
            return None
        right = x.searchsorted(position)
        if right == x.size or (right and position - float(x[right - 1]) <= float(x[right]) - position):
            right = x.searchsorted(x[right - 1])
        y = self.y[right]
        return float(x[right]), float(np.log10(y) if self.options[1] else y)

    def interpolate(self, position):
        x, y, view_x = self.x, self.y, self.viewX
        if not np.isfinite(position):
            return None
        right = view_x.searchsorted(position)
        if right == x.size:
            return None
        if view_x[right] == position:
            return float(y[right])
        if not right:
            return None
        left = view_x.searchsorted(view_x[right - 1])
        value = 10 ** position if self.options[0] else position
        # Scale the difference when the endpoints straddle the float range.
        if x[left] < 0 < x[right]:
            fraction = (0.5 * value - 0.5 * x[left]) / (0.5 * x[right] - 0.5 * x[left])
        else:
            fraction = (value - x[left]) / (x[right] - x[left])
        return float((1 - fraction) * y[left] + fraction * y[right])


class _PlotRegionStats(QtWidgets.QPlainTextEdit):
    """Floating readout for cursor measurements and on-demand region statistics."""

    def __init__(self, plot, parent):
        super().__init__(parent)
        self._plot = plot
        self._region = None
        self._theme = None
        self._cursorText = ''
        self._regionText = ''
        self.curves = None
        self._offset = None
        self._dragStart = None
        self.setProperty('plotResults', True)
        self.setReadOnly(True)
        self.setAccessibleName(self.tr('Measurement results'))
        self.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self._handle = QtWidgets.QLabel(self.tr('Measurement results'), self)
        self._handle.setContentsMargins(6, 0, 6, 0)
        self._handle.setCursor(QtCore.Qt.CursorShape.SizeAllCursor)
        self._handle.installEventFilter(self)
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

    def eventFilter(self, watched, event):
        if watched is getattr(self, '_handle', None):
            kind = event.type()
            if kind == QtCore.QEvent.Type.MouseButtonPress and event.button() == QtCore.Qt.MouseButton.LeftButton:
                point = event.globalPosition().toPoint() if hasattr(event, 'globalPosition') else event.globalPos()
                self._dragStart = point, self.pos()
                return True
            if self._dragStart is not None and kind == QtCore.QEvent.Type.MouseMove:
                start, origin = self._dragStart
                point = event.globalPosition().toPoint() if hasattr(event, 'globalPosition') else event.globalPos()
                self._offset = origin + point - start - self._bounds().topLeft()
                self.place()
                return True
            if kind == QtCore.QEvent.Type.MouseButtonRelease:
                self._dragStart = None
        return super().eventFilter(watched, event)

    def _bounds(self):
        widget = self.parentWidget()
        viewport = widget.viewport()
        view = self._plot.getViewBox()
        bounds = widget.mapFromScene(view.sceneBoundingRect()).boundingRect()
        bounds.translate(viewport.pos())
        bounds = bounds.intersected(viewport.geometry())
        if bounds.isEmpty():
            bounds = viewport.geometry()
        margin = min(8, max(0, (min(bounds.width(), bounds.height()) - 1) // 2))
        return bounds.adjusted(margin, margin, -margin, -margin)

    @QtCore.Slot()
    def place(self):
        if self.isHidden():
            return
        bounds = self._bounds()
        if bounds.isEmpty():
            return
        metrics = self.fontMetrics()
        lines = self.toPlainText().splitlines()
        width = max(map(metrics.horizontalAdvance, [self._handle.text(), *lines])) + 30
        width = min(max(160, width), bounds.width())
        height_limit = min(max(40, bounds.height() // 2), bounds.height())
        line_height = metrics.lineSpacing()
        handle_height = self._handle.sizeHint().height()
        height = min(height_limit, handle_height + max(1, len(lines)) * line_height + 10)
        handle_height = min(handle_height, height)
        if self.viewportMargins().top() != handle_height:
            self.setViewportMargins(0, handle_height, 0, 0)
        offset = self._offset if self._offset is not None else QtCore.QPoint(0, bounds.height() - height)
        x = bounds.left() + max(0, min(offset.x(), bounds.width() - width))
        y = bounds.top() + max(0, min(offset.y(), bounds.height() - height))
        self.setGeometry(x, y, width, height)
        self._handle.setGeometry(1, 1, max(0, width - 2), handle_height)

    @QtCore.Slot()
    def refreshRegion(self):
        if self.isHidden():
            return
        if self._region is not None and (self._region.moving or any(line.moving for line in self._region.lines)):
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
            if self.curves is not None and curve not in self.curves:
                continue
            name = curve.name() or self.tr('Curve {index}').format(index=index)
            if not _curveCanMeasure(curve, view):
                stats = self.tr('Statistics unavailable for this transformation.')
            else:
                stats = self._curveStats(curve, lower, upper)
            sections.append(f'{name}\n{stats}')
        if len(sections) == 1:
            sections.append(self.tr('No selected visible curves.') if self.curves is not None
                            else self.tr('No visible PlotDataItem curves.'))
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
