from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

import shiboken6
from PySide6.QtCore import QObject, QWinEventNotifier, Signal

from .constants import APP_DISPLAY_NAME

DEFAULT_INSTANCE_NAME = f"{APP_DISPLAY_NAME}-single-instance"
ERROR_ALREADY_EXISTS = 183
if sys.platform == "win32":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateEventW.restype = wintypes.HANDLE
    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    _kernel32.SetEvent.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:  # pragma: no cover - the packaged application targets Windows
    _kernel32 = None


class SingleInstanceGuard(QObject):
    """Use lightweight Win32 kernel objects to enforce and activate one instance."""

    activation_requested = Signal()

    def __init__(self, instance_name: str = DEFAULT_INSTANCE_NAME, parent: QObject | None = None) -> None:
        super().__init__(parent)
        safe_name = instance_name.replace("\\", "-")
        self.mutex_name = rf"Local\{safe_name}-mutex"
        self.activation_event_name = rf"Local\{safe_name}-activate"
        self._mutex_handle: int | None = None
        self._activation_event_handle: int | None = None
        self._owns_mutex = False
        self._activation_notifier: QWinEventNotifier | None = None

    def acquire(self, *, timeout_ms: int = 350) -> bool:
        del timeout_ms  # Kept for API compatibility with the former QLocalSocket guard.
        if _kernel32 is None:
            raise RuntimeError("SingleInstanceGuard requires Windows")
        if self._owns_mutex:
            return True

        activation_event = _kernel32.CreateEventW(None, False, False, self.activation_event_name)
        if not activation_event:
            raise ctypes.WinError(ctypes.get_last_error())

        ctypes.set_last_error(0)
        mutex = _kernel32.CreateMutexW(None, True, self.mutex_name)
        if not mutex:
            _kernel32.CloseHandle(activation_event)
            raise ctypes.WinError(ctypes.get_last_error())

        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            _kernel32.SetEvent(activation_event)
            _kernel32.CloseHandle(mutex)
            _kernel32.CloseHandle(activation_event)
            return False

        self._mutex_handle = mutex
        self._activation_event_handle = activation_event
        self._owns_mutex = True
        native_event_handle = shiboken6.Shiboken.VoidPtr(activation_event)
        self._activation_notifier = QWinEventNotifier(native_event_handle, self)
        self._activation_notifier.activated.connect(self._on_activation_event)
        return True

    def _on_activation_event(self) -> None:
        self.activation_requested.emit()

    def close(self) -> None:
        if _kernel32 is None or not self._owns_mutex:
            return
        if self._activation_notifier is not None:
            self._activation_notifier.setEnabled(False)
            self._activation_notifier.deleteLater()
            self._activation_notifier = None
        if self._activation_event_handle is not None:
            _kernel32.CloseHandle(self._activation_event_handle)
            self._activation_event_handle = None
        if self._mutex_handle is not None:
            _kernel32.CloseHandle(self._mutex_handle)
            self._mutex_handle = None
        self._owns_mutex = False
