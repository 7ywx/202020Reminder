from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from .config import app_data_dir
from .storage import atomic_write_json, backup_file_once, load_json_object

STATS_SCHEMA_VERSION = 2
STATS_RETENTION_DAYS = 365


class BreakOutcome(str, Enum):
    COMPLETED = "completed"
    SKIPPED = "skipped"
    SNOOZED = "snoozed"


@dataclass(slots=True)
class HourlyStats:
    focus_seconds: int = 0
    completed_breaks: int = 0
    skipped_breaks: int = 0
    snoozed_breaks: int = 0
    rest_seconds: int = 0

    @classmethod
    def from_dict(cls, data: object) -> "HourlyStats":
        if not isinstance(data, dict):
            return cls()
        return cls(
            focus_seconds=_clamp_int(data.get("focus_seconds"), 0, 3600, 0),
            completed_breaks=_clamp_int(data.get("completed_breaks"), 0, 10000, 0),
            skipped_breaks=_clamp_int(data.get("skipped_breaks"), 0, 10000, 0),
            snoozed_breaks=_clamp_int(data.get("snoozed_breaks"), 0, 10000, 0),
            rest_seconds=_clamp_int(data.get("rest_seconds"), 0, 3600, 0),
        )

    def to_dict(self) -> dict[str, int]:
        return {
            "focus_seconds": self.focus_seconds,
            "completed_breaks": self.completed_breaks,
            "skipped_breaks": self.skipped_breaks,
            "snoozed_breaks": self.snoozed_breaks,
            "rest_seconds": self.rest_seconds,
        }


def _empty_hours() -> list[HourlyStats]:
    return [HourlyStats() for _ in range(24)]


@dataclass(slots=True)
class DailyStats:
    day: date
    hours: list[HourlyStats] = field(default_factory=_empty_hours)
    longest_focus_seconds: int = 0

    @classmethod
    def empty(cls, day: date) -> "DailyStats":
        return cls(day=day)

    @classmethod
    def from_dict(cls, day: date, data: object) -> "DailyStats":
        if not isinstance(data, dict):
            return cls.empty(day)
        raw_hours = data.get("hours")
        parsed_hours = [HourlyStats.from_dict(item) for item in raw_hours] if isinstance(raw_hours, list) else []
        parsed_hours = (parsed_hours + _empty_hours())[:24]
        return cls(
            day=day,
            hours=parsed_hours,
            longest_focus_seconds=_clamp_int(data.get("longest_focus_seconds"), 0, 7 * 24 * 3600, 0),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "hours": [hour.to_dict() for hour in self.hours],
            "longest_focus_seconds": self.longest_focus_seconds,
        }

    @property
    def total_focus_seconds(self) -> int:
        return sum(hour.focus_seconds for hour in self.hours)

    @property
    def completed_breaks(self) -> int:
        return sum(hour.completed_breaks for hour in self.hours)

    @property
    def skipped_breaks(self) -> int:
        return sum(hour.skipped_breaks for hour in self.hours)

    @property
    def snoozed_breaks(self) -> int:
        return sum(hour.snoozed_breaks for hour in self.hours)

    @property
    def total_rest_seconds(self) -> int:
        return sum(hour.rest_seconds for hour in self.hours)

    @property
    def reminder_opportunities(self) -> int:
        return self.completed_breaks + self.skipped_breaks

    @property
    def completion_rate(self) -> float:
        if self.reminder_opportunities == 0:
            return 0.0
        return self.completed_breaks / self.reminder_opportunities

    @property
    def completed_per_two_hours(self) -> float:
        if self.total_focus_seconds == 0:
            return 0.0
        return self.completed_breaks * 7200 / self.total_focus_seconds

    @property
    def has_data(self) -> bool:
        return bool(
            self.total_focus_seconds
            or self.completed_breaks
            or self.skipped_breaks
            or self.snoozed_breaks
            or self.total_rest_seconds
        )


@dataclass(slots=True, frozen=True)
class PeriodStats:
    start: date
    end: date
    days: tuple[DailyStats, ...]

    @property
    def total_focus_seconds(self) -> int:
        return sum(day.total_focus_seconds for day in self.days)

    @property
    def completed_breaks(self) -> int:
        return sum(day.completed_breaks for day in self.days)

    @property
    def skipped_breaks(self) -> int:
        return sum(day.skipped_breaks for day in self.days)

    @property
    def snoozed_breaks(self) -> int:
        return sum(day.snoozed_breaks for day in self.days)

    @property
    def total_rest_seconds(self) -> int:
        return sum(day.total_rest_seconds for day in self.days)

    @property
    def longest_focus_seconds(self) -> int:
        return max((day.longest_focus_seconds for day in self.days), default=0)

    @property
    def reminder_opportunities(self) -> int:
        return self.completed_breaks + self.skipped_breaks

    @property
    def completion_rate(self) -> float:
        if self.reminder_opportunities == 0:
            return 0.0
        return self.completed_breaks / self.reminder_opportunities

    @property
    def completed_per_two_hours(self) -> float:
        if self.total_focus_seconds == 0:
            return 0.0
        return self.completed_breaks * 7200 / self.total_focus_seconds

    @property
    def has_data(self) -> bool:
        return any(day.has_data for day in self.days)


