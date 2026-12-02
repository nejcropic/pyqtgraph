"""Local theme handling shared by plot views."""

from .. import functions as fn, getConfigOption
from .._plotTheme import apply_plot_theme, connectSystemTheme, resolveTheme, validateTheme
from ..Qt import QtCore


class _PlotViewTheme:
    def _themedBackground(self, theme, background):
        self._manageBackground = isinstance(background, str) and background == 'default'
        self._themeName = validateTheme(theme)
        self._plotTheme = resolveTheme(self._themeName)
        if self._plotTheme is not None and self._manageBackground:
            return self._plotTheme['background']
        return background

    def _initSystemTheme(self):
        if self._themeName == 'system':
            connectSystemTheme(self._updateSystemTheme, True)

    def setTheme(self, theme):
        """Apply a local theme: ``'legacy'``, ``'light'``, ``'dark'`` or ``'system'``.

        ``None`` is an alias for ``'legacy'``. The plot and measurement items
        stay in place.
        """
        name = validateTheme(theme)
        if self._themeName != name:
            if self._themeName == 'system':
                connectSystemTheme(self._updateSystemTheme, False)
            self._themeName = name
            if name == 'system':
                connectSystemTheme(self._updateSystemTheme, True)
        self._applyTheme(resolveTheme(name))

    @QtCore.Slot()
    def _updateSystemTheme(self):
        self._applyTheme(resolveTheme('system'))

    def _applyTheme(self, theme):
        previous = self._plotTheme
        if previous is theme:
            self._applyPlotThemes(theme)
            return
        self._plotTheme = theme
        if self._manageBackground:
            old = previous['background'] if previous else 'default'
            brush = fn.mkBrush(previous['background'] if previous else getConfigOption('background'))
            if isinstance(self._background, str) and self._background == old and self.backgroundBrush() == brush:
                self.setBackground(theme['background'] if theme else 'default')
            else:
                self._manageBackground = False
        apply_plot_theme(self.scene().exportDialog, theme)
        self._applyPlotThemes(theme)

    def _disconnectTheme(self):
        if self._themeName == 'system':
            connectSystemTheme(self._updateSystemTheme, False)
