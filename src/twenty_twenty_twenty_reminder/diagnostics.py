from __future__ import annotations

import platform
import sys
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import qVersion

from .constants import APP_VERSION
from .storage import atomic_write_json

if TYPE_CHECKING:
    from .app import EyeBreakController


def build_diagnostics(controller: EyeBreakController) -> dict[str, Any]:
    """Build an explicit, local-only support snapshot without file paths or app names."""

    today = controller.stats_repository.day(date.today())
    settings = asdict(controller.settings)
    settings["distance_text"] = "<custom>" if settings["distance_text"] else "<empty>"
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "application": {
            "version": APP_VERSION,
            "frozen": bool(getattr(sys, "frozen", False)),
        },
        "runtime": {
            "python": platform.python_version(),
            "pyside": pyside_version,
            "qt": qVersion(),
            "windows": platform.platform(),
        },
        "flow": {
            "state": controller.flow_state.name,
            "work_remaining_seconds": controller.work_remaining,
            "break_remaining_seconds": controller.break_remaining,
            "auto_pause_reason": controller._auto_pause_reason,
            "scheduled_pause_minutes": controller._scheduled_pause_minutes,
            "foreground_fullscreen": controller._foreground_fullscreen,
            "break_deferred_for_fullscreen": controller._break_deferred_for_fullscreen,
        },
        "settings": settings,
        "today": {
            "focus_seconds": today.total_focus_seconds,
            "completed_breaks": today.completed_breaks,
            "skipped_breaks": today.skipped_breaks,
            "snoozed_breaks": today.snoozed_breaks,
            "rest_seconds": today.total_rest_seconds,
            "longest_focus_seconds": today.longest_focus_seconds,
        },
        "storage": {
            "settings_exists": controller.settings is not None,
            "stats_exists": controller.stats_repository.path.exists(),
        },
    }


def export_diagnostics(controller: EyeBreakController, path: Path) -> None:
    atomic_write_json(path, build_diagnostics(controller))
