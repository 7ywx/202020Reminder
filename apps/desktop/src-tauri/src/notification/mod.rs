use chrono::{DateTime, Utc};
use tauri::AppHandle;
use tauri_plugin_notification::NotificationExt;

use crate::{
    storage::{Language, Settings},
    timer::{TimerEngine, TimerPhase},
};

/// 在到期状态下发送一次原生通知。Windows 仅在已安装包中显示正式应用名称和图标，
/// 因此开发模式的系统通知外观不能代替安装包验收。
pub fn notify_due_once(
    app: &AppHandle,
    timer: &mut TimerEngine,
    settings: &Settings,
    now: DateTime<Utc>,
) -> Result<(), String> {
    if !settings.enable_notifications || timer.phase() != TimerPhase::WaitingBreakConfirmation {
        return Ok(());
    }
    let id = format!("cycle-{}-break-due", timer.current_cycle());
    if timer.last_notification_id() == Some(id.as_str()) {
        return Ok(());
    }
    let (title, body) = due_notification_text(
        settings.language.clone(),
        &settings.distance_text,
        settings.break_seconds,
    );
    app.notification()
        .builder()
        .title(title)
        .body(body)
        .show()
        .map_err(|error| error.to_string())?;
    // 只有操作系统接受通知后才写去重标记；失败不会伪装成“已提醒”。调度器会在下一轮重试。
    timer.mark_notification_sent(id, now);
    Ok(())
}

/// 通知由原生系统展示，不能依赖 Vue 词典。它与托盘一样读取已保存语言，避免设置改为英语
/// 后到期通知仍固定为中文；距离和秒数继续使用用户配置，绝不改变既有提醒规则。
fn due_notification_text(
    language: Language,
    distance: &str,
    break_seconds: i64,
) -> (String, String) {
    match language {
        Language::En => (
            "202020Reminder: Time for a break".into(),
            format!("Look at something {distance} away and rest for {break_seconds} seconds."),
        ),
        Language::ZhCn => (
            "202020Reminder：该休息了".into(),
            format!("请看向{distance}，休息 {break_seconds} 秒。"),
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::due_notification_text;
    use crate::storage::Language;

    #[test]
    fn due_notification_uses_the_saved_language_without_changing_rule_values() {
        let (title, body) = due_notification_text(Language::ZhCn, "6米以外", 20);
        assert_eq!(title, "202020Reminder：该休息了");
        assert_eq!(body, "请看向6米以外，休息 20 秒。");

        let (title, body) = due_notification_text(Language::En, "20 feet", 45);
        assert_eq!(title, "202020Reminder: Time for a break");
        assert_eq!(
            body,
            "Look at something 20 feet away and rest for 45 seconds."
        );
    }
}
