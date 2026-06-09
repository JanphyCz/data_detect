"""验收：段落式 OCR + LLM 抽取（可用 MOCK 跳过真实 API）。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

SAMPLE_OCR = """
7.2.7 电流
中文名称:电流。
定义:设备特定位置的电流。
英文名称:Current。
数据类型:数值型。
数据单位:A。
值域:实数型。
约束条件:O。
7.2.8 功率
中文名称:功率。
定义:单位时间内所做功的多少或能量转换的速率。
英文名称:Power。
数据类型:数值型。
数据单位:W。
值域:实数型。
约束条件:O。
"""


def _mock_llm(messages, timeout_sec=60, temperature=0, extra_payload=None):
    payload = {
        'tables': [{
            'table_id': 'ch7',
            'title': '第7章 数据元',
            'rows': [
                {
                    'seq': '7.2.7', 'section': '7.2.7', 'name': '电流',
                    'definition': '设备特定位置的电流。', 'english_name': 'Current',
                    'data_type': '数值型', 'unit': 'A', 'value_range': '实数型',
                    'constraint': 'O', 'identifier': '',
                },
                {
                    'seq': '7.2.8', 'section': '7.2.8', 'name': '功率',
                    'definition': '单位时间内所做功的多少或能量转换的速率。',
                    'english_name': 'Power', 'data_type': '数值型', 'unit': 'W',
                    'value_range': '实数型', 'constraint': 'O', 'identifier': '',
                },
            ],
        }],
    }
    return json.dumps(payload, ensure_ascii=False), {}


def main():
    from app import create_app
    from app.doc_table_llm_extract import extract_tables_llm, _split_ocr_chunks, _merge_table_payloads
    from app.doc_template_presets import build_standard_data_element_registry_template
    from app.doc_table_review import review_table_rows

    chunks = _split_ocr_chunks(SAMPLE_OCR, chunk_chars=12000, overlap=800)
    assert len(chunks) >= 1, 'chunk split failed'

    tpl = build_standard_data_element_registry_template()
    app = create_app()
    with app.app_context():
        cfg = app.config
        use_mock = os.environ.get('TABLE_LLM_TEST_MOCK', '1') == '1'
        llm_fn = _mock_llm if use_mock else None
        if not use_mock:
            from app.main import call_openai_chat
            llm_fn = call_openai_chat

        result = extract_tables_llm(SAMPLE_OCR, tpl, cfg=cfg, llm_call_fn=llm_fn)
        tables = result.get('tables') or []
        assert tables, 'no tables'
        rows = tables[0].get('rows') or []
        assert len(rows) >= 2, f'expected >=2 rows, got {len(rows)}'
        assert rows[0].get('name') == '电流'
        assert rows[1].get('english_name') == 'Power'
        assert rows[0].get('english_name') == 'Current'

        from app.doc_table_llm_extract import _normalize_row, _build_field_lookup
        from app.doc_template_presets import get_table_column_config
        col = get_table_column_config(tpl)
        lookup = _build_field_lookup(col['canonical'], col['aliases'])
        cn = _normalize_row(
            {'序号': '9', '数据元名称': '测试', '英文名称': 'TestEn'},
            col['canonical'],
            field_lookup=lookup,
        )
        assert cn and cn.get('english_name') == 'TestEn', cn

        row_items = [{'row_index': i, 'cells': r} for i, r in enumerate(rows)]
        review = review_table_rows(row_items, extract_method='llm_v1')
        assert review['overall_status'] != 'FAIL', review

        print('OK: tables=', len(tables), 'rows=', len(rows), 'review=', review['overall_status'])
        print('meta=', json.dumps(result.get('meta') or {}, ensure_ascii=False))


if __name__ == '__main__':
    main()
