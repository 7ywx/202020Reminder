use std::sync::atomic::Ordering;

use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    App, Emitter, Manager, Wry,
};

use crate::{
    commands::{prepare_exit, run_tray_action, AppState, TrayAction},
    storage::Language,
    timer::{TimerPhase, TimerSnapshot},
};

const ACTION_SHOW: &str = "show";
const ACTION_START_OR_RESUME: &str = "start-or-resume";
const ACTION_PAUSE: &str = "pause";
const ACTION_PAUSE_30: &str = "pause-30";
const ACTION_PAUSE_60: &str = "pause-60";
const ACTION_PAUSE_120: &str = "pause-120";
const ACTION_BREAK_NOW: &str = "break-now";
const ACTION_RESET: &str = "reset";
const ACTION_STATS: &str = "stats";
const ACTION_SETTINGS: &str = "settings";
const ACTION_DIAGNOSTICS: &str = "diagnostics";
const ACTION_ABOUT: &str = "about";
const ACTION_QUIT: &str = "quit";

/// 禁用菜单项仍由 Tauri 主线程更新，确保打开托盘菜单时的状态文字与主界面快照一致。
pub struct TrayMenuItems {
    // Tauri 2 的菜单项绑定运行时类型；桌面默认运行时为 Wry。显式标注可避免升级后
    // 泛型推断失效，并确保托盘状态项与当前桌面运行时一致。
    item: MenuItem<Wry>,
    show: MenuItem<Wry>,
    start: MenuItem<Wry>,
    pause: MenuItem<Wry>,
    pause_30: MenuItem<Wry>,
    pause_60: MenuItem<Wry>,
    pause_120: MenuItem<Wry>,
    break_now: MenuItem<Wry>,
    reset: MenuItem<Wry>,
    stats: MenuItem<Wry>,
    settings: MenuItem<Wry>,
    diagnostics: MenuItem<Wry>,
    about: MenuItem<Wry>,
    quit: MenuItem<Wry>,
}

/// 托盘只转发到与 Vue 相同的 Rust 状态机，避免菜单与主窗口拥有两套业务逻辑。
pub fn install(app: &App) -> tauri::Result<()> {
    let status = MenuItem::with_id(app, "status", "状态：等待开始", false, None::<&str>)?;
    let show = MenuItem::with_id(app, ACTION_SHOW, "显示主窗口", true, None::<&str>)?;
    let start = MenuItem::with_id(app, ACTION_START_OR_RESUME, "开始/继续", true, None::<&str>)?;
    let pause = MenuItem::with_id(app, ACTION_PAUSE, "暂停", true, None::<&str>)?;
    let pause_30 = MenuItem::with_id(app, ACTION_PAUSE_30, "暂停 30 分钟", true, None::<&str>)?;
    let pause_60 = MenuItem::with_id(app, ACTION_PAUSE_60, "暂停 60 分钟", true, None::<&str>)?;
    let pause_120 = MenuItem::with_id(app, ACTION_PAUSE_120, "暂停 120 分钟", true, None::<&str>)?;
    let break_now = MenuItem::with_id(app, ACTION_BREAK_NOW, "立即休息", true, None::<&str>)?;
    let reset = MenuItem::with_id(app, ACTION_RESET, "重置计时", true, None::<&str>)?;
    let stats = MenuItem::with_id(app, ACTION_STATS, "统计", true, None::<&str>)?;
    let settings = MenuItem::with_id(app, ACTION_SETTINGS, "设置", true, None::<&str>)?;
    let diagnostics =
        MenuItem::with_id(app, ACTION_DIAGNOSTICS, "导出本地诊断", true, None::<&str>)?;
    let about = MenuItem::with_id(app, ACTION_ABOUT, "关于应用", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, ACTION_QUIT, "退出", true, None::<&str>)?;
    let first_separator = PredefinedMenuItem::separator(app)?;
    let second_separator = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(
        app,
        &[
            &status,
            &first_separator,
            &show,
            &start,
            &pause,
            &pause_30,
            &pause_60,
            &pause_120,
            &break_now,
            &reset,
            &second_separator,
            &stats,
            &settings,
            &diagnostics,
            &about,
            &quit,
        ],
    )?;

    let icon = app
        .default_window_icon()
        .cloned()
        .ok_or_else(|| std::io::Error::new(std::io::ErrorKind::NotFound, "未找到应用托盘图标"))?;

    TrayIconBuilder::with_id("reminder-tray")
        .icon(icon)
        .tooltip("202020Reminder：等待开始")
        .menu(&menu)
        // 左键用于快速恢复窗口，右键才打开命令菜单，更符合 Windows 托盘习惯。
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            ACTION_SHOW => show_main_window(app),
            ACTION_SETTINGS => {
                show_main_window(app);
                let _ = app.emit("navigate-to-settings", ());
            }
            ACTION_START_OR_RESUME => dispatch(app, TrayAction::StartOrResume),
            ACTION_PAUSE => dispatch(app, TrayAction::Pause),
            ACTION_PAUSE_30 => dispatch(app, TrayAction::PauseFor(30)),
            ACTION_PAUSE_60 => dispatch(app, TrayAction::PauseFor(60)),
            ACTION_PAUSE_120 => dispatch(app, TrayAction::PauseFor(120)),
            ACTION_BREAK_NOW => dispatch(app, TrayAction::RequestBreak),
            ACTION_RESET => dispatch(app, TrayAction::ResetPreservingState),
            ACTION_STATS => {
                show_main_window(app);
                let _ = app.emit("navigate-to-stats", ());
            }
            ACTION_QUIT => {
                if let Some(state) = app.try_state::<AppState>() {
                    state.flags.exit_requested.store(true, Ordering::SeqCst);
                    // 退出入口必须在 app.exit 前完成同步刷盘；否则托盘快捷退出会丢掉最后一段统计。
                    if let Err(error) = prepare_exit(app, &state) {
                        let _ = app.emit("tray-action-error", error.to_string());
                        state.flags.exit_requested.store(false, Ordering::SeqCst);
                        return;
                    }
                }
                app.exit(0);
            }
            ACTION_DIAGNOSTICS => {
                if let Some(state) = app.try_state::<AppState>() {
                    match crate::diagnostics::export_to_downloads(app, &state) {
                        Ok(path) => {
                            // 文件固定由 Rust 选择安全目录，前端仅获得可展示的结果路径，
                            // 既保留旧版托盘入口，也不向 WebView 暴露任意文件写入能力。
                            let _ = app.emit("diagnostics-exported", path);
                        }
                        Err(error) => {
                            let _ = app.emit("tray-action-error", error.to_string());
                        }
                    }
                }
            }
            ACTION_ABOUT => {
                show_main_window(app);
                let _ = app.emit("show-about", ());
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main_window(tray.app_handle());
            }
        })
        .build(app)?;
    app.manage(TrayMenuItems {
        item: status,
        show,
        start,
        pause,
        pause_30,
        pause_60,
        pause_120,
        break_now,
        reset,
        stats,
        settings,
        diagnostics,
        about,
        quit,
    });
    Ok(())
}

