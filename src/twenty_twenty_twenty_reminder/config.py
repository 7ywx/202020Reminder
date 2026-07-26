from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .storage import atomic_write_json, load_json_object

APP_NAME = "202020Reminder"
APP_PACKAGE = "twenty_twenty_twenty_reminder"
CONFIG_VERSION = 4
SNOOZE_MINUTES_MIN = 1
SNOOZE_MINUTES_MAX = 10
IDLE_MINUTES_MIN = 1
IDLE_MINUTES_MAX = 60


def app_data_dir() -> Path:
    """Return a writable app data directory.

    On Windows this uses %APPDATA%/202020Reminder. On other systems it falls
    back to ~/.config/202020Reminder so contributors can still test locally.
    """
    appdata = os.getenv("APPDATA")
    base = Path(appdata) if appdata else Path.home() / ".config"
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_file() -> Path:
    return app_data_dir() / "settings.json"


@dataclass(slots=True)
class Settings:
    """User configurable reminder settings."""

    config_version: int = CONFIG_VERSION
    work_minutes: int = 20
    break_seconds: int = 20
    distance_text: str = "20英尺/约6米以外"
    enable_sound: bool = True
    enable_notifications: bool = True
    enable_popup: bool = True
    enable_fullscreen: bool = False
    always_on_top: bool = True
    start_paused: bool = True
    start_on_boot: bool = False
    snooze_minutes: int = 1
    auto_pause_idle: bool = True
    idle_minutes: int = 5
    auto_resume_idle: bool = True
    defer_in_fullscreen: bool = True
    theme: str = "system"
    language: str = "zh_CN"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        defaults = asdict(cls())
        cleaned: dict[str, Any] = {}
        for key, default_value in defaults.items():
            cleaned[key] = data.get(key, default_value)

        cleaned["config_version"] = CONFIG_VERSION
        cleaned["work_minutes"] = _clamp_int(cleaned["work_minutes"], 1, 180, 20)
        cleaned["break_seconds"] = _clamp_int(cleaned["break_seconds"], 5, 600, 20)
        cleaned["distance_text"] = str(cleaned["distance_text"] or defaults["distance_text"]).strip()
        cleaned["enable_sound"] = _coerce_bool(cleaned["enable_sound"], defaults["enable_sound"])
        cleaned["enable_notifications"] = _coerce_bool(
            cleaned["enable_notifications"], defaults["enable_notifications"]
        )
        cleaned["enable_popup"] = _coerce_bool(cleaned["enable_popup"], defaults["enable_popup"])
        cleaned["enable_fullscreen"] = _coerce_bool(cleaned["enable_fullscreen"], defaults["enable_fullscreen"])
        cleaned["always_on_top"] = _coerce_bool(cleaned["always_on_top"], defaults["always_on_top"])
        cleaned["start_paused"] = _coerce_bool(cleaned["start_paused"], defaults["start_paused"])
        cleaned["start_on_boot"] = _coerce_bool(cleaned["start_on_boot"], defaults["start_on_boot"])
        cleaned["auto_pause_idle"] = _coerce_bool(cleaned["auto_pause_idle"], defaults["auto_pause_idle"])
        cleaned["auto_resume_idle"] = _coerce_bool(cleaned["auto_resume_idle"], defaults["auto_resume_idle"])
        cleaned["defer_in_fullscreen"] = _coerce_bool(cleaned["defer_in_fullscreen"], defaults["defer_in_fullscreen"])
        cleaned["theme"] = cleaned["theme"] if cleaned["theme"] in {"system", "light", "dark"} else "system"
        cleaned["language"] = cleaned["language"] if cleaned["language"] in {"zh_CN", "en"} else "zh_CN"
        cleaned["snooze_minutes"] = _clamp_int(
            cleaned["snooze_minutes"],
            SNOOZE_MINUTES_MIN,
            SNOOZE_MINUTES_MAX,
            SNOOZE_MINUTES_MIN,
        )
        cleaned["idle_minutes"] = _clamp_int(
            cleaned["idle_minutes"],
            IDLE_MINUTES_MIN,
            IDLE_MINUTES_MAX,
            defaults["idle_minutes"],
        )

        # Avoid a silent reminder when the user accidentally disables all visual modes.
        if not (cleaned["enable_notifications"] or cleaned["enable_popup"] or cleaned["enable_fullscreen"]):
            cleaned["enable_popup"] = True

        return cls(**cleaned)


def _clamp_int(value: Any, low: int, high: int, fallback: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return min(max(number, low), high)


def _coerce_bool(value: Any, fallback: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    return fallback


def load_settings() -> Settings:
    path = config_file()
    if not path.exists():
        return Settings()
    data = load_json_object(path)
    if data is None:
        return Settings()
    return Settings.from_dict(data)


def save_settings(settings: Settings) -> None:
    _write_json_atomic(config_file(), asdict(settings))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    atomic_write_json(path, data)
