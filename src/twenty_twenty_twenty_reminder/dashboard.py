from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from PySide6.QtCharts import QBarCategoryAxis, QBarSeries, QBarSet, QChart, QChartView, QLineSeries, QValueAxis
from PySide6.QtCore import QMargins, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QCloseEvent, QColor, QCursor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QToolTip,
    QVBoxLayout,
    QWidget,
    QDialog,
)

from .constants import APP_DISPLAY_NAME, APP_VERSION, format_mmss
from .stats import DailyStats, HourlyStats, PeriodStats

if TYPE_CHECKING:
    from .app import EyeBreakController


BLUE = QColor("#1677ff")
GREEN = QColor("#16a86b")
ORANGE = QColor("#f97316")
YELLOW = QColor("#eab308")
INK = QColor("#0f2344")
MUTED = QColor("#64748b")
GRID = QColor("#e4eaf2")

WEEKDAY_NAMES = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def format_duration(total_seconds: int, *, zero_as_seconds: bool = False) -> str:
    seconds = max(0, int(total_seconds))
    if seconds == 0:
        return "0秒" if zero_as_seconds else "0分钟"
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}小时{minutes}分" if minutes else f"{hours}小时"
    if minutes:
        return f"{minutes}分{seconds}秒" if seconds and minutes < 5 else f"{minutes}分钟"
    return f"{seconds}秒"


