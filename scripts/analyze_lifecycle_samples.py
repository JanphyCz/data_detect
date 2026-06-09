"""Analyze 01-11 sample folders and write analysis/*.md notes."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "uploads" / "doc_parse"
OUT = BASE / "analysis"


def extract_text(path: Path) -> str:
    if path.suffix.lower() != ".pdf" or path.stat().st_size < 500:
        return ""
    try:
        import fitz

        doc = fitz.open(path)
        parts = [page.get_text() for page in doc]
        doc.close()
        return "\n".join(parts)
    except Exception as exc:
        return f"[extract error: {exc}]"


def find_labels(text: str) -> list[str]:
    labels = set()
    for m in re.finditer(r"[\u4e00-\u9fff（）()A-Za-z0-9]{2,20}[：:]", text):
        labels.add(m.group(0).rstrip("：:"))
    for kw in (
        "项目名称", "项目代码", "建设单位", "发证机关", "建设规模", "建设地点",
        "发文字号", "批复文号", "许可证编号", "用地单位", "工程名称",
    ):
        if kw in text:
            labels.add(kw)
    return sorted(labels)[:40]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    gap_lines = ["# 11 类模板缺口矩阵\n", "| 序号 | 类型 | 样例数 | 分析文件 |\n", "|------|------|--------|----------|\n"]

    for folder in sorted(BASE.iterdir()):
        if not folder.is_dir() or not re.match(r"^\d{2}_", folder.name):
            continue
        idx, name = folder.name.split("_", 1)
        files = [f for f in folder.iterdir() if f.is_file() and f.stat().st_size > 500]
        analyzed = []
        for f in files[:3]:
            text = extract_text(f) if f.suffix.lower() == ".pdf" else f"[non-pdf: {f.suffix}]"
            analyzed.append((f.name, text[:3000], find_labels(text if isinstance(text, str) else "")))

        out_path = OUT / f"{idx}_{name}_fields.md"
        lines = [f"# {idx}. {name} 样例字段分析\n", f"样例数: {len(files)}\n\n"]
        for fname, preview, labels in analyzed:
            lines.append(f"## {fname}\n\n")
            lines.append("**识别标签:** " + ", ".join(labels[:25]) + "\n\n")
            lines.append("```\n" + preview[:1500] + "\n```\n\n")
        out_path.write_text("".join(lines), encoding="utf-8")
        gap_lines.append(f"| {idx} | {name} | {len(files)} | [{idx}_{name}_fields.md]({idx}_{name}_fields.md) |\n")
        print(f"wrote {out_path.name}")

    (OUT / "gap_matrix.md").write_text("".join(gap_lines), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
