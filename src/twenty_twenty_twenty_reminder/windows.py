from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QCloseEvent, QMouseEvent, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .config import (
    IDLE_MINUTES_MAX,
    IDLE_MINUTES_MIN,
    SNOOZE_MINUTES_MAX,
    SNOOZE_MINUTES_MIN,
    Settings,
)
from .constants import APP_DISPLAY_NAME, DEFAULT_DISTANCE_TEXT, DEFAULT_DISTANCE_TEXT_EN
from .i18n import text
from .theme import apply_widget_theme, is_dark_theme, settings_style_sheet


class BreakPromptWindow(QWidget):
    """Ask the user to explicitly start the 20-second eye break.

    The app does not start the break countdown immediately when the 20-minute
    focus period ends. It first asks for confirmation, which makes the flow less
    surprising and avoids counting a break while the user is still finishing a task.
    """

    start_requested = Signal()
    skipped = Signal()
    snoozed = Signal(int)

    def __init__(self, settings: Settings, *, fullscreen: bool = False) -> None:
        def tr(key: str, **values: object) -> str:
            return text(key, settings.language, **values)

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if settings.always_on_top or fullscreen:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.settings = settings
        self.fullscreen = fullscreen
        # 无边框窗口没有系统标题栏，Windows 不会自动提供拖动区域。
        # 这里记录鼠标按下时的偏移量，后续移动时用它保持窗口和指针的相对位置不跳变。
        self._drag_offset: QPoint | None = None

        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setObjectName("promptWindow")
        self.setMinimumWidth(540 if not fullscreen else 780)
        self.setStyleSheet(
            """
            QWidget#promptWindow {
                background: #eef6ff;
                border: 1px solid #c7d2fe;
                border-radius: 18px;
            }
            QLabel#brand {
                font-size: 12px;
                letter-spacing: 1px;
                color: #64748b;
            }
            QLabel#title {
                font-size: 28px;
                font-weight: 800;
            }
            QLabel#tip {
                font-size: 15px;
                color: #475569;
            }
            QPushButton {
                padding: 10px 18px;
                border-radius: 9px;
            }
            QPushButton#primaryButton {
                font-weight: 700;
            }
            """
        )

        card = QFrame(self)
        card.setObjectName("card")
        card.setStyleSheet(
            """
            QFrame#card {
                background: white;
                border-radius: 24px;
                border: 1px solid #dbeafe;
            }
            """
        )
        main_layout = QVBoxLayout(card)
        main_layout.setContentsMargins(34, 30, 34, 30)
        main_layout.setSpacing(16)

        brand = QLabel("20 · 20 · 20")
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel(tr("prompt_title"))
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        tip = QLabel(tr("prompt_tip", seconds=settings.break_seconds, distance=settings.distance_text))
        tip.setObjectName("tip")
        tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tip.setWordWrap(True)

        self.start_button = QPushButton(tr("start_break_seconds", seconds=settings.break_seconds))
        self.start_button.setObjectName("primaryButton")
        self.snooze_minutes = QComboBox()
        for minutes in range(SNOOZE_MINUTES_MIN, SNOOZE_MINUTES_MAX + 1):
            self.snooze_minutes.addItem(tr("minutes_value", minutes=minutes), minutes)
        selected_minutes = min(max(settings.snooze_minutes, SNOOZE_MINUTES_MIN), SNOOZE_MINUTES_MAX)
        self.snooze_minutes.setCurrentIndex(selected_minutes - SNOOZE_MINUTES_MIN)
        self.snooze_button = QPushButton(tr("snooze"))
        self.skip_button = QPushButton(tr("skip_this"))
        self.start_button.clicked.connect(self.start_requested.emit)
        self.snooze_button.clicked.connect(self._snooze_selected_minutes)
        self.skip_button.clicked.connect(self.skipped.emit)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(12)
        button_layout.addStretch(1)
        button_layout.addWidget(self.start_button)
        button_layout.addWidget(self.snooze_minutes)
        button_layout.addWidget(self.snooze_button)
        button_layout.addWidget(self.skip_button)
        button_layout.addStretch(1)

        hint = QLabel(tr("confirmation_hint"))
        hint.setObjectName("tip")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)

        # 只把非交互区域设为可拖动，避免按钮和下拉框的点击、展开行为被拖动逻辑抢走。
        for draggable_widget in (self, card, brand, title, tip, hint):
            draggable_widget.installEventFilter(self)
            draggable_widget.setCursor(Qt.CursorShape.OpenHandCursor)

        main_layout.addWidget(brand)
        main_layout.addWidget(title)
        main_layout.addWidget(tip)
        main_layout.addLayout(button_layout)
        main_layout.addWidget(hint)

        wrapper = QVBoxLayout(self)
        wrapper.setContentsMargins(18, 18, 18, 18)
        if fullscreen:
            wrapper.addStretch(1)
            wrapper.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
            wrapper.addStretch(1)
        else:
            wrapper.addWidget(card)
        apply_widget_theme(self, dark=is_dark_theme(settings.theme))

    def open_prompt(self, screen: QScreen | None = None) -> None:
        if self.fullscreen:
            self._move_to_screen(screen)
            self.showFullScreen()
        else:
            self._move_to_center()
            self.show()
        self.raise_()
        self.activateWindow()

    def _move_to_screen(self, screen: QScreen | None) -> None:
        if screen is None:
            return
        self.winId()
        handle = self.windowHandle()
        if handle is not None:
            handle.setScreen(screen)
        self.setGeometry(screen.geometry())

    def _snooze_selected_minutes(self) -> None:
        self.snoozed.emit(int(self.snooze_minutes.currentData()))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if isinstance(event, QMouseEvent) and self._handle_drag_event(event):
            return True
        return super().eventFilter(watched, event)

    def _handle_drag_event(self, event: QMouseEvent) -> bool:
        if self.fullscreen:
            # 全屏提醒本身占满屏幕，拖动会让窗口离开全屏状态，反而削弱强提醒的语义。
            return False

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return True

        if event.type() == QEvent.Type.MouseMove and self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            return True

        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return True

        return False

    def _move_to_center(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        self.adjustSize()
        x = geometry.x() + (geometry.width() - self.width()) // 2
        y = geometry.y() + (geometry.height() - self.height()) // 2
        self.move(x, y)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        event.ignore()
        self.hide()
        self._snooze_selected_minutes()


class BreakWindow(QWidget):
    skipped = Signal()
    completed_early = Signal()

    def __init__(self, settings: Settings, *, fullscreen: bool = False) -> None:
        def tr(key: str, **values: object) -> str:
            return text(key, settings.language, **values)

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if settings.always_on_top or fullscreen:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.settings = settings
        self.fullscreen = fullscreen
        self.total_seconds = settings.break_seconds
        self.remaining_seconds = settings.break_seconds

        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setObjectName("breakWindow")
        self.setMinimumWidth(520 if not fullscreen else 760)
        self.setStyleSheet(
            """
            QWidget#breakWindow {
                background: #f8fafc;
                border: 1px solid #d9d9d9;
                border-radius: 18px;
            }
            QLabel#brand {
                font-size: 12px;
                letter-spacing: 1px;
                color: #64748b;
            }
            QLabel#title {
                font-size: 28px;
                font-weight: 800;
            }
            QLabel#tip {
                font-size: 15px;
                color: #475569;
            }
            QLabel#countdown {
                font-size: 56px;
                font-weight: 900;
            }
            QPushButton {
                padding: 9px 16px;
                border-radius: 9px;
            }
            QProgressBar {
                min-height: 12px;
                border-radius: 6px;
                text-align: center;
            }
            """
        )

        card = QFrame(self)
        card.setObjectName("card")
        card.setStyleSheet(
            """
            QFrame#card {
                background: white;
                border-radius: 24px;
                border: 1px solid #e2e8f0;
            }
            """
        )
        main_layout = QVBoxLayout(card)
        main_layout.setContentsMargins(34, 30, 34, 30)
        main_layout.setSpacing(16)

        brand = QLabel("20 · 20 · 20")
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(tr("resting_title"))
        self.title_label.setObjectName("title")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.tip_label = QLabel(tr("resting_tip", distance=settings.distance_text))
        self.tip_label.setObjectName("tip")
        self.tip_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tip_label.setWordWrap(True)

        self.countdown_label = QLabel()
        self.countdown_label.setObjectName("countdown")
        self.countdown_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, settings.break_seconds)
        self.progress_bar.setTextVisible(False)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(12)
        self.done_button = QPushButton(tr("done_early"))
        self.skip_button = QPushButton(tr("skip_break"))
        self.done_button.clicked.connect(self.completed_early.emit)
        self.skip_button.clicked.connect(self.skipped.emit)
        button_layout.addStretch(1)
        button_layout.addWidget(self.done_button)
        button_layout.addWidget(self.skip_button)
        button_layout.addStretch(1)

        self.done_hint = QLabel(tr("done_hint"))
        self.done_hint.setObjectName("tip")
        self.done_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)

        main_layout.addWidget(brand)
        main_layout.addWidget(self.title_label)
        main_layout.addWidget(self.tip_label)
        main_layout.addWidget(self.countdown_label)
        main_layout.addWidget(self.progress_bar)
        main_layout.addLayout(button_layout)
        main_layout.addWidget(self.done_hint)

        wrapper = QVBoxLayout(self)
        wrapper.setContentsMargins(18, 18, 18, 18)
        if fullscreen:
            wrapper.addStretch(1)
            wrapper.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
            wrapper.addStretch(1)
        else:
            wrapper.addWidget(card)
        self.update_countdown(settings.break_seconds)
        apply_widget_theme(self, dark=is_dark_theme(settings.theme))

    def start(self, total_seconds: int, screen: QScreen | None = None) -> None:
        self.total_seconds = total_seconds
        self.remaining_seconds = total_seconds
        self.progress_bar.setRange(0, total_seconds)
        self.update_countdown(total_seconds)
        if self.fullscreen:
            self._move_to_screen(screen)
            self.showFullScreen()
        else:
            self._move_to_center()
            self.show()
        self.raise_()
        self.activateWindow()

    def _move_to_screen(self, screen: QScreen | None) -> None:
        if screen is None:
            return
        self.winId()
        handle = self.windowHandle()
        if handle is not None:
            handle.setScreen(screen)
        self.setGeometry(screen.geometry())

    def update_countdown(self, remaining_seconds: int) -> None:
        self.remaining_seconds = max(0, remaining_seconds)
        self.countdown_label.setText(f"{self.remaining_seconds}s")
        self.progress_bar.setValue(self.total_seconds - self.remaining_seconds)

    def _move_to_center(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        self.adjustSize()
        x = geometry.x() + (geometry.width() - self.width()) // 2
        y = geometry.y() + (geometry.height() - self.height()) // 2
        self.move(x, y)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        event.ignore()
        self.hide()
        self.skipped.emit()


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        def tr(key: str, **values: object) -> str:
            return text(key, settings.language, **values)

        super().__init__(parent)
        self.setObjectName("settingsDialog")
        self.setWindowTitle(tr("settings_title"))
        self.setMinimumWidth(460)

        self.work_minutes = QSpinBox()
        self.work_minutes.setRange(1, 180)
        self.work_minutes.setSuffix(tr("minutes_suffix"))
        self.work_minutes.setValue(settings.work_minutes)

        self.break_seconds = QSpinBox()
        self.break_seconds.setRange(5, 600)
        self.break_seconds.setSuffix(tr("seconds_suffix"))
        self.break_seconds.setValue(settings.break_seconds)

        self.snooze_minutes = QSpinBox()
        self.snooze_minutes.setRange(SNOOZE_MINUTES_MIN, SNOOZE_MINUTES_MAX)
        self.snooze_minutes.setSuffix(tr("minutes_suffix"))
        self.snooze_minutes.setValue(settings.snooze_minutes)

        self.distance_text = QLineEdit(settings.distance_text)

        self.enable_sound = QCheckBox(tr("sound_setting"))
        self.enable_sound.setChecked(settings.enable_sound)

        self.enable_notifications = QCheckBox(tr("notification_setting"))
        self.enable_notifications.setChecked(settings.enable_notifications)

        self.enable_popup = QCheckBox(tr("popup_setting"))
        self.enable_popup.setChecked(settings.enable_popup)

        self.enable_fullscreen = QCheckBox(tr("fullscreen_setting"))
        self.enable_fullscreen.setChecked(settings.enable_fullscreen)

        self.always_on_top = QCheckBox(tr("topmost_setting"))
        self.always_on_top.setChecked(settings.always_on_top)

        self.start_paused = QCheckBox(tr("start_paused_setting"))
        self.start_paused.setChecked(settings.start_paused)

        self.start_on_boot = QCheckBox(tr("startup_setting"))
        self.start_on_boot.setChecked(settings.start_on_boot)

        self.auto_pause_idle = QCheckBox(tr("idle_pause_setting"))
        self.auto_pause_idle.setChecked(settings.auto_pause_idle)

        self.idle_minutes = QSpinBox()
        self.idle_minutes.setRange(IDLE_MINUTES_MIN, IDLE_MINUTES_MAX)
        self.idle_minutes.setSuffix(tr("minutes_suffix"))
        self.idle_minutes.setValue(settings.idle_minutes)
        self.idle_minutes.setEnabled(settings.auto_pause_idle)
        self.auto_pause_idle.toggled.connect(self.idle_minutes.setEnabled)

        self.auto_resume_idle = QCheckBox(tr("idle_resume_setting"))
        self.auto_resume_idle.setChecked(settings.auto_resume_idle)
        self.auto_resume_idle.setEnabled(settings.auto_pause_idle)
        self.auto_pause_idle.toggled.connect(self.auto_resume_idle.setEnabled)

        self.defer_in_fullscreen = QCheckBox(tr("fullscreen_defer_setting"))
        self.defer_in_fullscreen.setChecked(settings.defer_in_fullscreen)

        self.theme = QComboBox()
        self.theme.addItem(tr("theme_system"), "system")
        self.theme.addItem(tr("theme_light"), "light")
        self.theme.addItem(tr("theme_dark"), "dark")
        theme_index = self.theme.findData(settings.theme)
        self.theme.setCurrentIndex(max(0, theme_index))

        self.language = QComboBox()
        self.language.addItem(tr("language_chinese"), "zh_CN")
        self.language.addItem(tr("language_english"), "en")
        language_index = self.language.findData(settings.language)
        self.language.setCurrentIndex(max(0, language_index))

        reminder_mode_tip = QLabel(tr("reminder_mode_tip"))
        reminder_mode_tip.setObjectName("secondaryText")
        reminder_mode_tip.setWordWrap(True)

        flow_tip = QLabel(tr("flow_tip"))
        flow_tip.setObjectName("secondaryText")
        flow_tip.setWordWrap(True)

        form = QFormLayout()
        form.addRow(tr("focus_duration"), self.work_minutes)
        form.addRow(tr("break_duration"), self.break_seconds)
        form.addRow(tr("snooze_duration"), self.snooze_minutes)
        form.addRow(tr("distance_prompt"), self.distance_text)
        form.addRow(self.enable_sound)
        form.addRow(self.enable_notifications)
        form.addRow(self.enable_popup)
        form.addRow(self.enable_fullscreen)
        form.addRow(self.always_on_top)
        form.addRow(self.start_paused)
        form.addRow(self.start_on_boot)
        form.addRow(self.auto_pause_idle)
        form.addRow(tr("idle_threshold"), self.idle_minutes)
        form.addRow(self.auto_resume_idle)
        form.addRow(self.defer_in_fullscreen)
        form.addRow(tr("appearance"), self.theme)
        form.addRow(tr("language"), self.language)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        # Windows 的标准按钮文字由系统语言决定，可能与应用内语言不同；这里显式翻译，
        # 避免中文设置窗口出现英文 Save/Cancel，且对象名用于突出保存这一主操作。
        save_button.setText(tr("save"))
        save_button.setObjectName("saveButton")
        save_button.setAccessibleName(tr("save"))
        cancel_button.setText(tr("cancel"))
        cancel_button.setObjectName("cancelButton")
        cancel_button.setAccessibleName(tr("cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(reminder_mode_tip)
        layout.addWidget(flow_tip)
        layout.addWidget(buttons)
        # 设置窗口包含 Windows 原生输入子控件，必须使用完整的显式样式；仅替换父窗口
        # 背景色会造成浅色输入框配浅色文字，正是本次可读性问题的根因。
        self.setStyleSheet(settings_style_sheet(dark=is_dark_theme(settings.theme)))

    def to_settings(self) -> Settings:
        language = self.language.currentData()
        distance = self.distance_text.text().strip()
        if language == "en" and distance == DEFAULT_DISTANCE_TEXT:
            distance = DEFAULT_DISTANCE_TEXT_EN
        elif language == "zh_CN" and distance == DEFAULT_DISTANCE_TEXT_EN:
            distance = DEFAULT_DISTANCE_TEXT
        return Settings.from_dict(
            {
                "work_minutes": self.work_minutes.value(),
                "break_seconds": self.break_seconds.value(),
                "snooze_minutes": self.snooze_minutes.value(),
                "distance_text": distance or (DEFAULT_DISTANCE_TEXT_EN if language == "en" else DEFAULT_DISTANCE_TEXT),
                "enable_sound": self.enable_sound.isChecked(),
                "enable_notifications": self.enable_notifications.isChecked(),
                "enable_popup": self.enable_popup.isChecked(),
                "enable_fullscreen": self.enable_fullscreen.isChecked(),
                "always_on_top": self.always_on_top.isChecked(),
                "start_paused": self.start_paused.isChecked(),
                "start_on_boot": self.start_on_boot.isChecked(),
                "auto_pause_idle": self.auto_pause_idle.isChecked(),
                "idle_minutes": self.idle_minutes.value(),
                "auto_resume_idle": self.auto_resume_idle.isChecked(),
                "defer_in_fullscreen": self.defer_in_fullscreen.isChecked(),
                "theme": self.theme.currentData(),
                "language": language,
            }
        )