class StatsRepository:
    """Local, privacy-friendly historical usage statistics."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self.path = path or app_data_dir() / "stats.json"
        self._now_provider = now_provider or datetime.now
        self._days: dict[date, DailyStats] = {}
        self._dirty = False
        self._load()
        self.prune()

    def _load(self) -> None:
        if not self.path.exists():
            return
        payload = load_json_object(self.path)
        if payload is None:
            return
        migrated_payload = _migrate_payload(payload)
        if migrated_payload is None:
            # The former schema held one aggregate day without hourly timestamps.
            # Product policy is to start the new history cleanly instead of inventing data.
            backup_file_once(self.path, label="schema")
            self._dirty = True
            return
        self._dirty = migrated_payload is not payload
        raw_days = migrated_payload.get("days")
        if not isinstance(raw_days, dict):
            return
        for raw_day, raw_stats in raw_days.items():
            try:
                parsed_day = date.fromisoformat(str(raw_day))
            except ValueError:
                continue
            self._days[parsed_day] = DailyStats.from_dict(parsed_day, raw_stats)

    def _get_or_create(self, day: date) -> DailyStats:
        stats = self._days.get(day)
        if stats is None:
            stats = DailyStats.empty(day)
            self._days[day] = stats
        return stats

    def record_focus_interval(self, start: datetime, end: datetime) -> int:
        """Record an active timer interval and split it across local hour/day boundaries."""
        if end <= start:
            return 0
        cursor = start
        recorded = 0
        while cursor < end:
            next_hour = datetime.combine(cursor.date(), time(cursor.hour)) + timedelta(hours=1)
            if cursor.tzinfo is not None:
                next_hour = next_hour.replace(tzinfo=cursor.tzinfo)
            segment_end = min(end, next_hour)
            seconds = max(0, int(round((segment_end - cursor).total_seconds())))
            if seconds:
                bucket = self._get_or_create(cursor.date()).hours[cursor.hour]
                added = min(seconds, max(0, 3600 - bucket.focus_seconds))
                bucket.focus_seconds += added
                recorded += added
                self._dirty = self._dirty or added > 0
            cursor = segment_end
        return recorded

    def record_outcome(
        self,
        outcome: BreakOutcome,
        *,
        at: datetime | None = None,
        rest_seconds: int = 0,
        continuous_focus_seconds: int = 0,
    ) -> None:
        timestamp = at or self._now_provider()
        daily = self._get_or_create(timestamp.date())
        bucket = daily.hours[timestamp.hour]
        if outcome is BreakOutcome.COMPLETED:
            bucket.completed_breaks += 1
            bucket.rest_seconds += max(0, int(rest_seconds))
        elif outcome is BreakOutcome.SKIPPED:
            bucket.skipped_breaks += 1
        elif outcome is BreakOutcome.SNOOZED:
            bucket.snoozed_breaks += 1
        if outcome in (BreakOutcome.COMPLETED, BreakOutcome.SKIPPED):
            daily.longest_focus_seconds = max(daily.longest_focus_seconds, max(0, int(continuous_focus_seconds)))
        self._dirty = True

    def day(self, selected_day: date) -> DailyStats:
        return self._days.get(selected_day, DailyStats.empty(selected_day))

    def period(self, start: date, end: date) -> PeriodStats:
        if end < start:
            start, end = end, start
        span = (end - start).days
        days = tuple(self.day(start + timedelta(days=offset)) for offset in range(span + 1))
        return PeriodStats(start=start, end=end, days=days)

    def week(self, selected_day: date) -> PeriodStats:
        monday = selected_day - timedelta(days=selected_day.weekday())
        return self.period(monday, monday + timedelta(days=6))

    def prune(self, reference_day: date | None = None) -> None:
        today = reference_day or self._now_provider().date()
        cutoff = today - timedelta(days=STATS_RETENTION_DAYS - 1)
        expired = [day for day in self._days if day < cutoff]
        for day in expired:
            del self._days[day]
        self._dirty = self._dirty or bool(expired)

    def flush(self, *, force: bool = False) -> None:
        self.prune()
        if not self._dirty and not force:
            return
        payload = {
            "schema_version": STATS_SCHEMA_VERSION,
            "days": {day.isoformat(): stats.to_dict() for day, stats in sorted(self._days.items())},
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.path, payload)
        self._dirty = False


def _clamp_int(value: Any, low: int, high: int, fallback: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return min(max(number, low), high)


def _migrate_payload(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Upgrade known schemas in memory; return None for unsafe/unknown shapes."""

    version = payload.get("schema_version")
    if version == STATS_SCHEMA_VERSION:
        return payload
    if version == 1 and isinstance(payload.get("days"), dict):
        return {
            "schema_version": STATS_SCHEMA_VERSION,
            "days": payload["days"],
        }
    return None
