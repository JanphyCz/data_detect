#!/usr/bin/env python
"""Import lifecycle structured parse+review results into Proj_Theme ODS tables."""
from __future__ import annotations

import argparse
import getpass
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

SQL_DIR = PKG_DIR / "sql"
DEFAULT_REPORT = PKG_DIR / "artifacts" / "ods_import_report.json"

TARGET_HOST = "10.8.173.4"
TARGET_PORT = 11001
TARGET_DB = "Proj_Theme"
MAPPING_TABLE = "ods.ods_xmqsmzq_file_proj_mapping"

MVP_DATE = "2026-06-04"
MVP_KEYWORDS = ("测试01", "测试-01")

COMMON_META_COLS = [
    ("file_id", "解析文件ID"),
    ("batch_id", "解析批次ID"),
    ("file_name", "解析文件名"),
    ("template_name", "模板名称"),
    ("latest_parse_time", "最近解析时间"),
    ("latest_review_time", "最近复核时间"),
]

MAP_COLS = [
    ("map_project_code", "映射-项目编码"),
    ("map_item_code", "映射-审批事项编码"),
    ("map_item_name", "映射-审批事项名称"),
    ("map_file_path", "映射-附件存储路径"),
    ("map_attachment_name", "映射-附件名称"),
    ("map_file_type", "映射-附件类型"),
    ("map_approval_attachment_id", "映射-附件主键ID"),
    ("map_approval_number", "映射-批复文号"),
    ("map_exchange_time", "映射-数据交换时间"),
]

@dataclass
class TemplateSpec:
    template_code: str
    category_label: str
    table_suffix: str
    field_codes: list[str]

    @property
    def table_name(self) -> str:
        return f"ods.ods_xmqsmzq_{self.table_suffix}"


TEMPLATE_REGISTRY: list[TemplateSpec] = [
    TemplateSpec("project_filing_notice", "01_项目备案通知书", "xmbatzs", []),
    TemplateSpec("feasibility_study_approval", "02_可行性研究报告", "kxxyjbg", []),
    TemplateSpec("preliminary_design_approval", "03_初步设计批复", "cbsjpf", []),
    TemplateSpec("land_preapproval_location", "04_用地预审与选址意见书", "ydysyxzyjs", []),
    TemplateSpec("land_use_planning_permit", "05_用地规划许可证", "ydghxkz", []),
    TemplateSpec("construction_planning_permit", "06_建设工程规划许可证", "jsgcghxkz", []),
    TemplateSpec("construction_drawing_approval", "07_施工图设计审批", "sgtsjsp", []),
    TemplateSpec("fire_design_review", "08_建设工程消防设计审查", "jsgcxfsjsc", []),
    TemplateSpec("civil_defense_review", "09_人防审核", "rfsh", []),
    TemplateSpec("energy_saving_review", "10_节能审查", "jnsc", []),
    TemplateSpec("construction_permit", "11_建筑工程施工许可证", "jzgcsgxkz", []),
    TemplateSpec("completion_acceptance_filing", "12_竣工验收备案表", "jgysbab", []),
    TemplateSpec("project_initiation_approval", "13_立项批复", "lxpf", []),
]

REGISTRY_BY_CODE = {t.template_code: t for t in TEMPLATE_REGISTRY}


def _schema_field_codes(schema: dict) -> list[str]:
    codes: list[str] = []
    for group in ("common", "specific"):
        for code in (schema.get(group) or {}).keys():
            if code not in codes:
                codes.append(code)
    return codes


def load_template_specs() -> None:
    from app.doc_lifecycle_template_presets import build_lifecycle_template

    for spec in TEMPLATE_REGISTRY:
        tpl = build_lifecycle_template(spec.template_code)
        spec.field_codes = _schema_field_codes(tpl.get("field_schema") or {})


def sql_literal(text: str) -> str:
    return text.replace("'", "''")


