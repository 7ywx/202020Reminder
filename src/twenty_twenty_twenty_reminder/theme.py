from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

THEME_MODES = ("system", "light", "dark")


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    """界面语义颜色。

    颜色按用途而不是按控件命名，原因是设置窗口、控制面板、图表和菜单必须共享
    同一套视觉层级；如果每个窗口继续各自写十六进制颜色，深色模式很容易再次
    出现浅色文字叠在浅色输入框上的问题。
    """

    window: str
    surface: str
    surface_alt: str
    surface_hover: str
    border: str
    border_strong: str
    text: str
    text_strong: str
    text_muted: str
    text_disabled: str
    accent: str
    accent_hover: str
    accent_pressed: str
    on_accent: str
    success_surface: str
    success_text: str
    selection: str


_LIGHT_TOKENS = ThemeTokens(
    window="#f4f7fb",
    surface="#ffffff",
    surface_alt="#f8fafc",
    surface_hover="#eef6ff",
    border="#dfe7f1",
    border_strong="#94a3b8",
    text="#17345f",
    text_strong="#0b1f3a",
    text_muted="#64748b",
    text_disabled="#7c8ca3",
    accent="#1677ff",
    accent_hover="#0c68e9",
    accent_pressed="#0959ca",
    on_accent="#ffffff",
    success_surface="#e8f8ef",
    success_text="#15804f",
    selection="#dbeafe",
)

_DARK_TOKENS = ThemeTokens(
    window="#0b1220",
    surface="#111827",
    surface_alt="#172033",
    surface_hover="#1e293b",
    border="#334155",
    border_strong="#64748b",
    text="#e5e7eb",
    text_strong="#f8fafc",
    text_muted="#a8b5c7",
    text_disabled="#7f8da3",
    accent="#3b82f6",
    accent_hover="#60a5fa",
    accent_pressed="#2563eb",
    on_accent="#ffffff",
    success_surface="#102b23",
    success_text="#86efac",
    selection="#1d4ed8",
)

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


def theme_tokens(*, dark: bool) -> ThemeTokens:
    """返回当前明暗模式使用的语义颜色，供自绘图表和窗口样式共同使用。"""

    return _DARK_TOKENS if dark else _LIGHT_TOKENS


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
    """兼容旧提醒窗口的局部样式。

    新增或重构的界面必须优先使用 ``ThemeTokens`` 生成明确样式；这里暂时保留
    字符串替换，是为了不在一次主题修复中改变全屏提醒窗口的既有布局和强调色。
    """

    widgets = [widget, *widget.findChildren(QWidget)]
    for child in widgets:
        original = child.property("_202020_light_style")
        if original is None:
            original = child.styleSheet()
            child.setProperty("_202020_light_style", original)
        child.setStyleSheet(themed_style_sheet(str(original), dark=dark))


def app_style_sheet(*, dark: bool) -> str:
    colors = theme_tokens(dark=dark)
    return f"""
        QMenu {{
            background-color: {colors.surface};
            color: {colors.text};
            border: 1px solid {colors.border_strong};
            padding: 4px;
        }}
        QMenu::item {{
            background-color: transparent;
            color: {colors.text};
            padding: 5px 28px 5px 10px;
            border-radius: 4px;
        }}
        QMenu::item:selected {{
            background-color: {colors.selection};
            color: {colors.on_accent};
        }}
        QMenu::item:disabled {{
            background-color: transparent;
            color: {colors.text_disabled};
        }}
        QMenu::separator {{
            height: 1px;
            background-color: {colors.border};
            margin: 4px 6px;
        }}
        QToolTip {{
            color: {colors.text_strong};
            background-color: {colors.surface};
            border: 1px solid {colors.border_strong};
            padding: 5px 7px;
        }}
    """


