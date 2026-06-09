import argparse
import hashlib
import json
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SOURCE_IDS = [
    "DS-20260403-B4160994",
    "DS-20260419-B74C1072",
    "DS-20260413-0C11638D",
]

STAGE_ORDER = [
    "前期谋划",
    "立项审批",
    "建设实施",
    "竣工投产",
    "后评价",
]

STAGE_COLORS = {
    "前期谋划": "2F80ED",
    "立项审批": "9B51E0",
    "建设实施": "27AE60",
    "竣工投产": "F2994A",
    "后评价": "EB5757",
}

TYPE_KEYWORDS = [
    ("金额", "numeric(18,2)"),
    ("投资", "numeric(18,2)"),
    ("资金", "numeric(18,2)"),
    ("费用", "numeric(18,2)"),
    ("价格", "numeric(18,2)"),
    ("比例", "numeric(10,4)"),
    ("率", "numeric(10,4)"),
    ("面积", "numeric(18,4)"),
    ("数量", "numeric(18,4)"),
    ("规模", "text"),
    ("时间", "timestamp"),
    ("日期", "date"),
    ("年月", "varchar(20)"),
    ("代码", "varchar(64)"),
    ("编码", "varchar(64)"),
    ("编号", "varchar(64)"),
    ("证号", "varchar(100)"),
    ("信用代码", "varchar(32)"),
    ("身份证", "varchar(32)"),
    ("电话", "varchar(32)"),
    ("手机", "varchar(32)"),
    ("联系人", "varchar(100)"),
    ("名称", "varchar(300)"),
    ("地址", "varchar(500)"),
    ("地点", "varchar(500)"),
    ("内容", "text"),
    ("意见", "text"),
    ("说明", "text"),
    ("备注", "text"),
    ("附件", "text"),
    ("状态", "varchar(50)"),
    ("类型", "varchar(50)"),
    ("类别", "varchar(50)"),
    ("是否", "boolean"),
]

FIELD_SYNONYMS = {
    "项目代码": ("project_code", "varchar(64)"),
    "项目名称": ("project_name", "varchar(300)"),
    "建设地点": ("construction_location", "varchar(500)"),
    "建设性质": ("construction_nature_code", "varchar(50)"),
    "所属行业": ("industry_code", "varchar(64)"),
    "建设规模": ("construction_scale", "text"),
    "项目法人(或主管部门)": ("project_legal_entity", "varchar(300)"),
    "项目法人社会统一信用代码": ("legal_entity_credit_code", "varchar(32)"),
    "登记注册类型": ("registration_type_code", "varchar(50)"),
    "控股情况": ("holding_status_code", "varchar(50)"),
    "项目单位隶属层级": ("unit_affiliation_level", "varchar(50)"),
    "开工年月": ("planned_start_month", "varchar(20)"),
    "竣工年月": ("planned_finish_month", "varchar(20)"),
    "总投资(万元)": ("total_investment_amount", "numeric(18,2)"),
    "项目资本金(万元)": ("project_capital_amount", "numeric(18,2)"),
    "项目审批、核准或备案机关": ("approval_authority", "varchar(300)"),
    "批复文号": ("approval_doc_no", "varchar(100)"),
    "批复时间": ("approval_date", "date"),
    "招标方式": ("tender_method_code", "varchar(50)"),
    "中标单位": ("bid_winner_name", "varchar(300)"),
    "中标金额": ("bid_amount", "numeric(18,2)"),
    "施工许可证号": ("construction_permit_no", "varchar(100)"),
    "开工日期": ("actual_start_date", "date"),
    "竣工日期": ("actual_finish_date", "date"),
    "验收日期": ("acceptance_date", "date"),
}

