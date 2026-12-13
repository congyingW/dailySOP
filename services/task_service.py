"""Business rules for daily plans and tasks (Sprint 1 + Sprint 3 parts)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from app import config as C
from app.models import DailyRecord, Task

# 用户可编辑并在修改日志中记录的字段
EDITABLE_FIELDS = ("title", "priority", "status", "remark", "incomplete_reason")
FIELD_LABELS = {
    "title": "任务名称",
    "priority": "优先级",
    "status": "状态",
    "remark": "备注",
    "incomplete_reason": "未完成原因",
    "deleted_at": "删除",
}


class ServiceError(Exception):
    """业务校验失败，消息可直接展示给用户。"""


class TaskService:
    def __init__(self, repo):
        self.repo = repo

    # ---------------------------------------------------------- queries
    def day(self, d: date | None = None) -> DailyRecord:
        d = d or C.today()
        rec = self.repo.get_daily_record(d)
        if rec is None:
            rec = DailyRecord(
                id=0, record_date=C.d2s(d), review_status=C.REVIEW_PENDING,
                review_time=None, created_at=None,
            )
        rec.tasks = self.repo.tasks_for_day(d)
        return rec

    def get_task(self, task_id: int) -> Task | None:
        return self.repo.get_task(task_id)

    # ---------------------------------------------------------- writes
    @staticmethod
    def _normalize_title(title: str) -> str:
        t = (title or "").strip()
        if not t:
            raise ServiceError("任务名称不能为空")
        return t

    def _resolve_source(
        self, day: date, explicit: str | None, conn
    ) -> str:
        if explicit in C.SOURCES:
            return explicit
        # 当天在此之前还没有任何计划时新增，视为“补录”
        rec = self.repo.ensure_daily_record(day, conn)
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM tasks WHERE daily_record_id = ?", (rec.id,)
        ).fetchone()["n"]
        return C.SOURCE_BACKFILL if n == 0 else C.SOURCE_NORMAL

    def add_task(
        self,
        title: str,
        priority: str = C.PRIORITIES[0],
        remark: str = "",
        day: date | None = None,
        source: str | None = None,
        log: bool = True,
    ) -> Task:
        day = day or C.today()
        title = self._normalize_title(title)
        if priority not in C.PRIORITIES:
            priority = C.PRIORITIES[0]
        ts = C.now()
        with self.repo.transaction() as conn:
            src = self._resolve_source(day, source, conn)
            rec = self.repo.ensure_daily_record(day, conn)
            task_id = self.repo.insert_task(
                conn=conn,
                daily_record_id=rec.id,
                title=title,
                priority=priority,
                status=C.STATUS_PENDING,
                source=src,
                remark=remark.strip(),
                created_at=ts,
                updated_at=ts,
            )
            if log:
                self.repo.add_log(task_id, "新增", None, None, title, ts, conn)
                if remark.strip():
                    self.repo.add_log(task_id, "修改", "备注", None, remark.strip(), ts, conn)
            self._handle_added_task(rec, conn)
        task = self.repo.get_task(task_id)
        assert task is not None
        return task

    def add_tasks_bulk(self, items: list[dict], day: date | None = None) -> list[Task]:
        """items: [{title, priority, remark}] — 一次事务写入，避免补录状态判断抖动。"""
        day = day or C.today()
        ts = C.now()
        created: list[int] = []
        with self.repo.transaction() as conn:
            rec = self.repo.ensure_daily_record(day, conn)
            first = conn.execute(
                "SELECT COUNT(*) AS n FROM tasks WHERE daily_record_id = ?", (rec.id,)
            ).fetchone()["n"]
            for i, item in enumerate(items):
                title = self._normalize_title(item.get("title", ""))
                priority = item.get("priority") or C.PRIORITIES[0]
                if priority not in C.PRIORITIES:
                    priority = C.PRIORITIES[0]
                src = C.SOURCE_BACKFILL if (first == 0 and i == 0) else C.SOURCE_NORMAL
                tid = self.repo.insert_task(
                    conn=conn,
                    daily_record_id=rec.id,
                    title=title,
                    priority=priority,
                    status=C.STATUS_PENDING,
                    source=src,
                    remark=(item.get("remark") or "").strip(),
                    created_at=ts,
                    updated_at=ts,
                )
                created.append(tid)
                self.repo.add_log(tid, "新增", None, None, title, ts, conn)
            if created:
                self._handle_added_task(rec, conn)
        return [t for t in (self.repo.get_task(i) for i in created) if t]

    def update_task(self, task_id: int, changes: dict) -> Task:
        """changes 中的键必须属于 EDITABLE_FIELDS；返回更新后任务。"""
        task = self.repo.get_task(task_id)
        if task is None:
            raise ServiceError("任务不存在")
        if task.deleted_at:
            raise ServiceError("任务已删除，无法编辑")
        changes = {k: v for k, v in changes.items() if k in EDITABLE_FIELDS}
        if "title" in changes:
            changes["title"] = self._normalize_title(changes["title"])
        if "priority" in changes and changes["priority"] not in C.PRIORITIES:
            raise ServiceError("优先级无效")
        if "status" in changes and changes["status"] not in C.STATUSES:
            raise ServiceError("状态无效")

        ts = C.now()
        fields: dict = {}
        logs: list[tuple[str, object, object]] = []
        for key, new in changes.items():
            old = getattr(task, key) or ""
            new = new or ""
            if old == new:
                continue
            fields[key] = new
            logs.append((key, old, new))

        if "status" in fields:
            new_status = fields["status"]
            if new_status == C.STATUS_DONE:
                fields["completed_at"] = C.dt2s(task.completed_at or ts)
            else:
                fields["completed_at"] = None
            if new_status != C.STATUS_INCOMPLETE:
                if task.incomplete_reason:
                    if "incomplete_reason" not in fields:
                        fields["incomplete_reason"] = ""
                        logs.append(("incomplete_reason", task.incomplete_reason, ""))
            else:
                reason = fields.get("incomplete_reason", task.incomplete_reason)
                if not reason:
                    raise ServiceError("标记为未完成时需要填写未完成原因")

        if "incomplete_reason" in fields and fields["incomplete_reason"] != C.REASON_OTHER:
            if not str(fields["incomplete_reason"]).strip():
                raise ServiceError("请选择或填写未完成原因")

        if not fields:
            return task

        fields["updated_at"] = C.dt2s(ts)
        with self.repo.transaction() as conn:
            self.repo.update_task_fields(task_id, fields, conn)
            for key, old, new in logs:
                self.repo.add_log(task_id, "修改", FIELD_LABELS.get(key, key), old, new, ts, conn)
            # 当天已复盘后又有任务回到待完成 → 重新标记为待复盘（PRD 16:00 后新增/修改需补提醒）
            if fields.get("status") == C.STATUS_PENDING or "title" in fields:
                self._mark_review_pending_if_needed(task.daily_record_id, conn)
        updated = self.repo.get_task(task_id)
        assert updated is not None
        return updated

    def delete_task(self, task_id: int) -> None:
        task = self.repo.get_task(task_id)
        if task is None:
            raise ServiceError("任务不存在")
        if task.deleted_at:
            return
        ts = C.now()
        with self.repo.transaction() as conn:
            self.repo.update_task_fields(
                task_id, {"deleted_at": C.dt2s(ts), "updated_at": C.dt2s(ts)}, conn
            )
            self.repo.add_log(task_id, "删除", "删除", None, task.title, ts, conn)

    # ------------------------------------------------------- copy to tomorrow
    def copy_to_tomorrow(self, task_id: int, target_day: date | None = None) -> Task:
        task = self.repo.get_task(task_id)
        if task is None or task.deleted_at:
            raise ServiceError("任务不存在或已删除")
        if task.status == C.STATUS_DONE:
            raise ServiceError("已完成的任务无需复制")
        existing = self.repo.find_delay_copy(task_id)
        if existing is not None:
            raise ServiceError(f"该任务已复制到 {existing.record_date}，请勿重复复制")

        target_day = target_day or (C.s2d(task.record_date) + timedelta(days=1))
        ts = C.now()
        with self.repo.transaction() as conn:
            rec = self.repo.ensure_daily_record(target_day, conn)
            new_id = self.repo.insert_task(
                conn=conn,
                daily_record_id=rec.id,
                source_task_id=task.id,
                title=task.title,
                priority=task.priority,
                status=C.STATUS_PENDING,
                source=C.SOURCE_DELAYED,
                remark=task.remark or "",
                created_at=ts,
                updated_at=ts,
            )
            self.repo.add_log(
                new_id, "新增", None, None,
                f"复制自任务#{task.id}：{task.title}", ts, conn,
            )
            self._handle_added_task(rec, conn)
        new_task = self.repo.get_task(new_id)
        assert new_task is not None
        return new_task

    # ------------------------------------------------------------ review
    def submit_review(self, day: date, results: dict[int, dict]) -> DailyRecord:
        """results: {task_id: {"status": "已完成"|"未完成", "reason": str, "reason_text": str}}

        校验：所有有效任务必须确认；未完成必须有原因（“其他”必须有文字说明）。
        """
        rec = self.repo.day_record_with_tasks(day)
        if rec is None or not rec.tasks:
            raise ServiceError("今天没有需要复盘的任务")
        problems: list[str] = []
        for t in rec.tasks:
            r = results.get(t.id)
            if not r or r.get("status") not in (C.STATUS_DONE, C.STATUS_INCOMPLETE):
                problems.append(f"「{t.title}」尚未确认结果")
                continue
            if r["status"] == C.STATUS_INCOMPLETE:
                reason = (r.get("reason") or "").strip()
                if not reason:
                    problems.append(f"「{t.title}」需要选择未完成原因")
                    continue
                if reason == C.REASON_OTHER and not (r.get("reason_text") or "").strip():
                    problems.append(f"「{t.title}」选择“其他”时需要填写说明")
        if problems:
            raise ServiceError("；".join(problems))

        ts = C.now()
        with self.repo.transaction() as conn:
            for t in rec.tasks:
                r = results[t.id]
                new_status = r["status"]
                if new_status == C.STATUS_INCOMPLETE:
                    text = (r.get("reason_text") or "").strip()
                    reason = r["reason"].strip()
                    if reason == C.REASON_OTHER:
                        reason_text = f"其他：{text}"
                    else:
                        reason_text = reason + (f"（{text}）" if text else "")
                else:
                    reason_text = ""
                changes = {}
                if t.status != new_status:
                    changes["status"] = new_status
                if (t.incomplete_reason or "") != reason_text:
                    changes["incomplete_reason"] = reason_text
                if changes:
                    fields = dict(changes)
                    if new_status == C.STATUS_DONE:
                        fields["completed_at"] = C.dt2s(t.completed_at or ts)
                    else:
                        fields["completed_at"] = None
                    fields["updated_at"] = C.dt2s(ts)
                    self.repo.update_task_fields(t.id, fields, conn)
                    for k, v in changes.items():
                        self.repo.add_log(
                            t.id, "复盘", FIELD_LABELS.get(k, k), getattr(t, k) or "", v, ts, conn
                        )
            self.repo.set_review_done(rec.id, ts, conn)
        out = self.repo.day_record_with_tasks(day)
        assert out is not None
        return out

    # ------------------------------------------------------------ helpers
    def _handle_added_task(self, rec: DailyRecord, conn) -> None:
        """当天已复盘后新增任务 → 记录回到待复盘，便于补提醒。"""
        self._mark_review_pending_if_needed(rec.id, conn)

    def _mark_review_pending_if_needed(self, record_id: int, conn) -> None:
        row = conn.execute(
            "SELECT review_status FROM daily_records WHERE id = ?", (record_id,)
        ).fetchone()
        if row and row["review_status"] == C.REVIEW_DONE:
            # 已完成复盘的历史日期不再因为编辑来回弹窗；只有今天/未来才重置
            rec_date = conn.execute(
                "SELECT record_date FROM daily_records WHERE id = ?", (record_id,)
            ).fetchone()["record_date"]
            if rec_date >= C.d2s(C.today()):
                self.repo.reset_review(record_id, conn)
