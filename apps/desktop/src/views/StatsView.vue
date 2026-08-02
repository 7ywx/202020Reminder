<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { reminderApi } from "../services/tauri";
import { t } from "../services/i18n";
import type { StatsRange } from "../types/reminder";

const emit = defineEmits<{ back: [] }>();
const mode = ref<"day" | "week">("day");
const selectedDay = ref(new Date());
const range = ref<StatsRange | null>(null);
const error = ref<string | null>(null);
const loading = ref(false);

function asIso(date: Date): string { return date.toLocaleDateString("en-CA"); }
function startOfWeek(date: Date): Date { const copy = new Date(date); const day = copy.getDay() || 7; copy.setDate(copy.getDate() - day + 1); return copy; }
function endOfWeek(date: Date): Date { const end = new Date(startOfWeek(date)); end.setDate(end.getDate() + 6); return end; }
function duration(seconds: number): string { const minutes = Math.floor(Math.max(0, seconds) / 60); return t("hoursMinutes", { hours: Math.floor(minutes / 60), minutes: minutes % 60 }); }
const isCurrent = computed(() => mode.value === "day" ? asIso(selectedDay.value) === asIso(new Date()) : asIso(startOfWeek(selectedDay.value)) === asIso(startOfWeek(new Date())));
const title = computed(() => mode.value === "day" ? t("todayStats") : t("weeklyStats"));
const dateLabel = computed(() => mode.value === "day" ? asIso(selectedDay.value) : `${asIso(startOfWeek(selectedDay.value))} – ${asIso(endOfWeek(selectedDay.value))}`);
const maxFocus = computed(() => Math.max(1, ...(range.value?.days.map((day) => day.totalFocusSeconds) ?? [0])));
const hasData = computed(() => (range.value?.summary.totalFocusSeconds ?? 0) > 0 || (range.value?.summary.completedBreaks ?? 0) > 0 || (range.value?.summary.skippedBreaks ?? 0) > 0 || (range.value?.summary.snoozedBreaks ?? 0) > 0);

async function load(): Promise<void> {
  loading.value = true;
  error.value = null;
  const start = mode.value === "day" ? selectedDay.value : startOfWeek(selectedDay.value);
  const end = mode.value === "day" ? selectedDay.value : endOfWeek(selectedDay.value);
  try { range.value = await reminderApi.getStatsRange(asIso(start), asIso(end)); }
  catch (reason) { error.value = reason instanceof Error ? reason.message : t("rangeLoadFailed"); }
  finally { loading.value = false; }
}
function shift(direction: number): void { const next = new Date(selectedDay.value); next.setDate(next.getDate() + direction * (mode.value === "day" ? 1 : 7)); if (next <= new Date()) selectedDay.value = next; }
function goCurrent(): void { selectedDay.value = new Date(); }
watch([mode, selectedDay], () => { void load(); });
onMounted(() => { void load(); });
</script>

