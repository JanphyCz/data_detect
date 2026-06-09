"""结构化结果 Excel 导出样式（openpyxl）。"""

import io

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_COMMON_HEAD = PatternFill(fill_type='solid', fgColor='F0F7FF')
_COMMON_CELL = PatternFill(fill_type='solid', fgColor='F7FBFF')
_SPECIFIC_HEAD = PatternFill(fill_type='solid', fgColor='F1FFF5')
_SPECIFIC_CELL = PatternFill(fill_type='solid', fgColor='F7FFF8')
_FIXED_HEAD = PatternFill(fill_type='solid', fgColor='FAFAFA')
_FIXED_CELL = PatternFill(fill_type='solid', fgColor='FFFFFF')

_HEADER_FONT = Font(name='微软雅黑', size=11, bold=True, color='262626')
_GROUP_FONT = Font(name='微软雅黑', size=11, bold=True, color='262626')
_DATA_FONT = Font(name='微软雅黑', size=10, color='333333')
_THIN_BORDER = Border(
    left=Side(style='thin', color='D9D9D9'),
    right=Side(style='thin', color='D9D9D9'),
    top=Side(style='thin', color='D9D9D9'),
    bottom=Side(style='thin', color='D9D9D9'),
)
_ALIGN_HEADER = Alignment(horizontal='center', vertical='center', wrap_text=True)
_ALIGN_DATA = Alignment(vertical='center', wrap_text=True)


def _cell_display_len(value):
    if value is None:
        return 0
    text = str(value)
    lines = text.splitlines() or ['']
    return max(len(line.encode('gbk', errors='replace')) for line in lines)


