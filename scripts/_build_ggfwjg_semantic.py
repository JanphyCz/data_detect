# -*- coding: utf-8 -*-
"""Build semantic field comments for 发改-公共资源服务和监管平台 tables."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = ROOT / "output" / "table_field_comments" / "_semantic_export_ggfwjg.json"
ENUM_MAP_PATH = ROOT / "output" / "AI_ASK" / "config" / "cg_ggjy_enum_map.json"
OUT_MD = ROOT / "output" / "table_field_comments" / "发改-公共资源服务和监管平台-字段语义注释.md"
OUT_XLSX = ROOT / "output" / "table_field_comments" / "发改-公共资源服务和监管平台-字段语义注释.xlsx"
OUT_CSV = ROOT / "output" / "table_field_comments" / "发改-公共资源服务和监管平台-字段语义注释.csv"

TABLE_ORDER = [
    "zhgl_bzjback", "cg_ggzhongbiaodetail", "cg_caigouyugao", "cg_letterresult",
    "zhgl_bzjaccount", "zhgl_bzjinfo", "mtr_project", "mtr_project_qxcd", "mtr_yudingandbd",
    "cg_complaint", "cg_complaint_person", "cg_dailipeople", "cg_weituoandbd", "cg_weituoinfo",
    "cg_reconsiderinfo", "cg_yugonggao", "cg_objection", "yytz_danwei_huibi", "yytz_pingwei_huibi",
    "cg_tradingcertificate", "pingbiao_eval_baojiamark", "pingbiao_biaoduan", "cg_jiafapwname",
    "cg_tzsreason", "cg_pingbiao_toubiaoinfo", "cg_toubiaofileinfo", "sectiontenderdocfile",
    "cg_caigoujh", "cg_caigouitem", "cg_chubufabao", "cg_hetonginfo", "cg_hetong_payplan",
    "cg_leibie", "cg_projectinfo", "cg_shumianreport", "jqxt_projectinfo", "cg_kaipingbiao",
    "pingbiao_eval_lastmark", "pingbiao_kaibiaotoubiao", "cg_zfcginspection", "cg_question",
    "pingbiao_pw_mark", "pw_pingweipingjia", "cg_tzszhongbiaodetail", "cg_zhongbiaodetail",
    "cg_zhongbiaojieguo", "cg_zhongbiaotzs", "yytz_project", "cg_biaoduaninfo",
    "cg_biaoduaninfo_forest", "cg_zhaobiaogginfo", "cg_zhaobiaofilebeian", "cg_chengqing",
    "cg_zbprojectplan", "cg_zuigaoxianjia", "cg_candidatepub", "cg_winresultdetail",
    "cg_zbgsandbd", "cg_zhongbiaogs", "cg_zhongbiaoitemdetail", "yytz_project_zy", "cg_zixinginfo",
]

TABLE_DESC_OVERRIDE = {
    "zhgl_bzjback": "保证金退还记录",
    "zhgl_bzjaccount": "保证金账户",
    "zhgl_bzjinfo": "保证金缴纳/冻结信息",
    "mtr_project": "交易场地预约项目",
    "mtr_project_qxcd": "场地预约取消记录",
    "mtr_yudingandbd": "场地预订与标段关联",
    "cg_complaint": "交易投诉",
    "cg_complaint_person": "投诉当事人",
    "cg_letterresult": "函件处理结果",
    "cg_reconsiderinfo": "行政复议/复议申请",
    "cg_yugonggao": "招标预公告",
    "cg_objection": "招标异议",
    "yytz_danwei_huibi": "语音通知-单位回避",
    "yytz_pingwei_huibi": "语音通知-评委回避",
    "yytz_project": "语音通知项目",
    "yytz_project_zy": "语音通知项目（专业分类）",
    "cg_tradingcertificate": "交易证明书",
    "pingbiao_eval_baojiamark": "评标-报价得分",
    "pingbiao_eval_lastmark": "评标-最终得分",
    "pingbiao_biaoduan": "评标-标段",
    "pingbiao_kaibiaotoubiao": "评标-开标投标信息",
    "pingbiao_pw_mark": "评标-评委打分",
    "pw_pingweipingjia": "评委评价",
    "cg_jiafapwname": "甲方评委名单",
    "cg_tzsreason": "通知书原因/说明",
    "cg_pingbiao_toubiaoinfo": "评标投标信息",
    "cg_toubiaofileinfo": "投标文件信息",
    "sectiontenderdocfile": "标段招标文件",
    "cg_shumianreport": "书面报告",
    "jqxt_projectinfo": "机器管选型项目信息",
    "cg_kaipingbiao": "开评标活动",
    "cg_zfcginspection": "政府采购监督检查",
    "cg_question": "质疑答复",
    "cg_biaoduaninfo_forest": "林业标段信息",
    "cg_winresultdetail": "中标结果明细",
    "cg_zhongbiaoitemdetail": "中标分项明细",
    "cg_zixinginfo": "自行招标信息",
    "cg_leibie": "采购类别",
}

GLOBAL_FIELD_RULES = {
    "rowguid": "行级全局唯一标识（GUID），作为业务主键或关联键，支撑跨表挂接与幂等同步",
    "row_id": "源系统行序号/内部行ID，用于排序或增量抽取定位",
    "pvi_guid": "流程实例GUID，关联审批/工作流引擎中的流程实例",
    "tenantguid": "租户GUID，多租户场景下标识数据归属组织",
    "yearflag": "年度标识/归档年度，用于按年分区或历史数据隔离",
    "belongxiaqucode": "所属辖区行政区划代码，标识业务管辖区域，宜关联标准行政区划码表",
    "xiaqucode": "辖区代码，与 belongxiaqucode 配套或用于跨辖区业务",
    "projectguid": "项目GUID，关联项目主表 cg_projectinfo 等项目维度",
    "projectno": "项目编号，业务侧项目唯一编码，用于对外展示与跨系统对账",
    "projectname": "项目名称",
    "biaoduanguid": "标段GUID，关联标段主表 cg_biaoduaninfo，为招投中标链路核心关联键",
    "biaoduanno": "标段编号",
    "biaoduanname": "标段名称",
    "fabaoguid": "发包方案GUID，关联初步发包 cg_chubufabao 等发包维度",
    "fabaono": "发包编号",
    "fabaoname": "发包名称/发包项目名称",
    "gonggaoguid": "公告GUID，关联招标公告、中标公示等公告类主表",
    "gonggaotitle": "公告标题",
    "gonggaocontent": "公告正文/公告内容 HTML 或文本",
    "gonggaofabudate": "公告发布日期",
    "gonggaorealfrom": "公告有效期起",
    "gonggaorealto": "公告有效期止",
    "zhaobiaofangshi": "招标方式代码（如公开招标、邀请招标等），宜关联标准码表",
    "zhaobiaotype": "招标组织形式代码（如自行招标、委托招标）",
    "zishentype": "资格审查方式代码（资格预审/资格后审）",
    "projectjiaoyitype": "项目交易类型代码，区分工程、货物、服务、政府采购等交易类别",
    "projecttype": "项目类型代码，标识建设性质或行业分类",
    "auditstatus": "审核/审批状态代码，标识当前业务单据在流程中的审核节点状态",
    "currentstepname": "当前流程步骤名称（如采购单位审核、交易中心审核）",
    "iszuofei": "作废标志（如 0 否、1 是），标识业务单据是否已作废",
    "isdelete": "逻辑删除标志（如 0 未删除、1 已删除），用于软删除与回收站机制",
    "deleteflag": "删除标识，逻辑删除标志",
    "operateusername": "操作人姓名/账号",
    "operateuserguid": "操作人GUID",
    "operatedate": "操作时间，记录最近一次业务操作时点",
    "operateuserouguid": "操作人所属组织单元GUID",
    "operateuserbaseouguid": "操作人基础组织单元GUID",
    "sbr_code": "申报人代码/账号",
    "sbr_name": "申报人姓名",
    "sbr_date": "申报时间",
    "sbr_unitguid": "申报单位GUID",
    "sbr_unitname": "申报单位名称",
    "sbr_idcard": "申报人身份证号（敏感个人信息，使用与展示需脱敏）",
    "sbr_moblie": "申报人手机号（敏感个人信息，使用与展示需脱敏）",
    "shr_code": "审核人代码",
    "shr_name": "审核人姓名",
    "shr_date": "审核时间",
    "danweiguid": "单位GUID，关联投标/中标/代理等市场主体",
    "danweiname": "单位名称",
    "danweitype": "单位类型代码（如招标人、投标人、代理机构）",
    "dailiguid": "代理机构GUID",
    "dailiname": "代理机构名称",
    "zhongbiaodanweiguid": "中标单位GUID",
    "zhongbiaodanweiname": "中标单位名称",
    "zhongbiaoprice": "中标价格/中标金额",
    "zhongbiaojine": "中标金额",
    "zhongbiaodate": "中标日期",
    "winbiddate": "中标日期",
    "toubiaoprice": "投标报价",
    "toubiaototal": "投标总价",
    "kaibiaodate": "开标时间",
    "pingbiaodate": "评标时间",
    "zbfiledate": "招标文件获取截止时间或文件日期",
    "baomingto": "报名截止时间",
    "baomingfrom": "报名开始时间",
    "bzjamount": "保证金金额",
    "bzjmoney": "保证金金额",
    "bzjbackdate": "保证金退还日期",
    "bzjbackreason": "保证金退还原因",
    "accountno": "银行账户号（敏感信息，需脱敏）",
    "accountname": "银行账户名称",
    "bankname": "开户银行名称",
    "hetongguid": "合同GUID，关联合同主表",
    "hetongno": "合同编号",
    "hetongname": "合同名称",
    "hetongprice": "合同金额",
    "payplanamount": "付款计划金额",
    "payplandate": "计划付款日期",
    "attachguid": "附件GUID，关联附件/文件存储",
    "attachfilename": "附件文件名",
    "clientguid": "客户端/业务主体GUID，多指会员或单位侧关联键",
    "pw_guid": "评委GUID",
    "pw_name": "评委姓名",
    "pingweiguid": "评委GUID",
    "pingweiname": "评委姓名",
    "pingbiaoresult": "评标结果代码或结论",
    "mark": "得分/分值",
    "score": "得分",
    "remark": "备注说明",
    "beizhu": "备注",
    "reason": "原因说明",
    "content": "内容正文",
    "title": "标题",
    "status": "状态代码",
    "ordernum": "排序号",
    "porder": "排序序号",
    "ifnull": "是否为空标志",
    "ifenable": "是否启用（如 1 启用、0 停用）",
    "isbiangeng": "是否变更标志",
    "biangengcontent": "变更内容说明",
    "complaintno": "投诉编号",
    "complaintdate": "投诉日期",
    "objectionno": "异议编号",
    "questionno": "质疑编号",
    "reconsiderno": "复议申请编号",
    "mtrguid": "场地GUID，关联交易场地主数据",
    "mtrname": "场地名称",
    "yudingguid": "预订GUID",
    "yudingdate": "预订日期/使用时间",
    "huibireason": "回避原因",
    "huibitype": "回避类型代码",
    "certificateno": "交易证明书编号",
    "certificatedate": "证明书出具日期",
    "caigoujhno": "采购计划编号",
    "caigoujhname": "采购计划名称",
    "itemname": "采购品目/清单项名称",
    "itemcode": "品目编码",
    "itemquantity": "采购数量",
    "itemunit": "计量单位",
    "itemprice": "单价",
    "itemtotal": "合价/总价",
    "leibiecode": "类别代码",
    "leibiename": "类别名称",
    "zixingtype": "自行招标类型",
    "foresttype": "林业类型/林业标段分类代码",
    "jqxtno": "机器管选型项目编号",
    "inspectiondate": "检查日期",
    "inspectionresult": "检查结果",
    "reportno": "报告编号",
    "reportdate": "报告日期",
    "letterno": "函件编号",
    "letterdate": "函件日期",
    "letterresult": "函件处理结果",
    "yugaono": "采购预告编号",
    "yugonggaotitle": "预公告标题",
    "codetable": "代码表标识/分类归属标识，用于标识记录所属标准代码表名称（如 code_arg002），支撑多码表合一存储",
}


def load_enum_hints():
    hints = {}
    if not ENUM_MAP_PATH.exists():
        return hints
    data = json.loads(ENUM_MAP_PATH.read_text(encoding="utf-8"))
    for key, item in (data.get("fields") or {}).items():
        vals = item.get("values") or []
        codes = [str(v.get("code", "")).strip() for v in vals[:8] if v.get("code")]
        if codes:
            hints[key.lower()] = codes
    return hints


def samples_of(row, limit=5, max_len=56):
    vals = row.get("sample_data") or row.get("enum_top") or []
    out = []
    for v in vals:
        if v is None:
            continue
        t = str(v).replace("\n", " ").strip()
        if not t:
            continue
        if len(t) > max_len:
            t = t[: max_len - 3] + "..."
        out.append(t)
        if len(out) >= limit:
            break
    return out


def suf(row):
    s = samples_of(row)
    return ("（样例：" + "、".join(f'"{x}"' for x in s) + "）") if s else ""


def enum_hint(row, enum_hints):
    key = f"{row['table_name']}.{row['field_name']}".lower()
    codes = enum_hints.get(key)
    if not codes:
        fl = row["field_name"].lower()
        for k, v in enum_hints.items():
            if k.endswith("." + fl):
                codes = v
                break
    if codes:
        return "，常见取值：" + "、".join(codes[:6])
    probe = (row.get("probe_result") or "").strip()
    sub = (row.get("result_sub_type") or "").strip()
    if probe == "CODE_FIELD":
        return "，代码型字段，宜关联标准码表"
    if probe == "SUSPECT_CODE_FIELD" and sub in ("STANDARD_CODE", "TRANSLATED_CODE", "FLAG_FIELD"):
        return "，疑似标准代码/标志位字段"
    return ""


def build_comment(row, table_desc, enum_hints):
    tbl = row["table_name"]
    fn = row["field_name"]
    fl = fn.lower()
    cn = (row.get("field_name_cn") or "").strip()
    desc = (row.get("description") or "").strip()
    label = cn or desc or fn
    s = suf(row)
    eh = enum_hint(row, enum_hints)
    tdesc = table_desc.get(tbl, "业务")

    if fl in GLOBAL_FIELD_RULES:
        return f"{GLOBAL_FIELD_RULES[fl]}{eh}{s}。"

    if fl.endswith("guid") and "guid" in fl:
        base = fl.replace("guid", "")
        if base:
            return f"{label}，{base}维度业务对象全局唯一标识（GUID），用于跨表关联{eh}{s}。"
        return f"{label}，业务对象全局唯一标识（GUID），用于跨表关联{eh}{s}。"

    if fl in ("id",) or cn in ("主键", "主键id") or (cn.endswith("主键") and "guid" not in fl):
        return f"{tdesc}表主键（{label}），唯一标识记录{eh}{s}。"

    if fl in ("deleteflag", "delete_flag", "isdelete", "is_delete") or cn in ("删除标识", "删除标志", "是否删除"):
        return f"逻辑删除标志（{label}）{eh}{s}，用于软删除，避免物理删除造成数据丢失。"

    if fl.startswith("is") and len(fl) > 2 and not fl.endswith("guid"):
        return f"标志位字段（{label}），通常以 0/1 或 Y/N 表示是否{eh}{s}。"

    if fl in ("ifenable",) or cn == "是否启用":
        return f"启用状态标志（{label}，如 1 启用、0 停用）{eh}{s}。"

    if "金额" in cn or "价格" in cn or "价" in cn and any(x in fl for x in ("price", "jine", "money", "amount", "cost")):
        return f"{label}，金额/价格数值{eh}{s}。"

    if "时间" in cn or "日期" in cn or fl.endswith("time") or fl.endswith("date"):
        return f"{label}，业务时间/日期{eh}{s}，记录业务发生或操作时点。"

    if fl.endswith("code") or "代码" in cn or "编码" in cn:
        return f"{label}，业务编码字段{eh}{s}，用于关联主数据或标准码表。"

    if "name" in fl and ("名称" in cn or "姓名" in cn):
        return f"{label}，名称展示字段{eh}{s}。"

    if "no" in fl and ("编号" in cn or fl.endswith("no")):
        return f"{label}，业务编号{eh}{s}。"

    if "地址" in cn or "address" in fl:
        return f"{label}，地址信息{eh}{s}（可能含敏感信息，展示宜脱敏）。"

    if "电话" in cn or "手机" in cn or "mobile" in fl or "phone" in fl:
        return f"{label}，联系电话（敏感个人信息，使用需脱敏）{eh}{s}。"

    if "身份证" in cn or "idcard" in fl:
        return f"{label}，身份证件号（核心敏感个人信息，必须脱敏存储与展示）{eh}{s}。"

    if "人" in cn and ("user" in fl or "person" in fl or "ren" in fl):
        return f"{label}，人员/操作主体标识{eh}{s}。"

    if "content" in fl or "内容" in cn:
        return f"{label}，业务内容正文{eh}{s}。"

    if (row.get("probe_result") or "") == "CODE_FIELD":
        return f"{label}，标准代码字段，取值有限，宜维护码表翻译列{eh}{s}。"

    if (row.get("probe_result") or "") == "SUSPECT_CODE_FIELD":
        return f"{label}，疑似代码/状态字段，取值相对集中{eh}{s}。"

    if desc and len(desc) > 4 and desc != fn and desc != label:
        return f"{label}（{desc}），{tdesc}相关字段{eh}{s}。"

    return f"{label}，{tdesc}相关字段{eh}{s}。"


def main():
    payload = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    rows = payload["fields"]
    enum_hints = load_enum_hints()

    table_desc = {}
    for r in rows:
        tbl = r["table_name"]
        if tbl not in table_desc:
            cn = (r.get("table_name_cn") or "").strip()
            table_desc[tbl] = TABLE_DESC_OVERRIDE.get(tbl) or cn or tbl

    order_map = {t: i for i, t in enumerate(TABLE_ORDER)}
    rows.sort(key=lambda r: (order_map.get(r["table_name"], 99), int(r.get("position") or 0), r["field_name"]))

    lines = [
        "# 发改-公共资源服务和监管平台 — 字段语义注释",
        "",
        f"> 数据源：`{payload.get('source_name', '')}`（{payload.get('source_id', '')}）",
        "> 依据：`datasource_fields` 同步元数据 + `data_quality_results` 样例 + `code_field_enum_values` 枚举探查。",
        f"> 表数量：{len(order_map)} 张 · 字段数量：{len(rows)} 个",
        "",
        "| 序号 | 表名 | 字段名 | 字段中文名 | 字段语义注释 |",
        "|------|------|--------|------------|--------------|",
    ]
    for i, r in enumerate(rows, 1):
        cn = (r.get("field_name_cn") or "").replace("|", "\\|")
        comment = build_comment(r, table_desc, enum_hints).replace("|", "\\|")
        lines.append(f"| {i} | {r['table_name']} | {r['field_name']} | {cn} | {comment} |")

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"built {len(rows)} rows -> {OUT_MD}")

    import csv

    csv_rows = []
    for i, r in enumerate(rows, 1):
        csv_rows.append({
            "序号": i,
            "表名": r["table_name"],
            "字段名": r["field_name"],
            "字段中文名": r.get("field_name_cn") or "",
            "字段语义注释": build_comment(r, table_desc, enum_hints),
        })
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["序号", "表名", "字段名", "字段中文名", "字段语义注释"])
        w.writeheader()
        w.writerows(csv_rows)
    print(f"csv -> {OUT_CSV}")

    try:
        import pandas as pd

        df = pd.DataFrame(csv_rows)
        with pd.ExcelWriter(OUT_XLSX, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="字段语义注释", index=False)
            ws = writer.sheets["字段语义注释"]
            for col, w in zip("ABCDE", [8, 28, 22, 18, 90]):
                ws.column_dimensions[col].width = w
        print(f"excel -> {OUT_XLSX}")
    except Exception as e:
        print(f"excel skip: {e}")


if __name__ == "__main__":
    main()