def render_table_ddl(spec: TemplateSpec) -> str:
    lines = [
        f"/*  {spec.category_label} · {spec.template_code}  */",
        f"CREATE TABLE IF NOT EXISTS {spec.table_name} (",
    ]
    col_defs = [
        "    file_id VARCHAR(32) NOT NULL",
        "    batch_id VARCHAR(32)",
        "    file_name VARCHAR(500)",
        "    template_name VARCHAR(200)",
        "    latest_parse_time TIMESTAMP",
        "    latest_review_time TIMESTAMP",
        "    map_project_code VARCHAR(100)",
        "    map_item_code VARCHAR(100)",
        "    map_item_name VARCHAR(500)",
        "    map_file_path TEXT",
        "    map_attachment_name VARCHAR(1000)",
        "    map_file_type VARCHAR(10)",
        "    map_approval_attachment_id VARCHAR(64)",
        "    map_approval_number VARCHAR(500)",
        "    map_exchange_time TIMESTAMP",
    ]
    for code in spec.field_codes:
        col_defs.append(f"    {code} TEXT")
    col_defs.append("    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP")
    col_defs.append("    PRIMARY KEY (file_id)")
    lines.append(",\n".join(col_defs))
    lines.append(");")
    lines.append(f"COMMENT ON TABLE {spec.table_name} IS '{sql_literal(spec.category_label)}结构化解析复核结果贴源表';")
    for col, cn in COMMON_META_COLS + MAP_COLS:
        lines.append(f"COMMENT ON COLUMN {spec.table_name}.{col} IS '{sql_literal(cn)}';")
    for code in spec.field_codes:
        lines.append(f"COMMENT ON COLUMN {spec.table_name}.{code} IS '{sql_literal(code)}';")
    lines.append(f"COMMENT ON COLUMN {spec.table_name}.etl_time IS '贴源加载时间';")
    lines.append(
        f"CREATE INDEX IF NOT EXISTS idx_{spec.table_suffix}_map_proj "
        f"ON {spec.table_name} (map_project_code);"
    )
    return "\n".join(lines)


def render_all_ddl_sql() -> str:
    load_template_specs()
    parts = [
        "/*",
        "   =============================================================================",
        "   项目全生命周期 13 类 · 结构化解析复核结果 ODS 贴源表",
        "   不含 CREATE SCHEMA（ods schema 需预先存在）",
        "   =============================================================================",
        " */",
        "",
    ]
    for spec in TEMPLATE_REGISTRY:
        parts.append(render_table_ddl(spec))
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def write_ddl_sql_file() -> Path:
    path = SQL_DIR / "ods_xmqsmzq_structured_template_tables.sql"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_all_ddl_sql(), encoding="utf-8")
    return path


def normalize_filename(name: str | None) -> str:
    if not name:
        return ""
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    text = re.sub(r"\s+", " ", text)
    for ext in (".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx"):
        if text.endswith(ext):
            text = text[: -len(ext)]
            break
    return text.strip()


def is_mvp_task(name: str | None) -> bool:
    return bool(name and any(k in name for k in MVP_KEYWORDS))


def is_mvp_day(dt: datetime | date | None) -> bool:
    if not dt:
        return False
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d") == MVP_DATE
    return dt.isoformat() == MVP_DATE


def display_value(row) -> str:
    if row.is_corrected and row.corrected_value and str(row.corrected_value).strip():
        return str(row.corrected_value).strip()
    return str(row.extracted_value or "").strip()


@dataclass
class ImportFilters:
    mvp_only: bool = False
    include_unreviewed: bool = False
    template_code: str | None = None


@dataclass
class TemplateRunResult:
    template_code: str
    category_label: str
    table_name: str
    source_rows: int = 0
    mapping_rows: int = 0
    matched: int = 0
    skipped_unmatched: int = 0
    skipped_duplicate: int = 0
    errors: list[str] = field(default_factory=list)
    match_warnings: list[str] = field(default_factory=list)
    skipped_samples: list[dict] = field(default_factory=list)
    duration_sec: float = 0.0


