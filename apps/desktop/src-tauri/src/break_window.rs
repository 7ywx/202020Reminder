use tauri::{AppHandle, Emitter, Manager, PhysicalPosition, WebviewUrl, WebviewWindowBuilder};

use crate::{
    storage::Settings,
    timer::{TimerPhase, TimerSnapshot},
};

const BREAK_WINDOW_PREFIX: &str = "break-reminder-";

/// 独立提醒窗口必须和主窗口分开：旧版即使主面板隐藏，也会按设置弹出提醒。窗口内容仍只读
/// Rust 状态，避免两个 WebView 各自维护倒计时而产生漂移。
pub fn schedule_sync(app: AppHandle, snapshot: TimerSnapshot, settings: Settings) {
    std::thread::spawn(move || {
        if let Err(error) = sync(&app, &snapshot, &settings) {
            // 窗口创建失败不能阻断计时器；事件会由任一已打开的页面显示为可见错误。
            let _ = app.emit("reminder-window-error", error);
        }
    });
}

fn sync(app: &AppHandle, snapshot: &TimerSnapshot, settings: &Settings) -> Result<(), String> {
    let should_show = should_show(snapshot, settings);
    if !should_show {
        hide_all_reminder_windows(app)?;
        return Ok(());
    }

    // 旧版开启“全屏提醒”时会为每个已连接显示器创建遮罩，而不是只把主显示器最大化。
    // 这里按当前系统枚举结果创建独立窗口；枚举失败时保留一扇普通提醒窗口，宁可降级也
    // 不能让系统 API 瞬时故障阻断到期提醒。
    let monitor_positions = if settings.enable_fullscreen {
        app.available_monitors()
            .map(|monitors| {
                monitors
                    .iter()
                    .map(|monitor| (monitor.position().x, monitor.position().y))
                    .collect::<Vec<_>>()
            })
            .unwrap_or_default()
    } else {
        Vec::new()
    };
    let window_indices = target_window_indices(settings.enable_fullscreen, monitor_positions.len());
    hide_windows_except(app, &window_indices)?;

    for index in window_indices {
        let monitor_position = monitor_positions.get(index).copied();
        show_reminder_window(
            app,
            &reminder_window_label(index),
            settings,
            monitor_position,
        )?;
    }
    Ok(())
}

/// 非全屏只需一个小提醒窗；全屏则一个显示器对应一个窗口。`max(1)` 使得显示器枚举失败
/// 时仍可弹出可见提醒，而不会因为少见的系统查询错误静默错过整轮休息。
fn target_window_indices(fullscreen: bool, monitor_count: usize) -> Vec<usize> {
    if fullscreen {
        (0..monitor_count.max(1)).collect()
    } else {
        vec![0]
    }
}

fn reminder_window_label(index: usize) -> String {
    format!("{BREAK_WINDOW_PREFIX}{index}")
}

fn is_reminder_window_label(label: &str) -> bool {
    label.starts_with(BREAK_WINDOW_PREFIX)
}

fn hide_all_reminder_windows(app: &AppHandle) -> Result<(), String> {
    for (label, window) in app.webview_windows() {
        if is_reminder_window_label(&label) {
            window.hide().map_err(|error| error.to_string())?;
        }
    }
    Ok(())
}

fn hide_windows_except(app: &AppHandle, target_indices: &[usize]) -> Result<(), String> {
    for (label, window) in app.webview_windows() {
        if is_reminder_window_label(&label)
            && !target_indices
                .iter()
                .any(|index| label == reminder_window_label(*index))
        {
            // 显示器拔出或关闭全屏时只隐藏多余窗口，不直接销毁 WebView。这样下一轮再次
            // 开启全屏可以快速恢复，并避免关闭过程中打断正在提交的“开始休息”动作。
            window.hide().map_err(|error| error.to_string())?;
        }
    }
    Ok(())
}

fn show_reminder_window(
    app: &AppHandle,
    label: &str,
    settings: &Settings,
    monitor_position: Option<(i32, i32)>,
) -> Result<(), String> {
    let window = match app.get_webview_window(label) {
        Some(window) => window,
        None => WebviewWindowBuilder::new(
            app,
            label,
            // 使用查询参数而非前端自行猜测窗口标签，开发环境和安装包都会命中同一 Vue 入口。
            WebviewUrl::App("index.html?reminderWindow=break".into()),
        )
        .title("202020Reminder")
        .inner_size(560.0, 390.0)
        .min_inner_size(420.0, 320.0)
        .resizable(false)
        .always_on_top(settings.always_on_top || settings.enable_fullscreen)
        .skip_taskbar(true)
        // 先在不可见状态完成物理坐标和全屏设置，避免副显示器短暂闪出主显示器窗口。
        .visible(false)
        .build()
        .map_err(|error| error.to_string())?,
    };
    if let Some((x, y)) = monitor_position {
        window
            .set_position(PhysicalPosition::new(x, y))
            .map_err(|error| error.to_string())?;
    }
    // 全屏优先级与 Python 版一致；开启后该窗口覆盖其对应显示器，而不额外显示小弹窗。
    window
        .set_fullscreen(settings.enable_fullscreen)
        .map_err(|error| error.to_string())?;
    window
        .set_always_on_top(settings.always_on_top || settings.enable_fullscreen)
        .map_err(|error| error.to_string())?;
    window.show().map_err(|error| error.to_string())?;
    window.set_focus().map_err(|error| error.to_string())?;
    Ok(())
}

fn should_show(snapshot: &TimerSnapshot, settings: &Settings) -> bool {
    matches!(
        snapshot.current_phase,
        TimerPhase::WaitingBreakConfirmation | TimerPhase::Resting
    ) && (settings.enable_popup || settings.enable_fullscreen)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::timer::TimerEngine;
    use chrono::{TimeZone, Utc};

    #[test]
    fn only_break_phases_request_a_reminder_window() {
        let now = Utc.with_ymd_and_hms(2026, 8, 1, 8, 0, 0).unwrap();
        let mut timer = TimerEngine::new(10, 20);
        timer.start_or_resume(now).unwrap();
        let settings = Settings::default();
        let focusing = timer.snapshot(now);
        assert!(!should_show(&focusing, &settings));

        timer.request_break(now).unwrap();
        let due = timer.snapshot(now);
        assert!(should_show(&due, &settings));
    }

    #[test]
    fn fullscreen_targets_every_monitor_and_has_a_visible_fallback() {
        assert_eq!(target_window_indices(false, 3), vec![0]);
        assert_eq!(target_window_indices(true, 3), vec![0, 1, 2]);
        assert_eq!(target_window_indices(true, 0), vec![0]);
        assert!(is_reminder_window_label("break-reminder-2"));
        assert!(!is_reminder_window_label("main"));
    }
}
