"""Plain data objects returned by the repository layer."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Task:
    id: int
    daily_record_id: int
    title: str
    priority: str
    status: str
    source: str
    remark: str = ""
    incomplete_reason: str = ""
    source_task_id: int | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None
    record_date: str = ""  # 冗余，便于导出/展示

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Task":
        from app.config import s2dt

        keys = row.keys()
        return cls(
            id=row["id"],
            daily_record_id=row["daily_record_id"],
            title=row["title"],
            priority=row["priority"],
            status=row["status"],
            source=row["source"],
            remark=row["remark"] or "",
            incomplete_reason=row["incomplete_reason"] or "",
            source_task_id=row["source_task_id"],
            created_at=s2dt(row["created_at"]),
            completed_at=s2dt(row["completed_at"]),
            updated_at=s2dt(row["updated_at"]),
            deleted_at=s2dt(row["deleted_at"]),
            record_date=row["record_date"] if "record_date" in keys else "",
        )


@dataclass
class DailyRecord:
    id: int
    record_date: str
    review_status: str
    review_time: datetime | None
    created_at: datetime | None
    tasks: list[Task] = field(default_factory=list)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "DailyRecord":
        from app.config import s2dt

        return cls(
            id=row["id"],
            record_date=row["record_date"],
            review_status=row["review_status"],
            review_time=s2dt(row["review_time"]),
            created_at=s2dt(row["created_at"]),
        )

    @property
    def status(self) -> str:
        """复盘状态别名（review_status 的便捷读法）。"""
        return self.review_status

    @property
    def day(self):
        from app.config import s2d

        return s2d(self.record_date)

    @property
    def task_count(self) -> int:
        return len(self.tasks)

    # 完成率相关（软删除任务不参与）
    @property
    def total(self) -> int:
        return len(self.tasks)

    @property
    def done(self) -> int:
        return sum(1 for t in self.tasks if t.status == "已完成")

    @property
    def incomplete(self) -> int:
        return sum(1 for t in self.tasks if t.status == "未完成")

    @property
    def pending(self) -> int:
        return sum(1 for t in self.tasks if t.status == "待完成")

    @property
    def rate(self) -> float:
        return (self.done / self.total * 100.0) if self.total else 0.0


@dataclass
class ChangeLog:
    id: int
    task_id: int
    action: str
    field_name: str
    old_value: str
    new_value: str
    changed_at: datetime
    task_title: str = ""
    record_date: str = ""


@dataclass
class DayStat:
    date: str
    planned: int
    done: int
    incomplete: int
    pending: int

    @property
    def rate(self) -> float:
        return (self.done / self.planned * 100.0) if self.planned else 0.0
