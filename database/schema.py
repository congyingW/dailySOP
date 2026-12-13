"""Database schema + forward-only migrations.

The schema is defined as a chain of migrations. Each migration has a version and
a list of SQL statements. `PRAGMA user_version` stores the current version.
"""
from __future__ import annotations

MIGRATIONS: list[tuple[int, list[str]]] = [
    (
        1,
        [
            """
            CREATE TABLE IF NOT EXISTS daily_records (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                record_date   TEXT NOT NULL UNIQUE,
                review_status TEXT NOT NULL DEFAULT '待复盘',
                review_time   TEXT,
                created_at    TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                daily_record_id   INTEGER NOT NULL REFERENCES daily_records(id) ON DELETE CASCADE,
                source_task_id    INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
                title             TEXT NOT NULL,
                priority          TEXT NOT NULL DEFAULT '普通',
                status            TEXT NOT NULL DEFAULT '待完成',
                source            TEXT NOT NULL DEFAULT '正常',
                remark            TEXT,
                incomplete_reason TEXT,
                created_at        TEXT NOT NULL,
                completed_at      TEXT,
                updated_at        TEXT NOT NULL,
                deleted_at        TEXT
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_tasks_record ON tasks(daily_record_id)",
            "CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at)",
            "CREATE INDEX IF NOT EXISTS idx_tasks_source_task ON tasks(source_task_id)",
            """
            CREATE TABLE IF NOT EXISTS task_change_logs (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id    INTEGER NOT NULL,
                action     TEXT NOT NULL,
                field_name TEXT,
                old_value  TEXT,
                new_value  TEXT,
                changed_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_logs_task ON task_change_logs(task_id)",
            "CREATE INDEX IF NOT EXISTS idx_logs_time ON task_change_logs(changed_at)",
            """
            CREATE TABLE IF NOT EXISTS daily_review_logs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                daily_record_id INTEGER NOT NULL REFERENCES daily_records(id) ON DELETE CASCADE,
                started_at      TEXT,
                completed_at    TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS app_backup_logs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_path TEXT NOT NULL,
                backup_time TEXT NOT NULL,
                status      TEXT NOT NULL
            )
            """,
        ],
    ),
]

SCHEMA_VERSION = MIGRATIONS[-1][0]
