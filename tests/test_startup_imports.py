from __future__ import annotations

import os
import subprocess
import sys


def test_startup_path_defers_dashboard_and_avoids_qtnetwork() -> None:
    environment = os.environ.copy()
    environment.setdefault("QT_QPA_PLATFORM", "offscreen")
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; "
                "import twenty_twenty_twenty_reminder.app; "
                "assert 'twenty_twenty_twenty_reminder.dashboard' not in sys.modules; "
                "assert 'PySide6.QtCharts' not in sys.modules; "
                "assert 'PySide6.QtNetwork' not in sys.modules"
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )

    assert result.returncode == 0, result.stderr
