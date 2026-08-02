from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from twenty_twenty_twenty_reminder import app as app_module  # noqa: E402
from twenty_twenty_twenty_reminder.config import Settings  # noqa: E402
from twenty_twenty_twenty_reminder.flow import FlowState  # noqa: E402
from twenty_twenty_twenty_reminder.stats import StatsRepository  # noqa: E402
from twenty_twenty_twenty_reminder.system_activity import ActivitySnapshot  # noqa: E402


def _controller(tmp_path, monkeypatch) -> app_module.EyeBreakController:
    application = QApplication.instance() or QApplication([])
    settings = Settings(
        start_paused=False,
        enable_notifications=False,
        enable_popup=True,
        auto_pause_idle=True,
        idle_minutes=1,
    )
    repository = StatsRepository(tmp_path / "stats.json")
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    monkeypatch.setattr(app_module, "StatsRepository", lambda: repository)
    monkeypatch.setattr(app_module.SystemActivityMonitor, "start", lambda self: None)
    monkeypatch.setattr(
        app_module.EyeBreakController,
        "_startup_enabled_from_registry",
        lambda self, fallback: fallback,
    )
    return app_module.EyeBreakController(application)


def test_reset_actions_always_restart_instead_of_consuming_qt_checked_flag(tmp_path, monkeypatch) -> None:
    controller = _controller(tmp_path, monkeypatch)
    try:
        controller.work_clock.pause()
        controller.work_timer.stop()

        controller.reset_action.trigger()

        assert controller.flow_state is FlowState.FOCUSING
        assert controller.work_clock.is_running
        assert controller.work_timer.isActive()
    finally:
        controller.shutdown()


def test_preserving_reset_keeps_paused_state_and_does_not_start_initial_timer(tmp_path, monkeypatch) -> None:
    controller = _controller(tmp_path, monkeypatch)
    try:
        controller.toggle_pause()
        assert controller.flow_state is FlowState.PAUSED

        controller.reset_work_timer_preserving_state()

        assert controller.flow_state is FlowState.PAUSED
        assert controller.work_clock.is_running is False
        assert controller.work_timer.isActive() is False

        controller.flow_state = FlowState.NOT_STARTED
        controller.reset_work_timer_preserving_state()
        assert controller.flow_state is FlowState.NOT_STARTED
        assert controller.work_timer.isActive() is False
    finally:
        controller.shutdown()


def test_idle_pause_and_activity_resume_preserve_remaining_time(tmp_path, monkeypatch) -> None:
    controller = _controller(tmp_path, monkeypatch)
    try:
        original_remaining = controller.work_remaining
        controller._on_system_activity(
            ActivitySnapshot(idle_seconds=61, session_locked=False, foreground_fullscreen=False)
        )

        assert controller.flow_state is FlowState.PAUSED
        assert controller._auto_pause_reason == "reason_idle"
        assert controller.work_remaining <= original_remaining

        controller._on_system_activity(
            ActivitySnapshot(idle_seconds=0, session_locked=False, foreground_fullscreen=False)
        )

        assert controller.flow_state is FlowState.FOCUSING
        assert controller._auto_pause_reason is None
    finally:
        controller.shutdown()


def test_timed_pause_can_be_resumed_early(tmp_path, monkeypatch) -> None:
    controller = _controller(tmp_path, monkeypatch)
    try:
        controller.pause_for(30)
        assert controller.flow_state is FlowState.PAUSED
        assert controller.scheduled_resume_timer.isActive()

        controller.start_or_resume()

        assert controller.flow_state is FlowState.FOCUSING
        assert controller.scheduled_resume_timer.isActive() is False
    finally:
        controller.shutdown()


def test_fullscreen_deferral_prompts_when_fullscreen_ends(tmp_path, monkeypatch) -> None:
    controller = _controller(tmp_path, monkeypatch)
    try:
        controller._foreground_fullscreen = True
        controller._defer_break_for_fullscreen()

        assert controller._break_deferred_for_fullscreen is True
        assert controller.flow_state is FlowState.FOCUSING

        controller._on_system_activity(
            ActivitySnapshot(idle_seconds=0, session_locked=False, foreground_fullscreen=False)
        )

        assert controller._break_deferred_for_fullscreen is False
        assert controller.flow_state is FlowState.WAITING_BREAK_CONFIRMATION
    finally:
        controller.shutdown()


def test_shutdown_is_idempotent_and_flushes_stats(tmp_path, monkeypatch) -> None:
    controller = _controller(tmp_path, monkeypatch)
    stats_path = controller.stats_repository.path

    controller.shutdown()
    controller.shutdown()

    assert controller._is_shutting_down is True
    assert stats_path.exists()
    assert controller.work_timer.isActive() is False
    assert controller.stats_flush_timer.isActive() is False
