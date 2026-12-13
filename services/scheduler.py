"""Time-driven decisions: first-unlock prompt, 17:00 review, toast, compensation.

All rules are pure functions of (day, state, unlock time) so they can be tested
without Windows or a clock. `Scheduler` wires those rules to a QTimer.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from PySide6.QtCore import QObject, QTimer, Signal

from app import config as C


# --------------------------------------------------------------- pure rules
def decide_unlock_popup(
    now: datetime,
    day: date,
    unlock_popup_enabled: bool,
    last_prompt_day: str | None,
    has_tasks_today: bool,
    pending_review: bool,
) -> str | None:
    """Return what the unlock event should open: 'review' | 'entry' | None.

    * 当天已弹出过录入窗口 → 不再自动弹（但待复盘仍补提醒）
    * 当天还没有计划 → 弹录入窗口
    * 当天已有计划但没复盘，且已过复盘时间 → 补复盘提醒
    """
    if pending_review:
        return "review"
    if last_prompt_day == C.d2s(day):
        return None
    if not unlock_popup_enabled:
        return None
    if not has_tasks_today:
        return "entry"
    return None


def decide_startup_popup(
    now: datetime,
    day: date,
    unlock_popup_enabled: bool,
    last_prompt_day: str | None,
    has_tasks_today: bool,
    pending_review: bool,
) -> str | None:
    """开机启动时的补偿：与解锁共用规则（PRD：启动时补偿检查）。"""
    return decide_unlock_popup(
        now, day, unlock_popup_enabled, last_prompt_day, has_tasks_today, pending_review
    )


@dataclass
class ReviewState:
    due: bool            # 到了复盘时间
    already_done: bool   # 已复盘
    has_tasks: bool

    @property
    def pending(self) -> bool:
        return self.due and not self.already_done and self.has_tasks


def review_due(now: datetime, day: date, review_time: time, already_done: bool, has_tasks: bool) -> ReviewState:
    due = now.date() > day or (now.date() == day and now.time() >= review_time)
    return ReviewState(due=due, already_done=already_done, has_tasks=has_tasks)


# ------------------------------------------------------------ Qt scheduler
class Scheduler(QObject):
    tick = Signal()                     # 每 20 秒（用于时间比较）
    new_day = Signal(date)              # 跨午夜
    review_time_reached = Signal(date)  # 到点，需要弹复盘
    after_long_gap = Signal()           # 唤醒/长时间跳变

    def __init__(self, settings, repo, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.repo = repo
        self._timer = QTimer(self)
        self._timer.setInterval(20_000)
        self._timer.timeout.connect(self._on_tick)
        self._last_day = C.today()
        self._last_seen = C.now()
        self._review_edge_day: str | None = None
        self._review_fired_day: str | None = None

    def start(self) -> None:
        self._timer.start()

    def check_now(self) -> None:
        self._on_tick()

    def _on_tick(self) -> None:
        now = C.now()
        day = now.date()
        if day != self._last_day:
            self._last_day = day
            self._review_edge_day = None
            self._review_fired_day = None
            self.new_day.emit(day)
        if (now - self._last_seen).total_seconds() > 90:
            self.after_long_gap.emit()
        self._last_seen = now
        self.tick.emit()
        if self.settings.get_bool(self.settings.KEY_REVIEW_ENABLED):
            self.maybe_fire_review(now)

    def maybe_fire_review(self, now: datetime, force: bool = False) -> bool:
        """到点且未复盘 → review_time_reached（每天只主动触发一次）。"""
        day = now.date()
        key = C.d2s(day)
        if self._review_fired_day == key and not force:
            return False
        rec = self.repo.day_record_with_tasks(day)
        st = review_due(
            now,
            day,
            self.settings.review_time(),
            already_done=bool(rec and rec.review_status == C.REVIEW_DONE),
            has_tasks=bool(rec and rec.tasks),
        )
        if st.pending and self.repo.get_setting(self.settings.KEY_LAST_TOAST_DATE) != key:
            self._review_fired_day = key
            self.review_time_reached.emit(day)
            return True
        return False

    def mark_review_toast_sent(self, day: date) -> None:
        self.settings.set(self.settings.KEY_LAST_TOAST_DATE, C.d2s(day))