fn show_main_window(app: &tauri::AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn dispatch(app: &tauri::AppHandle, action: TrayAction) {
    if let Some(state) = app.try_state::<AppState>() {
        if let Err(error) = run_tray_action(app, &state, action) {
            // 托盘菜单没有 command 的返回值，必须把失败事件发回主窗口，否则用户点击后
            // 无反馈且故障难以定位。前端只展示可读消息，不接触 Rust 内部错误类型。
            let _ = app.emit("tray-action-error", error.to_string());
        }
    }
}

/// 托盘提示文本从 Rust 状态快照派生，避免 UI 隐藏时出现过期倒计时。
pub fn sync_status(app: &tauri::AppHandle, snapshot: &TimerSnapshot) {
    // 原版把语言设置同时应用到控制面板和原生托盘。托盘不是 Vue 渲染的一部分，
    // 必须在 Rust 内读取同一份已保存设置；否则切换英语后会出现两套语言并存。
    let (language, break_seconds) = app
        .try_state::<AppState>()
        .and_then(|state| {
            state
                .settings
                .lock()
                .ok()
                .map(|settings| (settings.language.clone(), settings.break_seconds))
        })
        .unwrap_or((Language::ZhCn, 20));
    let labels = TrayLabels::for_language(language, break_seconds);
    let phase = labels.phase(snapshot.current_phase);
    let minutes = snapshot.remaining_seconds / 60;
    let seconds = snapshot.remaining_seconds % 60;
    if let Some(tray) = app.tray_by_id("reminder-tray") {
        let _ = tray.set_tooltip(Some(format!(
            "202020Reminder: {phase} {minutes:02}:{seconds:02}"
        )));
    }
    if let Some(status) = app.try_state::<TrayMenuItems>() {
        let _ = status.item.set_text(format!(
            "{}: {phase} {minutes:02}:{seconds:02}",
            labels.status
        ));
        let (start_text, start_enabled, pause_enabled, break_enabled, reset_enabled) =
            match snapshot.current_phase {
                TimerPhase::Idle => (labels.start, true, false, false, false),
                TimerPhase::Focusing => (labels.focusing, false, true, true, true),
                TimerPhase::Paused => (labels.resume, true, false, true, true),
                TimerPhase::WaitingBreakConfirmation => {
                    // 可变秒数由当前设置生成并存于 labels；此处只借用，不能转移所有权，
                    // 否则后续同步静态菜单文案时会失去同一份语言上下文。
                    (labels.start_break.as_str(), true, false, false, false)
                }
                TimerPhase::Resting => (labels.resting, false, false, false, false),
            };
        // 菜单可用性从同一个快照推导。尤其是运行中禁用“开始”，避免用户误以为它会重新计时；
        // 临时暂停仅在专注时可用，防止休息或等待确认阶段产生无法恢复的后台任务。
        let _ = status.start.set_text(start_text);
        let _ = status.show.set_text(labels.show);
        let _ = status.pause.set_text(labels.pause);
        let _ = status.pause_30.set_text(labels.pause_30);
        let _ = status.pause_60.set_text(labels.pause_60);
        let _ = status.pause_120.set_text(labels.pause_120);
        let _ = status.break_now.set_text(labels.break_now);
        let _ = status.reset.set_text(labels.reset);
        let _ = status.stats.set_text(labels.stats);
        let _ = status.settings.set_text(labels.settings);
        let _ = status.diagnostics.set_text(labels.diagnostics);
        let _ = status.about.set_text(labels.about);
        let _ = status.quit.set_text(labels.quit);
        let _ = status.start.set_enabled(start_enabled);
        let _ = status.pause.set_enabled(pause_enabled);
        let _ = status.pause_30.set_enabled(pause_enabled);
        let _ = status.pause_60.set_enabled(pause_enabled);
        let _ = status.pause_120.set_enabled(pause_enabled);
        let _ = status.break_now.set_enabled(break_enabled);
        let _ = status.reset.set_enabled(reset_enabled);
    }
}

/// 原生菜单不能复用 WebView 的词典，所以只保留旧版实际使用的最小托盘文案集合。
/// 返回静态字符串避免每秒同步倒计时时反复分配；“开始休息”包含可变秒数，单独持有字符串。
struct TrayLabels {
    status: &'static str,
    show: &'static str,
    start: &'static str,
    resume: &'static str,
    focusing: &'static str,
    resting: &'static str,
    pause: &'static str,
    pause_30: &'static str,
    pause_60: &'static str,
    pause_120: &'static str,
    break_now: &'static str,
    reset: &'static str,
    stats: &'static str,
    settings: &'static str,
    diagnostics: &'static str,
    about: &'static str,
    quit: &'static str,
    start_break: String,
    idle: &'static str,
    paused: &'static str,
    due: &'static str,
}

impl TrayLabels {
    fn for_language(language: Language, break_seconds: i64) -> Self {
        match language {
            Language::En => Self {
                status: "Status",
                show: "Show main window",
                start: "Start",
                resume: "Resume",
                focusing: "Focusing",
                resting: "Resting",
                pause: "Pause",
                pause_30: "Pause for 30 minutes",
                pause_60: "Pause for 60 minutes",
                pause_120: "Pause for 120 minutes",
                break_now: "Break now",
                reset: "Reset timer",
                stats: "Statistics",
                settings: "Settings",
                diagnostics: "Export local diagnostics",
                about: "About",
                quit: "Quit",
                start_break: format!("Start {}s break", break_seconds),
                idle: "Waiting to start",
                paused: "Paused",
                due: "Time for a break",
            },
            Language::ZhCn => Self {
                status: "状态",
                show: "显示主窗口",
                start: "开始",
                resume: "继续",
                focusing: "正在专注",
                resting: "正在休息",
                pause: "暂停",
                pause_30: "暂停 30 分钟",
                pause_60: "暂停 60 分钟",
                pause_120: "暂停 120 分钟",
                break_now: "立即休息",
                reset: "重置计时",
                stats: "统计",
                settings: "设置",
                diagnostics: "导出本地诊断",
                about: "关于应用",
                quit: "退出",
                start_break: format!("开始休息 {} 秒", break_seconds),
                idle: "等待开始",
                paused: "已暂停",
                due: "需要休息",
            },
        }
    }

    fn phase(&self, phase: TimerPhase) -> &'static str {
        match phase {
            TimerPhase::Idle => self.idle,
            TimerPhase::Focusing => self.focusing,
            TimerPhase::Paused => self.paused,
            TimerPhase::WaitingBreakConfirmation => self.due,
            TimerPhase::Resting => self.resting,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{TimerPhase, TrayLabels};
    use crate::storage::Language;

    #[test]
    fn tray_labels_follow_the_saved_language_and_keep_break_seconds() {
        let chinese = TrayLabels::for_language(Language::ZhCn, 20);
        let english = TrayLabels::for_language(Language::En, 45);

        assert_eq!(chinese.phase(TimerPhase::Paused), "已暂停");
        assert_eq!(chinese.start_break, "开始休息 20 秒");
        assert_eq!(
            english.phase(TimerPhase::WaitingBreakConfirmation),
            "Time for a break"
        );
        assert_eq!(english.start_break, "Start 45s break");
        assert_eq!(english.quit, "Quit");
    }
}
