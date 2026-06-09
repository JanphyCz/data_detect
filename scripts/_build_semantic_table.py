# -*- coding: utf-8 -*-
"""Build semantic annotations from exported JSON (data-driven)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = ROOT / "output" / "_semantic_export_17tables.json"
OUT_MD = ROOT / "output" / "_semantic_annotation_17tables.md"

TABLE_ORDER = [
    "zs_cpi_structure", "yj_warn_data", "wj_selecter_manage", "wj_question_manage",
    "wj_question", "wj_noanonymity", "wj_jgjc_pricerecord", "wj_jgjc_jldw_fl",
    "wj_jgjc_jczbml", "wj_jgjc_jcsp", "wj_jgjc_jcpz", "wj_jgjc_jcpl",
    "wj_jgjc_jcbggl", "wj_jgjc_gj_extend_field", "wj_jgjc_ggdj", "wj_jgjc_exeno",
    "wj_jgjc_collectiontask_shoplist",
    "screen_production_electric_set",
]

TABLE_DESC = {
    "zs_cpi_structure": "CPI/指数分类树结构配置",
    "yj_warn_data": "价格监测预警结果数据",
    "wj_selecter_manage": "问卷题目选项管理",
    "wj_question_manage": "问卷管理",
    "wj_question": "问卷题目明细",
    "wj_noanonymity": "非匿名调查填报关联",
    "wj_jgjc_pricerecord": "价格监测采价记录",
    "wj_jgjc_jldw_fl": "计量单位分类",
    "wj_jgjc_jczbml": "监测指标目录",
    "wj_jgjc_jcsp": "监测商品主数据",
    "wj_jgjc_jcpz": "监测品种配置",
    "wj_jgjc_jcpl": "监测品类目录",
    "wj_jgjc_jcbggl": "监测报告管理",
    "wj_jgjc_gj_extend_field": "国家层扩展字段定义",
    "wj_jgjc_ggdj": "规格等级主数据",
    "wj_jgjc_exeno": "监测期号主数据",
    "wj_jgjc_collectiontask_shoplist": "监测站点任务发布与审核",
    "screen_production_electric_set": "大屏生产资料电力商品展示配置",
}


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


# field_name -> comment builder fragment (uses label/cn from row)
FIELD_RULES = {
    # zs_cpi_structure
    ("zs_cpi_structure", "name"): "指数分类节点名称，描述CPI等指数体系的层级条目（如八大类居民消费价格指数）",
    ("zs_cpi_structure", "parent_id"): "父节点主键，构建指数分类树形层级关系",
    ("zs_cpi_structure", "level"): "树节点层级深度，标识分类在指数结构中的级别",
    ("zs_cpi_structure", "is_delete"): "逻辑删除标志，用于软删除指数结构节点",
    ("zs_cpi_structure", "porder"): "同级节点排序序号，控制展示与计算顺序",
    ("zs_cpi_structure", "source_type"): "数据来源范围标识（0安徽、1全国），区分地方与全国指数结构",
    ("zs_cpi_structure", "report_type"): "指数/报表类型标识（如 cpi、ppi、ipi、sysgen），区分导入与生成的指数体系",
    # yj_warn_data
    ("yj_warn_data", "trade_code"): "监测商品编码，关联监测商品主数据（如 JCSP 编码）",
    ("yj_warn_data", "trade_name"): "监测商品名称，与商品编码配套展示",
    ("yj_warn_data", "area_code"): "行政区划编码，标识预警所属地区",
    ("yj_warn_data", "area"): "行政区划名称，与地区编码配套",
    ("yj_warn_data", "unit_measure"): "计量单位（如 元/公斤），说明价格度量口径",
    ("yj_warn_data", "current"): "本期价格数值，触发预警的当前采价",
    ("yj_warn_data", "last"): "上期价格，用于环比计算",
    ("yj_warn_data", "contemp"): "同期价格，用于同比计算",
    ("yj_warn_data", "ring_ratio"): "环比涨跌幅（%），预警核心判定指标之一",
    ("yj_warn_data", "year_on_year"): "同比涨跌幅（%）",
    ("yj_warn_data", "highest"): "统计周期内最高价",
    ("yj_warn_data", "lowest"): "统计周期内最低价",
    ("yj_warn_data", "warn_info"): "预警信息文本，描述涨跌幅异常说明（如“猪肉全国均价累计上涨3.81%”）",
    ("yj_warn_data", "task_code"): "关联采集任务编码",
    ("yj_warn_data", "task_name"): "关联采集任务名称",
    ("yj_warn_data", "issue"): "预警发布期次/日期（如期号 YYYYMMDD）",
    ("yj_warn_data", "warn_type"): "预警类型代码（如 0101、0102）",
    ("yj_warn_data", "warn_level"): "预警等级代码（如 03）",
    ("yj_warn_data", "warn_time"): "预警生成时间",
    ("yj_warn_data", "enable_status"): "停用状态，控制预警记录是否生效",
    ("yj_warn_data", "deleteflag"): "删除标识（如 0 未删除），逻辑删除标志",
    ("yj_warn_data", "ring_exeno"): "上期期号，用于环比计算的对比周期",
    ("yj_warn_data", "reason"): "预警新增/取消原因说明",
    ("yj_warn_data", "know_status"): "知晓状态（0 未知晓、1 已知晓）",
    ("yj_warn_data", "is_send_message"): "是否已发送短信通知",
    ("yj_warn_data", "warn_close_date"): "预警关闭时间",
    ("yj_warn_data", "warn_close_days"): "预警关闭天数",
    # questionnaire
    ("wj_question", "questionnaireid"): "所属问卷ID，关联问卷主表",
    ("wj_question", "subject"): "题目内容/题干文本",
    ("wj_question", "types"): "题目类型代码（如单选、多选等类型编号）",
    ("wj_question", "orders"): "题目在问卷中的排序序号",
    ("wj_selecter_manage", "content"): "问卷题目选项内容文本",
    ("wj_selecter_manage", "contentcode"): "问卷题目选项内容编码",
    ("wj_selecter_manage", "questionid"): "关联题目ID",
    # wj_jgjc master data common
    ("wj_jgjc_jcsp", "code"): "监测商品业务编码（如 JCSP02808），商品主键代码",
    ("wj_jgjc_jcsp", "varietycode"): "监测品种代码，关联品种表 wj_jgjc_jcpz",
    ("wj_jgjc_jcsp", "classcode"): "监测品类代码，关联品类表 wj_jgjc_jcpl",
    ("wj_jgjc_jcsp", "standardcode"): "规格等级代码，关联 wj_jgjc_ggdj",
    ("wj_jgjc_jcsp", "unitcode"): "计量单位代码，关联 wj_jgjc_jldw_fl",
    ("wj_jgjc_jcsp", "targetcode"): "监测指标代码，关联 wj_jgjc_jczbml",
    ("wj_jgjc_jcsp", "tbup"): "同比上限阈值，用于异常/预警规则",
    ("wj_jgjc_jcsp", "tbdown"): "同比下限阈值",
    ("wj_jgjc_jcsp", "hbup"): "环比上限阈值",
    ("wj_jgjc_jcsp", "hbdown"): "环比下限阈值",
    ("wj_jgjc_jcsp", "weighting"): "加权标志（1 加权、0 不加权），影响指数汇总方式",
    ("wj_jgjc_jcsp", "summarymethod"): "汇总方式代码",
    ("wj_jgjc_jcsp", "isconverted"): "是否换算单位",
    ("wj_jgjc_jcsp", "converted_quantity"): "换算乘数（如 1000），用于单位折算",
    ("wj_jgjc_pricerecord", "thisprice"): "本期填报价格，价格监测核心业务度量",
    ("wj_jgjc_pricerecord", "lastprice"): "上期价格，用于环比",
    ("wj_jgjc_pricerecord", "lastyearprice"): "去年同期价格，用于同比",
    ("wj_jgjc_collectiontask_shoplist", "day_task_id"): "日任务复合ID（期号--任务代码），关联日度采集任务",
    ("wj_jgjc_collectiontask_shoplist", "return_reason"): "退回原因（如“请核实价格”“价格错误”）",
    ("wj_jgjc_collectiontask_shoplist", "max_state_id"): "退回前流程到达的最后状态位",
    ("wj_jgjc_collectiontask_shoplist", "first_import_comp"): "第一个填报单位代码",
    ("wj_jgjc_collectiontask_shoplist", "first_is_point"): "第一个填报单位是否为监测点（1 是）",
    ("wj_jgjc_collectiontask_shoplist", "is_country_back"): "是否为国家退回（0 否、1 是）",
    ("wj_jgjc_gj_extend_field", "fieldcode"): "扩展字段代码",
    ("wj_jgjc_gj_extend_field", "fieldname"): "扩展字段名称",
    ("wj_jgjc_exeno", "exeno_type"): "期号类型（day/tenday/month/quarter/halfyear/year）",
    ("wj_jgjc_exeno", "exeno"): "期号值（如日度 YYYYMMDD、月度 YYYYMM）",
    # screen_production_electric_set
    ("screen_production_electric_set", "electric_name"): "电力监测项名称，用于大屏展示维度（如 电价、电量）",
    ("screen_production_electric_set", "electric_type"): "电力项类型标识（如 0/1），区分电价、电量等不同展示指标",
    ("screen_production_electric_set", "good_code"): "关联价格监测商品编码（如 JCSP-xxxxx），绑定采价商品主数据",
    ("screen_production_electric_set", "good_name"): "关联监测商品名称，用于大屏展示",
    ("screen_production_electric_set", "unitname"): "计量单位名称（如 元/千瓦时、万千瓦时），说明该电力项度量口径",
    ("screen_production_electric_set", "unit"): "计量单位编码，关联计量单位主数据",
    ("screen_production_electric_set", "electric_type_id"): "电力类型配置记录ID，关联电力类型主数据",
    ("screen_production_electric_set", "target_name"): "监测指标/站点展示名称（如 重点企业 110kv）",
    ("screen_production_electric_set", "target_code"): "监测指标或监测站点代码（如 JCZD01121），用于取数关联",
    ("screen_production_electric_set", "porder"): "大屏展示排序序号，控制电力商品项显示顺序",
    ("screen_production_electric_set", "delete_flag"): "逻辑删除标志（如 0 未删除、1 已删除）",
    ("screen_production_electric_set", "is_company"): "是否重点企业电量类商品（如 1 是），用于大屏分类展示",
}


def build_comment(row):
    tbl = row["table_name"]
    fn = row["field_name"]
    fl = fn.lower()
    cn = (row.get("field_name_cn") or "").strip()
    desc = (row.get("description") or "").strip()
    label = cn or desc or fn
    probe = (row.get("probe_result") or "").strip()
    s = suf(row)

    key = (tbl, fn)
    if key in FIELD_RULES:
        return f"{FIELD_RULES[key]}{s}。"

    if fl in ("id",) or cn in ("主键", "主键id") or cn.endswith("主键"):
        return f"{TABLE_DESC.get(tbl, '业务')}表主键（{label}），唯一标识记录{s}。"

    if fl in ("deleteflag", "delete_flag") or cn in ("删除标识", "删除标志", "是否删除"):
        return f"逻辑删除标志（{label}）{s}，用于软删除，避免物理删除造成数据丢失。"

    if fl == "ifenable" or cn == "是否启用":
        return f"启用状态标志（{label}，如 1 启用、0 停用）{s}。"

    if fl == "exeno" and tbl != "wj_jgjc_collectiontask_shoplist":
        return f"{label}，监测统计期次编号{s}。"

    if "exeno" == fl:
        return f"{label}，监测期号{s}，标识采价统计周期。"

    if fl in ("taskcode", "taskid", "task_code"):
        return f"{label}，采集任务编码{s}。"

    if fl == "taskname" or fl == "task_name":
        return f"{label}，采集任务名称{s}。"

    if fl == "stationcode":
        return f"{label}，监测站点编码{s}。"

    if fl == "stationname":
        return f"{label}，监测站点名称{s}。"

    if fl.endswith("code") and "代码" in cn or "编码" in cn:
        return f"{label}，业务编码字段{s}，用于关联对应主数据/码表。"

    if "name" in fl and ("名称" in cn or "姓名" in cn):
        return f"{label}，名称展示字段{s}。"

    if "时间" in cn or "日期" in cn or fl.endswith("time") or fl.endswith("date"):
        return f"{label}，业务时间/日期{s}，记录操作或统计时点。"

    if "price" in fl or ("价格" in cn and tbl != "yj_warn_data"):
        return f"{label}，价格数值{s}。"

    if fl == "state_id":
        return f"{label}，审核流程状态码{s}（如 0/31/32）。"

    if fl == "state_name":
        return f"{label}，流程状态名称{s}。"

    if "人" in cn and ("user" in fl or "person" in fl):
        return f"{label}，操作人员/账号标识{s}。"

    if fl == "channel" or cn == "归口":
        return f"{label}，归口/渠道编码{s}。"

    if desc and len(desc) > 4 and desc != fn and desc != label:
        return f"{label}（{desc}），{TABLE_DESC.get(tbl, '业务')}相关字段{s}。"

    if probe == "CODE_FIELD":
        return f"{label}，代码型字段，取值有限，宜关联标准码表维护{s}。"

    return f"{label}，{TABLE_DESC.get(tbl, '业务')}相关字段{s}。"


def main():
    rows = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    order_map = {t: i for i, t in enumerate(TABLE_ORDER)}
    rows.sort(key=lambda r: (order_map.get(r["table_name"], 99), int(r.get("position") or 0), r["field_name"]))

    lines = [
        "# 18张表字段语义注释",
        "",
        "> 数据来源：`datasource_fields` 同步元数据 + `data_quality_results` 样例 + `code_field_enum_values` 枚举。",
        "",
        "| 序号 | 表名 | 字段名 | 字段中文名 | 字段语义注释 |",
        "|------|------|--------|------------|--------------|",
    ]
    for i, r in enumerate(rows, 1):
        cn = (r.get("field_name_cn") or "").replace("|", "\\|")
        comment = build_comment(r).replace("|", "\\|")
        lines.append(f"| {i} | {r['table_name']} | {r['field_name']} | {cn} | {comment} |")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"built {len(rows)} rows -> {OUT_MD}")


if __name__ == "__main__":
    main()
