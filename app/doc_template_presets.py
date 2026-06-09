"""文件解析模板预置定义（Schema v2：common + specific）。"""

import copy
import json
import re


DOC_NUMBER_PATTERN = r'([\u4e00-\u9fff\w（）()]+[〔\[]?\d{4}[〕\]]?\d+号)'
DATE_PATTERN = r'(\d{4}年\d{1,2}月\d{1,2}日)'


PROJECT_PROPOSAL_REPLY_SCHEMA = {
    'label': '项目建议书批复',
    'schema_version': 2,
    'common': {
        'doc_number': {'type': 'string', 'required': True, 'label': '批复文号'},
        'doc_title': {'type': 'string', 'required': True, 'label': '文件标题'},
        'issuing_unit': {'type': 'string', 'required': True, 'label': '发文单位'},
        'approval_date': {'type': 'date', 'required': True, 'label': '批复日期'},
        'recipient': {'type': 'string', 'required': True, 'label': '主送单位'},
        'project_code': {'type': 'string', 'required': False, 'label': '项目代码'},
        'project_name': {'type': 'string', 'required': True, 'label': '项目名称'},
        'project_unit': {'type': 'string', 'required': True, 'label': '项目单位'},
        'cc_units': {'type': 'list[string]', 'required': False, 'label': '抄送单位'},
    },
    'specific': {
        'suggested_scale': {'type': 'string', 'required': False, 'label': '建议建设规模'},
        'estimated_investment': {'type': 'decimal', 'required': False, 'label': '估算总投资（万元）'},
        'compilation_unit': {'type': 'string', 'required': False, 'label': '编制单位'},
        'construction_period': {'type': 'string', 'required': False, 'label': '预计建设工期'},
        'main_content': {'type': 'text', 'required': False, 'label': '主要建设内容'},
        'is_approval_agreed': {'type': 'string', 'required': False, 'label': '是否同意批复事项'},
        'total_investment': {
            'type': 'decimal',
            'required': False,
            'label': '项目总投资/项目总投资及资金来源/项目投资估算及资金来源',
        },
        'fund_sources': {
            'type': 'text',
            'required': False,
            'label': '资金来源/项目总投资及资金来源/项目投资估算及资金来源',
        },
        'construction_location': {'type': 'string', 'required': False, 'label': '项目建设地点'},
        'next_stage_requirements': {'type': 'text', 'required': False, 'label': '下一阶段工作要求'},
        'validity_period': {'type': 'string', 'required': False, 'label': '批复有效期限'},
        'publication_date': {'type': 'date', 'required': False, 'label': '批复印发日期'},
    },
}


_STOP_COMMON = ['抄送', '附件', '特此批复', '此复']

PROJECT_PROPOSAL_REPLY_MATCH_CONFIG = {
    'positive': ['项目建议书', '建议书批复', '项目建议书的批复'],
    'negative': ['竣工验收', '立项批复', '可行性研究批复'],
    'title_patterns': [r'项目建议书.{0,30}批复', r'关于.+项目建议书'],
    'priority': 30,
}

