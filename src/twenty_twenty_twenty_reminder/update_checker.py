from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from http.client import HTTPResponse
from typing import Callable, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .constants import APP_DISPLAY_NAME

LATEST_RELEASE_API = "https://api.github.com/repos/7ywx/202020Reminder/releases/latest"
REQUEST_TIMEOUT_SECONDS = 10


class UpdateStatus(str, Enum):
    """检查结果类型；界面只依赖稳定类型，不直接解析网络异常。"""

    UP_TO_DATE = "up_to_date"
    UPDATE_AVAILABLE = "update_available"
    DEVELOPMENT = "development"
    FAILED = "failed"


class UpdateFailure(str, Enum):
    """可向用户解释的失败类别，避免把底层异常文本直接暴露到界面。"""

    NETWORK = "network"
    RATE_LIMIT = "rate_limit"
    NOT_FOUND = "not_found"
    INVALID_RESPONSE = "invalid_response"


@dataclass(frozen=True, slots=True)
class UpdateCheckResult:
    status: UpdateStatus
    current_version: str
    latest_version: str | None = None
    release_url: str | None = None
    failure: UpdateFailure | None = None


class _Response(Protocol):
    def read(self) -> bytes: ...

    def __enter__(self) -> "_Response": ...

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None: ...


OpenUrl = Callable[..., HTTPResponse | _Response]


def parse_release_version(value: str) -> tuple[int, int, int]:
    """解析项目使用的稳定版本标签。

    发布工作流使用 ``v*`` 标签，但应用内部版本不带 ``v``。只接受三段数字可以
    防止把预发行版或意外标签误判成可自动推荐的正式更新。
    """

    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", value.strip())
    if match is None:
        raise ValueError("unsupported release version")
    return tuple(int(part) for part in match.groups())


def check_latest_release(current_version: str, *, opener: OpenUrl = urlopen) -> UpdateCheckResult:
    """查询 GitHub 最新正式发行版。

    此函数不触碰 Qt 对象，既便于在后台线程运行，也便于测试时注入假的网络响应。
    网络、访问限制和数据异常会转换为有限的失败类型，计时主流程不会受影响。
    """

    request = Request(
        LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2026-03-10",
            "User-Agent": f"{APP_DISPLAY_NAME}/{current_version}",
        },
    )
    try:
        with opener(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code in {403, 429}:
            failure = UpdateFailure.RATE_LIMIT
        elif exc.code == 404:
            failure = UpdateFailure.NOT_FOUND
        else:
            failure = UpdateFailure.NETWORK
        return UpdateCheckResult(UpdateStatus.FAILED, current_version, failure=failure)
    except (URLError, TimeoutError, OSError):
        return UpdateCheckResult(UpdateStatus.FAILED, current_version, failure=UpdateFailure.NETWORK)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return UpdateCheckResult(UpdateStatus.FAILED, current_version, failure=UpdateFailure.INVALID_RESPONSE)

    if not isinstance(payload, dict):
        return UpdateCheckResult(UpdateStatus.FAILED, current_version, failure=UpdateFailure.INVALID_RESPONSE)
    tag_name = payload.get("tag_name")
    release_url = payload.get("html_url")
    if not isinstance(tag_name, str) or not isinstance(release_url, str) or not release_url.startswith("https://"):
        return UpdateCheckResult(UpdateStatus.FAILED, current_version, failure=UpdateFailure.INVALID_RESPONSE)

    try:
        current = parse_release_version(current_version)
        latest = parse_release_version(tag_name)
    except ValueError:
        return UpdateCheckResult(UpdateStatus.FAILED, current_version, failure=UpdateFailure.INVALID_RESPONSE)

    normalized_latest = ".".join(str(part) for part in latest)
    if latest > current:
        status = UpdateStatus.UPDATE_AVAILABLE
    elif latest < current:
        status = UpdateStatus.DEVELOPMENT
    else:
        status = UpdateStatus.UP_TO_DATE
    return UpdateCheckResult(status, current_version, normalized_latest, release_url)
