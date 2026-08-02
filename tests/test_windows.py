from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from twenty_twenty_twenty_reminder.config import Settings  # noqa: E402
from twenty_twenty_twenty_reminder.constants import DEFAULT_DISTANCE_TEXT_EN  # noqa: E402
from twenty_twenty_twenty_reminder.windows import BreakPromptWindow, BreakWindow, SettingsDialog  # noqa: E402


def _application() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_english_settings_and_reminder_windows() -> None:
    app = _application()
    settings = Settings(language="en")
    prompt = BreakPromptWindow(settings)
    break_window = BreakWindow(settings)
    dialog = SettingsDialog(settings)

    assert prompt.start_button.text() == "Start 20s break"
    assert break_window.done_button.text() == "I'm done"
    assert dialog.windowTitle() == "202020Reminder settings"
    assert dialog.findChild(QPushButton, "saveButton").text() == "Save"

    dialog.language.setCurrentIndex(dialog.language.findData("en"))
    converted = dialog.to_settings()
    assert converted.language == "en"
    assert converted.distance_text == DEFAULT_DISTANCE_TEXT_EN

    prompt.deleteLater()
    break_window.deleteLater()
    dialog.deleteLater()
    app.processEvents()


def test_chinese_dark_settings_has_localized_actions_and_explicit_control_theme() -> None:
    app = _application()
    dialog = SettingsDialog(Settings(language="zh_CN", theme="dark"))

    assert dialog.findChild(QPushButton, "saveButton").text() == "保存"
    assert dialog.findChild(QPushButton, "cancelButton").text() == "取消"
    # 深色设置窗口必须直接声明输入控件和禁用态颜色，避免再次依赖脆弱的字符串替换。
    assert "QComboBox:disabled" in dialog.styleSheet()
    assert "QPushButton:focus" in dialog.styleSheet()
    assert "#111827" in dialog.styleSheet()

    dialog.deleteLater()
    app.processEvents()


def test_fullscreen_windows_accept_a_target_screen() -> None:
    app = _application()
    screen = app.primaryScreen()
    assert screen is not None
    window = BreakWindow(Settings(), fullscreen=True)

    window.start(5, screen)
    assert window.windowHandle() is not None
    assert window.windowHandle().screen() == screen

    window.hide()
    window.deleteLater()
    app.processEvents()
