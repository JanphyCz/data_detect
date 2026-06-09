import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import bindparam, create_engine, text

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import Config


BASE_DIR = Path("outputs/project_lifecycle_logic_model")
OUTPUT_FILE = BASE_DIR / "项目全生命周期-物理模型映射.xlsx"


TAG_ALIASES = {
    "project": ["project", "xm", "xmdm", "项目"],
    "project_code": ["project_code", "projectcode", "project_num", "projectno", "xmdm", "xmbh", "项目代码", "项目编号", "项目赋码", "统一项目代码"],
    "project_name": ["project_name", "xmmc", "项目名称"],
    "base_info": ["base", "basic", "info", "jbxx", "基本信息", "基础信息"],
    "approval": ["approval", "approve", "audit", "sp", "审批", "批复", "审核", "办理"],
    "filing": ["filing", "record", "ba", "备案"],
    "permit": ["permit", "license", "licence", "xkz", "许可证", "许可"],
    "proposal": ["proposal", "proposed", "jys", "建议书", "拟建"],
    "feasibility": ["feasibility", "kxx", "可行性", "可研"],
    "preliminary_design": ["preliminary", "design", "cbsj", "初步设计", "设计"],
    "land": ["land", "yd", "td", "用地", "土地"],
    "planning": ["planning", "plan", "gh", "规划"],
    "environment": ["environment", "env", "eia", "hp", "环境", "环评"],
    "energy": ["energy", "jn", "节能"],
    "stability": ["stability", "wending", "稳评", "稳定"],
    "tender": ["tender", "zb", "招标", "招投标", "采购"],
    "bid": ["bid", "tb", "投标"],
    "bid_result": ["winner", "award", "result", "中标", "成交", "结果公示"],
    "notice": ["notice", "announcement", "gg", "公告", "公示"],
    "construction": ["construction", "build", "sg", "建设", "施工"],
    "supervision": ["supervision", "jl", "监理"],
    "contract": ["contract", "ht", "合同"],
    "progress": ["progress", "schedule", "dispatch", "dd", "进度", "调度", "推进"],
    "investment": ["investment", "invest", "amount", "fund", "money", "tz", "资金", "投资", "金额"],
    "loan": ["loan", "bank", "贷款", "银行"],
    "completion": ["completion", "complete", "jg", "竣工", "完工"],
    "acceptance": ["acceptance", "ys", "验收"],
    "unit": ["unit", "company", "enterprise", "lerep", "fr", "单位", "企业", "法人"],
    "credit_code": ["credit", "credit_code", "social_credit", "socialcreditcode", "lerep_certno", "certno", "统一社会信用代码", "社会统一信用代码", "社会信用代码", "信用代码", "证照号码", "证照编号"],
    "legal_person": ["legal", "lerep", "corporation", "法人", "项目法人", "建设单位", "申报单位"],
    "contact": ["contact", "phone", "mobile", "联系人", "联系电话", "手机号"],
    "document": ["document", "file", "cert", "writ", "no", "文书", "证照", "证书", "文号", "编号"],
    "date": ["date", "time", "year", "month", "日期", "时间", "年月"],
    "status": ["status", "state", "zt", "flag", "is_", "是否", "状态", "结果"],
    "start": ["start", "begin", "started", "开工", "开始"],
    "finish": ["finish", "end", "complete", "completion", "竣工", "完工", "结束"],
    "region": ["region", "area", "city", "district", "xzq", "区域", "地区", "行政区"],
    "industry": ["industry", "hy", "行业"],
    "scale": ["scale", "content", "scope", "建设规模", "规模", "内容"],
    "location": ["location", "address", "addr", "地点", "地址", "建设地点"],
    "source_exchange": ["exchange", "push", "message", "交换", "推送", "消息"],
    "statistics": ["stat", "total", "count", "tj", "统计", "汇总", "数量"],
}

CORE_TAGS = {
    "project_code",
    "project_name",
    "approval",
    "filing",
    "permit",
    "tender",
    "bid_result",
    "construction",
    "completion",
    "acceptance",
}

NOISE_TABLE_TOKENS = {
    "bak", "backup", "del", "tmp", "temp", "log", "record", "history", "his",
}


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def norm_text(value):
    text_value = clean(value).lower()
    text_value = text_value.replace("（", "(").replace("）", ")")
    return re.sub(r"\s+", " ", text_value)


def split_en_tokens(value):
    text_value = norm_text(value)
    text_value = re.sub(r"([a-z])([A-Z])", r"\1_\2", text_value)
    parts = re.split(r"[^a-z0-9]+", text_value)
    return {p for p in parts if p}


def extract_tags(*values):
    text_value = " ".join(norm_text(v) for v in values if clean(v))
    compact = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", text_value)
    tags = set()
    for tag, aliases in TAG_ALIASES.items():
        for alias in aliases:
            a = norm_text(alias)
            a_compact = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", a)
            if not a_compact:
                continue
            if a_compact in compact or a in text_value:
                tags.add(tag)
                break
    return tags