<template>
  <section class="stats-view">
    <header><button type="button" class="back" @click="emit('back')">{{ t('back') }}</button><div><h1>{{ title }}</h1><p>{{ t('localOnly', { date: dateLabel }) }}</p></div></header>
    <div class="period-controls" aria-label="统计周期"><div class="segments"><button :class="{ active: mode === 'day' }" type="button" @click="mode = 'day'">{{ t('day') }}</button><button :class="{ active: mode === 'week' }" type="button" @click="mode = 'week'">{{ t('week') }}</button></div><button type="button" :aria-label="t('previousPeriod')" @click="shift(-1)">←</button><strong>{{ dateLabel }}</strong><button type="button" :aria-label="t('nextPeriod')" :disabled="isCurrent" @click="shift(1)">→</button><button type="button" :disabled="isCurrent" @click="goCurrent">{{ t('currentPeriod') }}</button></div>
    <p v-if="loading" class="note">{{ t('loading') }}</p><p v-else-if="error" class="error" role="alert">{{ error }}</p>
    <template v-else-if="range"><p v-if="!hasData" class="note">{{ t('noPeriodData') }}</p><div class="trend" :aria-label="t('dailyTrend')"><div v-for="day in range.days" :key="day.date" class="bar-group"><span class="bar" :style="{ height: `${Math.max(3, day.totalFocusSeconds / maxFocus * 100)}%` }" :title="`${day.date}: ${duration(day.totalFocusSeconds)}`" /><small>{{ day.date.slice(5) }}</small><b>{{ day.completedBreaks }}</b></div></div><p class="legend"><span />{{ t('dailyTrend') }} · <b>{{ t('completedTrend') }}</b></p><dl :aria-label="title"><div><dt>{{ t('focusTime') }}</dt><dd>{{ duration(range.summary.totalFocusSeconds) }}</dd></div><div><dt>{{ t('completedBreaks') }}</dt><dd>{{ range.summary.completedBreaks }}</dd></div><div><dt>{{ t('skippedBreaks') }}</dt><dd>{{ range.summary.skippedBreaks }}</dd></div><div><dt>{{ t('snoozed') }}</dt><dd>{{ range.summary.snoozedBreaks }}</dd></div><div><dt>{{ t('completionRate') }}</dt><dd>{{ Math.round(range.summary.completionRate * 100) }}%</dd></div><div><dt>{{ t('restTime') }}</dt><dd>{{ duration(range.summary.totalRestSeconds) }}</dd></div><div><dt>{{ t('longestFocus') }}</dt><dd>{{ duration(range.summary.longestFocusSeconds) }}</dd></div><div><dt>{{ t('pace') }}</dt><dd>{{ range.summary.completedPerTwoHours.toFixed(1) }}</dd></div></dl></template>
    <p class="note">{{ t('statsNote') }}</p>
  </section>
</template>

<style scoped>
.stats-view { max-width: 60rem; margin: 0 auto; padding: clamp(1.25rem, 4vw, 3rem); }.stats-view header { display: flex; align-items: start; gap: 1rem; }.stats-view h1 { margin: 0; font-size: 1.8rem; }.stats-view p { color: var(--text-muted); }.back { border: 0; background: transparent; color: var(--accent); cursor: pointer; font: inherit; font-weight: 650; padding: .45rem 0; }.period-controls { display: flex; flex-wrap: wrap; align-items: center; gap: .55rem; margin: 1.5rem 0; }.period-controls button { min-height: 2.35rem; border: 1px solid var(--border); border-radius: .45rem; background: var(--surface); color: var(--text-main); cursor: pointer; font: inherit; padding: .4rem .7rem; }.period-controls button:disabled { cursor: not-allowed; opacity: .5; }.segments { display: flex; }.segments button { border-radius: 0; }.segments button:first-child { border-radius: .45rem 0 0 .45rem; }.segments button:last-child { border-radius: 0 .45rem .45rem 0; }.segments button.active { border-color: var(--accent); background: var(--accent); color: #fff; }.trend { display: flex; align-items: end; gap: clamp(.35rem, 1.5vw, 1rem); min-height: 12rem; border: 1px solid var(--border); border-radius: .7rem; background: var(--surface); padding: 1.2rem; }.bar-group { display: grid; flex: 1; min-width: 0; height: 10rem; align-items: end; justify-items: center; }.bar { width: min(2.4rem, 100%); min-height: .25rem; border-radius: .25rem .25rem 0 0; background: var(--accent); }.bar-group small { overflow: hidden; max-width: 100%; color: var(--text-muted); font-size: .72rem; white-space: nowrap; }.bar-group b { color: var(--positive); font-size: .78rem; }.legend { font-size: .82rem; }.legend span { display: inline-block; width: .7rem; height: .7rem; margin-right: .35rem; border-radius: .15rem; background: var(--accent); }.stats-view dl { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .8rem; margin: 1.25rem 0; }.stats-view dl div { min-height: 6.5rem; border: 1px solid var(--border); border-radius: .7rem; background: var(--surface); padding: 1rem; }.stats-view dt { color: var(--text-muted); font-size: .84rem; }.stats-view dd { margin: .6rem 0 0; font-size: 1.2rem; font-weight: 700; }.note { border-top: 1px solid var(--border); line-height: 1.65; padding-top: 1rem; }.error { color: #ffadb7 !important; } @media (max-width: 620px) { .stats-view dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }.trend { gap: .3rem; padding: .8rem; }.bar-group small { font-size: .62rem; } }
</style>