CN_TOKEN_MAP = {
    "项目统一代码": "project_code",
    "项目代码": "project_code",
    "项目编号": "project_no",
    "项目名称": "project_name",
    "项目地址": "project_address",
    "项目位置": "project_location",
    "项目拟选位置": "proposed_site_location",
    "项目拟建地址": "proposed_construction_address",
    "项目建设地点": "construction_location",
    "建设地点": "construction_location",
    "建设地址": "construction_address",
    "建设单位名称": "construction_unit_name",
    "建设单位": "construction_unit_name",
    "建设内容及规模": "construction_content_scale",
    "建设内容和建设规模": "construction_content_scale",
    "建设内容": "construction_content",
    "建设规模": "construction_scale",
    "建设工期": "construction_period",
    "建设起止年限": "construction_start_end_year",
    "建设依据": "construction_basis",
    "项目建设依据": "project_construction_basis",
    "项目单位声明内容": "unit_statement_content",
    "项目变更情况内容": "change_content",
    "项目单位": "project_unit_name",
    "项目主管单位": "project_supervisory_unit",
    "项目负责人": "project_manager_name",
    "项目联系人": "project_contact_name",
    "联系人电话": "contact_phone",
    "联系电话": "contact_phone",
    "联系人": "contact_name",
    "手机号": "mobile_phone",
    "手机": "mobile_phone",
    "邮政编码": "postal_code",
    "单位地址": "unit_address",
    "单位基本信息": "unit_base_info",
    "企业基本情况": "enterprise_base_info",
    "企业登记注册类型": "enterprise_registration_type",
    "企业营业执照": "business_license",
    "企业资质类别及等级": "enterprise_qualification_level",
    "企业简历及承担该项工程的优势": "enterprise_profile_advantage",
    "企业类似工程业绩": "enterprise_similar_project_performance",
    "企业在建工程情况表": "enterprise_ongoing_project_info",
    "企业在建的主要工程情况表": "enterprise_major_ongoing_project_info",
    "企业在监监理工程情况表": "enterprise_supervision_ongoing_project_info",
    "法人代码": "legal_person_code",
    "法人代表": "legal_representative",
    "法定代表人": "legal_representative",
    "授权委托书": "authorization_letter",
    "委托代理人": "authorized_agent",
    "注册资金": "registered_capital_amount",
    "注册编号": "registration_no",
    "项目审批": "project_approval",
    "核准": "approval",
    "备案": "filing",
    "类型": "type_code",
    "批复对象": "approval_target",
    "批复内容变更提示": "approval_change_notice",
    "需变更提示": "change_required_notice",
    "批复有效期": "approval_valid_period",
    "批文名称及编号": "approval_doc_name_no",
    "批复文号": "approval_doc_no",
    "发文字号": "doc_no",
    "文号": "doc_no",
    "印发单位": "issuing_unit",
    "印发日期": "issue_date",
    "发证机关": "issuing_authority",
    "发证日期": "issue_date",
    "日期": "business_date",
    "有效日期": "valid_date",
    "建议书编号": "proposal_no",
    "工程概算": "project_estimate_amount",
    "概算": "estimate_amount",
    "工程设计": "engineering_design",
    "总投资及资金来源": "total_investment_fund_source",
    "项目总投资及资金来源": "project_total_investment_fund_source",
    "项目总投资": "project_total_investment_amount",
    "总投资": "total_investment_amount",
    "本项目投资": "project_investment_amount",
    "固定资产投资": "fixed_asset_investment_amount",
    "铺底流动资金": "initial_working_capital_amount",
    "其他": "other_amount",
    "合计": "total_amount",
    "资金来源": "fund_source",
    "金额": "amount",
    "万元": "amount",
    "合同价格": "contract_price",
    "合同工期": "contract_period",
    "工期": "period_days",
    "建筑面积": "building_area",
    "项目建筑面积": "project_building_area",
    "用地面积": "land_area",
    "拟用地面积": "proposed_land_area",
    "需要新征土地面积": "new_land_acquisition_area",
    "项目总用地面积": "project_total_land_area",
    "用地位置": "land_location",
    "用地单位": "land_use_unit",
    "土地用途": "land_purpose",
    "土地取得方式": "land_acquisition_method",
    "批准用地文号": "land_approval_doc_no",
    "批准用地机关": "land_approval_authority",
    "附图及附件名称": "drawing_attachment_name",
    "附件": "attachment",
    "备注": "remark",
    "说明": "description",
    "申请书": "application_form",
    "许可证编号": "permit_no",
    "工程名称": "project_engineering_name",
    "工程项目建设地址": "engineering_construction_address",
    "工程总承包单位": "epc_contractor_name",
    "施工单位": "construction_company_name",
    "勘察单位": "survey_company_name",
    "设计单位": "design_company_name",
    "监理单位": "supervision_company_name",
    "施工组织设计": "construction_organization_design",
    "施工图": "construction_drawing",
    "施工机械设备": "construction_equipment",
    "施工管理人员": "construction_management_staff",
    "安全生产许可证": "safety_production_permit",
    "关键岗位人员": "key_position_staff",
    "技术负责人": "technical_director",
    "建造师姓名": "constructor_name",
    "注册建造师": "registered_constructor",
    "注册监理工程师": "registered_supervision_engineer",
    "总监理工程师": "chief_supervision_engineer",
    "监理工程师": "supervision_engineer",
    "监理大纲": "supervision_plan",
    "监理目标控制承诺书": "supervision_target_commitment",
    "监理人员": "supervision_staff",
    "招标编号": "tender_no",
    "招标人名称": "tenderee_name",
    "招标人": "tenderee_name",
    "招标代理机构": "tender_agency_name",
    "招标机构": "tender_agency_name",
    "招标单位名称": "tender_unit_name",
    "招标工程项目": "tender_project_name",
    "招标内容": "tender_content",
    "招标范围": "tender_scope",
    "招标控制价": "tender_control_price",
    "招标公告": "tender_notice",
    "公告发布时间": "notice_publish_time",
    "获取招标文件时间": "tender_doc_obtain_time",
    "获取资审文件时间": "qualification_doc_obtain_time",
    "获取地址": "obtain_address",
    "获取方式": "obtain_method",
    "资格审查方式": "qualification_review_method",
    "资格审查": "qualification_review",
    "投标资格": "bid_qualification",
    "资格证件": "qualification_certificate",
    "参加本工程投标项目经理基本情况": "bid_project_manager_profile",
    "资格送审": "qualification_submission",
    "投标书": "bid_document",
    "投标单位企业概况": "bidder_enterprise_profile",
    "投标监理单位概况": "supervision_bidder_profile",
    "投标资质": "bidder_qualification",
    "投标保证金": "bid_deposit",
    "投标承诺书": "bid_commitment_letter",
    "投标商务承诺书": "bid_business_commitment",
    "投标人响应性承诺": "bidder_responsive_commitment",
    "联合体协议书": "consortium_agreement",
    "联合体投标协议书": "consortium_bid_agreement",
    "开标时间": "bid_open_time",
    "中标人确定的方法、理由等": "winner_selection_method_reason",
    "中标单位名称": "bid_winner_name",
    "中标单位": "bid_winner_name",
    "中标价": "bid_winning_price",
    "中标排序": "bid_winning_rank",
    "标段划分": "bid_section_division",
    "标段选择要求": "bid_section_selection_requirement",
    "商务标封面": "business_bid_cover",
    "技术标封面": "technical_bid_cover",
    "工料单价": "labor_material_unit_price",
    "工程量清单计价投标报价汇总表": "boq_bid_quotation_summary",
    "工程量清单": "bill_of_quantities",
    "计价投标报价汇总表": "bid_quotation_summary",
    "招标人其他项目": "tenderee_other_project_cost",
    "暂列金额": "provisional_sum",
    "暂估价": "provisional_estimate_price",
    "材料": "material",
    "设备": "equipment",
    "供货商": "supplier",
    "保函": "guarantee_letter",
    "报价承诺书": "quotation_commitment",
    "主要技术标准": "main_technical_standard",
    "其他要求": "other_requirement",
    "监管机构": "supervision_authority",
    "招投标监管机构": "tender_supervision_authority",
    "备案人": "filing_person",
    "经办人": "handler",
    "盖章": "seal",
    "单位章": "unit_seal",
    "签字": "signature",
    "章": "seal",
    "项目标签": "project_tag",
    "赋码日期": "code_assignment_date",
    "备案日期": "filing_date",
    "主要设备和材料用量": "main_equipment_material_quantity",
    "价格及差评汇总表": "price_difference_summary",
    "层次": "building_floor_level",
    "结构": "structure_type",
}

