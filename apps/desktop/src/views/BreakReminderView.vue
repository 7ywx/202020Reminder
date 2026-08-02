<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from "vue";
import { useReminderStore } from "../stores/reminder";
import { t } from "../services/i18n";

const store = useReminderStore();
const phaseText = computed(() => store.snapshot?.currentPhase === "resting" ? t("resting") : t("breakDue"));

onMounted(() => { void store.initialise(); });
onBeforeUnmount(() => { store.dispose(); });
</script>

<template>
  <main class="break-reminder" aria-live="assertive">
    <section v-if="!store.ready && !store.error" class="status">{{ t('loading') }}</section>
    <section v-else-if="store.snapshot && store.settings" class="content">
      <p class="eyebrow">{{ phaseText }}</p>
      <h1>{{ store.snapshot.currentPhase === 'resting' ? t('restingHeading') : t('breakHeading') }}</h1>
      <time class="countdown" :datetime="`PT${store.remainingSeconds}S`">
        {{ String(Math.floor(store.remainingSeconds / 60)).padStart(2, '0') }}:{{ String(store.remainingSeconds % 60).padStart(2, '0') }}
      </time>
      <p class="tip">{{ t('rule', { workMinutes: store.settings.workMinutes, distanceText: store.settings.distanceText, breakSeconds: store.settings.breakSeconds }) }}</p>
      <div v-if="store.snapshot.currentPhase === 'waitingBreakConfirmation'" class="actions">
        <button class="primary" type="button" @click="store.beginBreak">{{ t('startBreak') }}</button>
        <button type="button" @click="store.snooze(store.settings.snoozeMinutes)">{{ t('snooze', { minutes: store.settings.snoozeMinutes }) }}</button>
        <button class="quiet" type="button" @click="store.skipBreak">{{ t('skip') }}</button>
      </div>
      <div v-else-if="store.snapshot.currentPhase === 'resting'" class="actions">
        <button class="primary" type="button" @click="store.completeBreak">{{ t('completeBreak') }}</button>
        <button class="quiet" type="button" @click="store.skipBreak">{{ t('skip') }}</button>
      </div>
      <p v-else class="status">{{ t('breakEnded') }}</p>
    </section>
    <p v-if="store.error" class="error" role="alert">{{ store.error }}</p>
  </main>
</template>

<style scoped>
.break-reminder { display: grid; min-height: 100vh; place-items: center; padding: 1.5rem; background: var(--canvas); color: var(--text-main); text-align: center; }
.content { display: grid; max-width: 34rem; justify-items: center; }
.eyebrow { margin: 0; color: var(--accent); font-weight: 700; letter-spacing: .08em; }
h1 { margin: .65rem 0; font-size: clamp(1.75rem, 6vw, 2.6rem); }
.countdown { font-size: clamp(4rem, 17vw, 7rem); font-variant-numeric: tabular-nums; font-weight: 700; letter-spacing: -.06em; }
.tip,.status { color: var(--text-muted); line-height: 1.7; }
.actions { display: flex; flex-wrap: wrap; justify-content: center; gap: .7rem; margin-top: 1.4rem; }
button { min-height: 2.85rem; border: 1px solid var(--border); border-radius: .65rem; background: var(--surface); color: var(--text-main); cursor: pointer; font: inherit; font-weight: 650; padding: .65rem 1.15rem; }
button:focus-visible { outline: 3px solid var(--focus); outline-offset: 3px; }.primary { border-color: var(--accent); background: var(--accent); color: #fff; }.quiet { border-color: transparent; background: transparent; color: var(--text-muted); }.error { max-width: 32rem; border: 1px solid #d4616c; border-radius: .5rem; background: #481f29; color: #ffe8eb; padding: .8rem 1rem; }
</style>
