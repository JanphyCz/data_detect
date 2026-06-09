# -*- coding: utf-8 -*-
"""Copy external deliverables into xmqsmzq-projectinfo and fix relative links for offline zip."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PKG = Path(__file__).resolve().parents[1]

DIRS = {
    "bid": PKG / "01-招投中标",
    "dispatch": PKG / "02-项目调度",
    "fuma": PKG / "03-项目统一赋码",
    "ref_tdld": PKG / "04-参考-投贷联动",
}

def _iter_ai_ask() -> list[tuple[Path, Path]]:
    src = ROOT / "output" / "AI_ASK"
    out = []
    if src.is_dir():
        for f in src.rglob("*"):
            if f.is_file():
                out.append((f, DIRS["bid"] / f.relative_to(src)))
    return out


def _iter_dispatch() -> list[tuple[Path, Path]]:
    src = ROOT / "output" / "xmqsmzq-dispatch"
    out = []
    if src.is_dir():
        for f in src.rglob("*"):
            if f.is_file():
                rel = f.relative_to(src)
                # scripts are dev-only; skip to keep package lean
                if rel.parts and rel.parts[0] == "scripts":
                    continue
                out.append((f, DIRS["dispatch"] / rel))
    return out


def _iter_proj_dispatch() -> list[tuple[Path, Path]]:
    src = ROOT / "output" / "proj_dispatch_model"
    out = []
    if src.is_dir():
        for f in src.rglob("*"):
            if f.is_file():
                rel = f.relative_to(src)
                if rel.parts and rel.parts[0] == "scripts":
                    continue
                out.append((f, DIRS["dispatch"] / "proj_dispatch_model" / rel))
    return out


def _iter_tdld_ref() -> list[tuple[Path, Path]]:
    src = ROOT / "output"
    names = ["投贷联动数据集-ER与血缘图谱.md", "投贷联动数据集-ER与血缘图谱.html"]
    return [(src / n, DIRS["ref_tdld"] / n) for n in names if (src / n).is_file()]


def _move_fuma_local() -> None:
    moves = [
        (PKG / "项目全生命周期数据集-项目统一赋码模型-综合报告.html", DIRS["fuma"] / "项目全生命周期数据集-项目统一赋码模型-综合报告.html"),
        (PKG / "项目统一赋码-数据源表清单分析.md", DIRS["fuma"] / "项目统一赋码-数据源表清单分析.md"),
    ]
    for src, dst in moves:
        if src.is_file() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    for sub in ("data",):
        s = PKG / sub
        d = DIRS["fuma"] / sub
        if s.is_dir():
            d.mkdir(parents=True, exist_ok=True)
            for f in s.iterdir():
                if f.is_file():
                    target = d / f.name
                    if not target.exists():
                        shutil.move(str(f), str(target))


def copy_all() -> int:
    DIRS["bid"].mkdir(parents=True, exist_ok=True)
    DIRS["dispatch"].mkdir(parents=True, exist_ok=True)
    DIRS["fuma"].mkdir(parents=True, exist_ok=True)
    DIRS["ref_tdld"].mkdir(parents=True, exist_ok=True)

    pairs = _iter_ai_ask() + _iter_dispatch() + _iter_proj_dispatch() + _iter_tdld_ref()
    n = 0
    for src, dst in pairs:
        if not src.is_file():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        n += 1
    return n


LINK_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\.\./AI_ASK/", "01-招投中标/"),
    (r"\.\./xmqsmzq-dispatch/", "02-项目调度/"),
    (r"\.\./投贷联动数据集", "../04-参考-投贷联动/投贷联动数据集"),
    (r"\.\./proj_dispatch_model/", "proj_dispatch_model/"),
    # from 03-项目统一赋码 → sibling dirs
    (r'href="\./项目全生命周期数据集-项目统一赋码模型-综合报告\.html"', 'href="03-项目统一赋码/项目全生命周期数据集-项目统一赋码模型-综合报告.html"'),
    (r'href="\./项目统一赋码-数据源表清单分析\.md"', 'href="03-项目统一赋码/项目统一赋码-数据源表清单分析.md"'),
    # summary report (root)
    (r'href="\./项目全生命周期数据集-项目统一赋码模型-综合报告\.html"', 'href="03-项目统一赋码/项目全生命周期数据集-项目统一赋码模型-综合报告.html"'),
]


def fix_links_in_file(path: Path) -> bool:
    if path.suffix.lower() not in {".html", ".md"}:
        return False
    text = path.read_text(encoding="utf-8")
    orig = text
    for pat, repl in LINK_REPLACEMENTS:
        text = re.sub(pat, repl, text)
    # fuma report inside 03: dispatch ref uses ../02-项目调度
    if "03-项目统一赋码" in str(path).replace("\\", "/"):
        text = text.replace('href="../xmqsmzq-dispatch/', 'href="../02-项目调度/')
        text = text.replace('href="../投贷联动数据集', 'href="../04-参考-投贷联动/投贷联动数据集')
        # do not strip ../ for sibling category dirs
    if text != orig:
        path.write_text(text, encoding="utf-8")
        return True
    return False


def fix_all_links() -> int:
    changed = 0
    for f in PKG.rglob("*"):
        if f.is_file() and fix_links_in_file(f):
            changed += 1
    return changed


def patch_summary_html() -> None:
    p = PKG / "项目全生命周期数据集-汇总模型综合报告.html"
    if not p.is_file():
        return
    text = p.read_text(encoding="utf-8")
    repl = [
        ('href="../AI_ASK/', 'href="01-招投中标/'),
        ('href="../xmqsmzq-dispatch/', 'href="02-项目调度/'),
        ('href="./项目全生命周期数据集-项目统一赋码模型-综合报告.html"', 'href="03-项目统一赋码/项目全生命周期数据集-项目统一赋码模型-综合报告.html"'),
        ('href="./项目统一赋码-数据源表清单分析.md"', 'href="03-项目统一赋码/项目统一赋码-数据源表清单分析.md"'),
    ]
    for a, b in repl:
        text = text.replace(a, b)
    # enrich file grid with more offline links
    extra = """
    <div class="file-card"><a href="01-招投中标/项目全生命周期-招投中标模型-加工规则.sql">招投中标 · 加工规则 SQL</a></div>
    <div class="file-card"><a href="01-招投中标/项目全生命周期-招投中标模型-ER与血缘.html">招投中标 · ER 与血缘</a></div>
    <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-加工规则.sql">项目调度 · 加工规则 SQL</a></div>
    <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-物理模型设计.md">项目调度 · 物理模型设计</a></div>
    <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-ER与血缘.html">项目调度 · ER 与血缘</a></div>
    <div class="file-card"><a href="04-参考-投贷联动/投贷联动数据集-ER与血缘图谱.html">参考 · 投贷联动 ER 血缘（赋码宽表复用）</a></div>
"""
    if "加工规则 SQL" not in text:
        text = text.replace("  </div>\n</section>\n</main>", extra + "  </div>\n</section>\n</main>")
    p.write_text(text, encoding="utf-8")


def main() -> None:
    _move_fuma_local()
    n = copy_all()
    patch_summary_html()
    c = fix_all_links()
    print(f"Copied {n} files into package subdirs.")
    print(f"Updated links in {c} files.")
    for k, d in DIRS.items():
        cnt = sum(1 for _ in d.rglob("*") if _.is_file()) if d.is_dir() else 0
        print(f"  {d.name}: {cnt} files")


if __name__ == "__main__":
    main()
