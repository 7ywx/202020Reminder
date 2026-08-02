from __future__ import annotations

import os
import sys
from pathlib import Path

# 离屏平台必须在导入 PySide6 前设置，否则无显示器的 CI 或自动验证环境会启动失败。
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from twenty_twenty_twenty_reminder.config import Settings  # noqa: E402
from twenty_twenty_twenty_reminder.dashboard import DashboardDialog  # noqa: E402
from twenty_twenty_twenty_reminder.stats import StatsRepository  # noqa: E402
from twenty_twenty_twenty_reminder.theme import apply_app_theme  # noqa: E402
from twenty_twenty_twenty_reminder.windows import SettingsDialog  # noqa: E402


class _TrayStub:
    def isVisible(self) -> bool:  # noqa: N802
        return False

    def showMessage(self, *_args: object) -> None:  # noqa: N802
        pass


class _ControllerStub:
    """提供渲染控制面板所需的最小接口，不启动托盘、计时器或网络请求。"""

    def __init__(self) -> None:
        self.settings = Settings(theme="dark", language="zh_CN", start_paused=True)
        self.stats_repository = StatsRepository(PROJECT_ROOT / "build" / "render-preview-stats.json")
        self.is_started = False
        self.is_paused = True
        self.is_waiting_break_confirmation = False
        self.is_on_break = False
        self.is_checking_for_updates = False
        self.work_remaining = self.settings.work_minutes * 60
        self.break_remaining = self.settings.break_seconds
        self.tray = _TrayStub()

    def start_or_resume(self) -> None:
        pass

    def toggle_pause(self) -> None:
        pass

    def request_break(self, *, manual: bool = False) -> None:
        del manual

    def reset_work_timer_preserving_state(self) -> None:
        pass

    def open_settings(self, parent=None) -> None:
        del parent

    def check_for_updates(self, parent=None) -> None:
        del parent

    def export_diagnostics(self, parent=None) -> None:
        del parent

    def show_about(self, parent=None) -> None:
        del parent


def _save(widget, path: Path) -> None:  # noqa: ANN001
    widget.show()
    QApplication.processEvents()
    if not widget.grab().save(str(path)):
        raise RuntimeError(f"无法保存界面预览：{path}")


def main() -> int:
    output_dir = PROJECT_ROOT / "docs" / "images" / "screenshots"
    output_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    # 与真实入口保持一致，否则 Qt 的离屏平台可能选到不含中文字形的测试字体，
    # 截图会出现方框但实际窗口正常，造成错误的视觉验收结论。
    app.setFont(QFont("Microsoft YaHei UI", 9))
    apply_app_theme(app, "dark")

    settings = Settings(theme="dark", language="zh_CN", auto_pause_idle=False)
    settings_dialog = SettingsDialog(settings)
    _save(settings_dialog, output_dir / "settings-dialog-dark.png")

    dashboard = DashboardDialog(_ControllerStub())
    dashboard.resize(1180, 780)
    _save(dashboard, output_dir / "control-panel-dark.png")
    # 计划约定的 900×640 是控制面板最小支持尺寸，单独留图可防止底栏按钮在
    # 较窄窗口中发生截断或重叠；设置按钮保留键盘焦点，用于同时验证焦点边界。
    dashboard.resize(900, 640)
    dashboard.settings_button.setFocus(Qt.FocusReason.TabFocusReason)
    _save(dashboard, output_dir / "control-panel-dark-900x640.png")

    # 菜单是独立顶层窗口，必须先通过真实按钮展开再截图，才能验证深色菜单继承、
    # 分隔线、弹出指示和低频动作顺序，而不是只检查一段 QSS 字符串。
    # popup() 不会进入阻塞式菜单事件循环，适合离屏验收；showMenu() 在无真实桌面的
    # 环境里可能一直等待用户关闭菜单，导致截图脚本挂起。
    menu_position = dashboard.more_button.mapToGlobal(dashboard.more_button.rect().topLeft())
    dashboard.more_menu.popup(menu_position)
    QApplication.processEvents()
    if not dashboard.more_menu.grab().save(str(output_dir / "more-menu-dark-default.png")):
        raise RuntimeError("无法保存更多菜单默认态预览")

    # 同一张验收图同时覆盖禁用项、悬停项和分隔线；setActiveAction 等价于键盘或
    # 鼠标选中，不依赖自动化环境真的移动系统指针。
    dashboard.set_update_checking(True)
    dashboard.more_menu.setActiveAction(dashboard.diagnostics_action)
    QApplication.processEvents()
    if not dashboard.more_menu.grab().save(str(output_dir / "more-menu-dark.png")):
        raise RuntimeError("无法保存更多菜单预览")

    dashboard.more_menu.hide()
    dashboard.hide()
    settings_dialog.hide()
    dashboard.deleteLater()
    settings_dialog.deleteLater()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
