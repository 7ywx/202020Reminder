use chrono::{DateTime, Duration, Utc};
use serde::{Deserialize, Serialize};

use crate::error::AppError;

/// 计时器只有这一组互斥状态，避免多个布尔值组合出无法推断的业务状态。
#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub enum TimerPhase {
    Idle,
    Focusing,
    Paused,
    WaitingBreakConfirmation,
    Resting,
}

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub enum PauseReason {
    Manual,
    Timed,
    Idle,
    Locked,
    Sleep,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct TimerSnapshot {
    pub current_state: TimerPhase,
    pub current_phase: TimerPhase,
    pub started_at: Option<DateTime<Utc>>,
    pub target_end_at: Option<DateTime<Utc>>,
    pub paused_at: Option<DateTime<Utc>>,
    pub accumulated_paused_duration_seconds: i64,
    pub current_cycle: u32,
    pub next_reminder_at: Option<DateTime<Utc>>,
    pub last_notification_at: Option<DateTime<Utc>>,
    pub last_notification_id: Option<String>,
    pub pause_reason: Option<PauseReason>,
    pub remaining_seconds: i64,
    pub last_focus_seconds: i64,
}

/// Rust 是唯一的计时真值来源。目标时间使用 UTC，Vue 只可据此渲染，不可自行递减状态。
#[derive(Clone, Debug)]
pub struct TimerEngine {
    phase: TimerPhase,
    started_at: Option<DateTime<Utc>>,
    target_end_at: Option<DateTime<Utc>>,
    paused_at: Option<DateTime<Utc>>,
    accumulated_paused_duration: Duration,
    paused_remaining_seconds: i64,
    current_cycle: u32,
    next_reminder_at: Option<DateTime<Utc>>,
    last_notification_at: Option<DateTime<Utc>>,
    last_notification_id: Option<String>,
    pause_reason: Option<PauseReason>,
    work_seconds: i64,
    break_seconds: i64,
    /// 连续专注跨越手动暂停仍应累计；它只用于统计，不参与倒计时真值。
    focus_accumulated_seconds: i64,
    /// 进入休息确认后冻结的最近一轮连续专注时长，供“完成/跳过”统计读取。
    last_focus_seconds: i64,
}

impl TimerEngine {
    pub fn new(work_seconds: i64, break_seconds: i64) -> Self {
        Self {
            phase: TimerPhase::Idle,
            started_at: None,
            target_end_at: None,
            paused_at: None,
            accumulated_paused_duration: Duration::zero(),
            paused_remaining_seconds: work_seconds.max(1),
            current_cycle: 0,
            next_reminder_at: None,
            last_notification_at: None,
            last_notification_id: None,
            pause_reason: None,
            work_seconds: work_seconds.max(1),
            break_seconds: break_seconds.max(1),
            focus_accumulated_seconds: 0,
            last_focus_seconds: 0,
        }
    }

    /// Python 版重启后按“启动时暂停”设置重新建立一轮，而不是续写上次未完成计时；
    /// 保留该规则可避免迁移后用户在不知情时继续消耗旧倒计时。
    pub fn for_startup(
        work_seconds: i64,
        break_seconds: i64,
        start_paused: bool,
        now: DateTime<Utc>,
    ) -> Self {
        let mut timer = Self::new(work_seconds, break_seconds);
        if !start_paused {
            timer.start_focus(now, timer.work_seconds, false);
        }
        timer
    }

    pub fn update_durations(&mut self, work_seconds: i64, break_seconds: i64) {
        self.work_seconds = work_seconds.max(1);
        self.break_seconds = break_seconds.max(1);
    }

    pub fn start_or_resume(&mut self, now: DateTime<Utc>) -> Result<(), AppError> {
        match self.phase {
            TimerPhase::Idle => self.start_focus(now, self.work_seconds, false),
            TimerPhase::Paused => self.start_focus(now, self.paused_remaining_seconds, true),
            TimerPhase::WaitingBreakConfirmation => self.begin_break(now)?,
            TimerPhase::Focusing | TimerPhase::Resting => return Err(invalid("开始或继续")),
        }
        Ok(())
    }

    pub fn pause(&mut self, now: DateTime<Utc>, reason: PauseReason) -> Result<(), AppError> {
        if self.phase != TimerPhase::Focusing {
            return Err(invalid("暂停"));
        }
        self.paused_remaining_seconds = self.remaining_seconds(now);
        self.accumulate_active_focus(now);
        self.phase = TimerPhase::Paused;
        self.paused_at = Some(now);
        self.target_end_at = None;
        self.next_reminder_at = None;
        self.pause_reason = Some(reason);
        Ok(())
    }

    pub fn reset(&mut self, now: DateTime<Utc>, start: bool) -> Result<(), AppError> {
        if matches!(
            self.phase,
            TimerPhase::WaitingBreakConfirmation | TimerPhase::Resting
        ) {
            return Err(invalid("重置"));
        }
        self.paused_remaining_seconds = self.work_seconds;
        self.current_cycle = 0;
        self.accumulated_paused_duration = Duration::zero();
        self.last_notification_at = None;
        self.last_notification_id = None;
        self.pause_reason = None;
        self.focus_accumulated_seconds = 0;
        self.last_focus_seconds = 0;
        if start {
            self.start_focus(now, self.work_seconds, false);
        } else {
            self.phase = TimerPhase::Paused;
            self.started_at = None;
            self.target_end_at = None;
            self.paused_at = Some(now);
        }
        Ok(())
    }

    pub fn request_break(&mut self, now: DateTime<Utc>) -> Result<(), AppError> {
        if !matches!(self.phase, TimerPhase::Focusing | TimerPhase::Paused) {
            return Err(invalid("立即休息"));
        }
        if self.phase == TimerPhase::Focusing {
            self.accumulate_active_focus(now);
        }
        self.last_focus_seconds = self.focus_accumulated_seconds;
        self.phase = TimerPhase::WaitingBreakConfirmation;
        self.target_end_at = None;
        self.next_reminder_at = None;
        self.paused_at = Some(now);
        Ok(())
    }

    pub fn begin_break(&mut self, now: DateTime<Utc>) -> Result<(), AppError> {
        if self.phase != TimerPhase::WaitingBreakConfirmation {
            return Err(invalid("开始休息"));
        }
        self.phase = TimerPhase::Resting;
        self.started_at = Some(now);
        self.target_end_at = Some(now + Duration::seconds(self.break_seconds));
        self.paused_at = None;
        Ok(())
    }

    pub fn skip_break(&mut self, now: DateTime<Utc>) -> Result<(), AppError> {
        if !matches!(
            self.phase,
            TimerPhase::WaitingBreakConfirmation | TimerPhase::Resting
        ) {
            return Err(invalid("跳过休息"));
        }
        self.current_cycle = self.current_cycle.saturating_add(1);
        self.start_focus(now, self.work_seconds, false);
        Ok(())
    }

    /// 用户主动结束休息时，不把它伪装成“跳过”。旧版会单独记录完成结果，并停在下一轮
    /// 专注开始前；保留这个过渡能让统计和用户预期保持一致。
    pub fn complete_break(&mut self, now: DateTime<Utc>) -> Result<(), AppError> {
        if self.phase != TimerPhase::Resting {
            return Err(invalid("结束休息"));
        }
        self.current_cycle = self.current_cycle.saturating_add(1);
        self.phase = TimerPhase::Paused;
        self.target_end_at = None;
        self.paused_at = Some(now);
        self.paused_remaining_seconds = self.work_seconds;
        self.pause_reason = Some(PauseReason::Timed);
        Ok(())
    }

    pub fn snooze(&mut self, now: DateTime<Utc>, minutes: i64) -> Result<(), AppError> {
        if !matches!(
            self.phase,
            TimerPhase::WaitingBreakConfirmation | TimerPhase::Resting
        ) {
            return Err(invalid("稍后提醒"));
        }
        self.start_focus(now, (minutes.clamp(1, 10)) * 60, false);
        Ok(())
    }

    /// 调度器只在阶段真正改变时返回 true，避免把每秒倒计时通过 IPC 广播给前端。
    /// 兼容基础计时测试的默认推进；系统集成层会使用带前台全屏上下文的版本。
    #[cfg(test)]
    pub fn advance(&mut self, now: DateTime<Utc>) -> bool {
        self.advance_with_activity(now, false, false)
    }

    /// 到期时可按旧版规则在其他应用全屏期间延后弹出提醒；一旦退出全屏，会立即进入
    /// 等待休息状态。目标时间不改写，所以不会因延后而重新开始一整轮专注。
    pub fn advance_with_activity(
        &mut self,
        now: DateTime<Utc>,
        defer_in_fullscreen: bool,
        foreground_fullscreen: bool,
    ) -> bool {
        if self.phase == TimerPhase::Focusing && self.remaining_seconds(now) == 0 {
            if defer_in_fullscreen && foreground_fullscreen {
                return false;
            }
            self.accumulate_active_focus(now);
            self.last_focus_seconds = self.focus_accumulated_seconds;
            self.phase = TimerPhase::WaitingBreakConfirmation;
            self.target_end_at = None;
            self.next_reminder_at = None;
            self.paused_at = Some(now);
            return true;
        }
        if self.phase == TimerPhase::Resting && self.remaining_seconds(now) == 0 {
            self.current_cycle = self.current_cycle.saturating_add(1);
            self.phase = TimerPhase::Paused;
            self.target_end_at = None;
            self.paused_at = Some(now);
            self.paused_remaining_seconds = self.work_seconds;
            return true;
        }
        false
    }

    pub fn mark_notification_sent(&mut self, id: String, now: DateTime<Utc>) -> bool {
        if self.last_notification_id.as_deref() == Some(id.as_str()) {
            return false;
        }
        self.last_notification_id = Some(id);
        self.last_notification_at = Some(now);
        true
    }

    /// 通知层只读必要的最小状态，避免暴露可变计时字段给系统集成模块。
    pub fn phase(&self) -> TimerPhase {
        self.phase
    }

    pub fn current_cycle(&self) -> u32 {
        self.current_cycle
    }

    pub fn last_notification_id(&self) -> Option<&str> {
        self.last_notification_id.as_deref()
    }

    pub fn pause_reason(&self) -> Option<PauseReason> {
        self.pause_reason
    }

    pub fn snapshot(&self, now: DateTime<Utc>) -> TimerSnapshot {
        TimerSnapshot {
            current_state: self.phase,
            current_phase: self.phase,
            started_at: self.started_at,
            target_end_at: self.target_end_at,
            paused_at: self.paused_at,
            accumulated_paused_duration_seconds: self.accumulated_paused_duration.num_seconds(),
            current_cycle: self.current_cycle,
            next_reminder_at: self.next_reminder_at,
            last_notification_at: self.last_notification_at,
            last_notification_id: self.last_notification_id.clone(),
            pause_reason: self.pause_reason,
            remaining_seconds: self.remaining_seconds(now),
            last_focus_seconds: self.last_focus_seconds,
        }
    }

    fn start_focus(&mut self, now: DateTime<Utc>, seconds: i64, continue_focus: bool) {
        if let Some(paused_at) = self.paused_at.take() {
            self.accumulated_paused_duration += now - paused_at;
        }
        if !continue_focus {
            self.focus_accumulated_seconds = 0;
            self.last_focus_seconds = 0;
        }
        self.phase = TimerPhase::Focusing;
        self.started_at = Some(now);
        self.target_end_at = Some(now + Duration::seconds(seconds.max(1)));
        self.next_reminder_at = self.target_end_at;
        self.pause_reason = None;
    }

    fn remaining_seconds(&self, now: DateTime<Utc>) -> i64 {
        match self.target_end_at {
            Some(target) => (target - now).num_seconds().max(0),
            None => self.paused_remaining_seconds.max(0),
        }
    }

    fn accumulate_active_focus(&mut self, now: DateTime<Utc>) {
        if let Some(started_at) = self.started_at {
            self.focus_accumulated_seconds = self
                .focus_accumulated_seconds
                .saturating_add((now - started_at).num_seconds().max(0));
        }
    }
}

fn invalid(action: &str) -> AppError {
    AppError::InvalidTransition(action.to_owned())
}

#[cfg(test)]
mod tests {
    use super::{PauseReason, TimerEngine, TimerPhase};
    use chrono::{Duration, TimeZone, Utc};

    fn now() -> chrono::DateTime<Utc> {
        Utc.with_ymd_and_hms(2026, 8, 1, 8, 0, 0).unwrap()
    }

    #[test]
    fn normal_start_pause_and_resume_preserve_remaining_time() {
        let mut timer = TimerEngine::new(1200, 20);
        timer.start_or_resume(now()).unwrap();
        timer
            .pause(now() + Duration::seconds(100), PauseReason::Manual)
            .unwrap();
        assert_eq!(timer.snapshot(now()).remaining_seconds, 1100);
        timer.start_or_resume(now() + Duration::hours(3)).unwrap();
        assert_eq!(
            timer.snapshot(now() + Duration::hours(3)).remaining_seconds,
            1100
        );
    }

    #[test]
    fn due_focus_waits_for_confirmation_and_break_completion_pauses() {
        let mut timer = TimerEngine::new(10, 5);
        timer.start_or_resume(now()).unwrap();
        assert!(timer.advance(now() + Duration::seconds(10)));
        assert_eq!(
            timer.snapshot(now()).current_phase,
            TimerPhase::WaitingBreakConfirmation
        );
        timer
            .start_or_resume(now() + Duration::seconds(10))
            .unwrap();
        assert!(timer.advance(now() + Duration::seconds(15)));
        assert_eq!(timer.snapshot(now()).current_phase, TimerPhase::Paused);
    }

    #[test]
    fn reset_skip_and_illegal_transition_are_explicit() {
        let mut timer = TimerEngine::new(60, 10);
        assert!(timer.pause(now(), PauseReason::Manual).is_err());
        timer.start_or_resume(now()).unwrap();
        timer.request_break(now()).unwrap();
        timer.skip_break(now()).unwrap();
        assert_eq!(timer.snapshot(now()).current_cycle, 1);
        timer.reset(now(), false).unwrap();
        assert_eq!(timer.snapshot(now()).current_phase, TimerPhase::Paused);
    }

    #[test]
    fn notification_key_prevents_duplicate_delivery() {
        let mut timer = TimerEngine::new(60, 20);
        assert!(timer.mark_notification_sent("cycle-1-due".into(), now()));
        assert!(!timer.mark_notification_sent("cycle-1-due".into(), now()));
    }

    #[test]
    fn startup_rule_matches_start_paused_setting() {
        assert_eq!(
            TimerEngine::for_startup(60, 20, true, now())
                .snapshot(now())
                .current_phase,
            TimerPhase::Idle
        );
        assert_eq!(
            TimerEngine::for_startup(60, 20, false, now())
                .snapshot(now())
                .current_phase,
            TimerPhase::Focusing
        );
    }

    #[test]
    fn crossing_target_after_long_sleep_uses_absolute_deadline() {
        let mut timer = TimerEngine::new(60, 20);
        timer.start_or_resume(now()).unwrap();

        // 调度线程可能因系统休眠数小时都不运行；恢复后一次推进也必须立即到“需要休息”，
        // 不能按丢失的 tick 数量缓慢补扣。
        assert!(timer.advance(now() + Duration::hours(8)));
        assert_eq!(
            timer.snapshot(now() + Duration::hours(8)).current_phase,
            TimerPhase::WaitingBreakConfirmation
        );
    }

    #[test]
    fn completed_break_starts_the_next_explicit_cycle() {
        let mut timer = TimerEngine::new(10, 5);
        timer.start_or_resume(now()).unwrap();
        timer.advance(now() + Duration::seconds(10));
        timer.begin_break(now() + Duration::seconds(10)).unwrap();
        timer.advance(now() + Duration::seconds(15));

        assert_eq!(timer.snapshot(now()).current_cycle, 1);
        timer
            .start_or_resume(now() + Duration::seconds(15))
            .unwrap();
        assert_eq!(
            timer.snapshot(now() + Duration::seconds(15)).current_phase,
            TimerPhase::Focusing
        );
        assert_eq!(
            timer
                .snapshot(now() + Duration::seconds(15))
                .remaining_seconds,
            10
        );
    }

    #[test]
    fn manually_completed_break_is_not_recorded_as_skip() {
        let mut timer = TimerEngine::new(10, 5);
        timer.start_or_resume(now()).unwrap();
        timer.request_break(now()).unwrap();
        timer.begin_break(now()).unwrap();
        timer.complete_break(now() + Duration::seconds(2)).unwrap();

        let snapshot = timer.snapshot(now());
        assert_eq!(snapshot.current_phase, TimerPhase::Paused);
        assert_eq!(snapshot.current_cycle, 1);
        assert_eq!(snapshot.remaining_seconds, 10);
    }

    #[test]
    fn continuous_focus_excludes_pause_and_rest_time() {
        let mut timer = TimerEngine::new(120, 20);
        timer.start_or_resume(now()).unwrap();
        timer
            .pause(now() + Duration::seconds(30), PauseReason::Manual)
            .unwrap();
        timer.start_or_resume(now() + Duration::minutes(5)).unwrap();
        timer
            .request_break(now() + Duration::minutes(5) + Duration::seconds(20))
            .unwrap();

        assert_eq!(
            timer
                .snapshot(now() + Duration::minutes(5) + Duration::seconds(20))
                .last_focus_seconds,
            50
        );
    }
}
