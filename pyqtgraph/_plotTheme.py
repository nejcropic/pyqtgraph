from .Qt import QtGui


PLOT_THEMES = {
    'light': {
        'background': '#F8FAFC', 'foreground': '#334155', 'axis': '#64748B',
        'curve': '#2563EB', 'legend': '#FFFFFF', 'border': '#CBD5E1',
        'hover': '#E8EDF4', 'checked': '#DBEAFE',
    },
    'dark': {
        'background': '#10151E', 'foreground': '#DCE4EE', 'axis': '#64748B',
        'curve': '#60A5FA', 'legend': '#192231', 'border': '#40516A',
        'hover': '#243249', 'checked': '#253E61',
    },
}


def apply_plot_theme(widget, theme):
    if widget is None or theme is None:
        return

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
            background: {legend}; border: 0; border-bottom: 1px solid {border};
            padding: 4px; spacing: 3px;
        }}
        QToolButton[plotControl="true"], QPushButton {{
            color: {foreground}; background: {legend};
            border: 1px solid {border}; border-radius: 5px; padding: 4px 8px;
        }}
        QToolButton[plotControl="true"]:hover, QPushButton:hover {{ background: {hover}; }}
        QToolButton[plotControl="true"]:checked {{ background: {checked}; border-color: {curve}; }}
        QToolButton[plotControl="true"]:focus, QPushButton:focus {{ border-color: {curve}; }}
        QPushButton:disabled {{ color: {axis}; }}
        QLabel, QGroupBox, QCheckBox, QRadioButton {{ color: {foreground}; }}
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
