from __future__ import annotations

import subprocess
import sys
from typing import Any

from .config import APP_PACKAGE
from .constants import APP_DISPLAY_NAME

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = APP_DISPLAY_NAME

try:
    import winreg
except ImportError:  # pragma: no cover - 仅在非 Windows 系统上发生
    winreg = None  # type: ignore[assignment]


class StartupRegistryError(RuntimeError):
    """Windows 开机自启动注册表项无法同步时抛出。"""


def build_startup_command(*, executable: str | None = None, frozen: bool | None = None) -> str:
    executable = executable or sys.executable
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if frozen:
        parts = [executable]
    else:
        parts = [executable, "-m", APP_PACKAGE]
    return subprocess.list2cmdline(parts)


def read_startup_command() -> str | None:
    registry = _registry()
    try:
        with registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, registry.KEY_READ) as key:
            value, _value_type = registry.QueryValueEx(key, RUN_VALUE_NAME)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise StartupRegistryError("无法读取 Windows 开机自启动注册表项。") from exc
    return str(value)


def is_startup_enabled() -> bool:
    return read_startup_command() == build_startup_command()


def set_startup_enabled(enabled: bool) -> None:
    if enabled:
        enable_startup()
    else:
        disable_startup()


def enable_startup(command: str | None = None) -> None:
    registry = _registry()
    try:
        with registry.CreateKeyEx(registry.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, registry.KEY_SET_VALUE) as key:
            registry.SetValueEx(key, RUN_VALUE_NAME, 0, registry.REG_SZ, command or build_startup_command())
    except OSError as exc:
        raise StartupRegistryError("无法写入 Windows 开机自启动注册表项。") from exc


def disable_startup() -> None:
    registry = _registry()
    try:
        with registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, registry.KEY_SET_VALUE) as key:
            registry.DeleteValue(key, RUN_VALUE_NAME)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise StartupRegistryError("无法删除 Windows 开机自启动注册表项。") from exc


def _registry() -> Any:
    if winreg is None:
        raise StartupRegistryError("当前系统不支持 Windows 开机自启动注册表。")
    return winreg
