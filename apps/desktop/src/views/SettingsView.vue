<script setup lang="ts">
import { reactive, ref, watch } from "vue";
import { isPermissionGranted, requestPermission } from "@tauri-apps/plugin-notification";
import type { Settings } from "../types/reminder";
import { t } from "../services/i18n";
import { reminderApi } from "../services/tauri";
import { checkForUpdates } from "../services/updates";

const props = defineProps<{ settings: Settings }>();
const emit = defineEmits<{ save: [settings: Settings]; back: [] }>();
const draft = reactive<Settings>({ ...props.settings });
const notificationStatus = ref("");
const supportStatus = ref("");
const releaseUrl = ref<string | null>(null);
const checkingUpdate = ref(false);
const exportingDiagnostics = ref(false);
watch(() => props.settings, (next) => Object.assign(draft, next));
function save(): void { emit("save", { ...draft }); }
async function requestNotificationPermission(): Promise<void> {
  if (!("__TAURI_INTERNALS__" in window)) {
    notificationStatus.value = t("previewPermission");
    return;
  }
  try {
    let granted = await isPermissionGranted();
    if (!granted) granted = (await requestPermission()) === "granted";
    notificationStatus.value = granted ? t("permissionGranted") : t("permissionDenied");
  } catch (reason) {
    // 权限 API 失败常见于未安装开发包或系统策略限制，必须告知用户而不是静默吞掉。
    notificationStatus.value = reason instanceof Error ? t("permissionFailed", { message: reason.message }) : t("permissionFailed", { message: "unknown error" });
  }
}

async function checkUpdates(): Promise<void> {
  if (checkingUpdate.value) return;
  checkingUpdate.value = true;
  releaseUrl.value = null;
  supportStatus.value = t("updateChecking");
  try {
    const result = await checkForUpdates(await reminderApi.getAppVersion());
    if (result.status === "updateAvailable") {
      releaseUrl.value = result.releaseUrl ?? null;
      supportStatus.value = t("updateAvailable", { current: result.currentVersion, latest: result.latestVersion ?? "-" });
    } else if (result.status === "upToDate") {
      supportStatus.value = t("updateCurrent", { current: result.currentVersion });
    } else if (result.status === "development") {
      supportStatus.value = t("updateDevelopment", { current: result.currentVersion, latest: result.latestVersion ?? "-" });
    } else {
      const failureKey = { network: "updateFailedNetwork", rateLimit: "updateFailedRateLimit", notFound: "updateFailedNotFound", invalidResponse: "updateFailedInvalid" } as const;
      supportStatus.value = t(failureKey[result.failure ?? "invalidResponse"]);
    }
  } finally {
    checkingUpdate.value = false;
  }
}

async function exportDiagnostics(): Promise<void> {
  exportingDiagnostics.value = true;
  supportStatus.value = t("exportingDiagnostics");
  try {
    const path = await reminderApi.exportDiagnostics();
    supportStatus.value = "__TAURI_INTERNALS__" in window ? t("diagnosticsSaved", { path }) : t("browserExport");
  } catch (reason) {
    supportStatus.value = reason instanceof Error ? reason.message : t("updateFailedInvalid");
  } finally {
    exportingDiagnostics.value = false;
  }
}

async function openReleasePage(): Promise<void> {
  if (!releaseUrl.value) return;
  try {
    await reminderApi.openReleasePage(releaseUrl.value);
  } catch (reason) {
    supportStatus.value = reason instanceof Error ? reason.message : t("updateFailedInvalid");
  }
}

async function showAbout(): Promise<void> {
  supportStatus.value = t("aboutText", { version: await reminderApi.getAppVersion() });
}
</script>