CONTENT_TABLE_HINTS = {
    "项目基本信息": ("project_base_info", "项目基本信息表"),
    "项目信息-项目投资数据": ("project_investment_info", "项目投资信息表"),
    "审批": ("project_approval_info", "项目审批信息表"),
    "核准": ("project_approval_info", "项目审批信息表"),
    "备案": ("project_approval_info", "项目审批信息表"),
    "招标": ("project_tender_info", "项目招投标信息表"),
    "投标": ("project_tender_info", "项目招投标信息表"),
    "中标": ("project_tender_info", "项目招投标信息表"),
    "施工许可": ("project_construction_permit", "施工许可信息表"),
    "调度": ("project_dispatch_status", "项目调度进展信息表"),
    "资金": ("project_fund_usage", "项目资金下达与使用信息表"),
    "竣工": ("project_completion_acceptance", "项目竣工验收信息表"),
    "验收": ("project_completion_acceptance", "项目竣工验收信息表"),
    "后评价": ("project_post_evaluation", "项目后评价信息表"),
}

TABLE_NAME_MAP = {
    "项目基本信息": ("project_base_info", "项目基本信息表"),
    "项目信息-项目投资数据": ("project_investment_info", "项目投资信息表"),
    "项目信息-项目归属责任信息": ("project_responsibility_info", "项目归属责任信息表"),
    "项目信息-项目批复信息(已开工项目必须提供，对于未开工项目若信息不全，则无需填写)": ("project_approval_summary", "项目批复概要信息表"),
    "项目用地预审与选址意见书": ("project_land_pre_review_site_selection", "项目用地预审与选址意见书信息表"),
    "初步设计的批复": ("project_preliminary_design_approval", "初步设计批复信息表"),
    "可行性研究报告的批复文件": ("project_feasibility_approval", "可行性研究报告批复信息表"),
    "项目建议书的批复文件": ("project_proposal_approval", "项目建议书批复信息表"),
    "企业基本情况": ("project_filing_enterprise_info", "备案企业基本情况表"),
    "项目单位声明": ("project_filing_unit_statement", "备案项目单位声明表"),
    "项目变更情况": ("project_filing_change_info", "备案项目变更情况表"),
    "项目投资情况": ("project_filing_investment_info", "备案项目投资情况表"),
    "施工招标投标所需文件": ("project_construction_bid_documents", "施工招标投标文件信息表"),
    "施工招标的中标结果公示": ("project_construction_bid_result", "施工招标中标结果公示信息表"),
    "施工招标的招标公告": ("project_construction_tender_notice", "施工招标公告信息表"),
    "施工监理投标所需文件": ("project_supervision_bid_documents", "施工监理投标文件信息表"),
    "施工监理的中标结果公示": ("project_supervision_bid_result", "施工监理中标结果公示信息表"),
    "施工监理的招标公告": ("project_supervision_tender_notice", "施工监理招标公告信息表"),
    "参建单位": ("project_participant_unit", "项目参建单位信息表"),
    "建设工程规划许可证": ("project_construction_planning_permit", "建设工程规划许可证信息表"),
    "建设用地规划许可证": ("project_land_planning_permit", "建设用地规划许可证信息表"),
    "用地预审": ("project_land_pre_review", "用地预审信息表"),
    "选址规划": ("project_site_selection_planning", "选址规划信息表"),
    "项目备案信息表(及证明)【备案】": ("project_filing_certificate", "项目备案证明信息表"),
    "项目申请报告(及批复)【核准】": ("project_application_approval", "项目申请报告核准信息表"),
    "资金申请报告编制与审批": ("project_fund_application", "资金申请报告审批信息表"),
    "勘察设计招/投/中标": ("project_survey_design_tender", "勘察设计招投标信息表"),
    "项目主体招/投/中标": ("project_main_body_tender", "项目主体招投标信息表"),
    "人防审核": ("project_civil_defense_review", "人防审核信息表"),
    "建筑工程施工许可证": ("project_construction_permit", "建筑工程施工许可证信息表"),
    "施工图审查": ("project_drawing_review", "施工图审查信息表"),
    "消防审核确认": ("project_fire_protection_review", "消防审核确认信息表"),
    "节能审查": ("project_energy_saving_review", "节能审查信息表"),
    "资金下达与使用": ("project_fund_usage", "项目资金下达与使用信息表"),
    "进度异常情况": ("project_progress_exception", "项目进度异常情况信息表"),
    "进度监测与调度": ("project_progress_dispatch", "项目进度监测与调度信息表"),
    "项目后评价": ("project_post_evaluation", "项目后评价信息表"),
    "竣工财务决算": ("project_final_financial_account", "竣工财务决算信息表"),
    "人防验收": ("project_civil_defense_acceptance", "人防验收信息表"),
    "档案专项验收": ("project_archive_acceptance", "档案专项验收信息表"),
    "消防验收": ("project_fire_acceptance", "消防验收信息表"),
    "环节影响评价": ("project_environment_acceptance", "环境影响验收信息表"),
    "竣工规划核实": ("project_completion_planning_verify", "竣工规划核实信息表"),
    "竣工验收备案": ("project_completion_acceptance", "竣工验收备案信息表"),
    "能源影响评价": ("project_energy_acceptance", "能源影响验收信息表"),
    "项目整体竣工验收": ("project_overall_completion_acceptance", "项目整体竣工验收信息表"),
}