PROJECT_PROPOSAL_REPLY_EXTRACTION_RULES = {
    'schema_version': 3,
    '_match_config': PROJECT_PROPOSAL_REPLY_MATCH_CONFIG,
    'fields': {
        'doc_number': {
            'strategies': [
                {'type': 'regex', 'pattern': DOC_NUMBER_PATTERN, 'region': 'header'},
                {'type': 'regex', 'pattern': DOC_NUMBER_PATTERN, 'region': 'full'},
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'doc_title': {
            'strategies': [
                {'type': 'regex', 'pattern': r'关于.{2,100}?项目建议书.{0,25}批复', 'region': 'header'},
                {'type': 'regex', 'pattern': r'.{2,120}?项目建议书.{0,20}批复', 'region': 'header'},
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'issuing_unit': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['发文机关', '印发机关', '批复机关'],
                    'region': 'header',
                    'max_len': 100,
                    'stop_at': _STOP_COMMON,
                },
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'approval_date': {
            'strategies': [
                {'type': 'near_keyword', 'anchors': '批复', 'max_len': 60, 'region': 'header'},
                {'type': 'regex', 'pattern': DATE_PATTERN, 'region': 'header'},
            ],
            'post_process': ['normalize_date'],
        },
        'recipient': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['主送', '主送：', '主送:'],
                    'region': 'header',
                    'max_len': 200,
                    'stop_at': ['抄送', '\n\n'],
                },
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'project_code': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['项目代码', '项目代码：', '项目代码:'],
                    'max_len': 80,
                    'stop_at': ['\n'],
                },
            ],
        },
        'project_name': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['项目名称', '项目名称：', '项目名称:'],
                    'max_len': 200,
                    'stop_at': ['\n'],
                },
                {'type': 'anchor_line', 'anchors': ['项目名称', '项目名称：']},
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'project_unit': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['项目单位', '建设单位', '项目法人'],
                    'max_len': 200,
                    'stop_at': ['\n'],
                },
            ],
        },
        'cc_units': {
            'strategies': [
                {'type': 'anchor', 'anchors': ['抄送', '抄送：'], 'max_len': 400, 'stop_at': ['附件']},
            ],
        },
        'suggested_scale': {
            'strategies': [
                {'type': 'anchor', 'anchors': ['建设规模', '建设内容和规模'], 'max_len': 400},
            ],
        },
        'estimated_investment': {
            'strategies': [
                {'type': 'regex', 'pattern': r'估算总投资[^0-9]{0,20}([\d.,]+)\s*万元', 'region': 'full'},
            ],
            'post_process': ['extract_number'],
        },
        'compilation_unit': {
            'strategies': [{'type': 'anchor', 'anchors': ['编制单位'], 'max_len': 200}],
        },
        'construction_period': {
            'strategies': [{'type': 'anchor', 'anchors': ['建设工期', '工期'], 'max_len': 120}],
        },
        'main_content': {
            'strategies': [
                {'type': 'anchor', 'anchors': ['主要建设内容', '建设内容'], 'max_len': 2000, 'stop_at': _STOP_COMMON},
            ],
        },
        'is_approval_agreed': {
            'strategies': [
                {'type': 'regex', 'pattern': r'(同意|原则同意|予以批复)', 'region': 'header'},
            ],
        },
        'total_investment': {
            'strategies': [
                {'type': 'regex', 'pattern': r'项目总投资[^0-9]{0,20}([\d.,]+)\s*万元'},
            ],
            'post_process': ['extract_number'],
        },
        'fund_sources': {
            'strategies': [{'type': 'anchor', 'anchors': ['资金来源'], 'max_len': 600}],
        },
        'construction_location': {
            'strategies': [{'type': 'anchor', 'anchors': ['建设地点', '项目地点'], 'max_len': 200}],
        },
        'next_stage_requirements': {
            'strategies': [{'type': 'anchor', 'anchors': ['下一阶段', '下一步'], 'max_len': 800}],
        },
        'validity_period': {
            'strategies': [{'type': 'anchor', 'anchors': ['有效期限', '有效期'], 'max_len': 120}],
        },
        'publication_date': {
            'strategies': [
                {'type': 'near_keyword', 'anchors': '印发', 'max_len': 40, 'region': 'header'},
                {'type': 'regex', 'pattern': DATE_PATTERN, 'region': 'full'},
            ],
            'post_process': ['normalize_date'],
        },
    },
}

PROJECT_APPROVAL_MATCH_CONFIG = {
    'positive': ['立项', '立项批复', '关于.*立项'],
    'negative': ['项目建议书', '竣工验收', '可行性研究报告批复'],
    'title_patterns': [r'立项.{0,15}批复', r'关于.+立项'],
    'priority': 20,
}

PROJECT_APPROVAL_EXTRACTION_RULES = {
    'schema_version': 3,
    '_match_config': PROJECT_APPROVAL_MATCH_CONFIG,
    'fields': {
        'doc_title': {
            'strategies': [
                {'type': 'regex', 'pattern': r'关于.{2,80}?(?:立项|建设).{0,15}批复', 'region': 'header'},
                {'type': 'regex', 'pattern': r'.{2,80}?(?:立项|建设).{0,10}批复', 'region': 'header'},
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'project_name': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['项目名称', '项目名称：', '项目名称:'],
                    'max_len': 200,
                    'stop_at': ['\n'],
                },
            ],
        },
        'approval_no': {
            'strategies': [
                {'type': 'regex', 'pattern': DOC_NUMBER_PATTERN, 'region': 'header'},
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'approval_date': {
            'strategies': [
                {'type': 'near_keyword', 'anchors': '批复', 'max_len': 50, 'region': 'header'},
                {'type': 'regex', 'pattern': DATE_PATTERN, 'region': 'header'},
            ],
            'post_process': ['normalize_date'],
        },
        'approval_org': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['批复机关', '发文机关', '发展和改革委员会', '发改委'],
                    'region': 'header',
                    'max_len': 80,
                },
            ],
        },
        'total_investment': {
            'strategies': [
                {'type': 'regex', 'pattern': r'总投资[^0-9]{0,15}([\d.,]+)\s*万元'},
            ],
            'post_process': ['extract_number'],
        },
    },
}