<template>
  <section class="settings-view">
    <header>
      <!-- 返回是当前内容区域的层级路径，不是与页面标题并列的主操作；独立成一行能避免
           宽屏居中布局时视觉上悬在标题左侧，同时保留鼠标和键盘可访问的返回入口。 -->
      <button type="button" class="back" @click="emit('back')">← {{ t('backToTimer') }}</button>
      <div><h1>{{ t('settingsTitle') }}</h1><p>{{ t('settingsNote') }}</p></div>
    </header>
    <form @submit.prevent="save">
      <fieldset><legend>{{ t('reminderRule') }}</legend>
        <div class="settings-grid">
          <label class="setting-field">{{ t('focusDuration') }}<input v-model.number="draft.workMinutes" type="number" min="1" max="180"></label>
          <label class="setting-field">{{ t('breakDuration') }}<input v-model.number="draft.breakSeconds" type="number" min="5" max="600"></label>
          <label class="setting-field">{{ t('snoozeDuration') }}<input v-model.number="draft.snoozeMinutes" type="number" min="1" max="10"></label>
          <label class="setting-field">{{ t('distance') }}<input v-model.trim="draft.distanceText" type="text" maxlength="120"></label>
        </div>
      </fieldset>
      <fieldset><legend>{{ t('reminderMethods') }}</legend>
        <div class="settings-grid methods-grid">
          <label class="setting-checkbox"><input v-model="draft.enableNotifications" type="checkbox"><span>{{ t('notification') }}</span></label>
          <button type="button" class="secondary-button permission" @click="requestNotificationPermission">{{ t('requestPermission') }}</button>
          <label class="setting-checkbox"><input v-model="draft.enablePopup" type="checkbox"><span>{{ t('popup') }}</span></label>
          <label class="setting-checkbox"><input v-model="draft.enableFullscreen" type="checkbox"><span>{{ t('fullscreen') }}</span></label>
          <label class="setting-checkbox"><input v-model="draft.enableSound" type="checkbox"><span>{{ t('sound') }}</span></label>
          <p v-if="notificationStatus" class="permission-status" role="status">{{ notificationStatus }}</p>
        </div>
      </fieldset>
      <fieldset><legend>{{ t('systemAppearance') }}</legend>
        <div class="settings-grid system-grid">
          <label class="setting-checkbox"><input v-model="draft.startOnBoot" type="checkbox"><span>{{ t('startup') }}</span></label>
          <label class="setting-checkbox"><input v-model="draft.startPaused" type="checkbox"><span>{{ t('startPaused') }}</span></label>
          <label class="setting-checkbox"><input v-model="draft.alwaysOnTop" type="checkbox"><span>{{ t('alwaysOnTop') }}</span></label>
          <label class="setting-checkbox"><input v-model="draft.autoPauseIdle" type="checkbox"><span>{{ t('idlePause') }}</span></label>
          <label class="setting-checkbox"><input v-model="draft.autoResumeIdle" :disabled="!draft.autoPauseIdle" type="checkbox"><span>{{ t('autoResume') }}</span></label>
          <label class="setting-field setting-field-inline"><span>{{ t('idleThreshold') }}</span><input v-model.number="draft.idleMinutes" :disabled="!draft.autoPauseIdle" type="number" min="1" max="60"></label>
          <label class="setting-checkbox"><input v-model="draft.deferInFullscreen" type="checkbox"><span>{{ t('fullscreenDefer') }}</span></label>
          <label class="setting-field setting-field-inline"><span>{{ t('theme') }}</span><select v-model="draft.theme"><option value="system">{{ t('system') }}</option><option value="light">{{ t('light') }}</option><option value="dark">{{ t('dark') }}</option></select></label>
          <label class="setting-field setting-field-inline"><span>{{ t('language') }}</span><select v-model="draft.language"><option value="zh_CN">简体中文</option><option value="en">English</option></select></label>
        </div>
      </fieldset>
      <fieldset class="support"><legend>{{ t('support') }}</legend>
        <div class="support-actions">
          <button type="button" class="secondary-button" @click="showAbout">{{ t('about') }}</button>
          <button type="button" class="secondary-button" :disabled="checkingUpdate" @click="checkUpdates">{{ checkingUpdate ? t('updateChecking') : t('checkUpdates') }}</button>
          <button type="button" class="secondary-button" :disabled="exportingDiagnostics" @click="exportDiagnostics">{{ exportingDiagnostics ? t('exportingDiagnostics') : t('exportDiagnostics') }}</button>
          <button v-if="releaseUrl" type="button" class="secondary-button" @click="openReleasePage">{{ t('openDownload') }}</button>
        </div>
        <p v-if="supportStatus" class="permission-status" role="status">{{ supportStatus }}</p>
      </fieldset>
      <button type="submit" class="save">{{ t('save') }}</button>
    </form>
  </section>
