"""Excel (XLSX) export with the three worksheets defined in PRD section 8."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from app import config as C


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
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover
        raise ExportError("缺少 openpyxl 组件，无法导出 Excel") from exc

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

    wb = Workbook()

    head_font = Font(bold=True, color="FFFFFF", name="Microsoft YaHei", size=10)
    head_fill = PatternFill("solid", fgColor="356AE6")
    body_font = Font(name="Microsoft YaHei", size=10)
    thin = Side(style="thin", color="E7EAF0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center", vertical="center")

    def fill_sheet(ws, headers, rows, widths):
        ws.append(headers)
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=c)
            cell.font = head_font
            cell.fill = head_fill
            cell.alignment = center
            cell.border = border
        for row in rows:
            ws.append(row)
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for row in ws.iter_rows(min_row=2, max_row=max(ws.max_row, 1)):
            for cell in row:
                cell.font = body_font
                cell.border = border
                if isinstance(cell.value, (int, float)):
                    cell.alignment = Alignment(horizontal="center")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    # 工作表 1：任务明细
    ws1 = wb.active
    ws1.title = SHEET_TASKS
    rows1 = [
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
    fill_sheet(
        ws1,
        ["日期", "任务名称", "优先级", "创建时间", "来源", "状态", "完成时间", "未完成原因", "备注", "来源任务 ID"],
        rows1,
        [12, 36, 8, 20, 10, 8, 20, 22, 26, 12],
    )

    # 工作表 2：每日统计
    ws2 = wb.create_sheet(SHEET_STATS)
    rows2 = [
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
    fill_sheet(
        ws2,
        ["日期", "计划数", "完成数", "未完成数", "待确认数", "完成率(%)"],
        rows2,
        [12, 10, 10, 10, 10, 12],
    )
    for row in ws2.iter_rows(min_row=2, max_row=max(ws2.max_row, 1), min_col=6, max_col=6):
        for cell in row:
            cell.number_format = '0.0"%"'

    # 工作表 3：修改日志
    ws3 = wb.create_sheet(SHEET_LOGS)
    rows3 = [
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
    fill_sheet(
        ws3,
        ["任务 ID", "日期", "任务名称", "操作类型", "修改字段", "修改前", "修改后", "修改时间"],
        rows3,
        [8, 12, 32, 10, 12, 24, 24, 20],
    )

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        wb.save(target)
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