SUPPLEMENT_FIELDS = {
    "project_base_info": [
        ("project_id", "项目主键", "varchar(64)"),
        ("source_system_code", "来源系统代码", "varchar(64)"),
        ("source_project_id", "来源项目标识", "varchar(100)"),
        ("data_source_id", "数据源ID", "varchar(32)"),
        ("created_at", "记录创建时间", "timestamp"),
        ("updated_at", "记录更新时间", "timestamp"),
    ],
    "project_investment_info": [
        ("project_id", "项目主键", "varchar(64)"),
        ("fund_source_desc", "资金来源说明", "text"),
        ("central_budget_amount", "中央预算内资金", "numeric(18,2)"),
        ("local_budget_amount", "地方财政资金", "numeric(18,2)"),
        ("bank_loan_amount", "银行贷款", "numeric(18,2)"),
        ("self_raised_amount", "自筹资金", "numeric(18,2)"),
        ("currency_code", "币种代码", "varchar(16)"),
    ],
    "project_approval_info": [
        ("project_id", "项目主键", "varchar(64)"),
        ("approval_item_code", "审批事项代码", "varchar(64)"),
        ("approval_item_name", "审批事项名称", "varchar(300)"),
        ("approval_result", "审批结果", "varchar(50)"),
        ("valid_start_date", "有效期开始日期", "date"),
        ("valid_end_date", "有效期结束日期", "date"),
    ],
    "project_tender_info": [
        ("project_id", "项目主键", "varchar(64)"),
        ("tender_project_code", "招标项目代码", "varchar(100)"),
        ("tender_project_name", "招标项目名称", "varchar(300)"),
        ("bid_section_code", "标段编号", "varchar(100)"),
        ("bid_section_name", "标段名称", "varchar(300)"),
        ("notice_publish_date", "公告发布日期", "date"),
        ("bid_open_date", "开标日期", "date"),
    ],
    "project_construction_permit": [
        ("project_id", "项目主键", "varchar(64)"),
        ("permit_issue_authority", "发证机关", "varchar(300)"),
        ("permit_issue_date", "发证日期", "date"),
        ("contract_amount", "合同金额", "numeric(18,2)"),
        ("construction_area", "建筑面积", "numeric(18,4)"),
        ("contractor_name", "施工单位名称", "varchar(300)"),
    ],
    "project_dispatch_status": [
        ("project_id", "项目主键", "varchar(64)"),
        ("dispatch_period", "调度期次", "varchar(50)"),
        ("progress_status", "进展状态", "varchar(50)"),
        ("completed_investment_amount", "累计完成投资", "numeric(18,2)"),
        ("annual_completed_investment", "年度完成投资", "numeric(18,2)"),
        ("problem_desc", "存在问题", "text"),
        ("next_plan_desc", "下一步计划", "text"),
        ("reported_at", "填报时间", "timestamp"),
    ],
    "project_fund_usage": [
        ("project_id", "项目主键", "varchar(64)"),
        ("fund_plan_code", "资金计划编号", "varchar(100)"),
        ("fund_year", "资金年度", "integer"),
        ("allocated_amount", "下达金额", "numeric(18,2)"),
        ("paid_amount", "支付金额", "numeric(18,2)"),
        ("fund_usage_desc", "资金用途", "text"),
    ],
    "project_completion_acceptance": [
        ("project_id", "项目主键", "varchar(64)"),
        ("acceptance_org_name", "验收组织单位", "varchar(300)"),
        ("acceptance_result", "验收结论", "varchar(100)"),
        ("final_account_amount", "竣工决算金额", "numeric(18,2)"),
        ("asset_handover_status", "资产移交状态", "varchar(50)"),
    ],
    "project_post_evaluation": [
        ("project_id", "项目主键", "varchar(64)"),
        ("evaluation_org_name", "评价机构", "varchar(300)"),
        ("evaluation_date", "评价日期", "date"),
        ("evaluation_result", "评价结论", "text"),
        ("benefit_assessment", "效益评价", "text"),
        ("problem_summary", "问题总结", "text"),
        ("rectification_suggestion", "整改建议", "text"),
    ],
}

COMMON_AUDIT_FIELDS = [
    ("record_status", "记录状态", "varchar(20)"),
    ("created_by", "创建人", "varchar(100)"),
    ("created_at", "创建时间", "timestamp"),
    ("updated_by", "更新人", "varchar(100)"),
    ("updated_at", "更新时间", "timestamp"),
]

GENERIC_EVENT_FIELDS = [
    ("record_id", "业务记录主键", "varchar(64)"),
    ("project_id", "项目主键", "varchar(64)"),
    ("project_code", "项目代码", "varchar(64)"),
    ("project_name", "项目名称", "varchar(300)"),
    ("business_item_name", "事项名称", "varchar(300)"),
    ("document_no", "文书编号", "varchar(100)"),
    ("document_name", "文书名称", "varchar(300)"),
    ("apply_unit_name", "申报单位名称", "varchar(300)"),
    ("approval_authority", "办理或审批机关", "varchar(300)"),
    ("approval_result", "办理结果", "varchar(100)"),
    ("issue_date", "发文或办结日期", "date"),
    ("valid_start_date", "有效期开始日期", "date"),
    ("valid_end_date", "有效期结束日期", "date"),
    ("attachment_desc", "附件材料说明", "text"),
    ("remark", "备注", "text"),
]


def clean_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def snake_from_pinyin_fallback(text_value, prefix):
    tokens = re.findall(r"[A-Za-z0-9]+", text_value)
    if tokens:
        name = "_".join(t.lower() for t in tokens)
    else:
        # Stable short name for Chinese-only labels; the readable Chinese comment is authoritative.
        digest = hashlib.sha1(text_value.encode("utf-8")).hexdigest()[:8]
        name = f"{prefix}_{digest}"
    return name


def field_name_for(label):
    label = clean_text(label)
    if label in FIELD_SYNONYMS:
        return FIELD_SYNONYMS[label]
    normalized = label.replace("（", "(").replace("）", ")")
    if normalized in FIELD_SYNONYMS:
        return FIELD_SYNONYMS[normalized]
    base = semantic_field_name(label)
    return base[:60], infer_pg_type(label)


