from __future__ import annotations

from typing import Any

from twenty_twenty_twenty_reminder import startup


class FakeKey:
    def __enter__(self) -> "FakeKey":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class FakeRegistry:
    HKEY_CURRENT_USER = object()
    KEY_READ = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def OpenKey(self, *_args: Any) -> FakeKey:  # noqa: N802
        return FakeKey()

    def CreateKeyEx(self, *_args: Any) -> FakeKey:  # noqa: N802
        return FakeKey()

    def QueryValueEx(self, _key: FakeKey, name: str) -> tuple[str, int]:  # noqa: N802
        if name not in self.values:
            raise FileNotFoundError
        return self.values[name], self.REG_SZ

    def SetValueEx(self, _key: FakeKey, name: str, _reserved: int, _value_type: int, value: str) -> None:  # noqa: N802
        self.values[name] = value

    def DeleteValue(self, _key: FakeKey, name: str) -> None:  # noqa: N802
        if name not in self.values:
            raise FileNotFoundError
        del self.values[name]


def test_build_startup_command_quotes_exe_path() -> None:
    command = startup.build_startup_command(executable=r"C:\Program Files\202020Reminder\202020Reminder.exe", frozen=True)

    assert command == r'"C:\Program Files\202020Reminder\202020Reminder.exe"'


def test_build_startup_command_supports_source_run() -> None:
    command = startup.build_startup_command(executable=r"C:\Python312\python.exe", frozen=False)

    assert command == r"C:\Python312\python.exe -m twenty_twenty_twenty_reminder"


def test_startup_registry_enable_disable_and_match(monkeypatch) -> None:
    fake_registry = FakeRegistry()
    monkeypatch.setattr(startup, "winreg", fake_registry)
    monkeypatch.setattr(startup.sys, "executable", r"C:\Python312\python.exe")

    assert startup.is_startup_enabled() is False

    startup.enable_startup()

    assert fake_registry.values[startup.RUN_VALUE_NAME] == r"C:\Python312\python.exe -m twenty_twenty_twenty_reminder"
    assert startup.is_startup_enabled() is True

    fake_registry.values[startup.RUN_VALUE_NAME] = r"C:\Other\app.exe"
    assert startup.is_startup_enabled() is False

    startup.disable_startup()

    assert startup.RUN_VALUE_NAME not in fake_registry.values
