"""Generate uploads/doc_parse/匹配模板字段.md from lifecycle template schemas."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.doc_lifecycle_template_presets import build_all_lifecycle_templates


def main() -> None:
    lines = [
        "# 13 类非结构化文件匹配模板字段规范\n",
        "\n",
        "字段采用 Schema v2：`common`（通用头字段）+ `specific`（类型专有字段）。\n",
        "\n",
        "招标类模板（施工/监理招标公告、中标公示）见文末附录，本次未纳入预置导入。\n",
        "\n",
    ]
    for tpl in build_all_lifecycle_templates():
        schema = tpl["field_schema"]
        lines.append(f"## {tpl['category']} (`{tpl['template_code']}`)\n\n")
        lines.append("| 分组 | code | 字段名 | 必填 | 类型 |\n")
        lines.append("|------|------|--------|------|------|\n")
        for group in ("common", "specific"):
            for code, meta in (schema.get(group) or {}).items():
                req = "是" if meta.get("required") else "否"
                ftype = meta.get("type") or "string"
                label = meta.get("label") or code
                lines.append(f"| {group} | `{code}` | {label} | {req} | {ftype} |\n")
        lines.append("\n")

    lines.append("---\n\n## 附录：后续扩展（非本次 11 类预置）\n\n")
    lines.append("以下类型在业务清单中存在，暂未生成预置模板：\n\n")
    for name in ("施工监理招标公告", "施工监理中标结果公示", "施工招标公告"):
        lines.append(f"- {name}\n")

    out = ROOT / "uploads" / "doc_parse" / "匹配模板字段.md"
    out.write_text("".join(lines), encoding="utf-8")
    print(f"written {out}")


if __name__ == "__main__":
    main()
