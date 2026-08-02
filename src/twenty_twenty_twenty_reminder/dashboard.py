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
    QMenu,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
    QDialog,
)

from .constants import APP_DISPLAY_NAME, APP_VERSION, format_mmss
from .i18n import text
from .stats import DailyStats, HourlyStats, PeriodStats
from .theme import is_dark_theme, theme_tokens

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
WEEKDAY_NAMES_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def format_duration(total_seconds: int, *, zero_as_seconds: bool = False, language: str = "zh_CN") -> str:
    seconds = max(0, int(total_seconds))
    if seconds == 0:
        if language == "en":
            return "0 sec" if zero_as_seconds else "0 min"
        return "0秒" if zero_as_seconds else "0分钟"
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if language == "en":
        if hours:
            return f"{hours} hr {minutes} min" if minutes else f"{hours} hr"
        if minutes:
            return f"{minutes} min {seconds} sec" if seconds and minutes < 5 else f"{minutes} min"
        return f"{seconds} sec"
    if hours:
        return f"{hours}小时{minutes}分" if minutes else f"{hours}小时"
    if minutes:
        return f"{minutes}分{seconds}秒" if seconds and minutes < 5 else f"{minutes}分钟"
    return f"{seconds}秒"


class OutcomeTimelineWidget(QWidget):
    """Three aligned event rows below the hourly focus chart."""

    def __init__(self, language: str = "zh_CN", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.language = language
        self.hours = [HourlyStats() for _ in range(24)]
        self.dark_mode = False
        self.setMinimumHeight(94)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_hours(self, hours: list[HourlyStats]) -> None:
        self.hours = list(hours[:24]) + [HourlyStats() for _ in range(max(0, 24 - len(hours)))]
        self.update()

    def set_dark_mode(self, enabled: bool) -> None:
        self.dark_mode = enabled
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
        outcomes = (
            f"Done {stats.completed_breaks} · Skip {stats.skipped_breaks} · Later {stats.snoozed_breaks}"
            if self.language == "en"
            else f"完成 {stats.completed_breaks}次 · 跳过 {stats.skipped_breaks}次 · 稍后 {stats.snoozed_breaks}次"
        )
        QToolTip.showText(
            event.globalPosition().toPoint(),
            (
                f"{hour:02d}:00–{hour:02d}:59\n"
                f"{'Focus' if self.language == 'en' else '用眼'} "
                f"{format_duration(stats.focus_seconds, language=self.language)}\n"
                f"{outcomes}\n"
                f"{'Rest' if self.language == 'en' else '休息'} "
                f"{format_duration(stats.rest_seconds, zero_as_seconds=True, language=self.language)}"
            ),
            self,
        )

    def leaveEvent(self, event) -> None:  # noqa: N802, ANN001
        QToolTip.hideText()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802, ANN001
        del event
        colors = theme_tokens(dark=self.dark_mode)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(colors.surface))

        left = 72.0
        right = 18.0
        width = max(1.0, self.width() - left - right)
        row_height = self.height() / 3
        rows = (
            ("Done" if self.language == "en" else "完成", GREEN, lambda hour: hour.completed_breaks),
            ("Skip" if self.language == "en" else "跳过", ORANGE, lambda hour: hour.skipped_breaks),
            ("Later" if self.language == "en" else "稍后", YELLOW, lambda hour: hour.snoozed_breaks),
        )

        painter.setFont(QFont(self.font().family(), 9))
        for row_index, (label, color, getter) in enumerate(rows):
            y = row_height * (row_index + 0.5)
            painter.setPen(QColor(colors.text_muted))
            painter.drawText(QRectF(10, y - 10, 52, 20), Qt.AlignmentFlag.AlignVCenter, label)
            painter.setPen(QPen(QColor(colors.border), 1, Qt.PenStyle.DotLine))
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
                painter.setPen(QColor(colors.on_accent))
                painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(count))


