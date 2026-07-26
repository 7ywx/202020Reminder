from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Signal


@dataclass(slots=True, frozen=True)
class ActivitySnapshot:
    idle_seconds: int
    session_locked: bool
    foreground_fullscreen: bool
    resumed_from_sleep: bool = False


class SystemActivityMonitor(QObject):
    """Poll lightweight Windows activity signals without collecting app names."""

    activity_changed = Signal(object)

    def __init__(self, parent: QObject | None = None, *, interval_ms: int = 5000) -> None:
        super().__init__(parent)
        self.interval_ms = interval_ms
        self._last_poll: float | None = None
        self._last_snapshot: ActivitySnapshot | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(interval_ms)
        self.timer.timeout.connect(self.poll)

    def start(self) -> None:
        self._last_poll = monotonic()
        self.timer.start()
        self.poll()

    def stop(self) -> None:
        self.timer.stop()

    def poll(self, *, now: float | None = None) -> ActivitySnapshot:
        current = monotonic() if now is None else now
        sleep_gap_seconds = max(15.0, self.interval_ms / 1000 * 3)
        resumed = self._last_poll is not None and current - self._last_poll >= sleep_gap_seconds
        self._last_poll = current
        snapshot = ActivitySnapshot(
            idle_seconds=get_idle_seconds(),
            session_locked=is_session_locked(),
            foreground_fullscreen=is_foreground_fullscreen(),
            resumed_from_sleep=resumed,
        )
        comparable = ActivitySnapshot(
            idle_seconds=snapshot.idle_seconds,
            session_locked=snapshot.session_locked,
            foreground_fullscreen=snapshot.foreground_fullscreen,
        )
        if resumed or comparable != self._last_snapshot:
            self.activity_changed.emit(snapshot)
            self._last_snapshot = comparable
        return snapshot


def get_idle_seconds() -> int:
    if os.name != "nt":
        return 0

    class LastInputInfo(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LastInputInfo()
    info.cbSize = ctypes.sizeof(info)
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return 0
        current_tick = ctypes.c_uint(kernel32.GetTickCount()).value
        elapsed_ms = (current_tick - int(info.dwTime)) & 0xFFFFFFFF
    except (AttributeError, OSError):
        return 0
    return max(0, elapsed_ms // 1000)


def is_session_locked() -> bool:
    if os.name != "nt":
        return False
    desktop_switch = 0x0100
    try:
        user32 = ctypes.windll.user32
        user32.OpenInputDesktop.restype = ctypes.c_void_p
        desktop = user32.OpenInputDesktop(0, False, desktop_switch)
        if not desktop:
            return True
        user32.CloseDesktop(ctypes.c_void_p(desktop))
    except (AttributeError, OSError):
        return False
    return False


def is_foreground_fullscreen() -> bool:
    if os.name != "nt":
        return False

    class Rect(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    class MonitorInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint),
            ("rcMonitor", Rect),
            ("rcWork", Rect),
            ("dwFlags", ctypes.c_uint),
        ]

    user32 = ctypes.windll.user32
    try:
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        user32.GetShellWindow.restype = ctypes.c_void_p
        user32.GetDesktopWindow.restype = ctypes.c_void_p
        user32.MonitorFromWindow.restype = ctypes.c_void_p
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(Rect)]
        user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MonitorInfo)]
        window = user32.GetForegroundWindow()
        if not window or window in (user32.GetShellWindow(), user32.GetDesktopWindow()):
            return False
        process_id = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(window, ctypes.byref(process_id))
        if process_id.value == os.getpid():
            return False
        window_rect = Rect()
        if not user32.GetWindowRect(window, ctypes.byref(window_rect)):
            return False
        monitor = user32.MonitorFromWindow(window, 2)
        monitor_info = MonitorInfo()
        monitor_info.cbSize = ctypes.sizeof(monitor_info)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(monitor_info)):
            return False
    except (AttributeError, OSError):
        return False

    tolerance = 2
    bounds = monitor_info.rcMonitor
    return (
        window_rect.left <= bounds.left + tolerance
        and window_rect.top <= bounds.top + tolerance
        and window_rect.right >= bounds.right - tolerance
        and window_rect.bottom >= bounds.bottom - tolerance
    )