COMPLETION_ACCEPTANCE_MATCH_CONFIG = {
    'positive': ['竣工验收', '竣工', '验收批复'],
    'negative': ['项目建议书', '立项批复', '可行性研究'],
    'title_patterns': [r'竣工.{0,15}验收', r'竣工验收.{0,10}批复'],
    'priority': 25,
}

COMPLETION_ACCEPTANCE_EXTRACTION_RULES = {
    'schema_version': 3,
    '_match_config': COMPLETION_ACCEPTANCE_MATCH_CONFIG,
    'fields': {
        'doc_title': {
            'strategies': [
                {'type': 'regex', 'pattern': r'.{2,80}?竣工.{0,15}验收.{0,10}批复', 'region': 'header'},
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'project_name': {
            'strategies': [
                {
                    'type': 'anchor',
                    'anchors': ['项目名称', '项目名称：'],
                    'max_len': 200,
                    'stop_at': ['\n'],
                },
            ],
        },
        'acceptance_no': {
            'strategies': [
                {'type': 'regex', 'pattern': DOC_NUMBER_PATTERN, 'region': 'header'},
            ],
        },
        'acceptance_date': {
            'strategies': [
                {'type': 'near_keyword', 'anchors': '验收', 'max_len': 50, 'region': 'header'},
                {'type': 'regex', 'pattern': DATE_PATTERN, 'region': 'header'},
            ],
            'post_process': ['normalize_date'],
        },
        'construction_unit': {
            'strategies': [
                {'type': 'anchor', 'anchors': ['建设单位', '项目单位'], 'max_len': 200},
            ],
        },
    },
}


def schema_groups_to_field_list(schema_def):
    """将 common/specific 转为抽取引擎使用的扁平字段列表。"""
    if not isinstance(schema_def, dict):
        return []
    if isinstance(schema_def.get('fields'), list):
        return schema_def['fields']

    items = []
    for group_key in ('common', 'specific'):
        group = schema_def.get(group_key)
        if not isinstance(group, dict):
            continue
        for code, meta in group.items():
            if not isinstance(meta, dict):
                continue
            items.append({
                'code': code,
                'name': meta.get('label') or code,
                'type': meta.get('type') or 'string',
                'required': bool(meta.get('required')),
                'group': group_key,
            })
    return items


def normalize_template_schema(raw_schema):
    """统一模板 Schema：支持 v2 对象、扁平数组。"""
    if raw_schema is None:
        return {'schema_version': 1, 'fields': []}
    if isinstance(raw_schema, str):
        try:
            raw_schema = json.loads(raw_schema)
        except Exception:
            return {'schema_version': 1, 'fields': []}
    if isinstance(raw_schema, list):
        return {'schema_version': 1, 'fields': raw_schema}
    if isinstance(raw_schema, dict):
        if raw_schema.get('common') or raw_schema.get('specific'):
            out = copy.deepcopy(raw_schema)
            out.setdefault('schema_version', 2)
            out['fields'] = schema_groups_to_field_list(out)
            return out
        if isinstance(raw_schema.get('fields'), list):
            return raw_schema
    return {'schema_version': 1, 'fields': []}


def group_extracted_fields(flat_fields, schema_def):
    """按 common/specific 分组抽取结果。"""
    schema_def = normalize_template_schema(schema_def)
    grouped = {'common': {}, 'specific': {}}
    if int(schema_def.get('schema_version') or 1) < 2:
        return {'fields': flat_fields or {}, 'common': {}, 'specific': {}}

    field_group_map = {}
    for item in schema_def.get('fields') or []:
        if isinstance(item, dict) and item.get('code'):
            field_group_map[item['code']] = item.get('group') or 'specific'

    for code, value in (flat_fields or {}).items():
        group = field_group_map.get(code) or 'specific'
        grouped[group][code] = value
    return {
        'label': schema_def.get('label'),
        'fields': flat_fields or {},
        'common': grouped['common'],
        'specific': grouped['specific'],
    }


def template_display_label(tpl_dict):
    """模板中文展示名：优先 category，其次 template_name。"""
    if not isinstance(tpl_dict, dict) or not tpl_dict:
        return '未匹配'
    return (
        str(tpl_dict.get('category') or '').strip()
        or str(tpl_dict.get('template_name') or '').strip()
        or str(tpl_dict.get('template_code') or '').strip()
        or '未知模板'
    )


def build_project_proposal_reply_template():
    schema = copy.deepcopy(PROJECT_PROPOSAL_REPLY_SCHEMA)
    return {
        'template_code': 'project_proposal_reply',
        'template_name': '项目建议书批复',
        'category': '项目建议书批复',
        'label': schema['label'],
        'version': 3,
        'keywords': ['项目建议书', '建议书批复', '项目建议书的批复'],
        'match_config': copy.deepcopy(PROJECT_PROPOSAL_REPLY_MATCH_CONFIG),
        'field_schema': schema,
        'extraction_rules': copy.deepcopy(PROJECT_PROPOSAL_REPLY_EXTRACTION_RULES),
        'description': '系统预置：项目建议书批复 v3（增强匹配与字段抽取）',
    }


DEFAULT_TABLE_COLUMN_ALIASES = {
    'seq': ['序号', '序', 'no', 'no.'],
    'section': ['条号', '章节号', '章节编号', '条目编号'],
    'identifier': ['标识符', '编码', '字段标识', 'element id', '数据元标识符'],
    'name': ['数据元名称', '名称', '中文名称', '中文名'],
    'definition': ['定义', '含义', '说明', '业务定义'],
    'english_name': ['英文名称', '英文名', 'english name', '数据元英文名称'],
    'data_type': ['数据类型', '类型', '数据元类型'],
    'format': ['数据格式', '格式', '表示格式'],
    'value_range': ['值域', '取值范围', '允许值'],
    'unit': ['计量单位', '单位', '数据单位', '度量单位'],
    'constraint': ['约束条件', '约束', '必选条件', '可必选性'],
    'remark': ['备注', '说明性注释', '注释'],
}

STANDARD_DATA_ELEMENT_CANONICAL = [
    'seq',
    'section',
    'identifier',
    'name',
    'definition',
    'english_name',
    'data_type',
    'format',
    'value_range',
    'unit',
    'constraint',
    'remark',
]

STANDARD_DATA_ELEMENT_REGISTRY_SCHEMA = {
    'label': '标准附录数据元表',
    'schema_version': 3,
    'extraction_mode': 'table_registry',
    'document_profile': {
        'appendix_table_title_pattern': r'表\s*[A-Za-z]?\d*(?:\.\d+)*\s*.+?数据元',
        'prefer_appendix_only': True,
        'extract_strategy': 'llm',
        'llm_element_patterns': (
            '支持表格式附录（列名不固定）与段落式数据元'
            '（如「7.2.7 电流」+ 中文名称/定义/英文名称/数据类型/数据格式/数据单位/值域/约束条件/备注）'
        ),
    },
    'table_columns': {
        'canonical': list(STANDARD_DATA_ELEMENT_CANONICAL),
        'aliases': copy.deepcopy(DEFAULT_TABLE_COLUMN_ALIASES),
    },
    'common': {
        'standard_code': {
            'type': 'string',
            'required': False,
            'label': '标准编号',
        },
        'standard_title': {
            'type': 'string',
            'required': False,
            'label': '标准名称',
        },
    },
    'specific': {},
}

STANDARD_DATA_ELEMENT_MATCH_CONFIG = {
    'positive': [
        '数据元',
        '固定污染源',
        'DB36',
        '1499',
        '工业环保',
        '基础数据元',
    ],
    'negative': [
        '项目建议书',
        '立项批复',
        '竣工验收',
        '标准体系',
        '标准目录',
        'JGJT',
        '用途分类',
        '建设工程交易',
    ],
    'title_patterns': [r'固定污染源', r'数据元'],
    'priority': 40,
}

STANDARD_DATA_ELEMENT_EXTRACTION_RULES = {
    'schema_version': 3,
    '_match_config': STANDARD_DATA_ELEMENT_MATCH_CONFIG,
    'fields': {
        'standard_code': {
            'strategies': [
                {'type': 'regex', 'pattern': r'(DB\d+/T\s*\d+[-—]\d+)', 'region': 'header'},
                {'type': 'regex', 'pattern': r'(DB\d+\s*\d+[-—]\d+)', 'region': 'header'},
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
        'standard_title': {
            'strategies': [
                {
                    'type': 'regex',
                    'pattern': r'[《<]([^》>]+?固定污染源[^》>]*?数据元[^》>]*)[》>]',
                    'region': 'header',
                },
            ],
            'post_process': ['strip', 'collapse_ws'],
        },
    },
}


def get_extraction_mode(schema_or_template):
    """返回 form | table_registry。"""
    if isinstance(schema_or_template, dict) and schema_or_template.get('field_schema') is not None:
        schema_or_template = schema_or_template.get('field_schema')
    norm = normalize_template_schema(schema_or_template)
    mode = str(norm.get('extraction_mode') or 'form').strip().lower()
    return mode if mode in ('table_registry', 'form') else 'form'


def get_table_extract_strategy(schema_or_template, cfg=None) -> str:
    """返回 table_registry 抽取策略：llm | rule | hybrid。"""
    template_code = ''
    if isinstance(schema_or_template, dict):
        template_code = str(schema_or_template.get('template_code') or '').strip()
        inner = schema_or_template.get('field_schema')
        if inner is not None:
            schema_or_template = inner
    norm = normalize_template_schema(schema_or_template)
    profile = norm.get('document_profile') if isinstance(norm.get('document_profile'), dict) else {}
    strategy = str(profile.get('extract_strategy') or '').strip().lower()
    if strategy in ('llm', 'rule', 'hybrid'):
        return strategy
    if template_code == 'standard_data_element_registry':
        return 'llm'
    if cfg is not None:
        fallback = str(cfg.get('DOC_TABLE_EXTRACT_STRATEGY') or '').strip().lower()
        if fallback in ('llm', 'rule', 'hybrid'):
            return fallback
    return 'rule'


def get_table_column_config(schema_or_template):
    template_code = ''
    if isinstance(schema_or_template, dict):
        template_code = str(schema_or_template.get('template_code') or '').strip()
    norm = normalize_template_schema(
        schema_or_template.get('field_schema')
        if isinstance(schema_or_template, dict) and 'field_schema' in schema_or_template
        else schema_or_template
    )
    tc = norm.get('table_columns') if isinstance(norm.get('table_columns'), dict) else {}
    canonical = tc.get('canonical') or list(DEFAULT_TABLE_COLUMN_ALIASES.keys())
    aliases = tc.get('aliases') if isinstance(tc.get('aliases'), dict) else DEFAULT_TABLE_COLUMN_ALIASES
    # 库内预置模板可能未升级到含 english_name 的 schema，抽取时强制使用最新列定义
    if template_code == 'standard_data_element_registry':
        canonical = list(STANDARD_DATA_ELEMENT_CANONICAL)
        aliases = copy.deepcopy(DEFAULT_TABLE_COLUMN_ALIASES)
    profile = norm.get('document_profile') if isinstance(norm.get('document_profile'), dict) else {}
    return {
        'canonical': list(canonical),
        'aliases': aliases,
        'document_profile': profile,
    }


def build_standard_data_element_registry_template():
    schema = copy.deepcopy(STANDARD_DATA_ELEMENT_REGISTRY_SCHEMA)
    return {
        'template_code': 'standard_data_element_registry',
        'template_name': '标准附录数据元表',
        'category': '标准附录数据元表',
        'label': schema['label'],
        'version': 3,
        'keywords': ['数据元', '固定污染源', 'DB36', '1499', '基础数据元'],
        'match_config': copy.deepcopy(STANDARD_DATA_ELEMENT_MATCH_CONFIG),
        'field_schema': schema,
        'extraction_rules': copy.deepcopy(STANDARD_DATA_ELEMENT_EXTRACTION_RULES),
        'description': '系统预置：标准/规范 PDF 附录「表X.X …数据元」通用表格抽取',
    }
