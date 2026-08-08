import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import SettingsView from "./SettingsView.vue";
import type { Settings } from "../types/reminder";

const settings: Settings = {
  configVersion: 4, workMinutes: 20, breakSeconds: 20, distanceText: "20英尺/约6米以外",
  enableSound: true, enableNotifications: true, enablePopup: true, enableFullscreen: false,
  alwaysOnTop: true, startPaused: true, startOnBoot: false, snoozeMinutes: 1,
  autoPauseIdle: true, idleMinutes: 5, autoResumeIdle: true, deferInFullscreen: true,
  theme: "system", language: "zh_CN",
};

describe("SettingsView", () => {
  it("暴露旧版全部提醒和系统设置，避免迁移时丢失可配置功能", () => {
    const wrapper = mount(SettingsView, { props: { settings } });
    const text = wrapper.text();
    expect(text).toContain("启动后先等待点击开始");
    expect(text).toContain("提醒窗口置顶");
    expect(text).toContain("回来操作电脑时自动继续");
    expect(text).toContain("全屏应用中到点时暂缓弹窗");
    expect(text).toContain("返回计时器");
    expect(wrapper.findAll('input[type="checkbox"]')).toHaveLength(10);
  });

  it("保存时提交完整强类型设置对象", async () => {
    const wrapper = mount(SettingsView, { props: { settings } });
    await wrapper.find("form").trigger("submit.prevent");
    expect(wrapper.emitted("save")?.[0]?.[0]).toEqual(settings);
  });

  it("将每个 checkbox 和文字绑定为统一的可点击设置项", () => {
    const wrapper = mount(SettingsView, { props: { settings } });
    const checkboxRows = wrapper.findAll("label.setting-checkbox");

    expect(checkboxRows).toHaveLength(10);
    for (const row of checkboxRows) {
      expect(row.find('input[type="checkbox"]').exists()).toBe(true);
      expect(row.find("span").text()).not.toBe("");
    }
    expect(wrapper.find(".methods-grid").exists()).toBe(true);
    expect(wrapper.find(".system-grid").exists()).toBe(true);
    expect(wrapper.findAll(".support-actions .secondary-button")).toHaveLength(3);
  });
});
