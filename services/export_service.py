"""Excel (XLSX) export with the three worksheets defined in PRD section 8.

使用内置的零依赖写入器（services/xlsx_writer.py），不依赖 openpyxl。
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from app import config as C
from services.xlsx_writer import Column, Sheet, write_xlsx


SHEET_TASKS = "任务明细"
SHEET_STATS = "每日统计"
SHEET_LOGS = "修改日志"


class ExportError(Exception):
    pass


def _fmt_dt(dt) -> str:
    return dt.strftime(C.DT_FMT) if dt else ""


def export_xlsx(
    repo,
    target: Path | str,
    start: date | None = None,
    end: date | None = None,
    include_empty_days: bool = False,
) -> Path:
    """导出全部或指定日期范围的任务、统计与修改日志。start/end 为空表示全部。"""
    target = Path(target)
    if target.suffix.lower() != ".xlsx":
        target = target.with_suffix(".xlsx")

    tasks = repo.tasks_in_range(start, end)
    if start and end:
        stats = repo.day_stats(start, end)
    else:
        first = tasks[0].created_at.date() if tasks else C.today()
        stats = repo.day_stats(first, C.today())
    logs = repo.all_logs(start, end)
    if not include_empty_days:
        stats = [s for s in stats if s["planned"] > 0]

    # 工作表 1：任务明细
    tasks_rows = [
        [
            t.record_date,
            t.title,
            t.priority,
            _fmt_dt(t.created_at),
            t.source,
            t.status,
            _fmt_dt(t.completed_at),
            t.incomplete_reason,
            t.remark,
            t.source_task_id or "",
        ]
        for t in tasks
    ]
    tasks_cols = [
        Column("日期", 12),
        Column("任务名称", 36),
        Column("优先级", 8),
        Column("创建时间", 20),
        Column("来源", 10),
        Column("状态", 8),
        Column("完成时间", 20),
        Column("未完成原因", 22),
        Column("备注", 26),
        Column("来源任务 ID", 12),
    ]

    # 工作表 2：每日统计
    stats_rows = [
        [
            s["date"],
            s["planned"],
            s["done"],
            s["incomplete"],
            s["pending"],
            round(s["done"] / s["planned"] * 100, 1) if s["planned"] else 0,
        ]
        for s in stats
    ]
    stats_cols = [
        Column("日期", 12),
        Column("计划数", 10),
        Column("完成数", 10),
        Column("未完成数", 10),
        Column("待确认数", 10),
        Column("完成率(%)", 12, fmt='0.0"%"'),
    ]

    # 工作表 3：修改日志
    logs_rows = [
        [
            lg.task_id,
            lg.record_date,
            lg.task_title,
            lg.action,
            _field_label(lg.field_name),
            lg.old_value,
            lg.new_value,
            _fmt_dt(lg.changed_at),
        ]
        for lg in logs
    ]
    logs_cols = [
        Column("任务 ID", 8),
        Column("日期", 12),
        Column("任务名称", 32),
        Column("操作类型", 10),
        Column("修改字段", 12),
        Column("修改前", 24),
        Column("修改后", 24),
        Column("修改时间", 20),
    ]

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        write_xlsx(
            target,
            [
                Sheet(SHEET_TASKS, tasks_cols, tasks_rows),
                Sheet(SHEET_STATS, stats_cols, stats_rows),
                Sheet(SHEET_LOGS, logs_cols, logs_rows),
            ],
        )
    except PermissionError as exc:
        raise ExportError("无法写入文件，请先关闭同名的 Excel 文件，或换个保存位置") from exc
    except OSError as exc:
        raise ExportError(f"写入文件失败：{exc}") from exc
    return target


def _field_label(name: str) -> str:
    mapping = {
        "title": "任务名称",
        "priority": "优先级",
        "status": "状态",
        "remark": "备注",
        "incomplete_reason": "未完成原因",
        "deleted_at": "删除",
    }
    return mapping.get(name, name or "")
