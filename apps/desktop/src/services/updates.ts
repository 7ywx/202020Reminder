export type UpdateStatus = "upToDate" | "updateAvailable" | "development" | "failed";
export type UpdateFailure = "network" | "rateLimit" | "notFound" | "invalidResponse";

export interface UpdateResult {
  status: UpdateStatus;
  currentVersion: string;
  latestVersion?: string;
  releaseUrl?: string;
  failure?: UpdateFailure;
}

const latestReleaseApi = "https://api.github.com/repos/7ywx/202020Reminder/releases/latest";
const releasePrefix = "https://github.com/7ywx/202020Reminder/releases/";

/** 只接受项目使用的稳定三段式版本，预发布标签不能被误报为可安装正式更新。 */
export function parseReleaseVersion(value: string): [number, number, number] | null {
  const match = /^v?(\d+)\.(\d+)\.(\d+)$/.exec(value.trim());
  return match ? [Number(match[1]), Number(match[2]), Number(match[3])] : null;
}

function compareVersion(left: [number, number, number], right: [number, number, number]): number {
  for (let index = 0; index < left.length; index += 1) {
    if (left[index] !== right[index]) return left[index] > right[index] ? 1 : -1;
  }
  return 0;
}

/** 此函数只由设置页面的明确点击调用；应用启动和定时器调度绝不发起网络请求。 */
export async function checkForUpdates(currentVersion: string): Promise<UpdateResult> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 10_000);
  try {
    const response = await fetch(latestReleaseApi, {
      headers: { Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10", "User-Agent": `202020Reminder/${currentVersion}` },
      signal: controller.signal,
    });
    if (response.status === 403 || response.status === 429) return { status: "failed", currentVersion, failure: "rateLimit" };
    if (response.status === 404) return { status: "failed", currentVersion, failure: "notFound" };
    if (!response.ok) return { status: "failed", currentVersion, failure: "network" };
    const payload: unknown = await response.json();
    if (!isReleasePayload(payload)) return { status: "failed", currentVersion, failure: "invalidResponse" };
    const current = parseReleaseVersion(currentVersion);
    const latest = parseReleaseVersion(payload.tag_name);
    if (!current || !latest) return { status: "failed", currentVersion, failure: "invalidResponse" };
    const latestVersion = latest.join(".");
    const comparison = compareVersion(latest, current);
    return {
      status: comparison > 0 ? "updateAvailable" : comparison < 0 ? "development" : "upToDate",
      currentVersion,
      latestVersion,
      releaseUrl: payload.html_url,
    };
  } catch {
    return { status: "failed", currentVersion, failure: "network" };
  } finally {
    window.clearTimeout(timeout);
  }
}

function isReleasePayload(value: unknown): value is { tag_name: string; html_url: string } {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as { tag_name?: unknown; html_url?: unknown };
  return typeof candidate.tag_name === "string" && typeof candidate.html_url === "string" && candidate.html_url.startsWith(releasePrefix);
}
