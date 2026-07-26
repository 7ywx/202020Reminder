from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QCloseEvent, QMouseEvent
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

from .config import SNOOZE_MINUTES_MAX, SNOOZE_MINUTES_MIN, Settings
from .constants import APP_DISPLAY_NAME, DEFAULT_DISTANCE_TEXT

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

        title = QLabel("20分钟到了，准备休息一下")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        tip = QLabel(
            f"点击“开始休息”后，程序会进入{settings.break_seconds}秒倒计时。"
            f"请看向{settings.distance_text}的物体，并让眼睛自然眨动。"
        )
        tip.setObjectName("tip")
        tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tip.setWordWrap(True)

        self.start_button = QPushButton(f"开始休息{settings.break_seconds}秒")
        self.start_button.setObjectName("primaryButton")
        self.snooze_minutes = QComboBox()
        for minutes in range(SNOOZE_MINUTES_MIN, SNOOZE_MINUTES_MAX + 1):
            self.snooze_minutes.addItem(f"{minutes}分钟", minutes)
        selected_minutes = min(max(settings.snooze_minutes, SNOOZE_MINUTES_MIN), SNOOZE_MINUTES_MAX)
        self.snooze_minutes.setCurrentIndex(selected_minutes - SNOOZE_MINUTES_MIN)
        self.snooze_button = QPushButton("稍后提醒")
        self.skip_button = QPushButton("跳过本次")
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

        hint = QLabel("确认开始后才会统计为休息，避免在你还没离开屏幕时误计时。")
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

    def open_prompt(self) -> None:
        if self.fullscreen:
            self.showFullScreen()
        else:
            self._move_to_center()
            self.show()
        self.raise_()
        self.activateWindow()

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

        self.title_label = QLabel("正在休息眼睛")
        self.title_label.setObjectName("title")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.tip_label = QLabel(f"请看向{settings.distance_text}的物体，慢慢眨眼，让眼睛放松。")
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
        self.done_button = QPushButton("我已完成")
        self.skip_button = QPushButton("跳过休息")
        self.done_button.clicked.connect(self.completed_early.emit)
        self.skip_button.clicked.connect(self.skipped.emit)
        button_layout.addStretch(1)
        button_layout.addWidget(self.done_button)
        button_layout.addWidget(self.skip_button)
        button_layout.addStretch(1)

        self.done_hint = QLabel("20秒结束后会提示你开始下一轮计时 · No login, no ads, no tracking")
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

    def start(self, total_seconds: int) -> None:
        self.total_seconds = total_seconds
        self.remaining_seconds = total_seconds
        self.progress_bar.setRange(0, total_seconds)
        self.update_countdown(total_seconds)
        if self.fullscreen:
            self.showFullScreen()
        else:
            self._move_to_center()
            self.show()
        self.raise_()
        self.activateWindow()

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
        super().__init__(parent)
        self.setWindowTitle("202020Reminder设置")
        self.setMinimumWidth(460)

        self.work_minutes = QSpinBox()
        self.work_minutes.setRange(1, 180)
        self.work_minutes.setSuffix("分钟")
        self.work_minutes.setValue(settings.work_minutes)

        self.break_seconds = QSpinBox()
        self.break_seconds.setRange(5, 600)
        self.break_seconds.setSuffix("秒")
        self.break_seconds.setValue(settings.break_seconds)

        self.snooze_minutes = QSpinBox()
        self.snooze_minutes.setRange(SNOOZE_MINUTES_MIN, SNOOZE_MINUTES_MAX)
        self.snooze_minutes.setSuffix("分钟")
        self.snooze_minutes.setValue(settings.snooze_minutes)

        self.distance_text = QLineEdit(settings.distance_text)

        self.enable_sound = QCheckBox("休息开始/结束时播放提示音")
        self.enable_sound.setChecked(settings.enable_sound)

        self.enable_notifications = QCheckBox("右下角轻提示/系统托盘通知")
        self.enable_notifications.setChecked(settings.enable_notifications)

        self.enable_popup = QCheckBox("小弹窗置顶提醒")
        self.enable_popup.setChecked(settings.enable_popup)

        self.enable_fullscreen = QCheckBox("全屏遮罩提醒")
        self.enable_fullscreen.setChecked(settings.enable_fullscreen)

        self.always_on_top = QCheckBox("提醒窗口置顶")
        self.always_on_top.setChecked(settings.always_on_top)

        self.start_paused = QCheckBox("启动后先等待点击开始")
        self.start_paused.setChecked(settings.start_paused)

        self.start_on_boot = QCheckBox("开机时自动启动202020Reminder")
        self.start_on_boot.setChecked(settings.start_on_boot)

        reminder_mode_tip = QLabel("提醒方式可多选；若全部关闭，程序会自动保留“小弹窗置顶提醒”。")
        reminder_mode_tip.setWordWrap(True)
        reminder_mode_tip.setStyleSheet("color: #64748b;")

        flow_tip = QLabel("交互流程：开始计时 → 20分钟后确认开始休息 → 20秒倒计时 → 提示休息完成 → 下一轮。")
        flow_tip.setWordWrap(True)
        flow_tip.setStyleSheet("color: #64748b;")

        form = QFormLayout()
        form.addRow("用眼时长", self.work_minutes)
        form.addRow("休息时长", self.break_seconds)
        form.addRow("稍后提醒", self.snooze_minutes)
        form.addRow("眺望距离提示", self.distance_text)
        form.addRow(self.enable_sound)
        form.addRow(self.enable_notifications)
        form.addRow(self.enable_popup)
        form.addRow(self.enable_fullscreen)
        form.addRow(self.always_on_top)
        form.addRow(self.start_paused)
        form.addRow(self.start_on_boot)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(reminder_mode_tip)
        layout.addWidget(flow_tip)
        layout.addWidget(buttons)

    def to_settings(self) -> Settings:
        return Settings.from_dict(
            {
                "work_minutes": self.work_minutes.value(),
                "break_seconds": self.break_seconds.value(),
                "snooze_minutes": self.snooze_minutes.value(),
                "distance_text": self.distance_text.text().strip() or DEFAULT_DISTANCE_TEXT,
                "enable_sound": self.enable_sound.isChecked(),
                "enable_notifications": self.enable_notifications.isChecked(),
                "enable_popup": self.enable_popup.isChecked(),
                "enable_fullscreen": self.enable_fullscreen.isChecked(),
                "always_on_top": self.always_on_top.isChecked(),
                "start_paused": self.start_paused.isChecked(),
                "start_on_boot": self.start_on_boot.isChecked(),
            }
        )
