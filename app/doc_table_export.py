"""附录表格 Excel 导出（每表一 Sheet）。"""

import io
import json
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.models import DocParseTableRow


def _safe_sheet_name(name: str, used: set) -> str:
    base = re.sub(r'[\\/*?:\[\]]+', '_', (name or 'Sheet')[:28])
    if not base:
        base = 'Sheet'
    candidate = base
    i = 1
    while candidate in used:
        suffix = f'_{i}'
        candidate = (base[: 31 - len(suffix)] + suffix) if len(base) + len(suffix) > 31 else base + suffix
        i += 1
    used.add(candidate)
    return candidate


def build_tables_xlsx(file_id, table_records):
    """table_records: list of DocParseTable ORM rows。"""
    wb = Workbook()
    wb.remove(wb.active)
    used_names = set()
    label_map = {
        'seq': '序号',
        'section': '条号',
        'identifier': '标识符',
        'name': '数据元名称',
        'definition': '定义',
        'english_name': '英文名称',
        'data_type': '数据类型',
        'format': '数据格式',
        'value_range': '值域',
        'unit': '计量单位',
        'constraint': '约束条件',
        'remark': '备注',
    }
    codes = list(label_map.keys())

    for tbl in table_records:
        sheet_name = _safe_sheet_name(tbl.table_id or tbl.title, used_names)
        ws = wb.create_sheet(title=sheet_name)
        headers = [label_map[c] for c in codes]
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill('solid', fgColor='E8EEF7')
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

        rows = (
            DocParseTableRow.query.filter_by(table_record_id=tbl.table_record_id)
            .order_by(DocParseTableRow.row_index.asc())
            .all()
        )
        for row in rows:
            data = row.to_dict()
            cells = data.get('display_cells') or data.get('cells') or {}
            if isinstance(cells, str):
                try:
                    cells = json.loads(cells)
                except Exception:
                    cells = {}
            ws.append([str(cells.get(c) or '') for c in codes])

        for col in ws.columns:
            max_len = 12
            col_letter = col[0].column_letter
            for cell in col:
                if cell.value:
                    max_len = max(max_len, min(60, len(str(cell.value)) + 2))
            ws.column_dimensions[col_letter].width = max_len

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
