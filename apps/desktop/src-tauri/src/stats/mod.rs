use std::collections::BTreeMap;

use chrono::{DateTime, Duration, Local, NaiveDate, Timelike};
use serde::{Deserialize, Serialize};

use crate::{error::AppError, storage::atomic_write};

pub const STATS_SCHEMA_VERSION: u32 = 2;
pub const STATS_RETENTION_DAYS: i64 = 365;

/// 与 Python 版本保持一致的休息结果，避免历史页面将“稍后提醒”误记为跳过。
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum BreakOutcome {
    Completed,
    Skipped,
    Snoozed,
}

#[derive(Clone, Debug, Default, Deserialize, Serialize)]
pub struct HourlyStats {
    pub focus_seconds: i64,
    pub completed_breaks: i64,
    pub skipped_breaks: i64,
    pub snoozed_breaks: i64,
    pub rest_seconds: i64,
}

impl HourlyStats {
    fn normalized(mut self) -> Self {
        self.focus_seconds = self.focus_seconds.clamp(0, 3_600);
        self.completed_breaks = self.completed_breaks.clamp(0, 10_000);
        self.skipped_breaks = self.skipped_breaks.clamp(0, 10_000);
        self.snoozed_breaks = self.snoozed_breaks.clamp(0, 10_000);
        self.rest_seconds = self.rest_seconds.clamp(0, 3_600);
        self
    }
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct DailyStats {
    pub hours: Vec<HourlyStats>,
    pub longest_focus_seconds: i64,
}

impl Default for DailyStats {
    fn default() -> Self {
        Self {
            hours: (0..24).map(|_| HourlyStats::default()).collect(),
            longest_focus_seconds: 0,
        }
    }
}

impl DailyStats {
    fn normalized(mut self) -> Self {
        self.hours = self
            .hours
            .into_iter()
            .map(HourlyStats::normalized)
            .chain((0..24).map(|_| HourlyStats::default()))
            .take(24)
            .collect();
        self.longest_focus_seconds = self.longest_focus_seconds.clamp(0, 7 * 24 * 3_600);
        self
    }

    pub fn total_focus_seconds(&self) -> i64 {
        self.hours.iter().map(|hour| hour.focus_seconds).sum()
    }

    pub fn completed_breaks(&self) -> i64 {
        self.hours.iter().map(|hour| hour.completed_breaks).sum()
    }

    pub fn skipped_breaks(&self) -> i64 {
        self.hours.iter().map(|hour| hour.skipped_breaks).sum()
    }

    pub fn snoozed_breaks(&self) -> i64 {
        self.hours.iter().map(|hour| hour.snoozed_breaks).sum()
    }

    pub fn total_rest_seconds(&self) -> i64 {
        self.hours.iter().map(|hour| hour.rest_seconds).sum()
    }
}

#[derive(Clone, Debug, Default, Deserialize, Serialize)]
struct StatsFile {
    schema_version: u32,
    days: BTreeMap<String, DailyStats>,
}

/// 前端仪表板只需要聚合数据；小时明细仍保留在磁盘内，以保持旧版本可视化能力。
#[derive(Clone, Debug, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PeriodSummary {
    pub total_focus_seconds: i64,
    pub completed_breaks: i64,
    pub skipped_breaks: i64,
    pub snoozed_breaks: i64,
    pub total_rest_seconds: i64,
    pub longest_focus_seconds: i64,
    pub completion_rate: f64,
    pub completed_per_two_hours: f64,
}

/// 为统计页提供有限范围的日维度数据。这里复制汇总值而不暴露存储路径或可变内部结构，前端可
/// 绘制趋势，但仍无法直接改写历史记录。
#[derive(Clone, Debug, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DailySummary {
    pub date: String,
    pub total_focus_seconds: i64,
    pub completed_breaks: i64,
    pub skipped_breaks: i64,
    pub snoozed_breaks: i64,
    pub total_rest_seconds: i64,
    pub longest_focus_seconds: i64,
}

#[derive(Clone, Debug, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct StatsRange {
    pub summary: PeriodSummary,
    pub days: Vec<DailySummary>,
}

/// 本地、无网络的统计仓储。数据形状严格兼容 Python `stats.json` schema 2。
pub struct StatsRepository {
    path: std::path::PathBuf,
    days: BTreeMap<NaiveDate, DailyStats>,
    dirty: bool,
}

