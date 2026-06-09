"""13 类项目全生命周期非结构化文件解析模板预置（Schema v2）。"""

from __future__ import annotations

import copy
import os
from typing import Any

from app.doc_template_presets import (
    DATE_PATTERN,
    DOC_NUMBER_PATTERN,
    _STOP_COMMON,
)

_UPLOADS = os.path.join("uploads", "doc_parse")


def _f(code: str, label: str, *, required: bool = False, ftype: str = "string") -> dict:
    return {"type": ftype, "required": required, "label": label, "_code": code}


def _schema(label: str, common: dict, specific: dict) -> dict:
    c = {k: {kk: vv for kk, vv in v.items() if kk != "_code"} for k, v in common.items()}
    s = {k: {kk: vv for kk, vv in v.items() if kk != "_code"} for k, v in specific.items()}
    return {"label": label, "schema_version": 2, "common": c, "specific": s}


def _anchor(code: str, anchors: list[str], **kw) -> dict:
    return {
        "strategies": [{"type": "anchor", "anchors": anchors, **kw}],
        "post_process": kw.get("post_process") or ["strip", "collapse_ws"],
    }


def _regex(code: str, pattern: str, **kw) -> dict:
    return {
        "strategies": [{"type": "regex", "pattern": pattern, **kw}],
        "post_process": ["strip", "collapse_ws"],
    }


def _date_field(code: str, anchors: str | list[str] | None = None) -> dict:
    strategies = [{"type": "regex", "pattern": DATE_PATTERN, "region": "full"}]
    if anchors:
        a = anchors if isinstance(anchors, list) else [anchors]
        strategies.insert(0, {"type": "near_keyword", "anchors": a[0], "max_len": 60, "region": "full"})
    return {"strategies": strategies, "post_process": ["normalize_date"]}


def _build_rules(schema: dict, match_config: dict, custom: dict | None = None) -> dict:
    fields: dict[str, Any] = {}
    for group in ("common", "specific"):
        for code, meta in (schema.get(group) or {}).items():
            label = meta.get("label") or code
            primary = label.split("/")[0].split("（")[0]
            fields[code] = _anchor(code, [label, primary, f"{primary}：", f"{primary}:"], max_len=500)
    if custom:
        fields.update(custom)
    return {"schema_version": 3, "_match_config": match_config, "fields": fields}


def _tpl(
    *,
    template_code: str,
    template_name: str,
    category: str,
    keywords: list[str],
    match_config: dict,
    schema: dict,
    extraction_rules: dict,
    sample_subpath: str,
    description: str,
    version: int = 1,
) -> dict:
    return {
        "template_code": template_code,
        "template_name": template_name,
        "category": category,
        "label": schema.get("label") or template_name,
        "version": version,
        "keywords": keywords,
        "match_config": copy.deepcopy(match_config),
        "field_schema": copy.deepcopy(schema),
        "extraction_rules": copy.deepcopy(extraction_rules),
        "sample_file_path": os.path.join(_UPLOADS, sample_subpath),
        "description": description,
    }


# --- 01 项目备案通知书 ---
_PROJECT_FILING_COMMON = {
    "doc_title": _f("doc_title", "文件标题", required=True),
    "project_name": _f("project_name", "项目名称", required=True),
    "project_code": _f("project_code", "项目统一代码/项目代码", required=True),
    "project_unit": _f("project_unit", "项目单位名称", required=True),
    "filing_org": _f("filing_org", "备案机关", required=False),
    "filing_date": _f("filing_date", "备案日期", required=True, ftype="date"),
}
_PROJECT_FILING_SPECIFIC = {
    "project_address": _f("project_address", "项目拟建地址"),
    "industry": _f("industry", "所属行业"),
    "project_capital": _f("project_capital", "项目资本金（万元）", ftype="decimal"),
    "construction_period": _f("construction_period", "建设起止年限"),
    "building_area": _f("building_area", "项目建筑面积（平方米）", ftype="decimal"),
    "total_land_area": _f("total_land_area", "项目总用地面积"),
    "new_land_area": _f("new_land_area", "需要新征土地面积"),
    "main_content": _f("main_content", "建设内容及规模/建设内容", ftype="text"),
    "fixed_investment": _f("fixed_investment", "固定资产投资(万元)", ftype="decimal"),
    "working_capital": _f("working_capital", "铺底流动资金(万元)", ftype="decimal"),
    "other_investment": _f("other_investment", "其他(万元)", ftype="decimal"),
    "total_investment": _f("total_investment", "合计(万元)", ftype="decimal"),
    "legal_person_code": _f("legal_person_code", "法人代码"),
    "unit_address": _f("unit_address", "单位地址"),
    "postal_code": _f("postal_code", "邮政编码"),
    "registration_type": _f("registration_type", "企业登记注册类型"),
    "registered_capital": _f("registered_capital", "注册资金(万元)", ftype="decimal"),
    "legal_representative": _f("legal_representative", "法人代表"),
    "contact_phone": _f("contact_phone", "联系电话"),
}
PROJECT_FILING_NOTICE_SCHEMA = _schema("项目备案通知书", _PROJECT_FILING_COMMON, _PROJECT_FILING_SPECIFIC)
PROJECT_FILING_NOTICE_MATCH = {
    "positive": ["项目备案通知书", "投资项目备案", "备案登记信息表", "项目统一代码"],
    "negative": ["施工许可证", "规划许可证", "消防设计审查", "节能审查"],
    "title_patterns": [r"项目备案通知书", r"投资项目备案"],
    "priority": 35,
}
PROJECT_FILING_NOTICE_RULES = _build_rules(
    PROJECT_FILING_NOTICE_SCHEMA,
    PROJECT_FILING_NOTICE_MATCH,
    {
        "doc_title": _regex("doc_title", r"([\u4e00-\u9fff]+项目备案通知书)", region="header"),
        "project_code": _regex("project_code", r"(\d{4}-\d{6}-\d{2}-\d{2}-\d{6})"),
        "filing_date": _date_field("filing_date"),
        "project_unit": _anchor("project_unit", ["项目单位名称", "项目单位"], max_len=200),
    },
)


