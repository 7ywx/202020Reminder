mod break_window;
mod commands;
mod diagnostics;
mod error;
mod migration;
mod notification;
mod sound;
mod stats;
mod storage;
mod system_activity;
mod timer;
mod tray;

use std::{sync::atomic::Ordering, time::Duration};

use commands::{advance_and_emit, apply_system_activity, AppState};
use tauri::{Manager, WindowEvent};

fn app_data_dir(app: &tauri::App) -> Result<std::path::PathBuf, Box<dyn std::error::Error>> {
    Ok(app.path().app_data_dir()?)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // 单实例必须第一个注册，以免后续插件先初始化第二套计时器。
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            None::<Vec<&str>>,
        ))
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let directory = app_data_dir(app)?;
            migration::migrate_legacy_data(&directory)?;
            let settings =
                storage::load_settings(&directory.join("settings.json")).unwrap_or_default();
            let stats = stats::StatsRepository::load(directory.join("stats.json"))?;
            app.manage(AppState::new(settings, stats, directory));
            tray::install(app)?;
            // 非暂停启动时，不能让托盘在第一秒仍显示“等待开始”。
            if let Some(state) = app.try_state::<AppState>() {
                let snapshot = state
                    .timer
                    .lock()
                    .map_err(|_| std::io::Error::other("计时器锁已中毒"))?
                    .snapshot(chrono::Utc::now());
                tray::sync_status(app.handle(), &snapshot);
                let settings = state
                    .settings
                    .lock()
                    .map_err(|_| std::io::Error::other("设置锁已中毒"))?
                    .clone();
                break_window::schedule_sync(app.handle().clone(), snapshot, settings);
            }

            // 调度器只推进 Rust 状态机并在阶段变化时发事件；不会把每秒数字经 IPC 推到 Vue。
            let handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                let mut last_activity_poll = std::time::Instant::now();
                loop {
                    tokio::time::sleep(Duration::from_secs(1)).await;
                    if let Some(state) = handle.try_state::<AppState>() {
                        let _ = advance_and_emit(&handle, &state);
                        if last_activity_poll.elapsed() >= Duration::from_secs(5) {
                            // 超过 15 秒才判为睡眠恢复，普通调度抖动不会误暂停专注。
                            let resumed_from_sleep =
                                last_activity_poll.elapsed() >= Duration::from_secs(15);
                            last_activity_poll = std::time::Instant::now();
                            let _ = apply_system_activity(
                                &handle,
                                &state,
                                system_activity::poll(resumed_from_sleep),
                            );
                        }
                    }
                }
            });
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if let Some(state) = window.app_handle().try_state::<AppState>() {
                    if !state.flags.exit_requested.load(Ordering::SeqCst) {
                        api.prevent_close();
                        let _ = window.hide();
                    }
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_timer_state,
            commands::get_settings,
            commands::get_period_summary,
            commands::get_stats_range,
            commands::start_or_resume,
            commands::pause,
            commands::pause_for,
            commands::reset,
            commands::request_break,
            commands::begin_break,
            commands::complete_break,
            commands::skip_break,
            commands::snooze,
            commands::update_settings,
            commands::export_diagnostics,
            commands::open_release_page,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
