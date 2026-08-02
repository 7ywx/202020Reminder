use std::path::PathBuf;

use chrono::{Local, NaiveDate, Utc};
use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_autostart::ManagerExt;
use tauri_plugin_window_state::{AppHandleExt, StateFlags};

use crate::{
    error::AppError,
    stats::{BreakOutcome, PeriodSummary, StatsRange, StatsRepository},
    storage::{save_settings, Settings},
    timer::{PauseReason, TimerEngine, TimerSnapshot},
};

pub const TIMER_STATE_CHANGED: &str = "timer-state-changed";

#[derive(Clone, Copy)]
pub enum TrayAction {
    StartOrResume,
    Pause,
    /// 旧版托盘提供 30/60/120 分钟的临时暂停。到期自动继续只属于本次运行，
    /// 不写入设置文件，避免一次临时操作在下次启动时意外改变用户习惯。
    PauseFor(i64),
    RequestBreak,
    /// 重置保留“正在运行/已暂停”的当前意图，不能把暂停中的用户强制拉回运行状态。
    ResetPreservingState,
}

#[derive(Default)]
pub struct RuntimeFlags {
    pub exit_requested: std::sync::atomic::AtomicBool,
}

pub struct AppState {
    pub timer: std::sync::Mutex<TimerEngine>,
    pub settings: std::sync::Mutex<Settings>,
    /// 统计与计时器分锁，仪表板读取不应阻塞计时状态转换。
    pub stats: std::sync::Mutex<StatsRepository>,
    /// 最近一次系统活动采样只保留布尔值和时长，绝不记录前台窗口标题或应用名称。
    pub activity: std::sync::Mutex<crate::system_activity::ActivitySnapshot>,
    /// 数据目录只由 Rust 持有，前端不能自行拼接或访问本地路径。
    pub data_dir: PathBuf,
    /// 临时定时暂停的恢复时刻。它是运行态信息而不是偏好设置，程序退出后按旧版规则不续写。
    pub scheduled_resume_at: std::sync::Mutex<Option<chrono::DateTime<Utc>>>,
    pub flags: RuntimeFlags,
}