def _row_height_for_cell(value, *, base=16, line_h=14, max_h=96):
    if value is None:
        return base
    text = str(value)
    line_count = max(1, len(text.splitlines()))
    if len(text) > 80:
        line_count = max(line_count, min(6, (len(text) // 40) + 1))
    return min(max_h, max(base, line_count * line_h + 4))


def _style_cell(cell, *, fill, font=_DATA_FONT, alignment=_ALIGN_DATA):
    cell.fill = fill
    cell.font = font
    cell.alignment = alignment
    cell.border = _THIN_BORDER


def build_summary_structured_xlsx(files, *, sheet_name='结构化结果'):
    """紧凑列表导出：固定通用列，不含专项动态列。"""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]

    headers = [
        '文件名称', '匹配模板类型', '批复文号', '项目代码', '项目名称', '批复日期',
        '复核结论', '最近解析时间', '最近AI复核时间',
    ]
    for col_idx, title in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=title)
        _style_cell(cell, fill=_FIXED_HEAD, font=_HEADER_FONT, alignment=_ALIGN_HEADER)
    ws.row_dimensions[1].height = 26

    for row_idx, frec in enumerate(files or [], start=2):
        values = [
            frec.get('file_name') or '',
            frec.get('template_type') or '',
            frec.get('doc_number') or '',
            frec.get('project_code') or '',
            frec.get('project_name') or '',
            frec.get('approval_date') or '',
            frec.get('overall_review_status') or '',
            frec.get('latest_parse_time') or '',
            frec.get('latest_review_time') or '',
        ]
        row_max_h = 18
        for col_idx, val in enumerate(values, start=1):
            ws.cell(row=row_idx, column=col_idx, value=val)
            _style_cell(ws.cell(row=row_idx, column=col_idx), fill=_FIXED_CELL)
            row_max_h = max(row_max_h, _row_height_for_cell(val))
        ws.row_dimensions[row_idx].height = row_max_h

    max_col = len(headers)
    for col in range(1, max_col + 1):
        letter = get_column_letter(col)
        max_len = 10
        for row in range(1, ws.max_row + 1):
            val = ws.cell(row=row, column=col).value
            max_len = max(max_len, _cell_display_len(val))
        ws.column_dimensions[letter].width = min(52, max(12, max_len * 0.9 + 2))

    ws.freeze_panes = 'B2'
    if max_col >= 1 and ws.max_row >= 1:
        ws.auto_filter.ref = f'A1:{get_column_letter(max_col)}{ws.max_row}'

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out


def build_wide_structured_xlsx(files, field_column_groups, *, sheet_name='结构化结果'):
    """宽表导出：双层表头（通用/专项分组），单元格为复核后最终值。"""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]

    fixed_leading = ['文件名称', '复核结论']
    fixed_trailing = ['最近解析时间', '最近AI复核时间']
    flat_columns = []
    for grp in field_column_groups or []:
        flat_columns.extend(grp.get('columns') or [])

    col_idx = 1
    for title in fixed_leading:
        cell = ws.cell(row=1, column=col_idx, value=title)
        _style_cell(cell, fill=_FIXED_HEAD, font=_HEADER_FONT, alignment=_ALIGN_HEADER)
        ws.merge_cells(start_row=1, start_column=col_idx, end_row=2, end_column=col_idx)
        col_idx += 1

    for grp in field_column_groups or []:
        cols = grp.get('columns') or []
        if not cols:
            continue
        start = col_idx
        label = grp.get('group_label') or ''
        head_fill = _COMMON_HEAD if grp.get('group_key') == 'common' else _SPECIFIC_HEAD
        cell = ws.cell(row=1, column=start, value=label)
        _style_cell(cell, fill=head_fill, font=_GROUP_FONT, alignment=_ALIGN_HEADER)
        end = start + len(cols) - 1
        if end > start:
            ws.merge_cells(start_row=1, start_column=start, end_row=1, end_column=end)
        for sub in cols:
            sub_cell = ws.cell(row=2, column=col_idx, value=sub.get('field_name') or sub.get('field_code'))
            _style_cell(sub_cell, fill=head_fill, font=_HEADER_FONT, alignment=_ALIGN_HEADER)
            col_idx += 1

    for title in fixed_trailing:
        cell = ws.cell(row=1, column=col_idx, value=title)
        _style_cell(cell, fill=_FIXED_HEAD, font=_HEADER_FONT, alignment=_ALIGN_HEADER)
        ws.merge_cells(start_row=1, start_column=col_idx, end_row=2, end_column=col_idx)
        col_idx += 1

    ws.row_dimensions[1].height = 26
    ws.row_dimensions[2].height = 24
    max_col = col_idx - 1

    for row_idx, frec in enumerate(files or [], start=3):
        c = 1
        ws.cell(row=row_idx, column=c, value=frec.get('file_name') or '')
        _style_cell(ws.cell(row=row_idx, column=c), fill=_FIXED_CELL)
        c += 1
        ws.cell(row=row_idx, column=c, value=frec.get('overall_review_status') or '')
        _style_cell(ws.cell(row=row_idx, column=c), fill=_FIXED_CELL)
        c += 1

        fv = frec.get('field_values') or {}
        row_max_h = 18
        for col in flat_columns:
            val = fv.get(col.get('key')) or ''
            ws.cell(row=row_idx, column=c, value=val)
            is_common = col.get('field_group') == '通用' or col.get('sort_group') == 0
            _style_cell(ws.cell(row=row_idx, column=c), fill=_COMMON_CELL if is_common else _SPECIFIC_CELL)
            row_max_h = max(row_max_h, _row_height_for_cell(val))
            c += 1

        for val in (frec.get('latest_parse_time') or '', frec.get('latest_review_time') or ''):
            ws.cell(row=row_idx, column=c, value=val)
            _style_cell(ws.cell(row=row_idx, column=c), fill=_FIXED_CELL)
            row_max_h = max(row_max_h, _row_height_for_cell(val))
            c += 1
        ws.row_dimensions[row_idx].height = row_max_h

    for col in range(1, max_col + 1):
        letter = get_column_letter(col)
        max_len = 10
        for row in range(1, ws.max_row + 1):
            val = ws.cell(row=row, column=col).value
            max_len = max(max_len, _cell_display_len(val))
        ws.column_dimensions[letter].width = min(52, max(12, max_len * 0.9 + 2))

    ws.freeze_panes = 'B3'
    if max_col >= 1 and ws.max_row >= 2:
        ws.auto_filter.ref = f'A2:{get_column_letter(max_col)}{ws.max_row}'

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out


def build_styled_structured_xlsx(df, *, sheet_name='结构化结果'):
    """长表导出（字段级明细，保留兼容）。"""
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False, sheet_name=sheet_name[:31], engine='openpyxl')
    buffer.seek(0)

    wb = load_workbook(buffer)
    ws = wb.active
    ws.title = sheet_name[:31]

    max_row = ws.max_row
    max_col = ws.max_column
    if max_row < 1 or max_col < 1:
        empty_out = io.BytesIO()
        wb.save(empty_out)
        empty_out.seek(0)
        return empty_out

    header_fill = PatternFill(fill_type='solid', fgColor='2F5496')
    header_font = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')

    for col_idx in range(1, max_col + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = _ALIGN_HEADER
        cell.border = _THIN_BORDER
    ws.row_dimensions[1].height = 24

    for row_idx in range(2, max_row + 1):
        row_max_h = 18
        for col_idx in range(1, max_col + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = _DATA_FONT
            cell.alignment = _ALIGN_DATA
            cell.border = _THIN_BORDER
            row_max_h = max(row_max_h, _row_height_for_cell(cell.value))
        ws.row_dimensions[row_idx].height = row_max_h

    for col_idx in range(1, max_col + 1):
        letter = get_column_letter(col_idx)
        max_len = 8
        for row_idx in range(1, max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            max_len = max(max_len, _cell_display_len(val))
        ws.column_dimensions[letter].width = min(52, max(10, max_len * 0.9 + 2))

    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out