</template>

<style scoped>
.settings-view {
  --control-height: 2.5rem;
  --checkbox-size: 1.125rem;
  --control-radius: .5rem;
  --setting-gap: .55rem;
  width: min(100%, 45rem);
  margin: 0 auto;
  padding: clamp(1rem, 2.5vw, 2rem);
}
header { display: grid; gap: .5rem; }
header p { margin: .35rem 0 0; }
h1 { margin: 0; font-size: 1.8rem; }
p { color: var(--text-muted); }
.back { justify-self: start; border: 0; border-radius: .35rem; background: transparent; color: var(--accent); font: inherit; font-weight: 650; cursor: pointer; padding: .2rem 0; }
form { display: grid; gap: 1rem; margin-top: 1.25rem; }
fieldset { min-width: 0; margin: 0; border: 1px solid var(--border); border-radius: .75rem; padding: 1rem 1.25rem 1.125rem; }
legend { color: var(--text-muted); font-weight: 650; padding: 0 .4rem; }
.settings-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .875rem 1.5rem; }
.setting-field { display: grid; min-width: 0; gap: .4rem; color: var(--text-main); }
.setting-field-inline { grid-template-columns: minmax(0, 1fr) 7.5rem; align-items: center; min-height: var(--control-height); gap: .75rem; }
input:not([type="checkbox"]), select { width: 100%; height: var(--control-height); border: 1px solid var(--border); border-radius: var(--control-radius); background: var(--surface); color: var(--text-main); font: inherit; padding: 0 .65rem; }
.setting-checkbox { display: flex; align-items: center; min-width: 0; min-height: var(--control-height); gap: var(--setting-gap); color: var(--text-main); cursor: pointer; line-height: 1.35; }
.setting-checkbox input { flex: 0 0 auto; width: var(--checkbox-size); height: var(--checkbox-size); margin: 0; accent-color: var(--accent); cursor: pointer; }
.setting-checkbox:has(input:disabled) { cursor: not-allowed; opacity: .55; }
.secondary-button { min-height: var(--control-height); border: 1px solid var(--border); border-radius: var(--control-radius); background: transparent; color: var(--accent); cursor: pointer; font: inherit; font-weight: 650; padding: .45rem .75rem; }
.secondary-button:disabled { cursor: not-allowed; opacity: .55; }
.methods-grid .permission { justify-self: start; }
.permission-status { grid-column: 1 / -1; margin: 0; font-size: .88rem; }
.support-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .625rem; }
.support .permission-status { margin-top: .75rem; }
.save { justify-self: start; min-height: 2.625rem; border: 0; border-radius: .6rem; background: var(--accent); color: #fff; cursor: pointer; font: inherit; font-weight: 650; padding: .55rem 1.25rem; }
@media (max-width: 620px) {
  .settings-view { padding: 1rem; }
  .settings-grid { grid-template-columns: 1fr; }
  .methods-grid .permission-status { grid-row: auto; }
}
@media (max-width: 420px) {
  fieldset { padding-inline: 1rem; }
  .setting-field-inline { grid-template-columns: 1fr; align-items: stretch; gap: .4rem; }
  .support-actions { align-items: stretch; flex-direction: column; }
  .support-actions .secondary-button { width: 100%; }
}
</style>