class OutcomeTimelineWidget(QWidget):
    """Three aligned event rows below the hourly focus chart."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.hours = [HourlyStats() for _ in range(24)]
        self.setMinimumHeight(94)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_hours(self, hours: list[HourlyStats]) -> None:
        self.hours = list(hours[:24]) + [HourlyStats() for _ in range(max(0, 24 - len(hours)))]
        self.update()

    def _hour_at(self, x: float) -> int | None:
        left = 72.0
        width = max(1.0, self.width() - left - 18.0)
        if x < left or x > left + width:
            return None
        return min(23, max(0, int((x - left) / width * 24)))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802, ANN001
        hour = self._hour_at(event.position().x())
        if hour is None:
            QToolTip.hideText()
            return
        stats = self.hours[hour]
        QToolTip.showText(
            event.globalPosition().toPoint(),
            (
                f"{hour:02d}:00–{hour:02d}:59\n"
                f"用眼 {format_duration(stats.focus_seconds)}\n"
                f"完成 {stats.completed_breaks}次 · 跳过 {stats.skipped_breaks}次 · 稍后 {stats.snoozed_breaks}次\n"
                f"休息 {format_duration(stats.rest_seconds, zero_as_seconds=True)}"
            ),
            self,
        )

    def leaveEvent(self, event) -> None:  # noqa: N802, ANN001
        QToolTip.hideText()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802, ANN001
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#ffffff"))

        left = 72.0
        right = 18.0
        width = max(1.0, self.width() - left - right)
        row_height = self.height() / 3
        rows = (
            ("完成", GREEN, lambda hour: hour.completed_breaks),
            ("跳过", ORANGE, lambda hour: hour.skipped_breaks),
            ("稍后", YELLOW, lambda hour: hour.snoozed_breaks),
        )

        painter.setFont(QFont(self.font().family(), 9))
        for row_index, (label, color, getter) in enumerate(rows):
            y = row_height * (row_index + 0.5)
            painter.setPen(MUTED)
            painter.drawText(QRectF(10, y - 10, 52, 20), Qt.AlignmentFlag.AlignVCenter, label)
            painter.setPen(QPen(GRID, 1, Qt.PenStyle.DotLine))
            painter.drawLine(QPointF(left, y), QPointF(left + width, y))
            for hour_index, hour in enumerate(self.hours):
                count = getter(hour)
                if count <= 0:
                    continue
                x = left + (hour_index + 0.5) * width / 24
                badge_width = 18 if count < 10 else 25
                badge = QRectF(x - badge_width / 2, y - 10, badge_width, 20)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(badge, 8, 8)
                painter.setPen(QColor("#ffffff"))
                painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(count))


class DailyUsageChart(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hours = [HourlyStats() for _ in range(24)]
        self.chart_view = QChartView()
        self.chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.chart_view.setStyleSheet("background: #ffffff; border: 0;")
        self.chart_view.setMinimumHeight(210)
        self.timeline = OutcomeTimelineWidget()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.chart_view, 1)
        layout.addWidget(self.timeline)
        self.set_data(self._hours)

    def set_data(self, hours: list[HourlyStats]) -> None:
        self._hours = list(hours[:24]) + [HourlyStats() for _ in range(max(0, 24 - len(hours)))]
        focus_set = QBarSet("用眼时长（分钟）")
        focus_set.append([hour.focus_seconds / 60 for hour in self._hours])
        focus_set.setColor(BLUE)
        focus_set.setBorderColor(BLUE)
        focus_set.hovered.connect(self._show_hour_tooltip)

        series = QBarSeries()
        series.append(focus_set)
        series.setBarWidth(0.72)

        chart = QChart()
        chart.addSeries(series)
        chart.setBackgroundVisible(True)
        chart.setBackgroundBrush(QBrush(QColor("#ffffff")))
        chart.setBackgroundRoundness(0)
        chart.setDropShadowEnabled(False)
        chart.setPlotAreaBackgroundVisible(True)
        chart.setPlotAreaBackgroundBrush(QBrush(QColor("#ffffff")))
        chart.setMargins(QMargins(4, 4, 8, 0))
        chart.legend().hide()

        axis_x = QBarCategoryAxis()
        # QBarCategoryAxis requires category strings to be unique; repeated blank
        # labels collapse categories and shift the bars away from their hours.
        axis_x.append([str(hour) for hour in range(24)])
        axis_x.setLabelsColor(MUTED)
        axis_x.setGridLineVisible(False)
        axis_x.setTitleText("小时")
        axis_x.setTitleBrush(MUTED)

        axis_y = QValueAxis()
        axis_y.setRange(0, 60)
        axis_y.setTickCount(4)
        axis_y.setLabelFormat("%.0f")
        axis_y.setLabelsColor(MUTED)
        axis_y.setGridLineColor(GRID)
        axis_y.setTitleText("分钟")
        axis_y.setTitleBrush(MUTED)

        chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
        series.attachAxis(axis_x)
        series.attachAxis(axis_y)
        self.chart_view.setChart(chart)
        self.timeline.set_hours(self._hours)

    def _show_hour_tooltip(self, status: bool, index: int) -> None:
        if not status or not 0 <= index < len(self._hours):
            QToolTip.hideText()
            return
        stats = self._hours[index]
        QToolTip.showText(
            QCursor.pos(),
            (
                f"{index:02d}:00–{index:02d}:59\n"
                f"用眼 {format_duration(stats.focus_seconds)}\n"
                f"完成 {stats.completed_breaks}次 · 跳过 {stats.skipped_breaks}次 · 稍后 {stats.snoozed_breaks}次\n"
                f"休息 {format_duration(stats.rest_seconds, zero_as_seconds=True)}"
            ),
            self.chart_view,
        )


class WeeklyCompletionChart(QChartView):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._days: tuple[DailyStats, ...] = ()
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setStyleSheet("background: #ffffff; border: 0;")
        self.setMinimumHeight(304)

    def set_data(self, days: tuple[DailyStats, ...]) -> None:
        self._days = days
        completed_set = QBarSet("完成次数")
        completed_set.append([day.completed_breaks for day in days])
        completed_set.setColor(BLUE)
        completed_set.setBorderColor(BLUE)
        completed_set.hovered.connect(self._show_bar_tooltip)

        bars = QBarSeries()
        bars.append(completed_set)
        bars.setBarWidth(0.56)

        rate_line = QLineSeries()
        rate_line.setName("完成率")
        rate_line.setColor(GREEN)
        rate_line.setPen(QPen(GREEN, 3))
        rate_line.setPointsVisible(True)
        rate_line.setMarkerSize(8)
        for index, day in enumerate(days):
            if day.reminder_opportunities:
                rate_line.append(index, day.completion_rate * 100)
        rate_line.hovered.connect(self._show_line_tooltip)

        chart = QChart()
        chart.addSeries(bars)
        chart.addSeries(rate_line)
        chart.setBackgroundVisible(True)
        chart.setBackgroundBrush(QBrush(QColor("#ffffff")))
        chart.setBackgroundRoundness(0)
        chart.setDropShadowEnabled(False)
        chart.setPlotAreaBackgroundVisible(True)
        chart.setPlotAreaBackgroundBrush(QBrush(QColor("#ffffff")))
        chart.setMargins(QMargins(4, 4, 8, 4))
        chart.legend().setAlignment(Qt.AlignmentFlag.AlignBottom)
        chart.legend().setLabelColor(MUTED)

        axis_categories = QBarCategoryAxis()
        axis_categories.append(list(WEEKDAY_NAMES))
        axis_categories.setLabelsColor(MUTED)
        axis_categories.setGridLineVisible(False)

        max_completed = max((day.completed_breaks for day in days), default=0)
        axis_counts = QValueAxis()
        axis_counts.setRange(0, max(4, max_completed + 1))
        axis_counts.setTickCount(max(3, min(6, max_completed + 2)))
        axis_counts.setLabelFormat("%.0f")
        axis_counts.setLabelsColor(MUTED)
        axis_counts.setGridLineColor(GRID)
        axis_counts.setTitleText("完成次数")
        axis_counts.setTitleBrush(MUTED)

        axis_line_x = QValueAxis()
        axis_line_x.setRange(-0.5, 6.5)
        axis_line_x.setVisible(False)

        axis_rate = QValueAxis()
        axis_rate.setRange(0, 100)
        axis_rate.setTickCount(5)
        axis_rate.setLabelFormat("%.0f%%")
        axis_rate.setLabelsColor(GREEN)
        axis_rate.setGridLineVisible(False)
        axis_rate.setTitleText("完成率")
        axis_rate.setTitleBrush(GREEN)

        chart.addAxis(axis_categories, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(axis_counts, Qt.AlignmentFlag.AlignLeft)
        chart.addAxis(axis_line_x, Qt.AlignmentFlag.AlignTop)
        chart.addAxis(axis_rate, Qt.AlignmentFlag.AlignRight)
        bars.attachAxis(axis_categories)
        bars.attachAxis(axis_counts)
        rate_line.attachAxis(axis_line_x)
        rate_line.attachAxis(axis_rate)
        self.setChart(chart)

    def _tooltip_text(self, index: int) -> str:
        day = self._days[index]
        rate = f"{day.completion_rate * 100:.0f}%" if day.reminder_opportunities else "--"
        return (
            f"{day.day.month}月{day.day.day}日 {WEEKDAY_NAMES[day.day.weekday()]}\n"
            f"完成 {day.completed_breaks}次 · 完成率 {rate}\n"
            f"用眼 {format_duration(day.total_focus_seconds)}\n"
            f"跳过 {day.skipped_breaks}次 · 稍后 {day.snoozed_breaks}次\n"
            f"休息 {format_duration(day.total_rest_seconds, zero_as_seconds=True)}"
        )

    def _show_bar_tooltip(self, status: bool, index: int) -> None:
        if status and 0 <= index < len(self._days):
            QToolTip.showText(QCursor.pos(), self._tooltip_text(index), self)
        else:
            QToolTip.hideText()

    def _show_line_tooltip(self, point: QPointF, status: bool) -> None:
        index = round(point.x())
        if status and 0 <= index < len(self._days):
            QToolTip.showText(QCursor.pos(), self._tooltip_text(index), self)
        else:
            QToolTip.hideText()


class StatCard(QFrame):
    def __init__(self, title: str, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setMinimumHeight(96)
        self.setStyleSheet(
            f"QFrame#statCard {{ background: #ffffff; border: 1px solid #dfe7f1; "
            f"border-left: 4px solid {accent}; border-radius: 12px; }}"
        )
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.value_label = QLabel("--")
        self.value_label.setObjectName("cardValue")
        self.note_label = QLabel()
        self.note_label.setObjectName("cardNote")
        self.note_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 11, 14, 11)
        layout.setSpacing(2)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.note_label)

    def set_content(self, value: str, note: str) -> None:
        self.value_label.setText(value)
        self.note_label.setText(note)


class DashboardDialog(QDialog):
    def __init__(self, controller: "EyeBreakController", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        today = date.today()
        self.mode = "day"
        self.selected_day = today
        self.selected_week_start = today - timedelta(days=today.weekday())
        self._last_today = today
        self._last_stats_signature: tuple[object, ...] | None = None

        self.setWindowTitle(f"控制面板 - {APP_DISPLAY_NAME} v{APP_VERSION}")
        self.resize(1180, 780)
        self.setMinimumSize(900, 640)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setStyleSheet(self._style_sheet())

        self._build_ui()
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(1000)
        self.refresh_timer.timeout.connect(self.refresh)
        self.refresh_timer.start()
        self.refresh(force_statistics=True)

    @staticmethod
    def _style_sheet() -> str:
        return """
            QDialog { background: #f4f7fb; color: #0f2344; }
            QWidget#dashboardContent { background: #f4f7fb; }
            QLabel#pageTitle { font-size: 25px; font-weight: 800; color: #0b1f3a; }
            QLabel#pageSubtitle, QLabel#countdownTitle { font-size: 13px; color: #64748b; }
            QLabel#countdownValue { font-size: 52px; font-weight: 900; color: #071d3d; }
            QLabel#statusPill { padding: 7px 13px; border-radius: 13px; background: #e8f8ef; color: #15804f; font-weight: 700; }
            QLabel#nextLabel { color: #475569; }
            QFrame#insightCard { background: #f7fbff; border: 1px solid #cfe1fb; border-left: 4px solid #1677ff; border-radius: 12px; }
            QLabel#insightTitle { font-size: 15px; font-weight: 700; color: #17345f; }
            QLabel#insightDetail { color: #64748b; }
            QPushButton { min-height: 34px; padding: 0 14px; border: 1px solid #ccd7e6; border-radius: 8px; background: #ffffff; color: #17345f; }
            QPushButton:hover { border-color: #82b4f7; background: #f7fbff; }
            QPushButton:disabled { color: #a5b2c3; background: #f5f7fa; }
            QPushButton#segmentButton { min-width: 70px; border-radius: 8px; font-weight: 700; }
            QPushButton#segmentButton:checked { color: #ffffff; background: #1677ff; border-color: #1677ff; }
            QPushButton#primaryButton { color: #ffffff; background: #1677ff; border-color: #1677ff; font-weight: 700; }
            QPushButton#primaryButton:hover { background: #0c68e9; }
            QFrame#chartCard { background: #ffffff; border: 1px solid #dfe7f1; border-radius: 14px; }
            QLabel#chartTitle { font-size: 17px; font-weight: 750; color: #17345f; }
            QLabel#dateLabel { font-size: 14px; font-weight: 700; color: #17345f; }
            QLabel#emptyLabel { padding: 7px 10px; border-radius: 7px; background: #f8fafc; color: #64748b; }
            QLabel#cardTitle { color: #64748b; font-size: 12px; }
            QLabel#cardValue { color: #0b1f3a; font-size: 21px; font-weight: 800; }
            QLabel#cardNote { color: #64748b; font-size: 11px; }
            QProgressBar { min-height: 8px; max-height: 8px; border: 0; border-radius: 4px; background: #dfe6ef; }
            QProgressBar::chunk { border-radius: 4px; background: #1677ff; }
            QScrollArea { border: 0; background: transparent; }
        """

    def _build_ui(self) -> None:
        content = QWidget()
        content.setObjectName("dashboardContent")
        page = QVBoxLayout(content)
        page.setContentsMargins(22, 20, 22, 18)
        page.setSpacing(14)

        title_block = QVBoxLayout()
        title = QLabel("20-20-20 用眼与休息统计")
        title.setObjectName("pageTitle")
        subtitle = QLabel("应用内计时数据 · 仅保存在本机")
        subtitle.setObjectName("pageSubtitle")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)

        self.status_label = QLabel()
        self.status_label.setObjectName("statusPill")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next_label = QLabel()
        self.next_label.setObjectName("nextLabel")
        self.next_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.next_label.setWordWrap(True)
        self.next_label.setMaximumWidth(360)

        header = QHBoxLayout()
        header.addLayout(title_block)
        header.addStretch(1)
        header.addWidget(self.status_label)
        header.addWidget(self.next_label)
        page.addLayout(header)

        self.countdown_title = QLabel("本轮用眼倒计时")
        self.countdown_title.setObjectName("countdownTitle")
        self.countdown_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdown_value = QLabel()
        self.countdown_value.setObjectName("countdownValue")
        self.countdown_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdown_bar = QProgressBar()
        self.countdown_bar.setTextVisible(False)
        page.addWidget(self.countdown_title)
        page.addWidget(self.countdown_value)
        page.addWidget(self.countdown_bar)

        insight_card = QFrame()
        insight_card.setObjectName("insightCard")
        insight_layout = QVBoxLayout(insight_card)
        insight_layout.setContentsMargins(18, 12, 18, 12)
        insight_layout.setSpacing(3)
        self.insight_title = QLabel()
        self.insight_title.setObjectName("insightTitle")
        self.insight_detail = QLabel()
        self.insight_detail.setObjectName("insightDetail")
        self.insight_detail.setWordWrap(True)
        insight_layout.addWidget(self.insight_title)
        insight_layout.addWidget(self.insight_detail)
        page.addWidget(insight_card)

        period_toolbar = QHBoxLayout()
        self.day_button = QPushButton("日")
        self.week_button = QPushButton("周")
        for button in (self.day_button, self.week_button):
            button.setObjectName("segmentButton")
            button.setCheckable(True)
        self.day_button.setChecked(True)
        mode_group = QButtonGroup(self)
        mode_group.setExclusive(True)
        mode_group.addButton(self.day_button)
        mode_group.addButton(self.week_button)
        self.day_button.clicked.connect(lambda: self.set_mode("day"))
        self.week_button.clicked.connect(lambda: self.set_mode("week"))

        self.previous_button = QPushButton()
        self.previous_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowBack))
        self.previous_button.setToolTip("上一周期")
        self.previous_button.setAccessibleName("上一周期")
        self.previous_button.clicked.connect(lambda: self.navigate_period(-1))
        self.next_button = QPushButton()
        self.next_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowForward))
        self.next_button.setToolTip("下一周期")
        self.next_button.setAccessibleName("下一周期")
        self.next_button.clicked.connect(lambda: self.navigate_period(1))
        self.current_button = QPushButton("回到今天")
        self.current_button.clicked.connect(self.go_current)
        self.date_label = QLabel()
        self.date_label.setObjectName("dateLabel")
        self.date_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        period_toolbar.addWidget(self.day_button)
        period_toolbar.addWidget(self.week_button)
        period_toolbar.addSpacing(12)
        period_toolbar.addWidget(self.previous_button)
        period_toolbar.addWidget(self.date_label, 1)
        period_toolbar.addWidget(self.next_button)
        period_toolbar.addWidget(self.current_button)
        page.addLayout(period_toolbar)

        chart_card = QFrame()
        chart_card.setObjectName("chartCard")
        chart_card.setMinimumHeight(370)
        chart_card.setMaximumHeight(410)
        chart_layout = QVBoxLayout(chart_card)
        chart_layout.setContentsMargins(14, 12, 14, 10)
        chart_layout.setSpacing(5)
        self.chart_title = QLabel()
        self.chart_title.setObjectName("chartTitle")
        self.empty_label = QLabel()
        self.empty_label.setObjectName("emptyLabel")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.daily_chart = DailyUsageChart()
        self.weekly_chart = WeeklyCompletionChart()
        self.chart_stack = QStackedWidget()
        self.chart_stack.addWidget(self.daily_chart)
        self.chart_stack.addWidget(self.weekly_chart)
        chart_layout.addWidget(self.chart_title)
        chart_layout.addWidget(self.empty_label)
        chart_layout.addWidget(self.chart_stack, 1)
        page.addWidget(chart_card)

        card_specs = (
            ("completed", "已完成休息", "#1677ff"),
            ("skipped", "跳过休息", "#f97316"),
            ("snoozed", "稍后提醒", "#eab308"),
            ("rest", "累计休息", "#16a86b"),
            ("rate", "完成率", "#7c3aed"),
            ("longest", "最长连续用眼", "#2563eb"),
            ("pace", "平均每2小时完成", "#10b981"),
            ("focus", "总用眼时长", "#8b5cf6"),
        )
        self.cards: dict[str, StatCard] = {}
        cards_layout = QGridLayout()
        cards_layout.setHorizontalSpacing(12)
        cards_layout.setVerticalSpacing(10)
        for index, (key, card_title, accent) in enumerate(card_specs):
            card = StatCard(card_title, accent)
            self.cards[key] = card
            cards_layout.addWidget(card, index // 4, index % 4)
        for column in range(4):
            cards_layout.setColumnStretch(column, 1)
        page.addLayout(cards_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)

        self.start_button = QPushButton("开始")
        self.start_button.setObjectName("primaryButton")
        self.pause_button = QPushButton("暂停")
        self.break_now_button = QPushButton("立即休息")
        self.reset_button = QPushButton("重置计时")
        minimize_button = QPushButton("最小化到任务栏")
        close_button = QPushButton("隐藏到托盘")
        self.start_button.clicked.connect(self.controller.start_or_resume)
        self.pause_button.clicked.connect(self.controller.toggle_pause)
        self.break_now_button.clicked.connect(lambda: self.controller.request_break(manual=True))
        self.reset_button.clicked.connect(self.controller.reset_work_timer)
        minimize_button.clicked.connect(self.showMinimized)
        close_button.clicked.connect(self.close)

        actions = QHBoxLayout()
        actions.setContentsMargins(14, 10, 14, 10)
        actions.setSpacing(10)
        actions.addWidget(self.start_button, 1)
        actions.addWidget(self.pause_button, 1)
        actions.addWidget(self.break_now_button, 1)
        actions.addWidget(self.reset_button, 1)
        actions.addStretch(1)
        actions.addWidget(minimize_button)
        actions.addWidget(close_button)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(scroll, 1)
        root.addLayout(actions)

    def set_mode(self, mode: str) -> None:
        if mode not in {"day", "week"} or self.mode == mode:
            return
        self.mode = mode
        self.day_button.setChecked(mode == "day")
        self.week_button.setChecked(mode == "week")
        self.chart_stack.setCurrentIndex(0 if mode == "day" else 1)
        self._last_stats_signature = None
        self.refresh(force_statistics=True)

    def navigate_period(self, direction: int) -> None:
        today = date.today()
        if self.mode == "day":
            candidate = self.selected_day + timedelta(days=direction)
            self.selected_day = min(candidate, today)
        else:
            current_monday = today - timedelta(days=today.weekday())
            candidate = self.selected_week_start + timedelta(days=direction * 7)
            self.selected_week_start = min(candidate, current_monday)
        self._last_stats_signature = None
        self.refresh(force_statistics=True)

    def go_current(self) -> None:
        today = date.today()
        if self.mode == "day":
            self.selected_day = today
        else:
            self.selected_week_start = today - timedelta(days=today.weekday())
        self._last_stats_signature = None
        self.refresh(force_statistics=True)

    def _selected_period(self) -> PeriodStats:
        repository = self.controller.stats_repository
        if self.mode == "day":
            return repository.period(self.selected_day, self.selected_day)
        return repository.week(self.selected_week_start)

    def _previous_period(self) -> PeriodStats:
        repository = self.controller.stats_repository
        if self.mode == "day":
            previous_day = self.selected_day - timedelta(days=1)
            return repository.period(previous_day, previous_day)
        return repository.week(self.selected_week_start - timedelta(days=7))

    @staticmethod
    def _signature(period: PeriodStats, mode: str) -> tuple[object, ...]:
        day_values = tuple(
            (
                day.day,
                tuple(
                    (
                        hour.focus_seconds // 60,
                        hour.completed_breaks,
                        hour.skipped_breaks,
                        hour.snoozed_breaks,
                        hour.rest_seconds,
                    )
                    for hour in day.hours
                ),
                day.longest_focus_seconds,
            )
            for day in period.days
        )
        return (mode, day_values)

    def _refresh_navigation(self) -> None:
        today = date.today()
        if self.mode == "day":
            is_current = self.selected_day == today
            weekday = WEEKDAY_NAMES[self.selected_day.weekday()]
            prefix = "今天 · " if is_current else ""
            self.date_label.setText(
                f"{prefix}{self.selected_day.year}年{self.selected_day.month}月{self.selected_day.day}日 {weekday}"
            )
            self.current_button.setText("回到今天")
            self.chart_title.setText("每小时用眼与休息执行")
        else:
            current_monday = today - timedelta(days=today.weekday())
            is_current = self.selected_week_start == current_monday
            end = self.selected_week_start + timedelta(days=6)
            prefix = "本周 · " if is_current else ""
            self.date_label.setText(
                f"{prefix}{self.selected_week_start.year}年{self.selected_week_start.month}月{self.selected_week_start.day}日"
                f" – {end.month}月{end.day}日"
            )
            self.current_button.setText("回到本周")
            self.chart_title.setText("每日完成次数与完成率")
        self.next_button.setEnabled(not is_current)
        self.current_button.setEnabled(not is_current)

    def _refresh_statistics(self, *, force: bool = False) -> None:
        period = self._selected_period()
        signature = self._signature(period, self.mode)
        self._refresh_navigation()
        if not force and signature == self._last_stats_signature:
            return
        self._last_stats_signature = signature
        previous = self._previous_period()

        if self.mode == "day":
            self.daily_chart.set_data(period.days[0].hours)
        else:
            self.weekly_chart.set_data(period.days)

        if period.has_data:
            self.empty_label.hide()
        else:
            self.empty_label.setText("这一时间范围还没有记录；启动用眼计时后，数据会自动出现在这里。")
            self.empty_label.show()

        scope = "今天" if self.mode == "day" and self.selected_day == date.today() else "所选周期"
        self.insight_title.setText(
            f"{scope}记录用眼 {format_duration(period.total_focus_seconds)}，完成 {period.completed_breaks} 次休息"
        )
        if not period.has_data:
            self.insight_detail.setText("暂无可分析数据。应用不会读取 Windows 全局屏幕使用时间。")
        elif not previous.has_data:
            self.insight_detail.setText("暂无上一周期数据可供比较；继续使用后会显示完成率和用眼时长变化。")
        else:
            point_change = (period.completion_rate - previous.completion_rate) * 100
            focus_change = period.total_focus_seconds - previous.total_focus_seconds
            rate_text = f"完成率较上一周期 {point_change:+.0f} 个百分点"
            focus_text = f"用眼时长较上一周期 {'增加' if focus_change >= 0 else '减少'} {format_duration(abs(focus_change))}"
            self.insight_detail.setText(f"{rate_text}；{focus_text}。")

        rate_value = f"{period.completion_rate * 100:.0f}%" if period.reminder_opportunities else "--"
        rate_note = "暂无完成或跳过记录"
        if period.reminder_opportunities:
            if previous.reminder_opportunities:
                rate_note = f"较上一周期 {(period.completion_rate - previous.completion_rate) * 100:+.0f} 个百分点"
            else:
                rate_note = f"休息机会 {period.reminder_opportunities} 次"
        focus_note = "暂无上一周期数据"
        if previous.has_data:
            delta = period.total_focus_seconds - previous.total_focus_seconds
            focus_note = f"较上一周期 {'+' if delta >= 0 else '-'}{format_duration(abs(delta))}"

        self.cards["completed"].set_content(f"{period.completed_breaks}次", f"休息机会 {period.reminder_opportunities} 次")
        self.cards["skipped"].set_content(f"{period.skipped_breaks}次", "参与完成率计算")
        self.cards["snoozed"].set_content(f"{period.snoozed_breaks}次", "表示延后，不计入完成率")
        self.cards["rest"].set_content(
            format_duration(period.total_rest_seconds, zero_as_seconds=True), "实际完成休息时长"
        )
        self.cards["rate"].set_content(rate_value, rate_note)
        self.cards["longest"].set_content(format_duration(period.longest_focus_seconds), "完成或跳过时结算")
        pace_value = f"{period.completed_per_two_hours:.1f}次" if period.total_focus_seconds else "--"
        self.cards["pace"].set_content(pace_value, "按应用内用眼时长折算")
        self.cards["focus"].set_content(format_duration(period.total_focus_seconds), focus_note)

    def refresh(self, *, force_statistics: bool = False) -> None:
        today = date.today()
        if today != self._last_today:
            if self.selected_day == self._last_today:
                self.selected_day = today
            previous_week = self._last_today - timedelta(days=self._last_today.weekday())
            if self.selected_week_start == previous_week:
                self.selected_week_start = today - timedelta(days=today.weekday())
            self._last_today = today
            force_statistics = True

        work_total = self.controller.settings.work_minutes * 60
        break_total = self.controller.settings.break_seconds
        if self.controller.is_on_break:
            status = "正在休息"
            next_step = f"请看向远处，还剩 {self.controller.break_remaining} 秒"
            countdown_title = "休息倒计时"
            countdown_text = f"{self.controller.break_remaining}s"
            progress_total = max(1, break_total)
            progress_value = progress_total - max(0, self.controller.break_remaining)
            start_text = "休息中"
            start_enabled = False
            pause_enabled = False
            break_enabled = False
        elif self.controller.is_waiting_break_confirmation:
            status = "等待休息确认"
            next_step = "本轮已到，请开始休息、稍后提醒或跳过本次"
            countdown_title = "本轮用眼倒计时"
            countdown_text = "00:00"
            progress_total = max(1, work_total)
            progress_value = progress_total
            start_text = f"开始休息{break_total}秒"
            start_enabled = True
            pause_enabled = False
            break_enabled = False
        elif not self.controller.is_started:
            status = "未开始"
            next_step = f"点击开始，进入 {self.controller.settings.work_minutes} 分钟用眼计时"
            countdown_title = "本轮用眼倒计时"
            countdown_text = format_mmss(work_total)
            progress_total = max(1, work_total)
            progress_value = 0
            start_text = "开始"
            start_enabled = True
            pause_enabled = False
            break_enabled = False
        elif self.controller.is_paused:
            status = "已暂停"
            next_step = f"剩余 {format_mmss(self.controller.work_remaining)}，点击继续恢复计时"
            countdown_title = "本轮用眼倒计时"
            countdown_text = format_mmss(self.controller.work_remaining)
            progress_total = max(1, work_total)
            progress_value = progress_total - max(0, self.controller.work_remaining)
            start_text = "继续"
            start_enabled = True
            pause_enabled = False
            break_enabled = True
        else:
            status = "运行中"
            next_step = f"距离下次休息还有 {format_mmss(self.controller.work_remaining)}"
            countdown_title = "本轮用眼倒计时"
            countdown_text = format_mmss(self.controller.work_remaining)
            progress_total = max(1, work_total)
            progress_value = progress_total - max(0, self.controller.work_remaining)
            start_text = "正在计时"
            start_enabled = False
            pause_enabled = True
            break_enabled = True

        self.status_label.setText(status)
        self.next_label.setText(next_step)
        self.countdown_title.setText(countdown_title)
        self.countdown_value.setText(countdown_text)
        self.countdown_bar.setRange(0, progress_total)
        self.countdown_bar.setValue(progress_value)
        self.start_button.setText(start_text)
        self.start_button.setEnabled(start_enabled)
        self.pause_button.setEnabled(pause_enabled)
        self.break_now_button.setEnabled(break_enabled)
        self._refresh_statistics(force=force_statistics)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        event.ignore()
        self.hide()
        if self.controller.tray.isVisible():
            self.controller.tray.showMessage(
                APP_DISPLAY_NAME,
                "控制面板已隐藏到托盘，计时会继续运行。",
                QSystemTrayIcon.MessageIcon.Information,
                1800,
            )
