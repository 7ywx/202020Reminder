from __future__ import annotations

from twenty_twenty_twenty_reminder.tray_menu import resolve_tray_menu_state


def test_paused_tray_menu_has_single_continue_action() -> None:
    state = resolve_tray_menu_state(
        break_seconds=20,
        is_waiting_break_confirmation=False,
        is_started=True,
        is_paused=True,
        is_on_break=False,
    )

    assert state.start_text == "继续"
    assert state.start_enabled is True
    assert state.pause_text == "暂停"
    assert state.pause_enabled is False


def test_running_tray_menu_keeps_pause_available() -> None:
    state = resolve_tray_menu_state(
        break_seconds=20,
        is_waiting_break_confirmation=False,
        is_started=True,
        is_paused=False,
        is_on_break=False,
    )

    assert state.start_text == "正在计时"
    assert state.start_enabled is False
    assert state.pause_text == "暂停"
    assert state.pause_enabled is True
    assert state.break_enabled is True
    assert state.reset_enabled is True


def test_waiting_break_tray_menu_starts_break_without_pause() -> None:
    state = resolve_tray_menu_state(
        break_seconds=30,
        is_waiting_break_confirmation=True,
        is_started=True,
        is_paused=False,
        is_on_break=False,
    )

    assert state.start_text == "开始休息30秒"
    assert state.start_enabled is True
    assert state.pause_text == "暂停"
    assert state.pause_enabled is False
    assert state.break_enabled is False
    assert state.reset_enabled is False


def test_initial_tray_menu_starts_without_pause_or_break() -> None:
    state = resolve_tray_menu_state(
        break_seconds=20,
        is_waiting_break_confirmation=False,
        is_started=False,
        is_paused=True,
        is_on_break=False,
    )

    assert state.start_text == "开始"
    assert state.start_enabled is True
    assert state.pause_text == "暂停"
    assert state.pause_enabled is False
    assert state.break_enabled is False
    assert state.reset_enabled is False


def test_break_tray_menu_disables_work_actions() -> None:
    state = resolve_tray_menu_state(
        break_seconds=20,
        is_waiting_break_confirmation=False,
        is_started=True,
        is_paused=False,
        is_on_break=True,
    )

    assert state.start_text == "正在计时"
    assert state.start_enabled is False
    assert state.pause_text == "暂停"
    assert state.pause_enabled is False
    assert state.break_enabled is False
    assert state.reset_enabled is False
