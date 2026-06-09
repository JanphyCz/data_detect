"""Validate lifecycle template schema, matching and extraction on sample files."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.doc_extract_engine import extract_fields
from app.doc_lifecycle_template_presets import build_all_lifecycle_templates
from app.doc_parse_engine import parse_single_file
from app.doc_template_matcher import resolve_template
from app.doc_template_presets import normalize_template_schema


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    templates = build_all_lifecycle_templates()
    all_tpl_dicts = [t for t in templates]

    lines = ["# 11 类生命周期模板验证报告\n\n"]
    ok_match = ok_schema = 0

    for tpl in templates:
        code = tpl["template_code"]
        name = tpl["category"]
        schema = normalize_template_schema(tpl["field_schema"])
        field_count = len(schema.get("fields") or [])
        lines.append(f"## {name} (`{code}`)\n\n")
        lines.append(f"- 字段数: {field_count}\n")

        sample = tpl.get("sample_file_path") or ""
        sample_path = ROOT / sample if sample else None
        if not sample_path or not sample_path.exists():
            lines.append(f"- 样例文件: **缺失** `{sample}`\n\n")
            continue

        parsed = parse_single_file(str(sample_path), pdf_engine="auto")
        ocr_text = parsed.get("ocr_text") or ""
        ocr_note = "有文本层" if len(ocr_text.strip()) > 100 else "需OCR/文本较少"
        lines.append(f"- 样例: `{sample}` ({ocr_note})\n")

        resolved = resolve_template(
            all_tpl_dicts,
            filename=sample_path.name,
            ocr_text=ocr_text,
            auto_match=True,
            cfg={},
            llm_call_fn=None,
        )
        matched = (resolved.get("template") or {}).get("template_code")
        match_ok = matched == code
        if match_ok:
            ok_match += 1
        lines.append(f"- 模板匹配: {'通过' if match_ok else '失败'} (命中 `{matched}`)\n")

        if schema.get("fields"):
            ok_schema += 1

        final_tpl = resolved.get("template") if match_ok else tpl
        extracted = extract_fields(ocr_text, final_tpl)
        fields = extracted.get("fields") or {}
        required_codes = [
            f["code"]
            for f in (schema.get("fields") or [])
            if f.get("required")
        ]
        hit_required = sum(1 for c in required_codes if fields.get(c))
        lines.append(
            f"- 抽取: 共 {len([v for v in fields.values() if v])} 个非空字段；"
            f"必填命中 {hit_required}/{len(required_codes)}\n"
        )
        if fields:
            lines.append("- 非空字段: " + ", ".join(f"`{k}`" for k, v in fields.items() if v) + "\n")
        lines.append("\n")

    lines.append("---\n\n")
    lines.append(f"**汇总**: 模板数 {len(templates)}；Schema 有效 {ok_schema}/{len(templates)}；样例匹配通过 {ok_match}/{len(templates)}\n")

    out = ROOT / "uploads" / "doc_parse" / "analysis" / "template_validation_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(lines), encoding="utf-8")
    print(f"written {out}")
    print(f"match ok: {ok_match}/{len(templates)}")


if __name__ == "__main__":
    main()
