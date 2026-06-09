"""附录表 LLM 复核结果合并逻辑（无网络）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.doc_table_llm_review import apply_llm_review_to_row_items, _merge_row_review


def test_merge_fabricated_cleared():
    extracted = {'name': '捏造名称', 'identifier': 'DE001'}
    llm_cells = {
        'name': {
            'extracted': '捏造名称',
            'corrected': '',
            'is_corrected': True,
            'field_status': 'FAIL',
            'issue_type': 'fabricated',
            'reason': 'OCR 中无此名称',
        },
        'identifier': {
            'extracted': 'DE001',
            'corrected': 'DE001',
            'is_corrected': False,
            'field_status': 'PASS',
            'issue_type': 'ok',
            'reason': '',
        },
    }
    corrected, row_st, _, is_corr, details = _merge_row_review(
        extracted, llm_cells, ['name', 'identifier'],
    )
    assert corrected['name'] == ''
    assert row_st == 'FAIL'
    assert is_corr is True
    assert details['name']['issue_type'] == 'fabricated'


def test_apply_by_row_index():
    items = [{
        'table_id': 't1',
        'row_index': 0,
        'row_record_id': 'R1',
        'extracted_cells': {'name': '电流'},
    }]
    llm_tables = [{
        'table_id': 't1',
        'row_reviews': [{
            'row_index': 0,
            'review_status': 'PASS',
            'cells': {
                'name': {
                    'extracted': '电流',
                    'corrected': '电流',
                    'is_corrected': False,
                    'field_status': 'PASS',
                    'issue_type': 'ok',
                    'reason': '',
                },
            },
        }],
    }]
    out = apply_llm_review_to_row_items(items, llm_tables, canonical=['name'])
    assert out[0]['corrected_cells']['name'] == '电流'
    assert out[0]['review_status'] == 'PASS'


if __name__ == '__main__':
    test_merge_fabricated_cleared()
    test_apply_by_row_index()
    print('ok')
