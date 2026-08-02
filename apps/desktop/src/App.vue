<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import TimerPanel from "./components/TimerPanel.vue";
import BreakReminderView from "./views/BreakReminderView.vue";
import SettingsView from "./views/SettingsView.vue";
import StatsView from "./views/StatsView.vue";
import { useReminderStore } from "./stores/reminder";
import { reminderApi } from "./services/tauri";
import { setLanguage, t } from "./services/i18n";
import { useTransientNotice } from "./services/transient-notice";

const store = useReminderStore();
// 该查询参数由 Rust 在创建独立提醒窗口时写入；不依赖路由库，避免为两条固定窗口入口
// 引入额外运行时依赖。使用字符串匹配也兼容 Tauri 开发地址附带的其他查询参数。
const isBreakReminderWindow = window.location.search.includes("reminderWindow=break");
const activeView = ref<"timer" | "settings" | "stats">("timer");
const phaseText = computed(() => ({ idle: t("waitingStart"), focusing: t("focusing"), paused: t("paused"), waitingBreakConfirmation: t("due"), resting: t("resting") })[store.snapshot?.currentPhase ?? "idle"]);
const todayCycles = computed(() => store.snapshot?.currentCycle ?? 0);
let stopTraySettingsListener: (() => void) | null = null;
let stopTrayStatsListener: (() => void) | null = null;
let stopAboutListener: (() => void) | null = null;
let stopDiagnosticsListener: (() => void) | null = null;
const aboutVisible = ref(false);
// 浏览器预览没有 Tauri 运行时可查询版本，回退值必须与打包配置同步，
// 否则“关于应用”和真实安装包会显示不同版本，影响发布验收。
const aboutVersion = ref("1.0.0");
const { message: notice, show: showNotice, dismiss: dismissNotice } = useTransientNotice();

watch(() => store.settings?.theme, (theme) => document.documentElement.dataset.theme = theme ?? "system", { immediate: true });
watch(() => store.settings?.language, (language) => setLanguage(language ?? "zh_CN"), { immediate: true });
onMounted(() => {
  void store.initialise();
  void reminderApi.onNavigateToSettings(() => { activeView.value = "settings"; }).then((unlisten) => { stopTraySettingsListener = unlisten; });
  void reminderApi.onNavigateToStats(() => { activeView.value = "stats"; }).then((unlisten) => { stopTrayStatsListener = unlisten; });
  void reminderApi.onShowAbout(() => {
    void reminderApi.getAppVersion().then((version) => { aboutVersion.value = version; });
    aboutVisible.value = true;
  }).then((unlisten) => { stopAboutListener = unlisten; });
  void reminderApi.onDiagnosticsExported((path) => { showNotice(t("diagnosticsSaved", { path })); }).then((unlisten) => { stopDiagnosticsListener = unlisten; });
});
onBeforeUnmount(() => { stopTraySettingsListener?.(); stopTrayStatsListener?.(); stopAboutListener?.(); stopDiagnosticsListener?.(); dismissNotice(); store.dispose(); });
</script>

