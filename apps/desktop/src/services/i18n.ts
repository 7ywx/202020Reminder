import { ref } from "vue";
import type { Language } from "../types/reminder";

type Values = Record<string, string | number>;

/**
 * 迁移期使用项目内最小词典，而非引入完整国际化框架。旧版只支持简体中文和英语，
 * 这里保留相同范围；未知 key 回显自身，避免翻译缺失时出现空白关键操作。
 */
const messages = {
  brand: ["202020Reminder", "202020Reminder"],
  timer: ["计时器", "Timer"], stats: ["统计", "Statistics"], settings: ["设置", "Settings"],
  trayRunning: ["托盘运行中", "Running in tray"],
  waitingStart: ["等待开始", "Waiting to start"], focusing: ["正在专注", "Focusing"],
  paused: ["已暂停", "Paused"], due: ["需要休息", "Time for a break"], resting: ["正在休息", "Resting"],
  today: ["今天", "Today"], completedCycles: ["完成轮次", "Completed cycles"], currentStatus: ["当前状态", "Current status"],
  nextReminder: ["下一提醒", "Next reminder"], scheduled: ["已安排", "Scheduled"], notScheduled: ["未安排", "Not scheduled"],
  trayNote: ["关闭窗口会隐藏到托盘，计时由 Rust 后端继续管理。", "Closing the window hides it to the tray; Rust keeps the timer running."],
  loading: ["正在读取本地提醒状态…", "Reading local reminder state…"],
  ready: ["准备开始", "Ready"], focusIn: ["专注中", "Focusing"], breakDue: ["该休息了", "Time to rest"],
  rule: ["每 {workMinutes} 分钟望向 {distanceText}，让眼睛休息 {breakSeconds} 秒。", "Every {workMinutes} minutes, look at {distanceText} and rest your eyes for {breakSeconds} seconds."],
  start: ["开始", "Start"], pause: ["暂停", "Pause"], reset: ["重置", "Reset"], breakNow: ["立即休息", "Break now"],
  startBreak: ["开始休息", "Start break"], snooze: ["{minutes} 分钟后提醒", "Remind me in {minutes} minutes"], skip: ["跳过本次", "Skip this break"],
  breakHeading: ["现在请让眼睛休息一下", "It is time to rest your eyes"], restingHeading: ["请保持放松", "Keep resting your eyes"], completeBreak: ["我已休息完毕", "I'm done"], breakEnded: ["本次休息已结束，可以关闭此窗口。", "This break has ended. You can close this window."],
  back: ["返回", "Back"], backToTimer: ["返回计时器", "Back to timer"], settingsTitle: ["设置", "Settings"], settingsNote: ["修改后将由 Rust 保存；计时状态不会由此表单接管。", "Rust saves these changes; this form never owns timer state."],
  reminderRule: ["提醒规则", "Reminder rules"], focusDuration: ["专注时长（分钟）", "Focus duration (minutes)"],
  breakDuration: ["休息时长（秒）", "Break duration (seconds)"], snoozeDuration: ["稍后提醒（分钟）", "Snooze (minutes)"], distance: ["距离提示", "Distance prompt"],
  reminderMethods: ["提醒方式", "Reminder methods"], notification: ["系统通知", "System notifications"],
  requestPermission: ["检查并请求通知权限", "Check and request notification permission"], popup: ["弹窗提醒", "Popup reminder"], fullscreen: ["全屏提醒", "Fullscreen reminder"], sound: ["提示音", "Sound"],
  systemAppearance: ["系统与外观", "System and appearance"], startup: ["开机启动", "Start with Windows"], startPaused: ["启动后先等待点击开始", "Wait for Start after launch"], alwaysOnTop: ["提醒窗口置顶", "Keep reminder windows on top"], idlePause: ["闲置时自动暂停", "Pause when idle"], autoResume: ["回来操作电脑时自动继续", "Resume when activity returns"], idleThreshold: ["闲置阈值（分钟）", "Idle threshold (minutes)"], fullscreenDefer: ["全屏应用中到点时暂缓弹窗", "Defer popups during fullscreen apps"], theme: ["主题", "Theme"], system: ["跟随系统", "System"], light: ["浅色", "Light"], dark: ["深色", "Dark"], language: ["语言", "Language"], save: ["保存设置", "Save settings"],
  previewPermission: ["浏览器预览不会请求 Windows 通知权限。", "Browser preview cannot request Windows notification permission."], permissionGranted: ["通知权限已允许。", "Notification permission is allowed."], permissionDenied: ["通知权限未允许；到期时不会显示系统通知。", "Notification permission is not allowed; due reminders will not show system notifications."], permissionFailed: ["无法请求通知权限：{message}", "Could not request notification permission: {message}"],
  support: ["关于与支持", "About and support"], about: ["关于应用", "About"], aboutText: ["202020Reminder v{version}：帮助你按 20-20-20 规则安排用眼休息。所有计时和统计仅保存在本机。", "202020Reminder v{version}: a local 20-20-20 eye-break reminder. Timer state and statistics stay on this device."], checkUpdates: ["检查更新", "Check for updates"], exportingDiagnostics: ["正在导出诊断…", "Exporting diagnostics…"], exportDiagnostics: ["导出本地诊断", "Export local diagnostics"], browserExport: ["浏览器预览不会写入诊断文件。", "Browser preview does not write a diagnostics file."], diagnosticsSaved: ["诊断文件已保存到：{path}", "Diagnostics saved to: {path}"], dismissNotice: ["关闭提示", "Dismiss notice"], updateChecking: ["正在检查更新…", "Checking for updates…"], updateAvailable: ["发现新版本 {latest}（当前 {current}）。", "Version {latest} is available (current: {current})."], updateCurrent: ["当前已是最新版本（{current}）。", "You are up to date ({current})."], updateDevelopment: ["当前版本 {current} 高于已发布版本 {latest}。", "Current version {current} is newer than released {latest}."], updateFailedNetwork: ["无法连接更新服务，请检查网络后重试。", "Could not reach the update service. Try again after checking your connection."], updateFailedRateLimit: ["更新服务暂时限制了请求，请稍后再试。", "The update service is temporarily rate-limiting requests."], updateFailedNotFound: ["尚未找到正式发布版本。", "No stable release was found."], updateFailedInvalid: ["更新服务返回的数据无效。", "The update service returned invalid data."], openDownload: ["打开下载页面", "Open download page"],
  todayStats: ["今日统计", "Today’s statistics"], localOnly: ["{date} · 数据仅保存在本机", "{date} · Stored locally only"], focusTime: ["专注时间", "Focus time"], completedBreaks: ["完成休息", "Completed breaks"], skippedBreaks: ["跳过休息", "Skipped breaks"], snoozed: ["稍后提醒", "Snoozed reminders"], completionRate: ["完成率", "Completion rate"], restTime: ["休息时长", "Rest time"], hoursMinutes: ["{hours} 小时 {minutes} 分钟", "{hours} h {minutes} min"], statsNote: ["统计按本地日期与整点分桶；窗口隐藏或界面卡顿不会让前端自行推算专注时间。", "Statistics use local day and hour buckets; hidden or stalled UI never estimates focus time on its own."],
  day: ["日", "Day"], week: ["周", "Week"], previousPeriod: ["上一周期", "Previous period"], nextPeriod: ["下一周期", "Next period"], currentPeriod: ["回到当前", "Current period"], weeklyStats: ["本周统计", "Weekly statistics"], dailyTrend: ["每日专注趋势", "Daily focus trend"], completedTrend: ["完成休息", "Completed breaks"], noPeriodData: ["所选周期还没有统计记录。", "No statistics have been recorded for this period."], longestFocus: ["最长连续专注", "Longest focus session"], pace: ["每两小时完成", "Completed per two hours"], rangeLoadFailed: ["无法读取该统计周期。", "Could not load this statistics period."],
} as const;

const activeLanguage = ref<Language>("zh_CN");

export function setLanguage(language: Language): void {
  activeLanguage.value = language;
  document.documentElement.lang = language === "en" ? "en" : "zh-CN";
}

export function t(key: keyof typeof messages, values: Values = {}): string {
  const template = messages[key][activeLanguage.value === "en" ? 1 : 0];
  return template.replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? `{${name}}`));
}
