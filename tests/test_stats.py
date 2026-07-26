from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from twenty_twenty_twenty_reminder.stats import BreakOutcome, STATS_SCHEMA_VERSION, StatsRepository


def test_focus_interval_splits_hour_and_midnight(tmp_path) -> None:
    repository = StatsRepository(tmp_path / "stats.json")

    recorded = repository.record_focus_interval(
        datetime(2026, 7, 13, 23, 59, 30),
        datetime(2026, 7, 14, 0, 0, 30),
    )

    assert recorded == 60
    assert repository.day(date(2026, 7, 13)).hours[23].focus_seconds == 30
    assert repository.day(date(2026, 7, 14)).hours[0].focus_seconds == 30


def test_outcomes_use_correct_hour_and_snooze_is_not_in_completion_rate(tmp_path) -> None:
    repository = StatsRepository(tmp_path / "stats.json")
    moment = datetime(2026, 7, 14, 10, 30)

    for _ in range(8):
        repository.record_outcome(BreakOutcome.COMPLETED, at=moment, rest_seconds=20, continuous_focus_seconds=1200)
    for _ in range(2):
        repository.record_outcome(BreakOutcome.SKIPPED, at=moment, continuous_focus_seconds=1800)
    for _ in range(4):
        repository.record_outcome(BreakOutcome.SNOOZED, at=moment)

    stats = repository.day(moment.date())
    assert stats.hours[10].completed_breaks == 8
    assert stats.hours[10].skipped_breaks == 2
    assert stats.hours[10].snoozed_breaks == 4
    assert stats.completion_rate == 0.8
    assert stats.total_rest_seconds == 160
    assert stats.longest_focus_seconds == 1800


def test_snooze_does_not_settle_longest_focus_until_result(tmp_path) -> None:
    repository = StatsRepository(tmp_path / "stats.json")
    moment = datetime(2026, 7, 14, 12, 0)

    repository.record_outcome(BreakOutcome.SNOOZED, at=moment, continuous_focus_seconds=1200)
    assert repository.day(moment.date()).longest_focus_seconds == 0

    repository.record_outcome(BreakOutcome.COMPLETED, at=moment, continuous_focus_seconds=1500)
    assert repository.day(moment.date()).longest_focus_seconds == 1500


def test_week_is_monday_to_sunday_and_zero_fills_missing_days(tmp_path) -> None:
    repository = StatsRepository(tmp_path / "stats.json")
    repository.record_outcome(BreakOutcome.COMPLETED, at=datetime(2026, 7, 15, 9, 0))
    repository.record_outcome(BreakOutcome.SKIPPED, at=datetime(2026, 7, 19, 18, 0))

    period = repository.week(date(2026, 7, 16))

    assert period.start == date(2026, 7, 13)
    assert period.end == date(2026, 7, 19)
    assert len(period.days) == 7
    assert period.completed_breaks == 1
    assert period.skipped_breaks == 1
    assert period.days[0].has_data is False


def test_repository_prunes_to_365_days_and_round_trips(tmp_path) -> None:
    now = datetime(2026, 7, 14, 12, 0)
    path = tmp_path / "stats.json"
    repository = StatsRepository(path, now_provider=lambda: now)
    repository.record_outcome(BreakOutcome.COMPLETED, at=now - timedelta(days=364))
    repository.record_outcome(BreakOutcome.COMPLETED, at=now - timedelta(days=365))
    repository.flush()

    reloaded = StatsRepository(path, now_provider=lambda: now)

    assert reloaded.day((now - timedelta(days=364)).date()).completed_breaks == 1
    assert reloaded.day((now - timedelta(days=365)).date()).has_data is False
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == STATS_SCHEMA_VERSION
    assert list(tmp_path.iterdir()) == [path]


def test_legacy_schema_is_reset_instead_of_fabricating_hourly_data(tmp_path) -> None:
    path = tmp_path / "stats.json"
    path.write_text(
        json.dumps({"day": "2026-07-14", "completed_breaks": 5, "skipped_breaks": 1}),
        encoding="utf-8",
    )

    repository = StatsRepository(path, now_provider=lambda: datetime(2026, 7, 14, 12, 0))
    assert repository.day(date(2026, 7, 14)).has_data is False

    repository.flush()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload == {"schema_version": STATS_SCHEMA_VERSION, "days": {}}
    backups = list(tmp_path.glob("stats.json.schema-*.bak"))
    assert len(backups) == 1


def test_schema_one_history_is_migrated_without_losing_days(tmp_path) -> None:
    path = tmp_path / "stats.json"
    moment = datetime(2026, 7, 14, 10, 0)
    original = StatsRepository(path, now_provider=lambda: moment)
    original.record_outcome(BreakOutcome.COMPLETED, at=moment, rest_seconds=20)
    original.flush()
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["schema_version"] = 1
    path.write_text(json.dumps(payload), encoding="utf-8")

    migrated = StatsRepository(path, now_provider=lambda: moment)
    assert migrated.day(moment.date()).completed_breaks == 1
    migrated.flush()

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["schema_version"] == STATS_SCHEMA_VERSION
    assert saved["days"] == payload["days"]


def test_corrupt_json_falls_back_to_empty_history(tmp_path) -> None:
    path = tmp_path / "stats.json"
    path.write_text("{not-json", encoding="utf-8")

    repository = StatsRepository(path)

    assert repository.day(date.today()).has_data is False
