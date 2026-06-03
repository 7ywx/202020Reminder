from __future__ import annotations

from dataclasses import dataclass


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
) -> TrayMenuState:
    """计算托盘菜单动作状态，避免测试时必须启动 Qt 窗口环境。"""
    if is_waiting_break_confirmation:
        start_text = f"开始休息{break_seconds}秒"
        start_enabled = True
    elif not is_started:
        start_text = "开始"
        start_enabled = True
    elif is_paused:
        start_text = "继续"
        start_enabled = True
    else:
        start_text = "正在计时"
        start_enabled = False

    # 暂停状态下，“开始/恢复”动作已经承担继续计时的入口；这里禁用“暂停”动作，
    # 避免托盘菜单同时出现两个“继续”，让用户无法判断两个入口是否有不同含义。
    pause_enabled = is_started and not is_paused and not is_on_break and not is_waiting_break_confirmation

    return TrayMenuState(
        start_text=start_text,
        start_enabled=start_enabled,
        pause_text="暂停",
        pause_enabled=pause_enabled,
        break_enabled=is_started and not is_on_break and not is_waiting_break_confirmation,
        reset_enabled=not is_on_break and not is_waiting_break_confirmation,
    )
