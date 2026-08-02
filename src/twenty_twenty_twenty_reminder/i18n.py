from __future__ import annotations

from typing import Any

LANGUAGES = ("zh_CN", "en")

_MESSAGES: dict[str, tuple[str, str]] = {
    "countdown_placeholder": ("倒计时：--:--", "Countdown: --:--"),
    "start": ("开始", "Start"),
    "pause": ("暂停", "Pause"),
    "pause_for": ("暂停一段时间", "Pause for"),
    "pause_30": ("暂停30分钟", "Pause for 30 minutes"),
    "pause_60": ("暂停1小时", "Pause for 1 hour"),
    "pause_120": ("暂停2小时", "Pause for 2 hours"),
    "break_now": ("立即休息", "Break now"),
    "reset_timer": ("重置计时", "Reset timer"),
    "dashboard": ("控制面板/今日统计", "Dashboard / today"),
    "settings": ("设置", "Settings"),
    "save": ("保存", "Save"),
    "cancel": ("取消", "Cancel"),
    "more": ("更多", "More"),
    "diagnostics": ("导出诊断信息", "Export diagnostics"),
    "about": ("关于", "About"),
    "quit": ("退出", "Quit"),
    "break_countdown": ("休息倒计时：{seconds}s", "Break: {seconds}s"),
    "focus_due": ("用眼倒计时：00:00，请开始休息", "Focus: 00:00 — time for a break"),
    "focus_countdown": ("用眼倒计时：{time}", "Focus: {time}"),
    "tip_resting": ("{app}: 正在休息，还剩{seconds}秒", "{app}: resting, {seconds}s left"),
    "tip_due": ("{app}: 用眼时间已到，请开始休息", "{app}: focus period complete; start a break"),
    "tip_not_started": ("{app}: 未开始，点击开始进入计时", "{app}: not started; click Start"),
    "tip_paused": ("{app}: 已暂停，剩余{time}", "{app}: paused, {time} left"),
    "tip_running": ("{app}: 距离下次休息还有{time}", "{app}: next break in {time}"),
    "started_notice": ("已开始{minutes}分钟用眼计时。", "Started a {minutes}-minute focus timer."),
    "reminder_title": ("202020Reminder提醒", "202020Reminder"),
    "manual_break_message": (
        "手动休息：请看向{distance}，点击开始后休息{seconds}秒。",
        "Manual break: look at {distance}; rest for {seconds}s after starting.",
    ),
    "due_break_message": (
        "用眼时间到了：请看向{distance}，点击开始后休息{seconds}秒。",
        "Focus period complete: look at {distance}; rest for {seconds}s after starting.",
    ),
    "break_started": (
        "休息开始：请看向{distance}，保持{seconds}秒。",
        "Break started: look at {distance} for {seconds}s.",
    ),
    "completion_notice": (
        "休息完成！今天已完成{count}次，眼睛谢谢你的照顾。",
        "Break complete! You have completed {count} today.",
    ),
    "completion_title": ("休息完成", "Break complete"),
    "completion_heading": ("休息完成，做得很好！", "Break complete — nicely done!"),
    "completion_detail": (
        "今天已完成{count}次护眼休息。点击“开始下一轮”后，将重新进入{minutes}分钟用眼计时。",
        "You have completed {count} eye breaks today. Start the next {minutes}-minute focus round when ready.",
    ),
    "next_round": ("开始下一轮", "Start next round"),
    "stay_paused": ("先暂停", "Stay paused"),
    "timed_paused": (
        "已暂停{minutes}分钟；也可以随时从托盘提前继续。",
        "Paused for {minutes} minutes. You can resume early from the tray.",
    ),
    "timed_resumed": ("定时暂停已结束，用眼计时已继续。", "Timed pause ended; focus timer resumed."),
    "auto_resumed": (
        "检测到你已回来，已从“{reason}”状态继续计时。",
        "Welcome back. The timer resumed after {reason}.",
    ),
    "reason_sleep": ("系统休眠", "system sleep"),
    "reason_locked": ("系统锁屏", "session lock"),
    "reason_idle": ("电脑空闲", "idle time"),
    "fullscreen_deferred": (
        "检测到全屏应用，休息弹窗已暂缓；退出全屏后会再次提醒。",
        "A fullscreen app is active. The break popup will return after you exit fullscreen.",
    ),
    "saved": ("设置已保存。", "Settings saved."),
    "startup_failed_title": ("开机自启动设置失败", "Startup setting failed"),
    "saved_startup_failed": (
        "设置已保存，但开机自启动同步失败。",
        "Settings saved, but the startup option could not be synchronized.",
    ),
    "export_title": ("导出诊断信息", "Export diagnostics"),
    "json_files": ("JSON文件 (*.json)", "JSON files (*.json)"),
    "export_failed": ("导出失败", "Export failed"),
    "export_error": ("无法保存诊断信息：{error}", "Could not save diagnostics: {error}"),
    "exported": (
        "诊断信息已导出；文件不包含用户名、完整路径或前台应用名称。",
        "Diagnostics exported without usernames, full paths, or foreground app names.",
    ),
    "tray_unavailable": (
        "当前系统不支持系统托盘，程序无法常驻运行。",
        "The system tray is unavailable, so the app cannot stay running.",
    ),
    "continue": ("继续", "Resume"),
    "running": ("正在计时", "Running"),
    "start_timer": ("开始计时", "Start timer"),
    "pause_timer": ("暂停计时", "Pause timer"),
    "resume_timer": ("继续计时", "Resume timer"),
    "start_break_seconds": ("开始休息{seconds}秒", "Start {seconds}s break"),
    "prompt_title": ("用眼时间到了，准备休息一下", "Time to rest your eyes"),
    "prompt_tip": (
        "点击“开始休息”后，程序会进入{seconds}秒倒计时。请看向{distance}的物体，并让眼睛自然眨动。",
        "After starting, look at an object {distance} for {seconds} seconds and blink naturally.",
    ),
    "minutes_value": ("{minutes}分钟", "{minutes} min"),
    "snooze": ("稍后提醒", "Remind me later"),
    "skip_this": ("跳过本次", "Skip this break"),
    "confirmation_hint": (
        "确认开始后才会统计为休息，避免在你还没离开屏幕时误计时。",
        "The break is counted only after you confirm, preventing accidental rest time.",
    ),
    "resting_title": ("正在休息眼睛", "Resting your eyes"),
    "resting_tip": (
        "请看向{distance}的物体，慢慢眨眼，让眼睛放松。",
        "Look at an object {distance}, blink slowly, and let your eyes relax.",
    ),
    "done_early": ("我已完成", "I'm done"),
    "skip_break": ("跳过休息", "Skip break"),
    "done_hint": (
        "倒计时结束后会提示你开始下一轮 · 无登录、无广告、无跟踪",
        "You will be prompted for the next round · No login, ads, or tracking",
    ),
    "settings_title": ("202020Reminder设置", "202020Reminder settings"),
    "minutes_suffix": ("分钟", " min"),
    "seconds_suffix": ("秒", " s"),
    "sound_setting": ("休息开始/结束时播放提示音", "Play a sound when breaks start/end"),
    "notification_setting": ("右下角轻提示/系统托盘通知", "Show tray notifications"),
    "popup_setting": ("小弹窗置顶提醒", "Show a popup reminder"),
    "fullscreen_setting": ("全屏遮罩提醒", "Show fullscreen reminders"),
    "topmost_setting": ("提醒窗口置顶", "Keep reminder windows on top"),
    "start_paused_setting": ("启动后先等待点击开始", "Wait for Start after launch"),
    "startup_setting": ("开机时自动启动202020Reminder", "Start 202020Reminder with Windows"),
    "idle_pause_setting": ("空闲或锁屏时自动暂停用眼计时", "Pause while idle or locked"),
    "idle_resume_setting": ("回来操作电脑时自动继续", "Resume when activity returns"),
    "fullscreen_defer_setting": ("全屏应用中到点时暂缓弹窗", "Defer popups during fullscreen apps"),
    "theme_system": ("跟随系统", "System"),
    "theme_light": ("浅色", "Light"),
    "theme_dark": ("深色", "Dark"),
    "language_chinese": ("简体中文", "简体中文"),
    "language_english": ("English", "English"),
    "reminder_mode_tip": (
        "提醒方式可多选；若全部关闭，程序会自动保留“小弹窗置顶提醒”。",
        "Reminder modes can be combined. Popup reminders remain enabled if all modes are cleared.",
    ),
    "flow_tip": (
        "交互流程：开始计时 → 到点确认 → 休息倒计时 → 完成提示 → 下一轮。",
        "Flow: focus timer → confirm → break timer → completion → next round.",
    ),
    "focus_duration": ("用眼时长", "Focus duration"),
    "break_duration": ("休息时长", "Break duration"),
    "snooze_duration": ("稍后提醒", "Snooze"),
    "distance_prompt": ("眺望距离提示", "Distance prompt"),
    "idle_threshold": ("空闲判定", "Idle threshold"),
    "appearance": ("外观", "Appearance"),
    "language": ("语言", "Language"),
    "about_title": ("关于202020Reminder", "About 202020Reminder"),
    "about_text": (
        "202020Reminder是一款基于20-20-20法则的Windows护眼提醒工具。\n\n"
        "推荐流程：点击开始 → 自动计时 → 确认开始休息 → 完成休息 → 进入下一轮。\n"
        "支持右下角轻提示、小弹窗置顶和全屏遮罩三种提醒方式。\n"
        "开源、轻量、无广告、无登录、无数据收集。",
        "202020Reminder is a Windows eye-break reminder based on the 20-20-20 rule.\n\n"
        "Recommended flow: Start → focus timer → confirm break → complete break → next round.\n"
        "It supports tray notifications, popup reminders, and fullscreen overlays.\n"
        "Open source, lightweight, no ads, no login, and no data collection.",
    ),
    "dashboard_title": ("控制面板", "Dashboard"),
    "stats_heading": ("20-20-20 用眼与休息统计", "20-20-20 focus and break stats"),
    "local_data_subtitle": ("应用内计时数据 · 仅保存在本机", "In-app timer data · stored locally"),
    "focus_round": ("本轮用眼倒计时", "Current focus timer"),
    "day": ("日", "Day"),
    "week": ("周", "Week"),
    "previous_period": ("上一周期", "Previous period"),
    "next_period": ("下一周期", "Next period"),
    "today": ("回到今天", "Today"),
    "this_week": ("回到本周", "This week"),
    "hourly_chart": ("每小时用眼与休息执行", "Hourly focus and break activity"),
    "weekly_chart": ("每日完成次数与完成率", "Daily completions and completion rate"),
    "completed_breaks": ("已完成休息", "Completed breaks"),
    "skipped_breaks": ("跳过休息", "Skipped breaks"),
    "snoozed_reminders": ("稍后提醒", "Snoozed reminders"),
    "total_rest": ("累计休息", "Total rest"),
    "completion_rate": ("完成率", "Completion rate"),
    "longest_focus": ("最长连续用眼", "Longest focus"),
    "pace": ("平均每2小时完成", "Completed per 2 hours"),
    "total_focus": ("总用眼时长", "Total focus"),
    "minimize": ("最小化到任务栏", "Minimize"),
    "hide_to_tray": ("隐藏到托盘", "Hide to tray"),
    "status_resting": ("正在休息", "Resting"),
    "status_waiting": ("等待休息确认", "Waiting for break confirmation"),
    "status_not_started": ("未开始", "Not started"),
    "status_paused": ("已暂停", "Paused"),
    "status_running": ("运行中", "Running"),
    "next_resting": ("请看向远处，还剩 {seconds} 秒", "Look into the distance · {seconds}s left"),
    "next_waiting": (
        "本轮已到，请开始休息、稍后提醒或跳过本次",
        "Focus round complete — start, snooze, or skip the break",
    ),
    "next_not_started": (
        "点击开始，进入 {minutes} 分钟用眼计时",
        "Click Start for a {minutes}-minute focus timer",
    ),
    "next_paused": ("剩余 {time}，点击继续恢复计时", "{time} left · click Resume"),
    "next_running": ("距离下次休息还有 {time}", "Next break in {time}"),
    "break_timer": ("休息倒计时", "Break timer"),
    "resting_button": ("休息中", "Resting"),
    "no_period_data": (
        "这一时间范围还没有记录；启动用眼计时后，数据会自动出现在这里。",
        "No data in this period yet. Start the focus timer to record activity.",
    ),
    "no_analysis": (
        "暂无可分析数据。应用不会读取 Windows 全局屏幕使用时间。",
        "Not enough data yet. The app never reads Windows-wide screen time.",
    ),
    "hidden_notice": (
        "控制面板已隐藏到托盘，计时会继续运行。",
        "Dashboard hidden to the tray; the timer keeps running.",
    ),
    "check_updates": ("检查更新", "Check for updates"),
    "checking_updates": ("正在检查…", "Checking…"),
    "update_title": ("检查更新", "Check for updates"),
    "update_available": (
        "发现新版本 {latest}（当前版本 {current}）。",
        "Version {latest} is available (current: {current}).",
    ),
    "update_current": (
        "当前版本 {current} 已是最新版。",
        "Version {current} is up to date.",
    ),
    "update_development": (
        "当前版本 {current} 高于最新正式版 {latest}，正在使用开发版。",
        "Version {current} is newer than the latest release {latest}; this is a development build.",
    ),
    "update_failed_network": (
        "无法连接 GitHub，请检查网络后重试。",
        "Could not reach GitHub. Check your connection and try again.",
    ),
    "update_failed_rate_limit": (
        "GitHub 暂时限制了检查请求，请稍后再试。",
        "GitHub temporarily rate-limited update checks. Try again later.",
    ),
    "update_failed_not_found": (
        "暂未找到可用的正式发布版本。",
        "No published release is available yet.",
    ),
    "update_failed_invalid": (
        "GitHub 返回的版本信息无法识别，请稍后再试。",
        "GitHub returned update information that could not be understood.",
    ),
    "open_download_page": ("打开下载页", "Open download page"),
    "later": ("稍后", "Later"),
    "settings_tooltip": ("打开应用设置", "Open application settings"),
    "more_tooltip": ("更多应用工具", "More application tools"),
}


def text(key: str, language: str, **values: Any) -> str:
    try:
        zh, en = _MESSAGES[key]
    except KeyError as exc:
        raise KeyError(f"Unknown translation key: {key}") from exc
    template = en if language == "en" else zh
    return template.format(**values)
