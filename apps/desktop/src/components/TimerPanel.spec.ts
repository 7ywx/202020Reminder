import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import TimerPanel from "./TimerPanel.vue";
import { setLanguage } from "../services/i18n";

describe("TimerPanel", () => {
  it("在专注状态展示暂停并发出暂停事件", async () => {
    const wrapper = mount(TimerPanel, { props: { phase: "focusing", remainingSeconds: 1199, distanceText: "20英尺/约6米以外", workMinutes: 20, breakSeconds: 20, snoozeMinutes: 1 } });
    expect(wrapper.text()).toContain("19:59");
    await wrapper.get(".primary-action").trigger("click");
    expect(wrapper.emitted("pause")).toHaveLength(1);
  });

  it("在等待确认状态提供开始、稍后提醒和跳过操作", async () => {
    const wrapper = mount(TimerPanel, { props: { phase: "waitingBreakConfirmation", remainingSeconds: 0, distanceText: "20 英尺", workMinutes: 20, breakSeconds: 20, snoozeMinutes: 3 } });
    expect(wrapper.text()).toContain("该休息了");
    expect(wrapper.text()).toContain("跳过本次");
    expect(wrapper.text()).toContain("3 分钟后提醒");
    await wrapper.get(".primary-action").trigger("click");
    expect(wrapper.emitted("beginBreak")).toHaveLength(1);
  });

  it("跟随已保存的英语设置显示主要操作文案", () => {
    setLanguage("en");
    const wrapper = mount(TimerPanel, { props: { phase: "focusing", remainingSeconds: 1199, distanceText: "20 feet", workMinutes: 20, breakSeconds: 20, snoozeMinutes: 1 } });
    expect(wrapper.text()).toContain("Focusing");
    expect(wrapper.text()).toContain("Pause");
    setLanguage("zh_CN");
  });
});
