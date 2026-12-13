"""数据统计页：日 / 周 / 月任务数与完成率趋势（自绘柱线图，无第三方依赖）。"""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import config as C
from ui import theme
from ui.widgets import Card


class TrendChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(280)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(), self.sizePolicy().verticalPolicy())
        self.items: list[dict] = []
        self.bucket = "day"

    def set_data(self, items: list[dict], bucket: str) -> None:
        self.items = items
        self.bucket = bucket
        self.update()

    def paintEvent(self, _ev):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 44, 16, 18, 40
        plot = QRectF(left, top, max(10, w - left - right), max(10, h - top - bottom))
        p.fillRect(self.rect(), QColor(theme.CARD))

        if not self.items:
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(plot, Qt.AlignmentFlag.AlignCenter, "这段时间还没有数据")
            return

        # 最多显示 45 个点；超过则抽样
        items = self.items
        if len(items) > 45:
            step = len(items) / 45.0
            items = [items[int(i * step)] for i in range(45)]

        max_count = max(1, max(it["planned"] for it in items))
        # 网格 + 右侧 % 轴
        p.setPen(QPen(QColor(theme.BORDER), 1))
        for i in range(5):
            y = plot.top() + plot.height() * i / 4
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(theme.TEXT_2))
            f = QFont(p.font())
            f.setPointSizeF(8)
            p.setFont(f)
            val = int(max_count * (4 - i) / 4)
            p.drawText(QRectF(0, y - 9, left - 8, 18), Qt.AlignmentFlag.AlignRight, str(val))
            p.setPen(QPen(QColor(theme.BORDER), 1))

        n = len(items)
        slot = plot.width() / n
        bar_w = max(3.0, min(14.0, slot * 0.45))
        pts: list[QPointF] = []
        for i, it in enumerate(items):
            cx = plot.left() + slot * (i + 0.5)
            bottom_y = plot.bottom()
            segs = [
                (it["done"], QColor(theme.GREEN)),
                (it["incomplete"], QColor(theme.RED)),
                (it["pending"], QColor("#C3CAD6")),
            ]
            y = bottom_y
            for count, color in segs:
                if count <= 0:
                    continue
                hgt = plot.height() * count / max_count
                y -= hgt
                p.fillRect(QRectF(cx - bar_w / 2, y, bar_w, hgt), color)
            rate_y = bottom_y - plot.height() * (it["rate"] / 100.0)
            pts.append(QPointF(cx, rate_y))

        # 完成率折线
        p.setPen(QPen(QColor(theme.PRIMARY), 2))
        if len(pts) > 1:
            p.drawPolyline(pts)
        for pt in pts:
            p.setBrush(QColor(theme.PRIMARY))
            p.setPen(QPen(QColor("white"), 1.2))
            p.drawEllipse(pt, 2.6, 2.6)

        # X 轴标签
        p.setPen(QColor(theme.TEXT_2))
        f = QFont(p.font())
        f.setPointSizeF(8)
        p.setFont(f)
        label_step = max(1, n // 8)
        for i, it in enumerate(items):
            if i % label_step and i != n - 1:
                continue
            cx = plot.left() + slot * (i + 0.5)
            lab = it["date"][5:] if self.bucket != "month" else it["date"][:7]
            p.drawText(QRectF(cx - 40, plot.bottom() + 6, 80, 16), Qt.AlignmentFlag.AlignHCenter, lab)

        # 图例
        legend = [("已完成", theme.GREEN), ("未完成", theme.RED), ("待确认", "#C3CAD6"), ("完成率", theme.PRIMARY)]
        x = plot.left()
        for text, color in legend:
            p.fillRect(QRectF(x, h - 16, 10, 10), QColor(color))
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(x + 14, h - 20, 70, 16), Qt.AlignmentFlag.AlignVCenter, text)
            x += 84


class StatsPage(QWidget):
    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.repo = services["repo"]
        root = QVBoxLayout(self)
        self.setObjectName("TransparentRoot")
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        hv = QVBoxLayout()
        hv.setSpacing(2)
        t = QLabel("数据统计")
        t.setObjectName("PageTitle")
        s = QLabel("完成率 = 已完成 ÷ 当日有效任务（软删除不计入）。仅作记录，不作为绩效评价。")
        s.setObjectName("PageSub")
        hv.addWidget(t)
        hv.addWidget(s)
        head.addLayout(hv, 1)
        self.range_box = QComboBox()
        self.range_box.addItem("本周", ("week", 0))
        self.range_box.addItem("近 30 天", ("days", 30))
        self.range_box.addItem("本月", ("month", 0))
        self.range_box.addItem("近 90 天", ("days", 90))
        self.range_box.currentIndexChanged.connect(self.refresh)
        head.addWidget(self.range_box)
        root.addLayout(head)

        # KPI
        kpi = QHBoxLayout()
        kpi.setSpacing(12)
        self.kpis: dict[str, QLabel] = {}
        for key, label in [
            ("planned", "计划任务"), ("done", "已完成"), ("incomplete", "未完成"),
            ("pending", "待确认"), ("rate", "平均完成率"),
        ]:
            c = Card(padding=14, spacing=4)
            l1 = QLabel(label)
            l1.setObjectName("Muted")
            l2 = QLabel("-")
            l2.setStyleSheet("font-size:24px; font-weight:600;")
            c.body().addWidget(l1)
            c.body().addWidget(l2)
            self.kpis[key] = l2
            kpi.addWidget(c, 1)
        root.addLayout(kpi)

        chart_card = Card(padding=14, spacing=10)
        row = QHBoxLayout()
        l = QLabel("每日趋势")
        l.setStyleSheet("font-weight:600;")
        row.addWidget(l)
        row.addStretch(1)
        self.chart = TrendChart()
        chart_card.body().addWidget(self.chart)
        root.addWidget(chart_card, 1)

        self.notice = QLabel()
        self.notice.setObjectName("Muted")
        self.notice.setWordWrap(True)
        root.addWidget(self.notice)
        self.refresh()

    def _range(self) -> tuple[date, date, str]:
        mode, n = self.range_box.currentData()
        today = C.today()
        if mode == "week":
            start, end = C.week_range(today)
            return start, min(end, today), "day"
        if mode == "month":
            start, end = C.month_range(today)
            return start, min(end, today), "day"
        return today - timedelta(days=n - 1), today, "day"

    def refresh(self) -> None:
        start, end, bucket = self._range()
        rows = self.repo.day_stats(start, end)
        planned = sum(r["planned"] for r in rows)
        done = sum(r["done"] for r in rows)
        inc = sum(r["incomplete"] for r in rows)
        pend = sum(r["pending"] for r in rows)
        active = [r for r in rows if r["planned"]]
        avg_rate = (sum(r["done"] / r["planned"] * 100 for r in active) / len(active)) if active else 0
        self.kpis["planned"].setText(str(planned))
        self.kpis["done"].setText(str(done))
        self.kpis["incomplete"].setText(str(inc))
        self.kpis["pending"].setText(str(pend))
        self.kpis["rate"].setText(f"{avg_rate:.0f}%")
        items = [
            {"date": r["date"], **{k: r[k] for k in ("planned", "done", "incomplete", "pending")},
             "rate": (r["done"] / r["planned"] * 100) if r["planned"] else 0}
            for r in rows if r["planned"]
        ]
        self.chart.set_data(items, bucket)
        self.notice.setText(f"统计范围：{start} ~ {end}，共 {len(active)} 个有记录的日子。")
