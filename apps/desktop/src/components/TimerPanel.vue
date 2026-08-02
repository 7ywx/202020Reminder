<script setup lang="ts">
import { computed } from "vue";
import AppIcon from "./AppIcon.vue";
import type { TimerPhase } from "../types/reminder";
import { t } from "../services/i18n";

const props = defineProps<{ phase: TimerPhase; remainingSeconds: number; distanceText: string; workMinutes: number; breakSeconds: number; snoozeMinutes: number }>();
const emit = defineEmits<{ start: []; beginBreak: []; pause: []; reset: []; requestBreak: []; skip: []; snooze: [minutes: number] }>();

const phaseText = computed(() => ({ idle: t("ready"), focusing: t("focusIn"), paused: t("paused"), waitingBreakConfirmation: t("breakDue"), resting: t("resting") })[props.phase]);
const timeText = computed(() => `${String(Math.floor(props.remainingSeconds / 60)).padStart(2, "0")}:${String(props.remainingSeconds % 60).padStart(2, "0")}`);
const primaryText = computed(() => props.phase === "waitingBreakConfirmation" ? t("startBreak") : props.phase === "paused" || props.phase === "idle" ? t("start") : t("pause"));
function primary(): void { if (props.phase === "focusing") emit("pause"); else emit("start"); }
</script>

<template>
  <section class="timer-panel" aria-live="polite">
    <p class="phase">{{ phaseText }}</p>
    <time class="countdown" :datetime="`PT${remainingSeconds}S`">{{ timeText }}</time>
    <p class="rule">{{ t('rule', { workMinutes, distanceText, breakSeconds }) }}</p>
    <div v-if="phase === 'waitingBreakConfirmation'" class="break-choice">
      <button class="primary-action" type="button" @click="emit('beginBreak')"><AppIcon />{{ t('startBreak') }}</button>
      <button class="quiet-action" type="button" @click="emit('snooze', snoozeMinutes)">{{ t('snooze', { minutes: snoozeMinutes }) }}</button>
      <button class="text-action" type="button" @click="emit('skip')">{{ t('skip') }}</button>
    </div>
    <div v-else class="actions">
      <button class="primary-action" type="button" @click="primary"><AppIcon />{{ primaryText }}</button>
      <button class="quiet-action" type="button" :disabled="phase === 'resting'" @click="emit('reset')">{{ t('reset') }}</button>
      <button class="text-action" type="button" :disabled="phase === 'resting'" @click="emit('requestBreak')">{{ t('breakNow') }}</button>
    </div>
  </section>
</template>

<style scoped>
.timer-panel { display: grid; align-content: center; justify-items: center; min-width: 0; padding: clamp(1.5rem, 5vw, 4rem); text-align: center; }
.phase { margin: 0; color: var(--text-muted); font-size: 1rem; font-weight: 650; letter-spacing: .04em; }
.countdown { margin: .5rem 0; color: var(--text-main); font-size: clamp(4.5rem, 13vw, 9.5rem); font-variant-numeric: tabular-nums; font-weight: 680; letter-spacing: -.07em; line-height: 1; }
.rule { max-width: 34rem; color: var(--text-muted); line-height: 1.65; }
.actions,.break-choice { display: flex; flex-wrap: wrap; justify-content: center; gap: .7rem; margin-top: 1.75rem; }
button { min-height: 2.85rem; border-radius: .65rem; border: 1px solid var(--border); font: inherit; font-weight: 650; cursor: pointer; }
button:focus-visible { outline: 3px solid var(--focus); outline-offset: 3px; }
button:disabled { cursor: not-allowed; opacity: .45; }
.primary-action { display: inline-flex; align-items: center; justify-content: center; gap: .55rem; min-width: 10rem; border-color: var(--accent); background: var(--accent); color: #fff; padding: .65rem 1.25rem; }
.quiet-action { background: var(--surface); color: var(--text-main); padding: .65rem 1.25rem; }
.text-action { border-color: transparent; background: transparent; color: var(--text-muted); padding: .65rem .7rem; }
@media (max-width: 760px) { .timer-panel { padding: 2rem 1rem; } .actions,.break-choice { max-width: 22rem; } }
</style>
