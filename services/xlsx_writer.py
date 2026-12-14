"""纯 Python 实现的最简 XLSX 写入器（零依赖，便于单文件打包）。

只覆盖 Daily SOP 导出需要的功能：多工作表、粗体表头、底色、列宽、冻结首行、
数字格式、SST 共享字符串，以及 zip 容器（不用压缩，产出略大但完全兼容 Excel/WPS）。
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape


@dataclass
class Style:
    """单元格样式：粗体 + 白字 + 纯色底 + 居中（NULL 为默认样式）。"""

    bold: bool = False
    font_color: str | None = None
    fill_color: str | None = None
    center: bool = False
    number_format: str | None = None


DEFAULT = Style()
HEADER = Style(bold=True, font_color="FFFFFF", fill_color="356AE6", center=True)
CENTER = Style(center=True)


@dataclass
class Column:
    title: str
    width: int = 12
    fmt: str | None = None  # 单元格数字格式，如 '0.0"%"'


@dataclass
class Sheet:
    name: str
    columns: list[Column]
    rows: list[list] = field(default_factory=list)


def _col_letter(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


class _SharedStrings:
    def __init__(self) -> None:
        self._items: list[str] = []
        self._index: dict[str, int] = {}

    def ref(self, text: str) -> int:
        if text not in self._index:
            self._index[text] = len(self._items)
            self._items.append(text)
        return self._index[text]

    def xml(self) -> str:
        body = "".join(
            f'<si><t xml:space="preserve">{escape(s)}</t></si>' for s in self._items
        )
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            f'count="{len(self._items)}" uniqueCount="{len(self._items)}">{body}</sst>'
        )


class _Styles:
    """把用到的 Style 收集成 styles.xml 的 font/fill/xf 表。"""

    def __init__(self) -> None:
        self.items: list[Style] = [DEFAULT]
        self._index: dict[tuple, int] = {}

    def ref(self, style: Style) -> int:
        key = (style.bold, style.font_color, style.fill_color, style.center, style.number_format)
        if key not in self._index:
            self._index[key] = len(self.items)
            self.items.append(style)
        return self._index[key]

    def xml(self) -> str:
        fonts: list[str] = []
        fills: list[str] = ['<fill><patternFill patternType="none"/></fill>',
                            '<fill><patternFill patternType="gray125"/></fill>']
        xfs: list[str] = []

        def font_xml(s: Style) -> str:
            props = '<sz val="10"/><name val="Microsoft YaHei"/>'
            if s.bold:
                props += "<b/>"
            color = s.font_color or "000000"
            props += f'<color rgb="FF{color}"/>'
            return f"<font>{props}</font>"

        def fill_xml(s: Style) -> str:
            if not s.fill_color:
                return ""
            return (
                f'<fill><patternFill patternType="solid">'
                f'<fgColor rgb="FF{s.fill_color}"/><bgColor indexed="64"/></patternFill></fill>'
            )

        for s in self.items:
            f = font_xml(s)
            if f not in fonts:
                fonts.append(f)
            if s.fill_color:
                fx = fill_xml(s)
                if fx not in fills:
                    fills.append(fx)

        for s in self.items:
            font_id = fonts.index(font_xml(s))
            fill_id = fills.index(fill_xml(s)) if s.fill_color else 0
            num_fmt_id = 164 if s.number_format else 0
            attrs = (
                f'<xf numFmtId="{num_fmt_id}" fontId="{font_id}" fillId="{fill_id}" '
                f'borderId="0" xfId="0" applyFont="1" applyFill="1"'
            )
            if num_fmt_id:
                attrs += ' applyNumberFormat="1"'
            horizontal = ' horizontal="center"' if s.center else ""
            align = f'<alignment{horizontal} vertical="center"/>'
            xfs.append(attrs + f' applyAlignment="1">{align}</xf>')

        num_fmts = ""
        if any(s.number_format for s in self.items):
            fmt = next(s.number_format for s in self.items if s.number_format)
            num_fmts = (
                '<numFmts count="1">'
                f'<numFmt numFmtId="164" formatCode="{escape(fmt, {chr(34): "&quot;"})}"/>'
                "</numFmts>"
            )
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"{num_fmts}"
            f'<fonts count="{len(fonts)}">{"".join(fonts)}</fonts>'
            f'<fills count="{len(fills)}">{"".join(fills)}</fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            f'<cellXfs count="{len(xfs)}">{"".join(xfs)}</cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
            "</styleSheet>"
        )


def _cell_xml(ref: str, value, style_id: int, sst: _SharedStrings) -> str:
    if value is None or value == "":
        if style_id:
            return f'<c r="{ref}" s="{style_id}"/>'
        return ""
    if isinstance(value, bool):
        return f'<c r="{ref}" s="{style_id}" t="b"><v>{int(value)}</v></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}" s="{style_id}"><v>{value}</v></c>'
    if isinstance(value, (datetime, date)):
        value = value.strftime("%Y-%m-%d %H:%M:%S" if isinstance(value, datetime) else "%Y-%m-%d")
    text = str(value)
    idx = sst.ref(text)
    return f'<c r="{ref}" s="{style_id}" t="s"><v>{idx}</v></c>'


def _sheet_xml(sheet: Sheet, sst: _SharedStrings, styles: _Styles) -> str:
    rows_xml: list[str] = []
    head_cells = []
    for c, col in enumerate(sheet.columns):
        ref = f"{_col_letter(c)}1"
        head_cells.append(_cell_xml(ref, col.title, styles.ref(HEADER), sst))
    rows_xml.append(f'<row r="1">{"".join(head_cells)}</row>')

    for r, row in enumerate(sheet.rows, start=2):
        cells = []
        for c, col in enumerate(sheet.columns):
            value = row[c] if c < len(row) else None
            style = CENTER if isinstance(value, (int, float)) or col.fmt else DEFAULT
            if col.fmt:
                style = Style(center=True, number_format=col.fmt)
            cells.append(_cell_xml(f"{_col_letter(c)}{r}", value, styles.ref(style), sst))
        rows_xml.append(f'<row r="{r}">{"".join(cells)}</row>')

    cols_xml = "".join(
        f'<col min="{i}" max="{i}" width="{col.width}" customWidth="1"/>'
        for i, col in enumerate(sheet.columns, start=1)
    )
    last = _col_letter(len(sheet.columns) - 1) + str(max(len(sheet.rows) + 1, 1))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:{last}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        "</sheetView></sheetViews>"
        '<sheetFormatPr defaultRowHeight="16"/>'
        f"<cols>{cols_xml}</cols>"
        f"<sheetData>{''.join(rows_xml)}</sheetData>"
        f'<autoFilter ref="A1:{last}"/>'
        "</worksheet>"
    )


def _esc(text: str) -> str:
    return escape(text, {'"': "&quot;"})


def write_xlsx(target: Path | str, sheets: list[Sheet]) -> Path:
    """把若干工作表写成 xlsx 文件（zip store，无第三方依赖）。"""
    target = Path(target)
    sst = _SharedStrings()
    styles = _Styles()
    sheet_xmls = [_sheet_xml(sh, sst, styles) for sh in sheets]

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '<Override PartName="/xl/sharedStrings.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(sheet_xmls) + 1)
            )
            + "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            "<sheets>"
            + "".join(
                f'<sheet name="{_esc(sh.name)}" sheetId="{i}" r:id="rId{i}"/>'
                for i, sh in enumerate(sheets, start=1)
            )
            + "</sheets></workbook>",
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(
                f'<Relationship Id="rId{i}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{i}.xml"/>'
                for i in range(1, len(sheet_xmls) + 1)
            )
            + f'<Relationship Id="rId{len(sheet_xmls) + 1}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
            f'<Relationship Id="rId{len(sheet_xmls) + 2}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" '
            'Target="sharedStrings.xml"/>'
            "</Relationships>",
        )
        for i, xml in enumerate(sheet_xmls, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", xml)
        zf.writestr("xl/styles.xml", styles.xml())
        zf.writestr("xl/sharedStrings.xml", sst.xml())
    return target