def ratio(a, b):
    a = norm_text(a)
    b = norm_text(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def weighted_tag_score(logical_tags, physical_tags):
    if not logical_tags:
        return 0.0
    total = 0.0
    hit = 0.0
    for tag in logical_tags:
        weight = 1.8 if tag in CORE_TAGS else 1.0
        total += weight
        if tag in physical_tags:
            hit += weight
    return hit / total if total else 0.0


def type_compat(logical_type, physical_type):
    lt = norm_text(logical_type)
    pt = norm_text(physical_type)
    if not lt or not pt:
        return 0.45
    char_l = any(x in lt for x in ["char", "text", "string"])
    char_p = any(x in pt for x in ["char", "text", "string", "clob"])
    num_l = any(x in lt for x in ["int", "num", "decimal", "double", "float"])
    num_p = any(x in pt for x in ["int", "num", "decimal", "double", "float", "number"])
    date_l = any(x in lt for x in ["date", "time"])
    date_p = any(x in pt for x in ["date", "time", "timestamp"])
    bool_l = "bool" in lt
    bool_p = "bool" in pt
    if (char_l and char_p) or (num_l and num_p) or (date_l and date_p) or (bool_l and bool_p):
        return 1.0
    if char_l and (num_p or date_p):
        return 0.55
    if num_l and char_p:
        return 0.55
    return 0.35


def is_code_like(field_name):
    fn = norm_text(field_name)
    return (
        fn in {"id", "code", "no", "num", "uuid", "guid"}
        or fn.endswith("_id")
        or fn.endswith("_code")
        or fn.endswith("_no")
        or fn.endswith("_num")
        or fn.endswith("id")
        or fn.endswith("code")
    )


def field_role_boost(field_name, code_info):
    fn = norm_text(field_name)
    subtype = norm_text((code_info or {}).get("result_sub_type")).upper()
    if subtype in {"LOGICAL_PRIMARY_KEY_FIELD", "PHYSICAL_PRIMARY_KEY_FIELD"}:
        return 1.0
    if subtype == "LOGICAL_FOREIGN_KEY_FIELD":
        return 0.92
    if is_code_like(fn):
        return 0.72
    return 0.35


@dataclass
class LogicalField:
    stage: str
    link: str
    event: str
    table_code: str
    table_cn: str
    field_code: str
    field_comment: str
    pg_type: str
    tags: set
    tokens: set


@dataclass
class PhysicalField:
    source_id: str
    source_name: str
    table_id: str
    table_name: str
    table_name_cn: str
    field_id: str
    field_name: str
    field_name_cn: str
    data_type: str
    is_primary_key: bool
    is_nullable: bool
    position: int
    description: str
    tags: set
    tokens: set


def load_logical_model():
    json_candidates = [
        p for p in BASE_DIR.glob("*.json")
        if "逻辑模型数据" in p.name or ("逻辑" in p.name and "摘要" not in p.name)
    ]
    if not json_candidates:
        json_candidates = [p for p in BASE_DIR.glob("*.json") if "摘要" not in p.name]
    json_path = json_candidates[0]
    data = json.loads(json_path.read_text(encoding="utf-8"))
    fields = []
    for row in data["rows"]:
        tags = extract_tags(
            row.get("stage"),
            row.get("link"),
            row.get("event"),
            row.get("table_code"),
            row.get("table_cn"),
            row.get("field_code"),
            row.get("field_comment"),
        )
        tokens = split_en_tokens(row.get("field_code")) | split_en_tokens(row.get("field_comment"))
        fields.append(
            LogicalField(
                stage=clean(row.get("stage")),
                link=clean(row.get("link")),
                event=clean(row.get("event")),
                table_code=clean(row.get("table_code")),
                table_cn=clean(row.get("table_cn")),
                field_code=clean(row.get("field_code")),
                field_comment=clean(row.get("field_comment")),
                pg_type=clean(row.get("pg_type")),
                tags=tags,
                tokens=tokens,
            )
        )
    grouped = defaultdict(list)
    for f in fields:
        grouped[(f.stage, f.link, f.event, f.table_code, f.table_cn)].append(f)
    return fields, grouped


def fetch_rows(conn, sql):
    return [dict(r) for r in conn.execute(text(sql)).mappings().all()]


def load_physical_context():
    engine = create_engine(Config.SQLALCHEMY_DATABASE_URI, pool_pre_ping=True)
    with engine.connect() as conn:
        source_rows = fetch_rows(
            conn,
            """
            select source_id, source_name, database
            from data_sources
            """,
        )
        source_map = {clean(r["source_id"]): r for r in source_rows}
        wide_rows = fetch_rows(
            conn,
            """
            select
                t.source_id,
                t.table_id,
                t.schema_name,
                t.table_name,
                t.table_name_cn,
                t.description as table_description,
                t.row_count,
                t.data_size,
                f.field_id,
                f.field_name,
                f.field_name_cn,
                f.data_type,
                f.is_primary_key,
                f.is_nullable,
                f.position,
                f.description as field_description
            from datasource_tables t
            join datasource_fields f on f.table_id = t.table_id
            where t.schema_name = 'public'
              and t.table_type = 'BASE TABLE'
              and coalesce(t.row_count, 0) > 0
            order by t.table_name, f.position nulls last, f.field_name
            """,
        )
        quality_rows = fetch_rows(
            conn,
            """
            select
                table_id, field_id, table_name, field_name,
                total_count, null_count, unique_count, duplicate_count,
                completeness_rate, uniqueness_rate, validity_rate, sample_data
            from data_quality_results
            """,
        )
        table_level_rows = fetch_rows(
            conn,
            """
            select
                source_id, table_id, table_name, table_name_cn, row_count,
                final_table_type, final_confidence,
                lifecycle_stage_lv1, lifecycle_stage_lv2, lifecycle_stage_full,
                lifecycle_confidence, final_business_tags,
                physical_primary_keys, logical_primary_keys, logical_foreign_key_count,
                analysis_report_json
            from table_level_probe_results
            """,
        )
        code_rows = fetch_rows(
            conn,
            """
            select
                id as probe_result_id, table_name, field_name, data_type, is_nullable,
                probe_result, result_sub_type, enum_count, total_count, distinct_count,
                enum_samples, judgment_details, standard_code_match
            from code_field_probe_results
            """,
        )
    quality_by_field = {}
    for r in quality_rows:
        fid = clean(r.get("field_id"))
        if not fid:
            continue
        prev = quality_by_field.get(fid)
        if prev is None or clean(r.get("total_count")) > clean(prev.get("total_count")):
            quality_by_field[fid] = r

    table_level_by_id = {}
    table_level_by_name = {}
    for r in table_level_rows:
        if clean(r.get("table_id")):
            table_level_by_id[clean(r.get("table_id"))] = r
        table_level_by_name[(clean(r.get("source_id")), norm_text(r.get("table_name")))] = r

    code_by_table_field = {}
    for r in code_rows:
        key = (norm_text(r.get("table_name")), norm_text(r.get("field_name")))
        prev = code_by_table_field.get(key)
        if prev is None or int(r.get("probe_result_id") or 0) > int(prev.get("probe_result_id") or 0):
            code_by_table_field[key] = r

    physical_fields = []
    tables = {}
    fields_by_table = defaultdict(list)
    for r in wide_rows:
        source_id = clean(r.get("source_id"))
        source = source_map.get(source_id, {})
        tid = clean(r.get("table_id"))
        table_level = table_level_by_id.get(tid) or table_level_by_name.get((source_id, norm_text(r.get("table_name"))), {})
        table_tags = extract_tags(
            r.get("table_name"),
            r.get("table_name_cn"),
            r.get("table_description"),
            table_level.get("lifecycle_stage_full"),
            table_level.get("final_business_tags"),
        )
        if tid not in tables:
            tables[tid] = {
                "source_id": source_id,
                "source_name": clean(source.get("source_name")),
                "table_id": tid,
                "schema_name": clean(r.get("schema_name")),
                "table_name": clean(r.get("table_name")),
                "table_name_cn": clean(r.get("table_name_cn")),
                "description": clean(r.get("table_description")),
                "row_count": int(r.get("row_count") or 0),
                "data_size": int(r.get("data_size") or 0),
                "tags": table_tags,
                "table_level": table_level,
            }
        field_tags = table_tags | extract_tags(r.get("field_name"), r.get("field_name_cn"), r.get("field_description"))
        pf = PhysicalField(
            source_id=source_id,
            source_name=clean(source.get("source_name")),
            table_id=tid,
            table_name=clean(r.get("table_name")),
            table_name_cn=clean(r.get("table_name_cn")),
            field_id=clean(r.get("field_id")),
            field_name=clean(r.get("field_name")),
            field_name_cn=clean(r.get("field_name_cn")),
            data_type=clean(r.get("data_type")),
            is_primary_key=bool(r.get("is_primary_key")),
            is_nullable=bool(r.get("is_nullable")),
            position=int(r.get("position") or 0),
            description=clean(r.get("field_description")),
            tags=field_tags,
            tokens=split_en_tokens(r.get("field_name")) | split_en_tokens(r.get("field_name_cn")),
        )
        physical_fields.append(pf)
        fields_by_table[tid].append(pf)
    return engine, tables, fields_by_table, quality_by_field, code_by_table_field


def quick_field_similarity(lf, pf):
    lfn = norm_text(lf.field_code)
    pfn = norm_text(pf.field_name)
    if lfn and pfn and lfn == pfn:
        name = 1.0
    elif lfn and pfn and (lfn.replace("_", "") == pfn.replace("_", "")):
        name = 0.92
    elif lfn and pfn and (lfn in pfn or pfn in lfn):
        name = 0.72
    else:
        name = jaccard(lf.tokens, pf.tokens)
    cn = 0.0
    if lf.field_comment and pf.field_name_cn:
        if lf.field_comment == pf.field_name_cn:
            cn = 1.0
        elif lf.field_comment in pf.field_name_cn or pf.field_name_cn in lf.field_comment:
            cn = 0.82
        else:
            cn = ratio(lf.field_comment, pf.field_name_cn)
    tag = weighted_tag_score(lf.tags, pf.tags)
    return max(name * 0.55 + cn * 0.25 + tag * 0.20, cn * 0.65 + tag * 0.35)


def quality_score(q):
    if not q:
        return 0.45
    comp = float(q.get("completeness_rate") or 0)
    valid = float(q.get("validity_rate") or 0)
    uniq = float(q.get("uniqueness_rate") or 0)
    if comp > 1.0:
        comp /= 100.0
    if valid > 1.0:
        valid /= 100.0
    if uniq > 1.0:
        uniq /= 100.0
    return max(0.0, min(1.0, comp * 0.55 + valid * 0.25 + min(uniq, 1.0) * 0.20))


def detailed_field_score(lf, pf, q, code_info):
    semantic = quick_field_similarity(lf, pf)
    ltags = lf.tags
    ptags = pf.tags
    lf_name = norm_text(lf.field_code)
    pf_name = norm_text(pf.field_name)
    lf_cn = norm_text(lf.field_comment)
    pf_cn = norm_text(pf.field_name_cn)
    hard_conflict = False
    conflict_reasons = []
    logical_credit = "credit" in lf_name or "credit_code" in ltags or "信用代码" in lf_cn or "证照" in lf_cn
    physical_credit = "credit" in pf_name or "certno" in pf_name or "social" in pf_name or "信用代码" in pf_cn or "证照" in pf_cn
    logical_legal = "legal_entity" in lf_name or "legal_person" in ltags or "法人" in lf_cn
    physical_legal = "lerep" in pf_name or "legal" in pf_name or "法人" in pf_cn or "单位" in pf_cn
    logical_month = lf_name.endswith("_month") or "年月" in lf_cn
    physical_flag = pf_name.startswith("is_") or "flag" in pf_name or "是否" in pf_cn or "status" in pf_name
    if logical_credit and not physical_credit:
        hard_conflict = True
        conflict_reasons.append("逻辑字段为信用代码/证照号，候选字段缺少信用代码语义")
    if "project_code" in ptags and "project_code" not in ltags and logical_credit:
        hard_conflict = True
        conflict_reasons.append("候选字段为项目代码，不适合作为统一社会信用代码")
    if "date" in ltags and "status" in ptags and "date" not in ptags:
        hard_conflict = True
        conflict_reasons.append("逻辑字段为日期/年月，候选字段偏状态语义")
    if logical_month and physical_flag:
        hard_conflict = True
        conflict_reasons.append("逻辑字段为年月，候选字段为是否/状态标志")
    if {"start", "finish"} & ltags and not ({"start", "finish", "date"} & ptags):
        if "status" in ptags:
            hard_conflict = True
            conflict_reasons.append("开工/竣工时间字段不应映射为状态字段")
    if logical_legal and not physical_legal and "unit" not in ptags:
        if semantic < 0.72:
            hard_conflict = True
            conflict_reasons.append("逻辑字段为法人/单位，候选字段缺少法人或单位语义")
    type_score = type_compat(lf.pg_type, pf.data_type)
    q_score = quality_score(q)
    role = field_role_boost(pf.field_name, code_info)
    score = semantic * 0.55 + type_score * 0.15 + q_score * 0.15 + role * 0.15
    if hard_conflict:
        score = min(score, 0.34)
    score = max(0.0, min(1.0, score))
    reasons = []
    reasons.extend(conflict_reasons)
    if semantic >= 0.78:
        reasons.append("字段名称/中文注释语义高度接近")
    elif semantic >= 0.55:
        reasons.append("字段语义存在可解释的同义匹配")
    if type_score >= 0.9:
        reasons.append("数据类型兼容")
    if q_score >= 0.8:
        reasons.append("字段质量较好")
    subtype = clean((code_info or {}).get("result_sub_type"))
    if subtype:
        reasons.append(f"代码字段探查类型：{subtype}")
    if not reasons:
        reasons.append("候选字段需结合业务口径复核")
    return score, "；".join(reasons)


def table_score(logical_key, logical_fields, table, physical_fields):
    stage, link, event, table_code, table_cn = logical_key
    logical_tags = extract_tags(stage, link, event, table_code, table_cn, " ".join(f.field_comment for f in logical_fields[:10]))
    table_tags = table["tags"]
    tag_score = weighted_tag_score(logical_tags, table_tags)
    en_score = ratio(table_code, table["table_name"])
    cn_score = ratio(table_cn, table["table_name_cn"])
    contains_bonus = 0.0
    if norm_text(table_cn) and norm_text(table_cn) in norm_text(table["table_name_cn"]):
        contains_bonus = 0.18
    if norm_text(table_code).replace("_", "") in norm_text(table["table_name"]).replace("_", ""):
        contains_bonus = max(contains_bonus, 0.18)
    name_score = min(1.0, max(en_score, cn_score) + contains_bonus)

    if physical_fields:
        sims = []
        for lf in logical_fields:
            best = 0.0
            for pf in physical_fields:
                best = max(best, quick_field_similarity(lf, pf))
            weight = 1.8 if lf.tags & CORE_TAGS or "project" in lf.field_code.lower() else 1.0
            sims.append((best, weight))
        field_cov = sum(s * w for s, w in sims) / sum(w for _, w in sims)
        strong_cov = sum(1 for s, _ in sims if s >= 0.62) / max(1, len(sims))
        field_score = field_cov * 0.75 + strong_cov * 0.25
    else:
        field_score = 0.0

    tl = table.get("table_level") or {}
    lifecycle_tags = extract_tags(tl.get("lifecycle_stage_lv1"), tl.get("lifecycle_stage_lv2"), tl.get("lifecycle_stage_full"))
    lifecycle_score = weighted_tag_score(logical_tags, lifecycle_tags | table_tags)
    row_count = int(table.get("row_count") or 0)
    size_score = min(1.0, math.log10(max(row_count, 1)) / 6.0)
    final_conf = float(tl.get("final_confidence") or 0)
    table_quality = min(1.0, final_conf / 100.0) if final_conf else 0.55
    noise_penalty = 0.0
    name_tokens = split_en_tokens(table["table_name"])
    if name_tokens & NOISE_TABLE_TOKENS:
        noise_penalty = 0.08
    if "statistics" in table_tags and "statistics" not in logical_tags:
        noise_penalty += 0.06
    score = (
        name_score * 0.25
        + field_score * 0.35
        + lifecycle_score * 0.15
        + table_quality * 0.10
        + size_score * 0.05
        + tag_score * 0.10
        - noise_penalty
    )
    score = max(0.0, min(1.0, score))
    reasons = [
        f"表名语义={name_score:.2f}",
        f"字段覆盖={field_score:.2f}",
        f"生命周期/业务标签={lifecycle_score:.2f}",
        f"数据规模={row_count}",
    ]
    if noise_penalty:
        reasons.append("存在备份/日志/统计等降权信号")
    return score, "；".join(reasons), {
        "name_score": name_score,
        "field_score": field_score,
        "lifecycle_score": lifecycle_score,
        "quality_score": table_quality,
        "size_score": size_score,
        "tag_score": tag_score,
    }


def prefilter_table_ids(logical_key, logical_fields, tables, fields_by_table, limit=90):
    stage, link, event, table_code, table_cn = logical_key
    logical_tags = extract_tags(stage, link, event, table_code, table_cn, " ".join(f.field_comment for f in logical_fields[:12]))
    logical_field_tags = set()
    logical_tokens = set()
    for lf in logical_fields:
        logical_field_tags |= lf.tags
        logical_tokens |= lf.tokens
    scored = []
    compact_code = norm_text(table_code).replace("_", "")
    compact_cn = norm_text(table_cn)
    for tid, table in tables.items():
        table_name = norm_text(table["table_name"])
        table_cn_name = norm_text(table["table_name_cn"])
        name_score = max(ratio(table_code, table["table_name"]), ratio(table_cn, table["table_name_cn"]))
        if compact_code and compact_code in table_name.replace("_", ""):
            name_score = max(name_score, 0.86)
        if compact_cn and compact_cn in table_cn_name:
            name_score = max(name_score, 0.86)
        tag_score = weighted_tag_score(logical_tags, table["tags"])
        field_tag_hits = 0
        token_hit = 0
        for pf in fields_by_table.get(tid, []):
            if pf.tags & logical_field_tags:
                field_tag_hits += 1
            if pf.tokens & logical_tokens:
                token_hit += 1
        field_signal = min(1.0, field_tag_hits / max(3.0, len(logical_fields) * 0.35))
        token_signal = min(1.0, token_hit / max(3.0, len(logical_fields) * 0.30))
        row_count = int(table.get("row_count") or 0)
        size_score = min(1.0, math.log10(max(row_count, 1)) / 6.0)
        score = name_score * 0.34 + tag_score * 0.24 + field_signal * 0.24 + token_signal * 0.12 + size_score * 0.06
        if score >= 0.12:
            scored.append((score, tid))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [tid for _, tid in scored[:limit]]


def relation_candidates(selected_table_ids, fields_by_table, code_by_table_field):
    items = []
    for tid in selected_table_ids:
        for pf in fields_by_table.get(tid, []):
            code_info = code_by_table_field.get((norm_text(pf.table_name), norm_text(pf.field_name)), {})
            subtype = norm_text(code_info.get("result_sub_type")).upper()
            role = ""
            if pf.is_primary_key or subtype in {"PHYSICAL_PRIMARY_KEY_FIELD", "LOGICAL_PRIMARY_KEY_FIELD"}:
                role = "PK"
            elif subtype == "LOGICAL_FOREIGN_KEY_FIELD":
                role = "FK"
            elif is_code_like(pf.field_name) and ("project" in norm_text(pf.field_name) or "项目" in pf.field_name_cn):
                role = "CODE"
            if role:
                items.append((role, pf, code_info))
    return items


def relation_name_compatible(fk, pk):
    f = norm_text(fk.field_name)
    p = norm_text(pk.field_name)
    if not f or not p:
        return False
    if f == p:
        return True
    if "project" in f and "project" in p:
        return True
    if "项目" in fk.field_name_cn and "项目" in pk.field_name_cn:
        return True
    if f.endswith("_id") and p in {"id", f}:
        base = f[:-3]
        return base and (base in norm_text(pk.table_name) or base in norm_text(pk.table_name_cn))
    if f.endswith("_code") and p.endswith("_code"):
        return True
    return False


def load_distinct_sets(engine, field_ids, per_field=3000):
    result = defaultdict(set)
    if not field_ids:
        return result
    stmt = text(
        """
        with ranked as (
            select field_id, field_value,
                   row_number() over(partition by field_id order by id) as rn
            from datasource_fields_distinct_values
            where field_id in :field_ids
              and field_value is not null
              and field_value <> ''
        )
        select field_id, field_value
        from ranked
        where rn <= :per_field
        """
    ).bindparams(bindparam("field_ids", expanding=True))
    with engine.connect() as conn:
        for row in conn.execute(stmt, {"field_ids": list(field_ids), "per_field": per_field}).mappings():
            result[clean(row["field_id"])].add(clean(row["field_value"]))
    return result


def compute_relationships(engine, selected_table_ids, fields_by_table, code_by_table_field):
    items = relation_candidates(selected_table_ids, fields_by_table, code_by_table_field)
    pk_items = [(role, pf, ci) for role, pf, ci in items if role in {"PK", "CODE"}]
    fk_items = [(role, pf, ci) for role, pf, ci in items if role in {"FK", "CODE"}]
    field_ids = {pf.field_id for _, pf, _ in (pk_items + fk_items) if pf.field_id}
    if len(field_ids) > 260:
        # Prioritize project-code-like fields when the selected universe is large.
        preferred = []
        other = []
        for fid in field_ids:
            found = None
            for _, pf, _ in (pk_items + fk_items):
                if pf.field_id == fid:
                    found = pf
                    break
            label = f"{found.field_name} {found.field_name_cn}" if found else ""
            if "project" in norm_text(label) or "项目" in label:
                preferred.append(fid)
            else:
                other.append(fid)
        field_ids = set((preferred + other)[:260])
    distinct_sets = load_distinct_sets(engine, field_ids)
    metrics = []
    for _, fk, _ in fk_items[:400]:
        fk_set = distinct_sets.get(fk.field_id, set())
        if not fk_set:
            continue
        for _, pk, _ in pk_items[:400]:
            if fk.table_id == pk.table_id:
                continue
            if not relation_name_compatible(fk, pk):
                continue
            pk_set = distinct_sets.get(pk.field_id, set())
            if not pk_set:
                continue
            inter = fk_set & pk_set
            if len(inter) <= 0:
                continue
            union = fk_set | pk_set
            fk_in_pk = len(inter) / len(fk_set)
            pk_in_fk = len(inter) / len(pk_set)
            jac = len(inter) / len(union)
            orphan = 1.0 - fk_in_pk
            density = len(inter) / max(1, min(len(fk_set), len(pk_set)))
            score = 0.55 * fk_in_pk + 0.22 * jac + 0.11 * pk_in_fk + 0.08 * (1 - orphan) + 0.04 * density
            rel_type = "PARTIAL_OVERLAP"
            if fk_in_pk >= 0.999 and len(fk_set) < len(pk_set):
                rel_type = "FK_SUBSET_OF_PK"
            elif fk_in_pk >= 0.999 and pk_in_fk >= 0.999:
                rel_type = "SET_EQUAL"
            elif jac >= 0.9:
                rel_type = "STRONG_OVERLAP"
            metrics.append({
                "source_table_id": fk.table_id,
                "source_table": fk.table_name,
                "source_table_cn": fk.table_name_cn,
                "source_field": fk.field_name,
                "source_field_cn": fk.field_name_cn,
                "target_table_id": pk.table_id,
                "target_table": pk.table_name,
                "target_table_cn": pk.table_name_cn,
                "target_field": pk.field_name,
                "target_field_cn": pk.field_name_cn,
                "fk_distinct_count": len(fk_set),
                "pk_distinct_count": len(pk_set),
                "intersection_count": len(inter),
                "fk_in_pk_ratio": round(fk_in_pk, 6),
                "pk_in_fk_ratio": round(pk_in_fk, 6),
                "jaccard": round(jac, 6),
                "orphan_ratio": round(orphan, 6),
                "relation_type": rel_type,
                "relation_score": round(min(1.0, score), 6),
                "sample_intersections": "、".join(sorted(list(inter))[:8]),
            })
    metrics.sort(key=lambda r: (r["relation_score"], r["intersection_count"]), reverse=True)
    return metrics[:500]


def confidence_level(score):
    if score >= 0.78:
        return "高"
    if score >= 0.58:
        return "中"
    return "低"


def mapping_type(score, pf, lf):
    if score < 0.40:
        return "待补采字段"
    if score >= 0.82 and (norm_text(pf.field_name) == norm_text(lf.field_code) or pf.field_name_cn == lf.field_comment):
        return "直接映射"
    if score >= 0.68:
        return "同义字段映射"
    if score >= 0.52:
        return "需业务确认"
    return "待补采字段"


def build_supplemental_index(fields_by_table):
    index = defaultdict(list)
    for tid, fields in fields_by_table.items():
        best_by_tag = defaultdict(float)
        for pf in fields:
            for tag in pf.tags:
                if tag in CORE_TAGS or tag in {"credit_code", "legal_person", "date", "start", "finish", "unit", "document", "investment"}:
                    best_by_tag[tag] = max(best_by_tag[tag], 1.0)
        for tag, score in best_by_tag.items():
            index[tag].append((score, tid))
    for tag in list(index.keys()):
        index[tag].sort(reverse=True)
        index[tag] = index[tag][:30]
    return index


def supplemental_table_ids_for_field(lf, supplemental_index, limit=8):
    scored = defaultdict(float)
    tags = lf.tags & (CORE_TAGS | {"credit_code", "legal_person", "date", "start", "finish", "unit", "document", "investment"})
    lf_name = norm_text(lf.field_code)
    lf_cn = norm_text(lf.field_comment)
    if "credit" in lf_name or "信用代码" in lf_cn or "证照" in lf_cn:
        tags.add("credit_code")
    if "legal_entity" in lf_name or "法人" in lf_cn:
        tags.add("legal_person")
        tags.add("unit")
    if lf_name.endswith("_month") or "年月" in lf_cn:
        tags.add("date")
    for tag in tags:
        for score, tid in supplemental_index.get(tag, []):
            scored[tid] = max(scored[tid], score)
    ordered = sorted(scored.items(), key=lambda x: x[1], reverse=True)
    return [tid for tid, _ in ordered[:limit]]


def build_outputs():
    logical_fields, logical_tables = load_logical_model()
    engine, tables, fields_by_table, quality_by_field, code_by_table_field = load_physical_context()

    table_candidate_rows = []
    table_top = {}
    for logical_key, lfields in logical_tables.items():
        scored = []
        for tid in prefilter_table_ids(logical_key, lfields, tables, fields_by_table):
            table = tables[tid]
            score, reason, parts = table_score(logical_key, lfields, table, fields_by_table.get(tid, []))
            if score >= 0.18:
                scored.append((score, tid, reason, parts))
        scored.sort(key=lambda x: x[0], reverse=True)
        top3 = scored[:3]
        table_top[logical_key] = top3
        stage, link, event, table_code, table_cn = logical_key
        for rank, (score, tid, reason, parts) in enumerate(top3, 1):
            table = tables[tid]
            tl = table.get("table_level") or {}
            table_candidate_rows.append({
                "项目阶段": stage,
                "环节": link,
                "事件": event,
                "逻辑信息表英文": table_code,
                "逻辑信息表中文": table_cn,
                "候选排名": rank,
                "source_id": table["source_id"],
                "数据源名称": table["source_name"],
                "物理表ID": tid,
                "物理表名": table["table_name"],
                "物理表中文名": table["table_name_cn"],
                "row_count": table["row_count"],
                "字段数": len(fields_by_table.get(tid, [])),
                "表匹配置信度": round(score * 100, 2),
                "置信等级": confidence_level(score),
                "表名语义分": round(parts["name_score"] * 100, 2),
                "字段覆盖分": round(parts["field_score"] * 100, 2),
                "生命周期标签分": round(parts["lifecycle_score"] * 100, 2),
                "探查生命周期": clean(tl.get("lifecycle_stage_full")),
                "探查表类型": clean(tl.get("final_table_type")),
                "推荐理由": reason,
            })

    selected_table_ids = {tid for rows in table_top.values() for _, tid, _, _ in rows}
    relationships = compute_relationships(engine, selected_table_ids, fields_by_table, code_by_table_field)
    relation_lookup = defaultdict(float)
    for r in relationships:
        relation_lookup[r["source_table_id"]] = max(relation_lookup[r["source_table_id"]], r["relation_score"])
        relation_lookup[r["target_table_id"]] = max(relation_lookup[r["target_table_id"]], r["relation_score"])
    supplemental_index = build_supplemental_index(fields_by_table)

    field_mapping_rows = []
    field_candidate_rows = []
    issue_rows = []
    for lf in logical_fields:
        logical_key = (lf.stage, lf.link, lf.event, lf.table_code, lf.table_cn)
        candidates = []
        base_table_ids = []
        for table_rank, (tscore, tid, table_reason, _) in enumerate(table_top.get(logical_key, []), 1):
            base_table_ids.append(tid)
            for pf in fields_by_table.get(tid, []):
                q = quality_by_field.get(pf.field_id, {})
                ci = code_by_table_field.get((norm_text(pf.table_name), norm_text(pf.field_name)), {})
                fscore, freason = detailed_field_score(lf, pf, q, ci)
                combined = 0.68 * fscore + 0.24 * tscore + 0.08 * relation_lookup.get(tid, 0.0)
                candidates.append((combined, fscore, tscore, table_rank, pf, q, ci, freason))
        for tid in supplemental_table_ids_for_field(lf, supplemental_index):
            if tid in base_table_ids:
                continue
            # Supplemental fields are allowed when the entity table lacks a strong field.
            tscore = 0.46
            table_rank = 99
            for pf in fields_by_table.get(tid, []):
                q = quality_by_field.get(pf.field_id, {})
                ci = code_by_table_field.get((norm_text(pf.table_name), norm_text(pf.field_name)), {})
                fscore, freason = detailed_field_score(lf, pf, q, ci)
            if fscore < 0.62:
                continue
                combined = 0.82 * fscore + 0.10 * tscore + 0.08 * relation_lookup.get(tid, 0.0)
                candidates.append((combined, fscore, tscore, table_rank, pf, q, ci, freason + "；来自强语义补充候选表"))
        candidates.sort(key=lambda x: x[0], reverse=True)
        top3 = candidates[:3]
        for rank, (combined, fscore, tscore, table_rank, pf, q, ci, freason) in enumerate(top3, 1):
            field_candidate_rows.append({
                "项目阶段": lf.stage,
                "环节": lf.link,
                "事件": lf.event,
                "逻辑信息表英文": lf.table_code,
                "逻辑信息表中文": lf.table_cn,
                "逻辑字段名称": lf.field_code,
                "逻辑字段中文注释": lf.field_comment,
                "候选排名": rank,
                "候选来源表排名": table_rank,
                "source_id": pf.source_id,
                "数据源名称": pf.source_name,
                "物理表ID": pf.table_id,
                "物理表名": pf.table_name,
                "物理表中文名": pf.table_name_cn,
                "物理字段ID": pf.field_id,
                "物理字段名": pf.field_name,
                "物理字段中文名": pf.field_name_cn,
                "源字段类型": pf.data_type,
                "字段匹配置信度": round(combined * 100, 2),
                "字段语义分": round(fscore * 100, 2),
                "所属表分": round(tscore * 100, 2),
                "完整率": q.get("completeness_rate"),
                "唯一率": q.get("uniqueness_rate"),
                "distinct_count": ci.get("distinct_count"),
                "代码字段类型": ci.get("result_sub_type"),
                "匹配理由": freason,
            })
        if top3:
            combined, fscore, tscore, table_rank, pf, q, ci, freason = top3[0]
            mtype = mapping_type(combined, pf, lf)
            field_mapping_rows.append({
                "项目阶段": lf.stage,
                "环节": lf.link,
                "事件": lf.event,
                "逻辑信息表英文": lf.table_code,
                "逻辑信息表中文": lf.table_cn,
                "逻辑字段名称": lf.field_code,
                "逻辑字段中文注释": lf.field_comment,
                "逻辑字段类型": lf.pg_type,
                "推荐映射类型": mtype,
                "推荐source_id": pf.source_id,
                "推荐数据源名称": pf.source_name,
                "推荐物理表ID": pf.table_id,
                "推荐物理表名": pf.table_name,
                "推荐物理表中文名": pf.table_name_cn,
                "推荐物理字段ID": pf.field_id,
                "推荐物理字段名": pf.field_name,
                "推荐物理字段中文名": pf.field_name_cn,
                "源字段类型": pf.data_type,
                "row_count": tables[pf.table_id]["row_count"],
                "完整率": q.get("completeness_rate"),
                "唯一率": q.get("uniqueness_rate"),
                "null_count": q.get("null_count"),
                "distinct_count": ci.get("distinct_count"),
                "代码字段类型": ci.get("result_sub_type"),
                "综合置信度": round(combined * 100, 2),
                "置信等级": confidence_level(combined),
                "匹配依据说明": freason,
            })
            if combined < 0.58 or mtype in {"需业务确认", "待补采字段"}:
                issue_rows.append({
                    "问题类型": "低置信度字段映射" if combined < 0.58 else mtype,
                    "项目阶段": lf.stage,
                    "环节": lf.link,
                    "逻辑信息表": lf.table_cn,
                    "逻辑字段": lf.field_comment,
                    "推荐物理表": pf.table_name,
                    "推荐物理字段": pf.field_name,
                    "置信度": round(combined * 100, 2),
                    "说明": freason,
                })
        else:
            field_mapping_rows.append({
                "项目阶段": lf.stage,
                "环节": lf.link,
                "事件": lf.event,
                "逻辑信息表英文": lf.table_code,
                "逻辑信息表中文": lf.table_cn,
                "逻辑字段名称": lf.field_code,
                "逻辑字段中文注释": lf.field_comment,
                "逻辑字段类型": lf.pg_type,
                "推荐映射类型": "待补采字段",
                "综合置信度": 0,
                "置信等级": "低",
                "匹配依据说明": "未找到可用候选物理字段",
            })

    sql_rows = [
        {"步骤": "候选表字段宽表", "SQL": "select ... from datasource_tables t join datasource_fields f on f.table_id=t.table_id where t.schema_name='public' and t.table_type='BASE TABLE' and coalesce(t.row_count,0)>0"},
        {"步骤": "表级探查结果", "SQL": "select ... from table_level_probe_results"},
        {"步骤": "字段质量结果", "SQL": "select ... from data_quality_results"},
        {"步骤": "代码字段探查", "SQL": "select ... from code_field_probe_results"},
        {"步骤": "字段distinct值域", "SQL": "with ranked as (...) select field_id, field_value from datasource_fields_distinct_values where rn <= 3000"},
    ]
    return {
        "field_mapping": field_mapping_rows,
        "table_candidates": table_candidate_rows,
        "field_candidates": field_candidate_rows,
        "relationships": relationships,
        "issues": issue_rows,
        "sql_rows": sql_rows,
        "summary": {
            "logical_fields": len(logical_fields),
            "logical_tables": len(logical_tables),
            "candidate_tables": len(tables),
            "selected_tables": len(selected_table_ids),
            "relationships": len(relationships),
            "issues": len(issue_rows),
        },
    }


def write_sheet(wb, title, rows):
    ws = wb.create_sheet(title)
    if not rows:
        ws.append(["无数据"])
        return
    headers = list(rows[0].keys())
    ws.append(headers)
    thin = Side(style="thin", color="D9E2F3")
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for r in rows:
        ws.append([r.get(h, "") for h in headers])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for i, h in enumerate(headers, 1):
        width = min(46, max(12, len(str(h)) + 4))
        if any(k in str(h) for k in ["说明", "理由", "SQL", "样例", "推荐"]):
            width = 42
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def write_excel(outputs):
    wb = Workbook()
    default = wb.active
    wb.remove(default)
    write_sheet(wb, "物理模型字段映射", outputs["field_mapping"])
    write_sheet(wb, "逻辑表候选物理表Top3", outputs["table_candidates"])
    write_sheet(wb, "字段候选Top3", outputs["field_candidates"])
    write_sheet(wb, "现场关系分析", outputs["relationships"])
    write_sheet(wb, "低置信度与待确认项", outputs["issues"])
    write_sheet(wb, "执行SQL清单", outputs["sql_rows"])
    wb.save(OUTPUT_FILE)


def main():
    outputs = build_outputs()
    write_excel(outputs)
    summary_path = BASE_DIR / "项目全生命周期-物理模型映射摘要.json"
    summary_path.write_text(json.dumps(outputs["summary"], ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(outputs["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