def fetch_pivoted_results(filters: ImportFilters) -> dict[str, list[dict[str, Any]]]:
    from app.main import app
    from app.models import (
        DocAiReviewBatch,
        DocParseBatch,
        DocParseFile,
        DocStructuredFieldResult,
        DocTemplate,
    )

    specs = TEMPLATE_REGISTRY
    if filters.template_code:
        specs = [REGISTRY_BY_CODE[filters.template_code]]

    allowed_batch_ids: set[str] | None = None
    if filters.mvp_only:
        with app.app_context():
            parse_batches = DocParseBatch.query.all()
            review_batches = DocAiReviewBatch.query.all()
        mvp_ids = {
            b.batch_id
            for b in parse_batches
            if is_mvp_day(b.create_time) and is_mvp_task(b.batch_name)
        }
        mvp_ids |= {
            b.review_batch_id
            for b in review_batches
            if is_mvp_day(b.create_time) and is_mvp_task(b.review_name)
        }
        allowed_batch_ids = mvp_ids

    out: dict[str, list[dict[str, Any]]] = {s.template_code: [] for s in specs}

    with app.app_context():
        templates = {
            t.template_code: t
            for t in DocTemplate.query.filter(
                DocTemplate.template_code.in_([s.template_code for s in specs])
            ).all()
        }

        for spec in specs:
            tpl = templates.get(spec.template_code)
            if not tpl:
                continue

            q = DocStructuredFieldResult.query.filter(
                DocStructuredFieldResult.template_id == tpl.template_id
            )
            if not filters.include_unreviewed:
                q = q.filter(DocStructuredFieldResult.review_batch_id.isnot(None))

            rows = q.all()
            if allowed_batch_ids is not None:
                rows = [
                    r for r in rows
                    if r.batch_id in allowed_batch_ids or (r.review_batch_id in allowed_batch_ids)
                ]

            if not rows:
                continue

            file_ids = {r.file_id for r in rows}
            files = {
                f.file_id: f
                for f in DocParseFile.query.filter(DocParseFile.file_id.in_(file_ids)).all()
            }

            by_file: dict[str, dict[str, Any]] = {}
            for r in rows:
                bucket = by_file.setdefault(r.file_id, {
                    "file_id": r.file_id,
                    "batch_id": r.batch_id,
                    "file_name": r.file_name or "",
                    "template_name": tpl.template_name or tpl.category or spec.category_label,
                    "latest_parse_time": r.latest_parse_time,
                    "latest_review_time": r.latest_review_time,
                    "original_name": "",
                    "_fields": {},
                })
                if r.latest_parse_time and (
                    not bucket["latest_parse_time"] or r.latest_parse_time > bucket["latest_parse_time"]
                ):
                    bucket["latest_parse_time"] = r.latest_parse_time
                if r.latest_review_time and (
                    not bucket["latest_review_time"] or r.latest_review_time > bucket["latest_review_time"]
                ):
                    bucket["latest_review_time"] = r.latest_review_time
                bucket["_fields"][r.field_code] = display_value(r)

            for fid, bucket in by_file.items():
                pf = files.get(fid)
                bucket["original_name"] = (pf.original_name if pf else bucket["file_name"]) or ""
                fields = bucket.pop("_fields")
                for code in spec.field_codes:
                    bucket[code] = fields.get(code) or None
                out[spec.template_code].append(bucket)

    return out