<template>
  <BreakReminderView v-if="isBreakReminderWindow" />
  <main v-else class="app-shell">
    <aside class="sidebar" :aria-label="t('brand')">
      <div class="brand"><span class="brand-mark">20</span><span>{{ t('brand') }}</span></div>
      <nav>
        <button :class="{ active: activeView === 'timer' }" type="button" @click="activeView = 'timer'">{{ t('timer') }}</button>
        <button :class="{ active: activeView === 'stats' }" type="button" @click="activeView = 'stats'">{{ t('stats') }}</button>
        <button :class="{ active: activeView === 'settings' }" type="button" @click="activeView = 'settings'">{{ t('settings') }}</button>
      </nav>
      <footer><span class="status-dot" />{{ t('trayRunning') }}<br><small>{{ phaseText }}</small></footer>
    </aside>
    <section v-if="!store.ready && !store.error" class="loading">{{ t('loading') }}</section>
    <SettingsView v-else-if="activeView === 'settings' && store.settings" :settings="store.settings" @back="activeView = 'timer'" @save="store.saveSettings" />
    <StatsView v-else-if="activeView === 'stats'" @back="activeView = 'timer'" />
    <section v-else class="workspace">
      <TimerPanel v-if="store.snapshot && store.settings" :phase="store.snapshot.currentPhase" :remaining-seconds="store.remainingSeconds" :distance-text="store.settings.distanceText" :work-minutes="store.settings.workMinutes" :break-seconds="store.settings.breakSeconds" :snooze-minutes="store.settings.snoozeMinutes" @start="store.startOrResume" @begin-break="store.beginBreak" @pause="store.pause" @reset="store.reset(false)" @request-break="store.requestBreak" @skip="store.skipBreak" @snooze="store.snooze" />
      <aside class="today" :aria-label="t('today')"><h2>{{ t('today') }}</h2><dl><div><dt>{{ t('completedCycles') }}</dt><dd>{{ todayCycles }}</dd></div><div><dt>{{ t('currentStatus') }}</dt><dd>{{ phaseText }}</dd></div><div><dt>{{ t('nextReminder') }}</dt><dd>{{ store.snapshot?.targetEndAt ? t('scheduled') : t('notScheduled') }}</dd></div></dl><p>{{ t('trayNote') }}</p></aside>
    </section>
    <p v-if="store.error" class="error" role="alert">{{ store.error }}</p>
    <p v-if="notice" class="notice" role="status">{{ notice }}<button type="button" class="notice-close" :aria-label="t('dismissNotice')" @click="dismissNotice">×</button></p>
    <div v-if="aboutVisible" class="dialog-backdrop" role="presentation" @click.self="aboutVisible = false">
      <section class="about-dialog" role="dialog" aria-modal="true" :aria-label="t('about')">
        <h2>{{ t('about') }}</h2>
        <p>{{ t('aboutText', { version: aboutVersion }) }}</p>
        <button type="button" @click="aboutVisible = false">{{ t('back') }}</button>
      </section>
    </div>
  </main>
</template>

