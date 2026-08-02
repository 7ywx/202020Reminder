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
        <label>{{ t('focusDuration') }}<input v-model.number="draft.workMinutes" type="number" min="1" max="180"></label>
        <label>{{ t('breakDuration') }}<input v-model.number="draft.breakSeconds" type="number" min="5" max="600"></label>
        <label>{{ t('snoozeDuration') }}<input v-model.number="draft.snoozeMinutes" type="number" min="1" max="10"></label>
        <label>{{ t('distance') }}<input v-model.trim="draft.distanceText" type="text" maxlength="120"></label>
      </fieldset>
      <fieldset><legend>{{ t('reminderMethods') }}</legend>
        <label><input v-model="draft.enableNotifications" type="checkbox">{{ t('notification') }}</label><button type="button" class="permission" @click="requestNotificationPermission">{{ t('requestPermission') }}</button><p v-if="notificationStatus" class="permission-status" role="status">{{ notificationStatus }}</p><label><input v-model="draft.enablePopup" type="checkbox">{{ t('popup') }}</label><label><input v-model="draft.enableFullscreen" type="checkbox">{{ t('fullscreen') }}</label><label><input v-model="draft.enableSound" type="checkbox">{{ t('sound') }}</label>
      </fieldset>
      <fieldset><legend>{{ t('systemAppearance') }}</legend>
        <label><input v-model="draft.startOnBoot" type="checkbox">{{ t('startup') }}</label><label><input v-model="draft.startPaused" type="checkbox">{{ t('startPaused') }}</label><label><input v-model="draft.alwaysOnTop" type="checkbox">{{ t('alwaysOnTop') }}</label><label><input v-model="draft.autoPauseIdle" type="checkbox">{{ t('idlePause') }}</label><label><input v-model="draft.autoResumeIdle" :disabled="!draft.autoPauseIdle" type="checkbox">{{ t('autoResume') }}</label><label>{{ t('idleThreshold') }}<input v-model.number="draft.idleMinutes" :disabled="!draft.autoPauseIdle" type="number" min="1" max="60"></label><label><input v-model="draft.deferInFullscreen" type="checkbox">{{ t('fullscreenDefer') }}</label>
        <label>{{ t('theme') }}<select v-model="draft.theme"><option value="system">{{ t('system') }}</option><option value="light">{{ t('light') }}</option><option value="dark">{{ t('dark') }}</option></select></label>
        <label>{{ t('language') }}<select v-model="draft.language"><option value="zh_CN">简体中文</option><option value="en">English</option></select></label>
      </fieldset>
      <fieldset class="support"><legend>{{ t('support') }}</legend>
        <button type="button" class="permission" @click="showAbout">{{ t('about') }}</button>
        <button type="button" class="permission" :disabled="checkingUpdate" @click="checkUpdates">{{ checkingUpdate ? t('updateChecking') : t('checkUpdates') }}</button>
        <button type="button" class="permission" :disabled="exportingDiagnostics" @click="exportDiagnostics">{{ exportingDiagnostics ? t('exportingDiagnostics') : t('exportDiagnostics') }}</button>
        <button v-if="releaseUrl" type="button" class="permission" @click="openReleasePage">{{ t('openDownload') }}</button>
        <p v-if="supportStatus" class="permission-status" role="status">{{ supportStatus }}</p>
      </fieldset>
      <button type="submit" class="save">{{ t('save') }}</button>
    </form>
  </section>
</template>

<style scoped>
.settings-view { max-width: 52rem; margin: 0 auto; padding: clamp(1.25rem, 4vw, 3rem); } header { display: grid; gap: .7rem; } h1 { margin: 0; font-size: 1.8rem; } p { color: var(--text-muted); } .back { justify-self: start; border: 0; border-radius: .35rem; background: transparent; color: var(--accent); font: inherit; font-weight: 650; cursor: pointer; padding: .2rem 0; } form { display: grid; gap: 1rem; margin-top: 2rem; } fieldset { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .9rem 1.2rem; border: 1px solid var(--border); border-radius: .75rem; padding: 1.2rem; } legend { color: var(--text-muted); font-weight: 650; padding: 0 .35rem; } label { display: grid; gap: .4rem; color: var(--text-main); } input,select { border: 1px solid var(--border); border-radius: .45rem; background: var(--surface); color: var(--text-main); font: inherit; padding: .5rem .6rem; } input[type="checkbox"] { accent-color: var(--accent); } .permission { justify-self: start; border: 1px solid var(--border); border-radius: .45rem; background: transparent; color: var(--accent); cursor: pointer; font: inherit; font-weight: 650; padding: .5rem .65rem; }.permission:disabled { cursor: not-allowed; opacity: .55; }.support { grid-template-columns: repeat(3, max-content); }.permission-status { grid-column: 1 / -1; margin: 0; font-size: .88rem; }.save { justify-self: start; border: 0; border-radius: .6rem; background: var(--accent); color: #fff; cursor: pointer; font: inherit; font-weight: 650; padding: .7rem 1.25rem; } @media (max-width: 620px) { fieldset,.support { grid-template-columns: 1fr; } }
</style>