# --- 02 可行性研究报告批复 ---
_FEASIBILITY_COMMON = {
    "doc_number": _f("doc_number", "发文字号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "印发单位/批复机关", required=True),
    "issue_date": _f("issue_date", "印发日期", required=True, ftype="date"),
    "recipient": _f("recipient", "批复对象/主送单位", required=True),
    "project_name": _f("project_name", "项目名称", required=True),
    "project_code": _f("project_code", "项目代码"),
}
_FEASIBILITY_SPECIFIC = {
    "project_unit": _f("project_unit", "项目单位"),
    "construction_unit": _f("construction_unit", "建设单位"),
    "construction_location": _f("construction_location", "建设地点"),
    "construction_nature": _f("construction_nature", "建设性质"),
    "main_content": _f("main_content", "建设内容及规模", ftype="text"),
    "technical_standard": _f("technical_standard", "主要技术标准"),
    "construction_period": _f("construction_period", "项目计划建设工期/项目周期"),
    "total_investment": _f("total_investment", "项目总投资及资金来源", ftype="text"),
    "bidding_content": _f("bidding_content", "招标内容"),
    "change_notice": _f("change_notice", "需变更提示"),
    "validity_period": _f("validity_period", "批复有效期"),
    "bidding_attachment": _f("bidding_attachment", "附件：招标事项核准意见表"),
}
FEASIBILITY_STUDY_SCHEMA = _schema("可行性研究报告批复", _FEASIBILITY_COMMON, _FEASIBILITY_SPECIFIC)
FEASIBILITY_STUDY_MATCH = {
    "positive": ["可行性研究", "可研报告", "可行性研究报告"],
    "negative": ["初步设计", "施工图设计", "节能审查", "项目备案通知书"],
    "title_patterns": [r"可行性研究.{0,20}批复", r"可研报告"],
    "priority": 32,
}
FEASIBILITY_STUDY_RULES = _build_rules(
    FEASIBILITY_STUDY_SCHEMA,
    FEASIBILITY_STUDY_MATCH,
    {
        "doc_number": _regex("doc_number", DOC_NUMBER_PATTERN, region="header"),
        "issue_date": _date_field("issue_date", "印发"),
    },
)


# --- 03 初步设计批复 ---
_PRELIM_COMMON = {
    "doc_number": _f("doc_number", "发文字号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "印发单位", required=True),
    "issue_date": _f("issue_date", "印发日期", required=True, ftype="date"),
    "recipient": _f("recipient", "批复对象", required=True),
    "project_name": _f("project_name", "项目名称", required=True),
    "project_code": _f("project_code", "项目统一代码/项目代码"),
}
_PRELIM_SPECIFIC = {
    "construction_unit": _f("construction_unit", "建设单位"),
    "construction_location": _f("construction_location", "建设地点/项目建设地点"),
    "main_content": _f("main_content", "建设内容和建设规模/建设内容及规模", ftype="text"),
    "construction_scale": _f("construction_scale", "建设规模"),
    "budget_estimate": _f("budget_estimate", "工程概算/概算", ftype="decimal"),
    "design_content": _f("design_content", "工程设计"),
    "total_investment": _f("total_investment", "总投资及资金来源/概算总投资及资金来源", ftype="text"),
    "construction_period": _f("construction_period", "建设工期"),
    "validity_period": _f("validity_period", "批复有效期"),
}
PRELIMINARY_DESIGN_SCHEMA = _schema("初步设计批复", _PRELIM_COMMON, _PRELIM_SPECIFIC)
PRELIMINARY_DESIGN_MATCH = {
    "positive": ["初步设计", "初设批复", "初步设计的批复"],
    "negative": ["施工图设计", "可行性研究", "项目备案"],
    "title_patterns": [r"初步设计.{0,20}批复"],
    "priority": 33,
}
PRELIMINARY_DESIGN_RULES = _build_rules(
    PRELIMINARY_DESIGN_SCHEMA,
    PRELIMINARY_DESIGN_MATCH,
    {"doc_number": _regex("doc_number", DOC_NUMBER_PATTERN), "issue_date": _date_field("issue_date")},
)


# --- 04 用地预审与选址意见书 ---
_LAND_PRE_COMMON = {
    "doc_number": _f("doc_number", "建议书编号/证书编号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "发证机关", required=True),
    "issue_date": _f("issue_date", "发证日期", required=True, ftype="date"),
    "project_name": _f("project_name", "项目名称", required=True),
    "project_code": _f("project_code", "项目代码", required=True),
}
_LAND_PRE_SPECIFIC = {
    "construction_unit": _f("construction_unit", "建设单位名称", required=True),
    "project_basis": _f("project_basis", "项目建设依据"),
    "proposed_location": _f("proposed_location", "项目拟选位置"),
    "land_area_detail": _f("land_area_detail", "拟用地面积(含各地类明细)", ftype="text"),
    "proposed_scale": _f("proposed_scale", "拟建设规模"),
    "attachments": _f("attachments", "附图及附件名称"),
}
LAND_PREAPPROVAL_SCHEMA = _schema("用地预审与选址意见书", _LAND_PRE_COMMON, _LAND_PRE_SPECIFIC)
LAND_PREAPPROVAL_MATCH = {
    "positive": ["用地预审", "选址意见书", "建设项目用地预审"],
    "negative": ["规划许可证", "施工许可证", "消防设计"],
    "title_patterns": [r"用地预审", r"选址意见书"],
    "priority": 34,
}
LAND_PREAPPROVAL_RULES = _build_rules(
    LAND_PREAPPROVAL_SCHEMA,
    LAND_PREAPPROVAL_MATCH,
    {
        "project_code": _regex("project_code", r"(\d{4}-\d{6}-\d{2}-\d{2}-\d{6,})"),
        "issue_date": _date_field("issue_date"),
    },
)


# --- 05 用地规划许可证 ---
_LAND_USE_COMMON = {
    "license_no": _f("license_no", "许可证号/地字第", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "发证机关", required=True),
    "issue_date": _f("issue_date", "日期/发证日期", required=True, ftype="date"),
    "land_user": _f("land_user", "用地单位", required=True),
    "project_name": _f("project_name", "项目名称", required=True),
}
_LAND_USE_SPECIFIC = {
    "approval_land_org": _f("approval_land_org", "批准用地机关"),
    "approval_land_doc_no": _f("approval_land_doc_no", "批准用地文号"),
    "land_location": _f("land_location", "用地位置"),
    "land_area": _f("land_area", "用地面积"),
    "land_use": _f("land_use", "土地用途"),
    "construction_scale": _f("construction_scale", "建设规模"),
    "land_acquisition_method": _f("land_acquisition_method", "土地取得方式/土地获得方式"),
    "attachments": _f("attachments", "附图及附件名称"),
    "valid_until": _f("valid_until", "有效日期"),
}
LAND_USE_PLANNING_SCHEMA = _schema("用地规划许可证", _LAND_USE_COMMON, _LAND_USE_SPECIFIC)
LAND_USE_PLANNING_MATCH = {
    "positive": ["建设用地规划许可证", "用地规划许可证", "地字第"],
    "negative": ["建设工程规划许可证", "建字第", "施工许可证"],
    "title_patterns": [r"建设用地规划许可证", r"用地规划许可证"],
    "priority": 36,
}
LAND_USE_PLANNING_RULES = _build_rules(
    LAND_USE_PLANNING_SCHEMA,
    LAND_USE_PLANNING_MATCH,
    {
        "license_no": _regex("license_no", r"(\d{12}YG\d+|\d{4}YG\d+)"),
        "issue_date": _date_field("issue_date"),
    },
)


# --- 06 建设工程规划许可证 ---
_CONST_PLAN_COMMON = {
    "license_no": _f("license_no", "许可证号/建字第", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "发证机关", required=True),
    "issue_date": _f("issue_date", "日期", required=True, ftype="date"),
    "construction_unit": _f("construction_unit", "建设单位(个人)", required=True),
    "project_name": _f("project_name", "建设项目名称", required=True),
}
_CONST_PLAN_SPECIFIC = {
    "build_location": _f("build_location", "建设位置"),
    "build_scale": _f("build_scale", "建设规模"),
    "attachments": _f("attachments", "附图及附件名称"),
}
CONSTRUCTION_PLANNING_SCHEMA = _schema("建设工程规划许可证", _CONST_PLAN_COMMON, _CONST_PLAN_SPECIFIC)
CONSTRUCTION_PLANNING_MATCH = {
    "positive": ["建设工程规划许可证", "工程规划许可证", "建字第"],
    "negative": ["建设用地规划许可证", "地字第", "施工许可证"],
    "title_patterns": [r"建设工程规划许可证", r"工程规划许可证"],
    "priority": 37,
}
CONSTRUCTION_PLANNING_RULES = _build_rules(
    CONSTRUCTION_PLANNING_SCHEMA,
    CONSTRUCTION_PLANNING_MATCH,
    {
        "license_no": _regex("license_no", r"(\d{12}GG\d+|\d{4}GG\d+)"),
        "issue_date": _date_field("issue_date"),
    },
)


# --- 07 施工图设计审批 ---
_DRAWING_COMMON = {
    "doc_number": _f("doc_number", "发文字号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "审批机关/印发单位", required=True),
    "issue_date": _f("issue_date", "印发日期", required=True, ftype="date"),
    "recipient": _f("recipient", "批复对象", required=True),
    "project_name": _f("project_name", "项目名称/工程名称", required=True),
}
_DRAWING_SPECIFIC = {
    "construction_location_scale": _f("construction_location_scale", "建设地点和规模/建设标准和规模", ftype="text"),
    "design_standard": _f("design_standard", "设计标准"),
    "construction_budget": _f("construction_budget", "施工图预算/工程造价", ftype="text"),
    "design_org": _f("design_org", "设计单位"),
    "review_org": _f("review_org", "施工图审查单位"),
    "design_qualification": _f("design_qualification", "设计单位资质证号"),
    "attachments": _f("attachments", "附件名称"),
}
CONSTRUCTION_DRAWING_SCHEMA = _schema("施工图设计审批", _DRAWING_COMMON, _DRAWING_SPECIFIC)
CONSTRUCTION_DRAWING_MATCH = {
    "positive": ["施工图设计", "施工图设计文件", "施工图设计文件审批"],
    "negative": ["初步设计批复", "消防设计审查", "规划许可证"],
    "title_patterns": [r"施工图设计.{0,20}批复", r"施工图设计文件"],
    "priority": 31,
}
CONSTRUCTION_DRAWING_RULES = _build_rules(
    CONSTRUCTION_DRAWING_SCHEMA,
    CONSTRUCTION_DRAWING_MATCH,
    {
        "doc_number": _regex("doc_number", DOC_NUMBER_PATTERN),
        "issue_date": _date_field("issue_date"),
    },
)


# --- 08 建设工程消防设计审查 ---
_FIRE_COMMON = {
    "doc_number": _f("doc_number", "文号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "印发机关/审查机关", required=True),
    "issue_date": _f("issue_date", "日期", required=True, ftype="date"),
    "construction_unit": _f("construction_unit", "建设单位", required=True),
    "project_name": _f("project_name", "工程名称", required=True),
}
_FIRE_SPECIFIC = {
    "doc_subtype": _f("doc_subtype", "文书类型(受理凭证/审查意见书)", required=True),
    "building_address": _f("building_address", "建筑地址"),
    "application_date": _f("application_date", "申请日期", ftype="date"),
    "review_conclusion": _f("review_conclusion", "审查结论"),
    "acceptance_doc_no": _f("acceptance_doc_no", "关联受理凭证文号"),
    "building_units": _f("building_units", "单体信息(名称/面积/高度/层数/使用性质)", ftype="text"),
}
FIRE_DESIGN_REVIEW_SCHEMA = _schema("建设工程消防设计审查", _FIRE_COMMON, _FIRE_SPECIFIC)
FIRE_DESIGN_REVIEW_MATCH = {
    "positive": ["消防设计审查", "特殊建设工程消防", "消防设计审查意见书", "消防设计审查申请受理"],
    "negative": ["施工许可证", "规划许可证", "节能审查"],
    "title_patterns": [r"消防设计审查", r"特殊建设工程消防"],
    "priority": 38,
}
FIRE_DESIGN_REVIEW_RULES = _build_rules(
    FIRE_DESIGN_REVIEW_SCHEMA,
    FIRE_DESIGN_REVIEW_MATCH,
    {
        "doc_subtype": _regex("doc_subtype", r"(特殊建设工程消防设计审查(申请受理凭证|意见书))"),
        "issue_date": _date_field("issue_date"),
    },
)


# --- 09 人防审核 ---
_CIVIL_COMMON = {
    "doc_number": _f("doc_number", "审批表编号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "审批机关", required=False),
    "issue_date": _f("issue_date", "审批日期", required=True, ftype="date"),
    "construction_unit": _f("construction_unit", "建设单位", required=True),
    "project_name": _f("project_name", "工程名称", required=True),
}
_CIVIL_SPECIFIC = {
    "doc_subtype": _f("doc_subtype", "文书类型", required=True),
    "construction_address": _f("construction_address", "建设地址"),
    "contact_person": _f("contact_person", "联系人"),
    "contact_phone": _f("contact_phone", "手机号码/联系电话"),
    "evacuation_reason": _f("evacuation_reason", "易地建设原因", ftype="text"),
    "total_floor_area": _f("total_floor_area", "地面总建筑面积"),
    "payable_area": _f("payable_area", "应缴费面积"),
    "receivable_amount": _f("receivable_amount", "应收金额", ftype="decimal"),
    "reduction_amount": _f("reduction_amount", "减免金额", ftype="decimal"),
    "actual_amount": _f("actual_amount", "实收金额", ftype="decimal"),
    "approval_opinion": _f("approval_opinion", "审批意见", ftype="text"),
}
CIVIL_DEFENSE_SCHEMA = _schema("人防审核", _CIVIL_COMMON, _CIVIL_SPECIFIC)
CIVIL_DEFENSE_MATCH = {
    "positive": ["人防", "防空地下室", "易地建设审批", "易地建设"],
    "negative": ["消防设计审查", "施工许可证", "规划许可证"],
    "title_patterns": [r"防空地下室", r"易地建设"],
    "priority": 29,
}
CIVIL_DEFENSE_RULES = _build_rules(
    CIVIL_DEFENSE_SCHEMA,
    CIVIL_DEFENSE_MATCH,
    {
        "doc_number": _regex("doc_number", r"(【\d{4}】\d+\s*号)"),
        "doc_subtype": _anchor("doc_subtype", ["防空地下室易地建设审批表"], max_len=80),
        "issue_date": _date_field("issue_date"),
    },
)


# --- 10 节能审查 ---
_ENERGY_COMMON = {
    "doc_number": _f("doc_number", "发文字号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "审查机关/印发机关", required=True),
    "issue_date": _f("issue_date", "印发日期", required=True, ftype="date"),
    "recipient": _f("recipient", "建设单位/主送单位", required=True),
    "project_name": _f("project_name", "项目名称", required=True),
}
_ENERGY_SPECIFIC = {
    "construction_location": _f("construction_location", "建设地点"),
    "main_content": _f("main_content", "建设内容和规模", ftype="text"),
    "annual_energy_consumption": _f("annual_energy_consumption", "年综合能源消费量(当量值/等价值)", ftype="text"),
    "energy_per_unit": _f("energy_per_unit", "单位产品综合能耗"),
    "review_conclusion": _f("review_conclusion", "审查结论(原则同意等)"),
    "validity_period": _f("validity_period", "审查意见有效期"),
    "annual_electricity": _f("annual_electricity", "年用电量"),
    "annual_gas": _f("annual_gas", "年用煤气量"),
}
ENERGY_SAVING_SCHEMA = _schema("节能审查", _ENERGY_COMMON, _ENERGY_SPECIFIC)
ENERGY_SAVING_MATCH = {
    "positive": ["节能审查", "节能报告", "节能报告的审查"],
    "negative": ["消防设计", "施工许可证", "可行性研究批复"],
    "title_patterns": [r"节能审查", r"节能报告.{0,10}审查"],
    "priority": 30,
}
ENERGY_SAVING_RULES = _build_rules(
    ENERGY_SAVING_SCHEMA,
    ENERGY_SAVING_MATCH,
    {
        "doc_number": _regex("doc_number", DOC_NUMBER_PATTERN),
        "review_conclusion": _regex("review_conclusion", r"(原则同意|予以批复|审查通过)"),
        "issue_date": _date_field("issue_date", "印发"),
    },
)


# --- 11 建筑工程施工许可证 ---
_CONSTRUCTION_PERMIT_COMMON = {
    "license_no": _f("license_no", "许可证编号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "发证机关", required=True),
    "issue_date": _f("issue_date", "发证日期", required=True, ftype="date"),
    "construction_unit": _f("construction_unit", "建设单位", required=True),
    "project_name": _f("project_name", "工程名称", required=True),
}
_CONSTRUCTION_PERMIT_SPECIFIC = {
    "construction_address": _f("construction_address", "建设地址"),
    "construction_scale": _f("construction_scale", "建设规模"),
    "contract_period": _f("contract_period", "合同工期"),
    "contract_price": _f("contract_price", "合同价格", ftype="decimal"),
    "survey_unit": _f("survey_unit", "勘察单位"),
    "design_unit": _f("design_unit", "设计单位"),
    "construction_company": _f("construction_company", "施工单位"),
    "supervision_unit": _f("supervision_unit", "监理单位"),
    "general_contractor": _f("general_contractor", "工程总承包单位"),
    "remarks": _f("remarks", "备注"),
}
CONSTRUCTION_PERMIT_SCHEMA = _schema("建筑工程施工许可证", _CONSTRUCTION_PERMIT_COMMON, _CONSTRUCTION_PERMIT_SPECIFIC)
CONSTRUCTION_PERMIT_MATCH = {
    "positive": ["建筑工程施工许可证", "施工许可证", "施工许可"],
    "negative": ["规划许可证", "消防设计审查", "节能审查", "行政许可决定书"],
    "title_patterns": [r"建筑工程施工许可证", r"施工许可证"],
    "priority": 39,
}
CONSTRUCTION_PERMIT_RULES = _build_rules(
    CONSTRUCTION_PERMIT_SCHEMA,
    CONSTRUCTION_PERMIT_MATCH,
    {
        "license_no": _regex("license_no", r"(建筑工程施工许可证\d+|施工许可证\d+)"),
        "issue_date": _date_field("issue_date"),
    },
)


# --- 12 竣工验收备案表 ---
_COMPLETION_FILING_COMMON = {
    "doc_number": _f("doc_number", "备案编号/证明书编号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "备案机关/出具机关", required=True),
    "issue_date": _f("issue_date", "备案日期/出具日期", required=True, ftype="date"),
    "project_name": _f("project_name", "工程名称", required=True),
}
_COMPLETION_FILING_SPECIFIC = {
    "doc_subtype": _f("doc_subtype", "文书类型(竣工验收备案表/结建义务通知书)", required=True),
    "project_address": _f("project_address", "工程地址"),
    "construction_scale": _f("construction_scale", "建设规模", ftype="text"),
    "floor_count": _f("floor_count", "层数"),
    "structure_type": _f("structure_type", "结构类型"),
    "project_use": _f("project_use", "工程用途"),
    "start_date": _f("start_date", "开工日期", ftype="date"),
    "completion_date": _f("completion_date", "竣工日期", ftype="date"),
    "planning_permit_no": _f("planning_permit_no", "规划许可证号"),
    "construction_permit_no": _f("construction_permit_no", "施工许可证号"),
    "quality_supervision_org": _f("quality_supervision_org", "工程质量监督机构"),
    "construction_unit": _f("construction_unit", "建设单位"),
    "construction_unit_leader": _f("construction_unit_leader", "建设单位项目负责人"),
    "survey_unit": _f("survey_unit", "勘察单位"),
    "design_unit": _f("design_unit", "设计单位"),
    "supervision_unit": _f("supervision_unit", "监理单位"),
    "construction_company": _f("construction_company", "施工单位"),
    "unit_leader": _f("unit_leader", "单位负责人"),
    "building_units_detail": _f("building_units_detail", "备案项目明细单/单体明细", ftype="text"),
    "recipient": _f("recipient", "主送单位/建设单位"),
}
COMPLETION_FILING_SCHEMA = _schema("竣工验收备案表", _COMPLETION_FILING_COMMON, _COMPLETION_FILING_SPECIFIC)
COMPLETION_FILING_MATCH = {
    "positive": ["竣工验收备案", "结建义务", "竣工验收备案电子凭证", "结建义务证明"],
    "negative": ["竣工验收批复", "消防设计审查", "施工许可证", "立项批复"],
    "title_patterns": [r"竣工验收备案", r"结建义务", r"履行人防工程结建义务"],
    "priority": 28,
}
COMPLETION_FILING_RULES = _build_rules(
    COMPLETION_FILING_SCHEMA,
    COMPLETION_FILING_MATCH,
    {
        "doc_number": _regex("doc_number", r"(\d{12,}|瑞市人防履\d{4}（\d+）)"),
        "doc_subtype": _regex("doc_subtype", r"(建设工程竣工验收备案(?:电子凭证|表)|履行人防工程结建义务证明书|结建义务通知书)"),
        "issue_date": _date_field("issue_date", "备案"),
        "project_name": _anchor("project_name", ["工程名称"], max_len=200),
    },
)


# --- 13 立项批复 ---
_INITIATION_COMMON = {
    "doc_number": _f("doc_number", "发文字号/批复文号", required=True),
    "doc_title": _f("doc_title", "文件标题", required=True),
    "issuing_unit": _f("issuing_unit", "批复机关/印发单位", required=True),
    "issue_date": _f("issue_date", "批复日期/印发日期", required=True, ftype="date"),
    "recipient": _f("recipient", "批复对象/主送单位", required=True),
    "project_code": _f("project_code", "项目代码", required=True),
}
_INITIATION_SPECIFIC = {
    "project_name": _f("project_name", "项目名称"),
    "construction_location": _f("construction_location", "建设地址"),
    "construction_nature": _f("construction_nature", "建设性质"),
    "main_content": _f("main_content", "主要建设内容及规模", ftype="text"),
    "fund_sources": _f("fund_sources", "资金来源"),
    "bidding_method": _f("bidding_method", "招标方式"),
    "construction_requirements": _f("construction_requirements", "建设要求", ftype="text"),
    "validity_period": _f("validity_period", "批复有效期"),
    "approval_conclusion": _f("approval_conclusion", "批复结论(同意立项等)"),
}
PROJECT_INITIATION_SCHEMA = _schema("立项批复", _INITIATION_COMMON, _INITIATION_SPECIFIC)
PROJECT_INITIATION_MATCH = {
    "positive": ["立项的批复", "立项批复", "关于对", "项目立项"],
    "negative": ["项目备案通知书", "可行性研究", "初步设计", "竣工验收", "节能审查"],
    "title_patterns": [r"立项.{0,10}批复", r"关于对.+立项"],
    "priority": 22,
}
PROJECT_INITIATION_RULES = _build_rules(
    PROJECT_INITIATION_SCHEMA,
    PROJECT_INITIATION_MATCH,
    {
        "doc_number": _regex("doc_number", DOC_NUMBER_PATTERN, region="header"),
        "doc_title": _regex("doc_title", r"(关于.{2,120}?立项的批复)", region="header"),
        "project_code": _regex("project_code", r"(\d{4}-\d{6}-\d{2}-\d{2}-\d{6})"),
        "issue_date": _date_field("issue_date", "印发"),
        "approval_conclusion": _regex("approval_conclusion", r"(经研究同意|同意立项|现批复如下)"),
        "construction_location": _anchor("construction_location", ["建设地址", "一、建设地址"], max_len=300),
        "main_content": _anchor("main_content", ["主要建设内容及规模", "三、主要建设内容及规模"], max_len=2000),
    },
)


LIFECYCLE_TEMPLATE_BUILDERS = {
    "project_filing_notice": lambda: _tpl(
        template_code="project_filing_notice",
        template_name="项目备案通知书",
        category="项目备案通知书",
        keywords=["项目备案通知书", "投资项目备案", "备案登记信息表"],
        match_config=PROJECT_FILING_NOTICE_MATCH,
        schema=PROJECT_FILING_NOTICE_SCHEMA,
        extraction_rules=PROJECT_FILING_NOTICE_RULES,
        sample_subpath="01_项目备案通知书/江西省企业投资项目备案通知书-电子证照-2017-360122-70-03-016169.pdf",
        description="系统预置：项目备案通知书（Schema v2）",
    ),
    "feasibility_study_approval": lambda: _tpl(
        template_code="feasibility_study_approval",
        template_name="可行性研究报告批复",
        category="可行性研究报告",
        keywords=["可行性研究", "可研报告", "可行性研究报告批复"],
        match_config=FEASIBILITY_STUDY_MATCH,
        schema=FEASIBILITY_STUDY_SCHEMA,
        extraction_rules=FEASIBILITY_STUDY_RULES,
        sample_subpath="02_可行性研究报告/关于抚州温泉景区三翁（戏曲）小镇一期工程可行性研究报告的批复1201708281533109853.jpg",
        description="系统预置：可行性研究报告批复（Schema v2）",
    ),
    "preliminary_design_approval": lambda: _tpl(
        template_code="preliminary_design_approval",
        template_name="初步设计批复",
        category="初步设计批复",
        keywords=["初步设计", "初设批复"],
        match_config=PRELIMINARY_DESIGN_MATCH,
        schema=PRELIMINARY_DESIGN_SCHEMA,
        extraction_rules=PRELIMINARY_DESIGN_RULES,
        sample_subpath="03_初步设计批复/20207审字关于上饶市广信区清水乡美丽集镇清湖路道路提升改造工程初步设计（代可研）的批复202101041528448838.pdf",
        description="系统预置：初步设计批复（Schema v2）",
    ),
    "land_preapproval_location": lambda: _tpl(
        template_code="land_preapproval_location",
        template_name="用地预审与选址意见书",
        category="用地预审与选址意见书",
        keywords=["用地预审", "选址意见书"],
        match_config=LAND_PREAPPROVAL_MATCH,
        schema=LAND_PREAPPROVAL_SCHEMA,
        extraction_rules=LAND_PREAPPROVAL_RULES,
        sample_subpath="04_用地预审与选址意见书/上栗县建筑垃圾处理设施项目-建设项目用地预审与选址意见书.pdf",
        description="系统预置：用地预审与选址意见书（Schema v2）",
    ),
    "land_use_planning_permit": lambda: _tpl(
        template_code="land_use_planning_permit",
        template_name="用地规划许可证",
        category="用地规划许可证",
        keywords=["建设用地规划许可证", "用地规划许可证", "地字第"],
        match_config=LAND_USE_PLANNING_MATCH,
        schema=LAND_USE_PLANNING_SCHEMA,
        extraction_rules=LAND_USE_PLANNING_RULES,
        sample_subpath="05_用地规划许可证/用地规划许可证202401310024.pdf",
        description="系统预置：用地规划许可证（Schema v2）",
    ),
    "construction_planning_permit": lambda: _tpl(
        template_code="construction_planning_permit",
        template_name="建设工程规划许可证",
        category="建设工程规划许可证",
        keywords=["建设工程规划许可证", "建字第"],
        match_config=CONSTRUCTION_PLANNING_MATCH,
        schema=CONSTRUCTION_PLANNING_SCHEMA,
        extraction_rules=CONSTRUCTION_PLANNING_RULES,
        sample_subpath="06_建设工程规划许可证/建设工程规划许可证202405110017.pdf",
        description="系统预置：建设工程规划许可证（Schema v2）",
    ),
    "construction_drawing_approval": lambda: _tpl(
        template_code="construction_drawing_approval",
        template_name="施工图设计审批",
        category="施工图设计审批",
        keywords=["施工图设计", "施工图设计文件审批"],
        match_config=CONSTRUCTION_DRAWING_MATCH,
        schema=CONSTRUCTION_DRAWING_SCHEMA,
        extraction_rules=CONSTRUCTION_DRAWING_RULES,
        sample_subpath="07_施工图设计审批/涉及公路建设项目施工图设计文件审批的批复.pdf",
        description="系统预置：施工图设计审批（Schema v2）",
    ),
    "fire_design_review": lambda: _tpl(
        template_code="fire_design_review",
        template_name="建设工程消防设计审查",
        category="建设工程消防设计审查",
        keywords=["消防设计审查", "特殊建设工程消防"],
        match_config=FIRE_DESIGN_REVIEW_MATCH,
        schema=FIRE_DESIGN_REVIEW_SCHEMA,
        extraction_rules=FIRE_DESIGN_REVIEW_RULES,
        sample_subpath="08_建设工程消防设计审查/特殊建设工程消防设计审查意见书.pdf",
        description="系统预置：建设工程消防设计审查（Schema v2）",
    ),
    "civil_defense_review": lambda: _tpl(
        template_code="civil_defense_review",
        template_name="人防审核",
        category="人防审核",
        keywords=["人防", "防空地下室", "易地建设"],
        match_config=CIVIL_DEFENSE_MATCH,
        schema=CIVIL_DEFENSE_SCHEMA,
        extraction_rules=CIVIL_DEFENSE_RULES,
        sample_subpath="09_人防审核/分宜县防空地下室易地建设审批表.pdf",
        description="系统预置：人防审核（Schema v2）",
    ),
    "energy_saving_review": lambda: _tpl(
        template_code="energy_saving_review",
        template_name="节能审查",
        category="节能审查",
        keywords=["节能审查", "节能报告"],
        match_config=ENERGY_SAVING_MATCH,
        schema=ENERGY_SAVING_SCHEMA,
        extraction_rules=ENERGY_SAVING_RULES,
        sample_subpath="10_节能审查/乐发改环资能字〔2025〕1号乐平市发展改革委关于江西明飞新型环保材料有限公司年处理30万吨非金属废料和碎屑建设项目节能报告的审查意见.pdf",
        description="系统预置：节能审查（Schema v2）",
    ),
    "construction_permit": lambda: _tpl(
        template_code="construction_permit",
        template_name="建筑工程施工许可证",
        category="建筑工程施工许可证",
        keywords=["建筑工程施工许可证", "施工许可证"],
        match_config=CONSTRUCTION_PERMIT_MATCH,
        schema=CONSTRUCTION_PERMIT_SCHEMA,
        extraction_rules=CONSTRUCTION_PERMIT_RULES,
        sample_subpath="11_建筑工程施工许可证/建筑工程施工许可证202504270019.pdf",
        description="系统预置：建筑工程施工许可证（Schema v2）",
    ),
    "completion_acceptance_filing": lambda: _tpl(
        template_code="completion_acceptance_filing",
        template_name="竣工验收备案表",
        category="竣工验收备案表",
        keywords=["竣工验收备案", "结建义务", "竣工验收备案电子凭证"],
        match_config=COMPLETION_FILING_MATCH,
        schema=COMPLETION_FILING_SCHEMA,
        extraction_rules=COMPLETION_FILING_RULES,
        sample_subpath="12_竣工验收备案表/建设工程竣工验收备案表202603160129.pdf",
        description="系统预置：竣工验收备案表（Schema v2）",
    ),
    "project_initiation_approval": lambda: _tpl(
        template_code="project_initiation_approval",
        template_name="立项批复",
        category="立项批复",
        keywords=["立项批复", "立项的批复", "项目立项"],
        match_config=PROJECT_INITIATION_MATCH,
        schema=PROJECT_INITIATION_SCHEMA,
        extraction_rules=PROJECT_INITIATION_RULES,
        sample_subpath="13_立项批复/103关于对乐安县万崇镇池头村新建农村基础设施以工代赈工程立项的批复.pdf",
        description="系统预置：立项批复（Schema v2，全生命周期）",
    ),
}


def build_lifecycle_template(preset_code: str) -> dict:
    builder = LIFECYCLE_TEMPLATE_BUILDERS.get(preset_code)
    if not builder:
        raise KeyError(preset_code)
    return builder()


def all_lifecycle_template_codes() -> list[str]:
    return list(LIFECYCLE_TEMPLATE_BUILDERS.keys())


def build_all_lifecycle_templates() -> list[dict]:
    return [builder() for builder in LIFECYCLE_TEMPLATE_BUILDERS.values()]
