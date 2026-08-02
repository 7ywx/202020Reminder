from __future__ import annotations

import signal
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QThread, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMenu, QMessageBox, QStyle, QSystemTrayIcon, QWidget

from .config import load_settings, save_settings
from .constants import APP_DISPLAY_NAME, APP_VERSION, asset_path, format_mmss
from .diagnostics import export_diagnostics
from .flow import FlowEvent, FlowState, can_transition, transition
from .i18n import text
from .single_instance import SingleInstanceGuard
from .stats import BreakOutcome, StatsRepository
from .startup import StartupRegistryError, is_startup_enabled, set_startup_enabled
from .system_activity import ActivitySnapshot, SystemActivityMonitor
from .theme import apply_app_theme
from .timer_state import ReminderClock
from .tray_menu import resolve_tray_menu_state
from .windows import BreakPromptWindow, BreakWindow, SettingsDialog

if TYPE_CHECKING:
    from .dashboard import DashboardDialog
    from .update_checker import UpdateCheckResult


class _UpdateCheckWorker(QObject):
    """在后台线程执行联网检查，避免10秒网络超时冻结计时界面。"""

    finished = Signal(object)

    @Slot()
    def run(self) -> None:
        # 延迟导入保证应用启动路径不会为低频功能加载 urllib/json 等模块；同时保持
        # 既有约束：启动时不加载 Dashboard、QtCharts 或 QtNetwork。
        from .update_checker import check_latest_release

        self.finished.emit(check_latest_release(APP_VERSION))


