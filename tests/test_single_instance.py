from __future__ import annotations

import os
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from twenty_twenty_twenty_reminder.single_instance import SingleInstanceGuard  # noqa: E402


def test_second_instance_notifies_first() -> None:
    _app = QApplication.instance() or QApplication([])
    server_name = f"202020Reminder-test-{uuid4()}"
    first = SingleInstanceGuard(server_name)
    second = SingleInstanceGuard(server_name)
    activations: list[bool] = []
    first.activation_requested.connect(lambda: activations.append(True))

    try:
        assert first.acquire()
        assert second.acquire() is False
        QTest.qWait(150)
        assert activations == [True]
    finally:
        second.close()
        first.close()
