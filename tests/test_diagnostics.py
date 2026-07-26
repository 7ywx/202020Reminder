from __future__ import annotations

import json
from datetime import datetime
from types import SimpleNamespace

from twenty_twenty_twenty_reminder.config import Settings
from twenty_twenty_twenty_reminder.diagnostics import build_diagnostics, export_diagnostics
from twenty_twenty_twenty_reminder.flow import FlowState
from twenty_twenty_twenty_reminder.stats import BreakOutcome, StatsRepository


def _controller_stub(repository: StatsRepository) -> SimpleNamespace:
    return SimpleNamespace(
        settings=Settings(distance_text="a private custom phrase"),
        stats_repository=repository,
        flow_state=FlowState.FOCUSING,
        work_remaining=900,
        break_remaining=20,
        _auto_pause_reason=None,
        _scheduled_pause_minutes=None,
        _foreground_fullscreen=False,
        _break_deferred_for_fullscreen=False,
    )


def test_diagnostics_are_explicit_and_do_not_export_custom_distance(tmp_path) -> None:
    repository = StatsRepository(tmp_path / "stats.json")
    repository.record_outcome(BreakOutcome.COMPLETED, at=datetime.now(), rest_seconds=20)
    controller = _controller_stub(repository)

    payload = build_diagnostics(controller)

    assert payload["flow"]["state"] == "FOCUSING"
    assert payload["settings"]["distance_text"] == "<custom>"
    assert "a private custom phrase" not in json.dumps(payload)


def test_diagnostics_export_is_readable_json(tmp_path) -> None:
    repository = StatsRepository(tmp_path / "stats.json")
    destination = tmp_path / "diagnostics.json"

    export_diagnostics(_controller_stub(repository), destination)

    assert json.loads(destination.read_text(encoding="utf-8"))["application"]["version"]
