import { describe, expect, it } from "vitest";
import { parseReleaseVersion } from "./updates";

describe("更新版本解析", () => {
  it("只接受稳定的三段版本标签", () => {
    expect(parseReleaseVersion("v1.2.3")).toEqual([1, 2, 3]);
    expect(parseReleaseVersion("1.2.3-beta.1")).toBeNull();
  });
});
