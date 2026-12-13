"""Repository layer: every SQL statement of the application lives here.

The repository only knows rows; business rules live in the service layer.
Write helpers accept an optional `conn` so services can run several statements
inside one transaction.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from app import config as C
from app.models import ChangeLog, DailyRecord, Task


def _row2dict(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in row.keys()}


class Repository:
    def __init__(self, db):  # database.connection.Database
        self.db = db

    # ---------------------------------------------------------------- conn
    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn()

    def transaction(self) -> "_Tx":
        return _Tx(self.conn)

    # ======================================================= daily records
    def get_daily_record(self, day: date, conn: sqlite3.Connection | None = None) -> DailyRecord | None:
        c = conn or self.conn
        row = c.execute("SELECT * FROM daily_records WHERE record_date = ?", (C.d2s(day),)).fetchone()
        return DailyRecord.from_row(row) if row else None

    def ensure_daily_record(self, day: date, conn: sqlite3.Connection | None = None) -> DailyRecord:
        c = conn or self.conn
        rec = self.get_daily_record(day, c)
        if rec:
            return rec
        c.execute(
            "INSERT OR IGNORE INTO daily_records(record_date, review_status, created_at) VALUES(?,?,?)",
            (C.d2s(day), C.REVIEW_PENDING, C.dt2s(C.now())),
        )
        rec = self.get_daily_record(day, c)
        assert rec is not None
        return rec

    def day_record_with_tasks(self, day: date) -> DailyRecord | None:
        rec = self.get_daily_record(day)
        if rec is None:
            return None
        rec.tasks = self.tasks_for_day(day)
        return rec

    def records_between(self, start: date, end: date) -> list[DailyRecord]:
        rows = self.conn.execute(
            "SELECT * FROM daily_records WHERE record_date BETWEEN ? AND ? ORDER BY record_date",
            (C.d2s(start), C.d2s(end)),
        ).fetchall()
        return [DailyRecord.from_row(r) for r in rows]

    def set_review_done(
        self, record_id: int, when: datetime, conn: sqlite3.Connection | None = None
    ) -> None:
        c = conn or self.conn
        c.execute(
            "UPDATE daily_records SET review_status = ?, review_time = ? WHERE id = ?",
            (C.REVIEW_DONE, C.dt2s(when), record_id),
        )
        c.execute(
            "INSERT INTO daily_review_logs(daily_record_id, started_at, completed_at) VALUES(?,?,?)",
            (record_id, None, C.dt2s(when)),
        )

    def reset_review(
        self, record_id: int, conn: sqlite3.Connection | None = None
    ) -> None:
        """把当天记录改回待复盘（例如复盘后又追加了任务）。"""
        c = conn or self.conn
        c.execute(
            "UPDATE daily_records SET review_status = ?, review_time = NULL WHERE id = ?",
            (C.REVIEW_PENDING, record_id),
        )

    # ================================================================ tasks
    _TASK_SELECT = (
        "SELECT t.*, d.record_date AS record_date FROM tasks t "
        "JOIN daily_records d ON d.id = t.daily_record_id"
    )

    def tasks_for_day(self, day: date, include_deleted: bool = False) -> list[Task]:
        sql = self._TASK_SELECT + " WHERE d.record_date = ?"
        if not include_deleted:
            sql += " AND t.deleted_at IS NULL"
        sql += (
            " ORDER BY CASE t.status WHEN '待完成' THEN 0 WHEN '未完成' THEN 1 ELSE 2 END,"
            " CASE t.priority WHEN '紧急' THEN 0 WHEN '重要' THEN 1 ELSE 2 END, t.id"
        )
        rows = self.conn.execute(sql, (C.d2s(day),)).fetchall()
        return [Task.from_row(r) for r in rows]

    def tasks_in_range(self, start: date | None, end: date | None) -> list[Task]:
        sql = self._TASK_SELECT + " WHERE 1=1"
        params: list = []
        if start:
            sql += " AND d.record_date >= ?"
            params.append(C.d2s(start))
        if end:
            sql += " AND d.record_date <= ?"
            params.append(C.d2s(end))
        sql += " ORDER BY d.record_date, t.id"
        return [Task.from_row(r) for r in self.conn.execute(sql, params).fetchall()]

    def get_task(self, task_id: int) -> Task | None:
        row = self.conn.execute(self._TASK_SELECT + " WHERE t.id = ?", (task_id,)).fetchone()
        return Task.from_row(row) if row else None

    def insert_task(self, **kw) -> int:
        c = kw.pop("conn", None) or self.conn
        cur = c.execute(
            "INSERT INTO tasks(daily_record_id, source_task_id, title, priority, status, source,"
            " remark, incomplete_reason, created_at, completed_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                kw["daily_record_id"],
                kw.get("source_task_id"),
                kw["title"],
                kw["priority"],
                kw["status"],
                kw["source"],
                kw.get("remark") or "",
                kw.get("incomplete_reason") or "",
                C.dt2s(kw["created_at"]),
                C.dt2s(kw.get("completed_at")),
                C.dt2s(kw.get("updated_at") or kw["created_at"]),
            ),
        )
        return int(cur.lastrowid)

    def update_task_fields(
        self, task_id: int, fields: dict, conn: sqlite3.Connection | None = None
    ) -> None:
        if not fields:
            return
        c = conn or self.conn
        sets = ", ".join(f"{k} = ?" for k in fields)
        c.execute(f"UPDATE tasks SET {sets} WHERE id = ?", (*fields.values(), task_id))

    def find_delay_copy(self, source_task_id: int) -> Task | None:
        row = self.conn.execute(
            self._TASK_SELECT
            + " WHERE t.source_task_id = ? AND t.source = ? AND t.deleted_at IS NULL LIMIT 1",
            (source_task_id, C.SOURCE_DELAYED),
        ).fetchone()
        return Task.from_row(row) if row else None

    # ---------------------------------------------------------- change log
    def add_log(
        self,
        task_id: int,
        action: str,
        field_name: str | None,
        old_value,
        new_value,
        when: datetime,
        conn: sqlite3.Connection | None = None,
    ) -> None:
        c = conn or self.conn
        c.execute(
            "INSERT INTO task_change_logs(task_id, action, field_name, old_value, new_value, changed_at)"
            " VALUES(?,?,?,?,?,?)",
            (
                task_id,
                action,
                field_name,
                None if old_value is None else str(old_value),
                None if new_value is None else str(new_value),
                C.dt2s(when),
            ),
        )

    def logs_for_task(self, task_id: int) -> list[ChangeLog]:
        rows = self.conn.execute(
            "SELECT * FROM task_change_logs WHERE task_id = ? ORDER BY id", (task_id,)
        ).fetchall()
        return [self._log_from_row(r) for r in rows]

    def all_logs(
        self,
        start: date | None = None,
        end: date | None = None,
        only_visible_tasks: bool = False,
    ) -> list[ChangeLog]:
        where, params = [], []
        if only_visible_tasks:
            sql = (
                "SELECT l.*, t.title, d.record_date FROM task_change_logs l"
                " JOIN tasks t ON t.id = l.task_id"
                " JOIN daily_records d ON d.id = t.daily_record_id"
            )
            if start:
                where.append("d.record_date >= ?")
                params.append(C.d2s(start))
            if end:
                where.append("d.record_date <= ?")
                params.append(C.d2s(end))
        else:
            sql = (
                "SELECT l.*, COALESCE(t.title,'') AS title, COALESCE(d.record_date,'') AS record_date"
                " FROM task_change_logs l"
                " LEFT JOIN tasks t ON t.id = l.task_id"
                " LEFT JOIN daily_records d ON d.id = t.daily_record_id"
            )
            if start:
                where.append("substr(l.changed_at,1,10) >= ?")
                params.append(C.d2s(start))
            if end:
                where.append("substr(l.changed_at,1,10) <= ?")
                params.append(C.d2s(end))
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY l.id"
        rows = self.conn.execute(sql, params).fetchall()
        return [self._log_from_row(r) for r in rows]

    @staticmethod
    def _log_from_row(r: sqlite3.Row) -> ChangeLog:
        d = _row2dict(r)
        return ChangeLog(
            id=d["id"],
            task_id=d["task_id"],
            action=d["action"],
            field_name=d.get("field_name") or "",
            old_value=d.get("old_value") or "",
            new_value=d.get("new_value") or "",
            changed_at=C.s2dt(d["changed_at"]),
            task_title=d.get("title") or "",
            record_date=d.get("record_date") or "",
        )

    # ============================================================= settings
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO app_settings(key, value) VALUES(?,?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    # ============================================================== backups
    def add_backup_log(self, path: str, when: datetime, status: str) -> None:
        self.conn.execute(
            "INSERT INTO app_backup_logs(backup_path, backup_time, status) VALUES(?,?,?)",
            (path, C.dt2s(when), status),
        )

    def last_backup(self):
        return self.conn.execute(
            "SELECT * FROM app_backup_logs WHERE status = 'ok' ORDER BY id DESC LIMIT 1"
        ).fetchone()

    # ============================================================ analytics
    def day_stats(self, start: date, end: date) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT d.record_date AS date,
                   COUNT(t.id) AS planned,
                   SUM(CASE WHEN t.status = '已完成' THEN 1 ELSE 0 END) AS done,
                   SUM(CASE WHEN t.status = '未完成' THEN 1 ELSE 0 END) AS incomplete,
                   SUM(CASE WHEN t.status = '待完成' THEN 1 ELSE 0 END) AS pending
            FROM daily_records d
            LEFT JOIN tasks t ON t.daily_record_id = d.id AND t.deleted_at IS NULL
            WHERE d.record_date BETWEEN ? AND ?
            GROUP BY d.record_date
            ORDER BY d.record_date
            """,
            (C.d2s(start), C.d2s(end)),
        ).fetchall()
        return [
            {
                "date": r["date"],
                "planned": r["planned"] or 0,
                "done": r["done"] or 0,
                "incomplete": r["incomplete"] or 0,
                "pending": r["pending"] or 0,
            }
            for r in rows
        ]

    def active_dates_between(self, start: date, end: date) -> set[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT d.record_date AS date FROM daily_records d"
            " JOIN tasks t ON t.daily_record_id = d.id AND t.deleted_at IS NULL"
            " WHERE d.record_date BETWEEN ? AND ?",
            (C.d2s(start), C.d2s(end)),
        ).fetchall()
        return {r["date"] for r in rows}

    def range_for_task(self, task_id: int) -> tuple[date, date]:
        row = self.conn.execute(
            "SELECT record_date FROM daily_records WHERE id ="
            " (SELECT daily_record_id FROM tasks WHERE id = ?)",
            (task_id,),
        ).fetchone()
        d = C.s2d(row["record_date"]) if row else C.today()
        return d, d


class _Tx:
    """Minimal transaction context manager on top of a sqlite3 connection."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._started = False

    def __enter__(self):
        if not self.conn.in_transaction:
            self.conn.execute("BEGIN IMMEDIATE")
            self._started = True
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        if self._started:
            if exc_type is None:
                self.conn.execute("COMMIT")
            else:
                self.conn.execute("ROLLBACK")
        return False