class DailyUsageChart(QWidget):
    def __init__(self, language: str = "zh_CN", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.language = language
        self._hours = [HourlyStats() for _ in range(24)]
        self.dark_mode = False
        self.chart_view = QChartView()
        self.chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.chart_view.setStyleSheet("background: #ffffff; border: 0;")
        self.chart_view.setMinimumHeight(210)
        self.timeline = OutcomeTimelineWidget(language)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.chart_view, 1)
        layout.addWidget(self.timeline)
        self.set_data(self._hours)

    def set_dark_mode(self, enabled: bool) -> None:
        if self.dark_mode == enabled:
            return
        self.dark_mode = enabled
        self.timeline.set_dark_mode(enabled)
        colors = theme_tokens(dark=enabled)
        self.chart_view.setStyleSheet(f"background: {colors.surface}; border: 0;")
        self.set_data(self._hours)

    def set_data(self, hours: list[HourlyStats]) -> None:
        self._hours = list(hours[:24]) + [HourlyStats() for _ in range(max(0, 24 - len(hours)))]
        focus_set = QBarSet("Focus (minutes)" if self.language == "en" else "用眼时长（分钟）")
        focus_set.append([hour.focus_seconds / 60 for hour in self._hours])
        focus_set.setColor(BLUE)
        focus_set.setBorderColor(BLUE)
        focus_set.hovered.connect(self._show_hour_tooltip)

        series = QBarSeries()
        series.append(focus_set)
        series.setBarWidth(0.72)

        colors = theme_tokens(dark=self.dark_mode)
        surface = QColor(colors.surface)
        muted = QColor(colors.text_muted)
        grid = QColor(colors.border)
        chart = QChart()
        chart.addSeries(series)
        chart.setBackgroundVisible(True)
        chart.setBackgroundBrush(QBrush(surface))
        chart.setBackgroundRoundness(0)
        chart.setDropShadowEnabled(False)
        chart.setPlotAreaBackgroundVisible(True)
        chart.setPlotAreaBackgroundBrush(QBrush(surface))
        chart.setMargins(QMargins(4, 4, 8, 0))
        chart.legend().hide()

        axis_x = QBarCategoryAxis()
        # QBarCategoryAxis requires category strings to be unique; repeated blank
        # labels collapse categories and shift the bars away from their hours.
        axis_x.append([str(hour) for hour in range(24)])
        axis_x.setLabelsColor(muted)
        axis_x.setGridLineVisible(False)
        axis_x.setTitleText("Hour" if self.language == "en" else "小时")
        axis_x.setTitleBrush(muted)

        axis_y = QValueAxis()
        axis_y.setRange(0, 60)
        axis_y.setTickCount(4)
        axis_y.setLabelFormat("%.0f")
        axis_y.setLabelsColor(muted)
        axis_y.setGridLineColor(grid)
        axis_y.setTitleText("Minutes" if self.language == "en" else "分钟")
        axis_y.setTitleBrush(muted)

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
        outcomes = (
            f"Done {stats.completed_breaks} · Skip {stats.skipped_breaks} · Later {stats.snoozed_breaks}"
            if self.language == "en"
            else f"完成 {stats.completed_breaks}次 · 跳过 {stats.skipped_breaks}次 · 稍后 {stats.snoozed_breaks}次"
        )
        QToolTip.showText(
            QCursor.pos(),
            (
                f"{index:02d}:00–{index:02d}:59\n"
                f"{'Focus' if self.language == 'en' else '用眼'} "
                f"{format_duration(stats.focus_seconds, language=self.language)}\n"
                f"{outcomes}\n"
                f"{'Rest' if self.language == 'en' else '休息'} "
                f"{format_duration(stats.rest_seconds, zero_as_seconds=True, language=self.language)}"
            ),
            self.chart_view,
        )


