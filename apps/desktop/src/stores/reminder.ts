import { computed, ref } from "vue";
import { defineStore } from "pinia";
import { reminderApi } from "../services/tauri";
import type { Settings, TimerSnapshot } from "../types/reminder";

export const useReminderStore = defineStore("reminder", () => {
  const snapshot = ref<TimerSnapshot | null>(null);
  const settings = ref<Settings | null>(null);
  const error = ref<string | null>(null);
  const ready = ref(false);
  const now = ref(Date.now());
  let stopListening: (() => void) | null = null;
  let stopSystemErrors: (() => void) | null = null;
  let displayTicker: number | null = null;

  const remainingSeconds = computed(() => {
    const state = snapshot.value;
    if (!state) return 0;
    if (!state.targetEndAt) return state.remainingSeconds;
    return Math.max(0, Math.ceil((Date.parse(state.targetEndAt) - now.value) / 1000));
  });

  async function run(operation: () => Promise<TimerSnapshot>): Promise<void> {
    try {
      snapshot.value = await operation();
      // command 返回的绝对目标时间刚由 Rust 写入。若沿用上一个一秒 tick 的 `now`，
      // `Math.ceil` 会在新休息刚开始时短暂显示多一秒（例如 20 秒显示成 21 秒）。
      // 立即校准只影响显示，不会让前端成为任何计时真值来源。
      now.value = Date.now();
      error.value = null;
    }
    catch (reason) { error.value = reason instanceof Error ? reason.message : "操作失败，请重试。"; }
  }

  async function initialise(): Promise<void> {
    try {
      [snapshot.value, settings.value] = await Promise.all([reminderApi.getTimerState(), reminderApi.getSettings()]);
      stopListening = await reminderApi.onTimerChanged((state) => {
        snapshot.value = state;
        // 状态事件可能来自托盘或独立提醒窗口；同样同步显示基准，保证所有窗口首帧一致。
        now.value = Date.now();
      });
      stopSystemErrors = await reminderApi.onSystemError((message) => { error.value = message; });
      displayTicker = window.setInterval(() => { now.value = Date.now(); }, 1000);
      ready.value = true;
    } catch (reason) { error.value = reason instanceof Error ? reason.message : "无法读取应用状态。"; }
  }

  function dispose(): void { stopListening?.(); stopSystemErrors?.(); if (displayTicker !== null) window.clearInterval(displayTicker); }
  async function saveSettings(next: Settings): Promise<void> { try { settings.value = await reminderApi.updateSettings(next); error.value = null; } catch (reason) { error.value = reason instanceof Error ? reason.message : "无法保存设置。"; } }

  return { snapshot, settings, error, ready, remainingSeconds, initialise, dispose, saveSettings, startOrResume: () => run(reminderApi.startOrResume), pause: () => run(reminderApi.pause), pauseFor: (minutes: number) => run(() => reminderApi.pauseFor(minutes)), reset: (start: boolean) => run(() => reminderApi.reset(start)), requestBreak: () => run(reminderApi.requestBreak), beginBreak: () => run(reminderApi.beginBreak), completeBreak: () => run(reminderApi.completeBreak), skipBreak: () => run(reminderApi.skipBreak), snooze: (minutes: number) => run(() => reminderApi.snooze(minutes)) };
});
