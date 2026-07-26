from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from twenty_twenty_twenty_reminder import system_activity  # noqa: E402
from twenty_twenty_twenty_reminder.system_activity import SystemActivityMonitor  # noqa: E402


def test_monitor_reports_sleep_gap_and_privacy_safe_activity(monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(system_activity, "get_idle_seconds", lambda: 360)
    monkeypatch.setattr(system_activity, "is_session_locked", lambda: True)
    monkeypatch.setattr(system_activity, "is_foreground_fullscreen", lambda: False)
    monitor = SystemActivityMonitor(interval_ms=5000)
    snapshots = []
    monitor.activity_changed.connect(snapshots.append)

    monitor.poll(now=100.0)
    resumed = monitor.poll(now=120.0)
    app.processEvents()

    assert resumed.resumed_from_sleep is True
    assert resumed.idle_seconds == 360
    assert resumed.session_locked is True
    assert len(snapshots) == 2


def test_non_windows_fallbacks_are_safe(monkeypatch) -> None:
    monkeypatch.setattr(system_activity.os, "name", "posix")

    assert system_activity.get_idle_seconds() == 0
    assert system_activity.is_session_locked() is False
    assert system_activity.is_foreground_fullscreen() is False


@pytest.mark.skipif(os.name != "nt", reason="Windows API smoke test")
def test_windows_activity_apis_return_safe_scalar_values() -> None:
    assert isinstance(system_activity.get_idle_seconds(), int)
    assert isinstance(system_activity.is_session_locked(), bool)
    assert isinstance(system_activity.is_foreground_fullscreen(), bool)