impl StatsRepository {
    pub fn load(path: impl Into<std::path::PathBuf>) -> Result<Self, AppError> {
        let path = path.into();
        if !path.exists() {
            return Ok(Self {
                path,
                days: BTreeMap::new(),
                dirty: false,
            });
        }
        let content = std::fs::read_to_string(&path)?;
        let payload: StatsFile = serde_json::from_str(&content)
            .map_err(|error| AppError::Storage(format!("统计文件无法解析：{error}")))?;
        if payload.schema_version != 1 && payload.schema_version != STATS_SCHEMA_VERSION {
            return Err(AppError::Storage(format!(
                "统计文件版本 {} 无法安全迁移",
                payload.schema_version
            )));
        }
        let mut days = BTreeMap::new();
        for (raw_day, stats) in payload.days {
            // 与旧版相同：单个坏日期不阻断其余历史；但不会把它伪造成当天数据。
            if let Ok(day) = NaiveDate::parse_from_str(&raw_day, "%Y-%m-%d") {
                days.insert(day, stats.normalized());
            }
        }
        Ok(Self {
            path,
            days,
            dirty: payload.schema_version != STATS_SCHEMA_VERSION,
        })
    }

    pub fn record_focus_interval(&mut self, start: DateTime<Local>, end: DateTime<Local>) -> i64 {
        if end <= start {
            return 0;
        }
        let mut cursor = start;
        let mut recorded = 0;
        while cursor < end {
            // 从真实时间向下一个本地整点切分，覆盖跨日和夏令时的小时边界。
            let next_hour = cursor
                + Duration::seconds(
                    (3_600 - cursor.minute() as i64 * 60 - cursor.second() as i64).max(1),
                );
            let segment_end = if end < next_hour { end } else { next_hour };
            let seconds = (segment_end - cursor).num_seconds().max(0);
            if seconds > 0 {
                let daily = self.days.entry(cursor.date_naive()).or_default();
                let hour = &mut daily.hours[cursor.hour() as usize];
                let added = seconds.min((3_600 - hour.focus_seconds).max(0));
                hour.focus_seconds += added;
                recorded += added;
                self.dirty |= added > 0;
            }
            cursor = segment_end;
        }
        recorded
    }

    pub fn record_outcome(
        &mut self,
        outcome: BreakOutcome,
        at: DateTime<Local>,
        rest_seconds: i64,
        continuous_focus_seconds: i64,
    ) {
        let daily = self.days.entry(at.date_naive()).or_default();
        let bucket = &mut daily.hours[at.hour() as usize];
        match outcome {
            BreakOutcome::Completed => {
                bucket.completed_breaks = (bucket.completed_breaks + 1).min(10_000);
                bucket.rest_seconds = (bucket.rest_seconds + rest_seconds.max(0)).min(3_600);
            }
            BreakOutcome::Skipped => {
                bucket.skipped_breaks = (bucket.skipped_breaks + 1).min(10_000)
            }
            BreakOutcome::Snoozed => {
                bucket.snoozed_breaks = (bucket.snoozed_breaks + 1).min(10_000)
            }
        }
        if matches!(outcome, BreakOutcome::Completed | BreakOutcome::Skipped) {
            daily.longest_focus_seconds = daily
                .longest_focus_seconds
                .max(continuous_focus_seconds.clamp(0, 7 * 24 * 3_600));
        }
        self.dirty = true;
    }

    pub fn summary(&self, start: NaiveDate, end: NaiveDate) -> PeriodSummary {
        let (start, end) = if start <= end {
            (start, end)
        } else {
            (end, start)
        };
        let mut result = PeriodSummary::default();
        for (_, daily) in self.days.range(start..=end) {
            result.total_focus_seconds += daily.total_focus_seconds();
            result.completed_breaks += daily.completed_breaks();
            result.skipped_breaks += daily.skipped_breaks();
            result.snoozed_breaks += daily.snoozed_breaks();
            result.total_rest_seconds += daily.total_rest_seconds();
            result.longest_focus_seconds = result
                .longest_focus_seconds
                .max(daily.longest_focus_seconds);
        }
        let opportunities = result.completed_breaks + result.skipped_breaks;
        if opportunities > 0 {
            result.completion_rate = result.completed_breaks as f64 / opportunities as f64;
        }
        if result.total_focus_seconds > 0 {
            result.completed_per_two_hours =
                result.completed_breaks as f64 * 7_200.0 / result.total_focus_seconds as f64;
        }
        result
    }