class WeeklyCompletionChart(QChartView):
    def __init__(self, language: str = "zh_CN", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.language = language
        self._days: tuple[DailyStats, ...] = ()
        self.dark_mode = False
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setStyleSheet("background: #ffffff; border: 0;")
        self.setMinimumHeight(304)

    def set_dark_mode(self, enabled: bool) -> None:
        if self.dark_mode == enabled:
            return
        self.dark_mode = enabled
        colors = theme_tokens(dark=enabled)
        self.setStyleSheet(f"background: {colors.surface}; border: 0;")
        self.set_data(self._days)

    def set_data(self, days: tuple[DailyStats, ...]) -> None:
        self._days = days
        colors = theme_tokens(dark=self.dark_mode)
        surface = QColor(colors.surface)
        muted = QColor(colors.text_muted)
        grid = QColor(colors.border)
        completed_set = QBarSet("Completed" if self.language == "en" else "完成次数")
        completed_set.append([day.completed_breaks for day in days])
        completed_set.setColor(BLUE)
        completed_set.setBorderColor(BLUE)
        completed_set.hovered.connect(self._show_bar_tooltip)

        bars = QBarSeries()
        bars.append(completed_set)
        bars.setBarWidth(0.56)

        rate_line = QLineSeries()
        rate_line.setName("Completion rate" if self.language == "en" else "完成率")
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
        chart.setBackgroundBrush(QBrush(surface))
        chart.setBackgroundRoundness(0)
        chart.setDropShadowEnabled(False)
        chart.setPlotAreaBackgroundVisible(True)
        chart.setPlotAreaBackgroundBrush(QBrush(surface))
        chart.setMargins(QMargins(4, 4, 8, 4))
        chart.legend().setAlignment(Qt.AlignmentFlag.AlignBottom)
        chart.legend().setLabelColor(muted)

        axis_categories = QBarCategoryAxis()
        axis_categories.append(list(WEEKDAY_NAMES_EN if self.language == "en" else WEEKDAY_NAMES))
        axis_categories.setLabelsColor(muted)
        axis_categories.setGridLineVisible(False)

        max_completed = max((day.completed_breaks for day in days), default=0)
        axis_counts = QValueAxis()
        axis_counts.setRange(0, max(4, max_completed + 1))
        axis_counts.setTickCount(max(3, min(6, max_completed + 2)))
        axis_counts.setLabelFormat("%.0f")
        axis_counts.setLabelsColor(muted)
        axis_counts.setGridLineColor(grid)
        axis_counts.setTitleText("Completed" if self.language == "en" else "完成次数")
        axis_counts.setTitleBrush(muted)

        axis_line_x = QValueAxis()
        axis_line_x.setRange(-0.5, 6.5)
        axis_line_x.setVisible(False)

        axis_rate = QValueAxis()
        axis_rate.setRange(0, 100)
        axis_rate.setTickCount(5)
        axis_rate.setLabelFormat("%.0f%%")
        axis_rate.setLabelsColor(GREEN)
        axis_rate.setGridLineVisible(False)
        axis_rate.setTitleText("Completion rate" if self.language == "en" else "完成率")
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
        if self.language == "en":
            return (
                f"{day.day:%Y-%m-%d} {WEEKDAY_NAMES_EN[day.day.weekday()]}\n"
                f"Completed {day.completed_breaks} · rate {rate}\n"
                f"Focus {format_duration(day.total_focus_seconds, language=self.language)}\n"
                f"Skipped {day.skipped_breaks} · later {day.snoozed_breaks}\n"
                f"Rest {format_duration(day.total_rest_seconds, zero_as_seconds=True, language=self.language)}"
            )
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
        self.accent = accent
        self.setObjectName("statCard")
        self.setMinimumHeight(96)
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

    def apply_theme(self, *, dark: bool) -> None:
        colors = theme_tokens(dark=dark)
        self.setStyleSheet(
            f"QFrame#statCard {{ background: {colors.surface}; border: 1px solid {colors.border}; "
            f"border-left: 4px solid {self.accent}; border-radius: 12px; }}"
        )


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

        self.setWindowTitle(f"{self._t('dashboard_title')} - {APP_DISPLAY_NAME} v{APP_VERSION}")
        self.resize(1180, 780)
        self.setMinimumSize(900, 640)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self._build_ui()
        self.apply_theme()
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(1000)
        self.refresh_timer.timeout.connect(self.refresh)
        self.refresh_timer.start()
        self.refresh(force_statistics=True)

    @staticmethod
    def _style_sheet(*, dark: bool) -> str:
        colors = theme_tokens(dark=dark)
        return f"""
            QDialog {{ background: {colors.window}; color: {colors.text}; }}
            QWidget#dashboardContent {{ background: {colors.window}; }}
            QWidget#actionBar {{ background: {colors.surface}; border-top: 1px solid {colors.border}; }}
            QLabel#pageTitle {{ font-size: 25px; font-weight: 800; color: {colors.text_strong}; }}
            QLabel#pageSubtitle, QLabel#countdownTitle {{ font-size: 13px; color: {colors.text_muted}; }}
            QLabel#countdownValue {{ font-size: 52px; font-weight: 900; color: {colors.text_strong}; }}
            QLabel#statusPill {{ padding: 7px 13px; border-radius: 13px; background: {colors.success_surface}; color: {colors.success_text}; font-weight: 700; }}
            QLabel#nextLabel {{ color: {colors.text_muted}; }}
            QFrame#insightCard {{ background: {colors.surface_alt}; border: 1px solid {colors.border}; border-left: 4px solid {colors.accent}; border-radius: 12px; }}
            QLabel#insightTitle {{ font-size: 15px; font-weight: 700; color: {colors.text}; }}
            QLabel#insightDetail {{ color: {colors.text_muted}; }}
            QPushButton, QToolButton {{ min-height: 34px; padding: 0 14px; border: 1px solid {colors.border_strong}; border-radius: 8px; background: {colors.surface}; color: {colors.text}; }}
            QPushButton:hover, QToolButton:hover {{ border-color: {colors.accent_hover}; background: {colors.surface_hover}; }}
            QPushButton:focus, QToolButton:focus {{ border: 2px solid {colors.accent}; }}
            QPushButton:disabled, QToolButton:disabled {{ color: {colors.text_disabled}; background: {colors.surface_alt}; border-color: {colors.border}; }}
            QPushButton#segmentButton {{ min-width: 70px; border-radius: 8px; font-weight: 700; }}
            QPushButton#segmentButton:checked {{ color: {colors.on_accent}; background: {colors.accent}; border-color: {colors.accent}; }}
            QPushButton#primaryButton {{ color: {colors.on_accent}; background: {colors.accent}; border-color: {colors.accent}; font-weight: 700; }}
            QPushButton#primaryButton:hover {{ background: {colors.accent_hover}; border-color: {colors.accent_hover}; }}
            QPushButton#primaryButton:pressed {{ background: {colors.accent_pressed}; }}
            QFrame#chartCard {{ background: {colors.surface}; border: 1px solid {colors.border}; border-radius: 14px; }}
            QFrame#actionSeparator {{ color: {colors.border}; background: {colors.border}; max-width: 1px; }}
            QLabel#chartTitle {{ font-size: 17px; font-weight: 750; color: {colors.text}; }}
            QLabel#dateLabel {{ font-size: 14px; font-weight: 700; color: {colors.text}; }}
            QLabel#emptyLabel {{ padding: 7px 10px; border-radius: 7px; background: {colors.surface_alt}; color: {colors.text_muted}; }}
            QLabel#cardTitle {{ color: {colors.text_muted}; font-size: 12px; }}
            QLabel#cardValue {{ color: {colors.text_strong}; font-size: 21px; font-weight: 800; }}
            QLabel#cardNote {{ color: {colors.text_muted}; font-size: 11px; }}
            QProgressBar {{ min-height: 8px; max-height: 8px; border: 0; border-radius: 4px; background: {colors.border}; }}
            QProgressBar::chunk {{ border-radius: 4px; background: {colors.accent}; }}
            QScrollArea {{ border: 0; background: transparent; }}
        """

    def apply_theme(self) -> None:
        dark = is_dark_theme(self.controller.settings.theme)
        self.setStyleSheet(self._style_sheet(dark=dark))
        for card in self.cards.values():
            card.apply_theme(dark=dark)
        self.daily_chart.set_dark_mode(dark)
        self.weekly_chart.set_dark_mode(dark)

    def _t(self, key: str, **values: object) -> str:
        return text(key, self.controller.settings.language, **values)

    def _build_ui(self) -> None:
        content = QWidget()
        content.setObjectName("dashboardContent")
        page = QVBoxLayout(content)
        page.setContentsMargins(22, 20, 22, 18)
        page.setSpacing(14)

        title_block = QVBoxLayout()
        title = QLabel(self._t("stats_heading"))
        title.setObjectName("pageTitle")
        subtitle = QLabel(self._t("local_data_subtitle"))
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

        self.countdown_title = QLabel(self._t("focus_round"))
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
        self.day_button = QPushButton(self._t("day"))
        self.week_button = QPushButton(self._t("week"))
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
        self.previous_button.setToolTip(self._t("previous_period"))
        self.previous_button.setAccessibleName(self._t("previous_period"))
        self.previous_button.clicked.connect(lambda: self.navigate_period(-1))
        self.next_button = QPushButton()
        self.next_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowForward))
        self.next_button.setToolTip(self._t("next_period"))
        self.next_button.setAccessibleName(self._t("next_period"))
        self.next_button.clicked.connect(lambda: self.navigate_period(1))
        self.current_button = QPushButton(self._t("today"))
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
        self.daily_chart = DailyUsageChart(self.controller.settings.language)
        self.weekly_chart = WeeklyCompletionChart(self.controller.settings.language)
        self.chart_stack = QStackedWidget()
        self.chart_stack.addWidget(self.daily_chart)
        self.chart_stack.addWidget(self.weekly_chart)
        chart_layout.addWidget(self.chart_title)
        chart_layout.addWidget(self.empty_label)
        chart_layout.addWidget(self.chart_stack, 1)
        page.addWidget(chart_card)

        card_specs = (
            ("completed", self._t("completed_breaks"), "#1677ff"),
            ("skipped", self._t("skipped_breaks"), "#f97316"),
            ("snoozed", self._t("snoozed_reminders"), "#eab308"),
            ("rest", self._t("total_rest"), "#16a86b"),
            ("rate", self._t("completion_rate"), "#7c3aed"),
            ("longest", self._t("longest_focus"), "#2563eb"),
            ("pace", self._t("pace"), "#10b981"),
            ("focus", self._t("total_focus"), "#8b5cf6"),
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

        self.start_button = QPushButton(self._t("start"))
        self.start_button.setObjectName("primaryButton")
        self.break_now_button = QPushButton(self._t("break_now"))
        self.reset_button = QPushButton(self._t("reset_timer"))
        self.settings_button = QPushButton(self._t("settings"))
        self.more_button = QToolButton()
        self.more_button.setText(self._t("more"))
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.close_button = QPushButton(self._t("hide_to_tray"))

        self.start_button.clicked.connect(self._activate_primary_action)
        self.break_now_button.clicked.connect(lambda _checked=False: self.controller.request_break(manual=True))
        self.reset_button.clicked.connect(lambda _checked=False: self.controller.reset_work_timer_preserving_state())
        self.settings_button.clicked.connect(lambda _checked=False: self.controller.open_settings(self))
        self.close_button.clicked.connect(self.close)

        self.settings_button.setToolTip(self._t("settings_tooltip"))
        self.settings_button.setAccessibleName(self._t("settings_tooltip"))
        self.more_button.setToolTip(self._t("more_tooltip"))
        self.more_button.setAccessibleName(self._t("more_tooltip"))
        self.close_button.setAccessibleName(self._t("hide_to_tray"))

        self.more_menu = QMenu(self.more_button)
        self.update_action = self.more_menu.addAction(self._t("check_updates"))
        self.update_action.setToolTip(self._t("check_updates"))
        self.update_action.triggered.connect(lambda _checked=False: self.controller.check_for_updates(self))
        self.diagnostics_action = self.more_menu.addAction(self._t("diagnostics"))
        self.diagnostics_action.setToolTip(self._t("diagnostics"))
        self.diagnostics_action.triggered.connect(lambda _checked=False: self.controller.export_diagnostics(self))
        self.more_menu.addSeparator()
        self.about_action = self.more_menu.addAction(self._t("about"))
        self.about_action.setToolTip(self._t("about"))
        self.about_action.triggered.connect(lambda _checked=False: self.controller.show_about(self))
        self.more_button.setMenu(self.more_menu)

        action_separator = QFrame()
        action_separator.setObjectName("actionSeparator")
        action_separator.setFrameShape(QFrame.Shape.VLine)
        action_separator.setFrameShadow(QFrame.Shadow.Plain)

        action_bar = QWidget()
        action_bar.setObjectName("actionBar")
        actions = QHBoxLayout(action_bar)
        actions.setContentsMargins(14, 10, 14, 10)
        actions.setSpacing(10)
        actions.addWidget(self.start_button, 1)
        actions.addWidget(self.break_now_button, 1)
        actions.addWidget(self.reset_button, 1)
        actions.addStretch(1)
        actions.addWidget(action_separator)
        actions.addWidget(self.settings_button)
        actions.addWidget(self.more_button)
        actions.addWidget(self.close_button)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(scroll, 1)
        root.addWidget(action_bar)

        # 显式固定底栏键盘顺序，窗口内容变化或以后插入新控件时，Tab 导航仍按
        # “计时主操作 → 次操作 → 工具组”前进，不会突然跳进图表内部。
        QWidget.setTabOrder(self.start_button, self.break_now_button)
        QWidget.setTabOrder(self.break_now_button, self.reset_button)
        QWidget.setTabOrder(self.reset_button, self.settings_button)
        QWidget.setTabOrder(self.settings_button, self.more_button)
        QWidget.setTabOrder(self.more_button, self.close_button)

        self.set_update_checking(self.controller.is_checking_for_updates)

    def _activate_primary_action(self) -> None:
        """让主按钮始终表示用户下一步可执行的计时动作。"""

        if self.controller.is_on_break:
            return
        if self.controller.is_waiting_break_confirmation or not self.controller.is_started or self.controller.is_paused:
            self.controller.start_or_resume()
        else:
            self.controller.toggle_pause()

    def set_update_checking(self, checking: bool) -> None:
        self.update_action.setText(self._t("checking_updates" if checking else "check_updates"))
        self.update_action.setEnabled(not checking)

    def view_state(self) -> tuple[str, date, date]:
        """保存语言切换前的统计导航状态，避免重建窗口后跳回今天。"""

        return (self.mode, self.selected_day, self.selected_week_start)

    def restore_view_state(self, state: tuple[str, date, date]) -> None:
        mode, selected_day, selected_week_start = state
        self.mode = mode if mode in {"day", "week"} else "day"
        self.selected_day = min(selected_day, date.today())
        current_week = date.today() - timedelta(days=date.today().weekday())
        self.selected_week_start = min(selected_week_start, current_week)
        self.day_button.setChecked(self.mode == "day")
        self.week_button.setChecked(self.mode == "week")
        self.chart_stack.setCurrentIndex(0 if self.mode == "day" else 1)
        self.refresh(force_statistics=True)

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
        language = self.controller.settings.language
        if self.mode == "day":
            is_current = self.selected_day == today
            if language == "en":
                weekday = WEEKDAY_NAMES_EN[self.selected_day.weekday()]
                prefix = "Today · " if is_current else ""
                self.date_label.setText(f"{prefix}{self.selected_day:%Y-%m-%d} {weekday}")
            else:
                weekday = WEEKDAY_NAMES[self.selected_day.weekday()]
                prefix = "今天 · " if is_current else ""
                self.date_label.setText(
                    f"{prefix}{self.selected_day.year}年{self.selected_day.month}月{self.selected_day.day}日 {weekday}"
                )
            self.current_button.setText(self._t("today"))
            self.chart_title.setText(self._t("hourly_chart"))
        else:
            current_monday = today - timedelta(days=today.weekday())
            is_current = self.selected_week_start == current_monday
            end = self.selected_week_start + timedelta(days=6)
            if language == "en":
                prefix = "This week · " if is_current else ""
                self.date_label.setText(f"{prefix}{self.selected_week_start:%Y-%m-%d} – {end:%Y-%m-%d}")
            else:
                prefix = "本周 · " if is_current else ""
                self.date_label.setText(
                    f"{prefix}{self.selected_week_start.year}年{self.selected_week_start.month}月"
                    f"{self.selected_week_start.day}日 – {end.month}月{end.day}日"
                )
            self.current_button.setText(self._t("this_week"))
            self.chart_title.setText(self._t("weekly_chart"))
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

        language = self.controller.settings.language
        if period.has_data:
            self.empty_label.hide()
        else:
            self.empty_label.setText(self._t("no_period_data"))
            self.empty_label.show()

        if language == "en":
            scope = "Today" if self.mode == "day" and self.selected_day == date.today() else "Selected period"
            self.insight_title.setText(
                f"{scope}: {format_duration(period.total_focus_seconds, language=language)} focus, "
                f"{period.completed_breaks} breaks completed"
            )
        else:
            scope = "今天" if self.mode == "day" and self.selected_day == date.today() else "所选周期"
            self.insight_title.setText(
                f"{scope}记录用眼 {format_duration(period.total_focus_seconds)}，完成 {period.completed_breaks} 次休息"
            )
        if not period.has_data:
            self.insight_detail.setText(self._t("no_analysis"))
        elif not previous.has_data:
            self.insight_detail.setText(
                "No previous-period data for comparison yet."
                if language == "en"
                else "暂无上一周期数据可供比较；继续使用后会显示完成率和用眼时长变化。"
            )
        else:
            point_change = (period.completion_rate - previous.completion_rate) * 100
            focus_change = period.total_focus_seconds - previous.total_focus_seconds
            if language == "en":
                self.insight_detail.setText(
                    f"Completion rate {point_change:+.0f} points; focus time "
                    f"{'increased' if focus_change >= 0 else 'decreased'} by "
                    f"{format_duration(abs(focus_change), language=language)}."
                )
            else:
                rate_text = f"完成率较上一周期 {point_change:+.0f} 个百分点"
                focus_text = (
                    f"用眼时长较上一周期 {'增加' if focus_change >= 0 else '减少'} {format_duration(abs(focus_change))}"
                )
                self.insight_detail.setText(f"{rate_text}；{focus_text}。")

        rate_value = f"{period.completion_rate * 100:.0f}%" if period.reminder_opportunities else "--"
        rate_note = "No completed or skipped breaks" if language == "en" else "暂无完成或跳过记录"
        if period.reminder_opportunities:
            if previous.reminder_opportunities:
                change = (period.completion_rate - previous.completion_rate) * 100
                rate_note = (
                    f"{change:+.0f} points vs previous period"
                    if language == "en"
                    else f"较上一周期 {change:+.0f} 个百分点"
                )
            else:
                rate_note = (
                    f"{period.reminder_opportunities} break opportunities"
                    if language == "en"
                    else f"休息机会 {period.reminder_opportunities} 次"
                )
        focus_note = "No previous-period data" if language == "en" else "暂无上一周期数据"
        if previous.has_data:
            delta = period.total_focus_seconds - previous.total_focus_seconds
            delta_text = format_duration(abs(delta), language=language)
            focus_note = (
                f"{'+' if delta >= 0 else '-'}{delta_text} vs previous period"
                if language == "en"
                else f"较上一周期 {'+' if delta >= 0 else '-'}{delta_text}"
            )

        count_suffix = "" if language == "en" else "次"
        opportunities = (
            f"{period.reminder_opportunities} break opportunities"
            if language == "en"
            else f"休息机会 {period.reminder_opportunities} 次"
        )
        self.cards["completed"].set_content(f"{period.completed_breaks}{count_suffix}", opportunities)
        self.cards["skipped"].set_content(
            f"{period.skipped_breaks}{count_suffix}",
            "Included in completion rate" if language == "en" else "参与完成率计算",
        )
        self.cards["snoozed"].set_content(
            f"{period.snoozed_breaks}{count_suffix}",
            "Deferred; excluded from completion rate" if language == "en" else "表示延后，不计入完成率",
        )
        self.cards["rest"].set_content(
            format_duration(period.total_rest_seconds, zero_as_seconds=True, language=language),
            "Actual completed rest time" if language == "en" else "实际完成休息时长",
        )
        self.cards["rate"].set_content(rate_value, rate_note)
        self.cards["longest"].set_content(
            format_duration(period.longest_focus_seconds, language=language),
            "Settled on completion or skip" if language == "en" else "完成或跳过时结算",
        )
        pace_value = (
            f"{period.completed_per_two_hours:.1f}{'' if language == 'en' else '次'}"
            if period.total_focus_seconds
            else "--"
        )
        self.cards["pace"].set_content(
            pace_value,
            "Based on in-app focus time" if language == "en" else "按应用内用眼时长折算",
        )
        self.cards["focus"].set_content(format_duration(period.total_focus_seconds, language=language), focus_note)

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
            status = self._t("status_resting")
            next_step = self._t("next_resting", seconds=self.controller.break_remaining)
            countdown_title = self._t("break_timer")
            countdown_text = f"{self.controller.break_remaining}s"
            progress_total = max(1, break_total)
            progress_value = progress_total - max(0, self.controller.break_remaining)
            start_text = self._t("resting_button")
            start_enabled = False
            break_enabled = False
            reset_enabled = False
        elif self.controller.is_waiting_break_confirmation:
            status = self._t("status_waiting")
            next_step = self._t("next_waiting")
            countdown_title = self._t("focus_round")
            countdown_text = "00:00"
            progress_total = max(1, work_total)
            progress_value = progress_total
            start_text = self._t("start_break_seconds", seconds=break_total)
            start_enabled = True
            break_enabled = False
            reset_enabled = False
        elif not self.controller.is_started:
            status = self._t("status_not_started")
            next_step = self._t("next_not_started", minutes=self.controller.settings.work_minutes)
            countdown_title = self._t("focus_round")
            countdown_text = format_mmss(work_total)
            progress_total = max(1, work_total)
            progress_value = 0
            start_text = self._t("start_timer")
            start_enabled = True
            break_enabled = False
            reset_enabled = False
        elif self.controller.is_paused:
            status = self._t("status_paused")
            next_step = self._t("next_paused", time=format_mmss(self.controller.work_remaining))
            countdown_title = self._t("focus_round")
            countdown_text = format_mmss(self.controller.work_remaining)
            progress_total = max(1, work_total)
            progress_value = progress_total - max(0, self.controller.work_remaining)
            start_text = self._t("resume_timer")
            start_enabled = True
            break_enabled = True
            reset_enabled = True
        else:
            status = self._t("status_running")
            next_step = self._t("next_running", time=format_mmss(self.controller.work_remaining))
            countdown_title = self._t("focus_round")
            countdown_text = format_mmss(self.controller.work_remaining)
            progress_total = max(1, work_total)
            progress_value = progress_total - max(0, self.controller.work_remaining)
            start_text = self._t("pause_timer")
            start_enabled = True
            break_enabled = True
            reset_enabled = True

        self.status_label.setText(status)
        self.next_label.setText(next_step)
        self.countdown_title.setText(countdown_title)
        self.countdown_value.setText(countdown_text)
        self.countdown_bar.setRange(0, progress_total)
        self.countdown_bar.setValue(progress_value)
        self.start_button.setText(start_text)
        self.start_button.setEnabled(start_enabled)
        self.break_now_button.setEnabled(break_enabled)
        self.reset_button.setEnabled(reset_enabled)
        self._refresh_statistics(force=force_statistics)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        event.ignore()
        self.hide()
        if self.controller.tray.isVisible():
            self.controller.tray.showMessage(
                APP_DISPLAY_NAME,
                self._t("hidden_notice"),
                QSystemTrayIcon.MessageIcon.Information,
                1800,
            )
