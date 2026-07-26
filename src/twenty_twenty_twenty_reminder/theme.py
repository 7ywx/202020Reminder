from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

THEME_MODES = ("system", "light", "dark")

_DARK_REPLACEMENTS = {
    "#ffffff": "#111827",
    "#f8fafc": "#0f172a",
    "#f7fbff": "#111c2f",
    "#f5f7fa": "#172033",
    "#f4f7fb": "#0b1220",
    "#eef6ff": "#0f1b30",
    "#e8f8ef": "#102b23",
    "#e4eaf2": "#334155",
    "#e2e8f0": "#334155",
    "#dfe7f1": "#334155",
    "#dfe6ef": "#334155",
    "#dbeafe": "#29456b",
    "#d9d9d9": "#334155",
    "#cfe1fb": "#29456b",
    "#c7d2fe": "#334155",
    "#ccd7e6": "#475569",
    "#a5b2c3": "#64748b",
    "#82b4f7": "#60a5fa",
    "#64748b": "#94a3b8",
    "#475569": "#cbd5e1",
    "#17345f": "#dbeafe",
    "#0f2344": "#e5e7eb",
    "#0b1f3a": "#f1f5f9",
    "#071d3d": "#f8fafc",
    "#15804f": "#6ee7b7",
}


def is_dark_theme(mode: str) -> bool:
    if mode == "dark":
        return True
    if mode == "light":
        return False
    app = QGuiApplication.instance()
    if app is None:
        return False
    try:
        return app.styleHints().colorScheme() is Qt.ColorScheme.Dark
    except AttributeError:
        return False


def themed_style_sheet(style_sheet: str, *, dark: bool) -> str:
    if not dark:
        return style_sheet
    transformed = style_sheet
    for light, dark_color in _DARK_REPLACEMENTS.items():
        transformed = transformed.replace(light, dark_color)
    return transformed


def apply_widget_theme(widget: QWidget, *, dark: bool) -> None:
    widgets = [widget, *widget.findChildren(QWidget)]
    for child in widgets:
        original = child.property("_202020_light_style")
        if original is None:
            original = child.styleSheet()
            child.setProperty("_202020_light_style", original)
        child.setStyleSheet(themed_style_sheet(str(original), dark=dark))


def apply_app_theme(app: QApplication, mode: str) -> bool:
    dark = is_dark_theme(mode)
    palette = QPalette()
    if dark:
        palette.setColor(QPalette.ColorRole.Window, QColor("#0b1220"))
        palette.setColor(QPalette.ColorRole.WindowText, QColor("#e5e7eb"))
        palette.setColor(QPalette.ColorRole.Base, QColor("#111827"))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#172033"))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#111827"))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#f8fafc"))
        palette.setColor(QPalette.ColorRole.Text, QColor("#e5e7eb"))
        palette.setColor(QPalette.ColorRole.Button, QColor("#172033"))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor("#e5e7eb"))
        palette.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
        palette.setColor(QPalette.ColorRole.Link, QColor("#60a5fa"))
        palette.setColor(QPalette.ColorRole.Highlight, QColor("#1677ff"))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#64748b"))
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#64748b"))
    else:
        palette = app.style().standardPalette()
    app.setPalette(palette)
    return dark
