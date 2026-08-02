import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import type { StatsRange } from "../types/reminder";

const fixtures = vi.hoisted(() => ({
  range: {
    summary: { totalFocusSeconds: 3_600, completedBreaks: 2, skippedBreaks: 1, snoozedBreaks: 0, totalRestSeconds: 40, longestFocusSeconds: 1_200, completionRate: 2 / 3, completedPerTwoHours: 4 },
    days: [{ date: "2026-08-01", totalFocusSeconds: 3_600, completedBreaks: 2, skippedBreaks: 1, snoozedBreaks: 0, totalRestSeconds: 40, longestFocusSeconds: 1_200 }],
  } satisfies StatsRange,
}));

vi.mock("../services/tauri", () => ({ reminderApi: { getStatsRange: vi.fn().mockResolvedValue(fixtures.range) } }));

import StatsView from "./StatsView.vue";

describe("StatsView", () => {
  it("按 Rust 返回的范围数据展示趋势和完整汇总，而非前端自行累加秒数", async () => {
    const wrapper = mount(StatsView);
    await flushPromises();

    expect(wrapper.text()).toContain("每日专注趋势");
    expect(wrapper.text()).toContain("1 小时 0 分钟");
    expect(wrapper.text()).toContain("最长连续专注");
    expect(wrapper.findAll(".bar-group")).toHaveLength(1);
  });
});
