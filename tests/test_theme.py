from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from twenty_twenty_twenty_reminder.theme import (  # noqa: E402
    apply_app_theme,
    apply_widget_theme,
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
