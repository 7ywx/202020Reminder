export type TimerPhase = "idle" | "focusing" | "paused" | "waitingBreakConfirmation" | "resting";
export type PauseReason = "manual" | "timed" | "idle" | "locked" | "sleep";
export type Theme = "system" | "light" | "dark";
export type Language = "zh_CN" | "en";

export interface TimerSnapshot {
  currentState: TimerPhase;
  currentPhase: TimerPhase;
  startedAt: string | null;
  targetEndAt: string | null;
  pausedAt: string | null;
  accumulatedPausedDurationSeconds: number;
  currentCycle: number;
  nextReminderAt: string | null;
  lastNotificationAt: string | null;
  lastNotificationId: string | null;
  pauseReason: PauseReason | null;
  remainingSeconds: number;
  lastFocusSeconds: number;
}

export interface Settings {
  configVersion: number;
  workMinutes: number;
  breakSeconds: number;
  distanceText: string;
  enableSound: boolean;
  enableNotifications: boolean;
  enablePopup: boolean;
  enableFullscreen: boolean;
  alwaysOnTop: boolean;
  startPaused: boolean;
  startOnBoot: boolean;
  snoozeMinutes: number;
  autoPauseIdle: boolean;
  idleMinutes: number;
  autoResumeIdle: boolean;
  deferInFullscreen: boolean;
  theme: Theme;
  language: Language;
}

export interface CommandError {
  code: string;
  message: string;
}

/** 与 Rust `PeriodSummary` 一一对应；仪表板只读，不参与计时状态判断。 */
export interface PeriodSummary {
  totalFocusSeconds: number;
  completedBreaks: number;
  skippedBreaks: number;
  snoozedBreaks: number;
  totalRestSeconds: number;
  longestFocusSeconds: number;
  completionRate: number;
  completedPerTwoHours: number;
}

export interface DailySummary {
  date: string;
  totalFocusSeconds: number;
  completedBreaks: number;
  skippedBreaks: number;
  snoozedBreaks: number;
  totalRestSeconds: number;
  longestFocusSeconds: number;
}

export interface StatsRange {
  summary: PeriodSummary;
  days: DailySummary[];
}
