from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from twenty_twenty_twenty_reminder.theme import (  # noqa: E402
    app_style_sheet,
    apply_app_theme,
    apply_widget_theme,
    settings_style_sheet,
    theme_tokens,
    themed_style_sheet,
)


def test_dark_style_translation_preserves_accent_and_changes_surfaces() -> None:
    source = "QWidget { background: #ffffff; color: #0f2344; border-color: #1677ff; }"

    transformed = themed_style_sheet(source, dark=True)

    assert "#111827" in transformed
    assert "#e5e7eb" in transformed
    assert "#1677ff" in transformed


def test_widget_theme_can_round_trip_to_light() -> None:
    app = QApplication.instance() or QApplication([])
    widget = QWidget()
    widget.setStyleSheet("background: #ffffff; color: #0f2344;")

    apply_widget_theme(widget, dark=True)
    assert "#111827" in widget.styleSheet()

    apply_widget_theme(widget, dark=False)
    assert widget.styleSheet() == "background: #ffffff; color: #0f2344;"
    apply_app_theme(app, "light")


def test_dark_app_style_explicitly_colors_menu_states() -> None:
    style_sheet = app_style_sheet(dark=True)

    assert "QMenu::item {" in style_sheet
    assert "color: #e5e7eb;" in style_sheet
    assert "QMenu::item:selected" in style_sheet
    assert "background-color: #1d4ed8;" in style_sheet
    assert "QMenu::item:disabled" in style_sheet
    assert "color: #7f8da3;" in style_sheet


def test_apply_app_theme_installs_menu_style_sheet() -> None:
    app = QApplication.instance() or QApplication([])

    apply_app_theme(app, "dark")

    assert app.styleSheet() == app_style_sheet(dark=True)
    apply_app_theme(app, "light")


def test_settings_dark_style_explicitly_colors_native_inputs_and_states() -> None:
    style_sheet = settings_style_sheet(dark=True)

    assert "QSpinBox" in style_sheet
    assert "QComboBox::drop-down" in style_sheet
    assert "color: #f8fafc;" in style_sheet
    assert "background: #111827;" in style_sheet
    assert "QLineEdit:disabled" in style_sheet
    assert "color: #7f8da3;" in style_sheet
    assert "QPushButton#saveButton" in style_sheet


def test_theme_tokens_keep_dark_text_and_surface_separate() -> None:
    colors = theme_tokens(dark=True)

    assert colors.text_strong != colors.surface
    assert colors.text_disabled != colors.surface_alt