    /// 连续补齐所选日期，即便某日尚无记录也返回零值。这样趋势图的横轴始终表达真实日期，
    /// 不会把两个有记录的周二错误地画成相邻日期。
    pub fn range(&self, start: NaiveDate, end: NaiveDate) -> StatsRange {
        let (start, end) = if start <= end {
            (start, end)
        } else {
            (end, start)
        };
        let mut days = Vec::new();
        let mut day = start;
        while day <= end {
            let daily = self.days.get(&day).cloned().unwrap_or_default();
            days.push(DailySummary {
                date: day.format("%F").to_string(),
                total_focus_seconds: daily.total_focus_seconds(),
                completed_breaks: daily.completed_breaks(),
                skipped_breaks: daily.skipped_breaks(),
                snoozed_breaks: daily.snoozed_breaks(),
                total_rest_seconds: daily.total_rest_seconds(),
                longest_focus_seconds: daily.longest_focus_seconds,
            });
            day += Duration::days(1);
        }
        StatsRange {
            summary: self.summary(start, end),
            days,
        }
    }

    pub fn prune(&mut self, today: NaiveDate) {
        let cutoff = today - Duration::days(STATS_RETENTION_DAYS - 1);
        let before = self.days.len();
        self.days.retain(|day, _| *day >= cutoff);
        self.dirty |= self.days.len() != before;
    }

    pub fn flush(&mut self, today: NaiveDate, force: bool) -> Result<(), AppError> {
        self.prune(today);
        if !self.dirty && !force {
            return Ok(());
        }
        let payload = StatsFile {
            schema_version: STATS_SCHEMA_VERSION,
            days: self
                .days
                .iter()
                .map(|(day, stats)| (day.format("%F").to_string(), stats.clone()))
                .collect(),
        };
        let bytes = serde_json::to_vec_pretty(&payload)
            .map_err(|error| AppError::Storage(error.to_string()))?;
        atomic_write(&self.path, &bytes)?;
        self.dirty = false;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use chrono::{Duration, Local, TimeZone};

    use super::{BreakOutcome, StatsRepository, STATS_SCHEMA_VERSION};

    #[test]
    fn focus_interval_is_split_at_hour_boundaries() {
        let directory = tempfile::tempdir().unwrap();
        let mut stats = StatsRepository::load(directory.path().join("stats.json")).unwrap();
        let start = Local.with_ymd_and_hms(2026, 8, 1, 9, 59, 30).unwrap();
        let end = Local.with_ymd_and_hms(2026, 8, 1, 10, 1, 30).unwrap();

        assert_eq!(stats.record_focus_interval(start, end), 120);
        let summary = stats.summary(start.date_naive(), end.date_naive());
        assert_eq!(summary.total_focus_seconds, 120);
    }

    #[test]
    fn outcomes_keep_completed_skipped_and_snoozed_distinct() {
        let directory = tempfile::tempdir().unwrap();
        let mut stats = StatsRepository::load(directory.path().join("stats.json")).unwrap();
        let at = Local.with_ymd_and_hms(2026, 8, 1, 9, 0, 0).unwrap();
        stats.record_outcome(BreakOutcome::Completed, at, 20, 1_200);
        stats.record_outcome(BreakOutcome::Skipped, at, 0, 1_000);
        stats.record_outcome(BreakOutcome::Snoozed, at, 0, 0);

        let summary = stats.summary(at.date_naive(), at.date_naive());
        assert_eq!(summary.completed_breaks, 1);
        assert_eq!(summary.skipped_breaks, 1);
        assert_eq!(summary.snoozed_breaks, 1);
        assert_eq!(summary.total_rest_seconds, 20);
        assert_eq!(summary.completion_rate, 0.5);
    }

    #[test]
    fn legacy_schema_one_is_upgraded_when_flushed() {
        let directory = tempfile::tempdir().unwrap();
        let file = directory.path().join("stats.json");
        std::fs::write(&file, r#"{"schema_version":1,"days":{}}"#).unwrap();
        let mut stats = StatsRepository::load(&file).unwrap();
        stats.flush(Local::now().date_naive(), false).unwrap();
        let value: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(file).unwrap()).unwrap();
        assert_eq!(value["schema_version"], STATS_SCHEMA_VERSION);
    }

    #[test]
    fn range_preserves_missing_days_for_weekly_trends() {
        let directory = tempfile::tempdir().unwrap();
        let mut stats = StatsRepository::load(directory.path().join("stats.json")).unwrap();
        let monday = Local.with_ymd_and_hms(2026, 7, 27, 9, 0, 0).unwrap();
        stats.record_outcome(BreakOutcome::Completed, monday, 20, 1_200);

        let range = stats.range(monday.date_naive(), monday.date_naive() + Duration::days(6));
        assert_eq!(range.days.len(), 7);
        assert_eq!(range.days[0].completed_breaks, 1);
        assert_eq!(range.days[1].date, "2026-07-28");
        assert_eq!(range.days[1].completed_breaks, 0);
    }
}
