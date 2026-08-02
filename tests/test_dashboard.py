from __future__ import annotations

import os
from datetime import date, datetime, time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from twenty_twenty_twenty_reminder.config import Settings  # noqa: E402
from twenty_twenty_twenty_reminder.dashboard import DashboardDialog  # noqa: E402
from twenty_twenty_twenty_reminder.stats import BreakOutcome, StatsRepository  # noqa: E402


class _TrayStub:
    def isVisible(self) -> bool:  # noqa: N802
        return False

    def showMessage(self, *_args) -> None:  # noqa: N802, ANN002
        pass


class _ControllerStub:
    def __init__(self, repository: StatsRepository, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        self.stats_repository = repository
        self.is_started = False
        self.is_paused = True
        self.is_waiting_break_confirmation = False
        self.is_on_break = False
        self.work_remaining = self.settings.work_minutes * 60
        self.break_remaining = self.settings.break_seconds
        self.tray = _TrayStub()
        self.is_checking_for_updates = False
        self.start_calls = 0
        self.pause_calls = 0
        self.break_calls = 0
        self.reset_calls = 0
        self.settings_parent = None
        self.update_parent = None
        self.diagnostics_parent = None
        self.about_parent = None

    def start_or_resume(self) -> None:
        self.start_calls += 1

    def toggle_pause(self) -> None:
        self.pause_calls += 1

    def request_break(self, *, manual: bool = False) -> None:
        if manual:
            self.break_calls += 1

    def reset_work_timer_preserving_state(self) -> None:
        self.reset_calls += 1

    def open_settings(self, parent=None) -> None:
        self.settings_parent = parent

    def check_for_updates(self, parent=None) -> None:
        self.update_parent = parent

    def export_diagnostics(self, parent=None) -> None:
        self.diagnostics_parent = parent

    def show_about(self, parent=None) -> None:
        self.about_parent = parent


def _application() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_dashboard_navigation_never_moves_into_the_future(tmp_path) -> None:
    app = _application()
    dialog = DashboardDialog(_ControllerStub(StatsRepository(tmp_path / "stats.json")))

    assert dialog.minimumWidth() == 900
    assert dialog.minimumHeight() == 640
    assert dialog.day_button.isChecked()
    assert dialog.next_button.isEnabled() is False

    dialog.navigate_period(-1)
    assert dialog.selected_day == date.today().fromordinal(date.today().toordinal() - 1)
    assert dialog.next_button.isEnabled() is True

    dialog.navigate_period(1)
    dialog.navigate_period(1)
    assert dialog.selected_day == date.today()
    assert dialog.next_button.isEnabled() is False

    dialog.set_mode("week")
    assert dialog.week_button.isChecked()
    assert dialog.chart_stack.currentIndex() == 1
    assert dialog.selected_week_start.weekday() == 0

    dialog.deleteLater()
    app.processEvents()


def test_dashboard_renders_recorded_stats_and_empty_history(tmp_path) -> None:
    app = _application()
    repository = StatsRepository(tmp_path / "stats.json")
    today = date.today()
    repository.record_focus_interval(
        datetime.combine(today, time(9, 0)),
        datetime.combine(today, time(9, 40)),
    )
    repository.record_outcome(
        BreakOutcome.COMPLETED,
        at=datetime.combine(today, time(9, 41)),
        rest_seconds=20,
        continuous_focus_seconds=2400,
    )
    dialog = DashboardDialog(_ControllerStub(repository))
    dialog.refresh(force_statistics=True)

    assert dialog.empty_label.isHidden()
    assert dialog.cards["completed"].value_label.text() == "1次"
    assert dialog.cards["focus"].value_label.text() == "40分钟"
    assert dialog.cards["rate"].value_label.text() == "100%"

    dialog.navigate_period(-1)
    assert dialog.empty_label.isHidden() is False
    assert dialog.cards["completed"].value_label.text() == "0次"

    dialog.deleteLater()
    app.processEvents()


def test_dashboard_supports_english_ui(tmp_path) -> None:
    app = _application()
    controller = _ControllerStub(StatsRepository(tmp_path / "stats.json"), Settings(language="en"))
    dialog = DashboardDialog(controller)
    dialog.refresh(force_statistics=True)

    assert dialog.status_label.text() == "Not started"
    assert dialog.cards["completed"].title_label.text() == "Completed breaks"
    assert dialog.current_button.text() == "Today"

    dialog.deleteLater()
    app.processEvents()


def test_dashboard_primary_action_matches_timer_state(tmp_path) -> None:
    app = _application()
    controller = _ControllerStub(StatsRepository(tmp_path / "stats.json"))
    dialog = DashboardDialog(controller)

    dialog.refresh()
    assert dialog.start_button.text() == "开始计时"
    assert dialog.break_now_button.isEnabled() is False
    assert dialog.reset_button.isEnabled() is False
    dialog.start_button.click()
    assert controller.start_calls == 1

    controller.is_started = True
    controller.is_paused = False
    dialog.refresh()
    assert dialog.start_button.text() == "暂停计时"
    assert dialog.break_now_button.isEnabled() is True
    assert dialog.reset_button.isEnabled() is True
    dialog.start_button.click()
    assert controller.pause_calls == 1

    controller.is_paused = True
    dialog.refresh()
    assert dialog.start_button.text() == "继续计时"
    dialog.start_button.click()
    assert controller.start_calls == 2
    dialog.reset_button.click()
    assert controller.reset_calls == 1

    controller.is_paused = False
    controller.is_waiting_break_confirmation = True
    dialog.refresh()
    assert dialog.start_button.text() == "开始休息20秒"
    assert dialog.break_now_button.isEnabled() is False
    assert dialog.reset_button.isEnabled() is False

    controller.is_waiting_break_confirmation = False
    controller.is_on_break = True
    dialog.refresh()
    assert dialog.start_button.text() == "休息中"
    assert dialog.start_button.isEnabled() is False

    dialog.deleteLater()
    app.processEvents()


def test_dashboard_exposes_settings_and_low_frequency_more_menu(tmp_path) -> None:
    app = _application()
    controller = _ControllerStub(StatsRepository(tmp_path / "stats.json"))
    dialog = DashboardDialog(controller)

    assert dialog.settings_button.text() == "设置"
    assert dialog.more_button.text() == "更多"
    assert dialog.update_action.text() == "检查更新"
    assert dialog.diagnostics_action.text() == "导出诊断信息"
    assert dialog.about_action.text() == "关于"

    dialog.settings_button.click()
    dialog.update_action.trigger()
    dialog.diagnostics_action.trigger()
    dialog.about_action.trigger()

    assert controller.settings_parent is dialog
    assert controller.update_parent is dialog
    assert controller.diagnostics_parent is dialog
    assert controller.about_parent is dialog

    dialog.set_update_checking(True)
    assert dialog.update_action.text() == "正在检查…"
    assert dialog.update_action.isEnabled() is False

    dialog.deleteLater()
    app.processEvents()


def test_dashboard_view_state_round_trips_for_language_rebuild(tmp_path) -> None:
    app = _application()
    dialog = DashboardDialog(_ControllerStub(StatsRepository(tmp_path / "stats.json")))
    dialog.navigate_period(-1)
    dialog.set_mode("week")
    state = dialog.view_state()

    restored = DashboardDialog(_ControllerStub(StatsRepository(tmp_path / "other-stats.json")))
    restored.restore_view_state(state)

    assert restored.mode == "week"
    assert restored.selected_day == state[1]
    assert restored.selected_week_start == state[2]

    dialog.deleteLater()
    restored.deleteLater()
    app.processEvents()