def settings_style_sheet(*, dark: bool) -> str:
    """生成设置窗口的完整控件样式，避免依赖 Windows 原生浅色子控件。"""

    colors = theme_tokens(dark=dark)
    return f"""
        QDialog#settingsDialog {{
            background: {colors.window};
            color: {colors.text};
        }}
        QDialog#settingsDialog QLabel,
        QDialog#settingsDialog QCheckBox {{
            color: {colors.text};
        }}
        QDialog#settingsDialog QLabel#secondaryText {{
            color: {colors.text_muted};
        }}
        QDialog#settingsDialog QLineEdit,
        QDialog#settingsDialog QSpinBox,
        QDialog#settingsDialog QComboBox {{
            min-height: 28px;
            padding: 2px 8px;
            color: {colors.text_strong};
            background: {colors.surface};
            selection-color: {colors.on_accent};
            selection-background-color: {colors.accent};
            border: 1px solid {colors.border_strong};
            border-radius: 6px;
        }}
        QDialog#settingsDialog QLineEdit:hover,
        QDialog#settingsDialog QSpinBox:hover,
        QDialog#settingsDialog QComboBox:hover {{
            background: {colors.surface_hover};
            border-color: {colors.accent_hover};
        }}
        QDialog#settingsDialog QLineEdit:focus,
        QDialog#settingsDialog QSpinBox:focus,
        QDialog#settingsDialog QComboBox:focus {{
            border: 2px solid {colors.accent};
        }}
        QDialog#settingsDialog QLineEdit:disabled,
        QDialog#settingsDialog QSpinBox:disabled,
        QDialog#settingsDialog QComboBox:disabled {{
            color: {colors.text_disabled};
            background: {colors.surface_alt};
            border-color: {colors.border};
        }}
        QDialog#settingsDialog QSpinBox::up-button,
        QDialog#settingsDialog QSpinBox::down-button,
        QDialog#settingsDialog QComboBox::drop-down {{
            width: 22px;
            background: {colors.surface_alt};
            border: 0;
            border-left: 1px solid {colors.border};
        }}
        QDialog#settingsDialog QComboBox QAbstractItemView {{
            color: {colors.text};
            background: {colors.surface};
            selection-color: {colors.on_accent};
            selection-background-color: {colors.selection};
            border: 1px solid {colors.border};
        }}
        QDialog#settingsDialog QCheckBox:disabled {{
            color: {colors.text_disabled};
        }}
        QDialog#settingsDialog QPushButton {{
            min-height: 30px;
            min-width: 78px;
            padding: 0 14px;
            color: {colors.text};
            background: {colors.surface};
            border: 1px solid {colors.border_strong};
            border-radius: 6px;
        }}
        QDialog#settingsDialog QPushButton:hover {{
            background: {colors.surface_hover};
            border-color: {colors.accent_hover};
        }}
        QDialog#settingsDialog QPushButton:focus {{
            border: 2px solid {colors.accent};
        }}
        QDialog#settingsDialog QPushButton#saveButton {{
            color: {colors.on_accent};
            background: {colors.accent};
            border-color: {colors.accent};
            font-weight: 700;
        }}
        QDialog#settingsDialog QPushButton#saveButton:hover {{
            background: {colors.accent_hover};
            border-color: {colors.accent_hover};
        }}
    """


def apply_app_theme(app: QApplication, mode: str) -> bool:
    dark = is_dark_theme(mode)
    colors = theme_tokens(dark=dark)
    palette = QPalette()
    if dark:
        palette.setColor(QPalette.ColorRole.Window, QColor(colors.window))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(colors.text))
        palette.setColor(QPalette.ColorRole.Base, QColor(colors.surface))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(colors.surface_alt))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(colors.surface))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor(colors.text_strong))
        palette.setColor(QPalette.ColorRole.Text, QColor(colors.text))
        palette.setColor(QPalette.ColorRole.Button, QColor(colors.surface_alt))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(colors.text))
        palette.setColor(QPalette.ColorRole.BrightText, QColor(colors.on_accent))
        palette.setColor(QPalette.ColorRole.Link, QColor(colors.accent_hover))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(colors.accent))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(colors.on_accent))
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(colors.text_disabled))
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(colors.text_disabled))
    else:
        palette = app.style().standardPalette()
    app.setPalette(palette)
    # Windows 托盘菜单不会稳定继承应用调色板，因此必须显式设置普通、悬停、
    # 禁用和分隔线颜色；控制面板“更多”菜单也复用这份规则，避免两套菜单表现不一致。
    app.setStyleSheet(app_style_sheet(dark=dark))
    return dark