<style>
:root { color-scheme: light dark; font-family: "Microsoft YaHei UI", "Segoe UI", system-ui, sans-serif; background: #111922; color: var(--text-main); font-synthesis: none; text-rendering: optimizeLegibility; }
:root, :root[data-theme="dark"] { --canvas: #111922; --surface: #182330; --surface-raised: #1d2a38; --text-main: #edf4fb; --text-muted: #a7b5c4; --border: #304050; --accent: #3478df; --focus: #8bb6ff; --positive: #9ed565; }
/* 根节点的继承文字也必须使用语义令牌。此前它固定为深色主题的近白色，浅色主题的
   品牌名和“今天”等未显式设色的标题会接近白底白字；同时收紧辅助文字颜色以提升长时间使用时的可读性。 */
:root[data-theme="light"] { color-scheme: light; --canvas: #f5f8fb; --surface: #ffffff; --surface-raised: #ffffff; --text-main: #10243a; --text-muted: #3f5872; --border: #c7d5e2; --accent: #1a5fb4; --focus: #4b88d1; --positive: #39751d; }
/* “跟随系统”不是固定深色默认值：仅覆盖令牌，组件样式继续共用，避免主题分支漂移。 */
@media (prefers-color-scheme: light) { :root[data-theme="system"] { --canvas: #f5f8fb; --surface: #ffffff; --surface-raised: #ffffff; --text-main: #10243a; --text-muted: #3f5872; --border: #c7d5e2; --accent: #1a5fb4; --focus: #4b88d1; --positive: #39751d; } }
* { box-sizing: border-box; } body { min-width: 320px; min-height: 100vh; margin: 0; background: var(--canvas); } button,input,select { font: inherit; } button:focus-visible,input:focus-visible,select:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
.app-shell { display: grid; grid-template-columns: 13.5rem minmax(0, 1fr); min-height: 100vh; background: var(--canvas); }
.sidebar { display: flex; flex-direction: column; border-right: 1px solid var(--border); background: var(--surface); padding: 1.25rem .8rem; }.brand { display: flex; align-items: center; gap: .6rem; padding: .35rem .55rem 1.7rem; font-size: .95rem; font-weight: 700; }.brand-mark { display: grid; width: 2.05rem; height: 2.05rem; place-items: center; border: 1px solid var(--accent); border-radius: .55rem; color: #fff; background: var(--accent); font-size: .7rem; } nav { display: grid; gap: .25rem; } nav button { border: 0; border-radius: .5rem; background: transparent; color: var(--text-muted); cursor: pointer; padding: .7rem .75rem; text-align: left; } nav button.active { background: color-mix(in srgb, var(--accent) 22%, transparent); color: var(--text-main); } nav button:disabled { cursor: not-allowed; opacity: .45; } footer { margin-top: auto; border-top: 1px solid var(--border); color: var(--positive); font-size: .86rem; line-height: 1.6; padding: 1rem .55rem .2rem; } footer small { color: var(--text-muted); }.status-dot { display: inline-block; width: .45rem; height: .45rem; border-radius: 50%; background: var(--positive); margin-right: .4rem; }
.workspace { display: grid; grid-template-columns: minmax(0, 1fr) 18rem; min-height: 100vh; }.today { border-left: 1px solid var(--border); background: var(--surface); padding: 2rem 1.25rem; }.today h2 { margin: 0 0 1.5rem; font-size: 1.25rem; }.today dl { display: grid; margin: 0; }.today dl div { display: grid; gap: .3rem; border-top: 1px solid var(--border); padding: 1rem 0; }.today dt { color: var(--text-muted); font-size: .85rem; }.today dd { margin: 0; color: var(--text-main); font-weight: 650; }.today p { border-top: 1px solid var(--border); color: var(--text-muted); font-size: .86rem; line-height: 1.6; padding-top: 1rem; }.loading { display: grid; place-items: center; color: var(--text-muted); }.error,.notice { position: fixed; right: 1rem; bottom: 1rem; max-width: 26rem; border-radius: .5rem; padding: .8rem 1rem; }.error { border: 1px solid #d4616c; background: #481f29; color: #ffe8eb; }.notice { display: flex; align-items: start; gap: .7rem; border: 1px solid var(--positive); background: var(--surface-raised); color: var(--text-main); }.notice-close { flex: 0 0 auto; border: 0; border-radius: .3rem; background: transparent; color: var(--text-main); cursor: pointer; font-size: 1.15rem; line-height: 1; padding: .08rem .3rem; }.dialog-backdrop { position: fixed; inset: 0; display: grid; place-items: center; background: rgb(0 0 0 / 45%); padding: 1rem; }.about-dialog { width: min(28rem, 100%); border: 1px solid var(--border); border-radius: .75rem; background: var(--surface); box-shadow: 0 1.25rem 3rem rgb(0 0 0 / 25%); padding: 1.25rem; }.about-dialog h2 { margin-top: 0; }.about-dialog p { color: var(--text-muted); line-height: 1.6; }.about-dialog button { border: 1px solid var(--border); border-radius: .45rem; background: var(--surface-raised); color: var(--text-main); cursor: pointer; padding: .5rem .85rem; }
@media (max-width: 860px) { .app-shell { grid-template-columns: 1fr; }.sidebar { flex-direction: row; align-items: center; gap: .5rem; border-right: 0; border-bottom: 1px solid var(--border); padding: .7rem; }.brand { padding: 0 .4rem; }.sidebar nav { display: flex; flex: 1; }.sidebar footer { display: none; }.workspace { grid-template-columns: 1fr; min-height: 0; }.today { border-top: 1px solid var(--border); border-left: 0; }.today dl { grid-template-columns: repeat(3, 1fr); gap: 1rem; }.today dl div { border-top: 0; }.today p { display: none; } }
@media (max-width: 560px) { .brand span:last-child { display: none; }.sidebar nav button { padding: .55rem .35rem; }.today dl { grid-template-columns: 1fr; gap: 0; }.today { padding: 1.1rem; } }
</style>