def match_mapping_row(
    parsed_row: dict[str, Any],
    mapping_rows: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    orig = normalize_filename(parsed_row.get("original_name") or parsed_row.get("file_name"))
    if not orig:
        return None, None

    exact = [
        m for m in mapping_rows
        if normalize_filename(m.get("attachment_name")) == orig
    ]
    if len(exact) == 1:
        return exact[0], None
    if len(exact) > 1:
        best = max(exact, key=lambda m: m.get("exchange_time") or datetime.min)
        return best, f"多条精确匹配，取最新 exchange_time: {parsed_row.get('file_id')}"

    contains: list[dict[str, Any]] = []
    for m in mapping_rows:
        att = normalize_filename(m.get("attachment_name"))
        if not att:
            continue
        if att in orig or orig in att:
            contains.append(m)
    if contains:
        best = max(contains, key=lambda m: m.get("exchange_time") or datetime.min)
        warn = None
        if len(contains) > 1:
            warn = f"多条模糊匹配，取最新 exchange_time: {parsed_row.get('file_id')}"
        return best, warn

    return None, None


def build_insert_row(parsed_row: dict[str, Any], mapping_row: dict[str, Any], spec: TemplateSpec) -> dict[str, Any]:
    row = {
        "file_id": parsed_row["file_id"],
        "batch_id": parsed_row.get("batch_id"),
        "file_name": parsed_row.get("file_name"),
        "template_name": parsed_row.get("template_name"),
        "latest_parse_time": parsed_row.get("latest_parse_time"),
        "latest_review_time": parsed_row.get("latest_review_time"),
        "map_project_code": mapping_row.get("project_code"),
        "map_item_code": mapping_row.get("item_code"),
        "map_item_name": mapping_row.get("item_name"),
        "map_file_path": mapping_row.get("file_path"),
        "map_attachment_name": mapping_row.get("attachment_name"),
        "map_file_type": mapping_row.get("file_type"),
        "map_approval_attachment_id": mapping_row.get("approval_attachment_id"),
        "map_approval_number": mapping_row.get("approval_number"),
        "map_exchange_time": mapping_row.get("exchange_time"),
    }
    for code in spec.field_codes:
        row[code] = parsed_row.get(code)
    return row


def get_insert_columns(spec: TemplateSpec) -> list[str]:
    cols = [c for c, _ in COMMON_META_COLS]
    cols.extend(c for c, _ in MAP_COLS)
    cols.extend(spec.field_codes)
    return cols


@dataclass
class SchemaCheckResult:
    template_code: str
    category_label: str
    table_name: str
    ok: bool
    table_missing: bool = False
    insert_columns: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)
    target_only_columns: list[str] = field(default_factory=list)


def split_qualified_table(qualified: str) -> tuple[str, str]:
    if "." in qualified:
        schema, table = qualified.split(".", 1)
        return schema, table
    return "public", qualified


def fetch_table_columns(conn, qualified_table: str) -> set[str] | None:
    schema, table = split_qualified_table(qualified_table)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (schema, table),
        )
        rows = cur.fetchall()
    if not rows:
        return None
    return {str(r[0]) for r in rows}


def compare_insert_schema(conn, specs: list[TemplateSpec]) -> list[SchemaCheckResult]:
    """对比 INSERT 列与目标表现有列，防止结构不一致导致写入失败。"""
    results: list[SchemaCheckResult] = []
    for spec in specs:
        insert_cols = get_insert_columns(spec)
        target_cols = fetch_table_columns(conn, spec.table_name)
        if target_cols is None:
            results.append(SchemaCheckResult(
                template_code=spec.template_code,
                category_label=spec.category_label,
                table_name=spec.table_name,
                ok=False,
                table_missing=True,
                insert_columns=insert_cols,
                missing_columns=list(insert_cols),
            ))
            continue

        insert_set = set(insert_cols)
        missing = [c for c in insert_cols if c not in target_cols]
        target_only = sorted(target_cols - insert_set - {"etl_time"})
        results.append(SchemaCheckResult(
            template_code=spec.template_code,
            category_label=spec.category_label,
            table_name=spec.table_name,
            ok=not missing,
            insert_columns=insert_cols,
            missing_columns=missing,
            target_only_columns=target_only,
        ))
    return results


