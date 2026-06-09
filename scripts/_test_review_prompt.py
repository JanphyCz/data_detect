"""验证精简后的 AI 复核 Prompt（本地一次性脚本）。"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / '.env')

from app.main import app
from app.models import DocParseFile, DocTemplate, db

fid = 'DFIL-20260521-E380CB82'
with app.app_context():
    from app.main import _DOC_REVIEW_API
    h = _DOC_REVIEW_API
    file_row = DocParseFile.query.get(fid)
    extracted = json.loads(file_row.extracted_fields_json)
    tpl = DocTemplate.query.get(file_row.template_id).to_dict()
    messages = h._build_review_prompt(file_row, tpl, extracted)
    print('user_len', len(messages[1]['content']))
    start = time.time()
    text = h._call_llm_for_review(messages, review_batch_id='TEST', file_id=fid)
    parsed = h._parse_llm_json(text)
    field_items = h._compact_field_items(extracted, tpl)
    ocr_full = h._review_ocr_text(file_row)
    rules = tpl.get('extraction_rules') or {}
    rule_reviews = h._build_rule_field_reviews(field_items, ocr_full, rules)
    min_conf = float(h._cfg.get('DOC_AI_REVIEW_MIN_CONFIDENCE', 0.75))
    merged = h._merge_review_results(field_items, parsed, rule_reviews, min_conf)
    print(
        'OK', round(time.time() - start, 1),
        'llm', parsed.get('overall_status'),
        'merged', merged.get('overall_status'),
        'fields', len(merged.get('field_reviews') or []),
        'corrected', len(merged.get('corrected_fields') or {}),
        'rules', len(rule_reviews),
    )