def semantic_field_name(label):
    label = clean_text(label)
    cleaned = re.sub(r"[()（）:：、，,；;【】\[\]（）/及和与的]+", " ", label)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    hits = []
    for cn, en in sorted(CN_TOKEN_MAP.items(), key=lambda kv: len(kv[0]), reverse=True):
        if cn in label:
            hits.append(en)
    if not hits:
        return snake_from_pinyin_fallback(label, "field")
    parts = []
    for hit in hits:
        for part in hit.split("_"):
            if part and part not in parts:
                parts.append(part)
    name = "_".join(parts)
    if not name or name == "amount_amount":
        return snake_from_pinyin_fallback(label, "field")
    # Remove noisy trailing tokens introduced by document labels.
    name = re.sub(r"_(seal|signature)$", "", name)
    return name


def infer_pg_type(label):
    label = clean_text(label)
    for keyword, pg_type in TYPE_KEYWORDS:
        if keyword in label:
            return pg_type
    return "varchar(300)"


def table_for(stage, link, event, content):
    content = clean_text(content)
    event = clean_text(event)
    link = clean_text(link)
    stage = clean_text(stage)
    if content in TABLE_NAME_MAP:
        return TABLE_NAME_MAP[content]
    if event in TABLE_NAME_MAP:
        return TABLE_NAME_MAP[event]
    search = " ".join([content, event, link, stage])
    if content:
        return snake_from_pinyin_fallback(content, "project_info"), f"{content}表"
    if event:
        return snake_from_pinyin_fallback(event, "project_event"), f"{event}信息表"
    for keyword, (table_code, table_cn) in CONTENT_TABLE_HINTS.items():
        if keyword in search:
            return table_code, table_cn
    return snake_from_pinyin_fallback(f"{stage}_{link}", "project_stage"), f"{stage}{link}信息表"


def order_key(stage):
    try:
        return STAGE_ORDER.index(stage)
    except ValueError:
        return len(STAGE_ORDER)


def load_concept(path):
    raw = pd.read_excel(path)
    df = raw.iloc[:, :5].copy()
    df.columns = ["stage", "link", "event", "content", "field_label"]
    for col in df.columns:
        df[col] = df[col].map(clean_text)
    df = df[(df["stage"] != "") | (df["link"] != "") | (df["event"] != "") | (df["content"] != "") | (df["field_label"] != "")]
    return df


def fetch_db_context():
    from app.main import app
    from app.models import db

    result = {
        "sources": [],
        "lifecycle": [],
        "tables": [],
        "fields": [],
        "quality_summary": [],
    }
    with app.app_context():
        conn = db.session.connection()
        result["sources"] = [dict(r) for r in conn.execute(text(
            """
            select source_id, source_name, database, last_sync_time
            from data_sources
            where source_id = any(:source_ids)
            order by source_id
            """
        ), {"source_ids": SOURCE_IDS}).mappings()]
        result["lifecycle"] = [dict(r) for r in conn.execute(text(
            """
            select source_id, coalesce(nullif(lifecycle_stage_full,''),'未标注') lifecycle,
                   count(*) table_count, sum(coalesce(row_count,0)) row_count
            from table_level_probe_results
            where source_id = any(:source_ids)
            group by source_id, coalesce(nullif(lifecycle_stage_full,''),'未标注')
            order by source_id, table_count desc
            """
        ), {"source_ids": SOURCE_IDS}).mappings()]
        result["tables"] = [dict(r) for r in conn.execute(text(
            """
            select source_id, table_id, schema_name, table_name, table_name_cn, row_count,
                   coalesce(final_table_type, table_type) table_type,
                   lifecycle_stage_full, final_business_tags,
                   analysis_report_status
            from table_level_probe_results
            where source_id = any(:source_ids)
            order by source_id, row_count desc nulls last, table_name
            """
        ), {"source_ids": SOURCE_IDS}).mappings()]
        result["fields"] = [dict(r) for r in conn.execute(text(
            """
            select f.source_id, t.table_name, t.table_name_cn, f.field_name, f.field_name_cn,
                   f.data_type, f.is_primary_key, f.is_nullable, f.description
            from datasource_fields f
            join datasource_tables t on t.table_id = f.table_id
            where f.source_id = any(:source_ids)
            order by f.source_id, t.table_name, f.position, f.field_name
            """
        ), {"source_ids": SOURCE_IDS}).mappings()]
        result["quality_summary"] = [dict(r) for r in conn.execute(text(
            """
            select source_id,
                   sum(high_completeness_fields) high_complete_fields,
                   sum(mid_completeness_fields) mid_complete_fields,
                   sum(low_completeness_fields) low_complete_fields,
                   sum(sensitive_field_count) sensitive_fields,
                   sum(code_field_count) code_fields,
                   sum(logical_foreign_key_count) logical_fk_fields
            from table_level_probe_results
            where source_id = any(:source_ids)
            group by source_id
            order by source_id
            """
        ), {"source_ids": SOURCE_IDS}).mappings()]
    return result


def build_field_lookup(fields):
    lookup = {}
    for row in fields:
        labels = [row.get("field_name"), row.get("field_name_cn"), row.get("description")]
        for label in labels:
            label = clean_text(label)
            if not label:
                continue
            lookup.setdefault(label, row)
    return lookup


