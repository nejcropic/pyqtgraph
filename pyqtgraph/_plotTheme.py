from .Qt import QtGui, QtWidgets


PLOT_GRID_ALPHA = 0.20

PLOT_THEMES = {
    'light': {
        'background': '#FFFFFF', 'toolbar': '#F8FAFC', 'foreground': '#334155',
        'axis': '#64748B', 'legend': '#FFFFFF', 'border': '#E2E8F0',
        'hover': '#E8EDF4', 'checked': '#DBEAFE',
        'curve': '#2563EB', 'secondary': '#0D9488', 'cursor_a': '#D97706',
        'cursor_b': '#0D9488',
        'palette': ('#2563EB', '#A34D00', '#087F73', '#A33378', '#6950A1', '#566200'),
    },
    'dark': {
        'background': '#111827', 'toolbar': '#1C2533', 'foreground': '#E2E8F0',
        'axis': '#94A3B8', 'legend': '#1C2533', 'border': '#334155',
        'hover': '#243249', 'checked': '#253E61',
        'curve': '#60A5FA', 'secondary': '#2DD4BF', 'cursor_a': '#FBBF24',
        'cursor_b': '#2DD4BF',
        'palette': ('#60A5FA', '#FFB36B', '#2DD4BF', '#F69BC5', '#C4B5FD', '#D4DC7D'),
    },
}


def apply_plot_theme(widget, theme):
    if widget is None or getattr(widget, '_appliedPlotTheme', None) is theme:
        return

    if theme is None:
        palette, stylesheet = widget._unthemedAppearance
        # Removing the themed stylesheet can restore Qt's cached palette.
        widget.setStyleSheet(stylesheet)
        widget.setPalette(palette)
        widget._appliedPlotTheme = None
        return
    if not hasattr(widget, '_unthemedAppearance'):
        widget._unthemedAppearance = widget.palette(), widget.styleSheet()
    widget._appliedPlotTheme = theme
    role = QtGui.QPalette.ColorRole
    palette = widget.palette()
    colors = {
        role.Window: 'background', role.Base: 'legend', role.AlternateBase: 'background',
        role.Button: 'legend', role.WindowText: 'foreground', role.Text: 'foreground',
        role.ButtonText: 'foreground', role.Highlight: 'checked',
        role.HighlightedText: 'foreground', role.ToolTipBase: 'legend',
        role.ToolTipText: 'foreground', role.Link: 'curve',
    }
    for color_role, key in colors.items():
        palette.setColor(color_role, QtGui.QColor(theme[key]))
    for color_role in (role.Text, role.WindowText, role.ButtonText):
        palette.setColor(QtGui.QPalette.ColorGroup.Disabled, color_role, QtGui.QColor(theme['axis']))
    widget.setPalette(palette)
    widget.setStyleSheet('''
        QToolBar {{
            background: {toolbar}; border: 0; border-bottom: 1px solid {border};
            padding: 2px 5px; spacing: 3px;
        }}
        QToolBar::separator {{ background: {border}; width: 1px; margin: 4px 3px; }}
        QToolButton[plotControl="true"] {{
            color: {foreground}; background: transparent;
            border: 1px solid transparent; border-radius: 4px; padding: 2px 4px;
        }}
        QPushButton {{
            color: {foreground}; background: {legend};
            border: 1px solid {border}; border-radius: 5px; padding: 4px 8px;
        }}
        QToolButton[plotControl="true"]:hover, QPushButton:hover {{ background: {hover}; }}
        QToolButton[plotControl="true"]:checked {{ background: {checked}; }}
        QToolButton[plotControl="true"]:focus, QPushButton:focus {{ border-color: {curve}; }}
        QPushButton:disabled {{ color: {axis}; }}
        QLabel, QGroupBox, QCheckBox, QRadioButton {{ color: {foreground}; }}
        QPlainTextEdit[plotResults="true"] {{
            background: {legend}; border: 1px solid {border}; border-radius: 5px;
        }}
        QPlainTextEdit[plotResults="true"] QScrollBar:vertical {{
            background: {legend}; border: 0; width: 10px; margin: 3px 0;
        }}
        QPlainTextEdit[plotResults="true"] QScrollBar::handle:vertical {{
            background: {border}; border-radius: 4px; min-height: 20px;
        }}
        QPlainTextEdit[plotResults="true"] QScrollBar::handle:vertical:hover {{ background: {axis}; }}
        QPlainTextEdit[plotResults="true"] QScrollBar::add-line:vertical,
        QPlainTextEdit[plotResults="true"] QScrollBar::sub-line:vertical {{ height: 0; }}
        QPlainTextEdit[plotResults="true"] QScrollBar::add-page:vertical,
        QPlainTextEdit[plotResults="true"] QScrollBar::sub-page:vertical {{ background: transparent; }}
        QAbstractItemView, QPlainTextEdit, QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
            color: {foreground}; background: {legend};
            selection-background-color: {checked}; selection-color: {foreground};
        }}
        QHeaderView::section {{ color: {foreground}; background: {hover}; border: 1px solid {border}; }}
        QMenu {{ background: {legend}; color: {foreground}; border: 1px solid {border}; padding: 4px; }}
        QMenu::item {{ padding: 4px 22px; border-radius: 4px; }}
        QMenu::item:selected {{ background: {checked}; color: {foreground}; }}
        QMenu::item:disabled {{ color: {axis}; }}
    '''.format_map(theme))


def validateTheme(theme):
    if theme is None:
        return 'legacy'
    if theme not in ('legacy', 'light', 'dark', 'system'):
        raise ValueError(f"Unknown plot theme {theme!r}; expected 'legacy', 'light', 'dark' or 'system'")
    return theme


def resolveTheme(theme):
    if theme == 'system':
        hints = QtWidgets.QApplication.styleHints()
        if hasattr(hints, 'colorScheme'):
            scheme = hints.colorScheme().name
            if scheme in ('Light', 'Dark'):
                return PLOT_THEMES[scheme.lower()]
        palette = QtWidgets.QApplication.palette()
        theme = 'dark' if palette.window().color().lightness() < 128 else 'light'
    return PLOT_THEMES.get(theme)


def connectSystemTheme(update, enabled):
    hints = QtWidgets.QApplication.styleHints()
    signals = [QtWidgets.QApplication.instance().paletteChanged]
    if hasattr(hints, 'colorSchemeChanged'):
        signals.append(hints.colorSchemeChanged)
    for signal in signals:
        if enabled:
            signal.connect(update)
        else:
            signal.disconnect(update)
