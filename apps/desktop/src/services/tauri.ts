import { invoke } from "@tauri-apps/api/core";
import { getVersion } from "@tauri-apps/api/app";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";
import type { PeriodSummary, Settings, StatsRange, TimerSnapshot } from "../types/reminder";

const initialSettings: Settings = {
  configVersion: 4, workMinutes: 20, breakSeconds: 20, distanceText: "20英尺/约6米以外",
  enableSound: true, enableNotifications: true, enablePopup: true, enableFullscreen: false,
  alwaysOnTop: true, startPaused: true, startOnBoot: false, snoozeMinutes: 1,
  autoPauseIdle: true, idleMinutes: 5, autoResumeIdle: true, deferInFullscreen: true,
  theme: "system", language: "zh_CN",
};

let mockSettings = { ...initialSettings };
let mockState: TimerSnapshot = {
  currentState: "idle", currentPhase: "idle", startedAt: null, targetEndAt: null, pausedAt: null,
  accumulatedPausedDurationSeconds: 0, currentCycle: 0, nextReminderAt: null, lastNotificationAt: null,
  lastNotificationId: null, pauseReason: null, remainingSeconds: initialSettings.workMinutes * 60,
  lastFocusSeconds: 0,
};
const emptySummary: PeriodSummary = {
  totalFocusSeconds: 0, completedBreaks: 0, skippedBreaks: 0, snoozedBreaks: 0,
  totalRestSeconds: 0, longestFocusSeconds: 0, completionRate: 0, completedPerTwoHours: 0,
};
const emptyStatsRange: StatsRange = { summary: emptySummary, days: [] };

function inTauri(): boolean {
  return "__TAURI_INTERNALS__" in window;
}

function mockSnapshot(phase: TimerSnapshot["currentPhase"], remainingSeconds: number): TimerSnapshot {
  const target = phase === "focusing" || phase === "resting" ? new Date(Date.now() + remainingSeconds * 1000).toISOString() : null;
  mockState = { ...mockState, currentState: phase, currentPhase: phase, remainingSeconds, targetEndAt: target, pausedAt: phase === "paused" ? new Date().toISOString() : null };
  return mockState;
}