class EyeBreakController(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.settings = load_settings()
        apply_app_theme(self.app, self.settings.theme)
        self.settings.start_on_boot = self._startup_enabled_from_registry(self.settings.start_on_boot)
        self.stats_repository = StatsRepository()
        self._focus_checkpoint: datetime | None = None
        self._continuous_focus_seconds = 0
        self.flow_state = FlowState.NOT_STARTED if self.settings.start_paused else FlowState.FOCUSING
        self._is_shutting_down = False
        self._auto_pause_reason: str | None = None
        self._scheduled_pause_minutes: int | None = None
        self._foreground_fullscreen = False
        self._break_deferred_for_fullscreen = False
        self.work_clock = ReminderClock(self.settings.work_minutes * 60)
        self.break_clock = ReminderClock(self.settings.break_seconds)
        self.work_remaining = self.work_clock.remaining_seconds
        self.break_remaining = self.break_clock.remaining_seconds
        self.dashboard_dialog: DashboardDialog | None = None
        self._update_thread: QThread | None = None
        self._update_worker: _UpdateCheckWorker | None = None

        self.work_timer = QTimer(self)
        self.work_timer.setInterval(1000)
        self.work_timer.timeout.connect(self._tick_work)

        self.break_timer = QTimer(self)
        self.break_timer.setInterval(1000)
        self.break_timer.timeout.connect(self._tick_break)

        self.stats_flush_timer = QTimer(self)
        self.stats_flush_timer.setInterval(30_000)
        self.stats_flush_timer.timeout.connect(self._flush_stats)
        self.stats_flush_timer.start()

        self.scheduled_resume_timer = QTimer(self)
        self.scheduled_resume_timer.setSingleShot(True)
        self.scheduled_resume_timer.timeout.connect(self._resume_scheduled_pause)

        self.activity_monitor = SystemActivityMonitor(self)
        self.activity_monitor.activity_changed.connect(self._on_system_activity)
        try:
            self.app.styleHints().colorSchemeChanged.connect(self._refresh_system_theme)
        except AttributeError:
            pass

        self.prompt_window = self._make_prompt_window(fullscreen=False)
        self.popup_window = self._make_break_window(fullscreen=False)
        self.fullscreen_prompt_windows: list[BreakPromptWindow] = []
        self.fullscreen_windows: list[BreakWindow] = []
        self._recreate_fullscreen_windows()

        self.tray = QSystemTrayIcon(self._app_icon(), self.app)
        self.tray.setToolTip(self._tooltip())
        self.tray.setContextMenu(self._build_menu())
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

        if self.is_started and not self.is_paused:
            self.work_clock.start()
            self.work_timer.start()
            self._start_focus_tracking()
        else:
            QTimer.singleShot(300, self.open_dashboard)
        self.activity_monitor.start()
        self._refresh_menu()

    def _make_prompt_window(self, *, fullscreen: bool) -> BreakPromptWindow:
        window = BreakPromptWindow(self.settings, fullscreen=fullscreen)
        window.start_requested.connect(self.begin_break_countdown)
        window.skipped.connect(self.skip_break)
        window.snoozed.connect(self.snooze)
        return window

    def _make_break_window(self, *, fullscreen: bool) -> BreakWindow:
        window = BreakWindow(self.settings, fullscreen=fullscreen)
        window.skipped.connect(self.skip_break)
        window.completed_early.connect(self.complete_break)
        return window

    def _app_icon(self) -> QIcon:
        icon = QIcon(asset_path("assets/icon.svg"))
        if icon.isNull():
            icon = QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        return icon

    def _build_menu(self) -> QMenu:
        self.menu = QMenu()
        self.countdown_action = QAction(self._t("countdown_placeholder"))
        self.countdown_action.setEnabled(False)

        self.start_action = QAction(self._t("start"))
        self.start_action.triggered.connect(self.start_or_resume)

        self.pause_action = QAction(self._t("pause"))
        self.pause_action.triggered.connect(self.toggle_pause)

        self.pause_for_menu = QMenu(self._t("pause_for"), self.menu)
        for minutes, label_key in ((30, "pause_30"), (60, "pause_60"), (120, "pause_120")):
            action = self.pause_for_menu.addAction(self._t(label_key))
            action.triggered.connect(lambda _checked=False, value=minutes: self.pause_for(value))

        self.start_break_action = QAction(self._t("break_now"))
        self.start_break_action.triggered.connect(lambda: self.request_break(manual=True))

        self.reset_action = QAction(self._t("reset_timer"))
        self.reset_action.triggered.connect(lambda _checked=False: self.reset_work_timer_preserving_state())

        self.dashboard_action = QAction(self._t("dashboard"))
        self.dashboard_action.triggered.connect(self.open_dashboard)

        self.settings_action = QAction(self._t("settings"))
        # QAction.triggered 会注入 checked 布尔值；显式丢弃它，避免被误当成父窗口。
        self.settings_action.triggered.connect(lambda _checked=False: self.open_settings())

        self.about_action = QAction(self._t("about"))
        self.about_action.triggered.connect(lambda _checked=False: self.show_about())

        self.diagnostics_action = QAction(self._t("diagnostics"))
        self.diagnostics_action.triggered.connect(lambda _checked=False: self.export_diagnostics())

        self.quit_action = QAction(self._t("quit"))
        self.quit_action.triggered.connect(self.quit)

        self.menu.addAction(self.countdown_action)
        self.menu.addSeparator()
        self.menu.addAction(self.start_action)
        self.menu.addAction(self.pause_action)
        self.menu.addMenu(self.pause_for_menu)
        self.menu.addAction(self.start_break_action)
        self.menu.addAction(self.reset_action)
        self.menu.addSeparator()
        self.menu.addAction(self.dashboard_action)
        self.menu.addAction(self.settings_action)
        self.menu.addAction(self.diagnostics_action)
        self.menu.addAction(self.about_action)
        self.menu.addSeparator()
        self.menu.addAction(self.quit_action)
        return self.menu

    def _t(self, key: str, **values: object) -> str:
        return text(key, self.settings.language, **values)

    def _recreate_menu(self) -> None:
        old_menu = self.menu
        self.tray.setContextMenu(self._build_menu())
        old_menu.deleteLater()

    def _refresh_menu(self) -> None:
        self.countdown_action.setText(self._countdown_menu_text())
        menu_state = resolve_tray_menu_state(
            break_seconds=self.settings.break_seconds,
            is_waiting_break_confirmation=self.is_waiting_break_confirmation,
            is_started=self.is_started,
            is_paused=self.is_paused,
            is_on_break=self.is_on_break,
            language=self.settings.language,
        )
        self.start_action.setText(menu_state.start_text)
        self.start_action.setEnabled(menu_state.start_enabled)
        self.pause_action.setText(menu_state.pause_text)
        self.pause_action.setEnabled(menu_state.pause_enabled)
        self.pause_for_menu.setEnabled(self.flow_state is FlowState.FOCUSING)
        self.start_break_action.setEnabled(menu_state.break_enabled)
        self.reset_action.setEnabled(menu_state.reset_enabled)
        self.tray.setToolTip(self._tooltip())
        if self.dashboard_dialog is not None:
            self.dashboard_dialog.refresh()

    @property
    def is_started(self) -> bool:
        return self.flow_state is not FlowState.NOT_STARTED

    @property
    def is_paused(self) -> bool:
        return self.flow_state is FlowState.PAUSED

    @property
    def is_waiting_break_confirmation(self) -> bool:
        return self.flow_state is FlowState.WAITING_BREAK_CONFIRMATION

    @property
    def is_on_break(self) -> bool:
        return self.flow_state is FlowState.RESTING

    def _transition(self, event: FlowEvent) -> None:
        self.flow_state = transition(self.flow_state, event)

    def _countdown_menu_text(self) -> str:
        if self.is_on_break:
            return self._t("break_countdown", seconds=self.break_remaining)
        if self.is_waiting_break_confirmation:
            return self._t("focus_due")
        if not self.is_started:
            return self._t("focus_countdown", time=format_mmss(self.settings.work_minutes * 60))
        return self._t("focus_countdown", time=format_mmss(self.work_remaining))

    def _tooltip(self) -> str:
        if self.is_on_break:
            return self._t("tip_resting", app=APP_DISPLAY_NAME, seconds=self.break_remaining)
        if self.is_waiting_break_confirmation:
            return self._t("tip_due", app=APP_DISPLAY_NAME)
        if not self.is_started:
            return self._t("tip_not_started", app=APP_DISPLAY_NAME)
        if self.is_paused:
            return self._t("tip_paused", app=APP_DISPLAY_NAME, time=format_mmss(self.work_remaining))
        return self._t("tip_running", app=APP_DISPLAY_NAME, time=format_mmss(self.work_remaining))

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            if self.is_waiting_break_confirmation:
                self._show_prompt_window()
            elif self.is_on_break:
                self._show_break_window()
            else:
                self.open_dashboard()

    def start_or_resume(self) -> None:
        if self.is_on_break:
            return
        if self.is_waiting_break_confirmation:
            self.begin_break_countdown()
            return
        if not self.is_started:
            self._transition(FlowEvent.START)
            self.work_clock.reset(self.settings.work_minutes * 60, start=True)
            self.work_remaining = self.work_clock.remaining_seconds
            self.work_timer.start()
            self._start_focus_tracking()
            self.tray.showMessage(
                APP_DISPLAY_NAME,
                self._t("started_notice", minutes=self.settings.work_minutes),
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
        elif self.is_paused:
            self.scheduled_resume_timer.stop()
            self._scheduled_pause_minutes = None
            self._auto_pause_reason = None
            self._transition(FlowEvent.START)
            self.work_clock.start()
            self.work_timer.start()
            self._start_focus_tracking()
        self._refresh_menu()

    def _tick_work(self) -> None:
        if self.is_paused or self.is_on_break or self.is_waiting_break_confirmation or not self.is_started:
            return
        self._checkpoint_focus_tracking()
        self.work_remaining = self.work_clock.update()
        if self.work_remaining <= 0:
            if self.settings.defer_in_fullscreen and self._foreground_fullscreen:
                self._defer_break_for_fullscreen()
                return
            self.request_break()
            return
        self._refresh_menu()

    def _tick_break(self) -> None:
        self.break_remaining = self.break_clock.update()
        self._update_break_windows()
        self._refresh_menu()
        if self.break_remaining <= 0:
            self.complete_break()

    def _update_break_windows(self) -> None:
        self.popup_window.update_countdown(self.break_remaining)
        for window in self.fullscreen_windows:
            window.update_countdown(self.break_remaining)

    def _start_focus_tracking(self, *, now: datetime | None = None) -> None:
        if self._focus_checkpoint is None:
            self._focus_checkpoint = now or datetime.now()

    def _checkpoint_focus_tracking(self, *, now: datetime | None = None) -> int:
        if self._focus_checkpoint is None:
            return 0
        checkpoint = now or datetime.now()
        recorded = self.stats_repository.record_focus_interval(self._focus_checkpoint, checkpoint)
        self._continuous_focus_seconds += recorded
        self._focus_checkpoint = checkpoint
        return recorded

    def _stop_focus_tracking(self, *, now: datetime | None = None) -> int:
        recorded = self._checkpoint_focus_tracking(now=now)
        self._focus_checkpoint = None
        return recorded

    def _flush_stats(self) -> None:
        self._checkpoint_focus_tracking()
        self.stats_repository.flush()

    def request_break(self, *, manual: bool = False) -> None:
        if self.is_on_break or self.is_waiting_break_confirmation:
            return
        self._stop_focus_tracking()
        self.work_timer.stop()
        self.work_remaining = self.work_clock.pause()
        self._transition(FlowEvent.REQUEST_BREAK)
        self._break_deferred_for_fullscreen = False
        self.stats_repository.flush()

        if self.settings.enable_sound:
            QApplication.beep()
        if self.settings.enable_notifications:
            title = self._t("reminder_title")
            message = self._t(
                "manual_break_message" if manual else "due_break_message",
                distance=self.settings.distance_text,
                seconds=self.settings.break_seconds,
            )
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 6000)

        self._show_prompt_window()
        self._refresh_menu()

    def _show_prompt_window(self) -> None:
        if self.settings.enable_fullscreen:
            self._recreate_fullscreen_windows()
            for screen, window in zip(self.app.screens(), self.fullscreen_prompt_windows, strict=False):
                window.open_prompt(screen)
        elif self.settings.enable_popup:
            self.prompt_window.open_prompt()

    def begin_break_countdown(self) -> None:
        if self.is_on_break:
            return
        self._hide_prompt_windows()
        self._transition(FlowEvent.BEGIN_BREAK)
        self.break_clock.reset(self.settings.break_seconds, start=True)
        self.break_remaining = self.break_clock.remaining_seconds

        if self.settings.enable_sound:
            QApplication.beep()
        if self.settings.enable_notifications:
            self.tray.showMessage(
                APP_DISPLAY_NAME,
                self._t(
                    "break_started",
                    distance=self.settings.distance_text,
                    seconds=self.settings.break_seconds,
                ),
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )
        self._show_break_window()
        self.break_timer.start()
        self._refresh_menu()

    def _show_break_window(self) -> None:
        if self.settings.enable_fullscreen:
            self._recreate_fullscreen_windows()
            for screen, window in zip(self.app.screens(), self.fullscreen_windows, strict=False):
                window.start(self.settings.break_seconds, screen)
        elif self.settings.enable_popup:
            self.popup_window.start(self.settings.break_seconds)

    def complete_break(self) -> None:
        if not self.is_on_break:
            return
        self.break_remaining = self.break_clock.update()
        elapsed_rest_seconds = max(1, self.break_clock.elapsed_seconds)
        if self.break_remaining <= 0:
            elapsed_rest_seconds = self.break_clock.duration_seconds
        self.break_timer.stop()
        self.break_clock.pause()
        self._hide_break_windows()
        self.stats_repository.record_outcome(
            BreakOutcome.COMPLETED,
            rest_seconds=elapsed_rest_seconds,
            continuous_focus_seconds=self._continuous_focus_seconds,
        )
        self._continuous_focus_seconds = 0
        self.stats_repository.flush()

        start_next = self._show_break_completed_prompt()
        self._transition(FlowEvent.COMPLETE_AND_CONTINUE if start_next else FlowEvent.COMPLETE_AND_PAUSE)
        self.reset_work_timer(start=start_next)
        if start_next:
            self.work_timer.start()
        else:
            self.work_timer.stop()
        self._refresh_menu()

    def _show_break_completed_prompt(self) -> bool:
        completed_today = self.stats_repository.day(datetime.now().date()).completed_breaks
        if self.settings.enable_sound:
            QApplication.beep()
        if self.settings.enable_notifications:
            self.tray.showMessage(
                APP_DISPLAY_NAME,
                self._t("completion_notice", count=completed_today),
                QSystemTrayIcon.MessageIcon.Information,
                4000,
            )

        box = QMessageBox()
        box.setWindowTitle(self._t("completion_title"))
        box.setText(self._t("completion_heading"))
        box.setInformativeText(self._t("completion_detail", count=completed_today, minutes=self.settings.work_minutes))
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        start_button = box.addButton(self._t("next_round"), QMessageBox.ButtonRole.AcceptRole)
        pause_button = box.addButton(self._t("stay_paused"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(start_button)
        box.exec()
        return box.clickedButton() != pause_button

    def skip_break(self) -> None:
        if not self.is_on_break and not self.is_waiting_break_confirmation:
            return
        self.break_timer.stop()
        self._hide_prompt_windows()
        self._hide_break_windows()
        self._transition(FlowEvent.SKIP_BREAK)
        self._break_deferred_for_fullscreen = False
        self.stats_repository.record_outcome(
            BreakOutcome.SKIPPED,
            continuous_focus_seconds=self._continuous_focus_seconds,
        )
        self._continuous_focus_seconds = 0
        self.stats_repository.flush()
        self.reset_work_timer(start=True)
        self.work_timer.start()
        self._refresh_menu()

    def snooze(self, minutes: int = 1) -> None:
        if not self.is_on_break and not self.is_waiting_break_confirmation:
            return
        self.break_timer.stop()
        self._hide_prompt_windows()
        self._hide_break_windows()
        self._transition(FlowEvent.SNOOZE)
        self._break_deferred_for_fullscreen = False
        self.stats_repository.record_outcome(BreakOutcome.SNOOZED)
        self.stats_repository.flush()
        self.work_clock.reset(max(1, minutes * 60), start=True)
        self.work_remaining = self.work_clock.remaining_seconds
        self.work_timer.start()
        self._start_focus_tracking()
        self._refresh_menu()

    def _hide_prompt_windows(self) -> None:
        self.prompt_window.hide()
        for window in self.fullscreen_prompt_windows:
            window.hide()

    def _hide_break_windows(self) -> None:
        self.popup_window.hide()
        for window in self.fullscreen_windows:
            window.hide()

    def reset_work_timer(self, *, start: bool = True) -> None:
        if self.is_on_break or self.is_waiting_break_confirmation:
            return
        self._stop_focus_tracking()
        self._break_deferred_for_fullscreen = False
        self.work_clock.reset(self.settings.work_minutes * 60, start=start)
        self.work_remaining = self.work_clock.remaining_seconds
        self.tray.setToolTip(self._tooltip())
        event = FlowEvent.RESET_AND_START if start else FlowEvent.RESET_AND_PAUSE
        if can_transition(self.flow_state, event):
            self._transition(event)
        if start:
            self.work_timer.start()
            self._start_focus_tracking()
        else:
            self.work_timer.stop()
        self._refresh_menu()

    def reset_work_timer_preserving_state(self) -> None:
        """重置完整时长，但不把暂停状态或未开始状态悄悄变成运行状态。"""

        if not self.is_started or self.is_on_break or self.is_waiting_break_confirmation:
            return
        self.reset_work_timer(start=not self.is_paused)

    def toggle_pause(self) -> None:
        if self.is_on_break or self.is_waiting_break_confirmation:
            return
        if not self.is_started:
            self.start_or_resume()
            return
        if self.is_paused:
            self.scheduled_resume_timer.stop()
            self._scheduled_pause_minutes = None
            self._auto_pause_reason = None
            self._transition(FlowEvent.START)
            self.work_clock.start()
            self.work_timer.start()
            self._start_focus_tracking()
        else:
            self.scheduled_resume_timer.stop()
            self._scheduled_pause_minutes = None
            self._auto_pause_reason = None
            self._transition(FlowEvent.PAUSE)
            self._stop_focus_tracking()
            self.work_remaining = self.work_clock.pause()
            self.work_timer.stop()
        self._refresh_menu()

    def pause_for(self, minutes: int) -> None:
        if self.flow_state is not FlowState.FOCUSING:
            return
        bounded_minutes = min(max(int(minutes), 1), 24 * 60)
        self._transition(FlowEvent.PAUSE)
        self._stop_focus_tracking()
        self.work_remaining = self.work_clock.pause()
        self.work_timer.stop()
        self._auto_pause_reason = None
        self._scheduled_pause_minutes = bounded_minutes
        self.scheduled_resume_timer.start(bounded_minutes * 60 * 1000)
        self.tray.showMessage(
            APP_DISPLAY_NAME,
            self._t("timed_paused", minutes=bounded_minutes),
            QSystemTrayIcon.MessageIcon.Information,
            3000,
        )
        self._refresh_menu()

    def _resume_scheduled_pause(self) -> None:
        if self.flow_state is not FlowState.PAUSED or self._scheduled_pause_minutes is None:
            return
        self._scheduled_pause_minutes = None
        self.start_or_resume()
        self.tray.showMessage(
            APP_DISPLAY_NAME,
            self._t("timed_resumed"),
            QSystemTrayIcon.MessageIcon.Information,
            3000,
        )

    def _auto_pause(self, reason: str) -> None:
        if self.flow_state is not FlowState.FOCUSING:
            return
        self._transition(FlowEvent.PAUSE)
        self._stop_focus_tracking()
        self.work_remaining = self.work_clock.pause()
        self.work_timer.stop()
        self._auto_pause_reason = reason
        self._refresh_menu()

    def _on_system_activity(self, snapshot: ActivitySnapshot) -> None:
        was_fullscreen = self._foreground_fullscreen
        self._foreground_fullscreen = snapshot.foreground_fullscreen

        if snapshot.resumed_from_sleep and self.flow_state is FlowState.FOCUSING:
            self._auto_pause("reason_sleep")
            return

        idle_threshold = self.settings.idle_minutes * 60
        inactive = self.settings.auto_pause_idle and (
            snapshot.session_locked or snapshot.idle_seconds >= idle_threshold
        )
        if inactive and self.flow_state is FlowState.FOCUSING:
            self._auto_pause("reason_locked" if snapshot.session_locked else "reason_idle")
        elif (
            not inactive
            and self.flow_state is FlowState.PAUSED
            and self._auto_pause_reason is not None
            and self.settings.auto_resume_idle
        ):
            reason = self._auto_pause_reason
            self._auto_pause_reason = None
            self.start_or_resume()
            self.tray.showMessage(
                APP_DISPLAY_NAME,
                self._t("auto_resumed", reason=self._t(reason)),
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )

        if (
            was_fullscreen
            and not snapshot.foreground_fullscreen
            and self._break_deferred_for_fullscreen
            and self.flow_state is FlowState.FOCUSING
        ):
            self._break_deferred_for_fullscreen = False
            self.request_break()

    def _defer_break_for_fullscreen(self) -> None:
        self._break_deferred_for_fullscreen = True
        defer_seconds = max(60, self.settings.snooze_minutes * 60)
        self.work_clock.reset(defer_seconds, start=True)
        self.work_remaining = self.work_clock.remaining_seconds
        self.tray.showMessage(
            APP_DISPLAY_NAME,
            self._t("fullscreen_deferred"),
            QSystemTrayIcon.MessageIcon.Information,
            3500,
        )
        self._refresh_menu()

    def open_settings(self, parent: QWidget | None = None) -> None:
        self.settings.start_on_boot = self._startup_enabled_from_registry(self.settings.start_on_boot)
        dialog = SettingsDialog(self.settings, parent)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            next_settings = dialog.to_settings()
            language_changed = next_settings.language != self.settings.language
            dashboard_state = self.dashboard_dialog.view_state() if self.dashboard_dialog is not None else None
            dashboard_was_visible = self.dashboard_dialog is not None and self.dashboard_dialog.isVisible()
            startup_error = self._sync_startup_setting(next_settings.start_on_boot)
            if startup_error is not None:
                next_settings.start_on_boot = self.settings.start_on_boot
            self.settings = next_settings
            apply_app_theme(self.app, self.settings.theme)
            self._recreate_menu()
            if self._auto_pause_reason is not None and not self.settings.auto_pause_idle:
                self._auto_pause_reason = None
                self.start_or_resume()
            save_settings(self.settings)
            self._recreate_windows()
            if self.dashboard_dialog is not None and language_changed:
                old_dashboard = self.dashboard_dialog
                self.dashboard_dialog = None
                old_dashboard.hide()
                old_dashboard.deleteLater()
                # 语言相关文字分散在图表、统计卡片和工具提示中，重建比逐个刷新更可靠；
                # 但必须恢复用户正在查看的日/周和日期，避免保存设置后视图跳回今天。
                if dashboard_was_visible:
                    self.open_dashboard()
                    if self.dashboard_dialog is not None and dashboard_state is not None:
                        self.dashboard_dialog.restore_view_state(dashboard_state)
            elif self.dashboard_dialog is not None:
                self.dashboard_dialog.apply_theme()
            if not self.is_on_break and not self.is_waiting_break_confirmation:
                self.reset_work_timer(start=self.is_started and not self.is_paused)
            self._refresh_menu()
            if startup_error is None:
                self.tray.showMessage(
                    APP_DISPLAY_NAME,
                    self._t("saved"),
                    QSystemTrayIcon.MessageIcon.Information,
                    2500,
                )
            else:
                QMessageBox.warning(None, self._t("startup_failed_title"), str(startup_error))
                self.tray.showMessage(
                    "202020Reminder",
                    self._t("saved_startup_failed"),
                    QSystemTrayIcon.MessageIcon.Warning,
                    3500,
                )

    def _refresh_system_theme(self) -> None:
        if self.settings.theme != "system":
            return
        apply_app_theme(self.app, self.settings.theme)
        self._recreate_windows()
        if self.dashboard_dialog is not None:
            self.dashboard_dialog.apply_theme()

    def _startup_enabled_from_registry(self, fallback: bool) -> bool:
        try:
            return is_startup_enabled()
        except StartupRegistryError:
            return fallback

    def _sync_startup_setting(self, enabled: bool) -> StartupRegistryError | None:
        try:
            set_startup_enabled(enabled)
        except StartupRegistryError as exc:
            return exc
        return None

    def _recreate_windows(self) -> None:
        self._hide_prompt_windows()
        self._hide_break_windows()
        self.prompt_window.deleteLater()
        self.popup_window.deleteLater()
        self.prompt_window = self._make_prompt_window(fullscreen=False)
        self.popup_window = self._make_break_window(fullscreen=False)
        self._recreate_fullscreen_windows()

    def _recreate_fullscreen_windows(self) -> None:
        for window in (*self.fullscreen_prompt_windows, *self.fullscreen_windows):
            window.hide()
            window.deleteLater()
        screens = self.app.screens()
        window_count = max(1, len(screens))
        self.fullscreen_prompt_windows = [self._make_prompt_window(fullscreen=True) for _index in range(window_count)]
        self.fullscreen_windows = [self._make_break_window(fullscreen=True) for _index in range(window_count)]

    def open_dashboard(self) -> None:
        if self.dashboard_dialog is None:
            # QtCharts 是启动路径中最重的可选模块之一，必须等用户首次打开控制面板
            # 再导入，避免本次新增工具菜单破坏既有的快速启动优化。
            from .dashboard import DashboardDialog

            dialog = DashboardDialog(self)
            self.dashboard_dialog = dialog
            dialog.finished.connect(lambda *_args, target=dialog: self._clear_dashboard_reference(target))
        self.dashboard_dialog.refresh()
        self.dashboard_dialog.show()
        self.dashboard_dialog.raise_()
        self.dashboard_dialog.activateWindow()

    def _clear_dashboard_reference(self, dialog: "DashboardDialog") -> None:
        # 语言切换可能在旧窗口销毁前创建新窗口，不能让旧窗口的 finished 信号清掉
        # 新窗口引用，否则之后会重复创建控制面板。
        if self.dashboard_dialog is dialog:
            self.dashboard_dialog = None

    @property
    def is_checking_for_updates(self) -> bool:
        return self._update_thread is not None and self._update_thread.isRunning()

    def check_for_updates(self, parent: QWidget | None = None) -> None:
        """只在用户明确点击后检查更新，绝不在启动阶段自动联网。"""

        del parent
        if self.is_checking_for_updates:
            return
        thread = QThread(self)
        worker = _UpdateCheckWorker()
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._show_update_result)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(lambda target=thread: self._clear_update_thread(target))
        thread.finished.connect(thread.deleteLater)
        self._update_thread = thread
        self._update_worker = worker
        if self.dashboard_dialog is not None:
            self.dashboard_dialog.set_update_checking(True)
        thread.start()

    @Slot(object)
    def _show_update_result(self, result: "UpdateCheckResult") -> None:
        from .update_checker import UpdateFailure, UpdateStatus

        if self.dashboard_dialog is not None:
            self.dashboard_dialog.set_update_checking(False)
        parent = self.dashboard_dialog if self.dashboard_dialog is not None and self.dashboard_dialog.isVisible() else None
        if result.status is UpdateStatus.UPDATE_AVAILABLE:
            message_box = QMessageBox(parent)
            message_box.setIcon(QMessageBox.Icon.Information)
            message_box.setWindowTitle(self._t("update_title"))
            message_box.setText(
                self._t("update_available", current=result.current_version, latest=result.latest_version or "-")
            )
            open_button = message_box.addButton(
                self._t("open_download_page"), QMessageBox.ButtonRole.AcceptRole
            )
            message_box.addButton(self._t("later"), QMessageBox.ButtonRole.RejectRole)
            message_box.exec()
            if message_box.clickedButton() is open_button and result.release_url is not None:
                QDesktopServices.openUrl(QUrl(result.release_url))
            return
        if result.status is UpdateStatus.UP_TO_DATE:
            QMessageBox.information(
                parent,
                self._t("update_title"),
                self._t("update_current", current=result.current_version),
            )
            return
        if result.status is UpdateStatus.DEVELOPMENT:
            QMessageBox.information(
                parent,
                self._t("update_title"),
                self._t(
                    "update_development",
                    current=result.current_version,
                    latest=result.latest_version or "-",
                ),
            )
            return
        failure_keys = {
            UpdateFailure.NETWORK: "update_failed_network",
            UpdateFailure.RATE_LIMIT: "update_failed_rate_limit",
            UpdateFailure.NOT_FOUND: "update_failed_not_found",
            UpdateFailure.INVALID_RESPONSE: "update_failed_invalid",
        }
        QMessageBox.warning(
            parent,
            self._t("update_title"),
            self._t(failure_keys.get(result.failure, "update_failed_invalid")),
        )

    def _clear_update_thread(self, thread: QThread) -> None:
        if self._update_thread is thread:
            self._update_thread = None
            self._update_worker = None

    def show_about(self, parent: QWidget | None = None) -> None:
        QMessageBox.about(
            parent,
            self._t("about_title"),
            self._t("about_text"),
        )

    def export_diagnostics(self, parent: QWidget | None = None) -> None:
        selected_path, _selected_filter = QFileDialog.getSaveFileName(
            parent,
            self._t("export_title"),
            "202020Reminder-diagnostics.json",
            self._t("json_files"),
        )
        if not selected_path:
            return
        try:
            export_diagnostics(self, Path(selected_path))
        except OSError as exc:
            QMessageBox.warning(parent, self._t("export_failed"), self._t("export_error", error=exc))
            return
        self.tray.showMessage(
            APP_DISPLAY_NAME,
            self._t("exported"),
            QSystemTrayIcon.MessageIcon.Information,
            3500,
        )

    def quit(self) -> None:
        self.shutdown()
        self.app.quit()

    def shutdown(self) -> None:
        """Persist state exactly once for every normal application exit path."""

        if self._is_shutting_down:
            return
        self._is_shutting_down = True
        self._stop_focus_tracking()
        self.stats_repository.flush(force=True)
        self.stats_flush_timer.stop()
        self.activity_monitor.stop()
        self.scheduled_resume_timer.stop()
        self.break_timer.stop()
        self.work_timer.stop()
        self._hide_prompt_windows()
        self._hide_break_windows()
        if self._update_thread is not None and self._update_thread.isRunning():
            # Python 网络请求无法安全强制终止；最多等待既定10秒超时，避免 QThread
            # 仍运行时被销毁导致进程崩溃。该等待只可能发生在用户主动检查后立即退出。
            self._update_thread.quit()
            self._update_thread.wait(10_500)
        self.tray.hide()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_DISPLAY_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setWindowIcon(QIcon(asset_path("assets/icon.svg")))
    app.setQuitOnLastWindowClosed(False)

    # Let Ctrl+C in a development terminal close the app cleanly instead of printing a scary traceback.
    try:
        signal.signal(signal.SIGINT, lambda *_args: app.quit())
    except (ValueError, AttributeError):
        # Some embedded or frozen environments may not allow signal handlers.
        pass

    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(
            None,
            APP_DISPLAY_NAME,
            text("tray_unavailable", load_settings().language),
        )
        return 1

    _instance_guard = SingleInstanceGuard()
    if not _instance_guard.acquire():
        return 0

    _controller = EyeBreakController(app)
    _instance_guard.activation_requested.connect(_controller.open_dashboard)
    app.aboutToQuit.connect(_instance_guard.close)
    app.aboutToQuit.connect(_controller.shutdown)
    try:
        return app.exec()
    except KeyboardInterrupt:
        # Friendly exit when running from PowerShell / Windows Terminal during development.
        return 0