def make_logic_rows(concept_df, db_context):
    field_lookup = build_field_lookup(db_context["fields"])
    rows = []
    seen = set()
    table_stage = {}

    for item in concept_df.to_dict("records"):
        stage, link, event, content, field_label = (
            item["stage"], item["link"], item["event"], item["content"], item["field_label"]
        )
        table_code, table_cn = table_for(stage, link, event, content)
        table_stage[table_code] = (stage, link, event, table_cn)
        if not field_label:
            continue
        field_code, pg_type = field_name_for(field_label)

        db_hit = field_lookup.get(field_label)
        if db_hit:
            db_type = clean_text(db_hit.get("data_type"))
            if db_type:
                # Keep PostgreSQL-oriented canonical types even when source metadata is verbose.
                pg_type = normalize_source_type(db_type, pg_type)

        key = (stage, link, event, table_cn, field_code)
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "stage": stage,
            "link": link,
            "event": event,
            "table_code": table_code,
            "table_cn": table_cn,
            "field_code": field_code,
            "field_comment": field_label,
            "pg_type": pg_type,
            "source": "概念模型+探查校准" if db_hit else "概念模型补全",
        })

    # Add table-level supplement fields when concept is sparse or lacks integration keys.
    existing = {(r["table_code"], r["field_code"]) for r in rows}
    for table_code, (stage, link, event, table_cn) in list(table_stage.items()):
        if table_code == "project_base_info":
            supplements = []
        else:
            supplements = GENERIC_EVENT_FIELDS.copy()
        supplements += SUPPLEMENT_FIELDS.get(table_code, [])
        supplements += COMMON_AUDIT_FIELDS
        for field_code, comment, pg_type in supplements:
            key = (table_code, field_code)
            if key in existing:
                continue
            existing.add(key)
            rows.append({
                "stage": stage,
                "link": link,
                "event": event,
                "table_code": table_code,
                "table_cn": table_cn,
                "field_code": field_code,
                "field_comment": comment,
                "pg_type": pg_type,
                "source": "探查与建模补充",
            })

    rows.sort(key=lambda r: (
        order_key(r["stage"]),
        r["link"],
        r["event"],
        r["table_cn"],
        0 if r["field_code"] == "project_id" else 1,
        r["field_code"],
    ))
    return rows


def normalize_source_type(db_type, default_type):
    t = db_type.lower()
    if any(x in t for x in ["int", "serial"]):
        return "integer" if "big" not in t else "bigint"
    if any(x in t for x in ["numeric", "decimal", "number", "float", "double"]):
        return "numeric(18,4)" if default_type.startswith("numeric") else default_type
    if "date" in t and "time" not in t:
        return "date"
    if "time" in t:
        return "timestamp"
    if "bool" in t:
        return "boolean"
    if "text" in t or "clob" in t:
        return "text"
    return default_type


def write_logic_excel(rows, db_context, out_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "逻辑模型表结构"
    headers = ["项目阶段", "环节", "事件", "信息表（中文）", "字段名称", "字段中文注释", "字段类型与长度"]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="1F4E78")
    thin = Side(style="thin", color="D9E2F3")
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for row in rows:
        ws.append([
            row["stage"],
            row["link"],
            row["event"],
            row["table_cn"],
            row["field_code"],
            row["field_comment"],
            row["pg_type"],
        ])
    for row in ws.iter_rows(min_row=2):
        stage = row[0].value
        fill = PatternFill("solid", fgColor=STAGE_COLORS.get(stage, "BDBDBD"))
        row[0].fill = fill
        row[0].font = Font(color="FFFFFF", bold=True)
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    widths = [16, 18, 28, 30, 34, 36, 20]
    for idx, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    ws2 = wb.create_sheet("表清单")
    ws2.append(["项目阶段", "环节", "事件", "逻辑表英文名", "信息表（中文）", "字段数"])
    table_counter = Counter((r["table_code"], r["table_cn"], r["stage"], r["link"], r["event"]) for r in rows)
    for (table_code, table_cn, stage, link, event), cnt in sorted(table_counter.items(), key=lambda x: (order_key(x[0][2]), x[0][1], x[0][3], x[0][0])):
        ws2.append([stage, link, event, table_code, table_cn, cnt])
    for col in range(1, 7):
        ws2.column_dimensions[get_column_letter(col)].width = [16, 18, 28, 32, 30, 10][col - 1]
    for cell in ws2[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="5B9BD5")

    ws3 = wb.create_sheet("探查依据摘要")
    ws3.append(["类别", "数据源ID", "名称/生命周期", "表数/字段数/行数", "说明"])
    for src in db_context["sources"]:
        ws3.append(["数据源", src["source_id"], src["source_name"], src["database"], f"最近同步：{src.get('last_sync_time') or ''}"])
    for item in db_context["lifecycle"]:
        ws3.append(["生命周期分布", item["source_id"], item["lifecycle"], f"表数={item['table_count']}，行数={item['row_count']}", "来自 table_level_probe_results"])
    for item in db_context["quality_summary"]:
        ws3.append(["探查质量汇总", item["source_id"], "", json.dumps(item, ensure_ascii=False, default=str), "来自表级探查聚合"])
    for col in range(1, 6):
        ws3.column_dimensions[get_column_letter(col)].width = [18, 26, 48, 42, 50][col - 1]
    for cell in ws3[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="70AD47")
    wb.save(out_path)


def build_tree(rows):
    tree = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
    for r in rows:
        tree[r["stage"]][r["link"]][r["event"]][r["table_cn"]].append(r)
    return tree


