use chrono::Local;
use serde_json::{json, Value};
use tauri::{AppHandle, Manager};

use crate::{
    commands::AppState, error::AppError, stats::PeriodSummary, storage::atomic_write,
    system_activity::ActivitySnapshot, timer::TimerSnapshot,
};

/// 生成仅供用户主动导出的本地诊断快照。导出内容刻意不包含任何实际文件路径、前台应用名或
/// 自定义距离文本；这些信息对排查计时状态没有必要，却可能泄露用户隐私。
pub fn export_to_downloads(app: &AppHandle, state: &AppState) -> Result<String, AppError> {
    let snapshot = state
        .timer
        .lock()
        .map_err(|_| AppError::Storage("计时器锁已中毒".into()))?
        .snapshot(chrono::Utc::now());
    let settings = state
        .settings
        .lock()
        .map_err(|_| AppError::Storage("设置锁已中毒".into()))?
        .clone();
    let activity = *state
        .activity
        .lock()
        .map_err(|_| AppError::Storage("系统活动锁已中毒".into()))?;
    let today = Local::now().date_naive();
    let summary = state
        .stats
        .lock()
        .map_err(|_| AppError::Storage("统计锁已中毒".into()))?
        .summary(today, today);
    let payload = build_payload(&snapshot, &settings, activity, &summary);
    let bytes = serde_json::to_vec_pretty(&payload)
        .map_err(|error| AppError::Storage(error.to_string()))?;

    // 下载目录不可用时退回应用数据目录；这比将诊断写到未知的当前工作目录更可预测。
    let directory = app
        .path()
        .download_dir()
        .unwrap_or_else(|_| state.data_dir.clone());
    let filename = format!(
        "202020Reminder-diagnostics-{}.json",
        Local::now().format("%Y%m%d-%H%M%S")
    );
    let destination = directory.join(filename);
    atomic_write(&destination, &bytes)?;
    Ok(destination.display().to_string())
}

fn build_payload(
    snapshot: &TimerSnapshot,
    settings: &crate::storage::Settings,
    activity: ActivitySnapshot,
    summary: &PeriodSummary,
) -> Value {
    let mut safe_settings = serde_json::to_value(settings).unwrap_or_else(|_| json!({}));
    if let Some(object) = safe_settings.as_object_mut() {
        // 与 Python 版完全一致：只保留“自定义”这一事实，不泄露用户输入的距离描述。
        object.insert(
            "distanceText".into(),
            Value::String(if settings.distance_text.is_empty() {
                "<empty>".into()
            } else {
                "<custom>".into()
            }),
        );
    }
    json!({
        "generatedAt": Local::now().to_rfc3339(),
        "application": { "version": env!("CARGO_PKG_VERSION") },
        "runtime": {
            "tauri": tauri::VERSION,
            "operatingSystem": std::env::consts::OS,
            "architecture": std::env::consts::ARCH,
        },
        "timer": snapshot,
        "activity": {
            "idleSeconds": activity.idle_seconds,
            "sessionLocked": activity.session_locked,
            "foregroundFullscreen": activity.foreground_fullscreen,
            "resumedFromSleep": activity.resumed_from_sleep,
        },
        "settings": safe_settings,
        "today": summary,
    })
}

#[cfg(test)]
mod tests {
    use super::build_payload;
    use crate::{
        stats::PeriodSummary, storage::Settings, system_activity::ActivitySnapshot,
        timer::TimerEngine,
    };
    use chrono::{TimeZone, Utc};

    #[test]
    fn diagnostics_redacts_custom_distance_text() {
        let now = Utc.with_ymd_and_hms(2026, 8, 1, 8, 0, 0).unwrap();
        let settings = Settings {
            distance_text: "用户的私有距离描述".into(),
            ..Settings::default()
        };
        let value = build_payload(
            &TimerEngine::new(60, 20).snapshot(now),
            &settings,
            ActivitySnapshot::default(),
            &PeriodSummary::default(),
        );

        assert_eq!(value["settings"]["distanceText"], "<custom>");
        assert!(!value.to_string().contains("用户的私有距离描述"));
    }
}
