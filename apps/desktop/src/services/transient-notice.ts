import { ref } from "vue";

/**
 * 页面右下角的操作反馈不应永久遮挡内容。这里集中管理自动关闭与手动关闭，
 * 以便连续导出诊断等操作会从最新一条消息重新计时，而不会留下多个过期定时器。
 */
export const TRANSIENT_NOTICE_DURATION_MS = 8_000;

export function useTransientNotice() {
  const message = ref<string | null>(null);
  let dismissTimer: ReturnType<typeof window.setTimeout> | null = null;

  function dismiss(): void {
    if (dismissTimer !== null) {
      window.clearTimeout(dismissTimer);
      dismissTimer = null;
    }
    message.value = null;
  }

  function show(nextMessage: string): void {
    // 新消息必须覆盖旧消息并重新计时；否则旧定时器会提前关闭用户刚触发的反馈。
    if (dismissTimer !== null) window.clearTimeout(dismissTimer);
    message.value = nextMessage;
    dismissTimer = window.setTimeout(() => {
      dismissTimer = null;
      message.value = null;
    }, TRANSIENT_NOTICE_DURATION_MS);
  }

  return { message, show, dismiss };
}
