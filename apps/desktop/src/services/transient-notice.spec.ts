import { afterEach, describe, expect, it, vi } from "vitest";
import { TRANSIENT_NOTICE_DURATION_MS, useTransientNotice } from "./transient-notice";

describe("临时操作提示", () => {
  afterEach(() => { vi.useRealTimers(); });

  it("在可阅读时间后自动关闭，并允许用户提前关闭", () => {
    vi.useFakeTimers();
    const notice = useTransientNotice();
    notice.show("诊断文件已保存");
    expect(notice.message.value).toBe("诊断文件已保存");

    vi.advanceTimersByTime(TRANSIENT_NOTICE_DURATION_MS - 1);
    expect(notice.message.value).toBe("诊断文件已保存");
    vi.advanceTimersByTime(1);
    expect(notice.message.value).toBeNull();

    notice.show("另一条提示");
    notice.dismiss();
    expect(notice.message.value).toBeNull();
  });

  it("新提示会重置旧提示的关闭计时，避免刚显示就消失", () => {
    vi.useFakeTimers();
    const notice = useTransientNotice();
    notice.show("第一条");
    vi.advanceTimersByTime(TRANSIENT_NOTICE_DURATION_MS - 1);
    notice.show("第二条");
    vi.advanceTimersByTime(1);
    expect(notice.message.value).toBe("第二条");
    vi.advanceTimersByTime(TRANSIENT_NOTICE_DURATION_MS - 1);
    expect(notice.message.value).toBeNull();
  });
});