def write_xmind(rows, out_path):
    tree = build_tree(rows)
    content = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        '<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0" version="2.0">',
        '<sheet id="sheet-1"><title>项目全生命周期逻辑模型</title>',
        '<topic id="root"><title>项目全生命周期逻辑模型</title><children><topics type="attached">',
    ]
    idx = 0
    for stage in sorted(tree.keys(), key=order_key):
        idx += 1
        content.append(f'<topic id="stage-{idx}"><title>{escape(stage)}</title><children><topics type="attached">')
        for link, events in sorted(tree[stage].items()):
            idx += 1
            content.append(f'<topic id="link-{idx}"><title>{escape(link)}</title><children><topics type="attached">')
            for event, tables in sorted(events.items()):
                idx += 1
                content.append(f'<topic id="event-{idx}"><title>{escape(event)}</title><children><topics type="attached">')
                for table_cn, fields in sorted(tables.items()):
                    idx += 1
                    content.append(f'<topic id="table-{idx}"><title>{escape(table_cn)}（{len(fields)}字段）</title><children><topics type="attached">')
                    for f in fields[:12]:
                        idx += 1
                        label = f'{f["field_comment"]} / {f["field_code"]} / {f["pg_type"]}'
                        content.append(f'<topic id="field-{idx}"><title>{escape(label)}</title></topic>')
                    if len(fields) > 12:
                        idx += 1
                        content.append(f'<topic id="field-more-{idx}"><title>其余 {len(fields) - 12} 个字段见Excel</title></topic>')
                    content.append('</topics></children></topic>')
                content.append('</topics></children></topic>')
            content.append('</topics></children></topic>')
        content.append('</topics></children></topic>')
    content.append('</topics></children></topic></sheet></xmap-content>')

    manifest = '{"file-entries":{"content.xml":{},"META-INF/manifest.xml":{}}}'
    manifest_xml = '<?xml version="1.0" encoding="UTF-8"?><manifest xmlns="urn:xmind:xmap:xmlns:manifest:1.0"><file-entry full-path="content.xml" media-type="text/xml"/><file-entry full-path="META-INF/manifest.xml" media-type="text/xml"/></manifest>'
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.xml", "\n".join(content))
        zf.writestr("META-INF/manifest.xml", manifest_xml)
        zf.writestr("manifest.json", manifest)


def write_er_mermaid(rows, out_path):
    table_fields = defaultdict(list)
    table_stage = {}
    for r in rows:
        table_fields[(r["table_code"], r["table_cn"])].append(r)
        table_stage[r["table_code"]] = r["stage"]
    lines = ["erDiagram"]
    lines.append('    PROJECT_MASTER ||--o{ PROJECT_BASE_INFO : "统一项目主键"')
    table_codes = set()
    for (code, cn), fields in sorted(table_fields.items()):
        entity = code.upper()
        table_codes.add(entity)
        if entity != "PROJECT_BASE_INFO":
            lines.append(f'    PROJECT_MASTER ||--o{{ {entity} : "project_id"')
    lines.append("")
    lines.append("    PROJECT_MASTER {")
    lines.append("        varchar(64) project_id PK")
    lines.append("        varchar(64) project_code")
    lines.append("        varchar(300) project_name")
    lines.append("    }")
    for (code, cn), fields in sorted(table_fields.items()):
        entity = code.upper()
        lines.append(f"    {entity} {{")
        included = set()
        for f in fields:
            if f["field_code"] in included:
                continue
            included.add(f["field_code"])
            pg_type = f["pg_type"].replace(" ", "_")
            suffix = " PK" if f["field_code"] == "project_id" and code == "project_base_info" else ""
            comment = f["field_comment"].replace('"', "'")
            lines.append(f"        {pg_type} {f['field_code']}{suffix} \"{comment}\"")
            if len(included) >= 18:
                lines.append('        text more_fields "其余字段见Excel"')
                break
        lines.append("    }")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def write_er_svg(rows, out_path):
    stage_tables = defaultdict(list)
    seen = set()
    for r in rows:
        key = (r["stage"], r["table_code"], r["table_cn"])
        if key in seen:
            continue
        seen.add(key)
        stage_tables[r["stage"]].append((r["table_code"], r["table_cn"]))

    stages = sorted(stage_tables.keys(), key=order_key)
    col_w = 330
    left_pad = 40
    top_pad = 120
    header_h = 46
    box_h = 58
    gap = 16
    max_tables = max((len(v) for v in stage_tables.values()), default=1)
    width = left_pad * 2 + col_w * max(len(stages), 1)
    height = top_pad + header_h + max_tables * (box_h + gap) + 80
    master_x = width / 2 - 150
    master_y = 24

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#f7f9fc"/>',
        '<text x="40" y="34" font-family="Microsoft YaHei, Arial" font-size="22" font-weight="700" fill="#102a43">项目全生命周期逻辑模型 ER 总览</text>',
        f'<rect x="{master_x}" y="{master_y}" width="300" height="64" rx="8" fill="#102a43"/>',
        f'<text x="{master_x + 150}" y="{master_y + 28}" text-anchor="middle" font-family="Microsoft YaHei, Arial" font-size="16" font-weight="700" fill="white">PROJECT_MASTER</text>',
        f'<text x="{master_x + 150}" y="{master_y + 50}" text-anchor="middle" font-family="Microsoft YaHei, Arial" font-size="12" fill="#d9e2ec">项目主数据 / project_id</text>',
    ]

    for i, stage in enumerate(stages):
        x = left_pad + i * col_w
        color = STAGE_COLORS.get(stage, "777777")
        svg.append(f'<rect x="{x}" y="{top_pad}" width="{col_w - 20}" height="{header_h}" rx="8" fill="#{color}"/>')
        svg.append(f'<text x="{x + 18}" y="{top_pad + 29}" font-family="Microsoft YaHei, Arial" font-size="17" font-weight="700" fill="white">{escape(stage)}</text>')
        for j, (table_code, table_cn) in enumerate(sorted(stage_tables[stage], key=lambda t: t[0])):
            y = top_pad + header_h + gap + j * (box_h + gap)
            box_x = x
            box_w = col_w - 20
            center_x = box_x + box_w / 2
            svg.append(f'<line x1="{master_x + 150}" y1="{master_y + 64}" x2="{center_x}" y2="{y}" stroke="#bcccdc" stroke-width="1"/>')
            svg.append(f'<rect x="{box_x}" y="{y}" width="{box_w}" height="{box_h}" rx="7" fill="white" stroke="#d9e2ec"/>')
            svg.append(f'<text x="{box_x + 12}" y="{y + 23}" font-family="Microsoft YaHei, Arial" font-size="13" font-weight="700" fill="#243b53">{escape(table_cn[:22])}</text>')
            svg.append(f'<text x="{box_x + 12}" y="{y + 43}" font-family="Consolas, Arial" font-size="11" fill="#52606d">{escape(table_code[:36])}</text>')
    svg.append("</svg>")
    out_path.write_text("\n".join(svg), encoding="utf-8")


