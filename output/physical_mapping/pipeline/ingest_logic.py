import hashlib
import json
from collections import defaultdict
from pathlib import Path

import openpyxl
import yaml

from .models import LogicalEntity, LogicalField, entity_key
from .text_norm import clean, compact_text, norm_text, to_snake_from_cn


def load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def detect_semantic_role(field_code, field_comment, ontology):
    fn = norm_text(field_code)
    fc = clean(field_comment)
    compact = compact_text(f"{field_code} {field_comment}")
    for role, cfg in ontology.get("roles", {}).items():
        for pat in cfg.get("en_patterns", []):
            p = norm_text(pat).replace("_", "")
            if p and (p in fn.replace("_", "") or fn == norm_text(pat)):
                return role, float(cfg.get("weight", 1.0))
        for pat in cfg.get("cn_patterns", []):
            if pat and pat in fc:
                return role, float(cfg.get("weight", 1.0))
            if pat and pat in compact:
                return role, float(cfg.get("weight", 1.0))
    if any(x in fc for x in ["备注", "说明", "创建时间", "更新时间", "创建人"]):
        return "audit", 0.5
    return "general", 1.0


def parse_logic_excel(excel_path: Path, config_dir: Path):
    ontology = load_yaml(config_dir / "field_ontology.yaml")
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb["逻辑模型表结构"] if "逻辑模型表结构" in wb.sheetnames else wb.active
    headers = [clean(c.value) for c in next(ws.iter_rows(min_row=1, max_row=1))]
    col = {h: i for i, h in enumerate(headers)}

    def cell(row, name, alt=None):
        idx = col.get(name)
        if idx is None and alt:
            idx = col.get(alt)
        if idx is None:
            return ""
        return clean(row[idx].value)

    grouped = defaultdict(list)
    for row in ws.iter_rows(min_row=2, values_only=False):
        stage = cell(row, "项目阶段")
        link = cell(row, "环节")
        event = cell(row, "事件")
        table_cn = cell(row, "信息表（中文）", "信息表(中文)")
        field_code = cell(row, "字段名称")
        field_comment = cell(row, "字段中文注释")
        pg_type = cell(row, "字段类型与长度")
        if not table_cn and not field_code:
            continue
        key = entity_key(stage, link, event, table_cn)
        role, weight = detect_semantic_role(field_code, field_comment, ontology)
        eid = hashlib.md5(key.encode("utf-8")).hexdigest()[:12]
        grouped[key].append(
            LogicalField(
                entity_id=eid,
                entity_code="",
                stage=stage,
                link=link,
                event=event,
                table_cn=table_cn,
                field_code=field_code or field_comment,
                field_comment=field_comment,
                pg_type=pg_type,
                semantic_role=role,
                field_weight=weight,
            )
        )
    wb.close()

    entities = []
    code_counter = defaultdict(int)
    for key, fields in grouped.items():
        stage, link, event, table_cn = key.split("|", 3)
        base_code = to_snake_from_cn(table_cn, "entity")
        code_counter[base_code] += 1
        entity_code = base_code if code_counter[base_code] == 1 else f"{link}_{base_code}"[:80]
        eid = fields[0].entity_id
        for f in fields:
            f.entity_code = entity_code
        entities.append(
            LogicalEntity(
                entity_id=eid,
                entity_code=entity_code,
                stage=stage,
                link=link,
                event=event,
                table_cn=table_cn,
                fields=fields,
            )
        )

    summary = {
        "entity_count": len(entities),
        "field_count": sum(len(e.fields) for e in entities),
        "stages": sorted({e.stage for e in entities}),
    }
    return entities, summary


def save_logic_json(entities, summary, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "summary": summary,
        "entities": [
            {
                "entity_id": e.entity_id,
                "entity_code": e.entity_code,
                "stage": e.stage,
                "link": e.link,
                "event": e.event,
                "table_cn": e.table_cn,
                "fields": [
                    {
                        "field_code": f.field_code,
                        "field_comment": f.field_comment,
                        "pg_type": f.pg_type,
                        "semantic_role": f.semantic_role,
                        "field_weight": f.field_weight,
                    }
                    for f in e.fields
                ],
            }
            for e in entities
        ],
    }
    (out_dir / "01_logic_model.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "01_logic_model_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload
