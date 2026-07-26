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

    def start_or_resume(self) -> None:
        pass

    def toggle_pause(self) -> None:
        pass

    def request_break(self, *, manual: bool = False) -> None:
        del manual

    def reset_work_timer(self, *, start: bool = True) -> None:
        del start
        pass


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