def print_schema_check_report(checks: list[SchemaCheckResult]) -> bool:
    """打印结构对比明细，返回是否全部通过。"""
    print("\n" + "=" * 88)
    print("目标表结构 vs INSERT 列结构对比")
    print("=" * 88)
    all_ok = True
    for chk in checks:
        short_table = chk.table_name.split(".")[-1]
        if chk.ok:
            print(
                f"[OK] {chk.category_label} ({short_table}) — "
                f"INSERT 所需 {len(chk.insert_columns)} 列均存在"
            )
            continue
        all_ok = False
        if chk.table_missing:
            print(f"[FAIL] {chk.category_label} ({short_table}) — 目标表不存在")
        else:
            print(
                f"[FAIL] {chk.category_label} ({short_table}) — "
                f"缺少 {len(chk.missing_columns)} 列"
            )
        for col in chk.missing_columns:
            print(f"       - 缺少列: {col}")
        if chk.target_only_columns:
            extra = ", ".join(chk.target_only_columns[:8])
            suffix = " ..." if len(chk.target_only_columns) > 8 else ""
            print(f"       * 目标表额外列（不影响 INSERT）: {extra}{suffix}")

    print("-" * 88)
    if all_ok:
        print("结构对比通过，可继续导入。")
    else:
        print("结构对比未通过，已中止后续清表/导入。")
        print("建议: 选择「首次建表」执行 DDL，或联系 DBA 手工补齐缺失列。")
    return all_ok


def fetch_mapping_rows(conn, template_code: str) -> list[dict[str, Any]]:
    import psycopg2.extras

    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            f"""
            SELECT project_code, item_code, item_name, file_path, attachment_name,
                   file_type, approval_attachment_id, approval_number, exchange_time
            FROM {MAPPING_TABLE}
            WHERE template_code = %s
            """,
            (template_code,),
        )
        return [dict(r) for r in cur.fetchall()]


def run_ddl(conn, specs: list[TemplateSpec]) -> None:
    ddl_parts = [render_table_ddl(s) for s in specs]
    with conn.cursor() as cur:
        for part in ddl_parts:
            for stmt in part.split(";"):
                stmt = stmt.strip()
                if stmt:
                    cur.execute(stmt + ";")
    conn.commit()


def truncate_tables(conn, specs: list[TemplateSpec]) -> None:
    names = ", ".join(s.table_name for s in specs)
    with conn.cursor() as cur:
        cur.execute(f"TRUNCATE TABLE {names}")
    conn.commit()


def insert_rows(conn, spec: TemplateSpec, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    import psycopg2.extras

    cols = get_insert_columns(spec)
    col_sql = ", ".join(cols)
    sql = f"INSERT INTO {spec.table_name} ({col_sql}) VALUES %s"
    values = [[row.get(c) for c in cols] for row in rows]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values, page_size=200)
    conn.commit()
    return len(rows)


def connect_target(user: str, password: str):
    import psycopg2

    return psycopg2.connect(
        host=TARGET_HOST,
        port=TARGET_PORT,
        dbname=TARGET_DB,
        user=user,
        password=password,
    )


