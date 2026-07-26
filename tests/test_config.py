from __future__ import annotations

from twenty_twenty_twenty_reminder.config import Settings, load_settings, save_settings
from twenty_twenty_twenty_reminder.timer_state import ReminderClock


def test_settings_clamps_invalid_values() -> None:
    settings = Settings.from_dict(
        {
            "work_minutes": -10,
            "break_seconds": "bad",
            "snooze_minutes": 99,
            "idle_minutes": 999,
            "distance_text": "",
            "theme": "neon",
            "language": "xx",
        }
    )
    assert settings.work_minutes == 1
    assert settings.break_seconds == 20
    assert settings.snooze_minutes == 10
    assert settings.idle_minutes == 60
    assert settings.distance_text == "20英尺/约6米以外"
    assert settings.theme == "system"
    assert settings.language == "zh_CN"


def test_settings_keeps_at_least_one_visual_reminder() -> None:
    settings = Settings.from_dict(
        {
            "enable_notifications": False,
            "enable_popup": False,
            "enable_fullscreen": False,
        }
    )
    assert settings.enable_popup is True


def test_settings_does_not_treat_non_empty_strings_as_true() -> None:
    settings = Settings.from_dict(
        {
            "enable_sound": "false",
            "enable_notifications": "true",
            "enable_popup": False,
        }
    )

    assert settings.enable_sound is True
    assert settings.enable_notifications is True
    assert settings.enable_popup is False


def test_default_starts_waiting_for_user() -> None:
    settings = Settings()
    assert settings.start_paused is True


def test_start_on_boot_defaults_disabled_for_old_settings() -> None:
    settings = Settings.from_dict({})
    assert settings.start_on_boot is False


def test_settings_save_uses_readable_json(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    save_settings(Settings(work_minutes=25, break_seconds=30, snooze_minutes=3, start_on_boot=True))

    loaded = load_settings()

    assert loaded.work_minutes == 25
    assert loaded.break_seconds == 30
    assert loaded.snooze_minutes == 3
    assert loaded.start_on_boot is True


def test_corrupt_settings_are_backed_up_once(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    settings_path = tmp_path / "202020Reminder" / "settings.json"
    settings_path.parent.mkdir(parents=True)
    settings_path.write_text("{not-json", encoding="utf-8")

    assert load_settings() == Settings()
    assert load_settings() == Settings()

    backups = list(settings_path.parent.glob("settings.json.corrupt-*.bak"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "{not-json"


def test_reminder_clock_uses_deadline_time() -> None:
    clock = ReminderClock(20)
    clock.start(now=100.0)

    assert clock.update(now=105.0) == 15
    assert clock.update(now=130.0) == 0
    assert clock.elapsed_seconds == 20


def test_reminder_clock_pause_and_resume_keeps_remaining_time() -> None:
    clock = ReminderClock(20)
    clock.start(now=100.0)

    assert clock.pause(now=108.0) == 12
    assert clock.update(now=500.0) == 12

    clock.start(now=600.0)

    assert clock.update(now=605.0) == 7