/** 开发浏览器预览使用本地模拟；打包应用始终调用 Rust command，避免前端成为计时真值。 */
export const reminderApi = {
  async getTimerState(): Promise<TimerSnapshot> { return inTauri() ? invoke("get_timer_state") : mockState; },
  async getSettings(): Promise<Settings> { return inTauri() ? invoke("get_settings") : mockSettings; },
  // 浏览器预览没有 Tauri 的 app API；使用当前发布版本作为只读回退，避免更新检查
  // 将预览环境误报为旧版本。正式安装包始终读取 tauri.conf.json 中的真实版本。
  async getAppVersion(): Promise<string> { return inTauri() ? getVersion() : "1.0.0"; },
  async getPeriodSummary(start: string, end: string): Promise<PeriodSummary> {
    return inTauri() ? invoke("get_period_summary", { start, end }) : emptySummary;
  },
  async getStatsRange(start: string, end: string): Promise<StatsRange> {
    return inTauri() ? invoke("get_stats_range", { start, end }) : { ...emptyStatsRange, days: createEmptyDays(start, end) };
  },
  async startOrResume(): Promise<TimerSnapshot> { return inTauri() ? invoke("start_or_resume") : mockSnapshot("focusing", mockState.remainingSeconds); },
  async pause(): Promise<TimerSnapshot> { return inTauri() ? invoke("pause") : mockSnapshot("paused", mockState.remainingSeconds); },
  /** 临时暂停与托盘 30/60/120 分钟命令共用 Rust 实现；浏览器仅模拟暂停，不伪造后台恢复。 */
  async pauseFor(minutes: number): Promise<TimerSnapshot> { return inTauri() ? invoke("pause_for", { minutes }) : mockSnapshot("paused", mockState.remainingSeconds); },
  async reset(start: boolean): Promise<TimerSnapshot> { return inTauri() ? invoke("reset", { start }) : mockSnapshot(start ? "focusing" : "paused", mockSettings.workMinutes * 60); },
  async requestBreak(): Promise<TimerSnapshot> { return inTauri() ? invoke("request_break") : mockSnapshot("waitingBreakConfirmation", mockState.remainingSeconds); },
  async beginBreak(): Promise<TimerSnapshot> { return inTauri() ? invoke("begin_break") : mockSnapshot("resting", mockSettings.breakSeconds); },
  async completeBreak(): Promise<TimerSnapshot> { return inTauri() ? invoke("complete_break") : mockSnapshot("paused", mockSettings.workMinutes * 60); },
  async skipBreak(): Promise<TimerSnapshot> { return inTauri() ? invoke("skip_break") : mockSnapshot("focusing", mockSettings.workMinutes * 60); },
  async snooze(minutes: number): Promise<TimerSnapshot> { return inTauri() ? invoke("snooze", { minutes }) : mockSnapshot("focusing", minutes * 60); },
  async updateSettings(settings: Settings): Promise<Settings> {
    if (inTauri()) return invoke("update_settings", { settings });
    mockSettings = { ...settings };
    return mockSettings;
  },
  async exportDiagnostics(): Promise<string> { return inTauri() ? invoke("export_diagnostics") : "浏览器预览不会写入诊断文件。"; },
  async openReleasePage(url: string): Promise<void> { if (inTauri()) await invoke("open_release_page", { url }); },
  async onTimerChanged(handler: (state: TimerSnapshot) => void): Promise<UnlistenFn> {
    return inTauri() ? listen<TimerSnapshot>("timer-state-changed", (event) => handler(event.payload)) : () => undefined;
  },
  async onNavigateToSettings(handler: () => void): Promise<UnlistenFn> {
    return inTauri() ? listen("navigate-to-settings", handler) : () => undefined;
  },
  async onNavigateToStats(handler: () => void): Promise<UnlistenFn> {
    return inTauri() ? listen("navigate-to-stats", handler) : () => undefined;
  },
  async onShowAbout(handler: () => void): Promise<UnlistenFn> {
    return inTauri() ? listen("show-about", handler) : () => undefined;
  },
  async onDiagnosticsExported(handler: (path: string) => void): Promise<UnlistenFn> {
    return inTauri() ? listen<string>("diagnostics-exported", (event) => handler(event.payload)) : () => undefined;
  },
  /** Rust 系统集成无法通过 command 返回时，仍以统一事件让页面提供可见错误反馈。 */
  async onSystemError(handler: (message: string) => void): Promise<UnlistenFn> {
    if (!inTauri()) return () => undefined;
    const unlistenTray = await listen<string>("tray-action-error", (event) => handler(event.payload));
    const unlistenNotification = await listen<string>("notification-error", (event) => handler(event.payload));
    const unlistenReminderWindow = await listen<string>("reminder-window-error", (event) => handler(event.payload));
    return () => { unlistenTray(); unlistenNotification(); unlistenReminderWindow(); };
  },
};

/** 浏览器预览只补齐日期轴；真实历史记录始终由 Rust 统计仓储返回。 */
function createEmptyDays(start: string, end: string): StatsRange["days"] {
  const days: StatsRange["days"] = [];
  const cursor = new Date(`${start}T00:00:00`);
  const final = new Date(`${end}T00:00:00`);
  while (cursor <= final && days.length < 31) {
    days.push({ date: cursor.toLocaleDateString("en-CA"), totalFocusSeconds: 0, completedBreaks: 0, skippedBreaks: 0, snoozedBreaks: 0, totalRestSeconds: 0, longestFocusSeconds: 0 });
    cursor.setDate(cursor.getDate() + 1);
  }
  return days;
}