def prompt_yes_no(message: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        ans = input(f"{message} ({hint}): ").strip().lower()
        if not ans:
            return default
        if ans in ("y", "yes", "是"):
            return True
        if ans in ("n", "no", "否"):
            return False
        print("请输入 y 或 n")


def get_target_credentials() -> tuple[str, str]:
    user = input("请输入目标库用户名: ").strip()
    while not user:
        user = input("用户名不能为空，请重新输入: ").strip()
    password = getpass.getpass("请输入目标库密码: ")
    return user, password


def process_template(
    conn,
    spec: TemplateSpec,
    parsed_rows: list[dict[str, Any]],
    *,
    dry_run: bool,
) -> TemplateRunResult:
    import time

    started = time.perf_counter()
    result = TemplateRunResult(
        template_code=spec.template_code,
        category_label=spec.category_label,
        table_name=spec.table_name,
        source_rows=len(parsed_rows),
    )

    if dry_run:
        mapping_rows = []
    else:
        try:
            mapping_rows = fetch_mapping_rows(conn, spec.template_code)
        except Exception as exc:
            result.errors.append(f"读取映射表失败: {exc}")
            result.duration_sec = time.perf_counter() - started
            return result

    result.mapping_rows = len(mapping_rows)
    to_insert: list[dict[str, Any]] = []
    seen_file_ids: set[str] = set()

    for parsed in parsed_rows:
        fid = parsed["file_id"]
        if fid in seen_file_ids:
            result.skipped_duplicate += 1
            continue

        mapping, warn = match_mapping_row(parsed, mapping_rows)
        if warn:
            result.match_warnings.append(warn)
        if not mapping:
            result.skipped_unmatched += 1
            if len(result.skipped_samples) < 20:
                result.skipped_samples.append({
                    "file_id": fid,
                    "file_name": parsed.get("original_name") or parsed.get("file_name"),
                })
            continue

        seen_file_ids.add(fid)
        to_insert.append(build_insert_row(parsed, mapping, spec))

    if dry_run:
        result.matched = len(parsed_rows)
        result.skipped_unmatched = 0
        result.duration_sec = time.perf_counter() - started
        return result

    try:
        result.matched = insert_rows(conn, spec, to_insert)
    except Exception as exc:
        result.errors.append(f"写入失败: {exc}")
        conn.rollback()

    result.duration_sec = time.perf_counter() - started
    return result


def print_report(results: list[TemplateRunResult], meta: dict[str, Any]) -> None:
    print("\n" + "=" * 88)
    print("ODS 导入执行明细")
    print("=" * 88)
    print(
        f"{'模板':<22} {'ODS表':<28} {'源':>5} {'映射':>8} {'写入':>5} {'跳过':>5}"
    )
    print("-" * 88)
    total_src = total_map = total_ins = total_skip = 0
    for r in results:
        print(
            f"{r.category_label[:20]:<22} {r.table_name.split('.')[-1]:<28} "
            f"{r.source_rows:>5} {r.mapping_rows:>8} {r.matched:>5} {r.skipped_unmatched:>5}"
        )
        total_src += r.source_rows
        total_map = max(total_map, r.mapping_rows)
        total_ins += r.matched
        total_skip += r.skipped_unmatched
        for err in r.errors:
            print(f"  [ERROR] {r.template_code}: {err}")
        for warn in r.match_warnings[:3]:
            print(f"  [WARN] {warn}")

    print("-" * 88)
    print(f"{'合计':<22} {'':<28} {total_src:>5} {'':>8} {total_ins:>5} {total_skip:>5}")
    print(f"DDL 已执行: {meta.get('ddl_run')} | 清表: {meta.get('truncate_run')} | dry-run: {meta.get('dry_run')}")
    if meta.get("schema_check_passed") is not None:
        if meta.get("schema_check_skipped"):
            print("结构对比: 已跳过（首次建表）")
        else:
            print(f"结构对比: {'通过' if meta.get('schema_check_passed') else '未通过'}")
    if meta.get("dry_run"):
        print("说明: dry-run 仅统计源端抽取行数（写入/跳过匹配需连接目标库实跑）")
    if meta.get("report_json"):
        print(f"报告: {meta['report_json']}")


def save_report_json(path: Path, results: list[TemplateRunResult], meta: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": meta,
        "templates": [r.__dict__ for r in results],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导入生命周期结构化解析结果到 Proj_Theme ODS")
    parser.add_argument("--mvp-only", action="store_true", help="仅 MVP 批次（2026-06-04 测试01）")
    parser.add_argument("--include-unreviewed", action="store_true", help="包含未复核记录")
    parser.add_argument("--template", dest="template_code", help="仅处理指定 template_code")
    parser.add_argument("--dry-run", action="store_true", help="仅统计，不写入目标库")
    parser.add_argument("--write-ddl-only", action="store_true", help="仅生成 DDL SQL 文件后退出")
    parser.add_argument("--report-json", default=str(DEFAULT_REPORT), help="JSON 报告路径")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_template_specs()

    ddl_path = write_ddl_sql_file()
    print(f"DDL 文件: {ddl_path}")

    if args.write_ddl_only:
        return 0

    filters = ImportFilters(
        mvp_only=args.mvp_only,
        include_unreviewed=args.include_unreviewed,
        template_code=args.template_code,
    )

    specs = TEMPLATE_REGISTRY
    if filters.template_code:
        if filters.template_code not in REGISTRY_BY_CODE:
            print(f"未知 template_code: {filters.template_code}", file=sys.stderr)
            return 1
        specs = [REGISTRY_BY_CODE[filters.template_code]]

    print("正在从本地产品库抽取结构化结果...")
    pivoted = fetch_pivoted_results(filters)

    meta: dict[str, Any] = {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "dry_run": args.dry_run,
        "ddl_run": False,
        "truncate_run": False,
        "schema_check_passed": None,
        "schema_check_skipped": None,
        "schema_checks": [],
        "target": f"{TARGET_HOST}:{TARGET_PORT}/{TARGET_DB}",
        "filters": {
            "mvp_only": filters.mvp_only,
            "include_unreviewed": filters.include_unreviewed,
            "template_code": filters.template_code,
        },
    }

    conn = None
    results: list[TemplateRunResult] = []

    if not args.dry_run:
        user, password = get_target_credentials()
        try:
            conn = connect_target(user, password)
        except Exception as exc:
            print(f"连接目标库失败: {exc}", file=sys.stderr)
            return 1
        del password

        schema_checks: list[SchemaCheckResult] = []
        schema_ok: bool | None = None

        if prompt_yes_no("是否首次执行需要建表", default=False):
            try:
                run_ddl(conn, specs)
                meta["ddl_run"] = True
                print("建表 DDL 已执行（不含 CREATE SCHEMA），跳过结构差异对比")
                schema_ok = True
                meta["schema_check_skipped"] = True
            except Exception as exc:
                print(f"建表失败: {exc}", file=sys.stderr)
                conn.close()
                return 1
        else:
            meta["schema_check_skipped"] = False
            schema_checks = compare_insert_schema(conn, specs)
            schema_ok = print_schema_check_report(schema_checks)
            meta["schema_checks"] = [c.__dict__ for c in schema_checks]
            meta["schema_check_passed"] = schema_ok
            if not schema_ok:
                conn.close()
                meta["finished_at"] = datetime.now().isoformat(timespec="seconds")
                report_path = Path(args.report_json)
                meta["report_json"] = str(report_path)
                save_report_json(report_path, results, meta)
                return 3

        meta["schema_check_passed"] = schema_ok

        if prompt_yes_no("是否清空目标表已有数据", default=False):
            try:
                truncate_tables(conn, specs)
                meta["truncate_run"] = True
                print("目标表已清空")
            except Exception as exc:
                print(f"清表失败: {exc}", file=sys.stderr)
                conn.close()
                return 1
    else:
        print("dry-run 模式：跳过目标库连接与写入")

    for spec in specs:
        print(f"处理 {spec.category_label} ...")
        results.append(process_template(conn, spec, pivoted.get(spec.template_code, []), dry_run=args.dry_run))

    if conn:
        conn.close()

    meta["finished_at"] = datetime.now().isoformat(timespec="seconds")
    report_path = Path(args.report_json)
    meta["report_json"] = str(report_path)
    save_report_json(report_path, results, meta)
    print_report(results, meta)
    return 0 if all(not r.errors for r in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