impl AppState {
    pub fn new(settings: Settings, stats: StatsRepository, data_dir: PathBuf) -> Self {
        Self {
            timer: std::sync::Mutex::new(TimerEngine::for_startup(
                settings.work_seconds(),
                settings.break_seconds,
                settings.start_paused,
                Utc::now(),
            )),
            settings: std::sync::Mutex::new(settings),
            stats: std::sync::Mutex::new(stats),
            activity: std::sync::Mutex::new(crate::system_activity::ActivitySnapshot::default()),
            data_dir,
            scheduled_resume_at: std::sync::Mutex::new(None),
            flags: RuntimeFlags::default(),
        }
    }
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
/// Tauri command 会在 crate 边界生成可调用包装函数，因此错误 DTO 必须公开；字段仍保持
/// 最小范围，只向前端传递稳定的 code/message，避免暴露 Rust 内部错误链。
pub struct ErrorResponse {
    code: &'static str,
    message: String,
}

impl From<AppError> for ErrorResponse {
    fn from(value: AppError) -> Self {
        let code = match value {
            AppError::InvalidTransition(_) => "invalid_transition",
            AppError::Storage(_) => "storage",
            AppError::Window(_) => "window",
        };
        Self {
            code,
            message: value.to_string(),
        }
    }
}

type CommandResult<T> = Result<T, ErrorResponse>;

#[tauri::command]
pub fn get_timer_state(state: State<'_, AppState>) -> CommandResult<TimerSnapshot> {
    Ok(state.timer.lock().map_err(lock_error)?.snapshot(Utc::now()))
}

#[tauri::command]
pub fn get_settings(state: State<'_, AppState>) -> CommandResult<Settings> {
    Ok(state.settings.lock().map_err(lock_error)?.clone())
}

/// 返回指定日期范围的本地汇总，日期使用 `YYYY-MM-DD`，避免前端传入时区含糊的时间戳。
#[tauri::command]
pub fn get_period_summary(
    state: State<'_, AppState>,
    start: String,
    end: String,
) -> CommandResult<PeriodSummary> {
    let start = parse_date(&start)?;
    let end = parse_date(&end)?;
    Ok(state.stats.lock().map_err(lock_error)?.summary(start, end))
}

/// 统计页只允许读取最多 31 天的数据，足以覆盖日/周仪表板且避免 UI 意外请求全年明细造成
/// 大量 IPC 负载。更长周期仍可由汇总 command 按需计算。
#[tauri::command]
pub fn get_stats_range(
    state: State<'_, AppState>,
    start: String,
    end: String,
) -> CommandResult<StatsRange> {
    let start = parse_date(&start)?;
    let end = parse_date(&end)?;
    if (end - start).num_days().unsigned_abs() > 30 {
        return Err(ErrorResponse {
            code: "invalid_date_range",
            message: "统计趋势一次最多读取 31 天。".into(),
        });
    }
    Ok(state.stats.lock().map_err(lock_error)?.range(start, end))
}

#[tauri::command]
pub fn start_or_resume(app: AppHandle, state: State<'_, AppState>) -> CommandResult<TimerSnapshot> {
    clear_scheduled_pause(&state)?;
    mutate_and_emit(&app, &state, None, |timer| {
        timer.start_or_resume(Utc::now())
    })
}

#[tauri::command]
pub fn pause(app: AppHandle, state: State<'_, AppState>) -> CommandResult<TimerSnapshot> {
    clear_scheduled_pause(&state)?;
    mutate_and_emit(&app, &state, None, |timer| {
        timer.pause(Utc::now(), PauseReason::Manual)
    })
}

#[tauri::command]
pub fn reset(
    app: AppHandle,
    state: State<'_, AppState>,
    start: bool,
) -> CommandResult<TimerSnapshot> {
    clear_scheduled_pause(&state)?;
    mutate_and_emit(&app, &state, None, |timer| timer.reset(Utc::now(), start))
}

/// 与旧版托盘“暂停 30/60/120 分钟”一致：只允许专注中进入临时暂停，到期由 Rust 调度器
/// 自动恢复；Vue 不持有倒计时，也不会因为窗口隐藏错过恢复时刻。
#[tauri::command]
pub fn pause_for(
    app: AppHandle,
    state: State<'_, AppState>,
    minutes: i64,
) -> CommandResult<TimerSnapshot> {
    let minutes = minutes.clamp(1, 120);
    let snapshot = mutate_and_emit(&app, &state, None, |timer| {
        timer.pause(Utc::now(), PauseReason::Timed)
    })?;
    let resume_at = Utc::now() + chrono::Duration::minutes(minutes);
    *state.scheduled_resume_at.lock().map_err(lock_error)? = Some(resume_at);
    Ok(snapshot)
}

#[tauri::command]
pub fn request_break(app: AppHandle, state: State<'_, AppState>) -> CommandResult<TimerSnapshot> {
    clear_scheduled_pause(&state)?;
    mutate_and_emit(&app, &state, None, |timer| timer.request_break(Utc::now()))
}

/// 休息确认是独立状态转换，不能让前端用“开始/继续”猜测当前状态。
#[tauri::command]
pub fn begin_break(app: AppHandle, state: State<'_, AppState>) -> CommandResult<TimerSnapshot> {
    mutate_and_emit(&app, &state, None, |timer| timer.begin_break(Utc::now()))
}

#[tauri::command]
pub fn complete_break(app: AppHandle, state: State<'_, AppState>) -> CommandResult<TimerSnapshot> {
    mutate_and_emit(&app, &state, Some(BreakOutcome::Completed), |timer| {
        timer.complete_break(Utc::now())
    })
}

#[tauri::command]
pub fn skip_break(app: AppHandle, state: State<'_, AppState>) -> CommandResult<TimerSnapshot> {
    mutate_and_emit(&app, &state, Some(BreakOutcome::Skipped), |timer| {
        timer.skip_break(Utc::now())
    })
}

#[tauri::command]
pub fn snooze(
    app: AppHandle,
    state: State<'_, AppState>,
    minutes: i64,
) -> CommandResult<TimerSnapshot> {
    mutate_and_emit(&app, &state, Some(BreakOutcome::Snoozed), |timer| {
        timer.snooze(Utc::now(), minutes)
    })
}

#[tauri::command]
pub fn update_settings(
    app: AppHandle,
    state: State<'_, AppState>,
    settings: Settings,
) -> CommandResult<Settings> {
    let settings = settings.normalized();
    sync_autostart(&app, settings.start_on_boot)?;
    // 先成功同步系统注册项，再写本地 JSON，避免 UI 显示“开机启动已保存”而系统能力实际失败。
    save_settings(&state.data_dir.join("settings.json"), &settings).map_err(ErrorResponse::from)?;
    {
        let mut saved = state.settings.lock().map_err(lock_error)?;
        *saved = settings.clone();
    }
    {
        let mut timer = state.timer.lock().map_err(lock_error)?;
        timer.update_durations(settings.work_seconds(), settings.break_seconds);
        let snapshot = timer.snapshot(Utc::now());
        schedule_break_window_sync(&app, snapshot.clone());
        emit_snapshot(&app, snapshot)?;
    }
    Ok(settings)
}

/// 诊断导出不接受前端传入的任意路径，避免获得文件系统权限的页面可借机覆盖本地文件。
/// Rust 固定写入下载目录（不可用时退回应用数据目录），并仅返回用户可见的保存位置。
#[tauri::command]
pub fn export_diagnostics(app: AppHandle, state: State<'_, AppState>) -> CommandResult<String> {
    crate::diagnostics::export_to_downloads(&app, &state).map_err(ErrorResponse::from)
}

/// 更新检查只允许打开本项目 GitHub 发布页。不能把任意 URL 转给系统浏览器，否则页面一旦被
/// 注入就能借由 opener 扩大为外部跳转能力。
#[tauri::command]
pub fn open_release_page(url: String) -> CommandResult<()> {
    if !is_project_release_url(&url) {
        return Err(ErrorResponse {
            code: "invalid_release_url",
            message: "更新链接不是本项目的正式发布页。".into(),
        });
    }
    tauri_plugin_opener::open_url(&url, None::<&str>).map_err(|error| ErrorResponse {
        code: "opener",
        message: format!("无法打开下载页面：{error}"),
    })
}

fn sync_autostart(app: &AppHandle, enabled: bool) -> CommandResult<()> {
    let manager = app.autolaunch();
    let result = if enabled {
        manager.enable()
    } else {
        manager.disable()
    };
    result.map_err(|error| ErrorResponse {
        code: "autostart",
        message: format!("无法同步开机启动：{error}"),
    })
}

pub fn advance_and_emit(app: &AppHandle, state: &AppState) -> Result<(), AppError> {
    resume_timed_pause_if_due(app, state)?;
    let settings = state
        .settings
        .lock()
        .map_err(|_| AppError::Storage("设置锁已中毒".into()))?
        .clone();
    let activity = *state
        .activity
        .lock()
        .map_err(|_| AppError::Storage("系统活动锁已中毒".into()))?;
    let mut timer = state
        .timer
        .lock()
        .map_err(|_| AppError::Storage("计时器锁已中毒".into()))?;
    let now = Utc::now();
    let before = timer.snapshot(now);
    if timer.advance_with_activity(
        now,
        settings.defer_in_fullscreen,
        activity.foreground_fullscreen,
    ) {
        let snapshot = timer.snapshot(now);
        record_stats_transition(state, &before, &snapshot, now, None)?;
        crate::sound::play_if_enabled(
            settings.enable_sound && should_play_sound(&before, &snapshot),
        );
        crate::tray::sync_status(app, &snapshot);
        schedule_break_window_sync(app, snapshot.clone());
        emit_snapshot(app, snapshot).map_err(|error| AppError::Window(error.message))?;
    }
    // 阶段刚切换时首次发送；若操作系统暂时拒绝投递，下一轮调度会重试。成功后由
    // TimerEngine 的唯一标识去重，因此不会因每秒调度而产生重复通知。
    if let Err(error) = crate::notification::notify_due_once(app, &mut timer, &settings, now) {
        let _ = app.emit("notification-error", error);
    }
    // 这是进程内原生菜单更新，不经过 Vue IPC。每秒仅刷新托盘的可见倒计时和可用状态，
    // 让隐藏主窗口后的状态仍与 Rust 真值同步，同时避免向前端高频发送无意义事件。
    crate::tray::sync_status(app, &timer.snapshot(now));
    Ok(())
}

/// 每五秒将系统活动采样转成与旧版相同的自动暂停/恢复规则，计时真值仍完全在 Rust。
pub fn apply_system_activity(
    app: &AppHandle,
    state: &AppState,
    activity: crate::system_activity::ActivitySnapshot,
) -> Result<(), AppError> {
    {
        let mut latest = state
            .activity
            .lock()
            .map_err(|_| AppError::Storage("系统活动锁已中毒".into()))?;
        *latest = activity;
    }
    let settings = state
        .settings
        .lock()
        .map_err(|_| AppError::Storage("设置锁已中毒".into()))?
        .clone();
    let inactive = settings.auto_pause_idle
        && (activity.session_locked
            || activity.idle_seconds >= (settings.idle_minutes * 60) as u64);
    let mut timer = state
        .timer
        .lock()
        .map_err(|_| AppError::Storage("计时器锁已中毒".into()))?;
    let now = Utc::now();
    let before = timer.snapshot(now);
    if before.current_phase == crate::timer::TimerPhase::Focusing {
        if activity.resumed_from_sleep {
            timer.pause(now, PauseReason::Sleep)?;
        } else if inactive {
            timer.pause(
                now,
                if activity.session_locked {
                    PauseReason::Locked
                } else {
                    PauseReason::Idle
                },
            )?;
        }
    } else if before.current_phase == crate::timer::TimerPhase::Paused
        && !inactive
        && settings.auto_pause_idle
        && settings.auto_resume_idle
        && matches!(
            timer.pause_reason(),
            Some(PauseReason::Idle | PauseReason::Locked)
        )
    {
        timer.start_or_resume(now)?;
    }
    let after = timer.snapshot(now);
    if before.current_phase != after.current_phase {
        record_stats_transition(state, &before, &after, now, None)?;
        crate::tray::sync_status(app, &after);
        schedule_break_window_sync(app, after.clone());
        app.emit(TIMER_STATE_CHANGED, after)
            .map_err(|error| AppError::Window(error.to_string()))?;
    }
    Ok(())
}

/// 仅在用户明确选择退出时强制刷盘；关闭主窗口只是隐藏到托盘，不能因此中断计时。
/// 窗口状态插件默认在窗口真正关闭时保存，而本应用会拦截主窗口关闭并改为隐藏，因此此处
/// 必须显式保存尺寸/位置，避免用户从托盘退出后下次启动丢失布局。
pub fn prepare_exit(app: &AppHandle, state: &AppState) -> Result<(), AppError> {
    let mut stats = state
        .stats
        .lock()
        .map_err(|_| AppError::Storage("统计仓储锁已中毒".into()))?;
    stats.flush(Local::now().date_naive(), true)?;
    app.save_window_state(StateFlags::all())
        .map_err(|error| AppError::Window(format!("无法保存窗口状态：{error}")))
}

/// 托盘回调没有 Tauri `State` 提取器，因此复用这一受限入口，仍由同一状态机执行转换。
pub fn run_tray_action(
    app: &AppHandle,
    state: &AppState,
    action: TrayAction,
) -> Result<(), AppError> {
    let mut timer = state
        .timer
        .lock()
        .map_err(|_| AppError::Storage("计时器锁已中毒".into()))?;
    let now = Utc::now();
    let before = timer.snapshot(now);
    let scheduled_resume_at = match action {
        TrayAction::StartOrResume => {
            timer.start_or_resume(now)?;
            None
        }
        TrayAction::Pause => {
            timer.pause(now, PauseReason::Manual)?;
            None
        }
        TrayAction::PauseFor(minutes) => {
            let minutes = minutes.clamp(1, 120);
            timer.pause(now, PauseReason::Timed)?;
            Some(now + chrono::Duration::minutes(minutes))
        }
        TrayAction::RequestBreak => {
            timer.request_break(now)?;
            None
        }
        TrayAction::ResetPreservingState => {
            let start = timer.phase() == crate::timer::TimerPhase::Focusing;
            timer.reset(now, start)?;
            None
        }
    };
    if !matches!(action, TrayAction::PauseFor(_)) {
        // 用户已经手动开始、暂停、立即休息或重置时，旧的自动恢复任务必须失效；否则
        // 计时器可能在用户明确暂停后被后台任务再次启动。
        *state
            .scheduled_resume_at
            .lock()
            .map_err(|_| AppError::Storage("定时暂停状态锁已中毒".into()))? = None;
    }
    if let Some(resume_at) = scheduled_resume_at {
        *state
            .scheduled_resume_at
            .lock()
            .map_err(|_| AppError::Storage("定时暂停状态锁已中毒".into()))? = Some(resume_at);
    }
    let snapshot = timer.snapshot(now);
    record_stats_transition(state, &before, &snapshot, now, None)?;
    crate::tray::sync_status(app, &snapshot);
    schedule_break_window_sync(app, snapshot.clone());
    app.emit(TIMER_STATE_CHANGED, snapshot)
        .map_err(|error| AppError::Window(error.to_string()))
}

/// 命令入口也会调用这个函数。只有在用户主动恢复前清除恢复时刻，定时暂停不会在旧任务到期后
/// 覆盖新操作；锁只保存一个时间戳，不保存任何前台窗口、用户活动或个人数据。
fn clear_scheduled_pause(state: &AppState) -> CommandResult<()> {
    *state.scheduled_resume_at.lock().map_err(lock_error)? = None;
    Ok(())
}

/// 调度器每秒检查一次临时暂停。先只读取到期时间，再由同一把计时器锁执行恢复，确保重复 tick
/// 不会造成多次开始；若用户已进行别的操作则清理过期标记而不擅自改变状态。
fn resume_timed_pause_if_due(app: &AppHandle, state: &AppState) -> Result<(), AppError> {
    let now = Utc::now();
    let due = {
        let scheduled = state
            .scheduled_resume_at
            .lock()
            .map_err(|_| AppError::Storage("定时暂停状态锁已中毒".into()))?;
        scheduled_resume_due(*scheduled, now)
    };
    if !due {
        return Ok(());
    }
    let mut timer = state
        .timer
        .lock()
        .map_err(|_| AppError::Storage("计时器锁已中毒".into()))?;
    let before = timer.snapshot(now);
    if before.current_phase == crate::timer::TimerPhase::Paused
        && timer.pause_reason() == Some(PauseReason::Timed)
    {
        timer.start_or_resume(now)?;
        let snapshot = timer.snapshot(now);
        *state
            .scheduled_resume_at
            .lock()
            .map_err(|_| AppError::Storage("定时暂停状态锁已中毒".into()))? = None;
        crate::tray::sync_status(app, &snapshot);
        schedule_break_window_sync(app, snapshot.clone());
        app.emit(TIMER_STATE_CHANGED, snapshot)
            .map_err(|error| AppError::Window(error.to_string()))?;
    } else {
        *state
            .scheduled_resume_at
            .lock()
            .map_err(|_| AppError::Storage("定时暂停状态锁已中毒".into()))? = None;
    }
    Ok(())
}

fn scheduled_resume_due(
    scheduled_resume_at: Option<chrono::DateTime<Utc>>,
    now: chrono::DateTime<Utc>,
) -> bool {
    scheduled_resume_at.is_some_and(|resume_at| resume_at <= now)
}

fn mutate_and_emit<F>(
    app: &AppHandle,
    state: &State<'_, AppState>,
    outcome: Option<BreakOutcome>,
    mutation: F,
) -> CommandResult<TimerSnapshot>
where
    F: FnOnce(&mut TimerEngine) -> Result<(), AppError>,
{
    let mut timer = state.timer.lock().map_err(lock_error)?;
    let now = Utc::now();
    let before = timer.snapshot(now);
    mutation(&mut timer).map_err(ErrorResponse::from)?;
    let snapshot = timer.snapshot(now);
    record_stats_transition(state, &before, &snapshot, now, outcome)
        .map_err(ErrorResponse::from)?;
    let sound_enabled = state.settings.lock().map_err(lock_error)?.enable_sound;
    crate::sound::play_if_enabled(sound_enabled && should_play_sound(&before, &snapshot));
    crate::tray::sync_status(app, &snapshot);
    schedule_break_window_sync(app, snapshot.clone());
    emit_snapshot(app, snapshot.clone())?;
    Ok(snapshot)
}

/// WebView2 在同步 command 内直接创建窗口可能死锁。这里把独立提醒窗口的刷新交给专用
/// 线程：主状态转换仍会立即完成，即使窗口创建失败也只报告错误、不影响计时真值。
fn schedule_break_window_sync(app: &AppHandle, snapshot: TimerSnapshot) {
    let settings = match app.try_state::<AppState>() {
        Some(state) => match state.settings.lock() {
            Ok(settings) => settings.clone(),
            Err(_) => return,
        },
        None => return,
    };
    crate::break_window::schedule_sync(app.clone(), snapshot, settings);
}

/// 仅在旧版会提示用户注意的三个节点播放系统提示音；开始、暂停、跳过和保存设置都不应
/// 额外发声，否则迁移后会改变用户已有的操作反馈。
fn should_play_sound(before: &TimerSnapshot, after: &TimerSnapshot) -> bool {
    matches!(
        after.current_phase,
        crate::timer::TimerPhase::WaitingBreakConfirmation | crate::timer::TimerPhase::Resting
    ) || (before.current_phase == crate::timer::TimerPhase::Resting
        && after.current_phase == crate::timer::TimerPhase::Paused)
}

fn is_project_release_url(url: &str) -> bool {
    url.starts_with("https://github.com/7ywx/202020Reminder/releases/")
}

fn emit_snapshot(app: &AppHandle, snapshot: TimerSnapshot) -> CommandResult<()> {
    app.emit(TIMER_STATE_CHANGED, snapshot)
        .map_err(|error| ErrorResponse {
            code: "event",
            message: error.to_string(),
        })
}

fn lock_error<T>(_error: std::sync::PoisonError<T>) -> ErrorResponse {
    ErrorResponse {
        code: "internal",
        message: "计时器状态暂时不可用，请重试。".into(),
    }
}

fn parse_date(raw: &str) -> CommandResult<NaiveDate> {
    NaiveDate::parse_from_str(raw, "%Y-%m-%d").map_err(|_| ErrorResponse {
        code: "invalid_date",
        message: "日期必须使用 YYYY-MM-DD 格式。".into(),
    })
}

/// 只在状态转换处记录统计，不用前端秒表或调度 tick 累加，避免窗口卡顿导致统计漂移。
fn record_stats_transition(
    state: &AppState,
    before: &TimerSnapshot,
    after: &TimerSnapshot,
    now: chrono::DateTime<Utc>,
    outcome_override: Option<BreakOutcome>,
) -> Result<(), AppError> {
    if before.current_phase == after.current_phase {
        return Ok(());
    }
    let mut stats = state
        .stats
        .lock()
        .map_err(|_| AppError::Storage("统计仓储锁已中毒".into()))?;
    let local_now = now.with_timezone(&Local);
    if before.current_phase == crate::timer::TimerPhase::Focusing
        && after.current_phase != crate::timer::TimerPhase::Focusing
    {
        if let Some(started_at) = before.started_at {
            // 阶段到期可能在调度 tick 前发生，最多记录到目标时刻，不能把“等待确认”的时间
            // 算成专注时间。
            let ended_at = before.target_end_at.map_or(now, |target| target.min(now));
            stats.record_focus_interval(
                started_at.with_timezone(&Local),
                ended_at.with_timezone(&Local),
            );
        }
    }
    let outcome = outcome_override.or(match (before.current_phase, after.current_phase) {
        (
            crate::timer::TimerPhase::WaitingBreakConfirmation,
            crate::timer::TimerPhase::Focusing,
        )
        | (crate::timer::TimerPhase::Resting, crate::timer::TimerPhase::Focusing) => {
            Some(BreakOutcome::Skipped)
        }
        (crate::timer::TimerPhase::Resting, crate::timer::TimerPhase::Paused) => {
            Some(BreakOutcome::Completed)
        }
        _ => None,
    });
    if let Some(outcome) = outcome {
        let rest_seconds = if outcome == BreakOutcome::Completed {
            before
                .started_at
                .map(|started_at| (now - started_at).num_seconds().max(0))
                .unwrap_or_default()
        } else {
            0
        };
        // 休息阶段的 `started_at` 表示“休息开始”，不能拿它计算连续专注；状态机在进入
        // 等待休息时已冻结纯专注时长，跨手动暂停会累计、休息时间则不会混入。
        let continuous_focus_seconds = before.last_focus_seconds;
        stats.record_outcome(outcome, local_now, rest_seconds, continuous_focus_seconds);
    }
    stats.flush(local_now.date_naive(), false)
}

#[cfg(test)]
mod tests {
    use chrono::{Duration, TimeZone, Utc};

    use super::scheduled_resume_due;

    #[test]
    fn timed_pause_only_resumes_at_or_after_the_saved_deadline() {
        let now = Utc.with_ymd_and_hms(2026, 8, 1, 8, 0, 0).unwrap();
        let deadline = now + Duration::minutes(30);

        // 临时暂停不能因调度器提前 tick 而误恢复；没有暂存任务也必须保持未到期。
        assert!(!scheduled_resume_due(None, now));
        assert!(!scheduled_resume_due(
            Some(deadline),
            deadline - Duration::seconds(1)
        ));
        assert!(scheduled_resume_due(Some(deadline), deadline));
    }
}