def write_business_html(rows, db_context, out_path):
    tree = build_tree(rows)
    stage_counts = {stage: sum(len(fields) for events in links.values() for tables in events.values() for fields in tables.values()) for stage, links in tree.items()}
    table_counts = {stage: sum(len(tables) for events in links.values() for tables in events.values()) for stage, links in tree.items()}
    cards = []
    for stage in sorted(tree.keys(), key=order_key):
        links = tree[stage]
        cards.append(f'<section class="stage" style="--stage-color: #{STAGE_COLORS.get(stage, "777777")}">')
        cards.append(f'<div class="stage-head"><div><h2>{escape(stage)}</h2><p>{table_counts[stage]} 张逻辑信息表，{stage_counts[stage]} 个字段</p></div><span>{escape(stage)}</span></div>')
        cards.append('<div class="lanes">')
        for link, events in sorted(links.items()):
            cards.append(f'<div class="lane"><h3>{escape(link)}</h3>')
            for event, tables in sorted(events.items()):
                table_names = "、".join(list(tables.keys())[:4])
                more = "" if len(tables) <= 4 else f" 等 {len(tables)} 张表"
                cards.append(f'<div class="event"><strong>{escape(event)}</strong><p>{escape(table_names + more)}</p></div>')
            cards.append('</div>')
        cards.append('</div></section>')
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>项目全生命周期逻辑模型业务视图</title>
<style>
body {{ margin:0; font-family: "Microsoft YaHei", Arial, sans-serif; background:#f6f8fb; color:#1f2933; }}
header {{ background:#102a43; color:white; padding:28px 36px; }}
header h1 {{ margin:0 0 10px; font-size:28px; letter-spacing:0; }}
header p {{ margin:0; color:#d9e2ec; max-width:1100px; line-height:1.7; }}
main {{ padding:26px 36px 40px; }}
.summary {{ display:grid; grid-template-columns: repeat(4, minmax(160px,1fr)); gap:14px; margin-bottom:24px; }}
.metric {{ background:white; border:1px solid #d9e2ec; border-radius:8px; padding:16px; }}
.metric b {{ display:block; font-size:26px; margin-bottom:4px; }}
.metric span {{ color:#52606d; }}
.stage {{ background:white; border-left:8px solid var(--stage-color); border-radius:8px; padding:18px; margin:18px 0; box-shadow:0 1px 3px rgba(16,42,67,.08); }}
.stage-head {{ display:flex; justify-content:space-between; gap:18px; align-items:flex-start; border-bottom:1px solid #e4e7eb; padding-bottom:12px; margin-bottom:14px; }}
.stage-head h2 {{ margin:0 0 6px; font-size:22px; }}
.stage-head p {{ margin:0; color:#52606d; }}
.stage-head span {{ background:var(--stage-color); color:white; border-radius:999px; padding:6px 12px; white-space:nowrap; }}
.lanes {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:12px; }}
.lane {{ border:1px solid #e4e7eb; border-radius:8px; padding:12px; background:#fbfcfe; }}
.lane h3 {{ margin:0 0 10px; font-size:16px; color:#243b53; }}
.event {{ background:white; border:1px solid #edf1f5; border-radius:6px; padding:10px; margin:8px 0; }}
.event strong {{ display:block; margin-bottom:5px; }}
.event p {{ margin:0; color:#52606d; line-height:1.5; }}
table {{ border-collapse:collapse; width:100%; background:white; border-radius:8px; overflow:hidden; }}
th, td {{ border:1px solid #e4e7eb; padding:8px 10px; text-align:left; vertical-align:top; }}
th {{ background:#334e68; color:white; }}
@media (max-width: 900px) {{ .summary {{ grid-template-columns: 1fr 1fr; }} main, header {{ padding-left:18px; padding-right:18px; }} }}
</style>
</head>
<body>
<header>
<h1>项目全生命周期逻辑模型业务视图</h1>
<p>按“阶段 - 环节 - 事件 - 信息表”组织项目数据资产，把概念模型、现有探查报告和元数据统一为业务管理层可阅读的模型蓝图。</p>
</header>
<main>
<div class="summary">
<div class="metric"><b>{len(set(r["table_code"] for r in rows))}</b><span>逻辑信息表</span></div>
<div class="metric"><b>{len(rows)}</b><span>逻辑字段</span></div>
<div class="metric"><b>{len(tree)}</b><span>生命周期阶段</span></div>
<div class="metric"><b>{len(SOURCE_IDS)}</b><span>探查数据源</span></div>
</div>
{''.join(cards)}
</main>
</body>
</html>"""
    out_path.write_text(html, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--concept", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    concept_path = Path(args.concept)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    concept_df = load_concept(concept_path)
    db_context = fetch_db_context()
    rows = make_logic_rows(concept_df, db_context)

    excel_path = out_dir / "项目全生命周期-逻辑模型表结构.xlsx"
    xmind_path = out_dir / "项目全生命周期-逻辑模型.xmind"
    er_path = out_dir / "项目全生命周期-逻辑模型ER图.mmd"
    er_svg_path = out_dir / "项目全生命周期-逻辑模型ER图.svg"
    html_path = out_dir / "项目全生命周期-业务管理视图.md"
    json_path = out_dir / "项目全生命周期-逻辑模型数据.json"

    write_logic_excel(rows, db_context, excel_path)
    write_xmind(rows, xmind_path)
    write_er_mermaid(rows, er_path)
    write_er_svg(rows, er_svg_path)
    write_business_html(rows, db_context, html_path)
    json_path.write_text(json.dumps({"rows": rows, "db_context": db_context}, ensure_ascii=False, default=str, indent=2), encoding="utf-8")

    print(json.dumps({
        "concept_rows": len(concept_df),
        "logic_rows": len(rows),
        "logic_tables": len(set(r["table_code"] for r in rows)),
        "outputs": [str(excel_path), str(xmind_path), str(er_path), str(er_svg_path), str(html_path), str(json_path)],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
