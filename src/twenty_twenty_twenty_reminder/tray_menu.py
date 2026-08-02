from __future__ import annotations

from dataclasses import dataclass

from .i18n import text


@dataclass(frozen=True, slots=True)
class TrayMenuState:
    start_text: str
    start_enabled: bool
    pause_text: str
    pause_enabled: bool
    break_enabled: bool
    reset_enabled: bool


def resolve_tray_menu_state(
    *,
    break_seconds: int,
    is_waiting_break_confirmation: bool,
    is_started: bool,
    is_paused: bool,
    is_on_break: bool,
    language: str = "zh_CN",
) -> TrayMenuState:
    """计算托盘菜单动作状态，避免测试时必须启动 Qt 窗口环境。"""
    if is_waiting_break_confirmation:
        start_text = text("start_break_seconds", language, seconds=break_seconds)
        start_enabled = True
    elif not is_started:
        start_text = text("start", language)
        start_enabled = True
    elif is_paused:
        start_text = text("continue", language)
        start_enabled = True
    else:
        start_text = text("running", language)
        start_enabled = False

    # 暂停状态下，“开始/恢复”动作已经承担继续计时的入口；这里禁用“暂停”动作，
    # 避免托盘菜单同时出现两个“继续”，让用户无法判断两个入口是否有不同含义。
    pause_enabled = is_started and not is_paused and not is_on_break and not is_waiting_break_confirmation

    return TrayMenuState(
        start_text=start_text,
        start_enabled=start_enabled,
        pause_text=text("pause", language),
        pause_enabled=pause_enabled,
        break_enabled=is_started and not is_on_break and not is_waiting_break_confirmation,
        # 未开始时没有可重置的进度；禁用动作还能避免“重置”被误解成另一种开始方式。
        reset_enabled=is_started and not is_on_break and not is_waiting_break_confirmation,
    )
