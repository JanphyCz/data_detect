import csv
import json
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from io import StringIO
from pathlib import Path

from flask import Response, current_app, g, jsonify, request, stream_with_context
from sqlalchemy import and_, func, inspect, or_, text

from app.data_connector import DataSourceConnector
from app.llm_model_utils import build_thinking_extra, is_kimi_k2_thinking_model
from app.models import (
    AiAgentPromptAsset,
    AiAgentPromptInvocationLog,
    AiAgentPromptPublishRecord,
    AiAgentPromptTestLog,
    AiAgentProvider,
    AiConfigRelease,
    AiAskAttachment,
    AiAskAgentMemoryBlock,
    AiAskAgentPlanStep,
    AiAskAgentRetrievalHit,
    AiAskGraphSnapshot,
    AiAskMessage,
    AiAskResult,
    AiAskResultEvidence,
    AiAskSession,
    AiAskSkill,
    AiAskSkillProviderBinding,
    AiAskSkillArtifact,
    AiAskSkillRun,
    AiAskSkillRunStep,
    AiAskSkillStep,
    AiAskTask,
    AiProviderInvocationLog,
    CodeFieldEnumValue,
    CodeFieldProbeResult,
    DataQualityResult,
    DataSource,
    DataSourceField,
    DataSourceFieldDistinctValue,
    DataSourceTable,
    SensitiveFieldDetection,
    StandardCodeItem,
    StandardCodeInfo,
    TableLevelProbeResult,
    beijing_now,
    db,
    parse_json_field,
)

_AGENT_DEBUG_LOG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'debug-aee0a6.log')


def _agent_debug_log(hypothesis_id, location, message, data=None):
    # #region agent log
    try:
        row = {
            'sessionId': 'aee0a6',
            'hypothesisId': hypothesis_id,
            'location': location,
            'message': message,
            'data': data if isinstance(data, dict) else {},
            'timestamp': int(time.time() * 1000),
        }
        with open(_AGENT_DEBUG_LOG_PATH, 'a', encoding='utf-8') as fp:
            fp.write(json.dumps(row, ensure_ascii=False) + '\n')
    except Exception:
        pass
    # #endregion


class AiAskHandler:
    def __init__(
        self,
        *,
        generate_id_fn,
        safe_str_fn,
        json_dumps_fn,
        app_logger,
        run_async_fn,
        call_openai_chat_fn=None,
        call_openai_chat_stream_fn=None,
        ai_enabled=False,
        ai_api_key='',
        ai_model='',
        ai_openai_url='',
        ai_timeout_sec=1500,
        ai_max_tokens=2000,
        ai_temperature=0.0,
        ai_response_format='markdown',
        ai_input_max_chars=12000,
        ai_markdown_max_chars=32000,
        ai_summary_max_chars=4000,
        ai_context_max_messages=20,
        ai_context_max_chars=60000,
        dify_timeout_sec=1200,
        dify_retry_count=1,
    ):
        self._generate_id = generate_id_fn
        self._safe_str = safe_str_fn
        self._json_dumps = json_dumps_fn
        self._logger = app_logger
        self._run_async = run_async_fn
        self._call_openai_chat = call_openai_chat_fn
        self._call_openai_chat_stream = call_openai_chat_stream_fn
        self._stream_emit_local = threading.local()
        self._ai_enabled = bool(ai_enabled)
        self._ai_api_key = str(ai_api_key or '').strip()
        self._ai_model = str(ai_model or '').strip()
        self._ai_openai_url = str(ai_openai_url or '').strip()
        self._ai_timeout_sec = max(5, int(ai_timeout_sec or 500))
        self._ai_max_tokens = max(256, int(ai_max_tokens or 2000))
        self._ai_temperature = float(ai_temperature if ai_temperature is not None else 0.0)
        self._ai_response_format = str(ai_response_format or 'markdown').strip().lower()
        if self._ai_response_format not in ('markdown', 'json'):
            self._ai_response_format = 'markdown'
        self._ai_input_max_chars = max(1000, int(ai_input_max_chars or 12000))
        self._ai_markdown_max_chars = max(2000, int(ai_markdown_max_chars or 32000))
        self._ai_summary_max_chars = max(500, int(ai_summary_max_chars or 4000))
        self._ai_context_max_messages = max(2, int(ai_context_max_messages or 20))
        self._ai_context_max_chars = max(4000, int(ai_context_max_chars or 60000))
        self._dify_timeout_sec = max(1, int(dify_timeout_sec or 1200))
        self._dify_retry_count = max(1, int(dify_retry_count or 1))
        self._attachment_preview_bytes = 20000
        self._asset_kb_cache = {}
        self._asset_kb_cache_lock = threading.Lock()

    def _normalize_payload_data_type(self, source_type, data_type):
        return DataSourceConnector.normalize_data_type(
            source_type,
            data_type,
            char_len=None,
            num_precision=None,
            num_scale=None,
            udt_name=None,
        )

    def _render_prompt_template(self, template_text, template_vars=None):
        text = self._safe_str(template_text)
        if not text:
            return ''
        vals = dict(template_vars) if isinstance(template_vars, dict) else {}
        if 'payload_json' in vals and 'payloads' not in vals:
            vals['payloads'] = vals.get('payload_json')
        out = text
        for key, value in vals.items():
            k = self._safe_str(key)
            if not k:
                continue
            if isinstance(value, (dict, list)):
                rep = self._json_dumps(value, ensure_ascii=False)
            else:
                rep = self._safe_str(value)
            out = out.replace('{{' + k + '}}', rep)
        return out

    def _load_runtime_asset(self, agent_code, *, default_system_prompt='', default_user_prompt='', template_vars=None, default_max_tokens=2000, default_timeout_sec=250, default_response_format='markdown'):
        result = {
            'enabled': True,
            'system_prompt': self._safe_str(default_system_prompt),
            'user_prompt': self._safe_str(default_user_prompt),
            'timeout_sec': int(default_timeout_sec or 25),
            'retry': 2,
            'max_tokens': int(default_max_tokens or 2000),
            'temperature': float(self._ai_temperature),
            'response_format': self._safe_str(default_response_format).lower() or 'markdown',
            'model': self._ai_model,
            'source': 'fallback',
            'runtime_config': {},
        }
        try:
            row = AiAgentPromptAsset.query.filter_by(agent_code=self._safe_str(agent_code)).first()
            if not row:
                return result
            if not bool(row.enabled):
                result['enabled'] = False
                result['source'] = 'asset_disabled'
                return result
            if self._safe_str(row.status).upper() not in ('ACTIVE', 'DRAFT'):
                result['enabled'] = False
                result['source'] = 'asset_inactive'
                return result
            cfg = parse_json_field(row.runtime_config_json, {})
            if not isinstance(cfg, dict):
                cfg = {}
            # Model source is env-only.
            if 'model' in cfg:
                cfg = dict(cfg)
                cfg.pop('model', None)
            result['runtime_config'] = dict(cfg)
            result['system_prompt'] = self._safe_str(row.prompt_system) or result['system_prompt']
            tpl = self._safe_str(row.prompt_user_template)
            if tpl:
                result['user_prompt'] = self._render_prompt_template(tpl, template_vars=template_vars)
            timeout_val = self._safe_int(cfg.get('timeout_sec'), result['timeout_sec'])
            result['timeout_sec'] = int(timeout_val if int(timeout_val or 0) > 0 else result['timeout_sec'])
            result['retry'] = max(1, int(cfg.get('retry') or result['retry']))
            result['max_tokens'] = max(128, int(cfg.get('max_tokens') or result['max_tokens']))
            # Temperature source is env-only.
            result['temperature'] = float(self._ai_temperature)
            resp = self._safe_str(cfg.get('response_format') or row.response_format or result['response_format']).lower()
            result['response_format'] = resp if resp in ('json', 'markdown') else result['response_format']
            # Model source is env-only. Ignore per-agent DB/runtime model overrides.
            result['model'] = self._safe_str(self._ai_model)
            result['source'] = 'asset'
        except Exception as e:
            self._logger.warning('load runtime asset failed(%s): %s', agent_code, e)
        return result

    def ensure_schema(self):
        AiAskSession.__table__.create(bind=db.engine, checkfirst=True)
        AiAskMessage.__table__.create(bind=db.engine, checkfirst=True)
        AiAskAttachment.__table__.create(bind=db.engine, checkfirst=True)
        AiAskTask.__table__.create(bind=db.engine, checkfirst=True)
        AiAskAgentMemoryBlock.__table__.create(bind=db.engine, checkfirst=True)
        AiAskAgentPlanStep.__table__.create(bind=db.engine, checkfirst=True)
        AiAskAgentRetrievalHit.__table__.create(bind=db.engine, checkfirst=True)
        AiAskResult.__table__.create(bind=db.engine, checkfirst=True)
        AiAskResultEvidence.__table__.create(bind=db.engine, checkfirst=True)
        AiAskGraphSnapshot.__table__.create(bind=db.engine, checkfirst=True)
        AiAskSkill.__table__.create(bind=db.engine, checkfirst=True)
        AiAskSkillStep.__table__.create(bind=db.engine, checkfirst=True)
        AiAskSkillRun.__table__.create(bind=db.engine, checkfirst=True)
        AiAskSkillRunStep.__table__.create(bind=db.engine, checkfirst=True)
        AiAskSkillArtifact.__table__.create(bind=db.engine, checkfirst=True)
        AiAgentPromptAsset.__table__.create(bind=db.engine, checkfirst=True)
        AiAgentPromptPublishRecord.__table__.create(bind=db.engine, checkfirst=True)
        AiAgentPromptTestLog.__table__.create(bind=db.engine, checkfirst=True)
        AiAgentPromptInvocationLog.__table__.create(bind=db.engine, checkfirst=True)
        AiAgentProvider.__table__.create(bind=db.engine, checkfirst=True)
        AiAskSkillProviderBinding.__table__.create(bind=db.engine, checkfirst=True)
        AiProviderInvocationLog.__table__.create(bind=db.engine, checkfirst=True)
        AiConfigRelease.__table__.create(bind=db.engine, checkfirst=True)
        self._ensure_ai_ask_runtime_columns()
        self._seed_skills()
        self._seed_skill_steps()
        self._seed_agent_prompt_assets()
        self._seed_agent_providers()
        self._seed_skill_provider_bindings()

    def _ensure_ai_ask_runtime_columns(self):
        inspector = inspect(db.engine)

        def _table_columns(table_name):
            try:
                return {c.get('name') for c in inspector.get_columns(table_name)}
            except Exception:
                return set()

        task_cols = _table_columns('ai_ask_tasks')
        if 'skill_code' not in task_cols:
            db.session.execute(text("ALTER TABLE ai_ask_tasks ADD COLUMN skill_code VARCHAR(80)"))
        if 'skill_version' not in task_cols:
            db.session.execute(text("ALTER TABLE ai_ask_tasks ADD COLUMN skill_version INTEGER DEFAULT 1"))
        if 'skill_run_id' not in task_cols:
            db.session.execute(text("ALTER TABLE ai_ask_tasks ADD COLUMN skill_run_id VARCHAR(32)"))
        if 'task_mode' not in task_cols:
            db.session.execute(text("ALTER TABLE ai_ask_tasks ADD COLUMN task_mode VARCHAR(20) DEFAULT 'CHAT'"))
        if 'plan_json' not in task_cols:
            db.session.execute(text("ALTER TABLE ai_ask_tasks ADD COLUMN plan_json TEXT"))
        if 'memory_state_json' not in task_cols:
            db.session.execute(text("ALTER TABLE ai_ask_tasks ADD COLUMN memory_state_json TEXT"))
        if 'active_plan_step' not in task_cols:
            db.session.execute(text("ALTER TABLE ai_ask_tasks ADD COLUMN active_plan_step VARCHAR(120)"))

        result_cols = _table_columns('ai_ask_results')
        if 'skill_code' not in result_cols:
            db.session.execute(text("ALTER TABLE ai_ask_results ADD COLUMN skill_code VARCHAR(80)"))
        if 'skill_version' not in result_cols:
            db.session.execute(text("ALTER TABLE ai_ask_results ADD COLUMN skill_version INTEGER DEFAULT 1"))
        if 'result_view_type' not in result_cols:
            db.session.execute(text("ALTER TABLE ai_ask_results ADD COLUMN result_view_type VARCHAR(20) DEFAULT 'mixed'"))

        db.session.commit()

    def _seed_skills(self):
        defaults = [
            {
                'skill_code': 'relationship',
                'skill_name': '表间关联关系分析',
                'description': '多表业务关系与库表关系分析，强调证据链与置信度分级。',
                'status': 'ACTIVE',
                'version_no': 1,
                'routing_keywords': ['关系', '关联', '主外键', 'ER', '实体', 'relationship'],
                'runtime_config': {
                    'max_target_tables': 60,
                    'sql_timeout_sec': 90,
                    'llm_timeout_sec': 120,
                    'llm_max_tokens': 5000,
                    'min_confidence': 65,
                },
                'output_contract': {
                    'summary': 'string',
                    'relation_edges': [],
                    'evidences': [],
                    'graph': {'nodes': [], 'edges': []},
                },
            },
            {
                'skill_code': 'code',
                'skill_name': '代码字段体系梳理',
                'description': '基于代码字段探查与AI复核生成代码字典与标准代码映射建议。',
                'status': 'DRAFT',
                'version_no': 1,
                'routing_keywords': ['代码字段', '标准代码', '字典', '映射', 'code'],
                'runtime_config': {'llm_timeout_sec': 120, 'llm_max_tokens': 5000},
                'output_contract': {'summary': 'string', 'dictionary_rows': [], 'import_rows': []},
            },
            {
                'skill_code': 'asset',
                'skill_name': '数据资产分类建议',
                'description': '基于L1-L5与行业知识输出资产分级分类建议。',
                'status': 'ACTIVE',
                'version_no': 1,
                'routing_keywords': ['资产', '分级', '分类', 'L1', 'L5', 'asset'],
                'runtime_config': {
                    'llm_timeout_sec': 120,
                    'llm_max_tokens': 6000,
                    'kb_enabled': True,
                    'kb_doc_path': 'docs/数据资产L1-L5分类概念详细知识文档及发改行业应用案例.md',
                    'kb_chunk_chars': 1200,
                    'kb_chunk_overlap': 120,
                    'kb_top_k': 8,
                    'kb_max_chars': 8000,
                },
                'output_contract': {'summary': 'string', 'classes': [], 'review_required': []},
            },
            {
                'skill_code': 'lineage',
                'skill_name': '数据血缘链路分析',
                'description': '输出多表/字段链路关系与可达路径。',
                'status': 'ACTIVE',
                'version_no': 1,
                'routing_keywords': ['血缘', '上下游', '链路', 'lineage'],
                'runtime_config': {'llm_timeout_sec': 120, 'llm_max_tokens': 6000},
                'output_contract': {'summary': 'string', 'lineage_paths': [], 'graph': {'nodes': [], 'edges': []}},
            },
            {
                'skill_code': 'synonym',
                'skill_name': '同义字段多源追踪',
                'description': '识别同义字段簇并输出跨表对齐线索。',
                'status': 'ACTIVE',
                'version_no': 1,
                'routing_keywords': ['同义', '别名', '多源', '追踪', 'synonym'],
                'runtime_config': {'llm_timeout_sec': 120, 'llm_max_tokens': 6000},
                'output_contract': {'summary': 'string', 'clusters': [], 'evidence': []},
            },
            {
                'skill_code': 'general',
                'skill_name': '综合问数分析',
                'description': '通用问数分析，覆盖表/字段/质量/敏感/代码等综合信息。',
                'status': 'ACTIVE',
                'version_no': 1,
                'routing_keywords': ['综合', '总览', 'general'],
                'runtime_config': {'llm_timeout_sec': 120, 'llm_max_tokens': 6000},
                'output_contract': {'summary': 'string', 'highlights': [], 'next_actions': []},
            },
        ]
        changed = False
        existing = {self._safe_str(x.skill_code): x for x in AiAskSkill.query.all()}
        for item in defaults:
            row = existing.get(item['skill_code'])
            if row is None:
                db.session.add(
                    AiAskSkill(
                        skill_id=self._generate_id('ASK'),
                        skill_code=item['skill_code'],
                        skill_name=item['skill_name'],
                        description=item.get('description'),
                        status=item.get('status') or 'DRAFT',
                        version_no=int(item.get('version_no') or 1),
                        routing_keywords_json=self._json_dumps(item.get('routing_keywords') or [], ensure_ascii=False),
                        runtime_config_json=self._json_dumps(item.get('runtime_config') or {}, ensure_ascii=False),
                        output_contract_json=self._json_dumps(item.get('output_contract') or {}, ensure_ascii=False),
                        created_by='system',
                        updated_by='system',
                    )
                )
                changed = True
                continue
            if not self._safe_str(row.skill_name):
                row.skill_name = item['skill_name']
                changed = True
            if not self._safe_str(row.description):
                row.description = item.get('description')
                changed = True
            if not self._safe_str(row.routing_keywords_json):
                row.routing_keywords_json = self._json_dumps(item.get('routing_keywords') or [], ensure_ascii=False)
                changed = True
            if not self._safe_str(row.runtime_config_json):
                row.runtime_config_json = self._json_dumps(item.get('runtime_config') or {}, ensure_ascii=False)
                changed = True
            else:
                default_runtime = item.get('runtime_config') if isinstance(item.get('runtime_config'), dict) else {}
                current_runtime = parse_json_field(row.runtime_config_json, {})
                if not isinstance(current_runtime, dict):
                    current_runtime = {}
                if isinstance(default_runtime, dict) and default_runtime:
                    merged_runtime = dict(default_runtime)
                    merged_runtime.update(current_runtime)
                    if merged_runtime != current_runtime:
                        row.runtime_config_json = self._json_dumps(merged_runtime, ensure_ascii=False)
                        changed = True
            if not self._safe_str(row.output_contract_json):
                row.output_contract_json = self._json_dumps(item.get('output_contract') or {}, ensure_ascii=False)
                changed = True
        if changed:
            db.session.commit()

    def _seed_skill_steps(self):
        defaults = [
            {
                'skill_code': 'relationship',
                'step_code': 'table_scope_infer',
                'step_name': '表范围识别',
                'step_type': 'RULE',
                'step_order': 10,
                'runtime_config': {'max_selected_tables': 60},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'relationship',
                'step_code': 'pk_fk_extract',
                'step_name': '主外键证据提取',
                'step_type': 'SQL',
                'step_order': 20,
                'runtime_config': {'max_fields': 1000},
                'timeout_sec': 900,
            },
            {
                'skill_code': 'relationship',
                'step_code': 'enum_overlap_sql',
                'step_name': 'distinct值域关系计算',
                'step_type': 'SQL',
                'step_order': 30,
                'runtime_config': {
                    'top_n_pairs': 3000,
                    'max_fk_candidates': 400,
                    'max_pk_candidates': 400,
                    'max_distinct_values_per_field': 8000,
                    'min_intersection_count': 1,
                    'min_fk_in_pk_ratio': 0.0,
                    'max_overlap_metrics': 5000,
                },
                'timeout_sec': 120,
            },
            {
                'skill_code': 'relationship',
                'step_code': 'relation_fusion',
                'step_name': '关系融合评分',
                'step_type': 'RULE',
                'step_order': 40,
                'runtime_config': {'min_confidence': 65},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'relationship',
                'step_code': 'result_render',
                'step_name': '结果渲染与落库',
                'step_type': 'RENDER',
                'step_order': 50,
                'runtime_config': {
                    'artifact_enabled': True,
                    'artifact_async': False,
                    'artifact_table_limit': 120,
                    'artifact_edge_limit': 300,
                    'artifact_metric_limit': 2000,
                },
                'timeout_sec': 600,
            },
            {
                'skill_code': 'code',
                'step_code': 'table_scope_infer',
                'step_name': '代码场景表范围识别',
                'step_type': 'RULE',
                'step_order': 10,
                'runtime_config': {'max_selected_tables': 120},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'code',
                'step_code': 'code_field_collect',
                'step_name': '代码字段证据聚合',
                'step_type': 'SQL',
                'step_order': 20,
                'runtime_config': {'max_code_rows': 8000},
                'timeout_sec': 120,
            },
            {
                'skill_code': 'code',
                'step_code': 'distinct_sample_bind',
                'step_name': '代码字段样本绑定',
                'step_type': 'RULE',
                'step_order': 30,
                'runtime_config': {'max_samples_per_field': 10},
                'timeout_sec': 90,
            },
            {
                'skill_code': 'code',
                'step_code': 'standard_mapping',
                'step_name': '标准代码映射整理',
                'step_type': 'RULE',
                'step_order': 40,
                'runtime_config': {
                    'translation_intent_mode': 'hybrid',
                    'translation_intent_use_ai': False,
                    'translation_intent_ai_threshold': 70,
                    'translation_intent_keywords': '',
                    'translation_max_rows': 20000,
                },
                'timeout_sec': 60,
            },
            {
                'skill_code': 'code',
                'step_code': 'code_risk_rank',
                'step_name': '代码映射风险分级',
                'step_type': 'RULE',
                'step_order': 50,
                'runtime_config': {'high_risk_limit': 200, 'uncertain_confidence_threshold': 70},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'code',
                'step_code': 'result_render',
                'step_name': '代码字典渲染与落库',
                'step_type': 'RENDER',
                'step_order': 60,
                'runtime_config': {},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'asset',
                'step_code': 'table_scope_infer',
                'step_name': '资产场景表范围识别',
                'step_type': 'RULE',
                'step_order': 10,
                'runtime_config': {'max_selected_tables': 150},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'asset',
                'step_code': 'taxonomy_prepare',
                'step_name': '资产分层准备',
                'step_type': 'RULE',
                'step_order': 20,
                'runtime_config': {'l1_l3_mode': 'rule_first'},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'asset',
                'step_code': 'knowledge_retrieve',
                'step_name': 'L1-L5知识检索',
                'step_type': 'RULE',
                'step_order': 25,
                'runtime_config': {
                    'kb_enabled': True,
                    'kb_doc_path': 'docs/数据资产L1-L5分类概念详细知识文档及发改行业应用案例.md',
                    'kb_chunk_chars': 1200,
                    'kb_chunk_overlap': 120,
                    'kb_top_k': 8,
                    'kb_max_chars': 8000,
                },
                'timeout_sec': 60,
            },
            {
                'skill_code': 'asset',
                'step_code': 'asset_classify',
                'step_name': '资产分类推理',
                'step_type': 'RULE',
                'step_order': 30,
                'runtime_config': {'max_asset_rows': 2000},
                'timeout_sec': 90,
            },
            {
                'skill_code': 'asset',
                'step_code': 'asset_class_rank',
                'step_name': '资产建议分级',
                'step_type': 'RULE',
                'step_order': 35,
                'runtime_config': {'max_priority_classes': 50},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'asset',
                'step_code': 'result_render',
                'step_name': '资产建议渲染与落库',
                'step_type': 'RENDER',
                'step_order': 40,
                'runtime_config': {},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'lineage',
                'step_code': 'table_scope_infer',
                'step_name': '血缘场景表范围识别',
                'step_type': 'RULE',
                'step_order': 10,
                'runtime_config': {'max_selected_tables': 160},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'lineage',
                'step_code': 'lineage_focus_bind',
                'step_name': '血缘焦点绑定',
                'step_type': 'RULE',
                'step_order': 15,
                'runtime_config': {'max_focus_tables': 50},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'lineage',
                'step_code': 'lineage_path_infer',
                'step_name': '血缘路径推理',
                'step_type': 'RULE',
                'step_order': 20,
                'runtime_config': {'max_paths': 500, 'max_hops': 3},
                'timeout_sec': 120,
            },
            {
                'skill_code': 'lineage',
                'step_code': 'lineage_path_rank',
                'step_name': '血缘路径排序',
                'step_type': 'RULE',
                'step_order': 25,
                'runtime_config': {'max_ranked_paths': 100},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'lineage',
                'step_code': 'result_render',
                'step_name': '血缘结果渲染与落库',
                'step_type': 'RENDER',
                'step_order': 30,
                'runtime_config': {},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'synonym',
                'step_code': 'table_scope_infer',
                'step_name': '同义场景表范围识别',
                'step_type': 'RULE',
                'step_order': 10,
                'runtime_config': {'max_selected_tables': 200},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'synonym',
                'step_code': 'synonym_cluster_build',
                'step_name': '同义字段聚类',
                'step_type': 'RULE',
                'step_order': 20,
                'runtime_config': {'max_clusters': 300},
                'timeout_sec': 90,
            },
            {
                'skill_code': 'synonym',
                'step_code': 'synonym_cluster_rank',
                'step_name': '同义字段排序',
                'step_type': 'RULE',
                'step_order': 25,
                'runtime_config': {'max_ranked_clusters': 100},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'synonym',
                'step_code': 'result_render',
                'step_name': '同义结果渲染与落库',
                'step_type': 'RENDER',
                'step_order': 30,
                'runtime_config': {},
                'timeout_sec': 600,
            },
            {
                'skill_code': 'general',
                'step_code': 'table_scope_infer',
                'step_name': '综合场景表范围识别',
                'step_type': 'RULE',
                'step_order': 10,
                'runtime_config': {'max_selected_tables': 180},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'general',
                'step_code': 'mixed_summarize',
                'step_name': '综合洞察汇总',
                'step_type': 'RULE',
                'step_order': 20,
                'runtime_config': {'max_highlights': 30},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'general',
                'step_code': 'general_highlight_rank',
                'step_name': '综合洞察排序',
                'step_type': 'RULE',
                'step_order': 25,
                'runtime_config': {'max_ranked_highlights': 20},
                'timeout_sec': 60,
            },
            {
                'skill_code': 'general',
                'step_code': 'result_render',
                'step_name': '综合结果渲染与落库',
                'step_type': 'RENDER',
                'step_order': 30,
                'runtime_config': {},
                'timeout_sec': 600,
            },
        ]
        changed = False
        existing = {
            (self._safe_str(x.skill_code), self._safe_str(x.step_code)): x
            for x in AiAskSkillStep.query.all()
        }
        for item in defaults:
            key = (self._safe_str(item.get('skill_code')), self._safe_str(item.get('step_code')))
            row = existing.get(key)
            if row is None:
                db.session.add(
                    AiAskSkillStep(
                        step_id=self._generate_id('ASTP'),
                        skill_code=item['skill_code'],
                        step_code=item['step_code'],
                        step_name=item['step_name'],
                        step_type=item.get('step_type') or 'RULE',
                        step_order=int(item.get('step_order') or 100),
                        enabled=True,
                        input_contract_json=self._json_dumps({}, ensure_ascii=False),
                        output_contract_json=self._json_dumps({}, ensure_ascii=False),
                        runtime_config_json=self._json_dumps(item.get('runtime_config') or {}, ensure_ascii=False),
                        timeout_sec=int(item.get('timeout_sec') or 120),
                        retry_count=1,
                    )
                )
                changed = True
                continue
            if not self._safe_str(row.step_name):
                row.step_name = item.get('step_name')
                changed = True
            if not self._safe_str(row.step_type):
                row.step_type = item.get('step_type') or 'RULE'
                changed = True
            if int(row.step_order or 0) <= 0:
                row.step_order = int(item.get('step_order') or 100)
                changed = True
            if not self._safe_str(row.runtime_config_json):
                row.runtime_config_json = self._json_dumps(item.get('runtime_config') or {}, ensure_ascii=False)
                changed = True
            if int(row.timeout_sec or 0) <= 0:
                row.timeout_sec = int(item.get('timeout_sec') or 120)
                changed = True
        if changed:
            db.session.commit()

    def _current_user_id(self):
        return self._safe_str(getattr(g, 'user_id', '')) or 'anonymous'

    def _truncate_text(self, value, max_len=2000):
        text = self._safe_str(value)
        if len(text) <= int(max_len or 0):
            return text
        return text[: max(0, int(max_len) - 3)] + '...'

    def _seed_agent_providers(self):
        dify_base = self._safe_str(current_app.config.get('DIFY_BASE_URL')) if current_app else ''
        defaults = [
            {
                'provider_code': 'local',
                'provider_name': 'Local Built-in Pipeline',
                'endpoint': '',
                'auth_type': 'none',
                'auth_secret_ref': '',
                'enabled': True,
                'timeout_sec': int(self._ai_timeout_sec or 120),
                'retry_count': 1,
                'extra_config': {'mode': 'builtin'},
            },
            {
                'provider_code': 'dify',
                'provider_name': 'Dify Workflow/API',
                'endpoint': dify_base,
                'auth_type': 'bearer',
                'auth_secret_ref': 'DIFY_API_KEY',
                'enabled': False,
                'timeout_sec': int(self._dify_timeout_sec or self._ai_timeout_sec or 120),
                'retry_count': int(self._dify_retry_count or 1),
                'extra_config': {},
            },
        ]
        existing = {self._safe_str(x.provider_code).lower(): x for x in AiAgentProvider.query.all()}
        changed = False
        user_id = self._current_user_id()
        for item in defaults:
            code = self._safe_str(item.get('provider_code')).lower()
            if not code:
                continue
            row = existing.get(code)
            if row is None:
                db.session.add(
                    AiAgentProvider(
                        provider_id=self._generate_id('APR'),
                        provider_code=code,
                        provider_name=self._safe_str(item.get('provider_name')) or code,
                        endpoint=self._safe_str(item.get('endpoint')),
                        auth_type=self._safe_str(item.get('auth_type')) or 'none',
                        auth_secret_ref=self._safe_str(item.get('auth_secret_ref')),
                        enabled=bool(item.get('enabled')),
                        timeout_sec=int(item.get('timeout_sec') or 120),
                        retry_count=max(0, int(item.get('retry_count') or 0)),
                        extra_config_json=self._json_dumps(item.get('extra_config') or {}, ensure_ascii=False),
                        created_by=user_id,
                        updated_by=user_id,
                    )
                )
                changed = True
                continue

            # Non-destructive backfill only.
            if not self._safe_str(row.provider_name):
                row.provider_name = self._safe_str(item.get('provider_name')) or code
                changed = True
            if not self._safe_str(row.auth_type):
                row.auth_type = self._safe_str(item.get('auth_type')) or 'none'
                changed = True
            if row.enabled is None:
                row.enabled = bool(item.get('enabled'))
                changed = True
            if not int(row.timeout_sec or 0):
                row.timeout_sec = int(item.get('timeout_sec') or 120)
                changed = True
            if row.retry_count is None:
                row.retry_count = max(0, int(item.get('retry_count') or 0))
                changed = True
            if not self._safe_str(row.extra_config_json):
                row.extra_config_json = self._json_dumps(item.get('extra_config') or {}, ensure_ascii=False)
                changed = True

        if changed:
            db.session.commit()

    def _seed_skill_provider_bindings(self):
        skill_rows = AiAskSkill.query.all()
        if not skill_rows:
            return
        changed = False
        user_id = self._current_user_id()
        existing = {self._safe_str(x.skill_code): x for x in AiAskSkillProviderBinding.query.all()}
        for skill in skill_rows:
            skill_code = self._safe_str(getattr(skill, 'skill_code', ''))
            if not skill_code:
                continue
            row = existing.get(skill_code)
            if row is None:
                db.session.add(
                    AiAskSkillProviderBinding(
                        binding_id=self._generate_id('ASPB'),
                        skill_code=skill_code,
                        provider_code='local',
                        request_template_json=self._json_dumps({'mode': 'local_default'}, ensure_ascii=False),
                        response_mapping_json=self._json_dumps({'summary': 'summary', 'markdown': 'markdown'}, ensure_ascii=False),
                        version_no=1,
                        status='ACTIVE',
                        is_default=True,
                        created_by=user_id,
                        updated_by=user_id,
                    )
                )
                changed = True
                continue
            if not self._safe_str(row.provider_code):
                row.provider_code = 'local'
                changed = True
            if not self._safe_str(row.status):
                row.status = 'ACTIVE'
                changed = True
            if row.is_default is None:
                row.is_default = True
                changed = True
            if not int(row.version_no or 0):
                row.version_no = 1
                changed = True
            if not self._safe_str(row.request_template_json):
                row.request_template_json = self._json_dumps({'mode': 'local_default'}, ensure_ascii=False)
                changed = True
            if not self._safe_str(row.response_mapping_json):
                row.response_mapping_json = self._json_dumps({'summary': 'summary', 'markdown': 'markdown'}, ensure_ascii=False)
                changed = True
        if changed:
            db.session.commit()

    def _norm_provider_code(self, value, default='local'):
        code = self._safe_str(value).strip().lower() or default
        if code not in ('local', 'dify'):
            return default
        return code

    def _norm_binding_status(self, value, default='DRAFT'):
        st = self._safe_str(value).strip().upper() or default
        if st not in ('DRAFT', 'ACTIVE', 'INACTIVE', 'ARCHIVED'):
            return default
        return st

    def _get_provider(self, provider_ref):
        ref = self._safe_str(provider_ref).strip()
        if not ref:
            return None
        row = AiAgentProvider.query.filter_by(provider_code=ref.lower()).first()
        if row:
            return row
        row = AiAgentProvider.query.filter_by(provider_id=ref).first()
        if row:
            return row
        if ref.isdigit():
            return AiAgentProvider.query.filter_by(id=int(ref)).first()
        return None

    def _resolve_skill_provider_binding(self, skill_code):
        sc = self._safe_str(skill_code)
        if not sc:
            return None
        row = (
            AiAskSkillProviderBinding.query
            .filter(AiAskSkillProviderBinding.skill_code == sc)
            .order_by(AiAskSkillProviderBinding.updated_at.desc(), AiAskSkillProviderBinding.id.desc())
            .first()
        )
        return row

    def _log_provider_invocation(
        self,
        *,
        run_id='',
        step_id='',
        skill_code='',
        provider_code='',
        request_digest='',
        response_digest='',
        http_status=None,
        latency_ms=0,
        tokens_input=0,
        tokens_output=0,
        error_message='',
    ):
        try:
            db.session.add(
                AiProviderInvocationLog(
                    log_id=self._generate_id('APLOG'),
                    run_id=self._safe_str(run_id) or None,
                    step_id=self._safe_str(step_id) or None,
                    skill_code=self._safe_str(skill_code) or None,
                    provider_code=self._safe_str(provider_code) or None,
                    request_digest=self._truncate_text(request_digest, 3000),
                    response_digest=self._truncate_text(response_digest, 3000),
                    http_status=int(http_status) if http_status is not None else None,
                    latency_ms=max(0, int(latency_ms or 0)),
                    tokens_input=max(0, int(tokens_input or 0)),
                    tokens_output=max(0, int(tokens_output or 0)),
                    error_message=self._truncate_text(error_message, 2000) or None,
                    created_by=self._current_user_id(),
                )
            )
            db.session.flush()
        except Exception as e:
            self._logger.warning('provider invocation log failed: %s', e)

    def _path_tokens(self, path):
        raw = self._safe_str(path).strip()
        if not raw:
            return []
        tokens = []
        # Supports forms: a.b.c, a[0].b, data.outputs[1]
        for m in re.finditer(r'([^. \[\]]+)|\[(\d+)\]', raw):
            key = m.group(1)
            idx = m.group(2)
            if key is not None and key != '':
                tokens.append(key)
            elif idx is not None:
                try:
                    tokens.append(int(idx))
                except Exception:
                    pass
        return tokens

    def _pick_by_path(self, data, path, default=None):
        if path in (None, ''):
            return default
        cur = data
        for tk in self._path_tokens(path):
            try:
                if isinstance(tk, int):
                    if not isinstance(cur, list):
                        return default
                    if tk < 0 or tk >= len(cur):
                        return default
                    cur = cur[tk]
                    continue
                if isinstance(cur, dict):
                    if tk not in cur:
                        return default
                    cur = cur.get(tk)
                    continue
                return default
            except Exception:
                return default
        return cur if cur is not None else default

    def _map_value(self, data, spec, default=None):
        if isinstance(spec, list):
            for one in spec:
                val = self._map_value(data, one, default=None)
                if val not in (None, ''):
                    return val
            return default
        if isinstance(spec, (int, float, bool)):
            return spec
        if isinstance(spec, str):
            s = spec.strip()
            if not s:
                return default
            if s.startswith('literal:'):
                return s[len('literal:'):]
            val = self._pick_by_path(data, s, default=None)
            if val in (None, ''):
                return default
            return val
        return default

    def _render_template_str(self, template_text, variables):
        text = self._safe_str(template_text)
        if not text:
            return ''

        def _repl(match):
            key = self._safe_str(match.group(1)).strip()
            if not key:
                return ''
            val = self._pick_by_path(variables, key, default='')
            if isinstance(val, (dict, list)):
                return self._json_dumps(val, ensure_ascii=False)
            return self._safe_str(val)

        return re.sub(r'\{\{\s*([^{}]+?)\s*\}\}', _repl, text)

    def _render_template_obj(self, value, variables):
        if isinstance(value, dict):
            return {self._safe_str(k): self._render_template_obj(v, variables) for k, v in value.items()}
        if isinstance(value, list):
            return [self._render_template_obj(v, variables) for v in value]
        if isinstance(value, str):
            return self._render_template_str(value, variables)
        return value

    def _build_provider_inputs(self, payload, req_tpl):
        if not isinstance(req_tpl, dict):
            req_tpl = {}
        if isinstance(req_tpl.get('inputs_template'), (dict, list)):
            return self._render_template_obj(req_tpl.get('inputs_template'), payload)
        if isinstance(req_tpl.get('inputs_paths'), dict):
            out = {}
            for out_key, path_expr in req_tpl.get('inputs_paths').items():
                out[self._safe_str(out_key)] = self._pick_by_path(payload, self._safe_str(path_expr), default=None)
            return out
        if isinstance(req_tpl.get('inputs_keys'), list):
            out = {}
            for k in req_tpl.get('inputs_keys'):
                key = self._safe_str(k)
                if key and key in payload:
                    out[key] = payload.get(key)
            return out
        return payload

    def _resolve_provider_endpoint(self, provider_endpoint, req_tpl):
        base = self._safe_str(provider_endpoint).strip().rstrip('/')
        if not base:
            return ''
        override_ep = self._safe_str((req_tpl or {}).get('endpoint')).strip()
        if override_ep:
            if override_ep.startswith('http://') or override_ep.startswith('https://'):
                return override_ep
            if not override_ep.startswith('/'):
                override_ep = '/' + override_ep
            return base + override_ep
        api_path = self._safe_str((req_tpl or {}).get('api_path')).strip()
        if api_path:
            if not api_path.startswith('/'):
                api_path = '/' + api_path
            return base + api_path
        if base.endswith('/chat-messages') or base.endswith('/workflows/run'):
            return base
        return base + '/chat-messages'

    def _extract_mapped_response(self, resp_obj, resp_map):
        if not isinstance(resp_obj, dict):
            resp_obj = {}
        if not isinstance(resp_map, dict):
            resp_map = {}

        default_summary = self._safe_str(
            self._map_value(resp_obj, ['answer', 'output', 'text', 'data.answer', 'data.outputs.text'], default='')
        )
        default_markdown = self._safe_str(
            self._map_value(resp_obj, ['answer', 'output', 'text', 'data.answer', 'data.outputs.text'], default='')
        )
        default_model = self._safe_str(
            self._map_value(resp_obj, ['model', 'data.model', 'metadata.model'], default=self._safe_str(self._ai_model) or 'dify')
        )
        default_tokens_input = int(
            self._map_value(resp_obj, ['usage.prompt_tokens', 'usage.input_tokens', 'data.usage.prompt_tokens', 'data.usage.input_tokens'], default=0) or 0
        )
        default_tokens_output = int(
            self._map_value(resp_obj, ['usage.completion_tokens', 'usage.output_tokens', 'data.usage.completion_tokens', 'data.usage.output_tokens'], default=0) or 0
        )

        summary = self._safe_str(self._map_value(resp_obj, resp_map.get('summary'), default=default_summary))
        markdown = self._safe_str(self._map_value(resp_obj, resp_map.get('markdown'), default=default_markdown)) or summary
        model_name = self._safe_str(self._map_value(resp_obj, resp_map.get('model_name'), default=default_model))
        llm_status = self._safe_str(self._map_value(resp_obj, resp_map.get('llm_status'), default='SUCCESS')).upper() or 'SUCCESS'
        err_text = self._safe_str(self._map_value(resp_obj, resp_map.get('error'), default=''))
        tokens_input = int(self._map_value(resp_obj, resp_map.get('tokens_input'), default=default_tokens_input) or 0)
        tokens_output = int(self._map_value(resp_obj, resp_map.get('tokens_output'), default=default_tokens_output) or 0)

        return {
            'summary': summary,
            'markdown': markdown,
            'model_name': model_name,
            'llm_status': llm_status,
            'error': err_text,
            'tokens_input': max(0, tokens_input),
            'tokens_output': max(0, tokens_output),
        }

    def _build_provider_payload(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages):
        related_table_names = self._infer_related_table_names(source_id, ask_text)
        dataset = self._build_context_dataset(
            source_id,
            analysis_type=analysis_type,
            related_table_names=related_table_names,
        )
        built = self._build_structured_result(
            analysis_type=analysis_type,
            ask_text=ask_text,
            dataset=dataset,
            attachment_context=self._build_attachment_context(attachments),
            include_synonym_clusters=True,
            include_asset_classification=True,
        )
        return {
            'run_id': self._safe_str(getattr(run, 'run_id', '')),
            'task_id': self._safe_str(getattr(task, 'task_id', '')),
            'session_id': self._safe_str(getattr(task, 'session_id', '')),
            'source_id': self._safe_str(source_id),
            'analysis_type': self._safe_str(analysis_type) or 'general',
            'skill_code': self._safe_str(getattr(run, 'skill_code', '')),
            'ask_text': self._safe_str(ask_text),
            'context_messages': context_messages if isinstance(context_messages, list) else [],
            'attachments': attachments if isinstance(attachments, list) else [],
            'related_table_names': related_table_names,
            'dataset': dataset,
            'built': built,
        }

    def _invoke_dify_provider(self, *, provider, binding, payload):
        provider_endpoint = self._safe_str(getattr(provider, 'endpoint', ''))
        if not provider_endpoint:
            raise RuntimeError('Dify endpoint is empty')

        extra_cfg = parse_json_field(getattr(provider, 'extra_config_json', None), {})
        if not isinstance(extra_cfg, dict):
            extra_cfg = {}
        req_tpl = parse_json_field(getattr(binding, 'request_template_json', None), {})
        if not isinstance(req_tpl, dict):
            req_tpl = {}
        response_mode = self._safe_str(req_tpl.get('response_mode') or extra_cfg.get('response_mode')).lower() or 'blocking'
        if response_mode not in ('blocking', 'streaming'):
            response_mode = 'blocking'
        endpoint = self._resolve_provider_endpoint(provider_endpoint, req_tpl)
        if not endpoint:
            raise RuntimeError('Dify endpoint resolve failed')

        # auth: prefer env by auth_secret_ref, fallback to extra_config.api_key
        auth_secret_ref = self._safe_str(getattr(provider, 'auth_secret_ref', ''))
        api_key = ''
        if auth_secret_ref:
            api_key = self._safe_str(current_app.config.get(auth_secret_ref))
        if not api_key:
            api_key = self._safe_str(extra_cfg.get('api_key'))
        if not api_key:
            raise RuntimeError('Dify API key is missing (auth_secret_ref or extra_config.api_key)')

        user_query = self._render_template_str(self._safe_str(req_tpl.get('user_query_template')), payload)
        if not user_query:
            user_query = self._safe_str(payload.get('ask_text'))
        inputs_payload = self._build_provider_inputs(payload, req_tpl)
        if not isinstance(inputs_payload, (dict, list)):
            inputs_payload = {'payload': inputs_payload}
        app_id = self._safe_str(getattr(binding, 'remote_app_id', '')) or self._safe_str(req_tpl.get('app_id'))
        if app_id and isinstance(inputs_payload, dict):
            inputs_payload = dict(inputs_payload)
            inputs_payload['remote_app_id'] = app_id

        body_obj = {
            'query': user_query,
            'inputs': inputs_payload,
            'response_mode': response_mode,
            'user': self._current_user_id(),
        }
        body = self._json_dumps(body_obj, ensure_ascii=False).encode('utf-8')
        headers = {
            'Content-Type': 'application/json; charset=utf-8',
            'Authorization': f'Bearer {api_key}',
        }
        timeout_default = max(1, int(self._dify_timeout_sec or self._ai_timeout_sec or 120))
        timeout_sec_raw = self._safe_int(getattr(provider, 'timeout_sec', None), timeout_default)
        timeout_sec = timeout_sec_raw if int(timeout_sec_raw or 0) > 0 else timeout_default
        retry_default = max(1, int(self._dify_retry_count or 1))
        provider_retry_raw = self._safe_int(getattr(provider, 'retry_count', None), retry_default)
        retry_count = provider_retry_raw if int(provider_retry_raw or 0) > 0 else retry_default
        req = urllib.request.Request(endpoint, data=body, headers=headers, method='POST')
        last_error = ''
        http_status = None
        raw_text = ''
        started = datetime.now()
        for attempt in range(retry_count):
            started = datetime.now()
            try:
                with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                    http_status = int(getattr(resp, 'status', 200) or 200)
                    raw_text = (resp.read() or b'').decode('utf-8', errors='ignore')
                    last_error = ''
                    break
            except urllib.error.HTTPError as e:
                err_text = ''
                try:
                    err_text = (e.read() or b'').decode('utf-8', errors='ignore')
                except Exception:
                    err_text = self._safe_str(e)
                last_error = f'Dify HTTP {getattr(e, "code", 0)}: {self._truncate_text(err_text, 500)}'
            except Exception as e:
                last_error = f'Dify request failed: {self._safe_str(e)}'
            if attempt >= retry_count - 1:
                break
        if last_error:
            raise RuntimeError(f'{last_error} (attempts={retry_count}, timeout_sec={timeout_sec})')
        latency_ms = int(max(0.0, (datetime.now() - started).total_seconds()) * 1000)

        resp_obj = parse_json_field(raw_text, {})
        if not isinstance(resp_obj, dict):
            resp_obj = {}
        resp_map = parse_json_field(getattr(binding, 'response_mapping_json', None), {})
        mapped = self._extract_mapped_response(resp_obj, resp_map if isinstance(resp_map, dict) else {})
        answer_text = self._safe_str(mapped.get('markdown'))
        tokens_input = int(mapped.get('tokens_input') or 0)
        tokens_output = int(mapped.get('tokens_output') or 0)

        self._log_provider_invocation(
            run_id=self._safe_str(payload.get('run_id')),
            skill_code=self._safe_str(payload.get('skill_code')),
            provider_code='dify',
            request_digest=self._truncate_text(self._json_dumps(body_obj, ensure_ascii=False), 2800),
            response_digest=self._truncate_text(raw_text, 2800),
            http_status=http_status,
            latency_ms=latency_ms,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            error_message='',
        )
        return {
            'summary': self._truncate_text(answer_text.replace('\n', ' '), 1000),
            'markdown': answer_text,
            'structured': {
                'provider_result': {
                    'provider_code': 'dify',
                    'raw_response': resp_obj,
                    'latency_ms': latency_ms,
                    'endpoint': endpoint,
                }
            },
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'llm_status': self._safe_str(mapped.get('llm_status')) or 'SUCCESS',
            'model_name': self._safe_str(mapped.get('model_name')) or self._safe_str(self._ai_model) or 'dify',
            'error': self._safe_str(mapped.get('error')),
        }

    def _finalize_provider_result(self, *, run, task, source_id, analysis_type, provider_code, result_payload):
        summary = self._safe_str((result_payload or {}).get('summary'))
        markdown = self._safe_str((result_payload or {}).get('markdown')) or summary
        structured = (result_payload or {}).get('structured') if isinstance((result_payload or {}).get('structured'), dict) else {}
        tokens_input = int((result_payload or {}).get('tokens_input') or 0)
        tokens_output = int((result_payload or {}).get('tokens_output') or 0)
        llm_status = self._safe_str((result_payload or {}).get('llm_status')).upper() or 'SUCCESS'
        llm_error = self._safe_str((result_payload or {}).get('error'))
        model_name = self._safe_str((result_payload or {}).get('model_name')) or provider_code

        structured['llm'] = {
            'status': llm_status,
            'model_name': model_name,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'error': llm_error,
            'response_format': 'markdown',
        }
        structured['provider'] = {
            'provider_code': provider_code,
            'binding_version': int(getattr(run, 'skill_version', 1) or 1),
        }

        result = AiAskResult(
            result_id=self._generate_id('AQR'),
            session_id=task.session_id,
            task_id=task.task_id,
            source_id=self._safe_str(source_id) or None,
            result_type=self._safe_str(analysis_type) or 'general',
            skill_code=self._safe_str(run.skill_code),
            skill_version=int(getattr(run, 'skill_version', 1) or 1),
            title=f'AI_ASK_RESULT_{analysis_type}_{datetime.now().strftime("%H%M%S")}',
            summary_text=summary,
            detail_markdown=markdown,
            structured_json=self._json_dumps(structured, ensure_ascii=False),
            status='SUCCESS',
            model_name=model_name,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            generated_at=beijing_now(),
        )
        db.session.add(result)
        db.session.flush()

        assistant_message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=task.session_id,
            role='ASSISTANT',
            content_text=summary or '分析完成',
            content_json=self._json_dumps(
                {
                    'summary': summary,
                    'result_id': result.result_id,
                    'analysis_type': analysis_type,
                    'model_name': model_name,
                    'llm_status': llm_status,
                    'llm_error': llm_error,
                    'skill_code': self._safe_str(run.skill_code),
                    'skill_run_id': self._safe_str(run.run_id),
                    'provider_code': provider_code,
                },
                ensure_ascii=False,
            ),
            attachments_json=self._json_dumps([], ensure_ascii=False),
            status='SENT',
            creator='assistant',
        )
        db.session.add(assistant_message)

        ended_at = beijing_now()
        task.status = 'SUCCESS'
        task.output_result_id = result.result_id
        task.error_message = None
        task.ended_at = ended_at
        task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
        task.skill_run_id = run.run_id

        run.status = 'SUCCESS'
        run.tokens_input = tokens_input
        run.tokens_output = tokens_output
        run.output_payload_json = self._json_dumps(
            {'result_id': result.result_id, 'summary': summary, 'provider_code': provider_code},
            ensure_ascii=False,
        )
        run.ended_at = ended_at
        run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())

        session = AiAskSession.query.filter_by(session_id=task.session_id).first()
        if session:
            session.last_message_at = ended_at
            session.updated_at = ended_at

        return result

    def _query_sessions(self, user_id):
        q = AiAskSession.query.filter(AiAskSession.creator == user_id)

        keyword = self._safe_str(request.args.get('keyword')).strip().lower()
        if keyword:
            like = f'%{keyword}%'
            q = q.filter(
                or_(
                    func.lower(AiAskSession.session_id).like(like),
                    func.lower(AiAskSession.session_name).like(like),
                )
            )

        status = self._safe_str(request.args.get('status')).strip().upper()
        if status:
            q = q.filter(func.upper(AiAskSession.status) == status)

        source_id = self._safe_str(request.args.get('source_id')).strip()
        if source_id:
            q = q.filter(AiAskSession.source_id == source_id)

        analysis_type = self._safe_str(request.args.get('analysis_type')).strip().lower()
        if analysis_type:
            if analysis_type == 'relationship':
                analysis_type = 'relation'
            allowed_analysis_types = {'relation', 'lineage', 'code', 'synonym', 'asset', 'general'}
            if analysis_type in allowed_analysis_types:
                latest_task_match = (
                    db.session.query(AiAskTask.id)
                    .filter(
                        AiAskTask.session_id == AiAskSession.session_id,
                        func.lower(AiAskTask.analysis_type) == analysis_type,
                        AiAskTask.id == (
                            db.session.query(func.max(AiAskTask.id))
                            .filter(AiAskTask.session_id == AiAskSession.session_id)
                            .correlate(AiAskSession)
                            .scalar_subquery()
                        ),
                    )
                    .exists()
                )
                q = q.filter(latest_task_match)

        created_from = self._safe_str(request.args.get('created_from')).strip()
        if created_from:
            try:
                q = q.filter(AiAskSession.created_at >= datetime.fromisoformat(created_from))
            except Exception:
                pass

        created_to = self._safe_str(request.args.get('created_to')).strip()
        if created_to:
            try:
                q = q.filter(AiAskSession.created_at <= datetime.fromisoformat(created_to))
            except Exception:
                pass

        # Default ordering: newest created session first.
        sort_by = self._safe_str(request.args.get('sort_by')).strip().lower() or 'created_at'
        sort_order = self._safe_str(request.args.get('sort_order')).strip().lower() or 'desc'
        is_desc = (sort_order != 'asc')
        if sort_by == 'last_message_at':
            q = q.order_by(
                AiAskSession.last_message_at.desc().nullslast() if is_desc else AiAskSession.last_message_at.asc().nullsfirst(),
                AiAskSession.created_at.desc() if is_desc else AiAskSession.created_at.asc(),
            )
        else:
            q = q.order_by(
                AiAskSession.created_at.desc() if is_desc else AiAskSession.created_at.asc(),
                AiAskSession.last_message_at.desc().nullslast() if is_desc else AiAskSession.last_message_at.asc().nullsfirst(),
            )
        return q

    def _enrich_session_rows(self, session_rows):
        rows = session_rows if isinstance(session_rows, list) else list(session_rows or [])
        if not rows:
            return []

        session_ids = [self._safe_str(x.session_id) for x in rows if self._safe_str(getattr(x, 'session_id', ''))]
        source_ids = list({
            self._safe_str(x.source_id)
            for x in rows
            if self._safe_str(getattr(x, 'source_id', ''))
        })

        source_name_map = {}
        if source_ids:
            ds_rows = DataSource.query.filter(DataSource.source_id.in_(source_ids)).all()
            source_name_map = {
                self._safe_str(d.source_id): self._safe_str(d.source_name)
                for d in ds_rows
                if self._safe_str(getattr(d, 'source_id', ''))
            }

        latest_task_map = {}
        if session_ids:
            task_rows = (
                AiAskTask.query
                .filter(AiAskTask.session_id.in_(session_ids))
                .order_by(AiAskTask.created_at.desc(), AiAskTask.id.desc())
                .all()
            )
            for t in task_rows:
                sid = self._safe_str(getattr(t, 'session_id', ''))
                if not sid or sid in latest_task_map:
                    continue
                latest_task_map[sid] = {
                    'analysis_type': self._safe_str(getattr(t, 'analysis_type', '')) or 'auto',
                    'skill_code': self._safe_str(getattr(t, 'skill_code', '')),
                }

        enriched = []
        for row in rows:
            data = row.to_dict()
            sid = self._safe_str(getattr(row, 'session_id', ''))
            src_id = self._safe_str(getattr(row, 'source_id', ''))
            task_meta = latest_task_map.get(sid, {})
            data['source_name'] = source_name_map.get(src_id, '')
            data['analysis_type'] = self._safe_str(task_meta.get('analysis_type') or 'auto')
            data['skill_code'] = self._safe_str(task_meta.get('skill_code'))
            enriched.append(data)
        return enriched

    def list_sessions(self):
        self.ensure_schema()
        page = max(1, request.args.get('page', 1, type=int))
        per_page = max(1, min(request.args.get('per_page', 20, type=int), 200))
        user_id = self._current_user_id()

        q = self._query_sessions(user_id)
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': self._enrich_session_rows(pagination.items),
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def create_session(self):
        self.ensure_schema()
        payload = request.get_json() or {}
        session_name = self._safe_str(payload.get('session_name')) or f'AI\u95ee\u6570\u4f1a\u8bdd_{datetime.now().strftime("%Y%m%d%H%M%S")}'
        source_id = self._safe_str(payload.get('source_id')) or None
        if source_id:
            exists = DataSource.query.filter_by(source_id=source_id).first()
            if not exists:
                return jsonify({'code': 404, 'message': 'Data source not found'}), 404

        session = AiAskSession(
            session_id=self._generate_id('AQS'),
            session_name=session_name,
            source_id=source_id,
            status='ACTIVE',
            context_json=self._json_dumps({'history': []}, ensure_ascii=False),
            last_message_at=None,
            creator=self._current_user_id(),
        )
        db.session.add(session)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': session.to_dict()})

    def get_session_detail(self, session_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        session = AiAskSession.query.filter_by(session_id=session_id, creator=user_id).first()
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        message_rows = (
            AiAskMessage.query
            .filter_by(session_id=session_id)
            .order_by(AiAskMessage.created_at.asc(), AiAskMessage.id.asc())
            .all()
        )
        task_rows = (
            AiAskTask.query
            .filter_by(session_id=session_id)
            .order_by(AiAskTask.created_at.desc(), AiAskTask.id.desc())
            .limit(100)
            .all()
        )
        result_rows = (
            AiAskResult.query
            .filter_by(session_id=session_id)
            .order_by(AiAskResult.generated_at.desc(), AiAskResult.id.desc())
            .limit(100)
            .all()
        )

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'session': (self._enrich_session_rows([session])[0] if session else {}),
                'messages': [m.to_dict() for m in message_rows],
                'tasks': [t.to_dict() for t in task_rows],
                'results': [r.to_dict() for r in result_rows],
            },
        })

    def rename_session(self, session_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        session = AiAskSession.query.filter_by(session_id=session_id, creator=user_id).first()
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        payload = request.get_json() or {}
        new_name = self._safe_str(payload.get('session_name'))
        if not new_name:
            return jsonify({'code': 400, 'message': 'session_name is required'}), 400

        session.session_name = new_name
        session.updated_at = beijing_now()
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': session.to_dict()})

    def delete_session(self, session_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        session = AiAskSession.query.filter_by(session_id=session_id, creator=user_id).first()
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        message_ids = [r.message_id for r in AiAskMessage.query.filter_by(session_id=session_id).all()]
        result_ids = [r.result_id for r in AiAskResult.query.filter_by(session_id=session_id).all()]

        if message_ids:
            AiAskAttachment.query.filter(AiAskAttachment.message_id.in_(message_ids)).delete(synchronize_session=False)
        if result_ids:
            AiAskResultEvidence.query.filter(AiAskResultEvidence.result_id.in_(result_ids)).delete(synchronize_session=False)
            AiAskGraphSnapshot.query.filter(AiAskGraphSnapshot.result_id.in_(result_ids)).delete(synchronize_session=False)
            AiAskResult.query.filter(AiAskResult.result_id.in_(result_ids)).delete(synchronize_session=False)

        AiAskMessage.query.filter_by(session_id=session_id).delete(synchronize_session=False)
        AiAskTask.query.filter_by(session_id=session_id).delete(synchronize_session=False)
        db.session.delete(session)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success'})

    def _parse_attachments_payload(self, attachments):
        rows = []
        if not isinstance(attachments, list):
            return rows
        for item in attachments:
            if not isinstance(item, dict):
                continue
            file_path = self._safe_str(item.get('file_path'))
            if not file_path:
                continue
            rows.append({
                'file_path': file_path,
                'filename': self._safe_str(item.get('filename')),
                'original_filename': self._safe_str(item.get('original_filename')),
                'mime_type': self._safe_str(item.get('mime_type')),
                'file_size_bytes': int(item.get('file_size_bytes') or 0),
                'extra': item.get('extra') if isinstance(item.get('extra'), dict) else {},
            })
        return rows

    def _trim_text(self, value, max_len):
        text = self._as_text(value)
        if max_len <= 0:
            return text
        return text[:max_len]

    def _estimate_tokens_text(self, text_value):
        text = self._safe_str(text_value)
        if not text:
            return 0
        char_count = len(text)
        cjk_count = len(re.findall(r'[\u4e00-\u9fff]', text))
        other_count = max(0, char_count - cjk_count)
        return max(1, int(cjk_count * 1.2 + (other_count / 4.0)))

    def _estimate_tokens_messages(self, messages):
        rows = messages if isinstance(messages, list) else []
        total = 0
        for row in rows:
            if not isinstance(row, dict):
                continue
            total += 4
            total += self._estimate_tokens_text(row.get('role'))
            total += self._estimate_tokens_text(row.get('content'))
        return max(0, total)

    def _get_model_context_profile(self, model_name=''):
        runtime = self._load_runtime_asset('ai_ask_chat_analyst')
        runtime_cfg = runtime.get('runtime_config') if isinstance(runtime.get('runtime_config'), dict) else {}
        if not isinstance(runtime_cfg, dict):
            runtime_cfg = {}

        max_ctx = self._safe_int(runtime_cfg.get('model_max_context_tokens'), 256000)
        reserve_out = self._safe_int(runtime_cfg.get('context_reserve_output_tokens'), max(2048, int(self._ai_max_tokens or 2000)))
        safety_margin = self._safe_int(runtime_cfg.get('context_safety_margin_tokens'), 8000)
        trigger_ratio = self._safe_float(runtime_cfg.get('context_compress_trigger_ratio'), 0.82)
        target_ratio = self._safe_float(runtime_cfg.get('context_compress_target_ratio'), 0.55)
        recent_keep = self._safe_int(runtime_cfg.get('context_recent_keep_messages'), 8)
        fetch_limit = self._safe_int(runtime_cfg.get('context_fetch_messages'), 220)

        max_ctx = max(4096, min(max_ctx, 2000000))
        reserve_out = max(256, min(reserve_out, max_ctx // 2))
        safety_margin = max(128, min(safety_margin, max_ctx // 2))
        if trigger_ratio < 0.55 or trigger_ratio > 0.98:
            trigger_ratio = 0.82
        if target_ratio < 0.20 or target_ratio >= trigger_ratio:
            target_ratio = min(0.70, max(0.30, trigger_ratio - 0.20))
        recent_keep = max(4, min(recent_keep, 80))
        fetch_limit = max(40, min(fetch_limit, 800))

        model = self._safe_str(model_name or self._ai_model)
        if model and ('256k' in model.lower() or '200k' in model.lower()):
            max_ctx = max(max_ctx, 256000)

        return {
            'model_name': model or 'unknown-model',
            'max_context_tokens': int(max_ctx),
            'reserve_output_tokens': int(reserve_out),
            'safety_margin_tokens': int(safety_margin),
            'compress_trigger_ratio': float(trigger_ratio),
            'compress_target_ratio': float(target_ratio),
            'recent_keep_messages': int(recent_keep),
            'fetch_messages': int(fetch_limit),
        }

    def _compress_context_messages(self, messages, profile, *, emit_progress=False):
        rows = messages if isinstance(messages, list) else []
        if not rows:
            return [], {'compressed': False, 'reason': 'empty'}
        p = profile if isinstance(profile, dict) else {}
        recent_keep = max(4, int(p.get('recent_keep_messages') or 8))
        keep_recent = rows[-recent_keep:] if len(rows) > recent_keep else list(rows)
        old_rows = rows[:-recent_keep] if len(rows) > recent_keep else []
        if not old_rows:
            return keep_recent, {'compressed': False, 'reason': 'recent_only'}

        if emit_progress:
            self._emit_stream_progress('compression_start', {'old_message_count': len(old_rows), 'recent_keep': recent_keep})

        summary_lines = []
        for idx, row in enumerate(old_rows[-80:], start=1):
            role = self._safe_str(row.get('role') or 'user')
            content = self._safe_str(row.get('content')).strip().replace('\r', ' ').replace('\n', ' ')
            if not content:
                continue
            if len(content) > 160:
                content = content[:160] + '...'
            summary_lines.append(f"{idx}.[{role}] {content}")
        summary_text = '历史对话压缩摘要（按时间顺序）：\n' + ('\n'.join(summary_lines) if summary_lines else '（无可摘要内容）')
        summary_msg = {'role': 'system', 'content': summary_text}
        compressed = [summary_msg] + keep_recent

        if emit_progress:
            self._emit_stream_progress(
                'compression_done',
                {
                    'compressed_message_count': len(old_rows),
                    'summary_tokens_est': self._estimate_tokens_text(summary_text),
                    'after_message_count': len(compressed),
                },
            )
        return compressed, {
            'compressed': True,
            'compressed_message_count': len(old_rows),
            'after_message_count': len(compressed),
        }

    def _build_chat_context(self, session_id, max_messages=None, model_name='', with_meta=False):
        profile = self._get_model_context_profile(model_name=model_name)
        msg_limit = max(2, int(max_messages or profile.get('fetch_messages') or self._ai_context_max_messages))
        rows = (
            AiAskMessage.query
            .filter_by(session_id=session_id)
            .order_by(AiAskMessage.created_at.desc(), AiAskMessage.id.desc())
            .limit(max(12, msg_limit))
            .all()
        )
        if not rows:
            return ([], {'profile': profile, 'tokens_est': 0, 'compressed': False}) if with_meta else []
        rows.reverse()

        history = []
        max_ctx = int(profile.get('max_context_tokens') or 256000)
        reserve_out = int(profile.get('reserve_output_tokens') or 16000)
        safety_margin = int(profile.get('safety_margin_tokens') or 8000)
        trigger_ratio = float(profile.get('compress_trigger_ratio') or 0.82)
        target_ratio = float(profile.get('compress_target_ratio') or 0.55)
        usable_budget = max(1024, max_ctx - reserve_out - safety_margin)
        target_budget = max(768, int(usable_budget * target_ratio))
        trigger_budget = max(900, int(usable_budget * trigger_ratio))

        used_tokens = 0
        for row in reversed(rows):
            role_raw = self._safe_str(getattr(row, 'role', '')).upper()
            role = 'assistant' if role_raw == 'ASSISTANT' else 'user'
            content = self._trim_text(getattr(row, 'content_text', ''), self._ai_markdown_max_chars)
            content = content.strip()
            if not content:
                continue
            item_tokens = self._estimate_tokens_text(content) + 4
            if history and used_tokens + item_tokens > target_budget:
                break
            history.append({'role': role, 'content': content})
            used_tokens += item_tokens

        history.reverse()
        compressed = False
        compression_meta = {}
        if self._estimate_tokens_messages(history) >= trigger_budget:
            history, compression_meta = self._compress_context_messages(history, profile, emit_progress=False)
            compressed = bool(compression_meta.get('compressed'))

        if with_meta:
            return (
                history,
                {
                    'profile': profile,
                    'tokens_est': self._estimate_tokens_messages(history),
                    'usable_budget': usable_budget,
                    'target_budget': target_budget,
                    'trigger_budget': trigger_budget,
                    'compressed': compressed,
                    'compression': compression_meta,
                },
            )
        return history

    def send_message(self, session_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        session = AiAskSession.query.filter_by(session_id=session_id, creator=user_id).first()
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        payload = request.get_json() or {}
        content = self._as_text(payload.get('content')).strip()
        if not content:
            return jsonify({'code': 400, 'message': 'content is required'}), 400
        source_id = self._safe_str(payload.get('source_id')) or self._safe_str(session.source_id)
        if source_id:
            source = DataSource.query.filter_by(source_id=source_id).first()
            if not source:
                return jsonify({'code': 404, 'message': 'Data source not found'}), 404
            session.source_id = source_id

        attachments = self._parse_attachments_payload(payload.get('attachments'))

        message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=session.session_id,
            role='USER',
            content_text=content,
            content_json=self._json_dumps({'text': content, 'source_id': source_id}, ensure_ascii=False),
            attachments_json=self._json_dumps(attachments, ensure_ascii=False),
            status='SENT',
            creator=user_id,
        )
        db.session.add(message)
        db.session.flush()

        for att in attachments:
            db.session.add(
                AiAskAttachment(
                    attachment_id=self._generate_id('AQA'),
                    session_id=session.session_id,
                    message_id=message.message_id,
                    file_path=att['file_path'],
                    filename=att['filename'] or None,
                    original_filename=att['original_filename'] or None,
                    mime_type=att['mime_type'] or None,
                    file_size_bytes=att['file_size_bytes'] or None,
                    extra_json=self._json_dumps(att['extra'], ensure_ascii=False),
                )
            )

        analysis_type_raw = self._safe_str(payload.get('analysis_type')).strip().lower()
        allowed_analysis_types = {'relation', 'lineage', 'code', 'synonym', 'asset', 'general'}
        analysis_type = self._guess_analysis_type(content)
        analysis_type_explicit = False
        if analysis_type_raw and analysis_type_raw not in ('auto', ''):
            analysis_type = analysis_type_raw if analysis_type_raw in allowed_analysis_types else 'general'
            analysis_type_explicit = True
        session_skill_ctx = self._resolve_session_skill_context(session.session_id)
        ctx_skill_code = self._safe_str(session_skill_ctx.get('skill_code')).strip().lower()
        ctx_analysis_type = self._safe_str(session_skill_ctx.get('analysis_type')).strip().lower()
        skill_code_raw = self._safe_str(payload.get('skill_code')).strip().lower()
        skill_code = ''
        if skill_code_raw and skill_code_raw not in ('auto', ''):
            skill_code = self._norm_skill_code(
                skill_code_raw,
                default=self._analysis_type_to_skill_code(analysis_type) or 'relationship',
            )
            skill_analysis_type = self._skill_code_to_analysis_type(skill_code)
            if (not analysis_type_explicit) and skill_analysis_type:
                analysis_type = skill_analysis_type
        elif ctx_skill_code:
            skill_code = self._norm_skill_code(
                ctx_skill_code,
                default=self._analysis_type_to_skill_code(analysis_type) or 'relationship',
            )
            if (not analysis_type_explicit) and ctx_analysis_type:
                analysis_type = ctx_analysis_type if ctx_analysis_type in allowed_analysis_types else analysis_type
        if not skill_code:
            skill_code = self._analysis_type_to_skill_code(analysis_type) or 'relationship'

        track_mode = self._safe_str(payload.get('track_mode')).strip().lower()
        if track_mode not in ('same_task', 'new_task', ''):
            track_mode = ''
        context_messages, context_meta = self._build_chat_context(
            session.session_id,
            model_name=self._ai_model,
            with_meta=True,
        )

        reused_task = None
        if track_mode == 'same_task':
            reused_task = (
                AiAskTask.query
                .filter(AiAskTask.session_id == session.session_id)
                .filter(AiAskTask.status.in_(['PENDING', 'RUNNING']))
                .order_by(AiAskTask.created_at.desc(), AiAskTask.id.desc())
                .first()
            )
            if reused_task:
                task = reused_task
                task.message_id = message.message_id
                task.source_id = source_id or task.source_id
                task.analysis_type = analysis_type or task.analysis_type
                task.skill_code = skill_code or task.skill_code
                exist_input = parse_json_field(task.input_json, {})
                if not isinstance(exist_input, dict):
                    exist_input = {}
                history_messages = exist_input.get('messages') if isinstance(exist_input.get('messages'), list) else []
                history_messages.append(
                    {
                        'message_id': message.message_id,
                        'content': content,
                        'attachments': attachments,
                        'created_at': beijing_now().isoformat(),
                    }
                )
                exist_input['messages'] = history_messages[-60:]
                exist_input['message'] = content
                exist_input['attachments'] = attachments
                exist_input['source_id'] = source_id
                exist_input['analysis_type'] = analysis_type
                exist_input['skill_code'] = skill_code
                exist_input['context_messages'] = context_messages
                exist_input['context_meta'] = context_meta if isinstance(context_meta, dict) else {}
                exist_input['track_mode'] = 'same_task'
                exist_input = self._apply_thinking_to_input_payload(exist_input, payload)
                task.input_json = self._json_dumps(exist_input, ensure_ascii=False)
                self._init_agent_task_runtime_state(task, task_mode='AGENT')
                task.status = 'PENDING'
                task.error_message = None
                task.output_result_id = None
                task.started_at = None
                task.ended_at = None
                task.duration_sec = 0.0
                db.session.add(task)
                session.last_message_at = beijing_now()
                session.updated_at = beijing_now()
                self._apply_session_skill_context(
                    session,
                    skill_code=skill_code,
                    analysis_type=analysis_type,
                )
                db.session.commit()
                self._run_async(task.task_id)
                return jsonify(
                    {
                        'code': 200,
                        'message': 'success',
                        'data': {
                            'session': session.to_dict(),
                            'message': message.to_dict(),
                            'task': task.to_dict(),
                            'task_reused': True,
                        },
                    }
                )

        task = AiAskTask(
            task_id=self._generate_id('AQT'),
            session_id=session.session_id,
            message_id=message.message_id,
            source_id=source_id or None,
            task_type='CHAT_ANALYSIS',
            analysis_type=analysis_type,
            skill_code=skill_code,
            status='PENDING',
            input_json=self._json_dumps(
                self._apply_thinking_to_input_payload(
                    {
                        'message': content,
                        'attachments': attachments,
                        'source_id': source_id,
                        'analysis_type': analysis_type,
                        'skill_code': skill_code,
                        'context_messages': context_messages,
                        'context_meta': context_meta if isinstance(context_meta, dict) else {},
                        'track_mode': ('same_task' if track_mode == 'same_task' else 'new_task'),
                    },
                    payload,
                ),
                ensure_ascii=False,
            ),
            creator=user_id,
        )
        self._init_agent_task_runtime_state(task, task_mode='AGENT')
        db.session.add(task)

        session.last_message_at = beijing_now()
        session.updated_at = beijing_now()
        self._apply_session_skill_context(
            session,
            skill_code=skill_code,
            analysis_type=analysis_type,
        )
        db.session.commit()

        self._run_async(task.task_id)

        return jsonify(
            {
                'code': 200,
                'message': 'success',
                'data': {
                    'session': session.to_dict(),
                    'message': message.to_dict(),
                    'task': task.to_dict(),
                },
            }
        )

    def _set_stream_emit(self, emit_fn=None, progress_fn=None):
        self._stream_emit_local.emit_fn = emit_fn
        self._stream_emit_local.progress_fn = progress_fn

    def _clear_stream_emit(self):
        if hasattr(self._stream_emit_local, 'emit_fn'):
            try:
                del self._stream_emit_local.emit_fn
            except Exception:
                self._stream_emit_local.emit_fn = None
        if hasattr(self._stream_emit_local, 'progress_fn'):
            try:
                del self._stream_emit_local.progress_fn
            except Exception:
                self._stream_emit_local.progress_fn = None

    def _emit_stream_delta(self, delta_text, delta_kind='content'):
        emit_fn = getattr(self._stream_emit_local, 'emit_fn', None)
        if callable(emit_fn):
            try:
                emit_fn(delta_text, delta_kind)
            except TypeError:
                try:
                    emit_fn(delta_text)
                except Exception:
                    pass
            except Exception:
                pass

    def _emit_stream_progress(self, stage, detail=None):
        progress_fn = getattr(self._stream_emit_local, 'progress_fn', None)
        if callable(progress_fn):
            try:
                payload = {'stage': self._safe_str(stage)}
                if isinstance(detail, dict):
                    payload.update(detail)
                progress_fn(payload)
            except Exception:
                pass

    def _sse_event(self, event_name, data_obj):
        payload = self._json_dumps(data_obj if isinstance(data_obj, dict) else {'data': data_obj}, ensure_ascii=False)
        return f"event: {self._safe_str(event_name) or 'message'}\ndata: {payload}\n\n"

    def stream_message(self, session_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        session = AiAskSession.query.filter_by(session_id=session_id, creator=user_id).first()
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        payload = request.get_json() or {}
        content = self._as_text(payload.get('content')).strip()
        if not content:
            return jsonify({'code': 400, 'message': 'content is required'}), 400
        source_id = self._safe_str(payload.get('source_id')) or self._safe_str(session.source_id)
        if source_id:
            source = DataSource.query.filter_by(source_id=source_id).first()
            if not source:
                return jsonify({'code': 404, 'message': 'Data source not found'}), 404
            session.source_id = source_id

        attachments = self._parse_attachments_payload(payload.get('attachments'))
        analysis_type_raw = self._safe_str(payload.get('analysis_type')).strip().lower()
        allowed_analysis_types = {'relation', 'lineage', 'code', 'synonym', 'asset', 'general'}
        analysis_type = self._guess_analysis_type(content)
        analysis_type_explicit = False
        if analysis_type_raw and analysis_type_raw not in ('auto', ''):
            analysis_type = analysis_type_raw if analysis_type_raw in allowed_analysis_types else 'general'
            analysis_type_explicit = True
        session_skill_ctx = self._resolve_session_skill_context(session.session_id)
        ctx_skill_code = self._safe_str(session_skill_ctx.get('skill_code')).strip().lower()
        ctx_analysis_type = self._safe_str(session_skill_ctx.get('analysis_type')).strip().lower()
        skill_code_raw = self._safe_str(payload.get('skill_code')).strip().lower()
        skill_code = ''
        if skill_code_raw and skill_code_raw not in ('auto', ''):
            skill_code = self._norm_skill_code(
                skill_code_raw,
                default=self._analysis_type_to_skill_code(analysis_type) or 'relationship',
            )
            skill_analysis_type = self._skill_code_to_analysis_type(skill_code)
            if (not analysis_type_explicit) and skill_analysis_type:
                analysis_type = skill_analysis_type
        elif ctx_skill_code:
            skill_code = self._norm_skill_code(
                ctx_skill_code,
                default=self._analysis_type_to_skill_code(analysis_type) or 'relationship',
            )
            if (not analysis_type_explicit) and ctx_analysis_type:
                analysis_type = ctx_analysis_type if ctx_analysis_type in allowed_analysis_types else analysis_type
        if not skill_code:
            skill_code = self._analysis_type_to_skill_code(analysis_type) or 'relationship'

        track_mode = self._safe_str(payload.get('track_mode')).strip().lower()
        if track_mode not in ('same_task', 'new_task', ''):
            track_mode = ''
        context_messages, context_meta = self._build_chat_context(
            session.session_id,
            model_name=self._ai_model,
            with_meta=True,
        )

        message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=session.session_id,
            role='USER',
            content_text=content,
            content_json=self._json_dumps({'text': content, 'source_id': source_id}, ensure_ascii=False),
            attachments_json=self._json_dumps(attachments, ensure_ascii=False),
            status='SENT',
            creator=user_id,
        )
        db.session.add(message)
        db.session.flush()

        for att in attachments:
            db.session.add(
                AiAskAttachment(
                    attachment_id=self._generate_id('AQA'),
                    session_id=session.session_id,
                    message_id=message.message_id,
                    file_path=att['file_path'],
                    filename=att['filename'] or None,
                    original_filename=att['original_filename'] or None,
                    mime_type=att['mime_type'] or None,
                    file_size_bytes=att['file_size_bytes'] or None,
                    extra_json=self._json_dumps(att['extra'], ensure_ascii=False),
                )
            )

        task = None
        if track_mode == 'same_task':
            task = (
                AiAskTask.query
                .filter(AiAskTask.session_id == session.session_id)
                .filter(AiAskTask.status.in_(['PENDING', 'RUNNING']))
                .order_by(AiAskTask.created_at.desc(), AiAskTask.id.desc())
                .first()
            )
        if task:
            exist_input = parse_json_field(task.input_json, {})
            if not isinstance(exist_input, dict):
                exist_input = {}
            history_messages = exist_input.get('messages') if isinstance(exist_input.get('messages'), list) else []
            history_messages.append(
                {
                    'message_id': message.message_id,
                    'content': content,
                    'attachments': attachments,
                    'created_at': beijing_now().isoformat(),
                }
            )
            exist_input['messages'] = history_messages[-60:]
            exist_input['message'] = content
            exist_input['attachments'] = attachments
            exist_input['source_id'] = source_id
            exist_input['analysis_type'] = analysis_type
            exist_input['skill_code'] = skill_code
            exist_input['context_messages'] = context_messages
            exist_input['context_meta'] = context_meta if isinstance(context_meta, dict) else {}
            exist_input['track_mode'] = 'same_task'
            exist_input = self._apply_thinking_to_input_payload(exist_input, payload)
            task.message_id = message.message_id
            task.source_id = source_id or task.source_id
            task.analysis_type = analysis_type or task.analysis_type
            task.skill_code = skill_code or task.skill_code
            task.input_json = self._json_dumps(exist_input, ensure_ascii=False)
            self._init_agent_task_runtime_state(task, task_mode='AGENT')
            task.status = 'PENDING'
            task.error_message = None
            task.output_result_id = None
            task.started_at = None
            task.ended_at = None
            task.duration_sec = 0.0
            db.session.add(task)
        else:
            task = AiAskTask(
                task_id=self._generate_id('AQT'),
                session_id=session.session_id,
                message_id=message.message_id,
                source_id=source_id or None,
                task_type='CHAT_ANALYSIS',
                analysis_type=analysis_type,
                skill_code=skill_code,
                status='PENDING',
                input_json=self._json_dumps(
                    self._apply_thinking_to_input_payload(
                        {
                            'message': content,
                            'attachments': attachments,
                            'source_id': source_id,
                            'analysis_type': analysis_type,
                            'skill_code': skill_code,
                            'context_messages': context_messages,
                            'context_meta': context_meta if isinstance(context_meta, dict) else {},
                            'track_mode': ('same_task' if track_mode == 'same_task' else 'new_task'),
                        },
                        payload,
                    ),
                    ensure_ascii=False,
                ),
                creator=user_id,
            )
            self._init_agent_task_runtime_state(task, task_mode='AGENT')
            db.session.add(task)
        session_id_value = self._safe_str(session.session_id)
        message_id_value = self._safe_str(message.message_id)
        task_id_value = self._safe_str(task.task_id)
        session.last_message_at = beijing_now()
        session.updated_at = beijing_now()
        self._apply_session_skill_context(
            session,
            skill_code=skill_code,
            analysis_type=analysis_type,
        )
        db.session.commit()

        app_obj = current_app._get_current_object()
        stream_queue = queue.Queue()

        def _emit_delta(delta_text, delta_kind='content'):
            delta = '' if delta_text is None else str(delta_text)
            kind = self._safe_str(delta_kind).strip().lower() or 'content'
            if kind not in ('reasoning', 'content'):
                kind = 'content'
            if delta != '':
                stream_queue.put({'type': 'delta', 'text': delta, 'kind': kind})

        def _emit_progress(payload):
            stream_queue.put({'type': 'progress', 'payload': payload if isinstance(payload, dict) else {}})

        def _worker():
            _agent_debug_log('H2', 'ai_ask_handlers.py:stream_worker', 'worker_start', {'task_id': task_id_value})
            try:
                with app_obj.app_context():
                    self._set_stream_emit(_emit_delta, _emit_progress)
                    self.execute_task_async(task_id_value)
                    self._clear_stream_emit()
                    fresh_task = AiAskTask.query.filter_by(task_id=task_id_value).first()
                    result_obj = None
                    if fresh_task and self._safe_str(fresh_task.output_result_id):
                        result_obj = AiAskResult.query.filter_by(result_id=fresh_task.output_result_id).first()
                    fresh_input = parse_json_field(getattr(fresh_task, 'input_json', None), {}) if fresh_task else {}
                    retrieval_meta = fresh_input.get('retrieval_meta') if isinstance(fresh_input, dict) and isinstance(fresh_input.get('retrieval_meta'), dict) else {}
                    result_payload = {
                        'task_id': task_id_value,
                        'status': self._safe_str(getattr(fresh_task, 'status', '')),
                        'error_message': self._safe_str(getattr(fresh_task, 'error_message', '')),
                        'result_id': self._safe_str(getattr(fresh_task, 'output_result_id', '')),
                        'summary': self._safe_str(getattr(result_obj, 'summary_text', '')),
                        'context_meta': fresh_input.get('context_meta', {}) if isinstance(fresh_input, dict) else {},
                        'retrieval_meta': retrieval_meta,
                    }
                _agent_debug_log(
                    'H2',
                    'ai_ask_handlers.py:stream_worker',
                    'worker_before_done_enqueue',
                    {'task_id': task_id_value, 'status': self._safe_str(result_payload.get('status'))},
                )
                stream_queue.put({'type': 'done', 'payload': result_payload})
            except Exception as err:
                _agent_debug_log(
                    'H2',
                    'ai_ask_handlers.py:stream_worker',
                    'worker_exception',
                    {'task_id': task_id_value, 'error': self._safe_str(err)[:300]},
                )
                stream_queue.put({'type': 'error', 'error': self._safe_str(err)[:2000]})
            finally:
                self._clear_stream_emit()
                stream_queue.put({'type': '__end__'})
                _agent_debug_log('H2', 'ai_ask_handlers.py:stream_worker', 'worker_end_enqueued', {'task_id': task_id_value})

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()

        def _generate():
            yield self._sse_event(
                'start',
                {
                    'session_id': session_id_value,
                    'message_id': message_id_value,
                    'task_id': task_id_value,
                    'analysis_type': analysis_type,
                    'skill_code': skill_code,
                },
            )
            while True:
                item = stream_queue.get()
                item_type = self._safe_str((item or {}).get('type'))
                if item_type == 'delta':
                    raw_text = item.get('text')
                    delta_text = '' if raw_text is None else str(raw_text)
                    delta_kind = self._safe_str(item.get('kind')).strip().lower() or 'content'
                    if delta_kind not in ('reasoning', 'content'):
                        delta_kind = 'content'
                    yield self._sse_event('delta', {'text': delta_text, 'kind': delta_kind})
                    continue
                if item_type == 'progress':
                    payload = item.get('payload') if isinstance(item.get('payload'), dict) else {}
                    if self._safe_str(payload.get('stage')) in ('compression_start', 'compression_done', 'plan_update', 'retrieval_update'):
                        yield self._sse_event(payload.get('stage'), payload)
                        continue
                    yield self._sse_event('progress', payload)
                    continue
                if item_type == 'done':
                    done_payload = item.get('payload') if isinstance(item.get('payload'), dict) else {}
                    yield self._sse_event('done', done_payload)
                    continue
                if item_type == 'error':
                    yield self._sse_event('error', {'message': self._safe_str(item.get('error')) or 'stream execution failed'})
                    continue
                if item_type == '__end__':
                    break

        return Response(
            stream_with_context(_generate()),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                # Connection 为 hop-by-hop 头，WSGI（Waitress）禁止应用设置；由服务器/Nginx 管理
                'X-Accel-Buffering': 'no',
            },
        )

    def list_tasks(self, session_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        session = AiAskSession.query.filter_by(session_id=session_id, creator=user_id).first()
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        page = max(1, request.args.get('page', 1, type=int))
        per_page = max(1, min(request.args.get('per_page', 20, type=int), 200))
        q = AiAskTask.query.filter_by(session_id=session_id).order_by(AiAskTask.created_at.desc(), AiAskTask.id.desc())
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [item.to_dict() for item in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def list_results(self, session_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        session = AiAskSession.query.filter_by(session_id=session_id, creator=user_id).first()
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found'}), 404

        page = max(1, request.args.get('page', 1, type=int))
        per_page = max(1, min(request.args.get('per_page', 20, type=int), 200))
        q = AiAskResult.query.filter_by(session_id=session_id).order_by(AiAskResult.generated_at.desc(), AiAskResult.id.desc())
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)

        result_ids = [r.result_id for r in pagination.items]
        evidence_map = {}
        graph_map = {}
        if result_ids:
            evidence_rows = AiAskResultEvidence.query.filter(AiAskResultEvidence.result_id.in_(result_ids)).all()
            graph_rows = AiAskGraphSnapshot.query.filter(AiAskGraphSnapshot.result_id.in_(result_ids)).all()
            for row in evidence_rows:
                evidence_map.setdefault(row.result_id, []).append(row.to_dict())
            for row in graph_rows:
                graph_map.setdefault(row.result_id, []).append(row.to_dict())

        items = []
        for item in pagination.items:
            payload = item.to_dict()
            payload['evidences'] = evidence_map.get(item.result_id, [])
            payload['graphs'] = graph_map.get(item.result_id, [])
            items.append(payload)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': items,
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def _seed_agent_prompt_assets(self):
        defaults = [
            {
                'agent_code': 'table_type_classifier',
                'agent_name': '表级业务标签与类型判定Agent',
                'module_code': 'table_level',
                'scenario_code': 'table_type_and_business_tags',
                'description': '用于表级类型（事实/维度）及业务标签判定。',
                'response_format': 'json',
                'prompt_system': (
                    'You are a senior data-governance analyst for government industry datasets. '
                    'Classify each table into exactly one table_type: DIM or FACT. '
                    'Also generate 3-5 concise business_tags in Chinese. '
                    'Return strict JSON only with keys: '
                    'table_type, confidence, reason, business_tags, business_tags_conf, business_tags_reason.'
                ),
                'prompt_user_template': 'Input table profile JSON: {{payload_json}}\nOutput JSON only.',
                'input_schema': {'source_id': 'string', 'table_name': 'string', 'metrics': 'object'},
                'output_schema': {'table_type': 'DIM|FACT', 'confidence': '0-100', 'business_tags': []},
                'runtime_config': {'timeout_sec': 500, 'retry': 2, 'max_tokens': 4000},
                'guardrail': {'must_json': True, 'fallback_enabled': True},
                'tags': ['table-level', 'classification'],
            },
            {
                'agent_code': 'lifecycle_classifier',
                'agent_name': '表级生命周期判定Agent',
                'module_code': 'table_level',
                'scenario_code': 'lifecycle_stage',
                'description': '用于输出生命周期层级与置信度。',
                'response_format': 'json',
                'prompt_system': (
                    'You are a lifecycle classifier for data tables. '
                    'Choose exactly one lifecycle label from the allowed taxonomy. '
                    'Return strict JSON only with keys: '
                    'lv1, lv2, lv3, full, confidence, reason, evidence, matched_tokens.'
                ),
                'prompt_user_template': 'Allowed lifecycle labels:\\n{{allowed_labels}}\\nInput profile JSON:\\n{{payload_json}}\\nOutput JSON only.',
                'input_schema': {'table_name': 'string', 'table_name_cn': 'string', 'metrics': 'object', 'rule_suggestion': 'object'},
                'output_schema': {'lv1': 'string', 'lv2': 'string', 'lv3': 'string', 'full': 'string', 'confidence': '0-100', 'reason': 'string', 'evidence': []},
                'runtime_config': {'timeout_sec': 500, 'retry': 2, 'max_tokens': 4000, 'response_format': 'json'},
                'guardrail': {'must_json': True, 'fallback_enabled': True},
                'tags': ['table-level', 'lifecycle'],
            },
            {
                'agent_code': 'table_analysis_reporter',
                'agent_name': '表级综合分析报告Agent',
                'module_code': 'table_level',
                'scenario_code': 'table_comprehensive_report',
                'description': '用于生成表级综合分析报告（v2协议，含数据抽取策略）。',
                'response_format': 'json',
                'prompt_system': 'You are an expert data profiling analyst. Return strict JSON.',
                'prompt_user_template': 'Input report context JSON: {{payload_json}}',
                'input_schema': {'table': 'object', 'dimensions': 'array', 'extraction_strategy': 'object'},
                'output_schema': {'summary': 'string', 'report_sections': [], 'extraction_strategy': {}},
                'runtime_config': {'timeout_sec': 500, 'retry': 2, 'max_tokens': 6400},
                'guardrail': {'must_json': True, 'fallback_enabled': True},
                'tags': ['table-level', 'report'],
            },
            {
                'agent_code': 'table_business_semantic',
                'agent_name': '表级业务语义注释Agent',
                'module_code': 'table_level',
                'scenario_code': 'table_business_semantic',
                'description': '用于输出表级与字段级业务语义注释（field_role分类）。',
                'response_format': 'json',
                'prompt_system': '你是一名资深数据治理与业务分析专家，输出业务语义注释，返回严格JSON。',
                'prompt_user_template': '【输出协议】\\n{{protocol_json}}\\n【输入数据】\\n{{payload_json}}\\n请严格按协议输出JSON，覆盖全部字段。',
                'input_schema': {'table_context': 'object', 'fields': 'array'},
                'output_schema': {'table_semantic': {}, 'field_semantics': []},
                'runtime_config': {'timeout_sec': 500, 'retry': 2, 'max_tokens': 8000, 'response_format': 'json'},
                'guardrail': {'must_json': True, 'fallback_enabled': True},
                'tags': ['table-level', 'business-semantic'],
            },
            {
                'agent_code': 'table_analysis_json_repair',
                'agent_name': '综合报告JSON修复Agent',
                'module_code': 'table_level',
                'scenario_code': 'table_analysis_json_repair',
                'description': '用于非严格JSON响应的结构修复。',
                'response_format': 'json',
                'prompt_system': '你是JSON结构化助手。输出严格JSON对象。',
                'prompt_user_template': '【目标协议】\\n{{protocol_json}}\\n【原始文本】\\n{{raw_text}}\\n请输出严格JSON对象。',
                'input_schema': {'protocol': 'object', 'raw_text': 'string'},
                'output_schema': {'repaired_json': 'object'},
                'runtime_config': {'timeout_sec': 500, 'retry': 2, 'max_tokens': 4800, 'response_format': 'json'},
                'guardrail': {'must_json': True, 'fallback_enabled': True},
                'tags': ['table-level', 'json-repair'],
            },
            {
                'agent_code': 'standard_match_recheck',
                'agent_name': '代码字段标准匹配复核Agent',
                'module_code': 'code_field',
                'scenario_code': 'standard_match_semantic_recheck',
                'description': '用于对高匹配率但疑似错配的标准代码进行语义复核。',
                'response_format': 'json',
                'prompt_system': '你是一名数据标准治理专家，判断语义一致性并返回严格JSON。',
                'prompt_user_template': '请判断以下字段与标准代码是否语义一致：{{payload_json}}',
                'input_schema': {'field_name': 'string', 'candidate_standard': 'object', 'samples': 'array'},
                'output_schema': {'verdict': 'CONFIRMED|REJECTED|UNCERTAIN', 'confidence': '0-100', 'reason': 'string'},
                'runtime_config': {'timeout_sec': 500, 'retry': 2, 'max_tokens': 4000},
                'guardrail': {'must_json': True, 'fallback_enabled': True},
                'tags': ['code-field', 'recheck'],
            },
            {
                'agent_code': 'ai_ask_chat_analyst',
                'agent_name': 'AI问数智能对话分析Agent',
                'module_code': 'ai_ask',
                'scenario_code': 'chat_analysis',
                'description': '用于智能对话问数的问答分析与结果生成。',
                'response_format': 'markdown',
                'prompt_system': 'You are an expert data-governance AI assistant.',
                'prompt_user_template': 'User question: {{ask_text}}\\nAnalysis input JSON: {{payload_json}}',
                'input_schema': {'ask_text': 'string', 'dataset': 'object', 'dialogue_context': 'array'},
                'output_schema': {'summary': 'string', 'markdown': 'string', 'llm': 'object'},
                'runtime_config': {
                    'timeout_sec': 600,
                    'retry': 2,
                    'max_tokens': 6400,
                    'payload_top_tables_limit': 40,
                    'payload_graph_edges_limit': 240,
                    'payload_code_risks_limit': 60,
                    'payload_field_hits_limit': 240,
                    'payload_synonym_clusters_limit': 40,
                    'payload_asset_classes_limit': 20,
                    'question_table_scope_use_ai': True,
                    'question_table_scope_catalog_limit': 1200,
                    'question_table_scope_max_selected': 120,
                    'question_table_scope_timeout_sec': 500,
                    'question_table_scope_ai_max_tokens': 2000,
                    'payload_include_full_field_catalog': True,
                    'payload_field_catalog_limit': 1000,
                    'include_distinct_samples': False,
                    'distinct_samples_per_field': 5,
                    'attachment_retrieval_enabled': True,
                    'attachment_retrieval_chunk_chars': 1200,
                    'attachment_retrieval_chunk_overlap_chars': 120,
                    'attachment_retrieval_max_chunks': 12,
                    'attachment_retrieval_max_chunks_per_file': 4,
                    'attachment_retrieval_min_score': 0.18,
                    'attachment_retrieval_max_total_chars': 24000
                },
                'guardrail': {'must_json': False, 'fallback_enabled': True},
                'tags': ['ai-ask', 'chat'],
            },
            {
                'agent_code': 'ai_ask_asset_analyst',
                'agent_name': 'AI问数资产分类分析Agent',
                'module_code': 'ai_ask',
                'scenario_code': 'asset_classification_chat',
                'description': '用于数据资产L1-L5分类专项问答，优先依据探查证据与L1-L5知识文档片段。',
                'response_format': 'markdown',
                'prompt_system': (
                    '你是一名数据资产治理与发改行业专家。'
                    '请优先依据输入中的探查结果与L1-L5知识片段进行分析，禁止脱离证据臆断。'
                    '输出必须显式给出分类依据与证据引用。'
                ),
                'prompt_user_template': (
                    '用户问题: {{ask_text}}\\n'
                    '分析输入JSON: {{payload_json}}\\n'
                    '请输出中文Markdown，结构包含：结论摘要、L1-L5分类结果、证据引用、不确定项。'
                ),
                'input_schema': {'ask_text': 'string', 'dataset': 'object', 'asset_knowledge_snippets': 'array'},
                'output_schema': {'summary': 'string', 'markdown': 'string', 'asset_rows': 'array'},
                'runtime_config': {
                    'timeout_sec': 600,
                    'retry': 2,
                    'max_tokens': 8000,
                    'response_format': 'markdown',
                },
                'guardrail': {'must_json': False, 'fallback_enabled': True},
                'tags': ['ai-ask', 'asset', 'l1-l5'],
            },
        ]
        # Deduplicate by agent_code to avoid accidental duplicated seed definitions.
        dedup_defaults = []
        seen_codes = set()
        for item in defaults:
            code = self._safe_str(item.get('agent_code')).lower()
            if not code or code in seen_codes:
                continue
            seen_codes.add(code)
            dedup_defaults.append(item)

        current_user = self._current_user_id()
        changed = False
        existing = {self._safe_str(row.agent_code): row for row in AiAgentPromptAsset.query.all()}
        for item in dedup_defaults:
            code = self._safe_str(item.get('agent_code'))
            row = existing.get(code)
            if row is None:
                db.session.add(
                    AiAgentPromptAsset(
                        asset_id=self._generate_id('AAG'),
                        agent_code=code,
                        agent_name=item.get('agent_name'),
                        module_code=item.get('module_code'),
                        scenario_code=item.get('scenario_code'),
                        description=item.get('description'),
                        llm_provider='openai_compatible',
                        llm_model=self._ai_model or 'unknown',
                        response_format=item.get('response_format') or 'json',
                        prompt_system=item.get('prompt_system'),
                        prompt_user_template=item.get('prompt_user_template'),
                        input_schema_json=self._json_dumps(item.get('input_schema') or {}, ensure_ascii=False),
                        output_schema_json=self._json_dumps(item.get('output_schema') or {}, ensure_ascii=False),
                        runtime_config_json=self._json_dumps(item.get('runtime_config') or {}, ensure_ascii=False),
                        guardrail_json=self._json_dumps(item.get('guardrail') or {}, ensure_ascii=False),
                        tags_json=self._json_dumps(item.get('tags') or [], ensure_ascii=False),
                        status='ACTIVE',
                        enabled=True,
                        version_no=1,
                        last_published_version=1,
                        is_system=True,
                        created_by=current_user,
                        updated_by=current_user,
                    )
                )
                changed = True
                continue

            # Existing rows are user-configurable assets. We only backfill missing
            # values and must not overwrite user-edited runtime/prompt settings.
            if not self._safe_str(row.agent_name):
                row.agent_name = self._safe_str(item.get('agent_name'))
                changed = True
            if not self._safe_str(row.module_code):
                row.module_code = self._safe_str(item.get('module_code'))
                changed = True
            if not self._safe_str(row.scenario_code):
                row.scenario_code = self._safe_str(item.get('scenario_code'))
                changed = True
            if not self._safe_str(row.description):
                row.description = self._safe_str(item.get('description'))
                changed = True
            if not self._safe_str(row.prompt_system):
                row.prompt_system = self._safe_str(item.get('prompt_system'))
                changed = True
            if not self._safe_str(row.prompt_user_template):
                row.prompt_user_template = self._safe_str(item.get('prompt_user_template'))
                changed = True
            if not self._safe_str(row.input_schema_json):
                row.input_schema_json = self._json_dumps(item.get('input_schema') or {}, ensure_ascii=False)
                changed = True
            if not self._safe_str(row.output_schema_json):
                row.output_schema_json = self._json_dumps(item.get('output_schema') or {}, ensure_ascii=False)
                changed = True
            if not self._safe_str(row.runtime_config_json):
                row.runtime_config_json = self._json_dumps(
                    self._sanitize_runtime_config(item.get('runtime_config') or {}),
                    ensure_ascii=False
                )
                changed = True
            else:
                # Backfill newly introduced runtime keys while preserving user-edited values.
                default_runtime = item.get('runtime_config') if isinstance(item.get('runtime_config'), dict) else {}
                current_runtime = parse_json_field(row.runtime_config_json, {})
                if not isinstance(current_runtime, dict):
                    current_runtime = {}
                if isinstance(default_runtime, dict) and default_runtime:
                    default_runtime = self._sanitize_runtime_config(default_runtime)
                    current_runtime = self._sanitize_runtime_config(current_runtime)
                    merged_runtime = dict(default_runtime)
                    merged_runtime.update(current_runtime)
                    if merged_runtime != current_runtime:
                        row.runtime_config_json = self._json_dumps(merged_runtime, ensure_ascii=False)
                        changed = True
            if not self._safe_str(row.guardrail_json):
                row.guardrail_json = self._json_dumps(item.get('guardrail') or {}, ensure_ascii=False)
                changed = True
            if not self._safe_str(row.tags_json):
                row.tags_json = self._json_dumps(item.get('tags') or [], ensure_ascii=False)
                changed = True
            if not self._safe_str(row.response_format):
                row.response_format = self._safe_str(item.get('response_format') or 'json')
                changed = True
            if not self._safe_str(row.llm_provider):
                row.llm_provider = 'openai_compatible'
                changed = True
            env_model = self._safe_str(self._ai_model) or 'unknown'
            if self._safe_str(row.llm_model) != env_model:
                row.llm_model = env_model
                changed = True
            if self._safe_str(row.status).upper() not in ('DRAFT', 'ACTIVE', 'INACTIVE', 'ARCHIVED'):
                row.status = 'ACTIVE'
                changed = True
            if row.enabled is None:
                row.enabled = True
                changed = True
            if row.is_system is None:
                row.is_system = True
                changed = True
            if not self._safe_str(row.updated_by):
                row.updated_by = current_user
                changed = True
        if changed:
            db.session.commit()
        return [dict(item) for item in dedup_defaults]

    def _safe_int(self, value, default=0):
        try:
            return int(value)
        except Exception:
            return int(default)

    def _safe_float(self, value, default=0.0):
        try:
            return float(value)
        except Exception:
            return float(default)

    def _safe_bool(self, value, default=False):
        if isinstance(value, bool):
            return value
        text = self._safe_str(value).strip().lower()
        if text in ('1', 'true', 'yes', 'y', 'on'):
            return True
        if text in ('0', 'false', 'no', 'n', 'off'):
            return False
        return bool(default)

    def _is_kimi_k2_thinking_model(self, model_name=''):
        return is_kimi_k2_thinking_model(self._safe_str(model_name or self._ai_model))

    def _parse_thinking_enabled_from_payload(self, payload):
        """Parse thinking toggle from API/task payload. Default enabled for thinking-capable models."""
        if not isinstance(payload, dict):
            return True
        thinking_obj = payload.get('thinking')
        if isinstance(thinking_obj, dict):
            typ = self._safe_str(thinking_obj.get('type')).strip().lower()
            if typ == 'disabled':
                return False
            if typ == 'enabled':
                return True
        if 'thinking_enabled' in payload:
            return self._safe_bool(payload.get('thinking_enabled'), True)
        return True

    def _apply_thinking_to_input_payload(self, input_payload, request_payload):
        if not isinstance(input_payload, dict):
            input_payload = {}
        input_payload['thinking_enabled'] = self._parse_thinking_enabled_from_payload(request_payload)
        return input_payload

    def _build_kimi_thinking_extra(self, model_name='', thinking_enabled=True):
        """Build thinking extra_body (DeepSeek V4 / Kimi K2) and optional temperature override."""
        return build_thinking_extra(self._safe_str(model_name or self._ai_model), thinking_enabled)

    def _safe_float(self, value, default=0.0):
        try:
            return float(value)
        except Exception:
            return float(default)

    def _json_ok(self, data=None, message='success'):
        return jsonify({'code': 200, 'message': message, 'data': data})

    def _json_error(self, message='bad request', code=400):
        return jsonify({'code': int(code), 'message': self._safe_str(message)}), int(code)

    def _norm_status(self, value, default='DRAFT'):
        text = self._safe_str(value).upper() or default
        return text if text in ('DRAFT', 'ACTIVE', 'INACTIVE', 'ARCHIVED') else default

    def _norm_response_format(self, value, default='json'):
        text = self._safe_str(value).lower() or default
        return text if text in ('json', 'markdown') else default

    def _sanitize_runtime_config(self, value):
        cfg = value if isinstance(value, dict) else {}
        out = dict(cfg)
        # Env-only controls: never expose/edit through Agent&Prompt runtime_config.
        out.pop('model', None)
        out.pop('temperature', None)
        return out

    def _allowed_agent_runtime_keys(self, agent_code):
        code = self._safe_str(agent_code).strip().lower()
        base = {'timeout_sec', 'retry', 'max_tokens', 'response_format', 'next_agents'}
        extra = set()
        if code == 'ai_ask_chat_analyst':
            extra.update({
                'payload_top_tables_limit',
                'payload_graph_edges_limit',
                'payload_code_risks_limit',
                'payload_field_hits_limit',
                'payload_synonym_clusters_limit',
                'payload_asset_classes_limit',
                'question_table_scope_use_ai',
                'question_table_scope_catalog_limit',
                'question_table_scope_max_selected',
                'question_table_scope_timeout_sec',
                'question_table_scope_ai_max_tokens',
                'payload_include_full_field_catalog',
                'payload_field_catalog_limit',
                'include_distinct_samples',
                'distinct_samples_per_field',
                'attachment_retrieval_enabled',
                'attachment_retrieval_chunk_chars',
                'attachment_retrieval_chunk_overlap_chars',
                'attachment_retrieval_max_chunks',
                'attachment_retrieval_max_chunks_per_file',
                'attachment_retrieval_min_score',
                'attachment_retrieval_max_total_chars',
            })
        return base.union(extra)

    def _allowed_skill_step_runtime_keys(self, skill_code, step_code):
        key = (self._safe_str(skill_code).strip().lower(), self._safe_str(step_code).strip().lower())
        mapping = {
            ('relationship', 'table_scope_infer'): {'max_selected_tables'},
            ('relationship', 'pk_fk_extract'): {'max_fields'},
            ('relationship', 'enum_overlap_sql'): {
                'top_n_pairs',
                'max_fk_candidates',
                'max_pk_candidates',
                'max_distinct_values_per_field',
                'min_intersection_count',
                'min_fk_in_pk_ratio',
                'max_overlap_metrics',
            },
            ('relationship', 'relation_fusion'): {'min_confidence'},
            ('relationship', 'result_render'): {
                'artifact_enabled',
                'artifact_async',
                'artifact_table_limit',
                'artifact_edge_limit',
                'artifact_metric_limit',
            },
            ('code', 'table_scope_infer'): {'max_selected_tables'},
            ('code', 'code_field_collect'): {'max_code_rows'},
            ('code', 'distinct_sample_bind'): {'max_samples_per_field'},
            ('code', 'standard_mapping'): {
                'translation_intent_mode',
                'translation_intent_keywords',
                'translation_intent_use_ai',
                'translation_intent_ai_threshold',
                'translation_max_rows',
            },
            ('code', 'code_risk_rank'): {'high_risk_limit', 'uncertain_confidence_threshold'},
            ('code', 'result_render'): set(),
            ('asset', 'table_scope_infer'): {'max_selected_tables'},
            ('asset', 'taxonomy_prepare'): {'l1_l3_mode'},
            ('asset', 'knowledge_retrieve'): {
                'kb_enabled',
                'kb_doc_path',
                'kb_chunk_chars',
                'kb_chunk_overlap',
                'kb_top_k',
                'kb_max_chars',
            },
            ('asset', 'asset_classify'): {'max_asset_rows'},
            ('asset', 'asset_class_rank'): {'max_priority_classes'},
            ('asset', 'result_render'): set(),
            ('lineage', 'table_scope_infer'): {'max_selected_tables'},
            ('lineage', 'lineage_focus_bind'): {'max_focus_tables'},
            ('lineage', 'lineage_path_infer'): {'max_paths', 'max_hops'},
            ('lineage', 'lineage_path_rank'): {'max_ranked_paths'},
            ('lineage', 'result_render'): set(),
            ('synonym', 'table_scope_infer'): {'max_selected_tables'},
            ('synonym', 'synonym_cluster_build'): {'max_clusters'},
            ('synonym', 'synonym_cluster_rank'): {'max_ranked_clusters'},
            ('synonym', 'result_render'): set(),
            ('general', 'table_scope_infer'): {'max_selected_tables'},
            ('general', 'mixed_summarize'): {'max_highlights'},
            ('general', 'general_highlight_rank'): {'max_ranked_highlights'},
            ('general', 'result_render'): set(),
        }
        allowed = mapping.get(key)
        if allowed is None:
            return None
        return set(allowed).union({'timeout_sec', 'retry_count'})

    def _filter_runtime_config_by_allowed(self, cfg, allowed_keys):
        data = cfg if isinstance(cfg, dict) else {}
        if allowed_keys is None:
            return dict(data), []
        filtered = {}
        unused = []
        for k, v in data.items():
            key = self._safe_str(k)
            if key in allowed_keys:
                filtered[key] = v
            else:
                unused.append(key)
        unused_sorted = sorted([x for x in unused if x])
        return filtered, unused_sorted

    def _asset_to_public_dict(self, row):
        data = row.to_dict() if row else {}
        runtime = data.get('runtime_config')
        runtime_clean = self._sanitize_runtime_config(runtime)
        allowed = self._allowed_agent_runtime_keys(data.get('agent_code'))
        effective_runtime, unused_keys = self._filter_runtime_config_by_allowed(runtime_clean, allowed)
        data['runtime_config'] = runtime_clean
        data['effective_runtime_config'] = effective_runtime
        data['runtime_config_allowed_keys'] = sorted(list(allowed))
        data['runtime_config_unused_keys'] = unused_keys
        return data

    def _asset_query(self):
        q = AiAgentPromptAsset.query
        module_code = self._safe_str(request.args.get('module_code')).lower()
        keyword = self._safe_str(request.args.get('keyword')).lower()
        status = self._safe_str(request.args.get('status')).upper()
        enabled = self._safe_str(request.args.get('enabled')).lower()
        if module_code:
            q = q.filter(func.lower(AiAgentPromptAsset.module_code) == module_code)
        if status:
            q = q.filter(func.upper(AiAgentPromptAsset.status) == status)
        if enabled in ('true', 'false'):
            q = q.filter(AiAgentPromptAsset.enabled == (enabled == 'true'))
        if keyword:
            like = f'%{keyword}%'
            q = q.filter(
                or_(
                    func.lower(AiAgentPromptAsset.agent_code).like(like),
                    func.lower(AiAgentPromptAsset.agent_name).like(like),
                    func.lower(AiAgentPromptAsset.scenario_code).like(like),
                    func.lower(AiAgentPromptAsset.module_code).like(like),
                )
            )
        return q

    def agent_prompt_inventory(self):
        self.ensure_schema()
        q = self._asset_query()
        rows = q.all()
        total = len(rows)
        active = 0
        enabled = 0
        modules = {}
        for row in rows:
            if self._safe_str(row.status).upper() == 'ACTIVE':
                active += 1
            if bool(row.enabled):
                enabled += 1
            m = self._safe_str(row.module_code) or 'unknown'
            modules[m] = modules.get(m, 0) + 1

        all_codes = [self._safe_str(r.agent_code) for r in rows if self._safe_str(r.agent_code)]
        latest_test_rows = []
        latest_publish_rows = []
        if all_codes:
            latest_test_rows = (
                AiAgentPromptTestLog.query
                .filter(AiAgentPromptTestLog.agent_code.in_(all_codes))
                .order_by(AiAgentPromptTestLog.created_at.desc(), AiAgentPromptTestLog.id.desc())
                .limit(500)
                .all()
            )
            latest_publish_rows = (
                AiAgentPromptPublishRecord.query
                .filter(AiAgentPromptPublishRecord.agent_code.in_(all_codes))
                .order_by(AiAgentPromptPublishRecord.created_at.desc(), AiAgentPromptPublishRecord.id.desc())
                .limit(500)
                .all()
            )

        failed_test = sum(1 for x in latest_test_rows if self._safe_str(x.status).upper() == 'FAILED')
        total_test = len(latest_test_rows)
        failed_rate = round((failed_test * 100.0 / total_test), 2) if total_test else 0.0

        latest_publish_map = {}
        for item in latest_publish_rows:
            code = self._safe_str(item.agent_code)
            if code and code not in latest_publish_map:
                latest_publish_map[code] = item.to_dict()

        result_items = []
        for row in rows:
            one = row.to_dict()
            one['latest_publish'] = latest_publish_map.get(self._safe_str(row.agent_code))
            result_items.append(one)

        expected_codes = [
            'table_type_classifier',
            'lifecycle_classifier',
            'table_analysis_reporter',
            'table_business_semantic',
            'table_analysis_json_repair',
            'standard_match_recheck',
            'ai_ask_chat_analyst',
        ]
        present = {self._safe_str(x.get('agent_code')) for x in result_items}
        missing = [c for c in expected_codes if c not in present]

        return self._json_ok({
            'summary': {
                'total_assets': total,
                'active_assets': active,
                'enabled_assets': enabled,
                'modules': modules,
                'recent_test_failed_rate': failed_rate,
                'expected_core_agent_codes': expected_codes,
                'missing_core_agent_codes': missing,
                'core_coverage_percent': round((len(expected_codes) - len(missing)) * 100.0 / len(expected_codes), 2) if expected_codes else 100.0,
            },
            'items': result_items,
        })

    def list_agent_prompt_assets(self):
        self.ensure_schema()
        page = max(1, self._safe_int(request.args.get('page'), 1))
        per_page = max(1, min(self._safe_int(request.args.get('per_page'), 20), 200))
        q = self._asset_query().order_by(AiAgentPromptAsset.updated_at.desc(), AiAgentPromptAsset.id.desc())
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return self._json_ok({
            'items': [self._asset_to_public_dict(x) for x in pagination.items],
            'total': pagination.total,
            'page': page,
            'per_page': per_page,
            'pages': pagination.pages,
        })

    def _get_asset_by_ref(self, asset_ref):
        ref = self._safe_str(asset_ref)
        if not ref:
            return None
        row = AiAgentPromptAsset.query.filter_by(asset_id=ref).first()
        if row:
            return row
        row = AiAgentPromptAsset.query.filter_by(agent_code=ref).first()
        if row:
            return row
        if ref.isdigit():
            return AiAgentPromptAsset.query.filter_by(id=int(ref)).first()
        return None

    def get_agent_prompt_asset_detail(self, asset_ref):
        self.ensure_schema()
        row = self._get_asset_by_ref(asset_ref)
        if not row:
            return self._json_error('Agent asset not found', 404)
        return self._json_ok(self._asset_to_public_dict(row))

    def update_agent_prompt_asset(self, asset_ref):
        self.ensure_schema()
        row = self._get_asset_by_ref(asset_ref)
        if not row:
            return self._json_error('Agent asset not found', 404)

        payload = request.get_json() or {}
        changed = False

        simple_map = {
            'agent_name': 200,
            'module_code': 80,
            'scenario_code': 120,
            'description': 4000,
            'llm_provider': 40,
            'prompt_system': 20000,
            'prompt_user_template': 30000,
        }
        for key, max_len in simple_map.items():
            if key not in payload:
                continue
            value = self._safe_str(payload.get(key))
            if len(value) > max_len:
                return self._json_error(f'{key} too long (max {max_len})', 400)
            if self._safe_str(getattr(row, key, '')) != value:
                setattr(row, key, value)
                changed = True

        if 'response_format' in payload:
            rf = self._norm_response_format(payload.get('response_format'), default='json')
            if self._safe_str(row.response_format).lower() != rf:
                row.response_format = rf
                changed = True
        if 'status' in payload:
            st = self._norm_status(payload.get('status'), default='DRAFT')
            if self._safe_str(row.status).upper() != st:
                row.status = st
                changed = True
        if 'enabled' in payload:
            enabled = bool(payload.get('enabled'))
            if bool(row.enabled) != enabled:
                row.enabled = enabled
                changed = True

        json_fields = (
            ('input_schema', 'input_schema_json'),
            ('output_schema', 'output_schema_json'),
            ('runtime_config', 'runtime_config_json'),
            ('guardrail', 'guardrail_json'),
            ('tags', 'tags_json'),
        )
        for payload_key, model_key in json_fields:
            if payload_key not in payload:
                continue
            value = payload.get(payload_key)
            if value is None:
                value = {} if payload_key != 'tags' else []
            if payload_key == 'tags' and not isinstance(value, list):
                return self._json_error('tags must be array', 400)
            if payload_key != 'tags' and not isinstance(value, (dict, list)):
                return self._json_error(f'{payload_key} must be object or array', 400)
            if payload_key == 'runtime_config' and isinstance(value, dict):
                value = self._sanitize_runtime_config(value)
                allowed = self._allowed_agent_runtime_keys(row.agent_code)
                value, _unused = self._filter_runtime_config_by_allowed(value, allowed)
            json_value = self._json_dumps(value, ensure_ascii=False)
            if self._safe_str(getattr(row, model_key, '')) != json_value:
                setattr(row, model_key, json_value)
                changed = True

        env_model = self._safe_str(self._ai_model) or 'unknown'
        if self._safe_str(row.llm_model) != env_model:
            row.llm_model = env_model
            changed = True

        if changed:
            row.version_no = int(row.version_no or 1) + 1
            row.updated_by = self._current_user_id()
            row.updated_at = beijing_now()
            db.session.commit()
        return self._json_ok(self._asset_to_public_dict(row))

    def publish_agent_prompt_asset(self, asset_ref):
        self.ensure_schema()
        row = self._get_asset_by_ref(asset_ref)
        if not row:
            return self._json_error('Agent asset not found', 404)
        payload = request.get_json() or {}
        action = self._safe_str(payload.get('action')).upper() or 'PUBLISH'
        if action not in ('PUBLISH', 'ROLLBACK'):
            return self._json_error('action must be PUBLISH or ROLLBACK', 400)

        target_version = int(row.version_no or 1)
        if action == 'ROLLBACK':
            rollback_version = self._safe_int(payload.get('rollback_version'), 0)
            if rollback_version <= 0:
                rollback_version = int(row.last_published_version or 0)
            if rollback_version <= 0:
                return self._json_error('rollback target version not found', 400)
            target_version = rollback_version

        row.status = 'ACTIVE'
        row.last_published_version = target_version
        row.updated_by = self._current_user_id()
        row.updated_at = beijing_now()

        publish = AiAgentPromptPublishRecord(
            publish_id=self._generate_id('AAPUB'),
            agent_code=row.agent_code,
            version_no=target_version,
            action=action,
            status='SUCCESS',
            notes=self._safe_str(payload.get('notes')) or ('manual publish' if action == 'PUBLISH' else 'manual rollback'),
            payload_json=self._json_dumps(
                {'asset_id': row.asset_id, 'agent_code': row.agent_code, 'version_no': target_version},
                ensure_ascii=False,
            ),
            created_by=self._current_user_id(),
        )
        db.session.add(publish)
        db.session.commit()
        return self._json_ok({'asset': self._asset_to_public_dict(row), 'publish': publish.to_dict()})

    def list_agent_prompt_publish_records(self, asset_ref=None):
        self.ensure_schema()
        q = AiAgentPromptPublishRecord.query
        ref = self._safe_str(asset_ref or request.args.get('asset_ref'))
        if ref:
            row = self._get_asset_by_ref(ref)
            if row:
                q = q.filter(AiAgentPromptPublishRecord.agent_code == row.agent_code)
            else:
                q = q.filter(AiAgentPromptPublishRecord.agent_code == ref)
        q = q.order_by(AiAgentPromptPublishRecord.created_at.desc(), AiAgentPromptPublishRecord.id.desc())
        page = max(1, self._safe_int(request.args.get('page'), 1))
        per_page = max(1, min(self._safe_int(request.args.get('per_page'), 50), 200))
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return self._json_ok({
            'items': [x.to_dict() for x in pagination.items],
            'total': pagination.total,
            'page': page,
            'per_page': per_page,
            'pages': pagination.pages,
        })

    def list_agent_prompt_test_logs(self, asset_ref=None):
        self.ensure_schema()
        q = AiAgentPromptTestLog.query
        ref = self._safe_str(asset_ref or request.args.get('asset_ref'))
        if ref:
            row = self._get_asset_by_ref(ref)
            if row:
                q = q.filter(AiAgentPromptTestLog.agent_code == row.agent_code)
            else:
                q = q.filter(AiAgentPromptTestLog.agent_code == ref)
        q = q.order_by(AiAgentPromptTestLog.created_at.desc(), AiAgentPromptTestLog.id.desc())
        page = max(1, self._safe_int(request.args.get('page'), 1))
        per_page = max(1, min(self._safe_int(request.args.get('per_page'), 50), 200))
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return self._json_ok({
            'items': [x.to_dict() for x in pagination.items],
            'total': pagination.total,
            'page': page,
            'per_page': per_page,
            'pages': pagination.pages,
        })

    def list_agent_prompt_invocation_logs(self, asset_ref=None):
        self.ensure_schema()
        q = AiAgentPromptInvocationLog.query
        ref = self._safe_str(asset_ref or request.args.get('asset_ref'))
        if ref:
            row = self._get_asset_by_ref(ref)
            if row:
                q = q.filter(AiAgentPromptInvocationLog.agent_code == row.agent_code)
            else:
                q = q.filter(AiAgentPromptInvocationLog.agent_code == ref)
        status = self._safe_str(request.args.get('status')).upper()
        if status:
            q = q.filter(func.upper(AiAgentPromptInvocationLog.status) == status)
        q = q.order_by(AiAgentPromptInvocationLog.created_at.desc(), AiAgentPromptInvocationLog.id.desc())
        page = max(1, self._safe_int(request.args.get('page'), 1))
        per_page = max(1, min(self._safe_int(request.args.get('per_page'), 50), 200))
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return self._json_ok({
            'items': [x.to_dict() for x in pagination.items],
            'total': pagination.total,
            'page': page,
            'per_page': per_page,
            'pages': pagination.pages,
        })

    def list_agent_providers(self):
        self.ensure_schema()
        q = AiAgentProvider.query
        keyword = self._safe_str(request.args.get('keyword')).strip().lower()
        enabled = self._safe_str(request.args.get('enabled')).strip().lower()
        if enabled in ('true', 'false'):
            q = q.filter(AiAgentProvider.enabled == (enabled == 'true'))
        if keyword:
            like = f'%{keyword}%'
            q = q.filter(
                or_(
                    func.lower(AiAgentProvider.provider_code).like(like),
                    func.lower(AiAgentProvider.provider_name).like(like),
                    func.lower(AiAgentProvider.endpoint).like(like),
                )
            )
        rows = q.order_by(AiAgentProvider.provider_code.asc(), AiAgentProvider.id.asc()).all()
        return self._json_ok([x.to_dict() for x in rows])

    def update_agent_provider(self, provider_ref):
        self.ensure_schema()
        row = self._get_provider(provider_ref)
        if not row:
            return self._json_error('Provider not found', 404)
        payload = request.get_json(silent=True) or {}
        changed = False

        if 'provider_name' in payload:
            provider_name = self._safe_str(payload.get('provider_name')).strip()
            if not provider_name:
                return self._json_error('provider_name is required', 400)
            if self._safe_str(row.provider_name) != provider_name:
                row.provider_name = provider_name
                changed = True

        if 'endpoint' in payload:
            endpoint = self._safe_str(payload.get('endpoint')).strip()
            if len(endpoint) > 500:
                return self._json_error('endpoint too long (max 500)', 400)
            if self._safe_str(row.endpoint) != endpoint:
                row.endpoint = endpoint
                changed = True

        if 'auth_type' in payload:
            auth_type = self._safe_str(payload.get('auth_type')).strip().lower() or 'none'
            if auth_type not in ('none', 'bearer', 'api_key'):
                return self._json_error('auth_type must be none/bearer/api_key', 400)
            if self._safe_str(row.auth_type).lower() != auth_type:
                row.auth_type = auth_type
                changed = True

        if 'auth_secret_ref' in payload:
            auth_secret_ref = self._safe_str(payload.get('auth_secret_ref')).strip()
            if len(auth_secret_ref) > 120:
                return self._json_error('auth_secret_ref too long (max 120)', 400)
            if self._safe_str(row.auth_secret_ref) != auth_secret_ref:
                row.auth_secret_ref = auth_secret_ref
                changed = True

        if 'enabled' in payload:
            enabled_val = bool(payload.get('enabled'))
            if bool(row.enabled) != enabled_val:
                row.enabled = enabled_val
                changed = True

        if 'timeout_sec' in payload:
            timeout_sec = self._safe_int(payload.get('timeout_sec'), int(row.timeout_sec or self._dify_timeout_sec or 120))
            if timeout_sec <= 0:
                return self._json_error('timeout_sec must be positive integer', 400)
            if int(row.timeout_sec or 0) != timeout_sec:
                row.timeout_sec = timeout_sec
                changed = True

        if 'retry_count' in payload:
            retry_count = self._safe_int(payload.get('retry_count'), int(row.retry_count or 1))
            if retry_count <= 0:
                return self._json_error('retry_count must be positive integer', 400)
            if int(row.retry_count or 0) != retry_count:
                row.retry_count = retry_count
                changed = True

        if 'extra_config' in payload:
            extra_cfg = payload.get('extra_config')
            if extra_cfg is None:
                extra_cfg = {}
            if not isinstance(extra_cfg, dict):
                return self._json_error('extra_config must be object', 400)
            extra_json = self._json_dumps(extra_cfg, ensure_ascii=False)
            if self._safe_str(row.extra_config_json) != extra_json:
                row.extra_config_json = extra_json
                changed = True

        if changed:
            row.updated_by = self._current_user_id()
            row.updated_at = beijing_now()
            db.session.commit()
        return self._json_ok(row.to_dict())

    def test_agent_provider(self, provider_ref):
        self.ensure_schema()
        row = self._get_provider(provider_ref)
        if not row:
            return self._json_error('Provider not found', 404)
        if not bool(row.enabled):
            return self._json_error('Provider disabled', 400)

        payload = request.get_json(silent=True) or {}
        latency_ms = 0
        try:
            started = datetime.now()
            if self._safe_str(row.provider_code).lower() == 'local':
                latency_ms = int(max(0.0, (datetime.now() - started).total_seconds()) * 1000)
                return self._json_ok({'provider_code': 'local', 'status': 'SUCCESS', 'latency_ms': latency_ms})
            if self._safe_str(row.provider_code).lower() == 'dify':
                dummy_payload = {
                    'run_id': 'TEST',
                    'task_id': 'TEST',
                    'session_id': 'TEST',
                    'source_id': self._safe_str(payload.get('source_id')),
                    'analysis_type': self._safe_str(payload.get('analysis_type')) or 'general',
                    'skill_code': self._safe_str(payload.get('skill_code')) or 'general',
                    'ask_text': self._safe_str(payload.get('ask_text')) or 'ping',
                    'context_messages': [],
                    'attachments': [],
                    'related_table_names': [],
                    'dataset': {},
                    'built': {},
                }
                tmp_binding = AiAskSkillProviderBinding(
                    binding_id='TMP',
                    skill_code=self._safe_str(payload.get('skill_code')) or 'general',
                    provider_code='dify',
                    remote_app_id=self._safe_str(payload.get('remote_app_id')),
                    request_template_json=self._json_dumps(payload.get('request_template') or {}, ensure_ascii=False),
                    response_mapping_json=self._json_dumps({}, ensure_ascii=False),
                    version_no=1,
                    status='DRAFT',
                    is_default=False,
                )
                res = self._invoke_dify_provider(provider=row, binding=tmp_binding, payload=dummy_payload)
                latency_ms = int((res.get('structured') or {}).get('provider_result', {}).get('latency_ms') or 0)
                return self._json_ok(
                    {
                        'provider_code': 'dify',
                        'status': self._safe_str(res.get('llm_status')) or 'SUCCESS',
                        'latency_ms': latency_ms,
                        'summary': self._safe_str(res.get('summary')),
                    }
                )
            return self._json_error('Unsupported provider', 400)
        except Exception as e:
            return self._json_error(f'Provider test failed: {self._safe_str(e)}', 500)

    def list_skill_provider_bindings(self):
        self.ensure_schema()
        q = AiAskSkillProviderBinding.query
        skill_code = self._safe_str(request.args.get('skill_code')).strip()
        status = self._safe_str(request.args.get('status')).strip().upper()
        provider_code = self._safe_str(request.args.get('provider_code')).strip().lower()
        if skill_code:
            q = q.filter(AiAskSkillProviderBinding.skill_code == skill_code)
        if status:
            q = q.filter(func.upper(AiAskSkillProviderBinding.status) == status)
        if provider_code:
            q = q.filter(func.lower(AiAskSkillProviderBinding.provider_code) == provider_code)
        rows = q.order_by(AiAskSkillProviderBinding.skill_code.asc(), AiAskSkillProviderBinding.id.asc()).all()
        return self._json_ok([x.to_dict() for x in rows])

    def update_skill_provider_binding(self, skill_ref):
        self.ensure_schema()
        skill = self._get_skill_by_ref(skill_ref)
        if not skill:
            return self._json_error('Skill not found', 404)
        skill_code = self._safe_str(skill.skill_code)
        row = self._resolve_skill_provider_binding(skill_code)
        if row is None:
            row = AiAskSkillProviderBinding(
                binding_id=self._generate_id('ASPB'),
                skill_code=skill_code,
                provider_code='local',
                request_template_json=self._json_dumps({'mode': 'local_default'}, ensure_ascii=False),
                response_mapping_json=self._json_dumps({'summary': 'summary', 'markdown': 'markdown'}, ensure_ascii=False),
                version_no=1,
                status='DRAFT',
                is_default=True,
                created_by=self._current_user_id(),
                updated_by=self._current_user_id(),
            )
            db.session.add(row)
            db.session.flush()
        payload = request.get_json(silent=True) or {}
        changed = False

        if 'provider_code' in payload:
            provider_code = self._norm_provider_code(payload.get('provider_code'), default='local')
            if self._safe_str(row.provider_code).lower() != provider_code:
                row.provider_code = provider_code
                changed = True

        if 'remote_app_id' in payload:
            remote_app_id = self._safe_str(payload.get('remote_app_id')).strip()
            if len(remote_app_id) > 120:
                return self._json_error('remote_app_id too long (max 120)', 400)
            if self._safe_str(row.remote_app_id) != remote_app_id:
                row.remote_app_id = remote_app_id
                changed = True

        if 'remote_flow_id' in payload:
            remote_flow_id = self._safe_str(payload.get('remote_flow_id')).strip()
            if len(remote_flow_id) > 120:
                return self._json_error('remote_flow_id too long (max 120)', 400)
            if self._safe_str(row.remote_flow_id) != remote_flow_id:
                row.remote_flow_id = remote_flow_id
                changed = True

        if 'status' in payload:
            status = self._norm_binding_status(payload.get('status'), default='DRAFT')
            if self._safe_str(row.status).upper() != status:
                row.status = status
                changed = True

        if 'is_default' in payload:
            is_default = bool(payload.get('is_default'))
            if bool(row.is_default) != is_default:
                row.is_default = is_default
                changed = True

        if 'request_template' in payload:
            req_tpl = payload.get('request_template')
            if req_tpl is None:
                req_tpl = {}
            if not isinstance(req_tpl, dict):
                return self._json_error('request_template must be object', 400)
            req_tpl_json = self._json_dumps(req_tpl, ensure_ascii=False)
            if self._safe_str(row.request_template_json) != req_tpl_json:
                row.request_template_json = req_tpl_json
                changed = True

        if 'response_mapping' in payload:
            resp_map = payload.get('response_mapping')
            if resp_map is None:
                resp_map = {}
            if not isinstance(resp_map, dict):
                return self._json_error('response_mapping must be object', 400)
            resp_map_json = self._json_dumps(resp_map, ensure_ascii=False)
            if self._safe_str(row.response_mapping_json) != resp_map_json:
                row.response_mapping_json = resp_map_json
                changed = True

        if changed:
            row.version_no = int(row.version_no or 1) + 1
            row.updated_by = self._current_user_id()
            row.updated_at = beijing_now()
            db.session.commit()
        return self._json_ok(row.to_dict())

    def publish_skill_provider_binding(self, skill_ref):
        self.ensure_schema()
        skill = self._get_skill_by_ref(skill_ref)
        if not skill:
            return self._json_error('Skill not found', 404)
        skill_code = self._safe_str(skill.skill_code)
        row = self._resolve_skill_provider_binding(skill_code)
        if row is None:
            return self._json_error('Skill binding not found', 404)
        payload = request.get_json(silent=True) or {}
        action = self._safe_str(payload.get('action')).strip().upper() or 'PUBLISH'
        if action not in ('PUBLISH', 'ROLLBACK'):
            return self._json_error('action must be PUBLISH/ROLLBACK', 400)
        if action == 'PUBLISH':
            row.status = 'ACTIVE'
            row.updated_at = beijing_now()
            row.updated_by = self._current_user_id()
            release = AiConfigRelease(
                release_id=self._generate_id('AREL'),
                scope='skill_binding',
                scope_ref=skill_code,
                version_no=int(row.version_no or 1),
                snapshot_json=self._json_dumps(row.to_dict(), ensure_ascii=False),
                notes=self._safe_str(payload.get('notes')) or 'publish skill binding',
                created_by=self._current_user_id(),
            )
            db.session.add(release)
            db.session.commit()
            return self._json_ok({'binding': row.to_dict(), 'release': release.to_dict()})

        rollback_version = self._safe_int(payload.get('rollback_version'), 0)
        if rollback_version <= 0:
            return self._json_error('rollback_version must be positive', 400)
        release = (
            AiConfigRelease.query
            .filter(AiConfigRelease.scope == 'skill_binding')
            .filter(AiConfigRelease.scope_ref == skill_code)
            .filter(AiConfigRelease.version_no == rollback_version)
            .order_by(AiConfigRelease.created_at.desc(), AiConfigRelease.id.desc())
            .first()
        )
        if not release:
            return self._json_error('rollback release not found', 404)
        snap = parse_json_field(release.snapshot_json, {})
        if not isinstance(snap, dict):
            return self._json_error('invalid rollback snapshot', 500)
        row.provider_code = self._norm_provider_code(snap.get('provider_code'), default='local')
        row.remote_app_id = self._safe_str(snap.get('remote_app_id'))
        row.remote_flow_id = self._safe_str(snap.get('remote_flow_id'))
        row.request_template_json = self._json_dumps(snap.get('request_template') if isinstance(snap.get('request_template'), dict) else {}, ensure_ascii=False)
        row.response_mapping_json = self._json_dumps(snap.get('response_mapping') if isinstance(snap.get('response_mapping'), dict) else {}, ensure_ascii=False)
        row.status = self._norm_binding_status(snap.get('status'), default='ACTIVE')
        row.is_default = bool(snap.get('is_default'))
        row.version_no = int(snap.get('version_no') or rollback_version)
        row.updated_at = beijing_now()
        row.updated_by = self._current_user_id()
        db.session.commit()
        return self._json_ok({'binding': row.to_dict(), 'rollback_release': release.to_dict()})

    def list_provider_invocation_logs(self):
        self.ensure_schema()
        q = AiProviderInvocationLog.query
        run_id = self._safe_str(request.args.get('run_id')).strip()
        skill_code = self._safe_str(request.args.get('skill_code')).strip()
        provider_code = self._safe_str(request.args.get('provider_code')).strip().lower()
        if run_id:
            q = q.filter(AiProviderInvocationLog.run_id == run_id)
        if skill_code:
            q = q.filter(AiProviderInvocationLog.skill_code == skill_code)
        if provider_code:
            q = q.filter(func.lower(AiProviderInvocationLog.provider_code) == provider_code)
        q = q.order_by(AiProviderInvocationLog.created_at.desc(), AiProviderInvocationLog.id.desc())
        page = max(1, self._safe_int(request.args.get('page'), 1))
        per_page = max(1, min(self._safe_int(request.args.get('per_page'), 50), 200))
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return self._json_ok(
            {
                'items': [x.to_dict() for x in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            }
        )

    def list_config_releases(self):
        self.ensure_schema()
        q = AiConfigRelease.query
        scope = self._safe_str(request.args.get('scope')).strip()
        scope_ref = self._safe_str(request.args.get('scope_ref')).strip()
        if scope:
            q = q.filter(AiConfigRelease.scope == scope)
        if scope_ref:
            q = q.filter(AiConfigRelease.scope_ref == scope_ref)
        q = q.order_by(AiConfigRelease.created_at.desc(), AiConfigRelease.id.desc())
        page = max(1, self._safe_int(request.args.get('page'), 1))
        per_page = max(1, min(self._safe_int(request.args.get('per_page'), 50), 200))
        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        return self._json_ok(
            {
                'items': [x.to_dict() for x in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            }
        )

    def _build_test_prompt_by_asset(self, row, ask_text, source_id=''):
        prompt = self._safe_str(row.prompt_user_template)
        replacements = {
            '{{ask_text}}': self._safe_str(ask_text),
            '{{source_id}}': self._safe_str(source_id),
            '{{payload_json}}': self._json_dumps(
                {'ask_text': ask_text, 'source_id': source_id, 'agent_code': row.agent_code},
                ensure_ascii=False,
            ),
        }
        for k, v in replacements.items():
            prompt = prompt.replace(k, v)
        return prompt

    def test_agent_prompt_asset(self, asset_ref):
        self.ensure_schema()
        row = self._get_asset_by_ref(asset_ref)
        if not row:
            return self._json_error('Agent asset not found', 404)

        payload = request.get_json() or {}
        ask_text = self._safe_str(payload.get('input_text') or payload.get('ask_text'))
        source_id = self._safe_str(payload.get('source_id'))
        if not ask_text:
            return self._json_error('input_text is required', 400)

        status = 'SUCCESS'
        error_message = ''
        output_text = ''
        output_json_obj = {}
        tokens_input = 0
        tokens_output = 0
        latency_ms = 0
        model_name = self._safe_str(self._ai_model) or 'unknown'

        prompt_system = self._safe_str(row.prompt_system)
        prompt_user = self._build_test_prompt_by_asset(row, ask_text, source_id=source_id)
        started_at = datetime.utcnow()
        try:
            if self._ai_ready():
                content, resp_json = self._call_openai_chat(
                    [
                        {'role': 'system', 'content': prompt_system},
                        {'role': 'user', 'content': prompt_user},
                    ],
                    timeout_sec=self._safe_int((payload.get('timeout_sec') or (parse_json_field(row.runtime_config_json, {}).get('timeout_sec')) or self._ai_timeout_sec), self._ai_timeout_sec),
                    temperature=float(self._ai_temperature),
                    extra_payload={
                        'max_tokens': self._safe_int(
                            payload.get('max_tokens') or parse_json_field(row.runtime_config_json, {}).get('max_tokens') or self._ai_max_tokens,
                            self._ai_max_tokens,
                        )
                    },
                )
                output_text = self._safe_str(content)
                if self._norm_response_format(row.response_format, default='json') == 'json':
                    output_json_obj = self._parse_json_from_text(content)
                ti, to = self._extract_token_usage(resp_json)
                tokens_input = ti
                tokens_output = to
                if isinstance(resp_json, dict) and self._safe_str(resp_json.get('model')):
                    model_name = self._safe_str(resp_json.get('model'))
            else:
                output_text = f"模拟测试（未连接LLM）：{ask_text[:400]}"
                output_json_obj = {
                    'status': 'DEGRADED',
                    'reason': 'AI not configured, used dry-run mode',
                    'echo': ask_text[:1000],
                }
                status = 'DEGRADED'
        except Exception as err:
            status = 'FAILED'
            error_message = self._safe_str(err)[:2000]
            output_text = ''
            output_json_obj = {}
        finally:
            ended_at = datetime.utcnow()
            latency_ms = int(max(0.0, (ended_at - started_at).total_seconds()) * 1000)

        test_log = AiAgentPromptTestLog(
            test_id=self._generate_id('AAT'),
            agent_code=row.agent_code,
            source_id=source_id or None,
            input_text=ask_text,
            status=status,
            llm_model=model_name,
            response_format=self._norm_response_format(row.response_format, default='json'),
            output_text=output_text if output_text else None,
            output_json=self._json_dumps(output_json_obj, ensure_ascii=False) if output_json_obj else None,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            latency_ms=latency_ms,
            error_message=error_message or None,
            created_by=self._current_user_id(),
        )
        db.session.add(test_log)

        invoke_log = AiAgentPromptInvocationLog(
            invoke_id=self._generate_id('AAI'),
            agent_code=row.agent_code,
            scene_code=row.scenario_code,
            source_id=source_id or None,
            request_json=self._json_dumps(
                {
                    'input_text': ask_text,
                    'prompt_system': prompt_system[:3000],
                    'prompt_user': prompt_user[:6000],
                    'runtime': parse_json_field(row.runtime_config_json, {}),
                },
                ensure_ascii=False,
            ),
            response_json=self._json_dumps(
                {
                    'output_text': output_text[:8000],
                    'output_json': output_json_obj,
                },
                ensure_ascii=False,
            ),
            status=status,
            llm_model=model_name,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            latency_ms=latency_ms,
            error_message=error_message or None,
            created_by=self._current_user_id(),
        )
        db.session.add(invoke_log)
        db.session.commit()

        return self._json_ok({
            'agent': self._asset_to_public_dict(row),
            'test': test_log.to_dict(),
            'invoke': invoke_log.to_dict(),
        })

    def _norm_skill_code(self, value, default='relationship'):
        code = self._safe_str(value).strip().lower()
        allowed = {'relationship', 'code', 'asset', 'general', 'lineage', 'synonym'}
        if code in allowed:
            return code
        return default

    def _analysis_type_to_skill_code(self, analysis_type):
        at = self._safe_str(analysis_type).strip().lower()
        if at == 'relation':
            return 'relationship'
        if at in ('code', 'asset', 'lineage', 'synonym', 'general'):
            return at
        return ''

    def _skill_code_to_analysis_type(self, skill_code):
        sc = self._safe_str(skill_code).strip().lower()
        if sc == 'relationship':
            return 'relation'
        if sc in ('code', 'asset', 'lineage', 'synonym', 'general'):
            return sc
        return ''

    def _skill_code_to_name(self, skill_code):
        sc = self._safe_str(skill_code).strip().lower()
        mapping = {
            'relationship': '表间关联关系分析',
            'code': '代码字段体系梳理',
            'asset': '数据资产分类建议',
            'lineage': '数据血缘链路分析',
            'synonym': '同义字段多源追踪',
            'general': '综合问数分析',
        }
        return mapping.get(sc, '综合问数分析')

    def _build_skill_scope_prompt_hint(self, skill_code):
        sc = self._safe_str(skill_code).strip().lower()
        hints = {
            'relationship': '仅回答表关系/主外键候选/值域重叠证据，不扩展到资产分类或泛化业务结论。',
            'code': '仅回答代码字段、枚举值、标准代码匹配与不确定项，不扩展到关系图或资产分级。',
            'asset': '仅回答资产分类分级与治理建议，需以表级探查结果为依据，不做字段级臆测。',
            'lineage': '仅回答上下游链路、可达路径与节点关系，不输出无证据的业务语义判断。',
            'synonym': '仅回答同义字段簇与跨表对齐线索，不扩展到资产分类或质量结论。',
            'general': '可综合回答，但所有结论必须回链到探查结果证据。',
        }
        return hints.get(sc, hints['general'])

    def _resolve_session_skill_context(self, session_id):
        sid = self._safe_str(session_id)
        if not sid:
            return {}
        session = AiAskSession.query.filter_by(session_id=sid).first()
        if not session:
            return {}
        ctx = parse_json_field(getattr(session, 'context_json', None), {})
        if not isinstance(ctx, dict):
            return {}
        skill_obj = ctx.get('current_skill') if isinstance(ctx.get('current_skill'), dict) else {}
        if not isinstance(skill_obj, dict):
            return {}
        return {
            'skill_code': self._safe_str(skill_obj.get('skill_code')).strip().lower(),
            'analysis_type': self._safe_str(skill_obj.get('analysis_type')).strip().lower(),
            'run_id': self._safe_str(skill_obj.get('run_id')),
            'result_id': self._safe_str(skill_obj.get('result_id')),
            'updated_at': self._safe_str(skill_obj.get('updated_at')),
        }

    def _apply_session_skill_context(self, session, *, skill_code='', analysis_type='', run_id='', result_id=''):
        if session is None:
            return
        ctx = parse_json_field(getattr(session, 'context_json', None), {})
        if not isinstance(ctx, dict):
            ctx = {}
        existing = ctx.get('current_skill') if isinstance(ctx.get('current_skill'), dict) else {}
        if not isinstance(existing, dict):
            existing = {}
        sc = self._norm_skill_code(skill_code or existing.get('skill_code'), default='general')
        at = self._safe_str(analysis_type or existing.get('analysis_type')).strip().lower()
        if not at:
            at = self._skill_code_to_analysis_type(sc) or 'general'
        current_skill = {
            'skill_code': sc,
            'skill_name': self._skill_code_to_name(sc),
            'analysis_type': at,
            'run_id': self._safe_str(run_id or existing.get('run_id')),
            'result_id': self._safe_str(result_id or existing.get('result_id')),
            'updated_at': beijing_now().isoformat(),
        }
        ctx['current_skill'] = current_skill
        session.context_json = self._json_dumps(ctx, ensure_ascii=False)
        session.updated_at = beijing_now()

    def _get_skill_by_ref(self, skill_ref):
        ref = self._safe_str(skill_ref)
        if not ref:
            return None
        row = AiAskSkill.query.filter_by(skill_id=ref).first()
        if row:
            return row
        row = AiAskSkill.query.filter_by(skill_code=ref).first()
        if row:
            return row
        if ref.isdigit():
            return AiAskSkill.query.filter_by(id=int(ref)).first()
        return None

    def _skill_to_public_dict(self, row):
        payload = row.to_dict() if row else {}
        if not payload:
            return payload
        skill_runtime = payload.get('runtime_config')
        skill_runtime_clean = skill_runtime if isinstance(skill_runtime, dict) else {}
        payload['runtime_config'] = dict(skill_runtime_clean)
        payload['effective_runtime_config'] = dict(skill_runtime_clean)
        payload['runtime_config_allowed_keys'] = sorted(list(skill_runtime_clean.keys()))
        payload['runtime_config_unused_keys'] = []
        steps = (
            AiAskSkillStep.query
            .filter(AiAskSkillStep.skill_code == self._safe_str(row.skill_code))
            .order_by(AiAskSkillStep.step_order.asc(), AiAskSkillStep.id.asc())
            .all()
        )
        payload['steps'] = [self._skill_step_to_public_dict(x) for x in steps]
        return payload

    def _skill_step_to_public_dict(self, row):
        payload = row.to_dict() if row else {}
        if not payload:
            return payload
        skill_code = payload.get('skill_code')
        step_code = payload.get('step_code')
        cfg = payload.get('runtime_config') if isinstance(payload.get('runtime_config'), dict) else {}
        allowed = self._allowed_skill_step_runtime_keys(skill_code, step_code)
        effective_runtime, unused_keys = self._filter_runtime_config_by_allowed(cfg, allowed)
        timeout_sec = self._safe_int(payload.get('timeout_sec'), 0)
        retry_count = self._safe_int(payload.get('retry_count'), 0)
        if timeout_sec > 0:
            effective_runtime['timeout_sec'] = int(timeout_sec)
        if retry_count > 0:
            effective_runtime['retry_count'] = int(retry_count)
        payload['runtime_config'] = dict(cfg)
        payload['effective_runtime_config'] = effective_runtime
        payload['runtime_config_allowed_keys'] = sorted(list(allowed or []))
        payload['runtime_config_unused_keys'] = unused_keys
        return payload

    def list_skills(self):
        self.ensure_schema()
        include_all = self._safe_str(request.args.get('all')).lower() in ('1', 'true', 'yes', 'y')
        q = AiAskSkill.query
        if not include_all:
            q = q.filter(func.upper(AiAskSkill.status).in_(['ACTIVE', 'DRAFT']))
        rows = q.order_by(AiAskSkill.skill_code.asc(), AiAskSkill.id.asc()).all()
        return self._json_ok([self._skill_to_public_dict(x) for x in rows])

    def get_skill_detail(self, skill_ref):
        self.ensure_schema()
        row = self._get_skill_by_ref(skill_ref)
        if not row:
            return self._json_error('Skill not found', 404)
        return self._json_ok(self._skill_to_public_dict(row))

    def update_skill(self, skill_ref):
        self.ensure_schema()
        row = self._get_skill_by_ref(skill_ref)
        if not row:
            return self._json_error('Skill not found', 404)
        payload = request.get_json() or {}
        changed = False

        if 'skill_name' in payload:
            name = self._safe_str(payload.get('skill_name')).strip()
            if not name:
                return self._json_error('skill_name is required', 400)
            if len(name) > 200:
                return self._json_error('skill_name too long (max 200)', 400)
            if self._safe_str(row.skill_name) != name:
                row.skill_name = name
                changed = True

        if 'description' in payload:
            desc = self._safe_str(payload.get('description'))
            if self._safe_str(row.description) != desc:
                row.description = desc
                changed = True

        if 'status' in payload:
            status = self._safe_str(payload.get('status')).upper()
            if status not in ('ACTIVE', 'DRAFT', 'INACTIVE'):
                return self._json_error('status must be ACTIVE/DRAFT/INACTIVE', 400)
            if self._safe_str(row.status).upper() != status:
                row.status = status
                changed = True

        if 'routing_keywords' in payload:
            rk = payload.get('routing_keywords')
            if rk is None:
                rk = []
            if not isinstance(rk, list):
                return self._json_error('routing_keywords must be array', 400)
            new_val = self._json_dumps(rk, ensure_ascii=False)
            if self._safe_str(row.routing_keywords_json) != new_val:
                row.routing_keywords_json = new_val
                changed = True

        if 'runtime_config' in payload:
            cfg = payload.get('runtime_config')
            if cfg is None:
                cfg = {}
            if not isinstance(cfg, dict):
                return self._json_error('runtime_config must be object', 400)
            cfg = dict(cfg)
            new_val = self._json_dumps(cfg, ensure_ascii=False)
            if self._safe_str(row.runtime_config_json) != new_val:
                row.runtime_config_json = new_val
                changed = True

        if 'output_contract' in payload:
            contract = payload.get('output_contract')
            if contract is None:
                contract = {}
            if not isinstance(contract, (dict, list)):
                return self._json_error('output_contract must be object/array', 400)
            new_val = self._json_dumps(contract, ensure_ascii=False)
            if self._safe_str(row.output_contract_json) != new_val:
                row.output_contract_json = new_val
                changed = True

        if changed:
            row.updated_by = self._current_user_id()
            db.session.commit()
        return self._json_ok(self._skill_to_public_dict(row))

    def list_skill_steps(self, skill_ref):
        self.ensure_schema()
        row = self._get_skill_by_ref(skill_ref)
        if not row:
            return self._json_error('Skill not found', 404)
        steps = (
            AiAskSkillStep.query
            .filter(AiAskSkillStep.skill_code == self._safe_str(row.skill_code))
            .order_by(AiAskSkillStep.step_order.asc(), AiAskSkillStep.id.asc())
            .all()
        )
        return self._json_ok([self._skill_step_to_public_dict(x) for x in steps])

    def update_skill_step(self, skill_ref, step_code):
        self.ensure_schema()
        row = self._get_skill_by_ref(skill_ref)
        if not row:
            return self._json_error('Skill not found', 404)
        step = (
            AiAskSkillStep.query
            .filter(AiAskSkillStep.skill_code == self._safe_str(row.skill_code))
            .filter(AiAskSkillStep.step_code == self._safe_str(step_code))
            .first()
        )
        if not step:
            return self._json_error('Skill step not found', 404)
        payload = request.get_json() or {}
        changed = False

        if 'step_name' in payload:
            val = self._safe_str(payload.get('step_name')).strip()
            if not val:
                return self._json_error('step_name is required', 400)
            if self._safe_str(step.step_name) != val:
                step.step_name = val
                changed = True
        if 'enabled' in payload:
            val = bool(payload.get('enabled'))
            if bool(step.enabled) != val:
                step.enabled = val
                changed = True
        if 'step_order' in payload:
            val = self._safe_int(payload.get('step_order'), step.step_order or 100)
            if int(step.step_order or 0) != int(val):
                step.step_order = int(val)
                changed = True
        if 'timeout_sec' in payload:
            val = self._safe_int(payload.get('timeout_sec'), step.timeout_sec or 120)
            if int(val or 0) <= 0:
                return self._json_error('timeout_sec must be positive integer', 400)
            if int(step.timeout_sec or 0) != int(val):
                step.timeout_sec = int(val)
                changed = True
            cfg = parse_json_field(step.runtime_config_json, {})
            if not isinstance(cfg, dict):
                cfg = {}
            if int(self._safe_int(cfg.get('timeout_sec'), 0) or 0) != int(val):
                cfg['timeout_sec'] = int(val)
                step.runtime_config_json = self._json_dumps(cfg, ensure_ascii=False)
                changed = True
        if 'retry_count' in payload:
            val = self._safe_int(payload.get('retry_count'), step.retry_count or 1)
            if int(val or 0) <= 0:
                return self._json_error('retry_count must be positive integer', 400)
            if int(step.retry_count or 0) != int(val):
                step.retry_count = int(val)
                changed = True
            cfg = parse_json_field(step.runtime_config_json, {})
            if not isinstance(cfg, dict):
                cfg = {}
            if int(self._safe_int(cfg.get('retry_count'), 0) or 0) != int(val):
                cfg['retry_count'] = int(val)
                step.runtime_config_json = self._json_dumps(cfg, ensure_ascii=False)
                changed = True
        if 'runtime_config' in payload:
            cfg = payload.get('runtime_config')
            if cfg is None:
                cfg = {}
            if not isinstance(cfg, dict):
                return self._json_error('runtime_config must be object', 400)
            cfg = dict(cfg)
            timeout_from_cfg = self._safe_int(cfg.get('timeout_sec'), step.timeout_sec or 120)
            if int(timeout_from_cfg or 0) <= 0:
                return self._json_error('runtime_config.timeout_sec must be positive integer', 400)
            retry_from_cfg = self._safe_int(cfg.get('retry_count'), step.retry_count or 1)
            if int(retry_from_cfg or 0) <= 0:
                return self._json_error('runtime_config.retry_count must be positive integer', 400)
            if int(step.timeout_sec or 0) != int(timeout_from_cfg):
                step.timeout_sec = int(timeout_from_cfg)
                changed = True
            if int(step.retry_count or 0) != int(retry_from_cfg):
                step.retry_count = int(retry_from_cfg)
                changed = True
            cfg['timeout_sec'] = int(timeout_from_cfg)
            cfg['retry_count'] = int(retry_from_cfg)
            new_val = self._json_dumps(cfg, ensure_ascii=False)
            if self._safe_str(step.runtime_config_json) != new_val:
                step.runtime_config_json = new_val
                changed = True
        if changed:
            db.session.commit()
        return self._json_ok(self._skill_step_to_public_dict(step))

    def _create_skill_run(self, *, task, source_id, analysis_type, ask_text, user_id):
        skill_code = self._norm_skill_code(getattr(task, 'skill_code', None) or analysis_type, default='relationship')
        skill = AiAskSkill.query.filter_by(skill_code=skill_code).first()
        skill_version = int(getattr(skill, 'version_no', 1) or 1)
        run = AiAskSkillRun(
            run_id=self._generate_id('ASR'),
            task_id=self._safe_str(task.task_id),
            session_id=self._safe_str(task.session_id),
            source_id=self._safe_str(source_id) or None,
            skill_code=skill_code,
            skill_version=skill_version,
            analysis_type=self._safe_str(analysis_type) or 'general',
            status='RUNNING',
            input_payload_json=self._json_dumps(
                {'ask_text': self._safe_str(ask_text), 'source_id': self._safe_str(source_id), 'analysis_type': analysis_type},
                ensure_ascii=False,
            ),
            started_at=beijing_now(),
            created_by=user_id,
        )
        db.session.add(run)
        db.session.flush()
        task.skill_code = skill_code
        task.skill_version = skill_version
        task.skill_run_id = run.run_id
        return run

    def _log_skill_run_step(self, *, run_id, step_code, step_name, step_type, step_order, status='RUNNING', input_payload=None):
        row = (
            AiAskSkillRunStep.query
            .filter(AiAskSkillRunStep.run_id == self._safe_str(run_id))
            .filter(AiAskSkillRunStep.step_code == self._safe_str(step_code))
            .first()
        )
        now = beijing_now()
        if row is None:
            row = AiAskSkillRunStep(
                run_step_id=self._generate_id('ARS'),
                run_id=self._safe_str(run_id),
                step_code=self._safe_str(step_code),
                step_name=self._safe_str(step_name),
                step_type=self._safe_str(step_type) or 'RULE',
                step_order=int(step_order or 100),
                status=self._safe_str(status) or 'RUNNING',
                input_json=self._json_dumps(input_payload or {}, ensure_ascii=False),
                started_at=now,
            )
            db.session.add(row)
        else:
            row.status = self._safe_str(status) or row.status
            if input_payload is not None:
                row.input_json = self._json_dumps(input_payload or {}, ensure_ascii=False)
            if row.started_at is None:
                row.started_at = now
        db.session.flush()
        return row

    def _finish_skill_run_step(self, run_step, *, status='SUCCESS', output_payload=None, sql_text='', row_count=0, error_message=''):
        now = beijing_now()
        self._emit_stream_progress(
            'step_finished',
            {
                'step_code': self._safe_str(getattr(run_step, 'step_code', '')),
                'step_name': self._safe_str(getattr(run_step, 'step_name', '')),
                'status': self._safe_str(status) or 'SUCCESS',
                'row_count': int(row_count or 0),
            },
        )
        run_step.status = self._safe_str(status) or 'SUCCESS'
        if output_payload is not None:
            run_step.output_json = self._json_dumps(output_payload or {}, ensure_ascii=False)
        if sql_text:
            run_step.sql_text = self._safe_str(sql_text)[:4000]
        run_step.row_count = int(row_count or 0)
        run_step.error_message = self._safe_str(error_message)[:2000] if error_message else None
        run_step.ended_at = now
        started = run_step.started_at or now
        run_step.duration_ms = int(max(0.0, (now - started).total_seconds()) * 1000)
        db.session.flush()

    def _step_status_from_llm_status(self, llm_status):
        st = self._safe_str(llm_status).strip().upper()
        if st == 'SUCCESS':
            return 'SUCCESS'
        if st in ('DEGRADED', 'SKIPPED'):
            return 'DEGRADED'
        return 'FAILED'

    def _build_overlap_sql_audit_summary(self, *, source_id, analysis_type, selected_table_names, pk_fk_candidates_count, metrics_count):
        table_preview = ', '.join([self._safe_str(x) for x in (selected_table_names or [])[:20]])
        if selected_table_names and len(selected_table_names) > 20:
            table_preview += f", ...(共{len(selected_table_names)}张表)"
        summary_lines = [
            '-- enum_overlap_sql 审计摘要（ORM + 集合运算）',
            f"-- source_id={self._safe_str(source_id)}, analysis_type={self._safe_str(analysis_type)}",
            f"-- selected_tables={len(selected_table_names or [])}, pk_fk_candidates={int(pk_fk_candidates_count or 0)}, metrics={int(metrics_count or 0)}",
            f"-- selected_table_names={table_preview or '-'}",
            '-- Q1: 读取CodeFieldProbeResult(候选PK/FK字段最新探查记录)',
            '-- Q2: 读取CodeFieldEnumValue(字段枚举样本/频次)',
            '-- Q3: 读取DataSourceFieldDistinctValue(字段全量Distinct值集合)',
            '-- Q4: 基于集合运算计算关系指标',
            '--     inter = FK ∩ PK, union = FK ∪ PK',
            '--     fk_in_pk_ratio = |inter| / |FK|',
            '--     pk_in_fk_ratio = |inter| / |PK|',
            '--     jaccard = |inter| / |union|',
            '--     orphan_ratio = 1 - fk_in_pk_ratio',
            '-- Q5: 场景规则判定',
            '--     FK_SUBSET_OF_PK / SET_EQUAL / STRONG_OVERLAP / PARTIAL_OVERLAP / DISJOINT',
            '--     PARENT_CHILD_1_TO_N / FULLSET_SUBSET_1_TO_1 / FULL_INC_COMPLEMENT / WIDE_ATOMIC_COVERAGE',
            '-- 注: 该步骤当前为ORM查询+Python集合计算，不直接拼接执行原生SQL。',
        ]
        return '\n'.join(summary_lines)

    def _classify_overlap_scenarios(self, metric_rows):
        rows = metric_rows if isinstance(metric_rows, list) else []
        out = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            m = dict(row)
            fk_in_pk = max(0.0, min(1.0, self._safe_float(m.get('fk_in_pk_ratio'), 0.0)))
            pk_in_fk = max(0.0, min(1.0, self._safe_float(m.get('pk_in_fk_ratio'), 0.0)))
            jaccard = max(0.0, min(1.0, self._safe_float(m.get('jaccard'), 0.0)))
            orphan = max(0.0, min(1.0, self._safe_float(m.get('orphan_ratio'), 1.0)))
            inter = max(0, self._safe_int(m.get('intersection_count'), 0))
            fk_cnt = max(0, self._safe_int(m.get('fk_distinct_count'), 0))
            pk_cnt = max(0, self._safe_int(m.get('pk_distinct_count'), 0))

            contains_type = 'PARTIAL_OVERLAP'
            if inter <= 0:
                contains_type = 'DISJOINT'
            elif fk_in_pk >= 0.999 and pk_in_fk >= 0.999:
                contains_type = 'SET_EQUAL'
            elif fk_in_pk >= 0.999:
                contains_type = 'A_CONTAINS_B'
            elif pk_in_fk >= 0.999:
                contains_type = 'B_CONTAINS_A'
            elif jaccard >= 0.9:
                contains_type = 'STRONG_OVERLAP'

            scene_tags = []
            if fk_in_pk >= 0.999 and fk_cnt > 0 and pk_cnt > 0 and fk_cnt <= pk_cnt and orphan <= 0.001:
                scene_tags.append('PARENT_CHILD_1_TO_N')
            if fk_in_pk >= 0.999 and pk_in_fk >= 0.999 and abs(fk_cnt - pk_cnt) <= 2:
                scene_tags.append('FULLSET_SUBSET_1_TO_1')
            if inter == 0 and fk_cnt > 0 and pk_cnt > 0:
                scene_tags.append('FULL_INC_COMPLEMENT')
            if fk_in_pk >= 0.95 and pk_in_fk >= 0.5 and jaccard >= 0.55:
                scene_tags.append('WIDE_ATOMIC_COVERAGE')

            m['contains_type'] = contains_type
            m['scenario_tags'] = scene_tags
            if contains_type == 'DISJOINT':
                m['relation_type'] = 'DISJOINT'
            elif contains_type == 'A_CONTAINS_B' and ('PARENT_CHILD_1_TO_N' in scene_tags):
                m['relation_type'] = 'FK_SUBSET_OF_PK'
            elif contains_type == 'SET_EQUAL':
                m['relation_type'] = 'SET_EQUAL'
            out.append(m)
        return out

    def _safe_artifact_json_file(self, *, run, result_id, artifact_type, payload_obj, meta_obj=None, file_name_suffix=''):
        base_dir = Path(current_app.config.get('UPLOAD_FOLDER') or Path.cwd() / 'uploads')
        out_dir = base_dir / 'ai_ask_artifacts' / self._safe_str(run.run_id)
        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = self._safe_str(file_name_suffix).strip()
        suffix_seg = f"_{suffix}" if suffix else ''
        fname = f"{self._safe_str(artifact_type)}{suffix_seg}_{datetime.now().strftime('%Y%m%d%H%M%S')}.json"
        file_path = out_dir / fname
        text_value = self._json_dumps(payload_obj or {}, ensure_ascii=False)
        file_path.write_text(text_value, encoding='utf-8')
        size_bytes = int(file_path.stat().st_size) if file_path.exists() else 0
        row = AiAskSkillArtifact(
            artifact_id=self._generate_id('ASA'),
            run_id=self._safe_str(run.run_id),
            result_id=self._safe_str(result_id) or None,
            artifact_type=self._safe_str(artifact_type) or 'json',
            file_path=str(file_path.resolve()),
            file_name=file_path.name,
            file_size_bytes=size_bytes,
            meta_json=self._json_dumps(meta_obj or {}, ensure_ascii=False),
            created_by=self._current_user_id(),
        )
        db.session.add(row)
        db.session.flush()
        return row

    def _safe_artifact_csv_file(self, *, run, result_id, artifact_type, header, rows, meta_obj=None, file_name_suffix=''):
        base_dir = Path(current_app.config.get('UPLOAD_FOLDER') or Path.cwd() / 'uploads')
        out_dir = base_dir / 'ai_ask_artifacts' / self._safe_str(run.run_id)
        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = self._safe_str(file_name_suffix).strip()
        suffix_seg = f"_{suffix}" if suffix else ''
        fname = f"{self._safe_str(artifact_type)}{suffix_seg}_{datetime.now().strftime('%Y%m%d%H%M%S')}.csv"
        file_path = out_dir / fname
        buffer = StringIO()
        writer = csv.writer(buffer)
        writer.writerow(header or [])
        for row in (rows or []):
            writer.writerow(row if isinstance(row, (list, tuple)) else [])
        file_path.write_text(buffer.getvalue(), encoding='utf-8')
        size_bytes = int(file_path.stat().st_size) if file_path.exists() else 0
        row = AiAskSkillArtifact(
            artifact_id=self._generate_id('ASA'),
            run_id=self._safe_str(run.run_id),
            result_id=self._safe_str(result_id) or None,
            artifact_type=self._safe_str(artifact_type) or 'csv',
            file_path=str(file_path.resolve()),
            file_name=file_path.name,
            file_size_bytes=size_bytes,
            meta_json=self._json_dumps(meta_obj or {}, ensure_ascii=False),
            created_by=self._current_user_id(),
        )
        db.session.add(row)
        db.session.flush()
        return row

    def _get_skill_step_runtime_config(self, skill_code, step_code, default=None):
        row = (
            AiAskSkillStep.query
            .filter(AiAskSkillStep.skill_code == self._safe_str(skill_code))
            .filter(AiAskSkillStep.step_code == self._safe_str(step_code))
            .first()
        )
        if not row:
            return dict(default or {})
        cfg = parse_json_field(getattr(row, 'runtime_config_json', None), {})
        if not isinstance(cfg, dict):
            cfg = {}
        merged = dict(default or {})
        merged.update(cfg)
        # Keep runtime view consistent with explicit step columns.
        timeout_sec = self._safe_int(getattr(row, 'timeout_sec', None), 0)
        if timeout_sec > 0:
            merged['timeout_sec'] = int(timeout_sec)
        retry_count = self._safe_int(getattr(row, 'retry_count', None), 0)
        if retry_count > 0:
            merged['retry_count'] = int(retry_count)
        return merged

    def _get_skill_runtime_config(self, skill_code, default=None):
        row = (
            AiAskSkill.query
            .filter(AiAskSkill.skill_code == self._safe_str(skill_code))
            .first()
        )
        if not row:
            return dict(default or {})
        cfg = parse_json_field(getattr(row, 'runtime_config_json', None), {})
        if not isinstance(cfg, dict):
            cfg = {}
        merged = dict(default or {})
        merged.update(cfg)
        return merged

    def _read_asset_knowledge_doc_chunks(self, *, doc_path, chunk_chars=1200, chunk_overlap=120):
        abs_path = str(Path(doc_path).resolve())
        cached = None
        with self._asset_kb_cache_lock:
            cached = self._asset_kb_cache.get(abs_path)
        if isinstance(cached, list):
            return cached

        p = Path(abs_path)
        if not p.exists() or not p.is_file():
            return []
        raw = ''
        try:
            raw = p.read_text(encoding='utf-8')
        except Exception:
            try:
                raw = p.read_text(encoding='utf-8-sig')
            except Exception:
                return []
        text_value = self._safe_str(raw)
        if not text_value:
            return []

        csize = max(300, min(int(chunk_chars or 1200), 5000))
        overlap = max(0, min(int(chunk_overlap or 120), csize // 3))
        step = max(1, csize - overlap)
        chunks = []
        idx = 0
        for start in range(0, len(text_value), step):
            seg = self._safe_str(text_value[start:start + csize])
            if not seg:
                continue
            idx += 1
            chunks.append({'chunk_id': idx, 'text': seg})
            if start + csize >= len(text_value):
                break

        with self._asset_kb_cache_lock:
            self._asset_kb_cache[abs_path] = chunks
        return chunks

    def _resolve_asset_kb_doc_path(self, doc_path):
        raw = self._safe_str(doc_path).strip()
        if not raw:
            return ''
        p = Path(raw)
        base_dirs = [Path.cwd()]
        try:
            base_dirs.append(Path(current_app.root_path).parent)
        except Exception:
            pass

        candidates = []
        if p.is_absolute():
            candidates.append(p)
        else:
            for b in base_dirs:
                candidates.append(b / p)

        # Support config like "/docs/xxx.md" as project-relative docs path.
        if raw.startswith('/docs/') or raw.startswith('\\docs\\'):
            rel = raw.lstrip('/\\')
            for b in base_dirs:
                candidates.append(b / rel)

        seen = set()
        for c in candidates:
            try:
                abs_c = str(c.resolve())
            except Exception:
                abs_c = str(c)
            if abs_c in seen:
                continue
            seen.add(abs_c)
            cp = Path(abs_c)
            if cp.exists() and cp.is_file():
                return abs_c

        # Return a deterministic fallback path for diagnostics.
        try:
            return str((base_dirs[0] / raw.lstrip('/\\')).resolve())
        except Exception:
            return raw

    def _score_asset_kb_chunk(self, chunk_text, ask_text, related_table_names):
        q = self._safe_str(ask_text).lower()
        t = self._safe_str(chunk_text).lower()
        if not q or not t:
            return 0
        query_tokens = self._extract_query_tokens(q)
        score = 0
        for token in query_tokens:
            tok = self._safe_str(token).lower()
            if not tok:
                continue
            if tok in t:
                score += 5 if len(tok) >= 4 else 2
        for table_name in (related_table_names or [])[:50]:
            tn = self._normalize_table_token(table_name)
            if tn and tn in t:
                score += 4
        for anchor in ('l1', 'l2', 'l3', 'l4', 'l5', '分级', '分类', '资产', '发改', '业务域', '主题域', '逻辑实体'):
            if anchor in t:
                score += 1
        return score

    def _retrieve_asset_knowledge(self, *, ask_text, related_table_names=None, runtime_cfg=None):
        cfg = runtime_cfg if isinstance(runtime_cfg, dict) else {}
        enabled = bool(cfg.get('kb_enabled', True))
        if not enabled:
            return []
        doc_path_cfg = self._safe_str(
            cfg.get('kb_doc_path')
            or 'docs/数据资产L1-L5分类概念详细知识文档及发改行业应用案例.md'
        )
        if not doc_path_cfg:
            return []
        doc_path = self._resolve_asset_kb_doc_path(doc_path_cfg)
        if not doc_path:
            return []
        chunk_chars = max(300, min(self._safe_int(cfg.get('kb_chunk_chars'), 1200), 5000))
        chunk_overlap = max(0, min(self._safe_int(cfg.get('kb_chunk_overlap'), 120), chunk_chars // 3))
        top_k = max(1, min(self._safe_int(cfg.get('kb_top_k'), 8), 50))
        max_chars = max(1000, min(self._safe_int(cfg.get('kb_max_chars'), 8000), 50000))

        chunks = self._read_asset_knowledge_doc_chunks(
            doc_path=doc_path,
            chunk_chars=chunk_chars,
            chunk_overlap=chunk_overlap,
        )
        if not chunks:
            return []

        scored = []
        for item in chunks:
            chunk_id = int(item.get('chunk_id') or 0)
            txt = self._safe_str(item.get('text'))
            if not txt:
                continue
            score = self._score_asset_kb_chunk(txt, ask_text, related_table_names)
            if score <= 0:
                continue
            scored.append({'chunk_id': chunk_id, 'score': score, 'text': txt})
        scored.sort(key=lambda x: (int(x.get('score') or 0), -int(x.get('chunk_id') or 0)), reverse=True)

        selected = []
        used_chars = 0
        for row in scored[: top_k * 3]:
            txt = self._safe_str(row.get('text'))
            if not txt:
                continue
            left = max_chars - used_chars
            if left <= 0:
                break
            if len(txt) > left:
                txt = txt[:left]
            selected.append(
                {
                    'chunk_id': int(row.get('chunk_id') or 0),
                    'score': int(row.get('score') or 0),
                    'text': txt,
                    'doc_path': doc_path_cfg,
                    'doc_path_resolved': doc_path,
                }
            )
            used_chars += len(txt)
            if len(selected) >= top_k:
                break
        return selected

    def _run_relationship_skill_pipeline(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages):
        rel_runtime = self._get_skill_runtime_config('relationship', default={})
        enum_cfg = self._get_skill_step_runtime_config(
            'relationship',
            'enum_overlap_sql',
            default={},
        )
        artifact_cfg = self._get_skill_step_runtime_config(
            'relationship',
            'result_render',
            default={},
        )
        max_fk_candidates = max(50, min(self._safe_int(enum_cfg.get('max_fk_candidates'), 400), 5000))
        max_pk_candidates = max(50, min(self._safe_int(enum_cfg.get('max_pk_candidates'), 400), 5000))
        max_distinct_values_per_field = max(100, min(self._safe_int(enum_cfg.get('max_distinct_values_per_field'), 8000), 50000))
        min_intersection_count = max(1, min(self._safe_int(enum_cfg.get('min_intersection_count'), 1), 1000))
        min_fk_in_pk_ratio = max(0.0, min(self._safe_float(enum_cfg.get('min_fk_in_pk_ratio'), 0.0), 1.0))
        max_overlap_metrics = max(100, min(self._safe_int(enum_cfg.get('max_overlap_metrics'), 5000), 50000))
        artifact_enabled = bool(artifact_cfg.get('artifact_enabled', True))
        artifact_table_limit = max(0, min(self._safe_int(artifact_cfg.get('artifact_table_limit'), 120), 1000))
        artifact_edge_limit = max(20, min(self._safe_int(artifact_cfg.get('artifact_edge_limit'), 300), 5000))
        artifact_metric_limit = max(50, min(self._safe_int(artifact_cfg.get('artifact_metric_limit'), 2000), 50000))
        artifact_async = bool(artifact_cfg.get('artifact_async', False))

        # STEP-01: table scope infer
        s1 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='table_scope_infer',
            step_name='表范围识别',
            step_type='RULE',
            step_order=10,
            status='RUNNING',
            input_payload={'ask_text': ask_text, 'source_id': source_id},
        )
        cached_scope = self._load_session_cached_scope(task.session_id, source_id)
        if cached_scope:
            related_table_names = cached_scope
        else:
            related_table_names = self._infer_related_table_names(source_id, ask_text)
            if related_table_names:
                self._save_session_cached_scope(task.session_id, source_id, related_table_names)
        self._finish_skill_run_step(
            s1,
            status='SUCCESS',
            output_payload={
                'selected_table_names': related_table_names,
                'selected_table_count': len(related_table_names),
                'scope_source': ('cache' if cached_scope else 'infer'),
            },
            row_count=len(related_table_names),
        )

        # STEP-02: pk/fk evidence extract
        s2 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='pk_fk_extract',
            step_name='主外键证据提取',
            step_type='SQL',
            step_order=20,
            status='RUNNING',
            input_payload={'selected_tables': related_table_names[:100]},
        )
        dataset = self._build_context_dataset(
            source_id,
            analysis_type=analysis_type,
            related_table_names=related_table_names,
        )
        code_fields = dataset.get('code_fields') if isinstance(dataset.get('code_fields'), list) else []
        table_rows = dataset.get('tables') if isinstance(dataset.get('tables'), list) else []
        table_name_to_id = {
            self._safe_str(x.get('table_name')).lower(): self._safe_str(x.get('table_id'))
            for x in table_rows
            if self._safe_str(x.get('table_name')) and self._safe_str(x.get('table_id'))
        }
        field_rows = dataset.get('fields') if isinstance(dataset.get('fields'), list) else []
        field_meta_by_table = {}
        for fr in field_rows:
            table_id = self._safe_str(fr.get('table_id'))
            field_name = self._safe_str(fr.get('field_name'))
            if not table_id or not field_name:
                continue
            field_meta_by_table[(table_id, field_name.lower())] = fr

        safe_pk_tokens = {'id', 'uuid', 'guid', 'sid', 'pk', 'code', 'no', 'num'}
        noise_pk_tokens = {
            'create_time', 'update_time', 'modified_time', 'last_update_time',
            'gmt_create', 'gmt_modified', 'created_at', 'updated_at', 'deleted_at',
            'name', 'title', 'remark', 'comment', 'content', 'description', 'memo',
            'require', 'status', 'flag', 'type'
        }

        def _norm_ident(value):
            text = self._safe_str(value).strip().lower()
            if not text:
                return ''
            text = text.replace('"', '').replace('`', '').replace('[', '').replace(']', '')
            return re.sub(r'[^a-z0-9_]+', '', text)

        def _allow_pk_candidate(field_name):
            fn = _norm_ident(field_name)
            if not fn:
                return False
            if fn in noise_pk_tokens:
                return False
            if fn in safe_pk_tokens:
                return True
            if fn.endswith('_id') or fn.endswith('_uuid') or fn.endswith('_guid'):
                return True
            if fn.endswith('_code') or fn.endswith('_no') or fn.endswith('_num'):
                return True
            return False

        def _allow_fk_candidate(field_name):
            fn = _norm_ident(field_name)
            if not fn:
                return False
            if fn.endswith('_id') or fn.endswith('_uuid') or fn.endswith('_guid'):
                return True
            if fn not in {'id', 'uuid', 'guid'} and (
                fn.endswith('id') or fn.endswith('uuid') or fn.endswith('guid')
            ):
                return True
            if fn.endswith('_code') and fn not in {'code'}:
                return True
            return False

        candidate_map = {}
        for row in code_fields:
            jd = row.get('judgment_details') if isinstance(row.get('judgment_details'), dict) else {}
            details_text = self._safe_str(self._json_dumps(jd, ensure_ascii=False)).lower() if jd else ''
            subtype = self._safe_str(row.get('result_sub_type')).upper()
            is_hit = (
                subtype in ('LOGICAL_FOREIGN_KEY_FIELD', 'PHYSICAL_PRIMARY_KEY_FIELD', 'LOGICAL_PRIMARY_KEY_FIELD')
                or ('logical_foreign_key' in details_text)
                or ('physical_primary_key' in details_text)
                or ('logical_primary_key' in details_text)
                or ('foreign key' in details_text)
                or ('primary key' in details_text)
            )
            if is_hit:
                table_name = self._safe_str(row.get('table_name'))
                field_name = self._safe_str(row.get('field_name'))
                if not table_name or not field_name:
                    continue
                table_id = table_name_to_id.get(table_name.lower(), '')
                fm = field_meta_by_table.get((table_id, field_name.lower())) if table_id else None
                is_primary_meta = bool((fm or {}).get('is_primary_key')) if isinstance(fm, dict) else False
                normalized_subtype = subtype
                if subtype in ('PHYSICAL_PRIMARY_KEY_FIELD', 'LOGICAL_PRIMARY_KEY_FIELD'):
                    if not (is_primary_meta or _allow_pk_candidate(field_name)):
                        continue
                elif subtype == 'LOGICAL_FOREIGN_KEY_FIELD':
                    if not _allow_fk_candidate(field_name):
                        continue
                else:
                    continue
                key = (table_name.lower(), field_name.lower(), normalized_subtype)
                if key in candidate_map:
                    continue
                candidate_map[key] = {
                    'table_id': table_id,
                    'table_name': table_name,
                    'field_name': field_name,
                    'result_sub_type': normalized_subtype,
                }
        pk_fk_items = list(candidate_map.values())
        self._finish_skill_run_step(
            s2,
            status='SUCCESS',
            output_payload={'pk_fk_candidates': pk_fk_items[:500]},
            row_count=len(pk_fk_items),
        )

        # STEP-03: enum overlap SQL evidence (heuristic from code_field_enum_values)
        s3 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='enum_overlap_sql',
            step_name='distinct值域关系计算',
            step_type='SQL',
            step_order=30,
            status='RUNNING',
            input_payload={'pk_fk_candidates_count': len(pk_fk_items)},
        )
        overlap_evidences = []
        overlap_metrics = []
        if pk_fk_items:
            table_to_fields = {}
            for item in pk_fk_items:
                t = self._safe_str(item.get('table_name'))
                f = self._safe_str(item.get('field_name'))
                if not t or not f:
                    continue
                table_to_fields.setdefault(t, set()).add(f)
            for table_name, fields_set in list(table_to_fields.items())[:80]:
                code_rows = (
                    CodeFieldProbeResult.query
                    .filter(CodeFieldProbeResult.table_name == table_name)
                    .filter(CodeFieldProbeResult.field_name.in_(list(fields_set)))
                    .order_by(CodeFieldProbeResult.probed_at.desc(), CodeFieldProbeResult.id.desc())
                    .all()
                )
                for row in code_rows:
                    enum_rows = (
                        CodeFieldEnumValue.query
                        .filter(CodeFieldEnumValue.result_id == row.id)
                        .order_by(CodeFieldEnumValue.value_frequency.desc().nullslast(), CodeFieldEnumValue.value_count.desc().nullslast())
                        .limit(20)
                        .all()
                    )
                    values = [self._safe_str(x.enum_value) for x in enum_rows if self._safe_str(x.enum_value)]
                    if values:
                        overlap_evidences.append(
                            {
                                'table_name': self._safe_str(table_name),
                                'field_name': self._safe_str(row.field_name),
                                'distinct_samples': values[:10],
                                'sample_count': len(values),
                            }
                        )
            # Build pairwise metrics from full distinct repository when available.
            dataset_tables = dataset.get('tables') if isinstance(dataset.get('tables'), list) else []
            table_name_to_id = {
                self._safe_str(t.get('table_name')).lower(): self._safe_str(t.get('table_id'))
                for t in dataset_tables
                if self._safe_str(t.get('table_name')) and self._safe_str(t.get('table_id'))
            }
            field_rows = dataset.get('fields') if isinstance(dataset.get('fields'), list) else []
            field_name_to_id = {}
            for fr in field_rows:
                tid = self._safe_str(fr.get('table_id'))
                fname = self._safe_str(fr.get('field_name')).lower()
                if tid and fname:
                    field_name_to_id[(tid, fname)] = self._safe_str(fr.get('field_id'))

            fk_items = [x for x in pk_fk_items if self._safe_str(x.get('result_sub_type')).upper() == 'LOGICAL_FOREIGN_KEY_FIELD']
            pk_items = [x for x in pk_fk_items if self._safe_str(x.get('result_sub_type')).upper() in ('PHYSICAL_PRIMARY_KEY_FIELD', 'LOGICAL_PRIMARY_KEY_FIELD')]

            distinct_cache = {}

            def _norm_token(value):
                txt = self._safe_str(value).strip().lower()
                if not txt:
                    return ''
                txt = txt.replace('"', '').replace('`', '').replace('[', '').replace(']', '')
                txt = re.sub(r'[^a-z0-9_]+', '', txt)
                return txt

            def _table_name_tokens(table_name):
                norm = _norm_token(table_name)
                if not norm:
                    return set()
                tokens = {norm}
                parts = [x for x in norm.split('_') if x]
                if parts:
                    tokens.add(parts[-1])
                    for i in range(len(parts)):
                        tokens.add('_'.join(parts[i:]))
                return {x for x in tokens if x}

            def _is_fk_pk_pair(fk_field_name, pk_field_name, pk_table_name):
                fk_norm = _norm_token(fk_field_name)
                pk_norm = _norm_token(pk_field_name)
                if not fk_norm or not pk_norm:
                    return False
                if fk_norm == pk_norm:
                    return True
                if not fk_norm.endswith('_id'):
                    return False
                fk_base = fk_norm[:-3]
                if not fk_base:
                    return False
                if pk_norm not in ('id', fk_norm):
                    return False
                pk_tokens = _table_name_tokens(pk_table_name)
                if not pk_tokens:
                    return False
                if fk_base in pk_tokens:
                    return True
                for tok in pk_tokens:
                    if tok and (fk_base.endswith('_' + tok) or fk_base.startswith(tok + '_')):
                        return True
                return False

            def _load_distinct_set(field_id):
                fid = self._safe_str(field_id)
                if not fid:
                    return set(), 0
                if fid in distinct_cache:
                    cached = distinct_cache.get(fid) or set()
                    return cached, len(cached)
                rows = (
                    DataSourceFieldDistinctValue.query
                    .filter(DataSourceFieldDistinctValue.field_id == fid)
                    .all()
                )
                vals = set()
                for rr in rows:
                    sv = self._safe_str(getattr(rr, 'field_value', ''))
                    if sv:
                        vals.add(sv)
                distinct_cache[fid] = vals
                return vals, len(vals)

            fk_field_ids = set()
            pk_field_ids = set()
            for fk in fk_items[:max_fk_candidates]:
                fk_table_name = self._safe_str(fk.get('table_name'))
                fk_field_name = self._safe_str(fk.get('field_name'))
                fk_table_id = table_name_to_id.get(fk_table_name.lower(), '')
                fk_field_id = field_name_to_id.get((fk_table_id, fk_field_name.lower()), '')
                if fk_field_id:
                    fk_field_ids.add(fk_field_id)
            for pk in pk_items[:max_pk_candidates]:
                pk_table_name = self._safe_str(pk.get('table_name'))
                pk_field_name = self._safe_str(pk.get('field_name'))
                pk_table_id = table_name_to_id.get(pk_table_name.lower(), '')
                pk_field_id = field_name_to_id.get((pk_table_id, pk_field_name.lower()), '')
                if pk_field_id:
                    pk_field_ids.add(pk_field_id)

            all_field_ids = list(fk_field_ids.union(pk_field_ids))
            if all_field_ids:
                all_distinct_rows = (
                    DataSourceFieldDistinctValue.query
                    .filter(DataSourceFieldDistinctValue.field_id.in_(all_field_ids))
                    .limit(max_distinct_values_per_field * max(1, len(all_field_ids)))
                    .all()
                )
                for rr in all_distinct_rows:
                    fid = self._safe_str(getattr(rr, 'field_id', ''))
                    if not fid:
                        continue
                    sv = self._safe_str(getattr(rr, 'field_value', ''))
                    if not sv:
                        continue
                    bucket = distinct_cache.setdefault(fid, set())
                    if len(bucket) < max_distinct_values_per_field:
                        bucket.add(sv)

            for fk in fk_items[:max_fk_candidates]:
                fk_table_name = self._safe_str(fk.get('table_name'))
                fk_field_name = self._safe_str(fk.get('field_name'))
                fk_table_id = table_name_to_id.get(fk_table_name.lower(), '')
                fk_field_id = field_name_to_id.get((fk_table_id, fk_field_name.lower()), '')
                fk_set, fk_count = _load_distinct_set(fk_field_id)
                if not fk_set:
                    continue
                for pk in pk_items[:max_pk_candidates]:
                    pk_table_name = self._safe_str(pk.get('table_name'))
                    pk_field_name = self._safe_str(pk.get('field_name'))
                    if not pk_table_name or not pk_field_name:
                        continue
                    if not _is_fk_pk_pair(fk_field_name, pk_field_name, pk_table_name):
                        continue
                    # skip same table self-loop metrics; keep cross-table relation evidence.
                    if pk_table_name.lower() == fk_table_name.lower():
                        continue
                    pk_table_id = table_name_to_id.get(pk_table_name.lower(), '')
                    pk_field_id = field_name_to_id.get((pk_table_id, pk_field_name.lower()), '')
                    pk_set, pk_count = _load_distinct_set(pk_field_id)
                    if not pk_set:
                        continue
                    inter = fk_set.intersection(pk_set)
                    if len(inter) < min_intersection_count:
                        continue
                    union = fk_set.union(pk_set)
                    fk_in_pk_ratio = (len(inter) / float(len(fk_set))) if fk_set else 0.0
                    pk_in_fk_ratio = (len(inter) / float(len(pk_set))) if pk_set else 0.0
                    jaccard = (len(inter) / float(len(union))) if union else 0.0
                    if fk_in_pk_ratio < min_fk_in_pk_ratio:
                        continue
                    orphan_ratio = 1.0 - fk_in_pk_ratio
                    relation_type = 'PARTIAL_OVERLAP'
                    if fk_in_pk_ratio >= 0.999 and len(fk_set) < len(pk_set):
                        relation_type = 'FK_SUBSET_OF_PK'
                    elif fk_in_pk_ratio >= 0.999 and pk_in_fk_ratio >= 0.999:
                        relation_type = 'SET_EQUAL'
                    elif jaccard >= 0.9:
                        relation_type = 'STRONG_OVERLAP'
                    overlap_metrics.append(
                        {
                            'source_table_id': fk_table_id,
                            'source_table_name': fk_table_name,
                            'source_field_name': fk_field_name,
                            'target_table_id': pk_table_id,
                            'target_table_name': pk_table_name,
                            'target_field_name': pk_field_name,
                            'fk_distinct_count': int(fk_count),
                            'pk_distinct_count': int(pk_count),
                            'intersection_count': int(len(inter)),
                            'fk_in_pk_ratio': round(float(fk_in_pk_ratio), 6),
                            'pk_in_fk_ratio': round(float(pk_in_fk_ratio), 6),
                            'jaccard': round(float(jaccard), 6),
                            'orphan_ratio': round(float(orphan_ratio), 6),
                            'relation_type': relation_type,
                            'sample_intersections': sorted(list(inter))[:8],
                            'evidence_source': 'datasource_fields_distinct_values',
                        }
                    )
                    if len(overlap_metrics) >= max_overlap_metrics:
                        break
                if len(overlap_metrics) >= max_overlap_metrics:
                    break
            overlap_metrics = self._classify_overlap_scenarios(overlap_metrics)
        overlap_sql_audit = self._build_overlap_sql_audit_summary(
            source_id=source_id,
            analysis_type=analysis_type,
            selected_table_names=related_table_names,
            pk_fk_candidates_count=len(pk_fk_items),
            metrics_count=len(overlap_metrics),
        )
        self._finish_skill_run_step(
            s3,
            status='SUCCESS',
            output_payload={
                'enum_overlap_evidences': overlap_evidences[:1000],
                'enum_overlap_metrics': overlap_metrics[:1000],
            },
            sql_text=overlap_sql_audit,
            row_count=max(len(overlap_evidences), len(overlap_metrics)),
        )
        if len(overlap_metrics) <= 0:
            self._finish_skill_run_step(
                s3,
                status='DEGRADED',
                output_payload={
                    'enum_overlap_evidences': overlap_evidences[:1000],
                    'enum_overlap_metrics': [],
                    'degraded_reason': 'no overlap metrics generated from current distinct repository',
                },
                sql_text=overlap_sql_audit,
                row_count=len(overlap_evidences),
                error_message='No overlap metrics generated from current distinct repository.',
            )

        # STEP-04: relation fusion
        s4 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='relation_fusion',
            step_name='关系融合评分',
            step_type='RULE',
            step_order=40,
            status='RUNNING',
            input_payload={'dataset_table_count': len(dataset.get('tables') or []), 'pk_fk_candidates_count': len(pk_fk_items)},
        )
        attachment_context = self._build_attachment_context(attachments)
        built = self._build_structured_result(analysis_type, ask_text, dataset, attachment_context)
        graph_payload = built.get('graph') if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
        edges = graph_payload.get('edges') if isinstance(graph_payload.get('edges'), list) else []
        merged_edges, merge_stats = self._merge_relation_edges_with_overlap(
            edges,
            overlap_metrics,
            graph_payload.get('nodes') if isinstance(graph_payload.get('nodes'), list) else [],
        )
        enhanced_edges = []
        for e in merged_edges:
            score = float(e.get('score') or 0.0)
            edge_type = self._safe_str(e.get('type')).lower()
            base_conf = 60.0
            if edge_type in ('fk_guess', 'fk_overlap'):
                base_conf = 75.0 if edge_type == 'fk_guess' else 78.0
            conf = min(100.0, max(0.0, base_conf + score * 20.0))
            level = 'LOW'
            if conf >= 85:
                level = 'HIGH'
            elif conf >= 70:
                level = 'MEDIUM'
            ee = dict(e)
            ee['confidence'] = round(conf, 2)
            ee['confidence_level'] = level
            enhanced_edges.append(ee)
        enhanced_edges.sort(
            key=lambda x: (
                float(x.get('score') or 0.0),
                float(x.get('overlap_fk_in_pk_ratio') or 0.0),
                float(x.get('overlap_jaccard') or 0.0),
                int(x.get('overlap_intersection_count') or 0),
            ),
            reverse=True,
        )
        graph_payload['edges'] = enhanced_edges
        built['graph'] = graph_payload
        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['relationship_skill'] = {
            'pk_fk_candidates_count': len(pk_fk_items),
            'enum_overlap_evidence_count': len(overlap_evidences),
            'enum_overlap_metric_count': len(overlap_metrics),
            'relation_edges_count': len(enhanced_edges),
            'overlap_applied_edge_count': int(merge_stats.get('overlap_applied_edge_count') or 0),
            'overlap_derived_edge_count': int(merge_stats.get('overlap_derived_edge_count') or 0),
            'overlap_metric_used_count': int(merge_stats.get('overlap_metric_used_count') or 0),
        }
        built_structured['top_relation_edges'] = [
            {
                'source': self._safe_str(x.get('source')),
                'target': self._safe_str(x.get('target')),
                'label': self._safe_str(x.get('label')),
                'type': self._safe_str(x.get('type')),
                'score': float(x.get('score') or 0.0),
                'confidence': float(x.get('confidence') or 0.0),
                'relation_type': self._safe_str(x.get('relation_type')),
                'overlap_fk_in_pk_ratio': float(x.get('overlap_fk_in_pk_ratio') or 0.0),
                'overlap_jaccard': float(x.get('overlap_jaccard') or 0.0),
                'overlap_intersection_count': int(x.get('overlap_intersection_count') or 0),
                'explain': self._safe_str(x.get('explain')),
            }
            for x in enhanced_edges[:40]
        ]
        built_structured['relationship_overlap_metrics'] = overlap_metrics[:1000]
        built['structured'] = built_structured
        overlap_table_groups = {}
        for row in overlap_metrics:
            if not isinstance(row, dict):
                continue
            for tid in [self._safe_str(row.get('source_table_id')), self._safe_str(row.get('target_table_id'))]:
                if not tid:
                    continue
                overlap_table_groups.setdefault(tid, []).append(row)
        self._finish_skill_run_step(
            s4,
            status='SUCCESS',
            output_payload={'relation_edges_count': len(enhanced_edges)},
            row_count=len(enhanced_edges),
        )

        # STEP-05: render+persist
        s5 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='result_render',
            step_name='结果渲染与落库',
            step_type='RENDER',
            step_order=50,
            status='RUNNING',
            input_payload={'relation_edges_count': len(enhanced_edges)},
        )
        ai_result = None
        try:
            focused_probe = self._build_query_focused_view(
                ask_text,
                dataset,
                built.get('structured') if isinstance(built.get('structured'), dict) else {},
            )
            explicit_table_tokens = focused_probe.get('explicit_table_tokens') if isinstance(focused_probe, dict) else []
            explicit_prefix_tokens = focused_probe.get('explicit_prefix_tokens') if isinstance(focused_probe, dict) else []
            if (explicit_table_tokens or explicit_prefix_tokens) and not (dataset.get('tables') or []):
                ai_result = {
                    'status': 'SKIPPED',
                    'summary': '',
                    'markdown': '',
                    'model_name': 'rule+stats-engine',
                    'tokens_input': 0,
                    'tokens_output': 0,
                    'error': 'No tables matched explicit table name/prefix in question; skipped LLM call.',
                    'response_format': 'markdown',
                    'payload_stats': {},
                }
            else:
                ai_result = self._ask_llm_summary(
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    dataset=dataset,
                    structured=built.get('structured') if isinstance(built.get('structured'), dict) else {},
                    context_messages=context_messages,
                    task=task,
                    run=run,
                    attachment_context=attachment_context,
                )
        except Exception as ai_exc:
            ai_result = {
                'status': 'FAILED',
                'summary': '',
                'markdown': '',
                'model_name': 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': self._safe_str(ai_exc)[:500],
                'response_format': 'markdown',
                'payload_stats': {},
            }

        focused_fallback = self._build_focus_fallback_answer(
            ask_text,
            built,
            {
                'skill_code': self._safe_str(getattr(run, 'skill_code', '')),
                'analysis_type': self._safe_str(analysis_type) or 'relation',
                'run_id': self._safe_str(getattr(run, 'run_id', '')),
            },
        )
        fallback_summary = self._safe_str((focused_fallback or {}).get('summary'))
        fallback_markdown = self._safe_str((focused_fallback or {}).get('markdown'))
        ai_status = self._safe_str((ai_result or {}).get('status')).upper() or 'SKIPPED'
        ai_summary_raw = self._safe_str((ai_result or {}).get('summary'))
        ai_markdown_raw = self._safe_str((ai_result or {}).get('markdown'))
        ai_error_raw = self._safe_str((ai_result or {}).get('error'))
        final_summary = ai_summary_raw or fallback_summary or self._safe_str(built.get('summary'))
        final_markdown = ai_markdown_raw or fallback_markdown or self._safe_str(built.get('markdown'))
        final_model = self._safe_str((ai_result or {}).get('model_name')) or 'rule+stats-engine'
        tokens_input = int((ai_result or {}).get('tokens_input') or 0)
        tokens_output = int((ai_result or {}).get('tokens_output') or 0)
        fallback_reasons = []
        if ai_status != 'SUCCESS':
            fallback_reasons.append('LLM_NOT_SUCCESS')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        if ai_status == 'SUCCESS' and ((not ai_summary_raw and bool(fallback_summary)) or (not ai_markdown_raw and bool(fallback_markdown))):
            fallback_reasons.append('LLM_EMPTY_OUTPUT')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        focused_view = (built.get('structured') or {}).get('query_focused')
        if self._is_off_topic_answer(ask_text, final_summary + '\n' + final_markdown, focused_view):
            fallback_reasons.append('LLM_OFF_TOPIC')
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
            final_model = 'rule+stats-engine'
        fallback_used = bool(fallback_reasons and (fallback_summary or fallback_markdown))
        llm_status_for_display = ai_status
        llm_error_for_display = ai_error_raw
        if fallback_used and ai_status == 'SUCCESS':
            llm_status_for_display = 'DEGRADED'
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM returned empty summary/markdown; switched to rule fallback.'
        if 'LLM_OFF_TOPIC' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM answer judged off-topic; switched to rule fallback.'
        hard_fail = False
        if 'LLM_NOT_SUCCESS' in fallback_reasons:
            hard_fail = True
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons:
            hard_fail = True
        if 'LLM_OFF_TOPIC' in fallback_reasons:
            hard_fail = True

        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['table_scope'] = {
            'selected_table_count': len(related_table_names or []),
            'selected_table_names': list(related_table_names or []),
            'dataset_table_count': len(dataset.get('tables') or []),
            'dataset_field_count': len(dataset.get('fields') or []),
        }
        built_structured['llm'] = {
            'status': llm_status_for_display or 'SKIPPED',
            'model_name': final_model,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'error': llm_error_for_display,
            'response_format': self._safe_str((ai_result or {}).get('response_format')) or self._ai_response_format,
            'payload_stats': (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {},
            'reasoning_markdown': self._safe_str((ai_result or {}).get('reasoning_markdown')),
        }
        built_structured['query_focus_applied'] = {
            'used_fallback': fallback_used,
            'fallback_reason': ','.join(fallback_reasons) if fallback_used else '',
        }
        built['structured'] = built_structured
        if hard_fail:
            ended_at = beijing_now()
            task.status = 'FAILED'
            task.error_message = llm_error_for_display or 'LLM output invalid.'
            task.ended_at = ended_at
            task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
            task.skill_run_id = run.run_id
            run.status = 'FAILED'
            run.error_message = llm_error_for_display or 'LLM output invalid.'
            run.ended_at = ended_at
            run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())
            self._finish_skill_run_step(
                s5,
                status='FAILED',
                output_payload={'llm_status': llm_status_for_display},
                row_count=len(enhanced_edges),
                error_message=llm_error_for_display or 'LLM output invalid.',
            )
            return {
                'result_id': '',
                'summary': '',
                'markdown': '',
                'tokens_input': tokens_input,
                'tokens_output': tokens_output,
            }

        result = AiAskResult(
            result_id=self._generate_id('AQR'),
            session_id=task.session_id,
            task_id=task.task_id,
            source_id=source_id or None,
            result_type=analysis_type,
            skill_code=self._safe_str(run.skill_code),
            skill_version=int(run.skill_version or 1),
            result_view_type='mixed',
            title=f'AI_ASK_RESULT_{analysis_type}_{datetime.now().strftime("%H%M%S")}',
            summary_text=final_summary,
            detail_markdown=final_markdown,
            structured_json=self._json_dumps(built['structured'], ensure_ascii=False),
            status='SUCCESS',
            model_name=final_model,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            generated_at=beijing_now(),
        )
        db.session.add(result)
        db.session.flush()

        for item in (built['structured'].get('top_tables') or [])[:30]:
            db.session.add(
                AiAskResultEvidence(
                    result_id=result.result_id,
                    evidence_type='top_table',
                    evidence_key=self._safe_str(item.get('table_name')),
                    evidence_value=self._json_dumps(item, ensure_ascii=False),
                    score=float(item.get('sensitivity_peak_score') or 0),
                    extra_json=self._json_dumps({'row_count': item.get('row_count')}, ensure_ascii=False),
                )
            )
        uncertain_items = built['structured'].get('uncertain_standard_matches') or []
        for item in uncertain_items[:50]:
            db.session.add(
                AiAskResultEvidence(
                    result_id=result.result_id,
                    evidence_type='standard_match_uncertain',
                    evidence_key=f"{self._safe_str(item.get('table_name'))}.{self._safe_str(item.get('field_name'))}",
                    evidence_value=self._safe_str(item.get('semantic_reason')),
                    score=float(item.get('semantic_confidence') or 0),
                    extra_json=self._json_dumps(item, ensure_ascii=False),
                )
            )
        graph_payload = built.get('graph') if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
        db.session.add(
            AiAskGraphSnapshot(
                snapshot_id=self._generate_id('AQG'),
                session_id=task.session_id,
                task_id=task.task_id,
                result_id=result.result_id,
                graph_type='table_relation',
                graph_json=self._json_dumps(graph_payload, ensure_ascii=False),
                node_count=len(graph_payload.get('nodes') or []),
                edge_count=len(graph_payload.get('edges') or []),
            )
        )

        assistant_message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=task.session_id,
            role='ASSISTANT',
            content_text=final_summary,
            content_json=self._json_dumps(
                {
                    'summary': final_summary,
                    'result_id': result.result_id,
                    'analysis_type': analysis_type,
                    'model_name': final_model,
                    'llm_status': self._safe_str((ai_result or {}).get('status')),
                    'llm_error': self._safe_str((ai_result or {}).get('error')),
                    'skill_code': self._safe_str(run.skill_code),
                    'skill_run_id': self._safe_str(run.run_id),
                },
                ensure_ascii=False,
            ),
            attachments_json=self._json_dumps([], ensure_ascii=False),
            status='SENT',
            creator='assistant',
        )
        db.session.add(assistant_message)

        task.status = 'SUCCESS'
        task.output_result_id = result.result_id
        task.error_message = None
        ended_at = beijing_now()
        task.ended_at = ended_at
        task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
        task.skill_run_id = run.run_id

        run.status = 'SUCCESS'
        run.output_payload_json = self._json_dumps(
            {
                'result_id': result.result_id,
                'summary': final_summary,
                'metrics': built.get('metrics') if isinstance(built.get('metrics'), dict) else {},
            },
            ensure_ascii=False,
        )
        run.tokens_input = tokens_input
        run.tokens_output = tokens_output
        run.ended_at = ended_at
        run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())

        # Skill artifacts: optionally persisted on filesystem and registered in ai_ask_skill_artifacts (DB).
        def _persist_relationship_artifacts():
            self._safe_artifact_json_file(
                run=run,
                result_id=result.result_id,
                artifact_type='overlap_metrics_json',
                payload_obj={
                    'run_id': self._safe_str(run.run_id),
                    'result_id': self._safe_str(result.result_id),
                    'analysis_type': self._safe_str(analysis_type),
                    'rows': overlap_metrics[:artifact_metric_limit],
                },
                meta_obj={
                    'granularity': 'table_pair',
                    'table_count': len(related_table_names or []),
                    'metric_count': len(overlap_metrics),
                },
            )
            for table_id, rows in list(overlap_table_groups.items())[:artifact_table_limit]:
                self._safe_artifact_json_file(
                    run=run,
                    result_id=result.result_id,
                    artifact_type='overlap_metrics_table_json',
                    payload_obj={
                        'run_id': self._safe_str(run.run_id),
                        'result_id': self._safe_str(result.result_id),
                        'table_id': self._safe_str(table_id),
                        'rows': rows[:artifact_metric_limit],
                    },
                    meta_obj={
                        'granularity': 'table_id',
                        'table_id': self._safe_str(table_id),
                        'metric_count': len(rows),
                    },
                    file_name_suffix=self._safe_str(table_id),
                )
            top_edges_for_csv = enhanced_edges[:artifact_edge_limit]
            csv_rows = [
                [
                    self._safe_str(x.get('source')),
                    self._safe_str(x.get('target')),
                    self._safe_str(x.get('label')),
                    self._safe_str(x.get('type')),
                    self._safe_str(x.get('relation_type')),
                    float(x.get('score') or 0.0),
                    float(x.get('confidence') or 0.0),
                    float(x.get('overlap_fk_in_pk_ratio') or 0.0),
                    float(x.get('overlap_pk_in_fk_ratio') or 0.0),
                    float(x.get('overlap_jaccard') or 0.0),
                    int(x.get('overlap_intersection_count') or 0),
                    self._safe_str(x.get('explain')),
                ]
                for x in top_edges_for_csv
            ]
            self._safe_artifact_csv_file(
                run=run,
                result_id=result.result_id,
                artifact_type='top_edges_csv',
                header=[
                    'source_table_id',
                    'target_table_id',
                    'field_label',
                    'edge_type',
                    'relation_type',
                    'score',
                    'confidence',
                    'fk_in_pk_ratio',
                    'pk_in_fk_ratio',
                    'jaccard',
                    'intersection_count',
                    'explain',
                ],
                rows=csv_rows,
                meta_obj={
                    'granularity': 'table_pair',
                    'row_count': len(csv_rows),
                },
            )
            self._safe_artifact_json_file(
                run=run,
                result_id=result.result_id,
                artifact_type='graph_snapshot_json',
                payload_obj={
                    'run_id': self._safe_str(run.run_id),
                    'result_id': self._safe_str(result.result_id),
                    'graph': graph_payload,
                },
                meta_obj={
                    'granularity': 'graph',
                    'node_count': len(graph_payload.get('nodes') or []),
                    'edge_count': len(graph_payload.get('edges') or []),
                },
            )

        if artifact_enabled:
            if artifact_async:
                try:
                    app_obj = current_app._get_current_object()

                    def _artifact_worker():
                        try:
                            with app_obj.app_context():
                                _persist_relationship_artifacts()
                                db.session.commit()
                        except Exception:
                            try:
                                db.session.rollback()
                            except Exception:
                                pass
                    threading.Thread(target=_artifact_worker, daemon=True).start()
                except Exception:
                    _persist_relationship_artifacts()
            else:
                _persist_relationship_artifacts()

        self._finish_skill_run_step(
            s5,
            status=self._step_status_from_llm_status(llm_status_for_display),
            output_payload={'result_id': result.result_id, 'llm_status': llm_status_for_display},
            row_count=len((graph_payload.get('edges') or [])),
            error_message=(llm_error_for_display if self._step_status_from_llm_status(llm_status_for_display) != 'SUCCESS' else ''),
        )

        return {
            'result_id': result.result_id,
            'summary': final_summary,
            'markdown': final_markdown,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
        }

    def _run_code_skill_pipeline(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages):
        step_cfg_scope = self._get_skill_step_runtime_config('code', 'table_scope_infer', default={'max_selected_tables': 120})
        sample_cfg = self._get_skill_step_runtime_config('code', 'distinct_sample_bind', default={'max_samples_per_field': 10})
        risk_cfg = self._get_skill_step_runtime_config('code', 'code_risk_rank', default={'high_risk_limit': 200, 'uncertain_confidence_threshold': 70})
        max_selected_tables = max(10, min(self._safe_int(step_cfg_scope.get('max_selected_tables'), 120), 5000))
        max_samples_per_field = max(1, min(self._safe_int(sample_cfg.get('max_samples_per_field'), 10), 50))
        high_risk_limit = max(20, min(self._safe_int(risk_cfg.get('high_risk_limit'), 200), 2000))
        uncertain_confidence_threshold = max(1, min(self._safe_int(risk_cfg.get('uncertain_confidence_threshold'), 70), 100))

        s1 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='table_scope_infer',
            step_name='代码场景表范围识别',
            step_type='RULE',
            step_order=10,
            status='RUNNING',
            input_payload={'ask_text': ask_text, 'source_id': source_id},
        )
        related_table_names = self._infer_related_table_names(source_id, ask_text)[:max_selected_tables]
        self._finish_skill_run_step(
            s1,
            status='SUCCESS',
            output_payload={'selected_table_names': related_table_names, 'selected_table_count': len(related_table_names)},
            row_count=len(related_table_names),
        )

        s2 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='code_field_collect',
            step_name='代码字段证据聚合',
            step_type='SQL',
            step_order=20,
            status='RUNNING',
            input_payload={'selected_table_count': len(related_table_names)},
        )
        dataset = self._build_context_dataset(source_id, analysis_type='code', related_table_names=related_table_names)
        code_rows = dataset.get('code_fields') if isinstance(dataset.get('code_fields'), list) else []
        code_rows = [x for x in code_rows if self._safe_str(x.get('probe_result')).upper() == 'CODE']
        self._finish_skill_run_step(
            s2,
            status='SUCCESS',
            output_payload={'code_field_rows_count': len(code_rows)},
            row_count=len(code_rows),
        )

        s3 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='distinct_sample_bind',
            step_name='代码字段样本绑定',
            step_type='RULE',
            step_order=30,
            status='RUNNING',
            input_payload={'code_field_rows_count': len(code_rows), 'max_samples_per_field': max_samples_per_field},
        )
        sample_index = {}
        for sample in (dataset.get('field_distinct_samples') or []):
            if not isinstance(sample, dict):
                continue
            table_name = self._safe_str(sample.get('table_name'))
            field_name = self._safe_str(sample.get('field_name'))
            if not table_name or not field_name:
                continue
            sample_index[(table_name.lower(), field_name.lower())] = sample
        sample_bindings = []
        for row in code_rows:
            table_name = self._safe_str(row.get('table_name'))
            field_name = self._safe_str(row.get('field_name'))
            sample_row = sample_index.get((table_name.lower(), field_name.lower()), {})
            samples = sample_row.get('distinct_samples') if isinstance(sample_row.get('distinct_samples'), list) else []
            bound_samples = [self._safe_str(x) for x in samples if self._safe_str(x)]
            bound_samples = bound_samples[:max_samples_per_field]
            sample_bindings.append(
                {
                    'table_name': table_name,
                    'field_name': field_name,
                    'sample_count': len(bound_samples),
                    'samples': bound_samples,
                    'probe_result': self._safe_str(row.get('probe_result')),
                }
            )
            row['distinct_samples'] = bound_samples
            row['distinct_sample_count'] = len(bound_samples)
        self._finish_skill_run_step(
            s3,
            status='SUCCESS',
            output_payload={'sample_binding_count': len(sample_bindings), 'max_samples_per_field': max_samples_per_field},
            row_count=len(sample_bindings),
        )

        s4 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='standard_mapping',
            step_name='标准代码映射整理',
            step_type='RULE',
            step_order=40,
            status='RUNNING',
            input_payload={'code_field_rows_count': len(code_rows), 'ask_text': self._safe_str(ask_text)[:300]},
        )
        mapping_cfg = self._get_skill_step_runtime_config(
            'code',
            'standard_mapping',
            default={
                'translation_intent_mode': 'hybrid',
                'translation_intent_use_ai': False,
                'translation_intent_ai_threshold': 70,
                'translation_intent_keywords': '',
                'translation_max_rows': 20000,
            },
        )
        translation_intent_hit, translation_intent_meta = self._detect_code_translation_intent(ask_text, mapping_cfg)
        std_infos = StandardCodeInfo.query.filter(StandardCodeInfo.is_enabled == True).all()
        std_name_map = {}
        std_name_to_id = {}
        for item in std_infos:
            code_table_id = self._safe_str(getattr(item, 'code_table_id', ''))
            code_name = self._safe_str(getattr(item, 'code_name', ''))
            if code_table_id and code_name:
                std_name_map[code_table_id] = code_name
                std_name_to_id[code_name.lower()] = code_table_id
        dictionary_rows = []
        import_rows = []
        for row in code_rows:
            table_name = self._safe_str(row.get('table_name'))
            field_name = self._safe_str(row.get('field_name'))
            field_samples = []
            for sample in (dataset.get('field_distinct_samples') or []):
                if not isinstance(sample, dict):
                    continue
                if self._safe_str(sample.get('table_name')) == table_name and self._safe_str(sample.get('field_name')) == field_name:
                    field_samples = sample.get('distinct_samples') if isinstance(sample.get('distinct_samples'), list) else []
                    break
            std_match = row.get('standard_code_match') if isinstance(row.get('standard_code_match'), dict) else {}
            matched_table_id = self._safe_str(std_match.get('matched_table_id'))
            if not matched_table_id:
                legacy_matched = self._safe_str(std_match.get('matched_table'))
                if legacy_matched and legacy_matched in std_name_map:
                    matched_table_id = legacy_matched
                elif legacy_matched:
                    matched_table_id = std_name_to_id.get(legacy_matched.lower(), '')
            matched_name = std_name_map.get(matched_table_id, '')
            semantic = std_match.get('semantic_recheck') if isinstance(std_match.get('semantic_recheck'), dict) else {}
            dictionary_rows.append(
                {
                    'table_name': table_name,
                    'field_name': field_name,
                    'field_name_cn': '',
                    'enum_samples': field_samples[:10],
                    'standard_code_table_id': matched_table_id,
                    'standard_code_name': matched_name,
                    'ai_review_result': self._safe_str(semantic.get('verdict') or ''),
                    'ai_review_reason': self._safe_str(semantic.get('reason') or ''),
                }
            )
            if matched_table_id:
                import_rows.append(
                    {
                        'code_table_id': matched_table_id,
                        'code_type': self._safe_str(row.get('result_sub_type') or 'AUTO'),
                        'code_value': self._safe_str(field_name),
                        'code_name': matched_name or field_name,
                        'source_table': table_name,
                        'source_field': field_name,
                    }
                )
        translation_payload = {'enabled': False, 'reason': 'INTENT_NOT_HIT', 'table_count': 0, 'rows': [], 'tables': []}
        if translation_intent_hit:
            translation_payload = self._build_code_translation_payload(
                dictionary_rows=dictionary_rows,
                source_id=source_id,
                ask_text=ask_text,
                max_rows=self._safe_int((mapping_cfg or {}).get('translation_max_rows'), 20000),
            )
        self._finish_skill_run_step(
            s4,
            status='SUCCESS',
            output_payload={
                'dictionary_rows_count': len(dictionary_rows),
                'import_rows_count': len(import_rows),
                'translation_intent_hit': bool(translation_intent_hit),
                'translation_intent_keywords': (translation_intent_meta or {}).get('matched_keywords') if isinstance(translation_intent_meta, dict) else [],
                'translation_intent_mode': self._safe_str((translation_intent_meta or {}).get('mode') if isinstance(translation_intent_meta, dict) else ''),
                'translation_intent_rule_hit': bool((translation_intent_meta or {}).get('rule_hit')) if isinstance(translation_intent_meta, dict) else False,
                'translation_intent_ai_hit': bool((translation_intent_meta or {}).get('ai_hit')) if isinstance(translation_intent_meta, dict) else False,
                'translation_intent_ai_score': int((translation_intent_meta or {}).get('ai_score') or 0) if isinstance(translation_intent_meta, dict) else 0,
                'translation_intent_ai_reason': self._safe_str((translation_intent_meta or {}).get('ai_reason') if isinstance(translation_intent_meta, dict) else ''),
                'translation_enabled': bool(translation_payload.get('enabled')),
                'translation_table_count': int(translation_payload.get('table_count') or 0),
                'translation_row_count': int(translation_payload.get('row_count') or 0),
            },
            row_count=len(dictionary_rows),
        )

        s5 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='code_risk_rank',
            step_name='代码映射风险分级',
            step_type='RULE',
            step_order=50,
            status='RUNNING',
            input_payload={
                'dictionary_rows_count': len(dictionary_rows),
                'uncertain_confidence_threshold': uncertain_confidence_threshold,
                'high_risk_limit': high_risk_limit,
            },
        )
        sample_map = {
            (self._safe_str(item.get('table_name')).lower(), self._safe_str(item.get('field_name')).lower()): item
            for item in sample_bindings
            if self._safe_str(item.get('table_name')) and self._safe_str(item.get('field_name'))
        }
        risk_rows = []
        for item in dictionary_rows:
            key = (self._safe_str(item.get('table_name')).lower(), self._safe_str(item.get('field_name')).lower())
            sample_item = sample_map.get(key, {})
            sample_count = int(sample_item.get('sample_count') or 0)
            review_result = self._safe_str(item.get('ai_review_result')).upper()
            matched = bool(self._safe_str(item.get('standard_code_table_id')))
            match_penalty = 0
            if not matched:
                match_penalty += 60
            elif review_result == 'UNCERTAIN':
                match_penalty += 35
            elif review_result and review_result not in ('', 'PASS', 'MATCH', 'OK'):
                match_penalty += 10
            if sample_count == 0:
                match_penalty += 10
            if sample_count >= 5:
                match_penalty -= 5
            if self._safe_str(item.get('ai_review_result')).upper() == 'UNCERTAIN':
                match_penalty += 15
            risk_score = max(0, min(100, match_penalty))
            if risk_score >= uncertain_confidence_threshold:
                risk_level = 'HIGH'
            elif risk_score >= max(35, uncertain_confidence_threshold - 25):
                risk_level = 'MEDIUM'
            else:
                risk_level = 'LOW'
            risk_rows.append(
                {
                    **item,
                    'sample_count': sample_count,
                    'risk_score': risk_score,
                    'risk_level': risk_level,
                    'risk_reason': ' / '.join(
                        [x for x in [
                            ('未命中标准码' if not matched else ''),
                            ('语义复核不确定' if review_result == 'UNCERTAIN' else ''),
                            ('缺少样本' if sample_count == 0 else ''),
                        ] if x]
                    ),
                }
            )
        risk_rows.sort(key=lambda x: (int(x.get('risk_score') or 0), int(x.get('sample_count') or 0)), reverse=True)
        high_risk_rows = [x for x in risk_rows if self._safe_str(x.get('risk_level')).upper() == 'HIGH'][:high_risk_limit]
        self._finish_skill_run_step(
            s5,
            status='SUCCESS',
            output_payload={
                'risk_rows_count': len(risk_rows),
                'high_risk_rows_count': len(high_risk_rows),
                'uncertain_confidence_threshold': uncertain_confidence_threshold,
            },
            row_count=len(risk_rows),
        )

        s6 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='result_render',
            step_name='代码字典渲染与落库',
            step_type='RENDER',
            step_order=60,
            status='RUNNING',
            input_payload={'dictionary_rows_count': len(dictionary_rows)},
        )
        attachment_context = self._build_attachment_context(attachments)
        built = self._build_structured_result('code', ask_text, dataset, attachment_context)
        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['code_skill'] = {
            'dictionary_rows': dictionary_rows[:2000],
            'import_rows': import_rows[:2000],
            'sample_bindings': sample_bindings[:2000],
            'risk_rows': risk_rows[:2000],
            'high_risk_rows': high_risk_rows[:2000],
            'translation': {
                'intent_hit': bool(translation_intent_hit),
                'intent_keywords': (translation_intent_meta or {}).get('matched_keywords') if isinstance(translation_intent_meta, dict) else [],
                'intent_mode': self._safe_str((translation_intent_meta or {}).get('mode') if isinstance(translation_intent_meta, dict) else ''),
                'intent_rule_hit': bool((translation_intent_meta or {}).get('rule_hit')) if isinstance(translation_intent_meta, dict) else False,
                'intent_ai_hit': bool((translation_intent_meta or {}).get('ai_hit')) if isinstance(translation_intent_meta, dict) else False,
                'intent_ai_score': int((translation_intent_meta or {}).get('ai_score') or 0) if isinstance(translation_intent_meta, dict) else 0,
                'intent_ai_reason': self._safe_str((translation_intent_meta or {}).get('ai_reason') if isinstance(translation_intent_meta, dict) else ''),
                'enabled': bool(translation_payload.get('enabled')),
                'reason': self._safe_str(translation_payload.get('reason')),
                'table_count': int(translation_payload.get('table_count') or 0),
                'row_count': int(translation_payload.get('row_count') or 0),
                'tables': (translation_payload.get('tables') if isinstance(translation_payload.get('tables'), list) else [])[:200],
                'rows': (translation_payload.get('rows') if isinstance(translation_payload.get('rows'), list) else [])[:20000],
            },
            'summary': {
                'code_field_rows_count': len(code_rows),
                'sample_binding_count': len(sample_bindings),
                'dictionary_rows_count': len(dictionary_rows),
                'import_rows_count': len(import_rows),
                'risk_rows_count': len(risk_rows),
                'high_risk_rows_count': len(high_risk_rows),
                'translation_enabled': bool(translation_payload.get('enabled')),
                'translation_table_count': int(translation_payload.get('table_count') or 0),
                'translation_row_count': int(translation_payload.get('row_count') or 0),
            },
        }
        built['structured'] = built_structured
        built['markdown'] = (
            self._safe_str(built.get('markdown'))
            + '\n\n'
            + '\n'.join([
                '### Code Skill Runtime',
                f"- Code-field rows: {len(code_rows)}",
                f"- Sample bindings: {len(sample_bindings)}",
                f"- Dictionary rows: {len(dictionary_rows)}",
                f"- High risk rows: {len(high_risk_rows)}",
                f"- Translation enabled: {'yes' if bool(translation_payload.get('enabled')) else 'no'}",
                f"- Translation rows: {int(translation_payload.get('row_count') or 0)}",
            ])
        ).strip()

        ai_result = None
        try:
            ai_result = self._ask_llm_summary(
                analysis_type='code',
                ask_text=ask_text,
                dataset=dataset,
                structured=built_structured,
                context_messages=context_messages,
                task=task,
                run=run,
                attachment_context=attachment_context,
            )
        except Exception as ai_exc:
            ai_result = {
                'status': 'FAILED',
                'summary': '',
                'markdown': '',
                'model_name': 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': self._safe_str(ai_exc)[:500],
                'response_format': 'markdown',
                'payload_stats': {},
            }

        focused_fallback = self._build_focus_fallback_answer(
            ask_text,
            built,
            {
                'skill_code': self._safe_str(getattr(run, 'skill_code', '')),
                'analysis_type': 'code',
                'run_id': self._safe_str(getattr(run, 'run_id', '')),
            },
        )
        fallback_summary = self._safe_str((focused_fallback or {}).get('summary'))
        fallback_markdown = self._safe_str((focused_fallback or {}).get('markdown'))
        ai_status = self._safe_str((ai_result or {}).get('status')).upper() or 'SKIPPED'
        ai_summary_raw = self._safe_str((ai_result or {}).get('summary'))
        ai_markdown_raw = self._safe_str((ai_result or {}).get('markdown'))
        ai_error_raw = self._safe_str((ai_result or {}).get('error'))
        final_summary = ai_summary_raw or fallback_summary or self._safe_str(built.get('summary'))
        final_markdown = ai_markdown_raw or fallback_markdown or self._safe_str(built.get('markdown'))
        final_model = self._safe_str((ai_result or {}).get('model_name')) or 'rule+stats-engine'
        tokens_input = int((ai_result or {}).get('tokens_input') or 0)
        tokens_output = int((ai_result or {}).get('tokens_output') or 0)
        fallback_reasons = []
        if ai_status != 'SUCCESS':
            fallback_reasons.append('LLM_NOT_SUCCESS')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        if ai_status == 'SUCCESS' and ((not ai_summary_raw and bool(fallback_summary)) or (not ai_markdown_raw and bool(fallback_markdown))):
            fallback_reasons.append('LLM_EMPTY_OUTPUT')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        focused_view = (built.get('structured') or {}).get('query_focused')
        if self._is_off_topic_answer(ask_text, final_summary + '\n' + final_markdown, focused_view):
            fallback_reasons.append('LLM_OFF_TOPIC')
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
            final_model = 'rule+stats-engine'
        fallback_used = bool(fallback_reasons and (fallback_summary or fallback_markdown))
        llm_status_for_display = ai_status
        llm_error_for_display = ai_error_raw
        if fallback_used and ai_status == 'SUCCESS':
            llm_status_for_display = 'DEGRADED'
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM returned empty summary/markdown; switched to rule fallback.'
        if 'LLM_OFF_TOPIC' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM answer judged off-topic; switched to rule fallback.'
        hard_fail = False
        if 'LLM_NOT_SUCCESS' in fallback_reasons:
            hard_fail = True
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons:
            hard_fail = True
        if 'LLM_OFF_TOPIC' in fallback_reasons:
            hard_fail = True

        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['table_scope'] = {
            'selected_table_count': len(related_table_names or []),
            'selected_table_names': list(related_table_names or []),
            'dataset_table_count': len(dataset.get('tables') or []),
            'dataset_field_count': len(dataset.get('fields') or []),
        }
        built_structured['llm'] = {
            'status': llm_status_for_display or 'SKIPPED',
            'model_name': final_model,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'error': llm_error_for_display,
            'response_format': self._safe_str((ai_result or {}).get('response_format')) or self._ai_response_format,
            'payload_stats': (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {},
            'reasoning_markdown': self._safe_str((ai_result or {}).get('reasoning_markdown')),
        }
        built_structured['query_focus_applied'] = {
            'used_fallback': fallback_used,
            'fallback_reason': ','.join(fallback_reasons) if fallback_used else '',
        }
        built['structured'] = built_structured
        if hard_fail:
            ended_at = beijing_now()
            task.status = 'FAILED'
            task.error_message = llm_error_for_display or 'LLM output invalid.'
            task.ended_at = ended_at
            task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
            task.skill_run_id = run.run_id
            run.status = 'FAILED'
            run.error_message = llm_error_for_display or 'LLM output invalid.'
            run.ended_at = ended_at
            run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())
            self._finish_skill_run_step(
                s4,
                status='FAILED',
                output_payload={'llm_status': llm_status_for_display},
                row_count=len(dictionary_rows),
                error_message=llm_error_for_display or 'LLM output invalid.',
            )
            return {
                'result_id': '',
                'summary': '',
                'markdown': '',
                'tokens_input': tokens_input,
                'tokens_output': tokens_output,
            }

        result = AiAskResult(
            result_id=self._generate_id('AQR'),
            session_id=task.session_id,
            task_id=task.task_id,
            source_id=source_id or None,
            result_type='code',
            skill_code=self._safe_str(run.skill_code),
            skill_version=int(run.skill_version or 1),
            result_view_type='mixed',
            title=f'AI_ASK_RESULT_code_{datetime.now().strftime("%H%M%S")}',
            summary_text=final_summary,
            detail_markdown=final_markdown,
            structured_json=self._json_dumps(built['structured'], ensure_ascii=False),
            status='SUCCESS',
            model_name=final_model,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            generated_at=beijing_now(),
        )
        db.session.add(result)
        db.session.flush()

        for item in dictionary_rows[:500]:
            db.session.add(
                AiAskResultEvidence(
                    result_id=result.result_id,
                    evidence_type='code_dictionary',
                    evidence_key=f"{self._safe_str(item.get('table_name'))}.{self._safe_str(item.get('field_name'))}",
                    evidence_value=self._json_dumps(item, ensure_ascii=False),
                    score=None,
                    extra_json=self._json_dumps({'standard_code_table_id': self._safe_str(item.get('standard_code_table_id'))}, ensure_ascii=False),
                )
            )

        graph_payload = built.get('graph') if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
        db.session.add(
            AiAskGraphSnapshot(
                snapshot_id=self._generate_id('AQG'),
                session_id=task.session_id,
                task_id=task.task_id,
                result_id=result.result_id,
                graph_type='table_relation',
                graph_json=self._json_dumps(graph_payload, ensure_ascii=False),
                node_count=len(graph_payload.get('nodes') or []),
                edge_count=len(graph_payload.get('edges') or []),
            )
        )

        assistant_message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=task.session_id,
            role='ASSISTANT',
            content_text=final_summary,
            content_json=self._json_dumps(
                {
                    'summary': final_summary,
                    'result_id': result.result_id,
                    'analysis_type': 'code',
                    'model_name': final_model,
                    'llm_status': self._safe_str((ai_result or {}).get('status')),
                    'llm_error': self._safe_str((ai_result or {}).get('error')),
                    'skill_code': self._safe_str(run.skill_code),
                    'skill_run_id': self._safe_str(run.run_id),
                },
                ensure_ascii=False,
            ),
            attachments_json=self._json_dumps([], ensure_ascii=False),
            status='SENT',
            creator='assistant',
        )
        db.session.add(assistant_message)

        task.status = 'SUCCESS'
        task.output_result_id = result.result_id
        task.error_message = None
        ended_at = beijing_now()
        task.ended_at = ended_at
        task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
        task.skill_run_id = run.run_id

        run.status = 'SUCCESS'
        run.output_payload_json = self._json_dumps(
            {
                'result_id': result.result_id,
                'summary': final_summary,
                'metrics': built.get('metrics') if isinstance(built.get('metrics'), dict) else {},
            },
            ensure_ascii=False,
        )
        run.tokens_input = tokens_input
        run.tokens_output = tokens_output
        run.ended_at = ended_at
        run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())

        self._finish_skill_run_step(
            s6,
            status=self._step_status_from_llm_status(llm_status_for_display),
            output_payload={'result_id': result.result_id, 'llm_status': llm_status_for_display},
            row_count=len(dictionary_rows),
        )

        return {
            'result_id': result.result_id,
            'summary': final_summary,
            'markdown': final_markdown,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
        }

    def _detect_code_translation_intent(self, ask_text, runtime_cfg=None):
        cfg = runtime_cfg if isinstance(runtime_cfg, dict) else {}
        text = self._safe_str(ask_text).strip().lower()
        if not text:
            return False, {'matched_keywords': [], 'rule_hit': False, 'ai_hit': False, 'mode': self._safe_str(cfg.get('translation_intent_mode') or 'hybrid')}

        default_keywords = [
            '代码翻译', '码值翻译', '翻译代码', '翻译码值', '代码含义', '码值含义',
            '代码释义', '枚举翻译', '标准码翻译',
            'code translate', 'translate code', 'code mapping', 'decode value', 'code meaning',
        ]
        extra_raw = self._safe_str(cfg.get('translation_intent_keywords'))
        extra_keywords = [self._safe_str(x).strip().lower() for x in extra_raw.split(',') if self._safe_str(x).strip()]
        keywords = list(dict.fromkeys([x.lower() for x in default_keywords + extra_keywords if x]))
        matched = [kw for kw in keywords if kw in text][:20]
        rule_hit = bool(matched)

        mode = self._safe_str(cfg.get('translation_intent_mode') or 'hybrid').strip().lower()
        if mode not in ('rule', 'ai', 'hybrid'):
            mode = 'hybrid'

        ai_enabled = self._safe_bool(cfg.get('translation_intent_use_ai'), False)
        ai_threshold = max(1, min(self._safe_int(cfg.get('translation_intent_ai_threshold'), 70), 100))
        ai_hit = False
        ai_score = 0
        ai_reason = ''

        if ai_enabled and mode in ('ai', 'hybrid') and self._ai_ready():
            ai_res = self._infer_code_translation_intent_with_ai(ask_text=ask_text, keywords=matched)
            ai_score = int(ai_res.get('score') or 0)
            ai_reason = self._safe_str(ai_res.get('reason'))
            ai_hit = bool(ai_res.get('hit')) and ai_score >= ai_threshold

        if mode == 'rule':
            final_hit = rule_hit
        elif mode == 'ai':
            final_hit = ai_hit
        else:
            final_hit = bool(rule_hit or ai_hit)

        return final_hit, {
            'matched_keywords': matched,
            'rule_hit': rule_hit,
            'ai_hit': ai_hit,
            'ai_score': ai_score,
            'ai_reason': ai_reason,
            'ai_threshold': ai_threshold,
            'mode': mode,
        }

    def _infer_code_translation_intent_with_ai(self, *, ask_text, keywords):
        if not self._ai_ready():
            return {'hit': False, 'score': 0, 'reason': 'AI_NOT_READY'}
        kw = keywords if isinstance(keywords, list) else []
        system_prompt = (
            '你是一个意图分类器。'
            '仅判断用户问题是否明确要求“把代码值翻译成人类可读名称/含义（码值翻译）”。'
            '如果只是泛分析、风险、治理，不算码值翻译。'
            '返回JSON: {"hit": boolean, "score": 0-100, "reason": "string"}。'
        )
        user_prompt = (
            '请判断下面问题是否需要做“完整代码翻译”。\n'
            f'问题: {self._safe_str(ask_text)}\n'
            f'规则命中关键词: {self._json_dumps(kw, ensure_ascii=False)}\n'
            '只返回JSON。'
        )
        try:
            content, _resp = self._call_openai_chat(
                [
                    {'role': 'system', 'content': system_prompt},
                    {'role': 'user', 'content': user_prompt},
                ],
                timeout_sec=30,
                temperature=float(self._ai_temperature),
                extra_payload={
                    'model': self._ai_model,
                    'max_tokens': 200,
                },
            )
            parsed = self._parse_json_from_text(content)
            if not isinstance(parsed, dict):
                return {'hit': False, 'score': 0, 'reason': 'AI_INVALID_JSON'}
            score = max(0, min(100, self._safe_int(parsed.get('score'), 0)))
            hit = self._safe_bool(parsed.get('hit'), False)
            reason = self._safe_str(parsed.get('reason'))
            return {'hit': hit, 'score': score, 'reason': reason}
        except Exception as e:
            return {'hit': False, 'score': 0, 'reason': self._safe_str(e)[:120]}

    def _build_code_translation_payload(self, dictionary_rows, source_id, ask_text, max_rows=20000):
        rows = dictionary_rows if isinstance(dictionary_rows, list) else []
        groups = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            table_id = self._safe_str(row.get('standard_code_table_id'))
            if not table_id:
                continue
            table_name = self._safe_str(row.get('table_name'))
            field_name = self._safe_str(row.get('field_name'))
            key = (table_name.lower(), field_name.lower())
            if table_id not in groups:
                groups[table_id] = {'field_keys': set(), 'field_refs': []}
            if key not in groups[table_id]['field_keys']:
                groups[table_id]['field_keys'].add(key)
                groups[table_id]['field_refs'].append({'table_name': table_name, 'field_name': field_name})

        if not groups:
            return {'enabled': False, 'reason': 'NO_MATCHED_STANDARD_TABLE', 'table_count': 0, 'tables': [], 'rows': []}

        matched_table_ids = list(groups.keys())[:100]
        std_items = (
            StandardCodeItem.query
            .filter(StandardCodeItem.is_enabled == True)
            .filter(StandardCodeItem.code_table_id.in_(matched_table_ids))
            .order_by(StandardCodeItem.code_table_id.asc(), StandardCodeItem.sort_order.asc(), StandardCodeItem.id.asc())
            .all()
        )
        by_table = {}
        for item in std_items:
            table_id = self._safe_str(getattr(item, 'code_table_id', ''))
            if not table_id:
                continue
            if table_id not in by_table:
                by_table[table_id] = []
            by_table[table_id].append(
                {
                    'code_value': self._safe_str(getattr(item, 'code_value', '')),
                    'code_name': self._safe_str(getattr(item, 'code_name', '')),
                    'code_type': self._safe_str(getattr(item, 'code_type', '')),
                    'parent_code': self._safe_str(getattr(item, 'parent_code', '')),
                    'code_description': self._safe_str(getattr(item, 'code_description', '')),
                    'sort_order': int(getattr(item, 'sort_order', 0) or 0),
                }
            )

        out_tables = []
        out_rows = []
        for table_id in matched_table_ids:
            field_refs = groups.get(table_id, {}).get('field_refs') or []
            items = by_table.get(table_id, [])
            for it in items:
                out_rows.append(
                    {
                        'code_table_id': table_id,
                        'code_value': self._safe_str(it.get('code_value')),
                        'code_name': self._safe_str(it.get('code_name')),
                        'code_type': self._safe_str(it.get('code_type')),
                        'parent_code': self._safe_str(it.get('parent_code')),
                        'code_description': self._safe_str(it.get('code_description')),
                        'field_refs': field_refs[:20],
                    }
                )
            out_tables.append(
                {
                    'code_table_id': table_id,
                    'field_ref_count': len(field_refs),
                    'item_count': len(items),
                    'field_refs': field_refs[:30],
                }
            )

        return {
            'enabled': True,
            'reason': 'INTENT_HIT',
            'source_id': self._safe_str(source_id),
            'ask_text': self._safe_str(ask_text),
            'table_count': len(out_tables),
            'row_count': len(out_rows),
            'tables': out_tables[:200],
            'rows': out_rows[:max(100, min(self._safe_int(max_rows, 20000), 100000))],
        }

    def _run_asset_skill_pipeline(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages):
        step_cfg_scope = self._get_skill_step_runtime_config('asset', 'table_scope_infer', default={'max_selected_tables': 150})
        step_cfg_kb = self._get_skill_step_runtime_config(
            'asset',
            'knowledge_retrieve',
            default={
                'kb_enabled': True,
                'kb_doc_path': 'docs/数据资产L1-L5分类概念详细知识文档及发改行业应用案例.md',
                'kb_chunk_chars': 1200,
                'kb_chunk_overlap': 120,
                'kb_top_k': 8,
                'kb_max_chars': 8000,
            },
        )
        step_cfg_rank = self._get_skill_step_runtime_config('asset', 'asset_class_rank', default={'max_priority_classes': 50})
        max_selected_tables = max(10, min(self._safe_int(step_cfg_scope.get('max_selected_tables'), 150), 5000))
        kb_top_k = max(1, min(self._safe_int(step_cfg_kb.get('kb_top_k'), 8), 50))
        kb_max_chars = max(1000, min(self._safe_int(step_cfg_kb.get('kb_max_chars'), 8000), 50000))
        max_priority_classes = max(5, min(self._safe_int(step_cfg_rank.get('max_priority_classes'), 50), 500))

        s1 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='table_scope_infer',
            step_name='资产场景表范围识别',
            step_type='RULE',
            step_order=10,
            status='RUNNING',
            input_payload={'ask_text': ask_text, 'source_id': source_id},
        )
        related_table_names = self._infer_related_table_names(source_id, ask_text)[:max_selected_tables]
        self._finish_skill_run_step(
            s1,
            status='SUCCESS',
            output_payload={'selected_table_names': related_table_names, 'selected_table_count': len(related_table_names)},
            row_count=len(related_table_names),
        )

        s2 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='taxonomy_prepare',
            step_name='资产分层准备',
            step_type='RULE',
            step_order=20,
            status='RUNNING',
            input_payload={'selected_table_count': len(related_table_names)},
        )
        dataset = self._build_context_dataset(source_id, analysis_type='asset', related_table_names=related_table_names)
        taxonomy_hints = [
            {'l1': '业务域', 'l2': '业务对象', 'l3': '主题类目', 'desc': '基于表名/标签/生命周期推导'},
            {'l1': '治理域', 'l2': '标准与代码', 'l3': '代码字典', 'desc': '基于代码字段与标准匹配推导'},
            {'l1': '合规域', 'l2': '敏感与安全', 'l3': '保护对象', 'desc': '基于敏感字段与评分推导'},
        ]
        self._finish_skill_run_step(
            s2,
            status='SUCCESS',
            output_payload={'taxonomy_hints': taxonomy_hints},
            row_count=len(taxonomy_hints),
        )

        s2b = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='knowledge_retrieve',
            step_name='L1-L5知识检索',
            step_type='RULE',
            step_order=25,
            status='RUNNING',
            input_payload={
                'selected_table_count': len(related_table_names),
                'kb_enabled': bool(step_cfg_kb.get('kb_enabled', True)),
                'kb_doc_path': self._safe_str(step_cfg_kb.get('kb_doc_path')),
                'kb_top_k': kb_top_k,
                'kb_max_chars': kb_max_chars,
            },
        )
        knowledge_hits = self._retrieve_asset_knowledge(
            ask_text=ask_text,
            related_table_names=related_table_names,
            runtime_cfg={
                'kb_enabled': bool(step_cfg_kb.get('kb_enabled', True)),
                'kb_doc_path': self._safe_str(step_cfg_kb.get('kb_doc_path')),
                'kb_chunk_chars': self._safe_int(step_cfg_kb.get('kb_chunk_chars'), 1200),
                'kb_chunk_overlap': self._safe_int(step_cfg_kb.get('kb_chunk_overlap'), 120),
                'kb_top_k': kb_top_k,
                'kb_max_chars': kb_max_chars,
            },
        )
        kb_doc_path_resolved = ''
        if knowledge_hits:
            kb_doc_path_resolved = self._safe_str((knowledge_hits[0] or {}).get('doc_path_resolved'))
        self._finish_skill_run_step(
            s2b,
            status='SUCCESS',
            output_payload={
                'knowledge_hit_count': len(knowledge_hits),
                'kb_doc_path': self._safe_str(step_cfg_kb.get('kb_doc_path')),
                'kb_doc_path_resolved': kb_doc_path_resolved,
            },
            row_count=len(knowledge_hits),
        )

        s3 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='asset_classify',
            step_name='资产分类推理',
            step_type='RULE',
            step_order=30,
            status='RUNNING',
            input_payload={'table_count': len(dataset.get('tables') or [])},
        )
        top_tables = dataset.get('tables') if isinstance(dataset.get('tables'), list) else []
        table_level_rows = dataset.get('table_level') if isinstance(dataset.get('table_level'), list) else []
        asset_classes = self._build_asset_classification(top_tables[:200], table_level_rows)
        class_rows = asset_classes.get('classes') if isinstance(asset_classes.get('classes'), list) else []
        self._finish_skill_run_step(
            s3,
            status='SUCCESS',
            output_payload={'asset_class_rows_count': len(class_rows)},
            row_count=len(class_rows),
        )

        s3b = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='asset_class_rank',
            step_name='资产建议分级',
            step_type='RULE',
            step_order=35,
            status='RUNNING',
            input_payload={'asset_class_rows_count': len(class_rows), 'max_priority_classes': max_priority_classes},
        )
        ranked_asset_classes = sorted(
            class_rows,
            key=lambda x: (
                int(x.get('priority') or 0),
                int(x.get('table_count') or 0),
            ),
            reverse=True,
        )[:max_priority_classes]
        self._finish_skill_run_step(
            s3b,
            status='SUCCESS',
            output_payload={'ranked_asset_class_count': len(ranked_asset_classes)},
            row_count=len(ranked_asset_classes),
        )

        s4 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='result_render',
            step_name='资产建议渲染与落库',
            step_type='RENDER',
            step_order=40,
            status='RUNNING',
            input_payload={'asset_class_rows_count': len(class_rows)},
        )
        attachment_context = self._build_attachment_context(attachments)
        built = self._build_structured_result('asset', ask_text, dataset, attachment_context)
        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['asset_skill'] = {
            'taxonomy_hints': taxonomy_hints,
            'asset_classification': asset_classes,
            'knowledge_hits': knowledge_hits,
            'ranked_asset_classes': ranked_asset_classes,
            'summary': {
                'knowledge_hit_count': len(knowledge_hits),
                'asset_class_rows_count': len(class_rows),
                'ranked_asset_class_count': len(ranked_asset_classes),
                'knowledge_doc_path': self._safe_str(step_cfg_kb.get('kb_doc_path')),
                'knowledge_doc_path_resolved': kb_doc_path_resolved,
            },
        }
        built['structured'] = built_structured

        ai_result = None
        try:
            ai_result = self._ask_llm_summary(
                analysis_type='asset',
                ask_text=ask_text,
                dataset=dataset,
                structured=built_structured,
                context_messages=context_messages,
                task=task,
                run=run,
                attachment_context=attachment_context,
            )
        except Exception as ai_exc:
            ai_result = {
                'status': 'FAILED',
                'summary': '',
                'markdown': '',
                'model_name': 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': self._safe_str(ai_exc)[:500],
                'response_format': 'markdown',
                'payload_stats': {},
            }

        focused_fallback = self._build_focus_fallback_answer(
            ask_text,
            built,
            {
                'skill_code': self._safe_str(getattr(run, 'skill_code', '')),
                'analysis_type': 'asset',
                'run_id': self._safe_str(getattr(run, 'run_id', '')),
            },
        )
        fallback_summary = self._safe_str((focused_fallback or {}).get('summary'))
        fallback_markdown = self._safe_str((focused_fallback or {}).get('markdown'))
        ai_status = self._safe_str((ai_result or {}).get('status')).upper() or 'SKIPPED'
        ai_summary_raw = self._safe_str((ai_result or {}).get('summary'))
        ai_markdown_raw = self._safe_str((ai_result or {}).get('markdown'))
        ai_error_raw = self._safe_str((ai_result or {}).get('error'))
        final_summary = ai_summary_raw or fallback_summary or self._safe_str(built.get('summary'))
        final_markdown = ai_markdown_raw or fallback_markdown or self._safe_str(built.get('markdown'))
        final_model = self._safe_str((ai_result or {}).get('model_name')) or 'rule+stats-engine'
        tokens_input = int((ai_result or {}).get('tokens_input') or 0)
        tokens_output = int((ai_result or {}).get('tokens_output') or 0)
        fallback_reasons = []
        if ai_status != 'SUCCESS':
            fallback_reasons.append('LLM_NOT_SUCCESS')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        if ai_status == 'SUCCESS' and ((not ai_summary_raw and bool(fallback_summary)) or (not ai_markdown_raw and bool(fallback_markdown))):
            fallback_reasons.append('LLM_EMPTY_OUTPUT')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        focused_view = (built.get('structured') or {}).get('query_focused')
        if self._is_off_topic_answer(ask_text, final_summary + '\n' + final_markdown, focused_view):
            fallback_reasons.append('LLM_OFF_TOPIC')
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
            final_model = 'rule+stats-engine'
        fallback_used = bool(fallback_reasons and (fallback_summary or fallback_markdown))
        llm_status_for_display = ai_status
        llm_error_for_display = ai_error_raw
        if fallback_used and ai_status == 'SUCCESS':
            llm_status_for_display = 'DEGRADED'
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM returned empty summary/markdown; switched to rule fallback.'
        if 'LLM_OFF_TOPIC' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM answer judged off-topic; switched to rule fallback.'
        hard_fail = False
        if 'LLM_NOT_SUCCESS' in fallback_reasons:
            hard_fail = True
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons:
            hard_fail = True
        if 'LLM_OFF_TOPIC' in fallback_reasons:
            hard_fail = True

        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['table_scope'] = {
            'selected_table_count': len(related_table_names or []),
            'selected_table_names': list(related_table_names or []),
            'dataset_table_count': len(dataset.get('tables') or []),
            'dataset_field_count': len(dataset.get('fields') or []),
        }
        built_structured['llm'] = {
            'status': llm_status_for_display or 'SKIPPED',
            'model_name': final_model,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'error': llm_error_for_display,
            'response_format': self._safe_str((ai_result or {}).get('response_format')) or self._ai_response_format,
            'payload_stats': (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {},
            'reasoning_markdown': self._safe_str((ai_result or {}).get('reasoning_markdown')),
        }
        built_structured['query_focus_applied'] = {
            'used_fallback': fallback_used,
            'fallback_reason': ','.join(fallback_reasons) if fallback_used else '',
        }
        built['structured'] = built_structured
        if hard_fail:
            ended_at = beijing_now()
            task.status = 'FAILED'
            task.error_message = llm_error_for_display or 'LLM output invalid.'
            task.ended_at = ended_at
            task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
            task.skill_run_id = run.run_id
            run.status = 'FAILED'
            run.error_message = llm_error_for_display or 'LLM output invalid.'
            run.ended_at = ended_at
            run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())
            self._finish_skill_run_step(
                s4,
                status='FAILED',
                output_payload={'llm_status': llm_status_for_display},
                row_count=len(class_rows),
                error_message=llm_error_for_display or 'LLM output invalid.',
            )
            return {
                'result_id': '',
                'summary': '',
                'markdown': '',
                'tokens_input': tokens_input,
                'tokens_output': tokens_output,
            }

        result = AiAskResult(
            result_id=self._generate_id('AQR'),
            session_id=task.session_id,
            task_id=task.task_id,
            source_id=source_id or None,
            result_type='asset',
            skill_code=self._safe_str(run.skill_code),
            skill_version=int(run.skill_version or 1),
            result_view_type='mixed',
            title=f'AI_ASK_RESULT_asset_{datetime.now().strftime("%H%M%S")}',
            summary_text=final_summary,
            detail_markdown=final_markdown,
            structured_json=self._json_dumps(built['structured'], ensure_ascii=False),
            status='SUCCESS',
            model_name=final_model,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            generated_at=beijing_now(),
        )
        db.session.add(result)
        db.session.flush()

        for item in class_rows[:100]:
            db.session.add(
                AiAskResultEvidence(
                    result_id=result.result_id,
                    evidence_type='asset_class',
                    evidence_key=self._safe_str(item.get('class_name')),
                    evidence_value=self._safe_str(item.get('reason')),
                    score=float(item.get('table_count') or 0),
                    extra_json=self._json_dumps(item, ensure_ascii=False),
                )
            )

        graph_payload = built.get('graph') if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
        db.session.add(
            AiAskGraphSnapshot(
                snapshot_id=self._generate_id('AQG'),
                session_id=task.session_id,
                task_id=task.task_id,
                result_id=result.result_id,
                graph_type='table_relation',
                graph_json=self._json_dumps(graph_payload, ensure_ascii=False),
                node_count=len(graph_payload.get('nodes') or []),
                edge_count=len(graph_payload.get('edges') or []),
            )
        )

        assistant_message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=task.session_id,
            role='ASSISTANT',
            content_text=final_summary,
            content_json=self._json_dumps(
                {
                    'summary': final_summary,
                    'result_id': result.result_id,
                    'analysis_type': 'asset',
                    'model_name': final_model,
                    'llm_status': self._safe_str((ai_result or {}).get('status')),
                    'llm_error': self._safe_str((ai_result or {}).get('error')),
                    'skill_code': self._safe_str(run.skill_code),
                    'skill_run_id': self._safe_str(run.run_id),
                },
                ensure_ascii=False,
            ),
            attachments_json=self._json_dumps([], ensure_ascii=False),
            status='SENT',
            creator='assistant',
        )
        db.session.add(assistant_message)

        task.status = 'SUCCESS'
        task.output_result_id = result.result_id
        task.error_message = None
        ended_at = beijing_now()
        task.ended_at = ended_at
        task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
        task.skill_run_id = run.run_id

        run.status = 'SUCCESS'
        run.output_payload_json = self._json_dumps(
            {
                'result_id': result.result_id,
                'summary': final_summary,
                'metrics': built.get('metrics') if isinstance(built.get('metrics'), dict) else {},
            },
            ensure_ascii=False,
        )
        run.tokens_input = tokens_input
        run.tokens_output = tokens_output
        run.ended_at = ended_at
        run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())

        self._finish_skill_run_step(
            s4,
            status=self._step_status_from_llm_status(llm_status_for_display),
            output_payload={'result_id': result.result_id, 'llm_status': llm_status_for_display},
            row_count=len(class_rows),
        )

        return {
            'result_id': result.result_id,
            'summary': final_summary,
            'markdown': final_markdown,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
        }

    def _run_lineage_skill_pipeline(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages):
        step_cfg_scope = self._get_skill_step_runtime_config('lineage', 'table_scope_infer', default={'max_selected_tables': 160})
        step_cfg_focus = self._get_skill_step_runtime_config('lineage', 'lineage_focus_bind', default={'max_focus_tables': 50})
        step_cfg_rank = self._get_skill_step_runtime_config('lineage', 'lineage_path_rank', default={'max_ranked_paths': 100})
        max_selected_tables = max(10, min(self._safe_int(step_cfg_scope.get('max_selected_tables'), 160), 5000))
        max_focus_tables = max(5, min(self._safe_int(step_cfg_focus.get('max_focus_tables'), 50), 500))

        s1 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='table_scope_infer',
            step_name='血缘场景表范围识别',
            step_type='RULE',
            step_order=10,
            status='RUNNING',
            input_payload={'ask_text': ask_text, 'source_id': source_id},
        )
        related_table_names = self._infer_related_table_names(source_id, ask_text)[:max_selected_tables]
        self._finish_skill_run_step(
            s1,
            status='SUCCESS',
            output_payload={'selected_table_names': related_table_names, 'selected_table_count': len(related_table_names)},
            row_count=len(related_table_names),
        )

        s1b = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='lineage_focus_bind',
            step_name='血缘焦点绑定',
            step_type='RULE',
            step_order=15,
            status='RUNNING',
            input_payload={'selected_table_count': len(related_table_names), 'max_focus_tables': max_focus_tables},
        )

        step_cfg_paths = self._get_skill_step_runtime_config(
            'lineage',
            'lineage_path_infer',
            default={'max_paths': 500, 'max_hops': 3},
        )
        max_paths = max(20, min(self._safe_int(step_cfg_paths.get('max_paths'), 500), 5000))
        max_hops = max(1, min(self._safe_int(step_cfg_paths.get('max_hops'), 3), 3))

        s2 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='lineage_path_infer',
            step_name='血缘路径推理',
            step_type='RULE',
            step_order=20,
            status='RUNNING',
            input_payload={
                'selected_table_count': len(related_table_names),
                'max_paths': max_paths,
                'max_hops': max_hops,
            },
        )
        dataset = self._build_context_dataset(source_id, analysis_type='lineage', related_table_names=related_table_names)
        graph_payload = self._build_relation_graph(dataset.get('tables') or [], dataset.get('fields') or [])
        nodes = graph_payload.get('nodes') if isinstance(graph_payload.get('nodes'), list) else []
        edges = graph_payload.get('edges') if isinstance(graph_payload.get('edges'), list) else []
        id_to_label = {
            self._safe_str(item.get('id')): self._safe_str(item.get('label'))
            for item in nodes
            if self._safe_str(item.get('id'))
        }
        table_name_to_id = {
            self._safe_str(item.get('table_name')).lower(): self._safe_str(item.get('table_id'))
            for item in (dataset.get('tables') or [])
            if self._safe_str(item.get('table_name')) and self._safe_str(item.get('table_id'))
        }

        focused_view = self._build_query_focused_view(ask_text, dataset, {})
        focused_tables = focused_view.get('top_tables') if isinstance(focused_view, dict) else []
        focus_table_names = []
        for item in (focused_tables or []):
            if not isinstance(item, dict):
                continue
            name = self._safe_str(item.get('table_name'))
            if name:
                focus_table_names.append(name)

        start_node_ids = []
        start_seen = set()
        for name in focus_table_names:
            tid = table_name_to_id.get(self._safe_str(name).lower())
            if not tid:
                continue
            if tid in start_seen:
                continue
            start_seen.add(tid)
            start_node_ids.append(tid)
        if not start_node_ids:
            for item in nodes[:50]:
                node_id = self._safe_str(item.get('id'))
                if not node_id:
                    continue
                if node_id in start_seen:
                    continue
                start_seen.add(node_id)
                start_node_ids.append(node_id)

        focus_table_names = focus_table_names[:max_focus_tables]
        self._finish_skill_run_step(
            s1b,
            status='SUCCESS',
            output_payload={'focus_table_count': len(focus_table_names)},
            row_count=len(focus_table_names),
        )

        adjacency = {}
        for e in edges:
            src = self._safe_str(e.get('source'))
            dst = self._safe_str(e.get('target'))
            if not src or not dst or src == dst:
                continue
            adjacency.setdefault(src, []).append(
                {
                    'source': src,
                    'target': dst,
                    'label': self._safe_str(e.get('label')),
                    'type': self._safe_str(e.get('type')),
                    'score': float(e.get('score') or 0.0),
                }
            )

        lineage_paths = []
        path_keys = set()

        def append_path(edge_chain):
            if not edge_chain:
                return False
            node_chain = [self._safe_str(edge_chain[0].get('source'))]
            for edge in edge_chain:
                node_chain.append(self._safe_str(edge.get('target')))
            if any(not x for x in node_chain):
                return False
            if len(set(node_chain)) != len(node_chain):
                return False
            key = tuple(node_chain)
            if key in path_keys:
                return False
            path_keys.add(key)

            hop_count = len(edge_chain)
            path_edges = []
            edge_types = []
            total_score = 0.0
            for edge in edge_chain:
                edge_types.append(self._safe_str(edge.get('type')))
                total_score += float(edge.get('score') or 0.0)
                src_id = self._safe_str(edge.get('source'))
                dst_id = self._safe_str(edge.get('target'))
                path_edges.append(
                    {
                        'source_table_id': src_id,
                        'source_table': id_to_label.get(src_id, src_id),
                        'target_table_id': dst_id,
                        'target_table': id_to_label.get(dst_id, dst_id),
                        'field_hint': self._safe_str(edge.get('label')),
                        'edge_type': self._safe_str(edge.get('type')),
                        'score': float(edge.get('score') or 0.0),
                    }
                )

            start_id = node_chain[0]
            end_id = node_chain[-1]
            lineage_paths.append(
                {
                    'path_id': f'PATH_{len(lineage_paths) + 1:04d}',
                    'hop_count': hop_count,
                    'start_table_id': start_id,
                    'start_table': id_to_label.get(start_id, start_id),
                    'end_table_id': end_id,
                    'end_table': id_to_label.get(end_id, end_id),
                    'edge_types': edge_types,
                    'avg_score': round(total_score / max(1, hop_count), 4),
                    'path_edges': path_edges,
                }
            )
            return len(lineage_paths) >= max_paths

        stop = False
        for start_id in start_node_ids:
            first_edges = adjacency.get(start_id, [])[:120]
            for e1 in first_edges:
                if append_path([e1]):
                    stop = True
                    break
                if max_hops >= 2:
                    second_edges = adjacency.get(self._safe_str(e1.get('target')), [])[:80]
                    for e2 in second_edges:
                        if append_path([e1, e2]):
                            stop = True
                            break
                        if max_hops >= 3:
                            third_edges = adjacency.get(self._safe_str(e2.get('target')), [])[:50]
                            for e3 in third_edges:
                                if append_path([e1, e2, e3]):
                                    stop = True
                                    break
                            if stop:
                                break
                    if stop:
                        break
            if stop:
                break

        self._finish_skill_run_step(
            s2,
            status='SUCCESS',
            output_payload={
                'start_node_count': len(start_node_ids),
                'lineage_path_count': len(lineage_paths),
            },
            row_count=len(lineage_paths),
        )

        s2b = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='lineage_path_rank',
            step_name='血缘路径排序',
            step_type='RULE',
            step_order=25,
            status='RUNNING',
            input_payload={'lineage_path_count': len(lineage_paths), 'max_ranked_paths': max(self._safe_int(step_cfg_rank.get('max_ranked_paths'), 100), 10)},
        )
        ranked_paths = sorted(
            lineage_paths,
            key=lambda x: (
                float(x.get('avg_score') or 0.0),
                int(x.get('hop_count') or 0),
            ),
            reverse=True,
        )[:max(10, min(self._safe_int(step_cfg_rank.get('max_ranked_paths'), 100), 1000))]
        self._finish_skill_run_step(
            s2b,
            status='SUCCESS',
            output_payload={'ranked_path_count': len(ranked_paths)},
            row_count=len(ranked_paths),
        )

        s3 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='result_render',
            step_name='血缘结果渲染与落库',
            step_type='RENDER',
            step_order=30,
            status='RUNNING',
            input_payload={'lineage_path_count': len(lineage_paths)},
        )
        attachment_context = self._build_attachment_context(attachments)
        built = self._build_structured_result('lineage', ask_text, dataset, attachment_context)
        built['graph'] = graph_payload
        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['lineage_skill'] = {
            'focus_table_names': focus_table_names[:50],
            'max_hops': max_hops,
            'lineage_path_count': len(lineage_paths),
            'lineage_paths': lineage_paths[:max_paths],
            'ranked_paths': ranked_paths[:max_paths],
            'summary': {
                'focus_table_count': len(focus_table_names),
                'lineage_path_count': len(lineage_paths),
                'ranked_path_count': len(ranked_paths),
            },
        }
        built_structured['lineage_paths'] = lineage_paths[:max_paths]
        built['structured'] = built_structured

        ai_result = None
        try:
            ai_result = self._ask_llm_summary(
                analysis_type='lineage',
                ask_text=ask_text,
                dataset=dataset,
                structured=built_structured,
                context_messages=context_messages,
                task=task,
                run=run,
                attachment_context=attachment_context,
            )
        except Exception as ai_exc:
            ai_result = {
                'status': 'FAILED',
                'summary': '',
                'markdown': '',
                'model_name': 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': self._safe_str(ai_exc)[:500],
                'response_format': 'markdown',
                'payload_stats': {},
            }

        focused_fallback = self._build_focus_fallback_answer(
            ask_text,
            built,
            {
                'skill_code': self._safe_str(getattr(run, 'skill_code', '')),
                'analysis_type': 'lineage',
                'run_id': self._safe_str(getattr(run, 'run_id', '')),
            },
        )
        fallback_summary = self._safe_str((focused_fallback or {}).get('summary'))
        fallback_markdown = self._safe_str((focused_fallback or {}).get('markdown'))
        ai_status = self._safe_str((ai_result or {}).get('status')).upper() or 'SKIPPED'
        ai_summary_raw = self._safe_str((ai_result or {}).get('summary'))
        ai_markdown_raw = self._safe_str((ai_result or {}).get('markdown'))
        ai_error_raw = self._safe_str((ai_result or {}).get('error'))
        final_summary = ai_summary_raw or fallback_summary or self._safe_str(built.get('summary'))
        final_markdown = ai_markdown_raw or fallback_markdown or self._safe_str(built.get('markdown'))
        final_model = self._safe_str((ai_result or {}).get('model_name')) or 'rule+stats-engine'
        tokens_input = int((ai_result or {}).get('tokens_input') or 0)
        tokens_output = int((ai_result or {}).get('tokens_output') or 0)
        fallback_reasons = []
        if ai_status != 'SUCCESS':
            fallback_reasons.append('LLM_NOT_SUCCESS')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        if ai_status == 'SUCCESS' and ((not ai_summary_raw and bool(fallback_summary)) or (not ai_markdown_raw and bool(fallback_markdown))):
            fallback_reasons.append('LLM_EMPTY_OUTPUT')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        focused_view = (built.get('structured') or {}).get('query_focused')
        if self._is_off_topic_answer(ask_text, final_summary + '\n' + final_markdown, focused_view):
            fallback_reasons.append('LLM_OFF_TOPIC')
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
            final_model = 'rule+stats-engine'
        fallback_used = bool(fallback_reasons and (fallback_summary or fallback_markdown))
        llm_status_for_display = ai_status
        llm_error_for_display = ai_error_raw
        if fallback_used and ai_status == 'SUCCESS':
            llm_status_for_display = 'DEGRADED'
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM returned empty summary/markdown; switched to rule fallback.'
        if 'LLM_OFF_TOPIC' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM answer judged off-topic; switched to rule fallback.'
        hard_fail = False
        if 'LLM_NOT_SUCCESS' in fallback_reasons:
            hard_fail = True
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons:
            hard_fail = True
        if 'LLM_OFF_TOPIC' in fallback_reasons:
            hard_fail = True

        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['table_scope'] = {
            'selected_table_count': len(related_table_names or []),
            'selected_table_names': list(related_table_names or []),
            'dataset_table_count': len(dataset.get('tables') or []),
            'dataset_field_count': len(dataset.get('fields') or []),
        }
        built_structured['llm'] = {
            'status': llm_status_for_display or 'SKIPPED',
            'model_name': final_model,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'error': llm_error_for_display,
            'response_format': self._safe_str((ai_result or {}).get('response_format')) or self._ai_response_format,
            'payload_stats': (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {},
            'reasoning_markdown': self._safe_str((ai_result or {}).get('reasoning_markdown')),
        }
        built_structured['query_focus_applied'] = {
            'used_fallback': fallback_used,
            'fallback_reason': ','.join(fallback_reasons) if fallback_used else '',
        }
        built['structured'] = built_structured
        if hard_fail:
            ended_at = beijing_now()
            task.status = 'FAILED'
            task.error_message = llm_error_for_display or 'LLM output invalid.'
            task.ended_at = ended_at
            task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
            task.skill_run_id = run.run_id
            run.status = 'FAILED'
            run.error_message = llm_error_for_display or 'LLM output invalid.'
            run.ended_at = ended_at
            run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())
            self._finish_skill_run_step(
                s3,
                status='FAILED',
                output_payload={'llm_status': llm_status_for_display},
                row_count=len(lineage_paths),
                error_message=llm_error_for_display or 'LLM output invalid.',
            )
            return {
                'result_id': '',
                'summary': '',
                'markdown': '',
                'tokens_input': tokens_input,
                'tokens_output': tokens_output,
            }

        result = AiAskResult(
            result_id=self._generate_id('AQR'),
            session_id=task.session_id,
            task_id=task.task_id,
            source_id=source_id or None,
            result_type='lineage',
            skill_code=self._safe_str(run.skill_code),
            skill_version=int(run.skill_version or 1),
            result_view_type='mixed',
            title=f'AI_ASK_RESULT_lineage_{datetime.now().strftime("%H%M%S")}',
            summary_text=final_summary,
            detail_markdown=final_markdown,
            structured_json=self._json_dumps(built['structured'], ensure_ascii=False),
            status='SUCCESS',
            model_name=final_model,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            generated_at=beijing_now(),
        )
        db.session.add(result)
        db.session.flush()

        for item in lineage_paths[:300]:
            db.session.add(
                AiAskResultEvidence(
                    result_id=result.result_id,
                    evidence_type='lineage_path',
                    evidence_key=f"{self._safe_str(item.get('start_table'))}->{self._safe_str(item.get('end_table'))}",
                    evidence_value=self._json_dumps(
                        {
                            'hop_count': int(item.get('hop_count') or 0),
                            'avg_score': float(item.get('avg_score') or 0.0),
                        },
                        ensure_ascii=False,
                    ),
                    score=float(item.get('avg_score') or 0.0),
                    extra_json=self._json_dumps(item, ensure_ascii=False),
                )
            )

        graph_payload_final = built.get('graph') if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
        db.session.add(
            AiAskGraphSnapshot(
                snapshot_id=self._generate_id('AQG'),
                session_id=task.session_id,
                task_id=task.task_id,
                result_id=result.result_id,
                graph_type='table_relation',
                graph_json=self._json_dumps(graph_payload_final, ensure_ascii=False),
                node_count=len(graph_payload_final.get('nodes') or []),
                edge_count=len(graph_payload_final.get('edges') or []),
            )
        )

        assistant_message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=task.session_id,
            role='ASSISTANT',
            content_text=final_summary,
            content_json=self._json_dumps(
                {
                    'summary': final_summary,
                    'result_id': result.result_id,
                    'analysis_type': 'lineage',
                    'model_name': final_model,
                    'llm_status': self._safe_str((ai_result or {}).get('status')),
                    'llm_error': self._safe_str((ai_result or {}).get('error')),
                    'skill_code': self._safe_str(run.skill_code),
                    'skill_run_id': self._safe_str(run.run_id),
                },
                ensure_ascii=False,
            ),
            attachments_json=self._json_dumps([], ensure_ascii=False),
            status='SENT',
            creator='assistant',
        )
        db.session.add(assistant_message)

        task.status = 'SUCCESS'
        task.output_result_id = result.result_id
        task.error_message = None
        ended_at = beijing_now()
        task.ended_at = ended_at
        task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
        task.skill_run_id = run.run_id

        run.status = 'SUCCESS'
        run.output_payload_json = self._json_dumps(
            {
                'result_id': result.result_id,
                'summary': final_summary,
                'metrics': built.get('metrics') if isinstance(built.get('metrics'), dict) else {},
            },
            ensure_ascii=False,
        )
        run.tokens_input = tokens_input
        run.tokens_output = tokens_output
        run.ended_at = ended_at
        run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())

        self._finish_skill_run_step(
            s3,
            status=self._step_status_from_llm_status(llm_status_for_display),
            output_payload={'result_id': result.result_id, 'llm_status': llm_status_for_display},
            row_count=len(lineage_paths),
        )

        return {
            'result_id': result.result_id,
            'summary': final_summary,
            'markdown': final_markdown,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
        }

    def _run_synonym_skill_pipeline(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages):
        step_cfg_scope = self._get_skill_step_runtime_config('synonym', 'table_scope_infer', default={'max_selected_tables': 200})
        step_cfg_rank = self._get_skill_step_runtime_config('synonym', 'synonym_cluster_rank', default={'max_ranked_clusters': 100})
        max_selected_tables = max(10, min(self._safe_int(step_cfg_scope.get('max_selected_tables'), 200), 5000))

        s1 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='table_scope_infer',
            step_name='同义场景表范围识别',
            step_type='RULE',
            step_order=10,
            status='RUNNING',
            input_payload={'ask_text': ask_text, 'source_id': source_id},
        )
        related_table_names = self._infer_related_table_names(source_id, ask_text)[:max_selected_tables]
        self._finish_skill_run_step(
            s1,
            status='SUCCESS',
            output_payload={'selected_table_names': related_table_names, 'selected_table_count': len(related_table_names)},
            row_count=len(related_table_names),
        )

        step_cfg_cluster = self._get_skill_step_runtime_config(
            'synonym',
            'synonym_cluster_build',
            default={'max_clusters': 300},
        )
        max_clusters = max(10, min(self._safe_int(step_cfg_cluster.get('max_clusters'), 300), 5000))

        s2 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='synonym_cluster_build',
            step_name='同义字段聚类',
            step_type='RULE',
            step_order=20,
            status='RUNNING',
            input_payload={'selected_table_count': len(related_table_names), 'max_clusters': max_clusters},
        )
        dataset = self._build_context_dataset(source_id, analysis_type='synonym', related_table_names=related_table_names)
        cluster_rows = self._build_synonym_clusters(dataset.get('fields') or [], dataset.get('tables') or [])
        if len(cluster_rows) > max_clusters:
            cluster_rows = cluster_rows[:max_clusters]
        self._finish_skill_run_step(
            s2,
            status='SUCCESS',
            output_payload={'synonym_cluster_count': len(cluster_rows)},
            row_count=len(cluster_rows),
        )

        s2b = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='synonym_cluster_rank',
            step_name='同义字段排序',
            step_type='RULE',
            step_order=25,
            status='RUNNING',
            input_payload={'synonym_cluster_count': len(cluster_rows), 'max_ranked_clusters': max(10, min(self._safe_int(step_cfg_rank.get('max_ranked_clusters'), 100), 1000))},
        )
        ranked_clusters = sorted(
            cluster_rows,
            key=lambda x: (
                int(x.get('field_count') or 0),
                int(x.get('table_count') or 0),
            ),
            reverse=True,
        )[:max(10, min(self._safe_int(step_cfg_rank.get('max_ranked_clusters'), 100), 1000))]
        self._finish_skill_run_step(
            s2b,
            status='SUCCESS',
            output_payload={'ranked_cluster_count': len(ranked_clusters)},
            row_count=len(ranked_clusters),
        )

        s3 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='result_render',
            step_name='同义结果渲染与落库',
            step_type='RENDER',
            step_order=30,
            status='RUNNING',
            input_payload={'synonym_cluster_count': len(cluster_rows)},
        )
        attachment_context = self._build_attachment_context(attachments)
        built = self._build_structured_result('synonym', ask_text, dataset, attachment_context)
        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['synonym_clusters'] = ranked_clusters
        built_structured['synonym_skill'] = {
            'max_clusters': max_clusters,
            'cluster_count': len(cluster_rows),
            'ranked_cluster_count': len(ranked_clusters),
        }
        built['structured'] = built_structured

        ai_result = None
        try:
            ai_result = self._ask_llm_summary(
                analysis_type='synonym',
                ask_text=ask_text,
                dataset=dataset,
                structured=built_structured,
                context_messages=context_messages,
                task=task,
                run=run,
                attachment_context=attachment_context,
            )
        except Exception as ai_exc:
            ai_result = {
                'status': 'FAILED',
                'summary': '',
                'markdown': '',
                'model_name': 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': self._safe_str(ai_exc)[:500],
                'response_format': 'markdown',
                'payload_stats': {},
            }

        focused_fallback = self._build_focus_fallback_answer(
            ask_text,
            built,
            {
                'skill_code': self._safe_str(getattr(run, 'skill_code', '')),
                'analysis_type': 'synonym',
                'run_id': self._safe_str(getattr(run, 'run_id', '')),
            },
        )
        fallback_summary = self._safe_str((focused_fallback or {}).get('summary'))
        fallback_markdown = self._safe_str((focused_fallback or {}).get('markdown'))
        ai_status = self._safe_str((ai_result or {}).get('status')).upper() or 'SKIPPED'
        ai_summary_raw = self._safe_str((ai_result or {}).get('summary'))
        ai_markdown_raw = self._safe_str((ai_result or {}).get('markdown'))
        ai_error_raw = self._safe_str((ai_result or {}).get('error'))
        final_summary = ai_summary_raw or fallback_summary or self._safe_str(built.get('summary'))
        final_markdown = ai_markdown_raw or fallback_markdown or self._safe_str(built.get('markdown'))
        final_model = self._safe_str((ai_result or {}).get('model_name')) or 'rule+stats-engine'
        tokens_input = int((ai_result or {}).get('tokens_input') or 0)
        tokens_output = int((ai_result or {}).get('tokens_output') or 0)
        fallback_reasons = []
        if ai_status != 'SUCCESS':
            fallback_reasons.append('LLM_NOT_SUCCESS')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        if ai_status == 'SUCCESS' and ((not ai_summary_raw and bool(fallback_summary)) or (not ai_markdown_raw and bool(fallback_markdown))):
            fallback_reasons.append('LLM_EMPTY_OUTPUT')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        focused_view = (built.get('structured') or {}).get('query_focused')
        if self._is_off_topic_answer(ask_text, final_summary + '\n' + final_markdown, focused_view):
            fallback_reasons.append('LLM_OFF_TOPIC')
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
            final_model = 'rule+stats-engine'
        fallback_used = bool(fallback_reasons and (fallback_summary or fallback_markdown))
        llm_status_for_display = ai_status
        llm_error_for_display = ai_error_raw
        if fallback_used and ai_status == 'SUCCESS':
            llm_status_for_display = 'DEGRADED'
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM returned empty summary/markdown; switched to rule fallback.'
        if 'LLM_OFF_TOPIC' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM answer judged off-topic; switched to rule fallback.'
        hard_fail = False
        if 'LLM_NOT_SUCCESS' in fallback_reasons:
            hard_fail = True
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons:
            hard_fail = True
        if 'LLM_OFF_TOPIC' in fallback_reasons:
            hard_fail = True

        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['table_scope'] = {
            'selected_table_count': len(related_table_names or []),
            'selected_table_names': list(related_table_names or []),
            'dataset_table_count': len(dataset.get('tables') or []),
            'dataset_field_count': len(dataset.get('fields') or []),
        }
        built_structured['llm'] = {
            'status': llm_status_for_display or 'SKIPPED',
            'model_name': final_model,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'error': llm_error_for_display,
            'response_format': self._safe_str((ai_result or {}).get('response_format')) or self._ai_response_format,
            'payload_stats': (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {},
            'reasoning_markdown': self._safe_str((ai_result or {}).get('reasoning_markdown')),
        }
        built_structured['query_focus_applied'] = {
            'used_fallback': fallback_used,
            'fallback_reason': ','.join(fallback_reasons) if fallback_used else '',
        }
        built['structured'] = built_structured
        if hard_fail:
            ended_at = beijing_now()
            task.status = 'FAILED'
            task.error_message = llm_error_for_display or 'LLM output invalid.'
            task.ended_at = ended_at
            task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
            task.skill_run_id = run.run_id
            run.status = 'FAILED'
            run.error_message = llm_error_for_display or 'LLM output invalid.'
            run.ended_at = ended_at
            run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())
            self._finish_skill_run_step(
                s3,
                status='FAILED',
                output_payload={'llm_status': llm_status_for_display},
                row_count=len(cluster_rows),
                error_message=llm_error_for_display or 'LLM output invalid.',
            )
            return {
                'result_id': '',
                'summary': '',
                'markdown': '',
                'tokens_input': tokens_input,
                'tokens_output': tokens_output,
            }

        result = AiAskResult(
            result_id=self._generate_id('AQR'),
            session_id=task.session_id,
            task_id=task.task_id,
            source_id=source_id or None,
            result_type='synonym',
            skill_code=self._safe_str(run.skill_code),
            skill_version=int(run.skill_version or 1),
            result_view_type='mixed',
            title=f'AI_ASK_RESULT_synonym_{datetime.now().strftime("%H%M%S")}',
            summary_text=final_summary,
            detail_markdown=final_markdown,
            structured_json=self._json_dumps(built['structured'], ensure_ascii=False),
            status='SUCCESS',
            model_name=final_model,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            generated_at=beijing_now(),
        )
        db.session.add(result)
        db.session.flush()

        for cluster in cluster_rows[:300]:
            db.session.add(
                AiAskResultEvidence(
                    result_id=result.result_id,
                    evidence_type='synonym_cluster',
                    evidence_key=self._safe_str(cluster.get('display_name') or cluster.get('cluster_key')),
                    evidence_value=self._json_dumps(
                        {
                            'table_count': int(cluster.get('table_count') or 0),
                            'field_count': int(cluster.get('field_count') or 0),
                        },
                        ensure_ascii=False,
                    ),
                    score=float(cluster.get('table_count') or 0),
                    extra_json=self._json_dumps(cluster, ensure_ascii=False),
                )
            )

        graph_payload = built.get('graph') if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
        db.session.add(
            AiAskGraphSnapshot(
                snapshot_id=self._generate_id('AQG'),
                session_id=task.session_id,
                task_id=task.task_id,
                result_id=result.result_id,
                graph_type='table_relation',
                graph_json=self._json_dumps(graph_payload, ensure_ascii=False),
                node_count=len(graph_payload.get('nodes') or []),
                edge_count=len(graph_payload.get('edges') or []),
            )
        )

        assistant_message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=task.session_id,
            role='ASSISTANT',
            content_text=final_summary,
            content_json=self._json_dumps(
                {
                    'summary': final_summary,
                    'result_id': result.result_id,
                    'analysis_type': 'synonym',
                    'model_name': final_model,
                    'llm_status': self._safe_str((ai_result or {}).get('status')),
                    'llm_error': self._safe_str((ai_result or {}).get('error')),
                    'skill_code': self._safe_str(run.skill_code),
                    'skill_run_id': self._safe_str(run.run_id),
                },
                ensure_ascii=False,
            ),
            attachments_json=self._json_dumps([], ensure_ascii=False),
            status='SENT',
            creator='assistant',
        )
        db.session.add(assistant_message)

        task.status = 'SUCCESS'
        task.output_result_id = result.result_id
        task.error_message = None
        ended_at = beijing_now()
        task.ended_at = ended_at
        task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
        task.skill_run_id = run.run_id

        run.status = 'SUCCESS'
        run.output_payload_json = self._json_dumps(
            {
                'result_id': result.result_id,
                'summary': final_summary,
                'metrics': built.get('metrics') if isinstance(built.get('metrics'), dict) else {},
            },
            ensure_ascii=False,
        )
        run.tokens_input = tokens_input
        run.tokens_output = tokens_output
        run.ended_at = ended_at
        run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())

        self._finish_skill_run_step(
            s3,
            status=self._step_status_from_llm_status(llm_status_for_display),
            output_payload={'result_id': result.result_id, 'llm_status': llm_status_for_display},
            row_count=len(cluster_rows),
        )

        return {
            'result_id': result.result_id,
            'summary': final_summary,
            'markdown': final_markdown,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
        }

    def _run_general_skill_pipeline(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages):
        step_cfg_scope = self._get_skill_step_runtime_config('general', 'table_scope_infer', default={'max_selected_tables': 180})
        step_cfg_rank = self._get_skill_step_runtime_config('general', 'general_highlight_rank', default={'max_ranked_highlights': 20})
        max_selected_tables = max(10, min(self._safe_int(step_cfg_scope.get('max_selected_tables'), 180), 5000))
        max_ranked_highlights = max(5, min(self._safe_int(step_cfg_rank.get('max_ranked_highlights'), 20), 200))

        s1 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='table_scope_infer',
            step_name='综合场景表范围识别',
            step_type='RULE',
            step_order=10,
            status='RUNNING',
            input_payload={'ask_text': ask_text, 'source_id': source_id},
        )
        related_table_names = self._infer_related_table_names(source_id, ask_text)[:max_selected_tables]
        self._finish_skill_run_step(
            s1,
            status='SUCCESS',
            output_payload={'selected_table_names': related_table_names, 'selected_table_count': len(related_table_names)},
            row_count=len(related_table_names),
        )

        step_cfg_summary = self._get_skill_step_runtime_config(
            'general',
            'mixed_summarize',
            default={'max_highlights': 30},
        )
        max_highlights = max(5, min(self._safe_int(step_cfg_summary.get('max_highlights'), 30), 500))

        s2 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='mixed_summarize',
            step_name='综合洞察汇总',
            step_type='RULE',
            step_order=20,
            status='RUNNING',
            input_payload={'selected_table_count': len(related_table_names), 'max_highlights': max_highlights},
        )
        dataset = self._build_context_dataset(source_id, analysis_type='general', related_table_names=related_table_names)
        table_rows = dataset.get('tables') if isinstance(dataset.get('tables'), list) else []
        field_rows = dataset.get('fields') if isinstance(dataset.get('fields'), list) else []
        sensitive_rows = dataset.get('sensitive') if isinstance(dataset.get('sensitive'), list) else []
        code_rows = dataset.get('code_fields') if isinstance(dataset.get('code_fields'), list) else []
        uncertain_rows = self._build_code_match_alerts(code_rows)

        top_tables = sorted(
            table_rows,
            key=lambda x: int(x.get('row_count') or 0),
            reverse=True,
        )
        top_sensitive = sorted(
            sensitive_rows,
            key=lambda x: float(x.get('total_score') or 0),
            reverse=True,
        )
        highlights = []
        highlights.append(
            {
                'type': 'coverage',
                'title': '探查覆盖规模',
                'detail': f"覆盖 {len(table_rows)} 张表、{len(field_rows)} 个字段。",
                'score': float(len(table_rows)),
            }
        )
        if top_tables:
            names = [self._safe_str(x.get('table_name')) for x in top_tables[:8] if self._safe_str(x.get('table_name'))]
            if names:
                highlights.append(
                    {
                        'type': 'table_volume',
                        'title': '高数据量表',
                        'detail': '、'.join(names),
                        'score': float(int(top_tables[0].get('row_count') or 0)),
                    }
                )
        if top_sensitive:
            hit = top_sensitive[0]
            highlights.append(
                {
                    'type': 'sensitive',
                    'title': '敏感字段风险',
                    'detail': f"{self._safe_str(hit.get('table_name'))}.{self._safe_str(hit.get('field_name'))} score={float(hit.get('total_score') or 0):.2f}",
                    'score': float(hit.get('total_score') or 0),
                }
            )
        code_hit_count = len([x for x in code_rows if self._safe_str(x.get('probe_result')).upper() == 'CODE'])
        highlights.append(
            {
                'type': 'code_density',
                'title': '代码字段探查',
                'detail': f'共识别代码字段 {code_hit_count} 条，待语义复核 {len(uncertain_rows)} 条。',
                'score': float(code_hit_count),
            }
        )
        highlights = highlights[:max_highlights]
        s2b = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='general_highlight_rank',
            step_name='综合洞察排序',
            step_type='RULE',
            step_order=25,
            status='RUNNING',
            input_payload={'highlight_count': len(highlights), 'max_ranked_highlights': max_ranked_highlights},
        )
        ranked_highlights = sorted(
            highlights,
            key=lambda x: (
                float(x.get('score') or 0.0),
                self._safe_str(x.get('type')),
            ),
            reverse=True,
        )[:max_ranked_highlights]
        self._finish_skill_run_step(
            s2b,
            status='SUCCESS',
            output_payload={'ranked_highlight_count': len(ranked_highlights)},
            row_count=len(ranked_highlights),
        )
        next_actions = [
            '优先复核高敏感评分字段并确认访问控制。',
            '对高数据量核心表补充业务注释与生命周期标签。',
            '将不确定标准码匹配项纳入人工校验清单。',
        ]
        self._finish_skill_run_step(
            s2,
            status='SUCCESS',
            output_payload={'highlight_count': len(highlights), 'uncertain_count': len(uncertain_rows)},
            row_count=len(highlights),
        )

        s3 = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='result_render',
            step_name='综合结果渲染与落库',
            step_type='RENDER',
            step_order=30,
            status='RUNNING',
            input_payload={'highlight_count': len(highlights)},
        )
        attachment_context = self._build_attachment_context(attachments)
        built = self._build_structured_result('general', ask_text, dataset, attachment_context)
        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['general_skill'] = {
            'highlights': ranked_highlights,
            'next_actions': next_actions,
            'uncertain_standard_matches_count': len(uncertain_rows),
            'summary': {
                'highlight_count': len(highlights),
                'ranked_highlight_count': len(ranked_highlights),
            },
        }
        built['structured'] = built_structured

        ai_result = None
        try:
            ai_result = self._ask_llm_summary(
                analysis_type='general',
                ask_text=ask_text,
                dataset=dataset,
                structured=built_structured,
                context_messages=context_messages,
                task=task,
                run=run,
                attachment_context=attachment_context,
            )
        except Exception as ai_exc:
            ai_result = {
                'status': 'FAILED',
                'summary': '',
                'markdown': '',
                'model_name': 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': self._safe_str(ai_exc)[:500],
                'response_format': 'markdown',
                'payload_stats': {},
            }

        focused_fallback = self._build_focus_fallback_answer(
            ask_text,
            built,
            {
                'skill_code': self._safe_str(getattr(run, 'skill_code', '')),
                'analysis_type': 'general',
                'run_id': self._safe_str(getattr(run, 'run_id', '')),
            },
        )
        fallback_summary = self._safe_str((focused_fallback or {}).get('summary'))
        fallback_markdown = self._safe_str((focused_fallback or {}).get('markdown'))
        ai_status = self._safe_str((ai_result or {}).get('status')).upper() or 'SKIPPED'
        ai_summary_raw = self._safe_str((ai_result or {}).get('summary'))
        ai_markdown_raw = self._safe_str((ai_result or {}).get('markdown'))
        ai_error_raw = self._safe_str((ai_result or {}).get('error'))
        final_summary = ai_summary_raw or fallback_summary or self._safe_str(built.get('summary'))
        final_markdown = ai_markdown_raw or fallback_markdown or self._safe_str(built.get('markdown'))
        final_model = self._safe_str((ai_result or {}).get('model_name')) or 'rule+stats-engine'
        tokens_input = int((ai_result or {}).get('tokens_input') or 0)
        tokens_output = int((ai_result or {}).get('tokens_output') or 0)
        fallback_reasons = []
        if ai_status != 'SUCCESS':
            fallback_reasons.append('LLM_NOT_SUCCESS')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        if ai_status == 'SUCCESS' and ((not ai_summary_raw and bool(fallback_summary)) or (not ai_markdown_raw and bool(fallback_markdown))):
            fallback_reasons.append('LLM_EMPTY_OUTPUT')
            final_model = 'rule+stats-engine'
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
        focused_view = (built.get('structured') or {}).get('query_focused')
        if self._is_off_topic_answer(ask_text, final_summary + '\n' + final_markdown, focused_view):
            fallback_reasons.append('LLM_OFF_TOPIC')
            final_summary = fallback_summary or final_summary
            final_markdown = fallback_markdown or final_markdown
            final_model = 'rule+stats-engine'
        fallback_used = bool(fallback_reasons and (fallback_summary or fallback_markdown))
        llm_status_for_display = ai_status
        llm_error_for_display = ai_error_raw
        if fallback_used and ai_status == 'SUCCESS':
            llm_status_for_display = 'DEGRADED'
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM returned empty summary/markdown; switched to rule fallback.'
        if 'LLM_OFF_TOPIC' in fallback_reasons and not llm_error_for_display:
            llm_error_for_display = 'LLM answer judged off-topic; switched to rule fallback.'
        hard_fail = False
        if 'LLM_NOT_SUCCESS' in fallback_reasons:
            hard_fail = True
        if 'LLM_EMPTY_OUTPUT' in fallback_reasons:
            hard_fail = True
        if 'LLM_OFF_TOPIC' in fallback_reasons:
            hard_fail = True

        built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        built_structured['table_scope'] = {
            'selected_table_count': len(related_table_names or []),
            'selected_table_names': list(related_table_names or []),
            'dataset_table_count': len(dataset.get('tables') or []),
            'dataset_field_count': len(dataset.get('fields') or []),
        }
        built_structured['llm'] = {
            'status': llm_status_for_display or 'SKIPPED',
            'model_name': final_model,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
            'error': llm_error_for_display,
            'response_format': self._safe_str((ai_result or {}).get('response_format')) or self._ai_response_format,
            'payload_stats': (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {},
            'reasoning_markdown': self._safe_str((ai_result or {}).get('reasoning_markdown')),
        }
        built_structured['query_focus_applied'] = {
            'used_fallback': fallback_used,
            'fallback_reason': ','.join(fallback_reasons) if fallback_used else '',
        }
        built['structured'] = built_structured
        if hard_fail:
            ended_at = beijing_now()
            task.status = 'FAILED'
            task.error_message = llm_error_for_display or 'LLM output invalid.'
            task.ended_at = ended_at
            task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
            task.skill_run_id = run.run_id
            run.status = 'FAILED'
            run.error_message = llm_error_for_display or 'LLM output invalid.'
            run.ended_at = ended_at
            run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())
            self._finish_skill_run_step(
                s3,
                status='FAILED',
                output_payload={'llm_status': llm_status_for_display},
                row_count=len(highlights),
                error_message=llm_error_for_display or 'LLM output invalid.',
            )
            return {
                'result_id': '',
                'summary': '',
                'markdown': '',
                'tokens_input': tokens_input,
                'tokens_output': tokens_output,
            }

        result = AiAskResult(
            result_id=self._generate_id('AQR'),
            session_id=task.session_id,
            task_id=task.task_id,
            source_id=source_id or None,
            result_type='general',
            skill_code=self._safe_str(run.skill_code),
            skill_version=int(run.skill_version or 1),
            result_view_type='mixed',
            title=f'AI_ASK_RESULT_general_{datetime.now().strftime("%H%M%S")}',
            summary_text=final_summary,
            detail_markdown=final_markdown,
            structured_json=self._json_dumps(built['structured'], ensure_ascii=False),
            status='SUCCESS',
            model_name=final_model,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            generated_at=beijing_now(),
        )
        db.session.add(result)
        db.session.flush()

        for item in ranked_highlights:
            db.session.add(
                AiAskResultEvidence(
                    result_id=result.result_id,
                    evidence_type='general_highlight',
                    evidence_key=self._safe_str(item.get('title')),
                    evidence_value=self._safe_str(item.get('detail')),
                    score=float(item.get('score') or 0),
                    extra_json=self._json_dumps(item, ensure_ascii=False),
                )
            )

        graph_payload = built.get('graph') if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
        db.session.add(
            AiAskGraphSnapshot(
                snapshot_id=self._generate_id('AQG'),
                session_id=task.session_id,
                task_id=task.task_id,
                result_id=result.result_id,
                graph_type='table_relation',
                graph_json=self._json_dumps(graph_payload, ensure_ascii=False),
                node_count=len(graph_payload.get('nodes') or []),
                edge_count=len(graph_payload.get('edges') or []),
            )
        )

        assistant_message = AiAskMessage(
            message_id=self._generate_id('AQM'),
            session_id=task.session_id,
            role='ASSISTANT',
            content_text=final_summary,
            content_json=self._json_dumps(
                {
                    'summary': final_summary,
                    'result_id': result.result_id,
                    'analysis_type': 'general',
                    'model_name': final_model,
                    'llm_status': self._safe_str((ai_result or {}).get('status')),
                    'llm_error': self._safe_str((ai_result or {}).get('error')),
                    'skill_code': self._safe_str(run.skill_code),
                    'skill_run_id': self._safe_str(run.run_id),
                },
                ensure_ascii=False,
            ),
            attachments_json=self._json_dumps([], ensure_ascii=False),
            status='SENT',
            creator='assistant',
        )
        db.session.add(assistant_message)

        task.status = 'SUCCESS'
        task.output_result_id = result.result_id
        task.error_message = None
        ended_at = beijing_now()
        task.ended_at = ended_at
        task.duration_sec = max(0.0, (ended_at - (task.started_at or ended_at)).total_seconds())
        task.skill_run_id = run.run_id

        run.status = 'SUCCESS'
        run.output_payload_json = self._json_dumps(
            {
                'result_id': result.result_id,
                'summary': final_summary,
                'metrics': built.get('metrics') if isinstance(built.get('metrics'), dict) else {},
            },
            ensure_ascii=False,
        )
        run.tokens_input = tokens_input
        run.tokens_output = tokens_output
        run.ended_at = ended_at
        run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())

        self._finish_skill_run_step(
            s3,
            status=self._step_status_from_llm_status(llm_status_for_display),
            output_payload={'result_id': result.result_id, 'llm_status': llm_status_for_display},
            row_count=len(highlights),
        )

        return {
            'result_id': result.result_id,
            'summary': final_summary,
            'markdown': final_markdown,
            'tokens_input': tokens_input,
            'tokens_output': tokens_output,
        }

    def history_overview(self):
        self.ensure_schema()
        user_id = self._current_user_id()

        sessions = AiAskSession.query.filter_by(creator=user_id).count()
        messages = (
            db.session.query(func.count(AiAskMessage.id))
            .join(AiAskSession, AiAskSession.session_id == AiAskMessage.session_id)
            .filter(AiAskSession.creator == user_id)
            .scalar()
        )
        tasks_total = (
            db.session.query(func.count(AiAskTask.id))
            .join(AiAskSession, AiAskSession.session_id == AiAskTask.session_id)
            .filter(AiAskSession.creator == user_id)
            .scalar()
        )
        tasks_success = (
            db.session.query(func.count(AiAskTask.id))
            .join(AiAskSession, AiAskSession.session_id == AiAskTask.session_id)
            .filter(AiAskSession.creator == user_id)
            .filter(AiAskTask.status == 'SUCCESS')
            .scalar()
        )
        tasks_failed = (
            db.session.query(func.count(AiAskTask.id))
            .join(AiAskSession, AiAskSession.session_id == AiAskTask.session_id)
            .filter(AiAskSession.creator == user_id)
            .filter(AiAskTask.status == 'FAILED')
            .scalar()
        )
        latest_results = (
            db.session.query(AiAskResult)
            .join(AiAskSession, AiAskSession.session_id == AiAskResult.session_id)
            .filter(AiAskSession.creator == user_id)
            .order_by(AiAskResult.generated_at.desc(), AiAskResult.id.desc())
            .limit(10)
            .all()
        )

        return jsonify(
            {
                'code': 200,
                'message': 'success',
                'data': {
                    'sessions': int(sessions or 0),
                    'messages': int(messages or 0),
                    'tasks_total': int(tasks_total or 0),
                    'tasks_success': int(tasks_success or 0),
                    'tasks_failed': int(tasks_failed or 0),
                    'latest_results': [item.to_dict() for item in latest_results],
                },
            }
        )

    def _current_user_result_query(self):
        user_id = self._current_user_id()
        return (
            db.session.query(AiAskResult, AiAskSession)
            .join(AiAskSession, AiAskSession.session_id == AiAskResult.session_id)
            .filter(AiAskSession.creator == user_id)
        )

    def _load_result_graph_payload(self, result_id):
        row = (
            self._current_user_result_query()
            .filter(AiAskResult.result_id == result_id)
            .first()
        )
        if not row:
            return None, None
        result, session = row
        graph_row = (
            AiAskGraphSnapshot.query
            .filter_by(result_id=result.result_id)
            .order_by(AiAskGraphSnapshot.created_at.desc(), AiAskGraphSnapshot.id.desc())
            .first()
        )
        graph_payload = parse_json_field((graph_row.graph_json if graph_row else None), {})
        if not isinstance(graph_payload, dict):
            graph_payload = {}
        if not graph_payload.get('nodes') and isinstance(result.structured_json, str):
            structured = parse_json_field(result.structured_json, {})
            if isinstance(structured, dict):
                graph_payload = structured.get('graph') if isinstance(structured.get('graph'), dict) else graph_payload
        return result, {
            'graph': graph_payload,
            'session': session.to_dict(),
        }

    def graphs_overview(self):
        self.ensure_schema()
        session_id = self._safe_str(request.args.get('session_id'))

        q = self._current_user_result_query()
        if session_id:
            q = q.filter(AiAskResult.session_id == session_id)
        rows = (
            q.order_by(AiAskResult.generated_at.desc(), AiAskResult.id.desc())
            .limit(200)
            .all()
        )

        sessions_map = {}
        results = []
        for result, session in rows:
            sid = self._safe_str(session.session_id)
            if sid and sid not in sessions_map:
                sessions_map[sid] = {
                    'session_id': sid,
                    'session_name': self._safe_str(session.session_name),
                    'source_id': self._safe_str(session.source_id),
                    'last_message_at': session.to_dict().get('last_message_at'),
                }
            results.append(
                {
                    'result_id': self._safe_str(result.result_id),
                    'session_id': self._safe_str(result.session_id),
                    'title': self._safe_str(result.title),
                    'result_type': self._safe_str(result.result_type),
                    'generated_at': result.to_dict().get('generated_at'),
                }
            )

        return jsonify(
            {
                'code': 200,
                'message': 'success',
                'data': {
                    'sessions': list(sessions_map.values()),
                    'results': results,
                },
            }
        )

    def _edge_confidence(self, edge):
        if not isinstance(edge, dict):
            return 0.0
        if edge.get('confidence') is not None:
            try:
                return round(float(edge.get('confidence') or 0.0), 2)
            except Exception:
                pass
        score = float(edge.get('score') or 0)
        edge_type = self._safe_str(edge.get('type')).lower()
        base = 60.0
        if edge_type == 'fk_guess':
            base = 75.0
        elif edge_type == 'fk_overlap':
            base = 78.0
        elif edge_type == 'name_similarity':
            base = 60.0
        confidence = min(100.0, max(0.0, base + score * 20.0))
        return round(confidence, 2)

    def _compute_overlap_edge_score(self, metric):
        m = metric if isinstance(metric, dict) else {}
        fk_in_pk = max(0.0, min(1.0, self._safe_float(m.get('fk_in_pk_ratio'), 0.0)))
        pk_in_fk = max(0.0, min(1.0, self._safe_float(m.get('pk_in_fk_ratio'), 0.0)))
        jaccard = max(0.0, min(1.0, self._safe_float(m.get('jaccard'), 0.0)))
        orphan_ratio = max(0.0, min(1.0, self._safe_float(m.get('orphan_ratio'), 1.0)))
        inter_count = max(0, self._safe_int(m.get('intersection_count'), 0))
        fk_count = max(0, self._safe_int(m.get('fk_distinct_count'), 0))
        pk_count = max(0, self._safe_int(m.get('pk_distinct_count'), 0))
        min_side = max(1, min(fk_count, pk_count))
        density = min(1.0, float(inter_count) / float(min_side))
        coverage_boost = min(0.06, float(inter_count) / 5000.0)

        score = (
            (0.55 * fk_in_pk)
            + (0.22 * jaccard)
            + (0.11 * pk_in_fk)
            + (0.08 * (1.0 - orphan_ratio))
            + (0.04 * density)
            + coverage_boost
        )
        relation_type = self._safe_str(m.get('relation_type')).upper()
        if relation_type == 'FK_SUBSET_OF_PK':
            score += 0.06
        elif relation_type == 'SET_EQUAL':
            score += 0.04
        elif relation_type == 'STRONG_OVERLAP':
            score += 0.03
        return max(0.0, min(1.0, float(score)))

    def _merge_relation_edges_with_overlap(self, edges, overlap_metrics, nodes):
        base_edges = edges if isinstance(edges, list) else []
        metric_rows = overlap_metrics if isinstance(overlap_metrics, list) else []
        node_rows = nodes if isinstance(nodes, list) else []

        node_ids = set()
        node_name_by_id = {}
        for n in node_rows:
            if not isinstance(n, dict):
                continue
            nid = self._safe_str(n.get('id'))
            if not nid:
                continue
            node_ids.add(nid)
            node_name_by_id[nid] = self._safe_str(n.get('label')).lower()

        by_id_pair = {}
        by_name_pair = {}
        scored_metric_rows = []
        for m in metric_rows:
            if not isinstance(m, dict):
                continue
            row = dict(m)
            row['overlap_score'] = round(self._compute_overlap_edge_score(row), 6)
            scored_metric_rows.append(row)

            sid = self._safe_str(row.get('source_table_id'))
            tid = self._safe_str(row.get('target_table_id'))
            if sid and tid:
                key = (sid, tid)
                prev = by_id_pair.get(key)
                if prev is None or float(row.get('overlap_score') or 0.0) > float(prev.get('overlap_score') or 0.0):
                    by_id_pair[key] = row

            sname = self._safe_str(row.get('source_table_name')).lower()
            tname = self._safe_str(row.get('target_table_name')).lower()
            if sname and tname:
                key_name = (sname, tname)
                prev_name = by_name_pair.get(key_name)
                if prev_name is None or float(row.get('overlap_score') or 0.0) > float(prev_name.get('overlap_score') or 0.0):
                    by_name_pair[key_name] = row

        enhanced_edges = []
        covered_pairs = set()
        overlap_applied_count = 0
        for e in base_edges:
            if not isinstance(e, dict):
                continue
            src = self._safe_str(e.get('source'))
            dst = self._safe_str(e.get('target'))
            if not src or not dst:
                continue
            base_score = max(0.0, min(1.0, float(e.get('score') or 0.0)))
            edge_type = self._safe_str(e.get('type')).lower() or 'relation'
            covered_pairs.add((src, dst))

            overlap = by_id_pair.get((src, dst))
            reversed_match = False
            if overlap is None:
                overlap = by_id_pair.get((dst, src))
                reversed_match = overlap is not None
            if overlap is None:
                sname = node_name_by_id.get(src, '')
                tname = node_name_by_id.get(dst, '')
                if sname and tname:
                    overlap = by_name_pair.get((sname, tname))
                    if overlap is None:
                        overlap = by_name_pair.get((tname, sname))
                        reversed_match = overlap is not None

            overlap_score = 0.0
            if overlap is not None:
                overlap_score = float(overlap.get('overlap_score') or 0.0)
                if reversed_match:
                    overlap_score *= 0.92
                overlap_applied_count += 1

            if overlap is not None:
                if edge_type in ('fk_guess', 'fk_overlap'):
                    final_score = (0.40 * base_score) + (0.60 * overlap_score)
                else:
                    final_score = (0.65 * base_score) + (0.35 * overlap_score)
            else:
                final_score = base_score
            final_score = max(0.0, min(1.0, float(final_score)))

            ee = dict(e)
            ee['score_base'] = round(base_score, 6)
            ee['score_overlap'] = round(overlap_score, 6)
            ee['score'] = round(final_score, 6)
            if overlap is not None:
                ee['relation_type'] = self._safe_str(overlap.get('relation_type')) or self._safe_str(ee.get('relation_type'))
                ee['overlap_fk_in_pk_ratio'] = float(overlap.get('fk_in_pk_ratio') or 0.0)
                ee['overlap_pk_in_fk_ratio'] = float(overlap.get('pk_in_fk_ratio') or 0.0)
                ee['overlap_jaccard'] = float(overlap.get('jaccard') or 0.0)
                ee['overlap_orphan_ratio'] = float(overlap.get('orphan_ratio') or 0.0)
                ee['overlap_intersection_count'] = int(overlap.get('intersection_count') or 0)
                ee['evidence_source'] = self._safe_str(overlap.get('evidence_source')) or 'datasource_fields_distinct_values'
                ee['explain'] = (
                    f"base={base_score:.3f}, overlap={overlap_score:.3f}, "
                    f"fk_in_pk={float(overlap.get('fk_in_pk_ratio') or 0.0):.3f}, "
                    f"jaccard={float(overlap.get('jaccard') or 0.0):.3f}, "
                    f"inter={int(overlap.get('intersection_count') or 0)}"
                )
            enhanced_edges.append(ee)

        scored_metric_rows.sort(
            key=lambda x: (
                float(x.get('overlap_score') or 0.0),
                int(x.get('intersection_count') or 0),
                float(x.get('fk_in_pk_ratio') or 0.0),
            ),
            reverse=True,
        )
        overlap_derived_count = 0
        for row in scored_metric_rows:
            src = self._safe_str(row.get('source_table_id'))
            dst = self._safe_str(row.get('target_table_id'))
            if not src or not dst or src == dst:
                continue
            if src not in node_ids or dst not in node_ids:
                continue
            if (src, dst) in covered_pairs:
                continue
            overlap_score = float(row.get('overlap_score') or 0.0)
            if overlap_score <= 0.0:
                continue
            label = self._safe_str(row.get('source_field_name')) or self._safe_str(row.get('target_field_name')) or 'overlap_relation'
            enhanced_edges.append(
                {
                    'source': src,
                    'target': dst,
                    'label': label,
                    'type': 'fk_overlap',
                    'score_base': 0.0,
                    'score_overlap': round(overlap_score, 6),
                    'score': round(overlap_score, 6),
                    'relation_type': self._safe_str(row.get('relation_type')) or 'PARTIAL_OVERLAP',
                    'overlap_fk_in_pk_ratio': float(row.get('fk_in_pk_ratio') or 0.0),
                    'overlap_pk_in_fk_ratio': float(row.get('pk_in_fk_ratio') or 0.0),
                    'overlap_jaccard': float(row.get('jaccard') or 0.0),
                    'overlap_orphan_ratio': float(row.get('orphan_ratio') or 0.0),
                    'overlap_intersection_count': int(row.get('intersection_count') or 0),
                    'evidence_source': self._safe_str(row.get('evidence_source')) or 'datasource_fields_distinct_values',
                    'explain': (
                        f"derived_from_overlap: score={overlap_score:.3f}, "
                        f"fk_in_pk={float(row.get('fk_in_pk_ratio') or 0.0):.3f}, "
                        f"jaccard={float(row.get('jaccard') or 0.0):.3f}, "
                        f"inter={int(row.get('intersection_count') or 0)}"
                    ),
                }
            )
            covered_pairs.add((src, dst))
            overlap_derived_count += 1
            if overlap_derived_count >= 200:
                break

        dedup = {}
        for e in enhanced_edges:
            key = (
                self._safe_str(e.get('source')),
                self._safe_str(e.get('target')),
                self._safe_str(e.get('label')),
                self._safe_str(e.get('type')),
            )
            prev = dedup.get(key)
            if prev is None or float(e.get('score') or 0.0) > float(prev.get('score') or 0.0):
                dedup[key] = e

        final_edges = list(dedup.values())
        final_edges.sort(
            key=lambda x: (
                float(x.get('score') or 0.0),
                float(x.get('overlap_fk_in_pk_ratio') or 0.0),
                float(x.get('overlap_jaccard') or 0.0),
                int(x.get('overlap_intersection_count') or 0),
            ),
            reverse=True,
        )
        return final_edges[:500], {
            'overlap_applied_edge_count': overlap_applied_count,
            'overlap_derived_edge_count': overlap_derived_count,
            'overlap_metric_used_count': len(scored_metric_rows),
        }

    def _normalize_graph(self, graph_payload):
        nodes = graph_payload.get('nodes') if isinstance(graph_payload.get('nodes'), list) else []
        edges = graph_payload.get('edges') if isinstance(graph_payload.get('edges'), list) else []
        norm_nodes = []
        for n in nodes:
            if not isinstance(n, dict):
                continue
            nid = self._safe_str(n.get('id'))
            if not nid:
                continue
            norm_nodes.append(
                {
                    'id': nid,
                    'label': self._safe_str(n.get('label')) or nid,
                    'label_cn': self._safe_str(n.get('label_cn')),
                    'type': self._safe_str(n.get('type')) or 'table',
                }
            )
        norm_edges = []
        for e in edges:
            if not isinstance(e, dict):
                continue
            src = self._safe_str(e.get('source'))
            dst = self._safe_str(e.get('target'))
            if not src or not dst:
                continue
            confidence = self._edge_confidence(e)
            norm_edges.append(
                {
                    'source': src,
                    'target': dst,
                    'label': self._safe_str(e.get('label')),
                    'type': self._safe_str(e.get('type')) or 'relation',
                    'score': float(e.get('score') or 0),
                    'confidence': confidence,
                    'explain': self._safe_str(e.get('explain')) or f"type={self._safe_str(e.get('type') or 'relation')}, score={float(e.get('score') or 0):.2f}",
                }
            )
        return norm_nodes, norm_edges

    def _build_domain_view(self, nodes, edges):
        def _domain_of(label):
            text = self._safe_str(label).lower()
            if '_' in text:
                return text.split('_')[0].upper()
            return (text[:8] or 'OTHER').upper()

        node_domain = {}
        domain_nodes = {}
        for n in nodes:
            domain = _domain_of(n.get('label'))
            node_domain[n['id']] = domain
            if domain not in domain_nodes:
                domain_nodes[domain] = {
                    'id': f"domain::{domain}",
                    'label': domain,
                    'label_cn': domain,
                    'type': 'domain',
                    'group': domain,
                    'size': 1,
                }
            else:
                domain_nodes[domain]['size'] += 1

        edge_map = {}
        for e in edges:
            ds = node_domain.get(e['source'])
            dt = node_domain.get(e['target'])
            if not ds or not dt:
                continue
            key = (ds, dt) if ds <= dt else (dt, ds)
            row = edge_map.get(key)
            if not row:
                row = {
                    'source': f"domain::{key[0]}",
                    'target': f"domain::{key[1]}",
                    'label': 'domain_relation',
                    'type': 'domain_relation',
                    'score': 0.0,
                    'confidence': 0.0,
                    'explain': 'aggregated from table relations',
                    '_count': 0,
                }
                edge_map[key] = row
            row['_count'] += 1
            row['score'] += float(e.get('score') or 0)
            row['confidence'] += float(e.get('confidence') or 0)

        domain_edges = []
        for row in edge_map.values():
            count = max(1, int(row.pop('_count', 1)))
            row['score'] = round(row['score'] / count, 4)
            row['confidence'] = round(row['confidence'] / count, 2)
            row['explain'] = f"aggregated edges={count}"
            domain_edges.append(row)
        return list(domain_nodes.values()), domain_edges

    def _build_field_view(self, result_obj):
        source_id = self._safe_str(result_obj.source_id)
        if not source_id:
            return [], []
        field_rows = (
            DataSourceField.query
            .filter(DataSourceField.source_id == source_id)
            .order_by(DataSourceField.table_id.asc(), DataSourceField.position.asc(), DataSourceField.field_id.asc())
            .limit(6000)
            .all()
        )
        table_rows = (
            DataSourceTable.query
            .filter(DataSourceTable.source_id == source_id)
            .all()
        )
        table_name_map = {self._safe_str(t.table_id): self._safe_str(t.table_name) for t in table_rows}
        nodes = []
        by_norm = {}
        for r in field_rows:
            tid = self._safe_str(r.table_id)
            tname = table_name_map.get(tid, '')
            fname = self._safe_str(r.field_name)
            if not tid or not fname:
                continue
            nid = f"field::{tid}::{fname}"
            nodes.append(
                {
                    'id': nid,
                    'label': f"{tname}.{fname}" if tname else fname,
                    'label_cn': self._safe_str(r.field_name_cn),
                    'type': 'field',
                    'group': tname or tid,
                    'size': 1,
                }
            )
            norm = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', fname.lower())
            if len(norm) >= 3:
                by_norm.setdefault(norm, []).append(nid)

        edges = []
        seen = set()
        for norm, ids in by_norm.items():
            if len(ids) < 2:
                continue
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    s = ids[i]
                    t = ids[j]
                    key = (s, t) if s <= t else (t, s)
                    if key in seen:
                        continue
                    seen.add(key)
                    edges.append(
                        {
                            'source': key[0],
                            'target': key[1],
                            'label': norm,
                            'type': 'name_similarity',
                            'score': 0.6,
                            'confidence': 72.0,
                            'explain': f"same normalized field token={norm}",
                        }
                    )
                    if len(edges) >= 3000:
                        break
                if len(edges) >= 3000:
                    break
            if len(edges) >= 3000:
                break
        return nodes, edges

    def graphs_view(self):
        self.ensure_schema()
        result_id = self._safe_str(request.args.get('result_id'))
        if not result_id:
            return jsonify({'code': 400, 'message': 'result_id is required'}), 400
        level = self._safe_str(request.args.get('level')).lower() or 'table'
        min_conf = float(request.args.get('min_conf', 0) or 0)
        edge_type = self._safe_str(request.args.get('edge_type')).lower()
        keyword = self._safe_str(request.args.get('q')).lower()
        limit_nodes = min(2000, max(50, int(request.args.get('limit_nodes', 800) or 800)))

        result_obj, ctx = self._load_result_graph_payload(result_id)
        if not result_obj:
            return jsonify({'code': 404, 'message': 'result not found'}), 404
        graph_payload = ctx.get('graph') if isinstance(ctx, dict) else {}
        nodes, edges = self._normalize_graph(graph_payload or {})

        if level == 'domain':
            nodes, edges = self._build_domain_view(nodes, edges)
        elif level == 'field':
            field_nodes, field_edges = self._build_field_view(result_obj)
            nodes = field_nodes
            edges = field_edges

        if min_conf > 0:
            edges = [e for e in edges if float(e.get('confidence') or 0) >= min_conf]
        if edge_type:
            edges = [e for e in edges if self._safe_str(e.get('type')).lower() == edge_type]

        node_ids_from_edges = set()
        for e in edges:
            node_ids_from_edges.add(self._safe_str(e.get('source')))
            node_ids_from_edges.add(self._safe_str(e.get('target')))
        filtered_nodes = []
        for n in nodes:
            nid = self._safe_str(n.get('id'))
            if node_ids_from_edges and nid not in node_ids_from_edges:
                continue
            if keyword:
                text = f"{self._safe_str(n.get('label'))} {self._safe_str(n.get('label_cn'))}".lower()
                if keyword not in text:
                    continue
            filtered_nodes.append(n)

        if len(filtered_nodes) > limit_nodes:
            keep_ids = {self._safe_str(n.get('id')) for n in filtered_nodes[:limit_nodes]}
            filtered_nodes = filtered_nodes[:limit_nodes]
            edges = [
                e for e in edges
                if self._safe_str(e.get('source')) in keep_ids and self._safe_str(e.get('target')) in keep_ids
            ]

        return jsonify(
            {
                'code': 200,
                'message': 'success',
                'data': {
                    'result_id': result_id,
                    'level': level,
                    'nodes': filtered_nodes,
                    'edges': edges,
                    'stats': {
                        'node_count': len(filtered_nodes),
                        'edge_count': len(edges),
                        'level': level,
                        'filtered': True,
                    },
                },
            }
        )

    def graphs_node_detail(self):
        self.ensure_schema()
        result_id = self._safe_str(request.args.get('result_id'))
        node_id = self._safe_str(request.args.get('node_id'))
        level = self._safe_str(request.args.get('level')).lower() or 'table'
        if not result_id or not node_id:
            return jsonify({'code': 400, 'message': 'result_id and node_id are required'}), 400

        result_obj, ctx = self._load_result_graph_payload(result_id)
        if not result_obj:
            return jsonify({'code': 404, 'message': 'result not found'}), 404
        graph_payload = ctx.get('graph') if isinstance(ctx, dict) else {}
        nodes, edges = self._normalize_graph(graph_payload or {})
        if level == 'domain':
            nodes, edges = self._build_domain_view(nodes, edges)
        elif level == 'field':
            nodes, edges = self._build_field_view(result_obj)

        node_map = {self._safe_str(n.get('id')): n for n in nodes}
        node = node_map.get(node_id)
        if not node:
            return jsonify({'code': 404, 'message': 'node not found'}), 404

        adjacent_edges = []
        adjacent_nodes = {}
        for e in edges:
            s = self._safe_str(e.get('source'))
            t = self._safe_str(e.get('target'))
            if s == node_id or t == node_id:
                adjacent_edges.append(e)
                other = t if s == node_id else s
                if other in node_map:
                    adjacent_nodes[other] = node_map[other]

        return jsonify(
            {
                'code': 200,
                'message': 'success',
                'data': {
                    'node': node,
                    'adjacent_edges': adjacent_edges[:300],
                    'adjacent_nodes': list(adjacent_nodes.values())[:300],
                },
            }
        )

    def graphs_path(self):
        self.ensure_schema()
        result_id = self._safe_str(request.args.get('result_id'))
        source = self._safe_str(request.args.get('source'))
        target = self._safe_str(request.args.get('target'))
        level = self._safe_str(request.args.get('level')).lower() or 'table'
        if not result_id or not source or not target:
            return jsonify({'code': 400, 'message': 'result_id, source, target are required'}), 400

        result_obj, ctx = self._load_result_graph_payload(result_id)
        if not result_obj:
            return jsonify({'code': 404, 'message': 'result not found'}), 404
        graph_payload = ctx.get('graph') if isinstance(ctx, dict) else {}
        nodes, edges = self._normalize_graph(graph_payload or {})
        if level == 'domain':
            nodes, edges = self._build_domain_view(nodes, edges)
        elif level == 'field':
            nodes, edges = self._build_field_view(result_obj)

        node_map = {self._safe_str(n.get('id')): n for n in nodes}
        if source not in node_map or target not in node_map:
            return jsonify({'code': 200, 'message': 'success', 'data': {'reachable': False, 'path_nodes': [], 'path_edges': []}})

        graph = {}
        edge_map = {}
        for e in edges:
            s = self._safe_str(e.get('source'))
            t = self._safe_str(e.get('target'))
            graph.setdefault(s, []).append(t)
            graph.setdefault(t, []).append(s)
            edge_map[(s, t)] = e
            edge_map[(t, s)] = e

        queue = [source]
        prev = {source: None}
        found = False
        max_steps = 5000
        steps = 0
        while queue and steps < max_steps:
            cur = queue.pop(0)
            steps += 1
            if cur == target:
                found = True
                break
            for nxt in graph.get(cur, []):
                if nxt in prev:
                    continue
                prev[nxt] = cur
                queue.append(nxt)

        if not found:
            return jsonify({'code': 200, 'message': 'success', 'data': {'reachable': False, 'path_nodes': [], 'path_edges': []}})

        path_nodes_ids = []
        cur = target
        while cur is not None:
            path_nodes_ids.append(cur)
            cur = prev.get(cur)
        path_nodes_ids.reverse()
        path_edges = []
        for idx in range(len(path_nodes_ids) - 1):
            s = path_nodes_ids[idx]
            t = path_nodes_ids[idx + 1]
            if (s, t) in edge_map:
                path_edges.append(edge_map[(s, t)])

        return jsonify(
            {
                'code': 200,
                'message': 'success',
                'data': {
                    'reachable': True,
                    'path_nodes': [node_map[nid] for nid in path_nodes_ids if nid in node_map],
                    'path_edges': path_edges,
                },
            }
        )

    def _guess_analysis_type(self, text_value):
        text = self._safe_str(text_value).lower()
        if not text:
            return 'general'
        keywords = [
            ('relation', ['\u5173\u8054', '\u4e3b\u5916\u952e', '\u5173\u7cfb', 'er', '\u5b9e\u4f53']),
            ('lineage', ['\u8840\u7f18', '\u4e0a\u6e38', '\u4e0b\u6e38', '\u94fe\u8def']),
            ('code', ['\u4ee3\u7801\u5b57\u6bb5', '\u6807\u51c6\u4ee3\u7801', '\u7f16\u7801']),
            ('synonym', ['\u540c\u4e49', '\u540c\u540d', '\u522b\u540d', '\u540c\u5b57\u6bb5', '\u591a\u6e90', '\u8ffd\u8e2a', '\u5b57\u6bb5\u7c07']),
            ('asset', ['\u8d44\u4ea7', '\u5206\u7c7b', '\u5206\u7ea7', '\u76ee\u5f55']),
        ]
        for analysis_type, words in keywords:
            if any(word in text for word in words):
                return analysis_type
        return 'general'

    def _attachment_file_type(self, file_path):
        ext = self._safe_str(Path(file_path).suffix).lower().lstrip('.')
        if ext in ('txt', 'log', 'json', 'csv', 'md', 'sql', 'yaml', 'yml'):
            return ext
        if ext in ('xlsx', 'xls'):
            return 'excel'
        return ext or 'unknown'

    def _attachment_preview(self, file_path):
        try:
            p = Path(file_path)
            if not p.exists() or not p.is_file():
                return {'status': 'missing', 'preview_text': ''}
            ftype = self._attachment_file_type(file_path)
            if ftype in ('txt', 'log', 'json', 'md', 'sql', 'yaml', 'yml', 'csv'):
                txt = p.read_text(encoding='utf-8', errors='ignore')
                return {'status': 'ok', 'preview_text': txt[:self._attachment_preview_bytes]}
            return {'status': 'unsupported_preview', 'preview_text': ''}
        except Exception:
            return {'status': 'read_error', 'preview_text': ''}

    def _build_attachment_context(self, attachments):
        rows = []
        for item in attachments or []:
            if not isinstance(item, dict):
                continue
            file_path = self._safe_str(item.get('file_path'))
            if not file_path:
                continue
            preview = self._attachment_preview(file_path)
            rows.append(
                {
                    'file_path': file_path,
                    'filename': self._safe_str(item.get('filename')),
                    'original_filename': self._safe_str(item.get('original_filename')),
                    'mime_type': self._safe_str(item.get('mime_type')),
                    'file_size_bytes': int(item.get('file_size_bytes') or 0),
                    'file_type': self._attachment_file_type(file_path),
                    'read_status': preview['status'],
                    'preview_text': preview['preview_text'],
                }
            )
        return rows

    def _tokenize_query_text(self, text_value):
        text = self._safe_str(text_value).lower()
        if not text:
            return []
        text = re.sub(r'[^0-9a-z\u4e00-\u9fff_]+', ' ', text)
        parts = [x.strip() for x in text.split() if x.strip()]
        out = []
        seen = set()
        for p in parts:
            # Keep CJK single-char tokens (often meaningful), and latin/digit tokens len>=2.
            if re.search(r'[\u4e00-\u9fff]', p):
                keep = True
            else:
                keep = len(p) >= 2
            if not keep:
                continue
            if p in seen:
                continue
            seen.add(p)
            out.append(p)
        return out

    def _split_attachment_chunks(self, text_value, chunk_chars, overlap_chars):
        text = self._safe_str(text_value)
        if not text:
            return []
        cc = max(200, int(chunk_chars or 1200))
        ov = max(0, int(overlap_chars or 120))
        if ov >= cc:
            ov = max(0, cc // 5)
        chunks = []
        n = len(text)
        pos = 0
        while pos < n:
            end = min(n, pos + cc)
            seg = text[pos:end]
            if seg:
                chunks.append(seg)
            if end >= n:
                break
            next_pos = end - ov
            if next_pos <= pos:
                next_pos = end
            pos = next_pos
        return chunks

    def _build_attachment_retrieval_pack(self, *, ask_text, attachment_context):
        runtime = self._load_runtime_asset('ai_ask_chat_analyst')
        runtime_cfg = runtime.get('runtime_config') if isinstance(runtime.get('runtime_config'), dict) else {}
        if not isinstance(runtime_cfg, dict):
            runtime_cfg = {}

        enabled = bool(runtime_cfg.get('attachment_retrieval_enabled', True))
        if not enabled:
            return {
                'enabled': False,
                'query_tokens': [],
                'picked_chunks': [],
                'picked_count': 0,
                'total_chars': 0,
                'source_file_count': 0,
            }

        chunk_chars = max(200, min(self._safe_int(runtime_cfg.get('attachment_retrieval_chunk_chars'), 1200), 20000))
        overlap_chars = max(0, min(self._safe_int(runtime_cfg.get('attachment_retrieval_chunk_overlap_chars'), 120), 5000))
        max_chunks = max(1, min(self._safe_int(runtime_cfg.get('attachment_retrieval_max_chunks'), 12), 500))
        max_chunks_per_file = max(1, min(self._safe_int(runtime_cfg.get('attachment_retrieval_max_chunks_per_file'), 4), 100))
        min_score = self._safe_float(runtime_cfg.get('attachment_retrieval_min_score'), 0.18)
        max_total_chars = max(500, min(self._safe_int(runtime_cfg.get('attachment_retrieval_max_total_chars'), 24000), 2000000))

        rows = attachment_context if isinstance(attachment_context, list) else []
        query_tokens = self._tokenize_query_text(ask_text)
        scored = []

        for item in rows:
            if not isinstance(item, dict):
                continue
            read_status = self._safe_str(item.get('read_status')).lower()
            if read_status not in ('ok', ''):
                continue
            preview_text = self._safe_str(item.get('preview_text'))
            if not preview_text:
                continue
            fname = self._safe_str(item.get('original_filename') or item.get('filename'))
            ftype = self._safe_str(item.get('file_type'))
            chunks = self._split_attachment_chunks(preview_text, chunk_chars, overlap_chars)
            if not chunks:
                continue
            for idx, ch in enumerate(chunks):
                ch_low = ch.lower()
                hit = 0.0
                for tk in query_tokens:
                    if tk in ch_low:
                        hit += 1.0
                if fname and any(tk in fname.lower() for tk in query_tokens):
                    hit += 0.5
                # Keep weakly scored chunks when question tokens are sparse.
                norm = max(1.0, float(len(query_tokens) or 1))
                score = hit / norm
                scored.append(
                    {
                        'file_name': fname,
                        'file_type': ftype,
                        'chunk_index': int(idx),
                        'score': float(score),
                        'text': ch,
                    }
                )

        if not scored:
            return {
                'enabled': True,
                'query_tokens': query_tokens[:40],
                'picked_chunks': [],
                'picked_count': 0,
                'total_chars': 0,
                'source_file_count': 0,
                'reason': 'no_readable_attachment_text',
            }

        scored.sort(key=lambda x: (float(x.get('score') or 0.0), -int(x.get('chunk_index') or 0)), reverse=True)
        picked = []
        chars_used = 0
        file_counter = {}
        for row in scored:
            fkey = self._safe_str(row.get('file_name')).lower()
            file_counter.setdefault(fkey, 0)
            if file_counter[fkey] >= max_chunks_per_file:
                continue
            txt = self._safe_str(row.get('text'))
            if not txt:
                continue
            if (float(row.get('score') or 0.0) < float(min_score)) and query_tokens:
                continue
            left = max_total_chars - chars_used
            if left <= 0:
                break
            if len(txt) > left:
                txt = txt[:left]
            picked.append(
                {
                    'file_name': self._safe_str(row.get('file_name')),
                    'file_type': self._safe_str(row.get('file_type')),
                    'chunk_index': int(row.get('chunk_index') or 0),
                    'score': round(float(row.get('score') or 0.0), 4),
                    'text': txt,
                }
            )
            chars_used += len(txt)
            file_counter[fkey] += 1
            if len(picked) >= max_chunks:
                break

        # If token matching is too strict, still give model a minimal context from attachments.
        if not picked and scored:
            seed = scored[0]
            seed_txt = self._safe_str(seed.get('text'))[:max_total_chars]
            if seed_txt:
                picked.append(
                    {
                        'file_name': self._safe_str(seed.get('file_name')),
                        'file_type': self._safe_str(seed.get('file_type')),
                        'chunk_index': int(seed.get('chunk_index') or 0),
                        'score': round(float(seed.get('score') or 0.0), 4),
                        'text': seed_txt,
                    }
                )
                chars_used = len(seed_txt)

        return {
            'enabled': True,
            'query_tokens': query_tokens[:40],
            'picked_chunks': picked,
            'picked_count': len(picked),
            'total_chars': int(chars_used),
            'source_file_count': len({self._safe_str(x.get('file_name')).lower() for x in picked if self._safe_str(x.get('file_name'))}),
            'min_score': float(min_score),
            'chunk_chars': int(chunk_chars),
            'chunk_overlap_chars': int(overlap_chars),
            'max_chunks': int(max_chunks),
            'max_chunks_per_file': int(max_chunks_per_file),
        }

    def _parse_json_from_text(self, raw_text):
        text = self._safe_str(raw_text).strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            pass

        fenced_match = re.search(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```', text, re.IGNORECASE)
        if fenced_match:
            try:
                parsed = json.loads(fenced_match.group(1))
                return parsed if isinstance(parsed, dict) else {}
            except Exception:
                pass

        start = text.find('{')
        end = text.rfind('}')
        if start >= 0 and end > start:
            candidate = text[start:end + 1]
            try:
                parsed = json.loads(candidate)
                return parsed if isinstance(parsed, dict) else {}
            except Exception:
                return {}
        return {}

    def _extract_markdown_summary(self, markdown_text):
        text = self._safe_str(markdown_text).strip()
        if not text:
            return ''
        plain = re.sub(r'[`*_>#\-]{1,3}', ' ', text)
        plain = re.sub(r'\s+', ' ', plain).strip()
        if not plain:
            return ''
        return plain[: self._ai_summary_max_chars]

    def _extract_token_usage(self, resp_json):
        if not isinstance(resp_json, dict):
            return 0, 0
        usage = resp_json.get('usage') if isinstance(resp_json.get('usage'), dict) else {}
        prompt_tokens = int(usage.get('prompt_tokens') or usage.get('input_tokens') or 0)
        completion_tokens = int(usage.get('completion_tokens') or usage.get('output_tokens') or 0)
        return max(0, prompt_tokens), max(0, completion_tokens)

    def _ai_ready(self):
        return bool(
            self._ai_enabled
            and self._call_openai_chat is not None
            and self._ai_api_key
            and self._ai_model
            and self._ai_openai_url
        )

    def _need_distinct_samples_for_question(self, *, analysis_type, ask_text, runtime_cfg, query_focused):
        cfg = runtime_cfg if isinstance(runtime_cfg, dict) else {}
        if not bool(cfg.get('include_distinct_samples', False)):
            return False
        at = self._safe_str(analysis_type).lower()
        ask = self._normalize_query_text(ask_text)
        focused = query_focused if isinstance(query_focused, dict) else {}
        tokens = focused.get('tokens') if isinstance(focused.get('tokens'), list) else []
        token_set = {self._safe_str(x).lower() for x in tokens if self._safe_str(x)}
        signal_words = {
            'distinct', 'jaccard', 'overlap', 'enum',
            '枚举', '值域', '取值', '重叠', '包含', '子集', '交集', '并集',
            '主外键', '关联', '关系'
        }
        # Only load distinct samples when the question is about relation / code semantics
        # and the text itself explicitly hints at overlap/containment/value-domain analysis.
        if at not in ('relation', 'relationship', 'code'):
            return False
        if any(w in ask for w in signal_words):
            return True
        if token_set.intersection(signal_words):
            return True
        return False

    def _filter_distinct_samples_for_question(self, *, samples, query_focused):
        rows = samples if isinstance(samples, list) else []
        focused = query_focused if isinstance(query_focused, dict) else {}
        table_hits = focused.get('table_hits') if isinstance(focused.get('table_hits'), list) else []
        field_hits = focused.get('field_hits') if isinstance(focused.get('field_hits'), list) else []
        hit_table_ids = {
            self._safe_str(x.get('table_id'))
            for x in table_hits
            if isinstance(x, dict) and self._safe_str(x.get('table_id'))
        }
        hit_field_keys = {
            (
                self._safe_str(x.get('table_id')),
                self._safe_str(x.get('field_name')).lower(),
            )
            for x in field_hits
            if isinstance(x, dict) and self._safe_str(x.get('table_id')) and self._safe_str(x.get('field_name'))
        }
        if not hit_table_ids and not hit_field_keys:
            return rows
        picked = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            tid = self._safe_str(row.get('table_id'))
            fname = self._safe_str(row.get('field_name')).lower()
            if (tid and tid in hit_table_ids) or (tid and fname and (tid, fname) in hit_field_keys):
                picked.append(row)
        return picked if picked else rows

    def _build_ai_payload(self, *, analysis_type, ask_text, dataset, structured, query_focused=None, attachment_retrieval=None, skill_context=None):
        runtime = self._load_runtime_asset('ai_ask_chat_analyst')
        runtime_cfg = runtime.get('runtime_config') if isinstance(runtime.get('runtime_config'), dict) else {}
        if not isinstance(runtime_cfg, dict):
            runtime_cfg = {}

        def _cfg_int(name, default_value, min_value=1, max_value=200000):
            try:
                val = int(runtime_cfg.get(name, default_value))
            except Exception:
                val = int(default_value)
            if val < min_value:
                return min_value
            if val > max_value:
                return max_value
            return val

        top_tables_limit = _cfg_int('payload_top_tables_limit', 40, 1, 5000)
        code_risks_limit = _cfg_int('payload_code_risks_limit', 60, 1, 5000)
        graph_edges_limit = _cfg_int('payload_graph_edges_limit', 240, 1, 50000)
        synonym_clusters_limit = _cfg_int('payload_synonym_clusters_limit', 40, 1, 5000)
        asset_classes_limit = _cfg_int('payload_asset_classes_limit', 20, 1, 5000)
        include_full_fields = bool(runtime_cfg.get('payload_include_full_field_catalog', False))
        field_catalog_limit = _cfg_int('payload_field_catalog_limit', 1000, 1, 200000)

        top_tables = structured.get('top_tables') if isinstance(structured.get('top_tables'), list) else []
        code_risks = structured.get('uncertain_standard_matches') if isinstance(structured.get('uncertain_standard_matches'), list) else []
        synonym_clusters = structured.get('synonym_clusters') if isinstance(structured.get('synonym_clusters'), list) else []
        asset_classes = (
            (structured.get('asset_classification') or {}).get('classes')
            if isinstance(structured.get('asset_classification'), dict)
            else []
        )

        payload = {
            'analysis_type': self._safe_str(analysis_type) or 'general',
            'ask_text': self._as_text(ask_text),
            'source_id': self._safe_str(dataset.get('source_id')),
            'metrics': structured.get('metrics') if isinstance(structured.get('metrics'), dict) else {},
            'top_tables': top_tables[:top_tables_limit],
            'code_risks': code_risks[:code_risks_limit],
            'graph_edges': (structured.get('graph') or {}).get('edges', [])[:graph_edges_limit] if isinstance(structured.get('graph'), dict) else [],
        }
        if isinstance(skill_context, dict):
            payload['skill_context'] = {
                'skill_code': self._safe_str(skill_context.get('skill_code')) or 'general',
                'skill_name': self._safe_str(skill_context.get('skill_name')) or self._skill_code_to_name(skill_context.get('skill_code')),
                'analysis_type': self._safe_str(skill_context.get('analysis_type')) or self._safe_str(analysis_type) or 'general',
                'run_id': self._safe_str(skill_context.get('run_id')),
                'result_id': self._safe_str(skill_context.get('result_id')),
            }
        catalog_rows = (
            structured.get('field_catalog')
            if isinstance(structured.get('field_catalog'), list)
            else []
        )
        if catalog_rows:
            payload['field_catalog'] = catalog_rows[:field_catalog_limit]
        elif include_full_fields:
            fields = dataset.get('fields') if isinstance(dataset.get('fields'), list) else []
            payload['field_catalog'] = fields[:field_catalog_limit]
        if self._need_distinct_samples_for_question(
            analysis_type=analysis_type,
            ask_text=ask_text,
            runtime_cfg=runtime_cfg,
            query_focused=query_focused,
        ):
            raw_samples = (
                structured.get('field_distinct_samples')
                if isinstance(structured.get('field_distinct_samples'), list)
                else []
            )
            payload['field_distinct_samples'] = self._filter_distinct_samples_for_question(
                samples=raw_samples,
                query_focused=query_focused,
            )
        analysis_type_norm = self._safe_str(analysis_type).lower()
        if analysis_type_norm in ('relation', 'relationship'):
            payload['top_relation_edges'] = (
                structured.get('top_relation_edges')
                if isinstance(structured.get('top_relation_edges'), list)
                else []
            )[:graph_edges_limit]
            payload['relationship_overlap_metrics'] = (
                structured.get('relationship_overlap_metrics')
                if isinstance(structured.get('relationship_overlap_metrics'), list)
                else []
            )[:graph_edges_limit]
        if analysis_type_norm == 'synonym':
            payload['synonym_clusters'] = synonym_clusters[:synonym_clusters_limit]
        if analysis_type_norm == 'asset':
            payload['asset_classes'] = asset_classes[:asset_classes_limit]
            asset_skill = structured.get('asset_skill') if isinstance(structured.get('asset_skill'), dict) else {}
            knowledge_hits = asset_skill.get('knowledge_hits') if isinstance(asset_skill.get('knowledge_hits'), list) else []
            payload['asset_knowledge_hits'] = knowledge_hits[:12]
        if isinstance(attachment_retrieval, dict):
            payload['attachment_retrieval'] = attachment_retrieval
        return payload

    def _build_retrieval_evidence_pack(self, *, analysis_type, ask_text, dataset, structured, query_focused, context_messages):
        runtime = self._load_runtime_asset('ai_ask_chat_analyst')
        runtime_cfg = runtime.get('runtime_config') if isinstance(runtime.get('runtime_config'), dict) else {}
        if not isinstance(runtime_cfg, dict):
            runtime_cfg = {}

        budget_tokens = max(800, min(self._safe_int(runtime_cfg.get('retrieval_budget_tokens'), 12000), 120000))
        max_chunks = max(6, min(self._safe_int(runtime_cfg.get('retrieval_max_chunks'), 40), 200))
        max_per_type = max(2, min(self._safe_int(runtime_cfg.get('retrieval_max_chunks_per_type'), 12), 50))
        min_score = self._safe_float(runtime_cfg.get('retrieval_min_score'), 0.2)
        field_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_field_limit'), 120), 1000))
        edge_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_edge_limit'), 120), 2000))
        risk_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_risk_limit'), 100), 1000))
        table_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_table_limit'), 120), 1000))
        code_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_code_limit'), 120), 2000))
        quality_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_quality_limit'), 120), 2000))
        sensitive_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_sensitive_limit'), 120), 2000))
        table_level_limit = max(20, min(self._safe_int(runtime_cfg.get('retrieval_table_level_limit'), 120), 2000))

        focused = query_focused if isinstance(query_focused, dict) else {}
        field_hits = focused.get('field_hits') if isinstance(focused.get('field_hits'), list) else []
        table_hits = focused.get('table_hits') if isinstance(focused.get('table_hits'), list) else []
        token_list = focused.get('tokens') if isinstance(focused.get('tokens'), list) else []
        token_set = {self._safe_str(x).lower() for x in token_list if self._safe_str(x)}
        hit_table_ids = {self._safe_str(x.get('table_id')) for x in table_hits if isinstance(x, dict) and self._safe_str(x.get('table_id'))}
        hit_field_keys = {
            (self._safe_str(x.get('table_id')), self._safe_str(x.get('field_name')).lower())
            for x in field_hits
            if isinstance(x, dict) and self._safe_str(x.get('table_id')) and self._safe_str(x.get('field_name'))
        }
        hit_table_names = {
            self._safe_str(x.get('table_name')).lower()
            for x in table_hits
            if isinstance(x, dict) and self._safe_str(x.get('table_name'))
        }
        hit_table_names.update(
            self._safe_str(x.get('table_name')).lower()
            for x in field_hits
            if isinstance(x, dict) and self._safe_str(x.get('table_name'))
        )

        def _score_text(text):
            t = self._safe_str(text).lower()
            if not t:
                return 0.0
            score = 0.0
            for tk in token_set:
                if len(tk) < 2:
                    continue
                if tk in t:
                    score += 0.35
            return score

        candidates = []

        # A. field hits: strongest query-grounded evidence
        for item in field_hits[:field_limit]:
            if not isinstance(item, dict):
                continue
            table_name = self._safe_str(item.get('table_name'))
            field_name = self._safe_str(item.get('field_name'))
            if not table_name or not field_name:
                continue
            chunk = {
                'type': 'field_hit',
                'table_id': self._safe_str(item.get('table_id')),
                'table_name': table_name,
                'field_name': field_name,
                'field_name_cn': self._safe_str(item.get('field_name_cn')),
                'data_type': self._safe_str(item.get('data_type')),
                'hit_tokens': item.get('hit_tokens') if isinstance(item.get('hit_tokens'), list) else [],
                'reason': 'query_focused_field_hit',
            }
            score = 2.4 + _score_text(table_name + ' ' + field_name)
            candidates.append({'score': score, 'chunk': chunk})

        # B. table hits
        for item in table_hits[:table_limit]:
            if not isinstance(item, dict):
                continue
            table_name = self._safe_str(item.get('table_name'))
            if not table_name:
                continue
            chunk = {
                'type': 'table_hit',
                'table_id': self._safe_str(item.get('table_id')),
                'table_name': table_name,
                'table_name_cn': self._safe_str(item.get('table_name_cn')),
                'row_count': int(item.get('row_count') or 0),
                'hit_tokens': item.get('hit_tokens') if isinstance(item.get('hit_tokens'), list) else [],
                'reason': 'query_focused_table_hit',
            }
            score = 2.0 + _score_text(table_name)
            candidates.append({'score': score, 'chunk': chunk})

        # C. top tables and code risks from structured output
        for item in (structured.get('top_tables') if isinstance(structured.get('top_tables'), list) else [])[:table_limit]:
            if not isinstance(item, dict):
                continue
            table_name = self._safe_str(item.get('table_name'))
            table_id = self._safe_str(item.get('table_id'))
            if not table_name:
                continue
            score = 0.9 + _score_text(table_name)
            if table_id and table_id in hit_table_ids:
                score += 1.0
            if table_name.lower() in hit_table_names:
                score += 0.8
            candidates.append(
                {
                    'score': score,
                    'chunk': {
                        'type': 'top_table',
                        'table_id': table_id,
                        'table_name': table_name,
                        'table_name_cn': self._safe_str(item.get('table_name_cn')),
                        'row_count': int(item.get('row_count') or 0),
                        'sensitivity_peak_score': float(item.get('sensitivity_peak_score') or 0),
                    },
                }
            )

        for item in (structured.get('uncertain_standard_matches') if isinstance(structured.get('uncertain_standard_matches'), list) else [])[:risk_limit]:
            if not isinstance(item, dict):
                continue
            table_name = self._safe_str(item.get('table_name'))
            field_name = self._safe_str(item.get('field_name'))
            if not table_name or not field_name:
                continue
            score = 1.1 + _score_text(table_name + ' ' + field_name)
            table_id = self._safe_str(item.get('table_id'))
            if table_id and table_id in hit_table_ids:
                score += 0.8
            if (table_id and (table_id, field_name.lower()) in hit_field_keys):
                score += 1.2
            candidates.append(
                {
                    'score': score,
                    'chunk': {
                        'type': 'code_risk',
                        'table_id': table_id,
                        'table_name': table_name,
                        'field_name': field_name,
                        'semantic_confidence': float(item.get('semantic_confidence') or 0),
                        'semantic_reason': self._safe_str(item.get('semantic_reason')),
                    },
                }
            )

        # D. graph edges
        graph_edges = (structured.get('graph') or {}).get('edges') if isinstance(structured.get('graph'), dict) else []
        for item in (graph_edges if isinstance(graph_edges, list) else [])[:edge_limit]:
            if not isinstance(item, dict):
                continue
            source = self._safe_str(item.get('source'))
            target = self._safe_str(item.get('target'))
            label = self._safe_str(item.get('label'))
            if not source or not target:
                continue
            score = 0.8 + float(item.get('score') or 0)
            if source in hit_table_ids or target in hit_table_ids:
                score += 0.8
            score += _score_text(label)
            candidates.append(
                {
                    'score': score,
                    'chunk': {
                        'type': 'graph_edge',
                        'source': source,
                        'target': target,
                        'label': label,
                        'edge_type': self._safe_str(item.get('type')),
                        'edge_score': float(item.get('score') or 0),
                    },
                }
            )

        # E. raw dataset (code/quality/sensitive/table_level) filtered by query focus
        for row in (dataset.get('code_fields') if isinstance(dataset.get('code_fields'), list) else [])[:code_limit]:
            if not isinstance(row, dict):
                continue
            table_name = self._safe_str(row.get('table_name'))
            field_name = self._safe_str(row.get('field_name'))
            if not table_name or not field_name:
                continue
            table_id = self._safe_str(row.get('table_id'))
            score = 0.6 + _score_text(table_name + ' ' + field_name)
            if table_id and table_id in hit_table_ids:
                score += 0.8
            if table_name.lower() in hit_table_names:
                score += 0.6
            if table_id and (table_id, field_name.lower()) in hit_field_keys:
                score += 1.0
            candidates.append(
                {
                    'score': score,
                    'chunk': {
                        'type': 'code_field',
                        'table_id': table_id,
                        'table_name': table_name,
                        'field_name': field_name,
                        'data_type': self._safe_str(row.get('data_type')),
                        'result_sub_type': self._safe_str(row.get('result_sub_type')),
                    },
                }
            )

        for row in (dataset.get('quality') if isinstance(dataset.get('quality'), list) else [])[:quality_limit]:
            if not isinstance(row, dict):
                continue
            table_name = self._safe_str(row.get('table_name'))
            field_name = self._safe_str(row.get('field_name'))
            if not table_name or not field_name:
                continue
            table_id = self._safe_str(row.get('table_id'))
            score = 0.55 + _score_text(table_name + ' ' + field_name)
            if table_id and table_id in hit_table_ids:
                score += 0.7
            if table_id and (table_id, field_name.lower()) in hit_field_keys:
                score += 0.9
            candidates.append(
                {
                    'score': score,
                    'chunk': {
                        'type': 'quality',
                        'table_id': table_id,
                        'table_name': table_name,
                        'field_name': field_name,
                        'data_type': self._safe_str(row.get('data_type')),
                        'completeness_rate': float(row.get('completeness_rate') or 0),
                        'uniqueness_rate': float(row.get('uniqueness_rate') or 0),
                        'validity_rate': float(row.get('validity_rate') or 0),
                    },
                }
            )

        for row in (dataset.get('sensitive') if isinstance(dataset.get('sensitive'), list) else [])[:sensitive_limit]:
            if not isinstance(row, dict):
                continue
            table_name = self._safe_str(row.get('table_name'))
            field_name = self._safe_str(row.get('field_name'))
            if not table_name or not field_name:
                continue
            table_id = self._safe_str(row.get('table_id'))
            score = 0.7 + _score_text(table_name + ' ' + field_name)
            if table_id and table_id in hit_table_ids:
                score += 0.8
            if table_id and (table_id, field_name.lower()) in hit_field_keys:
                score += 1.0
            candidates.append(
                {
                    'score': score,
                    'chunk': {
                        'type': 'sensitive',
                        'table_id': table_id,
                        'table_name': table_name,
                        'field_name': field_name,
                        'data_type': self._safe_str(row.get('data_type')),
                        'sensitive_type': self._safe_str(row.get('sensitive_type')),
                        'sensitive_level': self._safe_str(row.get('sensitive_level')),
                        'total_score': float(row.get('total_score') or 0),
                    },
                }
            )

        for row in (dataset.get('table_level') if isinstance(dataset.get('table_level'), list) else [])[:table_level_limit]:
            if not isinstance(row, dict):
                continue
            table_name = self._safe_str(row.get('table_name'))
            table_id = self._safe_str(row.get('table_id'))
            if not table_name:
                continue
            score = 0.45 + _score_text(table_name)
            if table_id and table_id in hit_table_ids:
                score += 0.9
            candidates.append(
                {
                    'score': score,
                    'chunk': {
                        'type': 'table_level',
                        'table_id': table_id,
                        'table_name': table_name,
                        'final_table_type': self._safe_str(row.get('final_table_type')),
                        'lifecycle_stage_full': self._safe_str(row.get('lifecycle_stage_full')),
                        'sensitive_field_count': int(row.get('sensitive_field_count') or 0),
                        'code_field_count': int(row.get('code_field_count') or 0),
                    },
                }
            )

        # De-duplicate by compact signature
        dedup_map = {}
        for c in candidates:
            chunk = c.get('chunk') if isinstance(c.get('chunk'), dict) else {}
            ctype = self._safe_str(chunk.get('type'))
            sig = '|'.join(
                [
                    ctype,
                    self._safe_str(chunk.get('table_id')),
                    self._safe_str(chunk.get('table_name')).lower(),
                    self._safe_str(chunk.get('field_name')).lower(),
                    self._safe_str(chunk.get('source')).lower(),
                    self._safe_str(chunk.get('target')).lower(),
                    self._safe_str(chunk.get('label')).lower(),
                ]
            )
            prev = dedup_map.get(sig)
            if prev is None or float(c.get('score') or 0) > float(prev.get('score') or 0):
                dedup_map[sig] = c

        ranked = sorted(
            [x for x in dedup_map.values() if float(x.get('score') or 0) >= min_score],
            key=lambda x: float(x.get('score') or 0),
            reverse=True,
        )

        picked = []
        picked_tokens = 0
        type_counter = {}
        for item in ranked:
            if len(picked) >= max_chunks:
                break
            chunk = item.get('chunk') if isinstance(item.get('chunk'), dict) else {}
            ctype = self._safe_str(chunk.get('type')) or 'unknown'
            if int(type_counter.get(ctype, 0)) >= max_per_type:
                continue
            chunk_tokens = self._estimate_tokens_text(self._json_dumps(chunk, ensure_ascii=False)) + 8
            if picked and (picked_tokens + chunk_tokens > budget_tokens):
                continue
            picked.append(
                {
                    'score': round(float(item.get('score') or 0), 4),
                    'chunk': chunk,
                    'chunk_tokens_est': int(chunk_tokens),
                }
            )
            type_counter[ctype] = int(type_counter.get(ctype, 0)) + 1
            picked_tokens += chunk_tokens

        return {
            'analysis_type': self._safe_str(analysis_type) or 'general',
            'ask_text': self._safe_str(ask_text),
            'budget_tokens': budget_tokens,
            'used_tokens': picked_tokens,
            'picked_count': len(picked),
            'type_breakdown': type_counter,
            'chunks': picked,
            'query_focus': {
                'tokens': token_list[:20],
                'table_hit_count': len(table_hits),
                'field_hit_count': len(field_hits),
            },
            'context_messages_count': len(context_messages if isinstance(context_messages, list) else []),
        }

    def _as_text(self, value):
        if value is None:
            return ''
        try:
            return str(value)
        except Exception:
            return ''

    def _normalize_query_text(self, ask_text):
        text = self._as_text(ask_text).strip().lower()
        if not text:
            return ''
        return re.sub(r'\s+', ' ', text)

    def _extract_query_tokens(self, ask_text):
        text = self._normalize_query_text(ask_text)
        if not text:
            return []
        stopwords = {
            '\u8bf7', '\u5e2e\u6211', '\u544a\u8bc9\u6211', '\u5206\u6790', '\u603b\u7ed3', '\u5173\u4e8e', '\u76f8\u5173', '\u4fe1\u606f', '\u4e00\u4e0b', '\u5e76', '\u548c', '\u4ee5\u53ca', '\u7ed9\u6211', '\u770b\u770b',
            '\u8868', '\u5b57\u6bb5', '\u6570\u636e', '\u7ed3\u679c', '\u660e\u7ec6', '\u6837\u4f8b', '\u8f93\u51fa', '\u7cfb\u7edf', '\u5b57\u5178',
            'the', 'a', 'an', 'of', 'to', 'for', 'and', 'or', 'in', 'on', 'with', 'please', 'show', 'analyze', 'summary',
            'table', 'tables', 'field', 'fields', 'result', 'results', 'sample', 'samples',
        }
        raw_parts = re.findall(r'[\u4e00-\u9fff]{1,12}|[a-z][a-z0-9_]{1,40}|\d{2,}', text)
        tokens = []
        for part in raw_parts:
            t = self._as_text(part).strip().lower()
            if not t:
                continue
            t = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', t)
            if not t:
                continue
            if t in stopwords:
                continue
            if re.fullmatch(r'\d+', t) and len(t) < 3:
                continue
            if len(t) == 1 and not re.search(r'[\u4e00-\u9fff]', t):
                continue
            tokens.append(t)
        if any(x in text for x in ('\u5927\u4e2d\u578b', '\u4e2d\u5927\u578b')):
            tokens.extend(['\u5927\u4e2d\u578b', '\u5927\u578b', '\u4e2d\u578b'])
        if any(x in text for x in ('\u9879\u76ee\u8868', '\u9879\u76ee', 'project', 'proj')):
            tokens.extend(['\u9879\u76ee', '\u9879\u76ee\u8868', 'project'])
        dedup = []
        seen = set()
        for t in tokens:
            if t in seen:
                continue
            seen.add(t)
            dedup.append(t)
        return dedup[:30]

    def _matches_token(self, haystack, token):
        h = self._as_text(haystack).strip().lower()
        t = self._as_text(token).strip().lower()
        if not h or not t:
            return False
        if len(t) <= 2 and not re.search(r'[\u4e00-\u9fff]', t):
            return bool(re.search(rf'\b{re.escape(t)}\b', h))
        if t in h:
            return True
        # Allow identifier matching across separators, e.g. PROJECT_RECORD_INFO vs projectrecordinfo.
        h_norm = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', h)
        t_norm = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', t)
        if t_norm and h_norm and t_norm in h_norm:
            return True
        return False

    def _normalize_table_token(self, value):
        text = self._safe_str(value).strip().lower()
        if not text:
            return ''
        text = text.replace('"', '').replace('`', '').replace('[', '').replace(']', '')
        if '.' in text:
            text = text.split('.')[-1]
        return text

    def _extract_explicit_table_tokens(self, ask_text):
        text = self._as_text(ask_text)
        if not text:
            return []
        candidates = re.findall(r'[A-Za-z][A-Za-z0-9_]{2,}', text)
        output = []
        seen = set()
        for item in candidates:
            token = self._safe_str(item).strip()
            if not token:
                continue
            norm = self._normalize_table_token(token)
            if not norm or len(norm) < 4:
                continue
            key = token.lower()
            if key in seen:
                continue
            seen.add(key)
            output.append(token)
        return output[:30]

    def _extract_explicit_table_prefix_tokens(self, ask_text):
        text = self._as_text(ask_text)
        if not text:
            return []
        patterns = [
            r'前缀(?:包含|为|是)\s*[“"\'`]?([A-Za-z][A-Za-z0-9_]{1,})',
            r'prefix(?:\s+contains|\s+is|\s*[:=])\s*[“"\'`]?([A-Za-z][A-Za-z0-9_]{1,})',
            r'starts?\s+with\s*[“"\'`]?([A-Za-z][A-Za-z0-9_]{1,})',
        ]
        values = []
        seen = set()
        for pattern in patterns:
            for match in re.findall(pattern, text, flags=re.IGNORECASE):
                token = self._safe_str(match).strip()
                norm = self._normalize_table_token(token)
                if not norm or len(norm) < 2:
                    continue
                if norm in seen:
                    continue
                seen.add(norm)
                values.append(token)
        return values[:10]

    def _infer_related_table_names(self, source_id, ask_text):
        if not source_id:
            return []
        runtime = self._load_runtime_asset('ai_ask_chat_analyst')
        runtime_cfg = runtime.get('runtime_config') if isinstance(runtime.get('runtime_config'), dict) else {}
        if not isinstance(runtime_cfg, dict):
            runtime_cfg = {}
        try:
            catalog_limit = int(runtime_cfg.get('question_table_scope_catalog_limit') or 1200)
        except Exception:
            catalog_limit = 1200
        try:
            max_selected = int(runtime_cfg.get('question_table_scope_max_selected') or 120)
        except Exception:
            max_selected = 120
        try:
            scope_timeout = int(runtime_cfg.get('question_table_scope_timeout_sec') or 45)
        except Exception:
            scope_timeout = 45
        try:
            scope_ai_tokens = int(runtime_cfg.get('question_table_scope_ai_max_tokens') or 2000)
        except Exception:
            scope_ai_tokens = 2000
        use_scope_ai = bool(runtime_cfg.get('question_table_scope_use_ai', True))
        catalog_limit = max(100, min(catalog_limit, 50000))
        max_selected = max(10, min(max_selected, 5000))
        if int(scope_timeout or 0) <= 0:
            scope_timeout = 45
        scope_ai_tokens = max(256, min(scope_ai_tokens, 32000))

        table_rows = (
            DataSourceTable.query
            .filter(DataSourceTable.source_id == source_id)
            .order_by(DataSourceTable.row_count.desc().nullslast(), DataSourceTable.table_name.asc())
            .limit(catalog_limit)
            .all()
        )
        if not table_rows:
            return []

        table_catalog = []
        norm_to_name = {}
        cn_to_name = {}
        for row in table_rows:
            table_name = self._safe_str(row.table_name)
            table_name_cn = self._safe_str(row.table_name_cn)
            if not table_name:
                continue
            table_catalog.append(
                {
                    'table_name': table_name,
                    'table_name_cn': table_name_cn,
                    'schema_name': self._safe_str(row.schema_name),
                    'row_count': int(row.row_count or 0),
                }
            )
            norm_name = self._normalize_table_token(table_name)
            if norm_name and norm_name not in norm_to_name:
                norm_to_name[norm_name] = table_name
            if table_name_cn and table_name_cn not in cn_to_name:
                cn_to_name[table_name_cn] = table_name

        if not table_catalog:
            return []

        ask_norm = self._normalize_query_text(ask_text)
        tokens = self._extract_query_tokens(ask_text)
        explicit_table_tokens = self._extract_explicit_table_tokens(ask_text)
        explicit_prefix_tokens = self._extract_explicit_table_prefix_tokens(ask_text)
        selected_names = []
        selected_set = set()

        def push_table(name):
            table_name = self._safe_str(name)
            if not table_name:
                return
            key = table_name.lower()
            if key in selected_set:
                return
            selected_set.add(key)
            selected_names.append(table_name)

        # Stage-1a explicit table prefix scope (highest priority).
        if explicit_prefix_tokens:
            norm_prefixes = [self._normalize_table_token(x) for x in explicit_prefix_tokens if self._normalize_table_token(x)]
            for item in table_catalog:
                t_name = self._safe_str(item.get('table_name'))
                norm_name = self._normalize_table_token(t_name)
                if not norm_name:
                    continue
                if any(norm_name.startswith(pfx) for pfx in norm_prefixes):
                    push_table(t_name)
            return selected_names

        # Stage-1b explicit table scope (second priority).
        if explicit_table_tokens:
            for item in table_catalog:
                t_name = self._safe_str(item.get('table_name'))
                t_cn = self._safe_str(item.get('table_name_cn'))
                hit = any(
                    self._matches_token(t_name, tk) or self._matches_token(t_cn, tk)
                    for tk in explicit_table_tokens
                )
                if hit:
                    push_table(t_name)
            if selected_names:
                return selected_names[:max_selected]
            # Explicit table names were provided but none matched; avoid broad fallback.
            return []

        # Stage-1c heuristic scope (fast, deterministic).
        for item in table_catalog:
            t_name = self._safe_str(item.get('table_name'))
            t_cn = self._safe_str(item.get('table_name_cn'))
            hit = False
            for tk in tokens:
                if self._matches_token(t_name, tk) or self._matches_token(t_cn, tk):
                    hit = True
                    break
            if hit:
                push_table(t_name)
                if len(selected_names) >= max_selected:
                    break

        if len(selected_names) < max_selected and any(x in ask_norm for x in ('项目', 'project', 'proj')):
            for item in table_catalog:
                t_name = self._safe_str(item.get('table_name'))
                t_cn = self._safe_str(item.get('table_name_cn'))
                if ('项目' in t_cn) or ('project' in t_name.lower()) or ('proj' in t_name.lower()):
                    push_table(t_name)
                    if len(selected_names) >= max_selected:
                        break

        # Stage-2 optional AI scoping.
        if use_scope_ai and self._ai_ready() and self._call_openai_chat is not None and self._safe_str(ask_text):
            try:
                catalog_for_prompt = table_catalog[: min(len(table_catalog), 400)]
                scope_messages = [
                    {
                        'role': 'system',
                        'content': (
                            'You are a table-scope selector. '
                            'Given a user question and a table catalog, choose only relevant table names. '
                            'Return strict JSON object: {"table_names":["..."]}.'
                        ),
                    },
                    {
                        'role': 'user',
                        'content': self._json_dumps(
                            {
                                'question': self._as_text(ask_text),
                                'max_selected': max_selected,
                                'table_catalog': catalog_for_prompt,
                            },
                            ensure_ascii=False,
                        ),
                    },
                ]
                scope_content, _ = self._call_openai_chat(
                    scope_messages,
                    timeout_sec=scope_timeout,
                    temperature=float(self._ai_temperature),
                    extra_payload={
                        'max_tokens': scope_ai_tokens,
                        'response_format': {'type': 'json_object'},
                    },
                )
                parsed_scope = self._parse_json_from_text(scope_content)
                ai_names = parsed_scope.get('table_names') if isinstance(parsed_scope.get('table_names'), list) else []
                for raw_name in ai_names:
                    token = self._safe_str(raw_name)
                    if not token:
                        continue
                    candidate = ''
                    if token in cn_to_name:
                        candidate = cn_to_name[token]
                    else:
                        norm = self._normalize_table_token(token)
                        candidate = norm_to_name.get(norm, '')
                    if candidate:
                        push_table(candidate)
                        if len(selected_names) >= max_selected:
                            break
            except Exception as e:
                self._logger.warning('infer related table scope with ai failed: %s', e)

        if not selected_names:
            # Avoid full-scan when the question cannot be classified; use a bounded fallback scope.
            for item in table_catalog[:max_selected]:
                push_table(item.get('table_name'))

        return selected_names[:max_selected]

    def _build_query_focused_view(self, ask_text, dataset, structured):
        runtime = self._load_runtime_asset('ai_ask_chat_analyst')
        runtime_cfg = runtime.get('runtime_config') if isinstance(runtime.get('runtime_config'), dict) else {}
        if not isinstance(runtime_cfg, dict):
            runtime_cfg = {}
        try:
            table_hit_limit = int(runtime_cfg.get('payload_table_hits_limit') or 120)
        except Exception:
            table_hit_limit = 120
        try:
            field_hit_limit = int(runtime_cfg.get('payload_field_hits_limit') or 240)
        except Exception:
            field_hit_limit = 240
        table_hit_limit = max(10, min(table_hit_limit, 20000))
        field_hit_limit = max(10, min(field_hit_limit, 50000))

        tokens = self._extract_query_tokens(ask_text)
        explicit_table_tokens = self._extract_explicit_table_tokens(ask_text)
        explicit_prefix_tokens = self._extract_explicit_table_prefix_tokens(ask_text)
        ask_norm = self._normalize_query_text(ask_text)
        if not tokens:
            return {
                'tokens': [],
                'table_hits': [],
                'field_hits': [],
                'table_hit_count': 0,
                'field_hit_count': 0,
                'has_evidence': False,
                'explicit_table_tokens': explicit_table_tokens,
                'explicit_prefix_tokens': explicit_prefix_tokens,
                'intent': {
                    'project_related': any(x in ask_norm for x in ('\u9879\u76ee', 'project', 'proj')),
                    'size_related': any(x in ask_norm for x in ('\u5927\u4e2d\u578b', '\u5927\u578b', '\u4e2d\u578b', '\u89c4\u6a21', '\u4f53\u91cf', '\u91cf\u7ea7')),
                },
            }

        table_hits = []
        for t in dataset.get('tables') or []:
            table_name = self._safe_str(t.get('table_name'))
            table_name_cn = self._safe_str(t.get('table_name_cn'))
            hit_tokens = [tk for tk in tokens if self._matches_token(table_name, tk) or self._matches_token(table_name_cn, tk)]
            if not hit_tokens:
                continue
            table_hits.append(
                {
                    'table_id': self._safe_str(t.get('table_id')),
                    'table_name': table_name,
                    'table_name_cn': table_name_cn,
                    'hit_tokens': hit_tokens,
                    'row_count': int(t.get('row_count') or 0),
                }
            )

        project_related = (
            any(x in ask_norm for x in ('\u9879\u76ee', 'project', 'proj'))
            and not explicit_table_tokens
            and not explicit_prefix_tokens
        )
        size_related = any(x in ask_norm for x in ('\u5927\u4e2d\u578b', '\u5927\u578b', '\u4e2d\u578b', '\u89c4\u6a21', '\u4f53\u91cf', '\u91cf\u7ea7'))
        if project_related:
            existing_table_ids = {self._safe_str(x.get('table_id')) for x in table_hits}
            for t in dataset.get('tables') or []:
                table_id = self._safe_str(t.get('table_id'))
                if not table_id or table_id in existing_table_ids:
                    continue
                table_name = self._safe_str(t.get('table_name'))
                table_name_cn = self._safe_str(t.get('table_name_cn'))
                lower_name = self._as_text(table_name).lower()
                lower_cn = self._as_text(table_name_cn).lower()
                if ('\u9879\u76ee' in table_name_cn) or ('project' in lower_name) or ('proj' in lower_name) or ('project' in lower_cn):
                    table_hits.append(
                        {
                            'table_id': table_id,
                            'table_name': table_name,
                            'table_name_cn': table_name_cn,
                            'hit_tokens': ['\u9879\u76ee'],
                            'row_count': int(t.get('row_count') or 0),
                        }
                    )

        field_hits = []
        table_name_map = {
            self._safe_str(t.get('table_id')): self._safe_str(t.get('table_name'))
            for t in (dataset.get('tables') or [])
        }
        for f in dataset.get('fields') or []:
            field_name = self._safe_str(f.get('field_name'))
            field_name_cn = self._safe_str(f.get('field_name_cn'))
            hit_tokens = [tk for tk in tokens if self._matches_token(field_name, tk) or self._matches_token(field_name_cn, tk)]
            if not hit_tokens:
                continue
            table_id = self._safe_str(f.get('table_id'))
            field_hits.append(
                {
                    'table_id': table_id,
                    'table_name': table_name_map.get(table_id, ''),
                    'field_name': field_name,
                    'field_name_cn': field_name_cn,
                    'data_type': self._safe_str(f.get('data_type')),
                    'hit_tokens': hit_tokens,
                }
            )

        table_hits.sort(key=lambda x: (len(x.get('hit_tokens') or []), x.get('row_count', 0)), reverse=True)
        field_hits.sort(key=lambda x: len(x.get('hit_tokens') or []), reverse=True)

        if explicit_table_tokens:
            def _is_explicit_table_hit(item):
                t_name = self._safe_str(item.get('table_name'))
                t_cn = self._safe_str(item.get('table_name_cn'))
                return any(
                    self._matches_token(t_name, tk) or self._matches_token(t_cn, tk)
                    for tk in explicit_table_tokens
                )

            explicit_table_hits = [x for x in table_hits if _is_explicit_table_hit(x)]
            if explicit_table_hits:
                explicit_table_ids = {
                    self._safe_str(x.get('table_id'))
                    for x in explicit_table_hits
                    if self._safe_str(x.get('table_id'))
                }
                table_hits = explicit_table_hits
                field_hits = [x for x in field_hits if self._safe_str(x.get('table_id')) in explicit_table_ids]

        if explicit_prefix_tokens:
            norm_prefixes = [self._normalize_table_token(x) for x in explicit_prefix_tokens if self._normalize_table_token(x)]
            def _is_prefix_hit(item):
                norm_name = self._normalize_table_token(self._safe_str(item.get('table_name')))
                return bool(norm_name and any(norm_name.startswith(pfx) for pfx in norm_prefixes))
            prefix_hits = [x for x in table_hits if _is_prefix_hit(x)]
            if prefix_hits:
                prefix_table_ids = {
                    self._safe_str(x.get('table_id'))
                    for x in prefix_hits
                    if self._safe_str(x.get('table_id'))
                }
                table_hits = prefix_hits
                field_hits = [x for x in field_hits if self._safe_str(x.get('table_id')) in prefix_table_ids]

        def _size_bucket(row_count):
            rc = int(row_count or 0)
            if rc >= 10_000_000:
                return '超大'
            if rc >= 1_000_000:
                return '大型'
            if rc >= 100_000:
                return '中型'
            if rc >= 10_000:
                return '小型'
            return '微型'

        size_stats = {}
        for hit in table_hits:
            b = _size_bucket(hit.get('row_count'))
            size_stats[b] = size_stats.get(b, 0) + 1

        return {
            'tokens': tokens,
            'table_hits': table_hits[:table_hit_limit],
            'field_hits': field_hits[:field_hit_limit],
            'table_hit_count': len(table_hits),
            'field_hit_count': len(field_hits),
            'has_evidence': bool(table_hits or field_hits),
            'explicit_table_tokens': explicit_table_tokens,
            'explicit_prefix_tokens': explicit_prefix_tokens,
            'intent': {
                'project_related': project_related,
                'size_related': size_related,
            },
            'size_stats': size_stats,
        }

    def _has_structured_probe_evidence(self, structured=None, payload=None, retrieval_pack=None):
        st = structured if isinstance(structured, dict) else {}
        pl = payload if isinstance(payload, dict) else {}
        rp = retrieval_pack if isinstance(retrieval_pack, dict) else {}
        if int(rp.get('picked_count') or 0) > 0:
            return True
        if len(pl.get('top_tables') or []) > 0:
            return True
        if len(pl.get('code_risks') or []) > 0:
            return True
        if len(pl.get('graph_edges') or []) > 0:
            return True
        if len(pl.get('field_distinct_samples') or []) > 0:
            return True
        if len(st.get('top_tables') or []) > 0:
            return True
        if len(st.get('uncertain_standard_matches') or []) > 0:
            return True
        metrics = st.get('metrics') if isinstance(st.get('metrics'), dict) else {}
        if int(metrics.get('table_count') or 0) > 0 or int(metrics.get('field_count') or 0) > 0:
            return True
        return False

    def _enrich_query_focused_for_llm(self, focused, *, structured=None, payload=None, retrieval_pack=None):
        base = dict(focused) if isinstance(focused, dict) else {}
        token_hit = bool(base.get('has_evidence'))
        probe_hit = self._has_structured_probe_evidence(structured, payload, retrieval_pack)
        base['token_match_has_evidence'] = token_hit
        base['probe_context_has_evidence'] = probe_hit
        base['has_evidence'] = bool(token_hit or probe_hit)
        return base

    def _llm_evidence_instruction(self):
        return (
            'The payloads / 结构化结果(JSON) block is identical to the task result detail structured object (same keys and probe data). '
            'You MUST analyze using that JSON; do not claim missing data when top_tables, metrics, graph, skill blocks, or query_focused exist there. '
            'Only when those structured sections are truly empty, state that no probe evidence was found and suggest better keywords. '
        )

    def _sanitize_llm_system_prompt(self, system_text):
        text = self._safe_str(system_text)
        if not text:
            return text
        patterns = [
            r'If query_focused\.has_evidence is false, explicitly say no direct evidence was found[^.]*\.\s*',
            r'If query_focused\.has_evidence is false, explicitly state no direct evidence[^.]*\.\s*',
        ]
        for pat in patterns:
            text = re.sub(pat, '', text, flags=re.IGNORECASE)
        return text.strip()

    def _user_prompt_includes_probe_context(self, user_text):
        t = self._safe_str(user_text).lower()
        markers = (
            '结构化结果(json)',
            'payloads（与任务结果详情',
            '"top_tables"',
            "'top_tables'",
            'query_focused',
        )
        return any(m in t for m in markers)

    def _clone_structured_for_llm_payload(self, structured):
        """Clone structured dict exactly as persisted to result.structured (pre-llm block)."""
        if not isinstance(structured, dict):
            return {}
        try:
            cloned = json.loads(self._json_dumps(structured, ensure_ascii=False))
        except Exception:
            cloned = dict(structured)
        if isinstance(cloned, dict):
            cloned.pop('llm', None)
        return cloned if isinstance(cloned, dict) else {}

    def _apply_query_focused_to_structured(self, structured, focused_view):
        if isinstance(structured, dict) and isinstance(focused_view, dict):
            structured['query_focused'] = focused_view

    def _build_llm_probe_context_appendix(
        self,
        *,
        ask_text,
        structured_payload,
        retrieval_pack=None,
    ):
        appendix = (
            '\n\n---\n'
            '结构化结果(JSON) / payloads（与任务结果详情中 structured 一致，必须据此分析）:\n'
            f'{json.dumps(structured_payload, ensure_ascii=False)}\n'
        )
        if isinstance(retrieval_pack, dict) and int(retrieval_pack.get('picked_count') or 0) > 0:
            appendix += (
                '\n\n检索证据包(运行时补充，不属于 structured 落库字段):\n'
                f'{json.dumps(retrieval_pack, ensure_ascii=False)}\n'
            )
        return appendix

    def _load_session_cached_scope(self, session_id, source_id):
        sid = self._safe_str(session_id)
        src = self._safe_str(source_id)
        if not sid or not src:
            return []
        session = AiAskSession.query.filter_by(session_id=sid).first()
        if not session:
            return []
        ctx = parse_json_field(getattr(session, 'context_json', None), {})
        if not isinstance(ctx, dict):
            return []
        scope_obj = ctx.get('cached_table_scope') if isinstance(ctx.get('cached_table_scope'), dict) else {}
        if not isinstance(scope_obj, dict):
            return []
        if self._safe_str(scope_obj.get('source_id')) != src:
            return []
        names = scope_obj.get('selected_table_names') if isinstance(scope_obj.get('selected_table_names'), list) else []
        out = []
        seen = set()
        for n in names:
            x = self._safe_str(n)
            if not x:
                continue
            k = x.lower()
            if k in seen:
                continue
            seen.add(k)
            out.append(x)
        return out

    def _save_session_cached_scope(self, session_id, source_id, selected_table_names):
        sid = self._safe_str(session_id)
        src = self._safe_str(source_id)
        if not sid or not src:
            return
        session = AiAskSession.query.filter_by(session_id=sid).first()
        if not session:
            return
        names = selected_table_names if isinstance(selected_table_names, list) else []
        cleaned = []
        seen = set()
        for n in names:
            x = self._safe_str(n)
            if not x:
                continue
            k = x.lower()
            if k in seen:
                continue
            seen.add(k)
            cleaned.append(x)
        ctx = parse_json_field(getattr(session, 'context_json', None), {})
        if not isinstance(ctx, dict):
            ctx = {}
        ctx['cached_table_scope'] = {
            'source_id': src,
            'selected_table_names': cleaned,
            'selected_table_count': len(cleaned),
            'updated_at': beijing_now().isoformat(),
        }
        session.context_json = self._json_dumps(ctx, ensure_ascii=False)
        session.updated_at = beijing_now()
        db.session.commit()

    def _is_specific_question(self, ask_text):
        tokens = self._extract_query_tokens(ask_text)
        return len([t for t in tokens if len(t) >= 2]) >= 2

    def _is_off_topic_answer(self, ask_text, answer_text, query_focused):
        text = self._as_text(answer_text).strip().lower()
        if not text:
            return True
        if not self._is_specific_question(ask_text):
            return False

        focused = query_focused if isinstance(query_focused, dict) else {}
        tokens = focused.get('tokens') if isinstance(focused.get('tokens'), list) else []
        table_hits = focused.get('table_hits') if isinstance(focused.get('table_hits'), list) else []

        token_hit = any(self._matches_token(text, tk) for tk in tokens[:10] if len(self._as_text(tk)) >= 2)
        table_hit = any(
            self._matches_token(text, item.get('table_name')) or self._matches_token(text, item.get('table_name_cn'))
            for item in table_hits[:8]
        )
        if token_hit or table_hit:
            return False

        generic_signals = (
            'analyzed',
            'relation edges',
            'asset classes',
            '\u8be5\u6570\u636e\u96c6\u5305\u542b',
            '\u5f20\u8868',
            '\u5b57\u6bb5',
            '\u6838\u5fc3\u4e1a\u52a1',
            '\u4f01\u4e1a\u767b\u8bb0',
            '\u884c\u653f\u8bb8\u53ef',
            '\u884c\u653f\u5904\u7f5a',
        )
        generic_count = sum(1 for s in generic_signals if s.lower() in text)
        return generic_count >= 2

    def _build_focus_fallback_answer(self, ask_text, built_result, skill_context=None):
        built = built_result if isinstance(built_result, dict) else {}
        structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        focused = structured.get('query_focused') if isinstance(structured.get('query_focused'), dict) else {}
        metrics = built.get('metrics') if isinstance(built.get('metrics'), dict) else {}
        skill_ctx = skill_context if isinstance(skill_context, dict) else {}
        skill_code = self._norm_skill_code(skill_ctx.get('skill_code'), default='general')
        skill_name = self._safe_str(skill_ctx.get('skill_name')) or self._skill_code_to_name(skill_code)

        tokens = focused.get('tokens') if isinstance(focused.get('tokens'), list) else []
        table_hits = focused.get('table_hits') if isinstance(focused.get('table_hits'), list) else []
        field_hits = focused.get('field_hits') if isinstance(focused.get('field_hits'), list) else []
        has_evidence = bool(focused.get('has_evidence'))
        intent = focused.get('intent') if isinstance(focused.get('intent'), dict) else {}
        size_stats = focused.get('size_stats') if isinstance(focused.get('size_stats'), dict) else {}

        if not has_evidence:
            token_text = '\u3001'.join(tokens[:8]) if tokens else '\uff08\u672a\u63d0\u53d6\u5230\u6709\u6548\u5173\u952e\u8bcd\uff09'
            summary = '\u672a\u5728\u5f53\u524d\u63a2\u67e5\u7ed3\u679c\u4e2d\u547d\u4e2d\u4e0e\u95ee\u9898\u76f4\u63a5\u76f8\u5173\u7684\u8868/\u5b57\u6bb5\u8bc1\u636e\u3002'
            markdown_lines = [
                '## \u95ee\u9898\u805a\u7126\u5206\u6790\uff08\u89c4\u5219\u56de\u9000\uff09',
                '',
                f"- \u4f60\u7684\u95ee\u9898\uff1a{self._as_text(ask_text)}",
                f"- \u5f53\u524dSkill\uff1a{skill_name}({skill_code})",
                f"- \u5173\u952e\u8bcd\uff1a{token_text}",
                '- \u7ed3\u8bba\uff1a\u672a\u627e\u5230\u76f4\u63a5\u547d\u4e2d\u7684\u8868\u540d\u6216\u5b57\u6bb5\u540d\u8bc1\u636e\u3002',
                f"- \u5f53\u524d\u6570\u636e\u8303\u56f4\uff1a{int(metrics.get('table_count') or 0)} \u5f20\u8868\uff0c{int(metrics.get('field_count') or 0)} \u4e2a\u5b57\u6bb5\u3002",
                '',
                '### \u5efa\u8bae',
                '1. \u5728\u95ee\u9898\u4e2d\u8865\u5145\u66f4\u5177\u4f53\u7684\u4e1a\u52a1\u8bcd\u6216\u8868/\u5b57\u6bb5\u5173\u952e\u8bcd\uff08\u4e2d\u6587/\u82f1\u6587/\u7f29\u5199\uff09\u3002',
                '2. \u82e5\u6709\u9644\u4ef6\u4e0a\u4e0b\u6587\uff0c\u8bf7\u5728\u95ee\u9898\u4e2d\u663e\u5f0f\u6307\u51fa\u8981\u5173\u8054\u7684\u4e3b\u9898\u8bcd\u3002',
                '3. \u53ef\u5148\u95ee\u201c\u5217\u51fa\u4e0eXXX\u76f8\u5173\u7684\u8868\u540d\u201d\uff0c\u518d\u8ffd\u95ee\u6df1\u5165\u5206\u6790\u3002',
            ]
            return {'summary': summary, 'markdown': '\n'.join(markdown_lines)}

        top_tables = table_hits[:12]
        top_fields = field_hits[:20]
        table_names = [self._safe_str(x.get('table_name_cn') or x.get('table_name')) for x in top_tables]
        table_names = [x for x in table_names if x]
        table_name_text = '\u3001'.join(table_names[:8]) if table_names else '\uff08\u65e0\uff09'

        size_hint = ''
        if intent.get('size_related') and size_stats:
            ordered = ['\u8d85\u5927', '\u5927\u578b', '\u4e2d\u578b', '\u5c0f\u578b', '\u5fae\u578b']
            parts = [f"{k}:{int(size_stats.get(k) or 0)}" for k in ordered if int(size_stats.get(k) or 0) > 0]
            if parts:
                size_hint = f"\uff1b\u6309\u6570\u636e\u91cf\u5206\u5e03\u4e3a {', '.join(parts)}"

        summary = (
            f"\u5df2\u547d\u4e2d\u4e0e\u95ee\u9898\u76f8\u5173\u7684 {int(focused.get('table_hit_count') or len(table_hits))} \u5f20\u8868\u3001"
            f"{int(focused.get('field_hit_count') or len(field_hits))} \u4e2a\u5b57\u6bb5\uff0c"
            f"\u4ee3\u8868\u8868\u5305\u62ec\uff1a{table_name_text}{size_hint}\u3002"
        )

        markdown_lines = [
            '## \u95ee\u9898\u805a\u7126\u5206\u6790\uff08\u89c4\u5219\u56de\u9000\uff09',
            '',
            f"- \u4f60\u7684\u95ee\u9898\uff1a{self._as_text(ask_text)}",
            f"- \u5f53\u524dSkill\uff1a{skill_name}({skill_code})",
            f"- \u547d\u4e2d\u5173\u952e\u8bcd\uff1a{'\u3001'.join(tokens[:10]) if tokens else '\uff08\u65e0\uff09'}",
            f"- \u547d\u4e2d\u8868\u6570\u91cf\uff1a{int(focused.get('table_hit_count') or len(table_hits))}",
            f"- \u547d\u4e2d\u5b57\u6bb5\u6570\u91cf\uff1a{int(focused.get('field_hit_count') or len(field_hits))}",
        ]
        if size_hint:
            markdown_lines.append(f"- \u89c4\u6a21\u89c6\u89d2\uff1a{size_hint.lstrip('\uff1b')}")

        markdown_lines.extend(['', '### \u76f8\u5173\u8868\uff08Top\uff09'])
        if top_tables:
            for item in top_tables:
                markdown_lines.append(
                    f"- {self._safe_str(item.get('table_name_cn') or item.get('table_name'))} "
                    f"(rows={int(item.get('row_count') or 0)}, hits={','.join(item.get('hit_tokens') or [])})"
                )
        else:
            markdown_lines.append('- \u65e0')

        markdown_lines.extend(['', '### \u76f8\u5173\u5b57\u6bb5\uff08Top\uff09'])
        if top_fields:
            for item in top_fields:
                markdown_lines.append(
                    f"- {self._safe_str(item.get('table_name'))}.{self._safe_str(item.get('field_name'))} "
                    f"(hits={','.join(item.get('hit_tokens') or [])})"
                )
        else:
            markdown_lines.append('- \u65e0')

        return {'summary': summary, 'markdown': '\n'.join(markdown_lines)}

    def _extract_llm_text_fallback(self, resp_json):
        if not isinstance(resp_json, dict):
            return ''
        pieces = []
        output_text = self._safe_str(resp_json.get('output_text'))
        if output_text:
            pieces.append(output_text)
        choices = resp_json.get('choices') if isinstance(resp_json.get('choices'), list) else []
        for ch in choices:
            if not isinstance(ch, dict):
                continue
            msg = ch.get('message') if isinstance(ch.get('message'), dict) else {}
            c = msg.get('content')
            if isinstance(c, str):
                pieces.append(c)
            elif isinstance(c, list):
                for part in c:
                    if isinstance(part, dict):
                        pieces.append(self._safe_str(part.get('text') or part.get('content')))
                    else:
                        pieces.append(self._safe_str(part))
            pieces.append(self._safe_str(ch.get('text')))
        output_arr = resp_json.get('output') if isinstance(resp_json.get('output'), list) else []
        for out_item in output_arr:
            if not isinstance(out_item, dict):
                continue
            oc = out_item.get('content')
            if isinstance(oc, list):
                for cc in oc:
                    if isinstance(cc, dict):
                        pieces.append(self._safe_str(cc.get('text') or cc.get('content')))
                    else:
                        pieces.append(self._safe_str(cc))
            else:
                pieces.append(self._safe_str(oc))
        return '\n'.join([self._safe_str(x) for x in pieces if self._safe_str(x)]).strip()

    def _is_llm_result_effective(self, ai_result):
        row = ai_result if isinstance(ai_result, dict) else {}
        st = self._safe_str(row.get('status')).upper()
        if st != 'SUCCESS':
            return False
        summary = self._safe_str(row.get('summary')).strip()
        markdown = self._safe_str(row.get('markdown')).strip()
        return bool(summary or markdown)

    def _ask_llm_summary(self, *, analysis_type, ask_text, dataset, structured, context_messages=None, task=None, run=None, attachment_context=None):
        self._emit_stream_progress('llm_prepare', {'analysis_type': self._safe_str(analysis_type)})
        if not self._ai_ready():
            return {
                'status': 'SKIPPED',
                'summary': '',
                'markdown': '',
                'model_name': 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': 'AI not configured',
                'response_format': self._ai_response_format,
                'payload_stats': {},
            }

        resolved_skill_code = self._norm_skill_code(
            (
                getattr(run, 'skill_code', None)
                if run is not None
                else (
                    getattr(task, 'skill_code', None)
                    if task is not None
                    else structured.get('skill_code')
                )
            ),
            default=self._analysis_type_to_skill_code(analysis_type) or 'general',
        )
        resolved_skill_context = {
            'skill_code': resolved_skill_code,
            'skill_name': self._skill_code_to_name(resolved_skill_code),
            'analysis_type': self._safe_str(analysis_type) or self._skill_code_to_analysis_type(resolved_skill_code) or 'general',
            'run_id': self._safe_str(getattr(run, 'run_id', '')) if run is not None else '',
            'result_id': '',
        }

        focused = self._build_query_focused_view(ask_text, dataset, structured)
        attachment_pack = self._build_attachment_retrieval_pack(
            ask_text=ask_text,
            attachment_context=attachment_context if isinstance(attachment_context, list) else [],
        )
        retrieval_pack = self._build_retrieval_evidence_pack(
            analysis_type=analysis_type,
            ask_text=ask_text,
            dataset=dataset,
            structured=structured,
            query_focused=focused,
            context_messages=context_messages if isinstance(context_messages, list) else [],
        )
        self._emit_stream_progress(
            'retrieval_update',
            {
                'picked_count': int((retrieval_pack or {}).get('picked_count') or 0),
                'used_tokens': int((retrieval_pack or {}).get('used_tokens') or 0),
                'budget_tokens': int((retrieval_pack or {}).get('budget_tokens') or 0),
                'type_breakdown': (retrieval_pack or {}).get('type_breakdown') if isinstance((retrieval_pack or {}).get('type_breakdown'), dict) else {},
            },
        )
        if task is not None:
            try:
                self._save_retrieval_hits(task=task, run=run, retrieval_pack=retrieval_pack, step_code='retrieve_evidence')
                self._append_agent_memory_block(
                    task_id=getattr(task, 'task_id', ''),
                    session_id=getattr(task, 'session_id', ''),
                    block_type='episodic',
                    block_scope='retrieval',
                    source_ref=self._safe_str(getattr(run, 'run_id', '')),
                    summary_text=f"retrieval picked={int((retrieval_pack or {}).get('picked_count') or 0)} used_tokens={int((retrieval_pack or {}).get('used_tokens') or 0)}",
                    content_obj=retrieval_pack,
                    tokens_est=int((retrieval_pack or {}).get('used_tokens') or 0),
                )
            except Exception as e:
                self._logger.warning('save retrieval runtime state failed: %s', e)
        focused_for_llm = self._enrich_query_focused_for_llm(
            focused,
            structured=structured,
            payload=structured if isinstance(structured, dict) else {},
            retrieval_pack=retrieval_pack,
        )
        self._apply_query_focused_to_structured(structured, focused_for_llm)
        llm_payload = self._clone_structured_for_llm_payload(structured)
        payload_text = self._json_dumps(llm_payload, ensure_ascii=False)
        structured_top_tables = (
            structured.get('top_tables') if isinstance(structured.get('top_tables'), list) else []
        )
        llm_top_tables = (
            llm_payload.get('top_tables') if isinstance(llm_payload.get('top_tables'), list) else []
        )
        graph_edges = (
            (llm_payload.get('graph') or {}).get('edges')
            if isinstance(llm_payload.get('graph'), dict)
            else []
        )
        payload_stats = {
            'payload_source': 'structured_full',
            'payload_chars': len(payload_text),
            'payload_keys_count': len(llm_payload.keys()) if isinstance(llm_payload, dict) else 0,
            'dialogue_context_messages': len(context_messages if isinstance(context_messages, list) else []),
            'top_tables_count': len(llm_top_tables),
            'graph_edges_count': len(graph_edges if isinstance(graph_edges, list) else []),
            'code_risks_count': len(llm_payload.get('uncertain_standard_matches') or []),
            'field_distinct_rows_count': len(llm_payload.get('field_distinct_samples') or []),
            'retrieval_chunks_count': int((retrieval_pack or {}).get('picked_count') or 0),
            'retrieval_used_tokens': int((retrieval_pack or {}).get('used_tokens') or 0),
            'attachment_chunks_count': int((attachment_pack or {}).get('picked_count') or 0),
            'attachment_total_chars': int((attachment_pack or {}).get('total_chars') or 0),
            'attachment_source_files_count': int((attachment_pack or {}).get('source_file_count') or 0),
            'structured_top_tables_count': len(structured_top_tables),
            'llm_payload_matches_structured': payload_text == self._json_dumps(
                self._clone_structured_for_llm_payload(structured),
                ensure_ascii=False,
            ),
            'query_focused_has_evidence': bool(focused_for_llm.get('has_evidence')),
            'query_focused_token_match_has_evidence': bool(focused_for_llm.get('token_match_has_evidence')),
            'query_focused_probe_context_has_evidence': bool(focused_for_llm.get('probe_context_has_evidence')),
            'query_focused_table_hits': int(focused.get('table_hit_count') or 0),
            'query_focused_field_hits': int(focused.get('field_hit_count') or 0),
            'query_tokens_sample': (
                focused.get('tokens')[:12]
                if isinstance(focused.get('tokens'), list)
                else []
            ),
            'has_field_catalog_in_llm_payload': bool(llm_payload.get('field_catalog')),
            'field_catalog_count': len(llm_payload.get('field_catalog') or []),
            'field_catalog_meta': (
                llm_payload.get('field_catalog_meta')
                if isinstance(llm_payload.get('field_catalog_meta'), dict)
                else {}
            ),
        }

        if self._ai_response_format == 'json':
            default_system_prompt = (
                'You are an expert data-governance AI assistant. '
                'Answer the user question using provided probe results only, and respect multi-turn context. '
                'Prioritize query_focused evidence and avoid unrelated broad summaries. '
                f"Current skill scope: {self._safe_str(resolved_skill_context.get('skill_code'))}({self._safe_str(resolved_skill_context.get('skill_name'))}). "
                f"{self._build_skill_scope_prompt_hint(resolved_skill_code)} "
                f"{self._llm_evidence_instruction()} "
                'Never fabricate table names/field names/metrics; all claims must be traceable to fields in the structured JSON payloads. '
                'Return strict JSON only with keys: summary, markdown, confidence, rationale_points. '
                'summary: one concise paragraph in Chinese; markdown: detailed Chinese answer in markdown. '
                'If attachment_retrieval.picked_chunks is present, treat it as high-priority evidence.'
            )
            default_user_prompt = (
                'User question:\n'
                f"{self._as_text(ask_text)}\n\n"
                '结构化结果(JSON) / payloads（与任务结果详情 structured 完全一致）:\n'
                f"{json.dumps(llm_payload, ensure_ascii=False)}\n\n"
                'Return JSON only.'
            )
        else:
            default_system_prompt = (
                'You are an expert data-governance AI assistant. '
                'Answer the user question using provided probe results only, and respect multi-turn context. '
                'Prioritize query_focused evidence and avoid unrelated broad summaries. '
                f"Current skill scope: {self._safe_str(resolved_skill_context.get('skill_code'))}({self._safe_str(resolved_skill_context.get('skill_name'))}). "
                f"{self._build_skill_scope_prompt_hint(resolved_skill_code)} "
                f"{self._llm_evidence_instruction()} "
                'Never fabricate table names/field names/metrics; all claims must be traceable to fields in the structured JSON payloads. '
                'Return Chinese Markdown only, do not return JSON. '
                'Structure: ##结论摘要, ##关键证据, ##分析过程, ##建议动作. '
                'Markdown output rules: '
                '1) Use #/##/### headings only, never HTML heading tags; '
                '2) Use "-" for unordered list and "1." for ordered list; '
                '3) Paragraphs must be separated by one blank line; '
                '4) Code block must always be fenced by triple backticks with explicit language, e.g. ```sql; '
                '5) Table must include header and separator line (|---|---|); '
                '6) Use **text** for bold and *text* for italic, never HTML <b>/<i>; '
                '7) Never output half-open markdown syntax. '
                'If attachment_retrieval.picked_chunks is present, you must优先引用其内容进行结论。'
            )
            default_user_prompt = (
                'User question:\n'
                f"{self._as_text(ask_text)}\n\n"
                '结构化结果(JSON) / payloads（与任务结果详情 structured 完全一致）:\n'
                f"{json.dumps(llm_payload, ensure_ascii=False)}\n\n"
                'Return Markdown only.'
            )

        runtime = self._load_runtime_asset(
            'ai_ask_chat_analyst',
            default_system_prompt=default_system_prompt,
            default_user_prompt=default_user_prompt,
            template_vars={
                'ask_text': self._as_text(ask_text),
                'payload_json': llm_payload,
                'payloads': llm_payload,
                'structured': llm_payload,
                'analysis_type': analysis_type,
            },
            default_max_tokens=self._ai_max_tokens,
            default_timeout_sec=self._ai_timeout_sec,
            default_response_format=self._ai_response_format,
        )
        if not bool(runtime.get('enabled')):
            return {
                'status': 'DISABLED',
                'summary': '',
                'markdown': '',
                'model_name': self._ai_model or 'rule+stats-engine',
                'tokens_input': 0,
                'tokens_output': 0,
                'error': 'Agent disabled by configuration',
                'response_format': self._ai_response_format,
                'payload_stats': payload_stats,
            }

        prompt_messages = [
            {'role': 'system', 'content': self._safe_str(runtime.get('system_prompt')) or default_system_prompt},
            {'role': 'user', 'content': self._safe_str(runtime.get('user_prompt')) or default_user_prompt},
        ]
        sanitized_system = self._sanitize_llm_system_prompt(prompt_messages[0]['content'])
        evidence_instruction = self._llm_evidence_instruction()
        if evidence_instruction and evidence_instruction not in sanitized_system:
            sanitized_system = f"{sanitized_system.rstrip()} {evidence_instruction}"
        prompt_messages[0]['content'] = sanitized_system

        final_user = prompt_messages[1]['content']
        probe_appendix_applied = False
        if not self._user_prompt_includes_probe_context(final_user):
            final_user = (
                f"{final_user.rstrip()}"
                f"{self._build_llm_probe_context_appendix(ask_text=ask_text, structured_payload=llm_payload, retrieval_pack=retrieval_pack)}"
            )
            probe_appendix_applied = True
        prompt_messages[1]['content'] = final_user

        final_system = prompt_messages[0]['content']
        payload_stats['prompt_source'] = self._safe_str(runtime.get('source')) or 'fallback'
        payload_stats['prompt_has_unreplaced_placeholder'] = (
            '{{' in final_system or '{{' in final_user
        )
        payload_stats['prompt_user_chars'] = len(final_user)
        payload_stats['prompt_mentions_payload_json'] = 'payload_json' in final_user.lower()
        payload_stats['prompt_mentions_payloads_word'] = bool(
            re.search(r'\bpayloads\b', final_user, flags=re.IGNORECASE)
        )
        payload_stats['probe_context_appended'] = probe_appendix_applied
        payload_stats['system_no_evidence_rule_removed'] = 'has_evidence is false' not in final_system.lower()

        retry_count = max(1, self._safe_int(runtime.get('retry'), 1))
        last_error_text = ''
        last_ai_result = None
        thinking_enabled = True
        if task is not None:
            task_input = parse_json_field(getattr(task, 'input_json', None), {})
            if isinstance(task_input, dict):
                thinking_enabled = self._parse_thinking_enabled_from_payload(task_input)
        llm_model_name = self._safe_str(runtime.get('model')) or self._ai_model
        thinking_extra, thinking_temperature = self._build_kimi_thinking_extra(
            llm_model_name,
            thinking_enabled=thinking_enabled,
        )
        llm_temperature = (
            float(thinking_temperature)
            if thinking_temperature is not None
            else float(self._ai_temperature)
        )
        llm_extra_payload = {
            'model': llm_model_name,
            'max_tokens': int(runtime.get('max_tokens') or self._ai_max_tokens),
        }
        if thinking_extra:
            llm_extra_payload.update(thinking_extra)

        for attempt in range(retry_count):
            self._emit_stream_progress(
                'llm_request',
                {
                    'attempt': int(attempt + 1),
                    'retry_total': int(retry_count),
                    'timeout_sec': int(runtime.get('timeout_sec') or self._ai_timeout_sec),
                    'payload_chars': int(payload_stats.get('payload_chars') or 0),
                },
            )
            stream_partial_chunks = []
            stream_reasoning_chunks = []
            try:
                stream_emit_fn = getattr(self._stream_emit_local, 'emit_fn', None)
                if callable(stream_emit_fn) and self._call_openai_chat_stream is not None:
                    def _capture_and_emit_delta(delta, delta_kind='content'):
                        text = '' if delta is None else str(delta)
                        kind = self._safe_str(delta_kind).strip().lower() or 'content'
                        if kind not in ('reasoning', 'content'):
                            kind = 'content'
                        if text != '':
                            if not stream_partial_chunks and not stream_reasoning_chunks:
                                self._emit_stream_progress('llm_first_token', {'attempt': int(attempt + 1)})
                            if kind == 'reasoning':
                                stream_reasoning_chunks.append(text)
                            else:
                                stream_partial_chunks.append(text)
                            self._emit_stream_delta(text, kind)
                    content, resp_json = self._call_openai_chat_stream(
                        prompt_messages,
                        timeout_sec=int(runtime.get('timeout_sec') or self._ai_timeout_sec),
                        temperature=llm_temperature,
                        extra_payload=llm_extra_payload,
                        on_delta_fn=_capture_and_emit_delta,
                    )
                else:
                    content, resp_json = self._call_openai_chat(
                        prompt_messages,
                        timeout_sec=int(runtime.get('timeout_sec') or self._ai_timeout_sec),
                        temperature=llm_temperature,
                        extra_payload=llm_extra_payload,
                    )
            except Exception as call_exc:
                self._emit_stream_progress(
                    'llm_error',
                    {'attempt': int(attempt + 1), 'message': self._safe_str(call_exc)[:500]},
                )
                partial_markdown = ''.join(stream_partial_chunks)
                if partial_markdown.strip():
                    partial_summary = self._extract_markdown_summary(partial_markdown)
                    if not partial_summary:
                        partial_summary = partial_markdown[: self._ai_summary_max_chars]
                    if len(partial_summary) > self._ai_summary_max_chars:
                        partial_summary = partial_summary[: self._ai_summary_max_chars]
                    if len(partial_markdown) > self._ai_markdown_max_chars:
                        partial_markdown = partial_markdown[: self._ai_markdown_max_chars]
                    return {
                        'status': 'DEGRADED',
                        'summary': partial_summary,
                        'markdown': partial_markdown,
                        'model_name': self._safe_str(runtime.get('model')) or self._ai_model or 'ai-model',
                        'tokens_input': 0,
                        'tokens_output': 0,
                        'error': f"stream interrupted after partial output: {self._safe_str(call_exc)[:500]}",
                        'response_format': 'markdown',
                        'agent_code': 'ai_ask_chat_analyst',
                        'prompt_source': self._safe_str(runtime.get('source')) or 'fallback',
                        'payload_stats': payload_stats,
                    }
                last_error_text = self._safe_str(call_exc)[:500]
                last_ai_result = {
                    'status': 'FAILED',
                    'summary': '',
                    'markdown': '',
                    'model_name': self._safe_str(runtime.get('model')) or self._ai_model or 'ai-model',
                    'tokens_input': 0,
                    'tokens_output': 0,
                    'error': last_error_text,
                    'response_format': self._ai_response_format,
                    'agent_code': 'ai_ask_chat_analyst',
                    'prompt_source': self._safe_str(runtime.get('source')) or 'fallback',
                    'payload_stats': payload_stats,
                }
                continue

            parsed = self._parse_json_from_text(content)
            summary = ''
            markdown = ''
            response_format = self._ai_response_format

            if isinstance(parsed, dict) and (parsed.get('summary') or parsed.get('markdown')):
                response_format = 'json'
                summary = self._safe_str(parsed.get('summary'))
                markdown = self._safe_str(parsed.get('markdown'))
                if not summary and markdown:
                    summary = self._extract_markdown_summary(markdown)
                if not markdown:
                    markdown = summary
            else:
                response_format = 'markdown'
                markdown = self._safe_str(content)
                if not markdown:
                    markdown = self._extract_llm_text_fallback(resp_json)
                summary = self._extract_markdown_summary(markdown)
                if not summary and markdown:
                    summary = markdown[: self._ai_summary_max_chars]
                if not markdown and summary:
                    markdown = summary

            if len(summary) > self._ai_summary_max_chars:
                summary = summary[: self._ai_summary_max_chars]
            if len(markdown) > self._ai_markdown_max_chars:
                markdown = markdown[: self._ai_markdown_max_chars]
            reasoning_markdown = ''.join(stream_reasoning_chunks).strip()
            if not reasoning_markdown and isinstance(resp_json, dict):
                reasoning_markdown = self._safe_str(resp_json.get('reasoning_content')).strip()
            if not self._safe_str(markdown).strip() and reasoning_markdown:
                markdown = reasoning_markdown
            if not self._safe_str(summary).strip() and markdown:
                summary = self._extract_markdown_summary(markdown) or markdown[: self._ai_summary_max_chars]
            if len(reasoning_markdown) > self._ai_markdown_max_chars:
                reasoning_markdown = reasoning_markdown[: self._ai_markdown_max_chars]
            if len(summary) > self._ai_summary_max_chars:
                summary = summary[: self._ai_summary_max_chars]
            if len(markdown) > self._ai_markdown_max_chars:
                markdown = markdown[: self._ai_markdown_max_chars]
            ti, to = self._extract_token_usage(resp_json)
            model_name = self._safe_str(
                (resp_json.get('model') if isinstance(resp_json, dict) else '') or self._ai_model or 'ai-model'
            )
            curr = {
                'status': 'SUCCESS',
                'summary': summary,
                'markdown': markdown,
                'reasoning_markdown': reasoning_markdown,
                'model_name': model_name,
                'tokens_input': ti,
                'tokens_output': to,
                'error': '',
                'response_format': response_format,
                'agent_code': 'ai_ask_chat_analyst',
                'prompt_source': self._safe_str(runtime.get('source')) or 'fallback',
                'payload_stats': payload_stats,
            }
            last_ai_result = curr
            if self._is_llm_result_effective(curr):
                self._emit_stream_progress(
                    'llm_done',
                    {
                        'attempt': int(attempt + 1),
                        'tokens_input': int(ti or 0),
                        'tokens_output': int(to or 0),
                    },
                )
                return curr
            last_error_text = 'LLM returned empty summary/markdown.'
            last_ai_result = {
                **curr,
                'status': 'FAILED',
                'error': last_error_text,
            }

        return last_ai_result or {
            'status': 'FAILED',
            'summary': '',
            'markdown': '',
            'model_name': self._safe_str(runtime.get('model')) or self._ai_model or 'ai-model',
            'tokens_input': 0,
            'tokens_output': 0,
            'error': last_error_text or 'LLM request failed.',
            'response_format': self._ai_response_format,
            'agent_code': 'ai_ask_chat_analyst',
            'prompt_source': self._safe_str(runtime.get('source')) or 'fallback',
            'payload_stats': payload_stats,
        }

    def _build_context_dataset(self, source_id, analysis_type='general', related_table_names=None):
        data = {
            'source_id': source_id,
            'tables': [],
            'fields': [],
            'quality': [],
            'sensitive': [],
            'code_fields': [],
            'table_level': [],
        }
        if not source_id:
            return data
        source_obj = DataSource.query.get(source_id)
        source_type = self._safe_str(source_obj.source_type if source_obj else '').upper()

        tables_all = DataSourceTable.query.filter_by(source_id=source_id).order_by(DataSourceTable.table_name.asc()).all()
        # IMPORTANT:
        # - related_table_names is None: no explicit scope provided, allow full-table dataset.
        # - related_table_names is []: explicit scope computed but no table matched, keep dataset empty.
        scoped_names = [self._safe_str(x) for x in (related_table_names if related_table_names is not None else []) if self._safe_str(x)]
        scoped_name_set = {x.lower() for x in scoped_names}
        if related_table_names is None:
            tables = list(tables_all)
        elif scoped_name_set:
            tables = [t for t in tables_all if self._safe_str(t.table_name).lower() in scoped_name_set]
        else:
            tables = []
        table_ids = [t.table_id for t in tables]
        table_names = [self._safe_str(t.table_name) for t in tables]
        table_name_to_id = {self._safe_str(t.table_name): self._safe_str(t.table_id) for t in tables}
        field_type_map = {}
        field_cn_map = {}

        data['tables'] = [
            {
                'table_id': t.table_id,
                'table_name': t.table_name,
                'table_name_cn': t.table_name_cn,
                'schema_name': t.schema_name,
                'row_count': int(t.row_count or 0),
            }
            for t in tables
        ]

        analysis_type_norm = self._safe_str(analysis_type).lower()
        need_quality_sensitive = analysis_type_norm in ('general', 'asset')
        need_distinct_samples = analysis_type_norm in ('code', 'relation', 'relationship')
        need_table_level = analysis_type_norm in ('general', 'asset')

        if table_ids:
            field_rows = (
                DataSourceField.query
                .filter(DataSourceField.source_id == source_id)
                .filter(DataSourceField.table_id.in_(table_ids))
                .order_by(DataSourceField.table_id.asc(), DataSourceField.position.asc(), DataSourceField.field_id.asc())
                .all()
            )
            data['fields'] = [
                self._field_row_to_dataset_dict(r, source_type)
                for r in field_rows
            ]
            field_type_map = {
                (self._safe_str(x.get('table_id')), self._safe_str(x.get('field_name')).lower()): self._safe_str(x.get('data_type'))
                for x in data['fields']
                if self._safe_str(x.get('table_id')) and self._safe_str(x.get('field_name'))
            }
            field_cn_map = {
                (self._safe_str(x.get('table_id')), self._safe_str(x.get('field_name')).lower()): self._safe_str(x.get('field_name_cn'))
                for x in data['fields']
                if self._safe_str(x.get('table_id')) and self._safe_str(x.get('field_name'))
            }

            if need_quality_sensitive:
                quality_rows = (
                    DataQualityResult.query
                    .filter(DataQualityResult.source_id == source_id)
                    .filter(DataQualityResult.table_id.in_(table_ids))
                    .all()
                )
                sensitive_rows = (
                    SensitiveFieldDetection.query
                    .filter(SensitiveFieldDetection.source_id == source_id)
                    .filter(SensitiveFieldDetection.table_id.in_(table_ids))
                    .all()
                )

                data['quality'] = [
                    {
                        'table_id': r.table_id,
                        'table_name': r.table_name,
                        'field_name': r.field_name,
                        'data_type': field_type_map.get((self._safe_str(r.table_id), self._safe_str(r.field_name).lower()), ''),
                        'completeness_rate': float(r.completeness_rate or 0),
                        'uniqueness_rate': float(r.uniqueness_rate or 0),
                        'validity_rate': float(r.validity_rate or 0),
                    }
                    for r in quality_rows
                ]
                data['sensitive'] = [
                    {
                        'table_id': r.table_id,
                        'table_name': r.table_name,
                        'field_name': r.field_name,
                        'data_type': field_type_map.get((self._safe_str(r.table_id), self._safe_str(r.field_name).lower()), ''),
                        'sensitive_type': r.sensitive_type,
                        'sensitive_level': r.sensitive_level,
                        'total_score': float(r.total_score or 0),
                    }
                    for r in sensitive_rows
                ]

            # Optional heavy context: field distinct samples from code_field_enum_values.
            # Enabled by runtime config on ai_ask_chat_analyst.
            runtime = self._load_runtime_asset('ai_ask_chat_analyst')
            runtime_cfg = runtime.get('runtime_config') if isinstance(runtime.get('runtime_config'), dict) else {}
            if not isinstance(runtime_cfg, dict):
                runtime_cfg = {}
            include_samples = bool(runtime_cfg.get('include_distinct_samples', False)) and need_distinct_samples
            if include_samples:
                try:
                    per_field_limit = int(runtime_cfg.get('distinct_samples_per_field') or 5)
                except Exception:
                    per_field_limit = 5
                per_field_limit = max(1, min(per_field_limit, 100))

                def _norm_table_name(name):
                    text = self._safe_str(name).strip()
                    if not text:
                        return ''
                    text = text.replace('"', '').replace('`', '').replace('[', '').replace(']', '')
                    text = text.lower()
                    if '.' in text:
                        text = text.split('.')[-1]
                    return text

                normalized_source_table_names = {_norm_table_name(t) for t in table_names if self._safe_str(t)}
                normalized_source_table_names.discard('')
                code_rows = (
                    CodeFieldProbeResult.query
                    .filter(CodeFieldProbeResult.table_name.in_([t for t in table_names if t]))
                    .order_by(CodeFieldProbeResult.probed_at.desc(), CodeFieldProbeResult.id.desc())
                    .limit(5000)
                    .all()
                )
                if not code_rows and normalized_source_table_names:
                    # Fallback: table names may differ by schema/case/quotes between probe sources.
                    fallback_rows = (
                        CodeFieldProbeResult.query
                        .order_by(CodeFieldProbeResult.probed_at.desc(), CodeFieldProbeResult.id.desc())
                        .limit(20000)
                        .all()
                    )
                    code_rows = [
                        row for row in fallback_rows
                        if _norm_table_name(getattr(row, 'table_name', '')) in normalized_source_table_names
                    ]
                latest_by_field = {}
                for row in code_rows:
                    table_name = self._safe_str(row.table_name)
                    field_name = self._safe_str(row.field_name)
                    if not table_name or not field_name:
                        continue
                    key = (table_name.lower(), field_name.lower())
                    if key not in latest_by_field:
                        latest_by_field[key] = row

                result_ids = [int(r.id) for r in latest_by_field.values() if getattr(r, 'id', None)]
                enum_map = {}
                if result_ids:
                    enum_rows = (
                        CodeFieldEnumValue.query
                        .filter(CodeFieldEnumValue.result_id.in_(result_ids))
                        .order_by(
                            CodeFieldEnumValue.result_id.asc(),
                            CodeFieldEnumValue.value_frequency.desc().nullslast(),
                            CodeFieldEnumValue.value_count.desc().nullslast(),
                            CodeFieldEnumValue.id.asc(),
                        )
                        .limit(50000)
                        .all()
                    )
                    for item in enum_rows:
                        rid = int(item.result_id or 0)
                        if not rid:
                            continue
                        enum_map.setdefault(rid, []).append(self._safe_str(item.enum_value))

                sample_rows = []
                for (tbl_l, fld_l), code_row in latest_by_field.items():
                    rid = int(getattr(code_row, 'id', 0) or 0)
                    values = enum_map.get(rid, [])
                    uniq = []
                    seen = set()
                    for v in values:
                        sv = self._safe_str(v)
                        if not sv or sv in seen:
                            continue
                        seen.add(sv)
                        uniq.append(sv)
                        if len(uniq) >= per_field_limit:
                            break
                    if not uniq:
                        continue
                    table_name = self._safe_str(code_row.table_name)
                    table_id = table_name_to_id.get(table_name, '')
                    field_name = self._safe_str(code_row.field_name)
                    field_cn = field_cn_map.get((table_id, field_name.lower()), '')
                    data_type = field_type_map.get((table_id, field_name.lower()), '')
                    sample_rows.append(
                        {
                            'table_id': table_id,
                            'table_name': table_name,
                            'field_name': field_name,
                            'field_name_en': field_name,
                            'field_name_cn': field_cn,
                            'data_type': data_type,
                            'distinct_samples': uniq,
                        }
                    )
                data['field_distinct_samples'] = sample_rows

        code_query = (
            db.session.query(CodeFieldProbeResult, DataSourceTable)
            .outerjoin(DataSourceTable, and_(
                DataSourceTable.source_id == source_id,
                DataSourceTable.table_name == CodeFieldProbeResult.table_name,
            ))
        )
        if table_names:
            code_query = code_query.filter(CodeFieldProbeResult.table_name.in_(table_names))
        else:
            code_query = code_query.filter(CodeFieldProbeResult.id < 0)
        code_rows = code_query.order_by(CodeFieldProbeResult.probed_at.desc(), CodeFieldProbeResult.id.desc()).limit(5000).all()

        data['code_fields'] = []
        for row, table_meta in code_rows:
            table_id = table_meta.table_id if table_meta else None
            if table_ids and table_id and table_id not in table_ids:
                continue
            table_name = self._safe_str(row.table_name)
            table_id_safe = self._safe_str(table_id) or self._safe_str(table_name_to_id.get(table_name))
            field_name_safe = self._safe_str(row.field_name)
            data_type = ''
            if table_id_safe and field_name_safe:
                data_type = field_type_map.get((table_id_safe, field_name_safe.lower()), '')
            data['code_fields'].append(
                {
                    'table_id': table_id_safe or table_id,
                    'table_name': table_name,
                    'field_name': field_name_safe,
                    'data_type': data_type,
                    'probe_result': row.probe_result,
                    'result_sub_type': row.result_sub_type,
                    'standard_code_match': parse_json_field(row.standard_code_match, {}),
                }
            )

        if need_table_level:
            tl_query = TableLevelProbeResult.query.filter(TableLevelProbeResult.source_id == source_id)
            if table_ids:
                tl_query = tl_query.filter(TableLevelProbeResult.table_id.in_(table_ids))
            else:
                tl_query = tl_query.filter(TableLevelProbeResult.id < 0)
            tl_rows = tl_query.all()
            data['table_level'] = [
                {
                    'table_id': r.table_id,
                    'table_name': r.table_name,
                    'final_table_type': r.final_table_type,
                    'final_business_tags': parse_json_field(r.final_business_tags, []),
                    'lifecycle_stage_full': r.lifecycle_stage_full,
                    'sensitive_field_count': int(r.sensitive_field_count or 0),
                    'code_field_count': int(r.code_field_count or 0),
                    'analysis_report_status': r.analysis_report_status,
                }
                for r in tl_rows
            ]

        return data

    def _field_row_to_dataset_dict(self, row, source_type=''):
        return {
            'field_id': row.field_id,
            'table_id': row.table_id,
            'field_name': row.field_name,
            'field_name_en': row.field_name,
            'field_name_cn': row.field_name_cn,
            'data_type': self._normalize_payload_data_type(source_type, row.data_type),
            'is_primary_key': bool(row.is_primary_key),
            'is_nullable': bool(row.is_nullable),
            'position': int(row.position or 0),
        }

    def _build_fields_by_table_id(self, fields):
        grouped = {}
        for row in fields or []:
            if not isinstance(row, dict):
                continue
            table_id = self._safe_str(row.get('table_id'))
            if not table_id:
                continue
            grouped.setdefault(table_id, []).append(row)
        for table_id in grouped:
            grouped[table_id].sort(
                key=lambda x: (
                    int(x.get('position') or 0),
                    self._safe_str(x.get('field_name')).lower(),
                    self._safe_str(x.get('field_id')),
                ),
            )
        return grouped

    def _build_field_count_map(self, fields):
        by_table = {}
        for row in fields:
            table_id = self._safe_str(row.get('table_id'))
            if not table_id:
                continue
            by_table[table_id] = by_table.get(table_id, 0) + 1
        return by_table

    def _build_sensitivity_map(self, sensitive_rows):
        by_table = {}
        for row in sensitive_rows:
            table_id = self._safe_str(row.get('table_id'))
            if not table_id:
                continue
            by_table[table_id] = max(by_table.get(table_id, 0.0), float(row.get('total_score') or 0.0))
        return by_table

    def _build_code_match_alerts(self, code_rows):
        alerts = []
        for row in code_rows:
            match = row.get('standard_code_match') if isinstance(row.get('standard_code_match'), dict) else {}
            if not match:
                continue
            semantic = match.get('semantic_recheck') if isinstance(match.get('semantic_recheck'), dict) else {}
            verdict = self._safe_str(semantic.get('verdict')).upper()
            if verdict != 'UNCERTAIN':
                continue
            alerts.append(
                {
                    'table_name': self._safe_str(row.get('table_name')),
                    'field_name': self._safe_str(row.get('field_name')),
                    'matched_table': self._safe_str(match.get('matched_table')),
                    'match_rate': float(match.get('match_rate') or 0),
                    'semantic_confidence': float(semantic.get('confidence') or 0),
                    'semantic_reason': self._safe_str(semantic.get('reason')),
                }
            )
        alerts.sort(key=lambda x: (x.get('match_rate', 0), x.get('semantic_confidence', 0)), reverse=True)
        return alerts[:20]

    def _build_relation_graph(self, tables, fields):
        nodes = []
        edges = []
        table_id_set = set()

        for t in tables:
            table_id = self._safe_str(t.get('table_id'))
            table_name = self._safe_str(t.get('table_name'))
            if not table_id or not table_name:
                continue
            table_id_set.add(table_id)
            nodes.append(
                {
                    'id': table_id,
                    'label': table_name,
                    'label_cn': self._safe_str(t.get('table_name_cn')),
                    'type': 'table',
                }
            )

        field_by_table = {}
        for f in fields:
            table_id = self._safe_str(f.get('table_id'))
            if table_id not in table_id_set:
                continue
            field_by_table.setdefault(table_id, []).append(f)

        for src_table_id, row_list in field_by_table.items():
            for row in row_list:
                field_name = self._safe_str(row.get('field_name')).lower()
                if not field_name or not field_name.endswith('_id'):
                    continue
                prefix = field_name[:-3]
                if not prefix:
                    continue

                dst_table_id = ''
                for t in tables:
                    table_name = self._safe_str(t.get('table_name')).lower()
                    if table_name == prefix or table_name.endswith('_' + prefix) or table_name.startswith(prefix + '_'):
                        dst_table_id = self._safe_str(t.get('table_id'))
                        break
                if not dst_table_id or dst_table_id == src_table_id:
                    continue

                edges.append(
                    {
                        'source': src_table_id,
                        'target': dst_table_id,
                        'label': self._safe_str(row.get('field_name')),
                        'type': 'fk_guess',
                        'score': 0.75,
                    }
                )

        dedup = {}
        for e in edges:
            key = (e['source'], e['target'], e['label'])
            if key in dedup:
                continue
            dedup[key] = e

        return {
            'nodes': nodes,
            'edges': list(dedup.values())[:300],
        }

    def _normalize_field_token(self, value):
        text = self._safe_str(value).strip().lower()
        if not text:
            return ''
        return ''.join(ch for ch in text if ch.isalnum() or '\u4e00' <= ch <= '\u9fff')

    def _build_synonym_clusters(self, fields, tables):
        table_name_map = {
            self._safe_str(t.get('table_id')): self._safe_str(t.get('table_name'))
            for t in (tables or [])
        }
        groups = {}

        for row in fields or []:
            table_id = self._safe_str(row.get('table_id'))
            if not table_id:
                continue
            field_name = self._safe_str(row.get('field_name'))
            field_name_cn = self._safe_str(row.get('field_name_cn'))
            data_type = self._safe_str(row.get('data_type'))

            key_candidates = []
            cn_key = self._normalize_field_token(field_name_cn)
            en_key = self._normalize_field_token(field_name)
            if cn_key and len(cn_key) >= 2:
                key_candidates.append(f'cn:{cn_key}')
            if en_key and len(en_key) >= 3:
                key_candidates.append(f'en:{en_key}')

            if not key_candidates:
                continue

            entry = {
                'table_id': table_id,
                'table_name': table_name_map.get(table_id, ''),
                'field_name': field_name,
                'field_name_cn': field_name_cn,
                'data_type': data_type,
            }
            for key in key_candidates:
                groups.setdefault(key, []).append(entry)

        clusters = []
        for key, rows in groups.items():
            uniq = {}
            for item in rows:
                uniq[(item['table_id'], item['field_name'])] = item
            items = list(uniq.values())
            table_ids = {x['table_id'] for x in items if x.get('table_id')}
            if len(items) < 2 or len(table_ids) < 2:
                continue

            display_name = next(
                (
                    self._safe_str(x.get('field_name_cn') or x.get('field_name'))
                    for x in items
                    if self._safe_str(x.get('field_name_cn') or x.get('field_name'))
                ),
                key,
            )
            clusters.append(
                {
                    'cluster_key': key,
                    'display_name': display_name,
                    'table_count': len(table_ids),
                    'field_count': len(items),
                    'fields': items[:40],
                }
            )

        clusters.sort(key=lambda x: (x.get('table_count', 0), x.get('field_count', 0)), reverse=True)
        return clusters[:30]

    def _build_asset_classification(self, top_tables, table_level_rows):
        tl_map = {
            self._safe_str(x.get('table_id')): x
            for x in (table_level_rows or [])
            if self._safe_str(x.get('table_id'))
        }
        buckets = {}

        for table in top_tables or []:
            table_id = self._safe_str(table.get('table_id'))
            table_name = self._safe_str(table.get('table_name'))
            if not table_id or not table_name:
                continue
            tl = tl_map.get(table_id, {})
            score = float(table.get('sensitivity_peak_score') or 0.0)
            sensitive_count = int(tl.get('sensitive_field_count') or 0)
            code_count = int(tl.get('code_field_count') or 0)
            table_type = self._safe_str(tl.get('final_table_type'))
            lifecycle = self._safe_str(tl.get('lifecycle_stage_full'))

            if score >= 80 or sensitive_count >= 3:
                class_name = '\u6838\u5fc3\u654f\u611f\u8d44\u4ea7'
                reason = '\u654f\u611f\u5b57\u6bb5\u8f83\u591a\u6216\u654f\u611f\u8bc4\u5206\u8f83\u9ad8\uff0c\u5efa\u8bae\u4f18\u5148\u7eb3\u5165\u5206\u7ea7\u4fdd\u62a4\u4e0e\u8bbf\u95ee\u5ba1\u8ba1\u3002'
            elif ('\u4e3b\u6570\u636e' in table_type) or ('\u6838\u5fc3' in table_type) or ('\u751f\u4ea7' in lifecycle):
                class_name = '\u6838\u5fc3\u4e1a\u52a1\u8d44\u4ea7'
                reason = '\u627f\u8f7d\u6838\u5fc3\u4e1a\u52a1\u5b9e\u4f53\u6216\u5173\u952e\u6d41\u7a0b\uff0c\u5efa\u8bae\u5efa\u7acb\u9ad8\u53ef\u7528\u4e0e\u8d28\u91cf\u76d1\u63a7\u3002'
            elif code_count >= 5:
                class_name = '\u6807\u51c6\u4ee3\u7801\u8d44\u4ea7'
                reason = '\u4ee3\u7801\u5b57\u6bb5\u5bc6\u96c6\uff0c\u9002\u5408\u4f5c\u4e3a\u6807\u51c6\u7f16\u7801\u4e0e\u4e3b\u6570\u636e\u6cbb\u7406\u91cd\u70b9\u3002'
            else:
                class_name = '\u4e00\u822c\u6570\u636e\u8d44\u4ea7'
                reason = '\u901a\u7528\u5206\u6790\u578b\u6570\u636e\uff0c\u5efa\u8bae\u6309\u4e3b\u9898\u57df\u6301\u7eed\u5b8c\u5584\u5143\u6570\u636e\u4e0e\u8840\u7f18\u3002'

            bucket = buckets.setdefault(
                class_name,
                {
                    'class_name': class_name,
                    'table_count': 0,
                    'reason': reason,
                    'sample_tables': [],
                },
            )
            bucket['table_count'] += 1
            if len(bucket['sample_tables']) < 20:
                bucket['sample_tables'].append(
                    {
                        'table_id': table_id,
                        'table_name': table_name,
                        'sensitivity_peak_score': score,
                        'final_table_type': table_type,
                        'lifecycle_stage_full': lifecycle,
                    }
                )

        classes = list(buckets.values())
        classes.sort(key=lambda x: x.get('table_count', 0), reverse=True)
        recommendations = [x.get('reason') for x in classes if self._safe_str(x.get('reason'))][:6]
        return {
            'classes': classes[:8],
            'recommendations': recommendations,
        }

    def _build_summary_markdown(self, *, analysis_type, ask_text, dataset, graph_payload, metrics, attachment_context):
        lines = []
        lines.append(f'## AI Ask Analysis Result ({analysis_type})')
        lines.append('')
        lines.append(f'- Question: {ask_text}')
        lines.append(f"- Source: {self._safe_str(dataset.get('source_id')) or '-'}")
        lines.append(f"- Tables: {metrics.get('table_count', 0)}")
        lines.append(f"- Fields: {metrics.get('field_count', 0)}")
        lines.append(f"- Sensitive hits: {metrics.get('sensitive_count', 0)}")
        lines.append(f"- Code-field rows: {metrics.get('code_count', 0)}")
        lines.append(f"- Attachments: {metrics.get('attachment_count', 0)}")
        lines.append('')

        relation_edges = len(graph_payload.get('edges') or [])
        if relation_edges:
            lines.append(f'- Inferred {relation_edges} potential table-relation edges.')
        else:
            lines.append('- No strong relation edges inferred from current metadata.')

        uncertain = metrics.get('uncertain_standard_matches', 0)
        if uncertain:
            lines.append(f'- Found {uncertain} standard-match items requiring semantic review.')

        if attachment_context:
            lines.append('')
            lines.append('### Attachment Hints')
            for item in attachment_context[:10]:
                name = self._safe_str(item.get('original_filename') or item.get('filename') or item.get('file_path'))
                status = self._safe_str(item.get('read_status'))
                lines.append(f"- {name}: read_status={status}")

        lines.append('')
        lines.append('### Suggested Actions')
        lines.append('1. Review high-risk standard-match items first.')
        lines.append('2. Improve table/field comments to boost analysis quality.')
        lines.append('3. Schedule recurring probes for sensitive datasets.')
        return '\n'.join(lines)

    def _build_structured_result(self, analysis_type, ask_text, dataset, attachment_context):
        table_count = len(dataset.get('tables') or [])
        field_count = len(dataset.get('fields') or [])
        sensitive_count = len(dataset.get('sensitive') or [])
        code_count = len(dataset.get('code_fields') or [])

        scoped_fields = dataset.get('fields') if isinstance(dataset.get('fields'), list) else []
        fields_by_table = self._build_fields_by_table_id(scoped_fields)
        field_count_map = self._build_field_count_map(scoped_fields)
        sensitive_map = self._build_sensitivity_map(dataset.get('sensitive') or [])
        uncertain_match_items = self._build_code_match_alerts(dataset.get('code_fields') or [])
        graph_payload = self._build_relation_graph(dataset.get('tables') or [], scoped_fields)

        top_tables = []
        for t in dataset.get('tables') or []:
            table_id = self._safe_str(t.get('table_id'))
            table_fields = fields_by_table.get(table_id, [])
            top_tables.append(
                {
                    'table_id': table_id,
                    'table_name': self._safe_str(t.get('table_name')),
                    'table_name_cn': self._safe_str(t.get('table_name_cn')),
                    'row_count': int(t.get('row_count') or 0),
                    'field_count': len(table_fields),
                    'fields': table_fields,
                    'sensitivity_peak_score': float(sensitive_map.get(table_id, 0.0)),
                }
            )
        top_tables.sort(key=lambda x: (x['sensitivity_peak_score'], x['field_count'], x['row_count']), reverse=True)

        metrics = {
            'table_count': int(table_count),
            'field_count': int(field_count),
            'sensitive_count': int(sensitive_count),
            'code_count': int(code_count),
            'uncertain_standard_matches': int(len(uncertain_match_items)),
            'attachment_count': int(len(attachment_context or [])),
        }

        analysis_type_norm = self._safe_str(analysis_type).lower()
        include_synonym_clusters = analysis_type_norm == 'synonym'
        include_asset_classification = analysis_type_norm == 'asset'

        synonym_clusters = []
        if include_synonym_clusters:
            synonym_clusters = self._build_synonym_clusters(
                dataset.get('fields') or [],
                dataset.get('tables') or [],
            )

        asset_classification = {}
        if include_asset_classification:
            asset_classification = self._build_asset_classification(
                top_tables[:50],
                dataset.get('table_level') or [],
            )

        structured = {
            'analysis_type': analysis_type,
            'ask_text': ask_text,
            'metrics': metrics,
            'top_tables': top_tables[:20],
            'field_catalog': scoped_fields,
            'field_catalog_meta': {
                'scoped_table_count': int(table_count),
                'scoped_field_count': int(field_count),
                'per_table_field_counts': {
                    self._safe_str(t.get('table_name')): int(field_count_map.get(self._safe_str(t.get('table_id')), 0))
                    for t in (dataset.get('tables') or [])
                    if self._safe_str(t.get('table_name'))
                },
            },
            'uncertain_standard_matches': uncertain_match_items,
            'graph': graph_payload,
            'table_level_overview': (dataset.get('table_level') or [])[:100],
            'field_distinct_samples': (
                dataset.get('field_distinct_samples')
                if isinstance(dataset.get('field_distinct_samples'), list)
                else []
            ),
            'attachments': [
                {
                    'filename': self._safe_str(x.get('filename')),
                    'original_filename': self._safe_str(x.get('original_filename')),
                    'file_type': self._safe_str(x.get('file_type')),
                    'read_status': self._safe_str(x.get('read_status')),
                    'preview_text': self._safe_str(x.get('preview_text')),
                }
                for x in (attachment_context or [])
            ],
        }
        if include_synonym_clusters:
            structured['synonym_clusters'] = synonym_clusters
        if include_asset_classification:
            structured['asset_classification'] = asset_classification

        structured['llm'] = {
            'status': 'SKIPPED',
            'model_name': 'rule+stats-engine',
            'tokens_input': 0,
            'tokens_output': 0,
            'error': '',
        }
        structured['query_focused'] = self._build_query_focused_view(ask_text, dataset, structured)

        markdown = self._build_summary_markdown(
            analysis_type=analysis_type,
            ask_text=ask_text,
            dataset=dataset,
            graph_payload=graph_payload,
            metrics=metrics,
            attachment_context=attachment_context,
        )

        summary_parts = [
            f"Analyzed {metrics['table_count']} tables and {metrics['field_count']} fields",
            f"inferred {len(graph_payload.get('edges') or [])} relation edges",
            f"found {metrics['uncertain_standard_matches']} uncertain standard-match items",
        ]
        if include_synonym_clusters:
            summary_parts.append(f"identified {len(synonym_clusters)} multi-source synonym clusters")
        if include_asset_classification:
            summary_parts.append(f"and generated {len((asset_classification.get('classes') or []))} asset classes")
        summary = ', '.join(summary_parts) + '.'

        return {
            'summary': summary,
            'markdown': markdown,
            'structured': structured,
            'graph': graph_payload,
            'metrics': metrics,
        }

    def _init_agent_task_runtime_state(self, task, *, task_mode='AGENT'):
        if task is None:
            return
        tm = self._safe_str(task_mode).upper() or 'AGENT'
        task.task_mode = 'AGENT' if tm == 'AGENT' else 'CHAT'
        if not self._safe_str(task.plan_json):
            task.plan_json = self._json_dumps({'steps': [], 'status': 'PENDING'}, ensure_ascii=False)
        if not self._safe_str(task.memory_state_json):
            task.memory_state_json = self._json_dumps(
                {
                    'window': {'compressed': False, 'tokens_est': 0},
                    'memory_blocks': [],
                    'last_updated_at': beijing_now().isoformat(),
                },
                ensure_ascii=False,
            )
        if not self._safe_str(task.active_plan_step):
            task.active_plan_step = 'agent_planner'

    def _append_agent_memory_block(self, *, task_id, session_id, block_type, block_scope='', source_ref='', summary_text='', content_obj=None, tokens_est=0):
        tid = self._safe_str(task_id)
        sid = self._safe_str(session_id)
        if not tid or not sid:
            return None
        row = AiAskAgentMemoryBlock(
            block_id=self._generate_id('AMB'),
            task_id=tid,
            session_id=sid,
            block_type=self._safe_str(block_type) or 'raw',
            block_scope=self._safe_str(block_scope),
            source_ref=self._safe_str(source_ref),
            summary_text=self._safe_str(summary_text)[:2000] if summary_text else None,
            content_json=self._json_dumps(content_obj if isinstance(content_obj, (dict, list)) else {}, ensure_ascii=False),
            tokens_est=int(tokens_est or 0),
            status='ACTIVE',
        )
        db.session.add(row)
        db.session.flush()
        return row

    def _upsert_agent_plan_step(self, *, task, run, step_code, step_name, step_no, status='PENDING', step_type='AGENT', goal_text='', acceptance_text='', input_obj=None, output_obj=None, error_message='', parent_plan_step_id=''):
        if task is None:
            return None
        tid = self._safe_str(getattr(task, 'task_id', ''))
        if not tid:
            return None
        row = (
            AiAskAgentPlanStep.query
            .filter(AiAskAgentPlanStep.task_id == tid)
            .filter(AiAskAgentPlanStep.step_code == self._safe_str(step_code))
            .first()
        )
        now = beijing_now()
        if row is None:
            row = AiAskAgentPlanStep(
                plan_step_id=self._generate_id('APS'),
                task_id=tid,
                session_id=self._safe_str(getattr(task, 'session_id', '')),
                run_id=self._safe_str(getattr(run, 'run_id', '')),
                parent_plan_step_id=self._safe_str(parent_plan_step_id) or None,
                step_no=int(step_no or 1),
                step_code=self._safe_str(step_code),
                step_name=self._safe_str(step_name),
                step_type=self._safe_str(step_type) or 'AGENT',
                status=self._safe_str(status) or 'PENDING',
                goal_text=self._safe_str(goal_text),
                acceptance_text=self._safe_str(acceptance_text),
                input_json=self._json_dumps(input_obj if isinstance(input_obj, dict) else {}, ensure_ascii=False),
                output_json=self._json_dumps(output_obj if isinstance(output_obj, dict) else {}, ensure_ascii=False),
                error_message=self._safe_str(error_message)[:2000] if error_message else None,
                started_at=(now if self._safe_str(status).upper() == 'RUNNING' else None),
                ended_at=(now if self._safe_str(status).upper() in ('SUCCESS', 'FAILED', 'CANCELLED') else None),
            )
            db.session.add(row)
        else:
            row.run_id = self._safe_str(getattr(run, 'run_id', '')) or row.run_id
            row.step_name = self._safe_str(step_name) or row.step_name
            row.step_type = self._safe_str(step_type) or row.step_type
            row.step_no = int(step_no or row.step_no or 1)
            row.status = self._safe_str(status) or row.status
            if goal_text:
                row.goal_text = self._safe_str(goal_text)
            if acceptance_text:
                row.acceptance_text = self._safe_str(acceptance_text)
            if input_obj is not None:
                row.input_json = self._json_dumps(input_obj if isinstance(input_obj, dict) else {}, ensure_ascii=False)
            if output_obj is not None:
                row.output_json = self._json_dumps(output_obj if isinstance(output_obj, dict) else {}, ensure_ascii=False)
            row.error_message = self._safe_str(error_message)[:2000] if error_message else row.error_message
            if self._safe_str(status).upper() == 'RUNNING' and row.started_at is None:
                row.started_at = now
            if self._safe_str(status).upper() in ('SUCCESS', 'FAILED', 'CANCELLED'):
                row.ended_at = now
                st = row.started_at or now
                row.duration_ms = int(max(0.0, (now - st).total_seconds()) * 1000)
        db.session.flush()

        existing_plan = parse_json_field(getattr(task, 'plan_json', None), {})
        if not isinstance(existing_plan, dict):
            existing_plan = {}
        rows = existing_plan.get('steps') if isinstance(existing_plan.get('steps'), list) else []
        item = {
            'plan_step_id': self._safe_str(row.plan_step_id),
            'step_no': int(row.step_no or 0),
            'step_code': self._safe_str(row.step_code),
            'step_name': self._safe_str(row.step_name),
            'step_type': self._safe_str(row.step_type),
            'status': self._safe_str(row.status),
            'goal_text': self._safe_str(row.goal_text),
            'acceptance_text': self._safe_str(row.acceptance_text),
            'duration_ms': int(row.duration_ms or 0),
            'updated_at': now.isoformat(),
        }
        replaced = False
        out_rows = []
        for x in rows:
            if not isinstance(x, dict):
                continue
            if self._safe_str(x.get('step_code')) == self._safe_str(row.step_code):
                out_rows.append(item)
                replaced = True
            else:
                out_rows.append(x)
        if not replaced:
            out_rows.append(item)
        out_rows.sort(key=lambda x: int(x.get('step_no') or 0))
        existing_plan['steps'] = out_rows
        existing_plan['status'] = self._safe_str(getattr(task, 'status', 'PENDING')) or 'PENDING'
        existing_plan['updated_at'] = now.isoformat()
        task.plan_json = self._json_dumps(existing_plan, ensure_ascii=False)
        task.active_plan_step = self._safe_str(row.step_code)
        return row

    def _save_retrieval_hits(self, *, task, run, retrieval_pack, step_code='retrieve_evidence'):
        if task is None:
            return 0
        pack = retrieval_pack if isinstance(retrieval_pack, dict) else {}
        rows = pack.get('chunks') if isinstance(pack.get('chunks'), list) else []
        tid = self._safe_str(getattr(task, 'task_id', ''))
        sid = self._safe_str(getattr(task, 'session_id', ''))
        if not tid or not sid or not rows:
            return 0
        turn_no = max(1, int(
            AiAskAgentRetrievalHit.query
            .filter(AiAskAgentRetrievalHit.task_id == tid)
            .count() / 100
        ) + 1)
        inserted = 0
        for item in rows[:500]:
            if not isinstance(item, dict):
                continue
            chunk = item.get('chunk') if isinstance(item.get('chunk'), dict) else {}
            src_type = self._safe_str(chunk.get('type')) or 'unknown'
            src_ref = self._safe_str(chunk.get('table_name') or chunk.get('source') or chunk.get('field_name') or src_type)
            row = AiAskAgentRetrievalHit(
                hit_id=self._generate_id('ARH'),
                task_id=tid,
                session_id=sid,
                run_id=self._safe_str(getattr(run, 'run_id', '')),
                step_code=self._safe_str(step_code) or 'retrieve_evidence',
                turn_no=int(turn_no),
                source_type=src_type,
                source_ref=src_ref,
                score=float(item.get('score') or 0.0),
                snippet_json=self._json_dumps(chunk, ensure_ascii=False),
            )
            db.session.add(row)
            inserted += 1
        db.session.flush()
        return inserted

    def _sync_task_plan_status(self, task, status_value):
        if task is None:
            return
        plan_obj = parse_json_field(getattr(task, 'plan_json', None), {})
        if not isinstance(plan_obj, dict):
            plan_obj = {}
        plan_obj['status'] = self._safe_str(status_value) or self._safe_str(getattr(task, 'status', ''))
        plan_obj['updated_at'] = beijing_now().isoformat()
        task.plan_json = self._json_dumps(plan_obj, ensure_ascii=False)

    def _agent_plan_outline(self, *, analysis_type, skill_code, ask_text, context_messages):
        ask = self._safe_str(ask_text)
        steps = [
            {
                'seq': 1,
                'name': 'scope_and_intent',
                'goal': '识别问题意图、范围与目标对象',
                'acceptance': '问题关键词与对象命中可解释',
            },
            {
                'seq': 2,
                'name': 'retrieve_evidence',
                'goal': '检索并排序证据块',
                'acceptance': '检索块数量>0且预算可控',
            },
            {
                'seq': 3,
                'name': 'skill_execution',
                'goal': f'执行{self._safe_str(skill_code) or self._safe_str(analysis_type) or "general"}技能流水线',
                'acceptance': '产出结构化结果与可追溯step日志',
            },
            {
                'seq': 4,
                'name': 'critic_validation',
                'goal': '校验证据充分性与结论一致性',
                'acceptance': '结论与证据不冲突，给出风险与建议',
            },
        ]
        return {
            'analysis_type': self._safe_str(analysis_type) or 'general',
            'skill_code': self._safe_str(skill_code) or 'general',
            'ask_text': ask[:500],
            'context_messages_count': len(context_messages if isinstance(context_messages, list) else []),
            'steps': steps,
        }

    def _agent_critic_snapshot(self, *, analysis_type, built_obj, ai_result, fallback_reasons=None):
        built = built_obj if isinstance(built_obj, dict) else {}
        structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
        llm = structured.get('llm') if isinstance(structured.get('llm'), dict) else {}
        query_focus = structured.get('query_focused') if isinstance(structured.get('query_focused'), dict) else {}
        top_tables = structured.get('top_tables') if isinstance(structured.get('top_tables'), list) else []
        uncertain = structured.get('uncertain_standard_matches') if isinstance(structured.get('uncertain_standard_matches'), list) else []
        reasons = fallback_reasons if isinstance(fallback_reasons, list) else []
        ai_row = ai_result if isinstance(ai_result, dict) else {}
        llm_status = self._safe_str(llm.get('status') or ai_row.get('status') or 'SKIPPED').upper()
        has_evidence = bool(query_focus.get('has_evidence'))
        consistency_ok = bool(has_evidence) and llm_status in ('SUCCESS', 'DEGRADED')
        if 'LLM_OFF_TOPIC' in reasons or 'LLM_EMPTY_OUTPUT' in reasons:
            consistency_ok = False
        return {
            'analysis_type': self._safe_str(analysis_type) or 'general',
            'llm_status': llm_status,
            'has_evidence': has_evidence,
            'table_hit_count': int(query_focus.get('table_hit_count') or 0),
            'field_hit_count': int(query_focus.get('field_hit_count') or 0),
            'top_table_count': len(top_tables),
            'uncertain_match_count': len(uncertain),
            'fallback_reasons': reasons,
            'consistency_ok': bool(consistency_ok),
            'risk_level': ('HIGH' if not consistency_ok else ('MEDIUM' if len(uncertain) >= 10 else 'LOW')),
        }

    def _execute_skill_with_agent_guard(self, *, run, task, source_id, analysis_type, ask_text, attachments, context_messages, step_order_base, pipeline_fn):
        plan_input = {
            'analysis_type': self._safe_str(analysis_type) or 'general',
            'skill_code': self._safe_str(run.skill_code),
            'ask_text': self._safe_str(ask_text)[:1000],
            'context_messages_count': len(context_messages if isinstance(context_messages, list) else []),
        }
        s_plan = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='agent_planner',
            step_name='Agent任务规划',
            step_type='AGENT',
            step_order=int(step_order_base),
            status='RUNNING',
            input_payload=plan_input,
        )
        plan_payload = self._agent_plan_outline(
            analysis_type=analysis_type,
            skill_code=self._safe_str(run.skill_code),
            ask_text=ask_text,
            context_messages=context_messages,
        )
        self._finish_skill_run_step(
            s_plan,
            status='SUCCESS',
            output_payload=plan_payload,
            row_count=len(plan_payload.get('steps') or []),
        )
        self._emit_stream_progress(
            'plan_update',
            {
                'step_count': len(plan_payload.get('steps') or []),
                'steps': plan_payload.get('steps') if isinstance(plan_payload.get('steps'), list) else [],
                'analysis_type': self._safe_str(analysis_type) or 'general',
                'skill_code': self._safe_str(run.skill_code),
            },
        )
        self._upsert_agent_plan_step(
            task=task,
            run=run,
            step_code='agent_planner',
            step_name='Agent任务规划',
            step_no=1,
            status='SUCCESS',
            step_type='AGENT',
            goal_text='识别问题意图、范围与执行计划',
            acceptance_text='形成可执行的任务步骤清单',
            input_obj=plan_input,
            output_obj=plan_payload,
        )

        pipeline_result = pipeline_fn(
            run=run,
            task=task,
            source_id=source_id,
            analysis_type=analysis_type,
            ask_text=ask_text,
            attachments=attachments,
            context_messages=context_messages,
        )
        try:
            session_row = AiAskSession.query.filter_by(session_id=self._safe_str(getattr(task, 'session_id', ''))).first()
            if session_row is not None:
                self._apply_session_skill_context(
                    session_row,
                    skill_code=self._safe_str(getattr(run, 'skill_code', '')),
                    analysis_type=self._safe_str(analysis_type) or self._skill_code_to_analysis_type(getattr(run, 'skill_code', '')) or 'general',
                    run_id=self._safe_str(getattr(run, 'run_id', '')),
                    result_id=self._safe_str(getattr(task, 'output_result_id', '')),
                )
                db.session.flush()
        except Exception as e:
            self._logger.warning('update session skill context failed: %s', e)

        critic_input = {
            'analysis_type': self._safe_str(analysis_type) or 'general',
            'skill_code': self._safe_str(run.skill_code),
            'task_status': self._safe_str(getattr(task, 'status', '')),
            'output_result_id': self._safe_str(getattr(task, 'output_result_id', '')),
        }
        s_critic = self._log_skill_run_step(
            run_id=run.run_id,
            step_code='agent_critic',
            step_name='Agent结论复核',
            step_type='AGENT',
            step_order=int(step_order_base + 1),
            status='RUNNING',
            input_payload=critic_input,
        )
        critic_payload = {}
        try:
            result_id = self._safe_str(getattr(task, 'output_result_id', ''))
            if result_id:
                result_row = AiAskResult.query.filter_by(result_id=result_id).first()
                if result_row:
                    structured = parse_json_field(getattr(result_row, 'structured_json', None), {})
                    critic_payload = self._agent_critic_snapshot(
                        analysis_type=analysis_type,
                        built_obj={'structured': structured},
                        ai_result={'status': (structured.get('llm') or {}).get('status') if isinstance(structured, dict) else ''},
                        fallback_reasons=(structured.get('query_focus_applied') or {}).get('fallback_reason', '').split(',')
                        if isinstance(structured, dict) and isinstance((structured.get('query_focus_applied') or {}).get('fallback_reason'), str)
                        and self._safe_str((structured.get('query_focus_applied') or {}).get('fallback_reason'))
                        else [],
                    )
            if not critic_payload:
                critic_payload = {
                    'analysis_type': self._safe_str(analysis_type) or 'general',
                    'task_status': self._safe_str(getattr(task, 'status', '')),
                    'consistency_ok': self._safe_str(getattr(task, 'status', '')).upper() == 'SUCCESS',
                    'note': 'No structured result found for critic snapshot.',
                }
        except Exception as critic_exc:
            critic_payload = {
                'analysis_type': self._safe_str(analysis_type) or 'general',
                'task_status': self._safe_str(getattr(task, 'status', '')),
                'consistency_ok': False,
                'note': self._safe_str(critic_exc)[:300],
            }
        self._finish_skill_run_step(
            s_critic,
            status='SUCCESS',
            output_payload=critic_payload,
            row_count=1,
        )
        _agent_debug_log(
            'H2',
            'ai_ask_handlers.py:agent_critic',
            'agent_critic_finished',
            {
                'task_id': self._safe_str(getattr(task, 'task_id', '')),
                'task_status': self._safe_str(getattr(task, 'status', '')),
            },
        )
        self._upsert_agent_plan_step(
            task=task,
            run=run,
            step_code='agent_critic',
            step_name='Agent结论复核',
            step_no=2,
            status='SUCCESS',
            step_type='AGENT',
            goal_text='校验证据充分性与结论一致性',
            acceptance_text='结论无明显冲突且可回链证据',
            input_obj=critic_input,
            output_obj=critic_payload,
        )

        return pipeline_result

    def execute_task_async(self, task_id):
        task = AiAskTask.query.filter_by(task_id=task_id).first()
        if not task:
            return

        started_at = beijing_now()
        try:
            task.status = 'RUNNING'
            task.task_mode = self._safe_str(getattr(task, 'task_mode', 'AGENT')).upper() or 'AGENT'
            if task.task_mode not in ('AGENT', 'CHAT'):
                task.task_mode = 'AGENT'
            task.started_at = started_at
            db.session.commit()

            input_payload = parse_json_field(task.input_json, {})
            ask_text = self._as_text(input_payload.get('message')).strip()
            source_id = self._safe_str(task.source_id) or self._safe_str(input_payload.get('source_id'))
            analysis_type = self._safe_str(task.analysis_type) or 'general'
            analysis_type_input = self._safe_str(input_payload.get('analysis_type')).strip().lower()
            if analysis_type_input and analysis_type_input not in ('auto', ''):
                analysis_type = analysis_type_input
            skill_code = self._norm_skill_code(
                self._safe_str(getattr(task, 'skill_code', None))
                or self._safe_str(input_payload.get('skill_code'))
                or self._analysis_type_to_skill_code(analysis_type)
                or 'relationship',
                default='relationship',
            )
            if not self._safe_str(getattr(task, 'skill_code', None)):
                task.skill_code = skill_code
                task.skill_version = int(getattr(task, 'skill_version', None) or 1)
                db.session.commit()
            attachments = input_payload.get('attachments') if isinstance(input_payload.get('attachments'), list) else []
            context_messages = (
                input_payload.get('context_messages')
                if isinstance(input_payload.get('context_messages'), list)
                else []
            )
            context_meta = input_payload.get('context_meta') if isinstance(input_payload.get('context_meta'), dict) else {}
            profile = self._get_model_context_profile(self._ai_model)
            if context_messages:
                trigger_budget = max(
                    900,
                    int(
                        max(
                            1024,
                            int(profile.get('max_context_tokens') or 256000)
                            - int(profile.get('reserve_output_tokens') or 16000)
                            - int(profile.get('safety_margin_tokens') or 8000),
                        ) * float(profile.get('compress_trigger_ratio') or 0.82)
                    ),
                )
                ctx_tokens = self._estimate_tokens_messages(context_messages)
                if ctx_tokens >= trigger_budget:
                    context_messages, compression_meta = self._compress_context_messages(
                        context_messages,
                        profile,
                        emit_progress=True,
                    )
                    context_meta = dict(context_meta)
                    context_meta['compressed_before_execute'] = True
                    context_meta['compression'] = compression_meta if isinstance(compression_meta, dict) else {}
                    context_meta['tokens_after_compress'] = self._estimate_tokens_messages(context_messages)
                    context_meta['profile'] = profile
                    input_payload['context_messages'] = context_messages
                    input_payload['context_meta'] = context_meta
                    task.input_json = self._json_dumps(input_payload, ensure_ascii=False)
                    db.session.commit()

            binding = self._resolve_skill_provider_binding(skill_code)
            provider_code = 'local'
            provider = None
            if binding is not None and self._safe_str(getattr(binding, 'status', '')).upper() == 'ACTIVE':
                provider_code = self._norm_provider_code(getattr(binding, 'provider_code', 'local'), default='local')
                provider = self._get_provider(provider_code)
                if provider is None or not bool(getattr(provider, 'enabled', False)):
                    provider_code = 'local'
                    provider = None

            if provider_code != 'local':
                run = self._create_skill_run(
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    user_id=self._current_user_id(),
                )
                try:
                    run_input = parse_json_field(run.input_payload_json, {})
                    if not isinstance(run_input, dict):
                        run_input = {}
                    run_input['provider_code'] = provider_code
                    run_input['binding_id'] = self._safe_str(getattr(binding, 'binding_id', '')) if binding else ''
                    run_input['binding_version'] = int(getattr(binding, 'version_no', 1) or 1) if binding else 1
                    run.input_payload_json = self._json_dumps(run_input, ensure_ascii=False)
                    db.session.flush()
                except Exception:
                    pass

                try:
                    provider_payload = self._build_provider_payload(
                        run=run,
                        task=task,
                        source_id=source_id,
                        analysis_type=analysis_type,
                        ask_text=ask_text,
                        attachments=attachments,
                        context_messages=context_messages,
                    )
                    if provider_code == 'dify':
                        provider_result = self._invoke_dify_provider(
                            provider=provider,
                            binding=binding,
                            payload=provider_payload,
                        )
                    else:
                        raise RuntimeError(f'Unsupported provider: {provider_code}')

                    self._finalize_provider_result(
                        run=run,
                        task=task,
                        source_id=source_id,
                        analysis_type=analysis_type,
                        provider_code=provider_code,
                        result_payload=provider_result,
                    )
                    db.session.commit()
                    return
                except Exception as provider_exc:
                    ended_at = beijing_now()
                    run.status = 'FAILED'
                    run.error_message = self._truncate_text(provider_exc, 1800)
                    run.ended_at = ended_at
                    run.duration_sec = max(0.0, (ended_at - (run.started_at or ended_at)).total_seconds())
                    self._log_provider_invocation(
                        run_id=self._safe_str(run.run_id),
                        skill_code=self._safe_str(run.skill_code),
                        provider_code=provider_code,
                        request_digest='',
                        response_digest='',
                        http_status=None,
                        latency_ms=0,
                        tokens_input=0,
                        tokens_output=0,
                        error_message=self._safe_str(provider_exc),
                    )
                    db.session.flush()
                    # Provider failed: degrade to local pipeline instead of failing the whole task.
                    provider_code = 'local'
                    provider = None
                    binding = None

            if skill_code == 'relationship':
                run = self._create_skill_run(
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    user_id=self._current_user_id(),
                )
                self._execute_skill_with_agent_guard(
                    run=run,
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    attachments=attachments,
                    context_messages=context_messages,
                    step_order_base=1,
                    pipeline_fn=self._run_relationship_skill_pipeline,
                )
                db.session.commit()
                return
            if skill_code == 'code':
                run = self._create_skill_run(
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    user_id=self._current_user_id(),
                )
                self._execute_skill_with_agent_guard(
                    run=run,
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    attachments=attachments,
                    context_messages=context_messages,
                    step_order_base=1,
                    pipeline_fn=self._run_code_skill_pipeline,
                )
                db.session.commit()
                return
            if skill_code == 'asset':
                run = self._create_skill_run(
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    user_id=self._current_user_id(),
                )
                self._execute_skill_with_agent_guard(
                    run=run,
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    attachments=attachments,
                    context_messages=context_messages,
                    step_order_base=1,
                    pipeline_fn=self._run_asset_skill_pipeline,
                )
                db.session.commit()
                return
            if skill_code == 'lineage':
                run = self._create_skill_run(
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    user_id=self._current_user_id(),
                )
                self._execute_skill_with_agent_guard(
                    run=run,
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    attachments=attachments,
                    context_messages=context_messages,
                    step_order_base=1,
                    pipeline_fn=self._run_lineage_skill_pipeline,
                )
                db.session.commit()
                return
            if skill_code == 'synonym':
                run = self._create_skill_run(
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    user_id=self._current_user_id(),
                )
                self._execute_skill_with_agent_guard(
                    run=run,
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    attachments=attachments,
                    context_messages=context_messages,
                    step_order_base=1,
                    pipeline_fn=self._run_synonym_skill_pipeline,
                )
                db.session.commit()
                return
            if skill_code == 'general':
                run = self._create_skill_run(
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    user_id=self._current_user_id(),
                )
                self._execute_skill_with_agent_guard(
                    run=run,
                    task=task,
                    source_id=source_id,
                    analysis_type=analysis_type,
                    ask_text=ask_text,
                    attachments=attachments,
                    context_messages=context_messages,
                    step_order_base=1,
                    pipeline_fn=self._run_general_skill_pipeline,
                )
                db.session.commit()
                return
            attachment_context = self._build_attachment_context(attachments)
            cached_scope = self._load_session_cached_scope(task.session_id, source_id)
            if cached_scope:
                related_table_names = cached_scope
            else:
                related_table_names = self._infer_related_table_names(source_id, ask_text)
                if related_table_names:
                    self._save_session_cached_scope(task.session_id, source_id, related_table_names)
            dataset = self._build_context_dataset(
                source_id,
                analysis_type=analysis_type,
                related_table_names=related_table_names,
            )
            built = self._build_structured_result(analysis_type, ask_text, dataset, attachment_context)
            focused_probe = self._build_query_focused_view(
                ask_text,
                dataset,
                built.get('structured') if isinstance(built.get('structured'), dict) else {},
            )
            explicit_table_tokens = focused_probe.get('explicit_table_tokens') if isinstance(focused_probe, dict) else []
            explicit_prefix_tokens = focused_probe.get('explicit_prefix_tokens') if isinstance(focused_probe, dict) else []
            ai_result = None
            try:
                if (explicit_table_tokens or explicit_prefix_tokens) and not (dataset.get('tables') or []):
                    ai_result = {
                        'status': 'SKIPPED',
                        'summary': '',
                        'markdown': '',
                        'model_name': 'rule+stats-engine',
                        'tokens_input': 0,
                        'tokens_output': 0,
                        'error': 'No tables matched explicit table name/prefix in question; skipped LLM call.',
                        'response_format': 'markdown',
                        'payload_stats': {},
                    }
                else:
                    ai_result = self._ask_llm_summary(
                        analysis_type=analysis_type,
                        ask_text=ask_text,
                        dataset=dataset,
                        structured=built.get('structured') if isinstance(built.get('structured'), dict) else {},
                        context_messages=context_messages,
                        task=task,
                        run=None,
                        attachment_context=attachment_context,
                    )
                    try:
                        input_payload['retrieval_meta'] = (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {}
                        task.input_json = self._json_dumps(input_payload, ensure_ascii=False)
                        db.session.commit()
                    except Exception:
                        pass
            except Exception as ai_exc:
                self._logger.warning('AI ask llm failed, fallback to rule engine: %s', ai_exc)
                ai_result = {
                    'status': 'FAILED',
                    'summary': '',
                    'markdown': '',
                    'model_name': 'rule+stats-engine',
                    'tokens_input': 0,
                    'tokens_output': 0,
                    'error': self._safe_str(ai_exc)[:500],
                    'response_format': 'markdown',
                    'payload_stats': {},
                }

            focused_fallback = self._build_focus_fallback_answer(
                ask_text,
                built,
                {
                    'skill_code': self._safe_str(skill_code),
                    'analysis_type': self._safe_str(analysis_type) or 'general',
                    'run_id': self._safe_str(getattr(task, 'skill_run_id', '')),
                },
            )
            fallback_summary = self._safe_str((focused_fallback or {}).get('summary'))
            fallback_markdown = self._safe_str((focused_fallback or {}).get('markdown'))
            ai_status = self._safe_str((ai_result or {}).get('status')).upper() or 'SKIPPED'
            ai_summary_raw = self._safe_str((ai_result or {}).get('summary'))
            ai_markdown_raw = self._safe_str((ai_result or {}).get('markdown'))
            ai_error_raw = self._safe_str((ai_result or {}).get('error'))
            final_summary = ai_summary_raw or fallback_summary or self._safe_str(built.get('summary'))
            final_markdown = ai_markdown_raw or fallback_markdown or self._safe_str(built.get('markdown'))
            final_model = self._safe_str((ai_result or {}).get('model_name')) or 'rule+stats-engine'
            tokens_input = int((ai_result or {}).get('tokens_input') or 0)
            tokens_output = int((ai_result or {}).get('tokens_output') or 0)
            fallback_reasons = []

            if ai_status != 'SUCCESS':
                if ai_markdown_raw:
                    fallback_reasons.append('LLM_PARTIAL_OUTPUT')
                    if not ai_summary_raw:
                        final_summary = self._extract_markdown_summary(ai_markdown_raw) or final_summary
                    final_model = self._safe_str((ai_result or {}).get('model_name')) or final_model
                else:
                    fallback_reasons.append('LLM_NOT_SUCCESS')

            # LLM returned but payload was empty/incomplete.
            if ai_status == 'SUCCESS' and (not ai_summary_raw and not ai_markdown_raw):
                fallback_reasons.append('LLM_EMPTY_OUTPUT')

            focused_view = (built.get('structured') or {}).get('query_focused')
            if ai_status == 'SUCCESS' and self._is_off_topic_answer(ask_text, final_summary + '\n' + final_markdown, focused_view):
                fallback_reasons.append('LLM_OFF_TOPIC')

            fallback_used = bool(fallback_reasons)
            llm_status_for_display = ai_status
            llm_error_for_display = ai_error_raw
            if fallback_used and ai_status == 'SUCCESS':
                llm_status_for_display = 'DEGRADED'
            if 'LLM_EMPTY_OUTPUT' in fallback_reasons and not llm_error_for_display:
                llm_error_for_display = 'LLM returned empty summary/markdown.'
            if 'LLM_OFF_TOPIC' in fallback_reasons and not llm_error_for_display:
                llm_error_for_display = 'LLM answer judged off-topic.'
            if 'LLM_PARTIAL_OUTPUT' in fallback_reasons and not llm_error_for_display:
                llm_error_for_display = 'LLM stream interrupted; preserved partial output.'
            if 'LLM_PARTIAL_OUTPUT' in fallback_reasons and final_markdown:
                partial_notice = '> ⚠ 本次结果为流式中断后的部分输出，内容可能不完整，建议重试补全。\n\n'
                if not final_markdown.lstrip().startswith('> ⚠ 本次结果为流式中断后的部分输出'):
                    final_markdown = partial_notice + final_markdown
                if final_summary and ('部分输出' not in final_summary):
                    final_summary = f'{final_summary}（本次为部分输出）'
                elif not final_summary:
                    final_summary = '本次返回为流式中断后的部分输出，建议重试补全。'
            built_structured = built.get('structured') if isinstance(built.get('structured'), dict) else {}
            built_structured['table_scope'] = {
                'selected_table_count': len(related_table_names or []),
                'selected_table_names': list(related_table_names or []),
                'dataset_table_count': len(dataset.get('tables') or []),
                'dataset_field_count': len(dataset.get('fields') or []),
            }
            built_structured['llm'] = {
                'status': llm_status_for_display or 'SKIPPED',
                'model_name': final_model,
                'tokens_input': tokens_input,
                'tokens_output': tokens_output,
                'error': llm_error_for_display,
                'response_format': self._safe_str((ai_result or {}).get('response_format')) or self._ai_response_format,
                'payload_stats': (ai_result or {}).get('payload_stats') if isinstance((ai_result or {}).get('payload_stats'), dict) else {},
                'reasoning_markdown': self._safe_str((ai_result or {}).get('reasoning_markdown')),
            }
            built_structured['query_focus_applied'] = {
                'used_fallback': fallback_used,
                'fallback_reason': ','.join(fallback_reasons) if fallback_used else '',
                'partial_output_retained': ('LLM_PARTIAL_OUTPUT' in fallback_reasons),
            }
            built['structured'] = built_structured

            hard_fail = False
            if 'LLM_NOT_SUCCESS' in fallback_reasons:
                hard_fail = True
            if 'LLM_EMPTY_OUTPUT' in fallback_reasons:
                hard_fail = True
            if 'LLM_OFF_TOPIC' in fallback_reasons:
                hard_fail = True
            if 'LLM_PARTIAL_OUTPUT' in fallback_reasons:
                hard_fail = True
            if hard_fail:
                task.status = 'FAILED'
                task.error_message = llm_error_for_display or 'LLM output invalid.'
                ended = beijing_now()
                task.ended_at = ended
                task.duration_sec = max(0.0, (ended - (task.started_at or ended)).total_seconds())
                self._sync_task_plan_status(task, 'FAILED')
                db.session.commit()
                return

            result = AiAskResult(
                result_id=self._generate_id('AQR'),
                session_id=task.session_id,
                task_id=task.task_id,
                source_id=source_id or None,
                result_type=analysis_type,
                title=f'AI_ASK_RESULT_{analysis_type}_{datetime.now().strftime("%H%M%S")}',
                summary_text=final_summary,
                detail_markdown=final_markdown,
                structured_json=self._json_dumps(built['structured'], ensure_ascii=False),
                status='SUCCESS',
                model_name=final_model,
                tokens_input=tokens_input,
                tokens_output=tokens_output,
                generated_at=beijing_now(),
            )
            db.session.add(result)
            db.session.flush()

            for item in (built['structured'].get('top_tables') or [])[:30]:
                db.session.add(
                    AiAskResultEvidence(
                        result_id=result.result_id,
                        evidence_type='top_table',
                        evidence_key=self._safe_str(item.get('table_name')),
                        evidence_value=self._json_dumps(item, ensure_ascii=False),
                        score=float(item.get('sensitivity_peak_score') or 0),
                        extra_json=self._json_dumps({'row_count': item.get('row_count')}, ensure_ascii=False),
                    )
                )

            uncertain_items = built['structured'].get('uncertain_standard_matches') or []
            for item in uncertain_items[:50]:
                db.session.add(
                    AiAskResultEvidence(
                        result_id=result.result_id,
                        evidence_type='standard_match_uncertain',
                        evidence_key=f"{self._safe_str(item.get('table_name'))}.{self._safe_str(item.get('field_name'))}",
                        evidence_value=self._safe_str(item.get('semantic_reason')),
                        score=float(item.get('semantic_confidence') or 0),
                        extra_json=self._json_dumps(item, ensure_ascii=False),
                    )
                )

            synonym_clusters = built['structured'].get('synonym_clusters') or []
            for cluster in synonym_clusters[:20]:
                db.session.add(
                    AiAskResultEvidence(
                        result_id=result.result_id,
                        evidence_type='synonym_cluster',
                        evidence_key=self._safe_str(cluster.get('display_name') or cluster.get('cluster_key')),
                        evidence_value=self._json_dumps(
                            {
                                'table_count': int(cluster.get('table_count') or 0),
                                'field_count': int(cluster.get('field_count') or 0),
                            },
                            ensure_ascii=False,
                        ),
                        score=float(cluster.get('table_count') or 0),
                        extra_json=self._json_dumps(cluster, ensure_ascii=False),
                    )
                )

            asset_classes = (built['structured'].get('asset_classification') or {}).get('classes') or []
            for item in asset_classes[:12]:
                db.session.add(
                    AiAskResultEvidence(
                        result_id=result.result_id,
                        evidence_type='asset_class',
                        evidence_key=self._safe_str(item.get('class_name')),
                        evidence_value=self._safe_str(item.get('reason')),
                        score=float(item.get('table_count') or 0),
                        extra_json=self._json_dumps(item, ensure_ascii=False),
                    )
                )

            for item in (attachment_context or [])[:20]:
                db.session.add(
                    AiAskResultEvidence(
                        result_id=result.result_id,
                        evidence_type='attachment',
                        evidence_key=self._safe_str(item.get('original_filename') or item.get('filename') or item.get('file_path')),
                        evidence_value=self._safe_str(item.get('read_status')),
                        score=None,
                        extra_json=self._json_dumps(
                            {
                                'file_type': self._safe_str(item.get('file_type')),
                                'file_path': self._safe_str(item.get('file_path')),
                                'preview_text': self._safe_str(item.get('preview_text')),
                            },
                            ensure_ascii=False,
                        ),
                    )
                )

            graph_payload = built['graph'] if isinstance(built.get('graph'), dict) else {'nodes': [], 'edges': []}
            db.session.add(
                AiAskGraphSnapshot(
                    snapshot_id=self._generate_id('AQG'),
                    session_id=task.session_id,
                    task_id=task.task_id,
                    result_id=result.result_id,
                    graph_type='table_relation',
                    graph_json=self._json_dumps(graph_payload, ensure_ascii=False),
                    node_count=len(graph_payload.get('nodes') or []),
                    edge_count=len(graph_payload.get('edges') or []),
                )
            )

            assistant_message = AiAskMessage(
                message_id=self._generate_id('AQM'),
                session_id=task.session_id,
                role='ASSISTANT',
                content_text=final_summary,
                content_json=self._json_dumps(
                    {
                        'summary': final_summary,
                        'result_id': result.result_id,
                        'analysis_type': analysis_type,
                        'model_name': final_model,
                        'llm_status': self._safe_str((ai_result or {}).get('status')),
                        'llm_error': self._safe_str((ai_result or {}).get('error')),
                    },
                    ensure_ascii=False,
                ),
                attachments_json=self._json_dumps([], ensure_ascii=False),
                status='SENT',
                creator='assistant',
            )
            db.session.add(assistant_message)

            task.status = 'SUCCESS'
            task.output_result_id = result.result_id
            task.error_message = None
            task.skill_code = self._safe_str(skill_code) or self._safe_str(task.skill_code)
            task.skill_version = int(getattr(task, 'skill_version', 1) or 1)
            ended_at = beijing_now()
            task.ended_at = ended_at
            task.duration_sec = max(0.0, (ended_at - started_at).total_seconds())
            self._sync_task_plan_status(task, 'SUCCESS')

            session = AiAskSession.query.filter_by(session_id=task.session_id).first()
            if session:
                self._apply_session_skill_context(
                    session,
                    skill_code=self._safe_str(skill_code),
                    analysis_type=self._safe_str(analysis_type) or 'general',
                    run_id=self._safe_str(getattr(task, 'skill_run_id', '')),
                    result_id=self._safe_str(result.result_id),
                )
                session.last_message_at = ended_at
                session.updated_at = ended_at

            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            self._logger.error('AI Ask task failed: %s', exc, exc_info=True)
            task = AiAskTask.query.filter_by(task_id=task_id).first()
            if task:
                task.status = 'FAILED'
                task.error_message = self._safe_str(exc)[:2000]
                ended_at = beijing_now()
                task.ended_at = ended_at
                task.duration_sec = max(0.0, (ended_at - started_at).total_seconds())
                self._sync_task_plan_status(task, 'FAILED')
                db.session.commit()

    def get_task_detail(self, task_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        task = (
            AiAskTask.query
            .join(AiAskSession, AiAskSession.session_id == AiAskTask.session_id)
            .filter(AiAskTask.task_id == task_id)
            .filter(AiAskSession.creator == user_id)
            .first()
        )
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404

        result = AiAskResult.query.filter_by(result_id=task.output_result_id).first() if task.output_result_id else None
        evidences = AiAskResultEvidence.query.filter_by(result_id=task.output_result_id).all() if task.output_result_id else []
        graphs = AiAskGraphSnapshot.query.filter_by(result_id=task.output_result_id).all() if task.output_result_id else []

        return jsonify(
            {
                'code': 200,
                'message': 'success',
                'data': {
                    'task': task.to_dict(),
                    'result': result.to_dict() if result else None,
                    'evidences': [e.to_dict() for e in evidences],
                    'graphs': [g.to_dict() for g in graphs],
                },
            }
        )

    def get_skill_run_detail(self, run_ref):
        self.ensure_schema()
        user_id = self._current_user_id()
        ref = self._safe_str(run_ref)
        if not ref:
            return self._json_error('run_ref is required', 400)
        run = (
            AiAskSkillRun.query
            .join(AiAskSession, AiAskSession.session_id == AiAskSkillRun.session_id)
            .filter(AiAskSession.creator == user_id)
            .filter(or_(AiAskSkillRun.run_id == ref, AiAskSkillRun.task_id == ref))
            .order_by(AiAskSkillRun.created_at.desc(), AiAskSkillRun.id.desc())
            .first()
        )
        if not run:
            return self._json_error('Skill run not found', 404)
        steps = (
            AiAskSkillRunStep.query
            .filter(AiAskSkillRunStep.run_id == self._safe_str(run.run_id))
            .order_by(AiAskSkillRunStep.step_order.asc(), AiAskSkillRunStep.id.asc())
            .all()
        )
        artifacts = (
            AiAskSkillArtifact.query
            .filter(AiAskSkillArtifact.run_id == self._safe_str(run.run_id))
            .order_by(AiAskSkillArtifact.created_at.desc(), AiAskSkillArtifact.id.desc())
            .all()
        )
        return self._json_ok(
            {
                'run': run.to_dict(),
                'steps': [x.to_dict() for x in steps],
                'artifacts': [x.to_dict() for x in artifacts],
            }
        )

    def get_skill_artifact_detail(self, artifact_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        aid = self._safe_str(artifact_id)
        if not aid:
            return self._json_error('artifact_id is required', 400)
        row = (
            AiAskSkillArtifact.query
            .join(AiAskSkillRun, AiAskSkillRun.run_id == AiAskSkillArtifact.run_id)
            .join(AiAskSession, AiAskSession.session_id == AiAskSkillRun.session_id)
            .filter(AiAskSession.creator == user_id)
            .filter(AiAskSkillArtifact.artifact_id == aid)
            .first()
        )
        if not row:
            return self._json_error('Artifact not found', 404)

        raw_path = self._safe_str(getattr(row, 'file_path', ''))
        if not raw_path:
            return self._json_error('Artifact file path is empty', 404)

        file_path = Path(raw_path).resolve()
        upload_root = Path(current_app.config.get('UPLOAD_FOLDER') or '').resolve()
        allow = str(file_path).startswith(str(upload_root))
        if not allow:
            return self._json_error('Artifact path is not allowed', 403)
        if not file_path.exists() or not file_path.is_file():
            return self._json_error('Artifact file not found', 404)

        ext = file_path.suffix.lower()
        content = ''
        preview_truncated = False
        max_chars = 300000
        try:
            if ext in ('.json', '.csv', '.txt', '.log', '.md', '.sql', '.yaml', '.yml'):
                content = file_path.read_text(encoding='utf-8', errors='ignore')
            else:
                content = file_path.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            return self._json_error('Artifact file cannot be decoded as text', 415)

        if len(content) > max_chars:
            content = content[:max_chars]
            preview_truncated = True

        return self._json_ok(
            {
                'artifact': row.to_dict(),
                'file_ext': ext.lstrip('.'),
                'encoding': 'utf-8',
                'preview_truncated': preview_truncated,
                'content': content,
            }
        )

    def rerun_skill_run(self, run_ref):
        self.ensure_schema()
        user_id = self._current_user_id()
        ref = self._safe_str(run_ref)
        if not ref:
            return self._json_error('run_ref is required', 400)

        run = (
            AiAskSkillRun.query
            .join(AiAskSession, AiAskSession.session_id == AiAskSkillRun.session_id)
            .filter(AiAskSession.creator == user_id)
            .filter(or_(AiAskSkillRun.run_id == ref, AiAskSkillRun.task_id == ref))
            .order_by(AiAskSkillRun.created_at.desc(), AiAskSkillRun.id.desc())
            .first()
        )
        if not run:
            return self._json_error('Skill run not found', 404)

        payload = request.get_json(silent=True) or {}
        mode = self._safe_str(payload.get('mode')).strip().lower() or 'full'
        if mode not in ('full', 'from_failed'):
            return self._json_error('mode must be full/from_failed', 400)

        task = (
            AiAskTask.query
            .join(AiAskSession, AiAskSession.session_id == AiAskTask.session_id)
            .filter(AiAskSession.creator == user_id)
            .filter(AiAskTask.task_id == self._safe_str(run.task_id))
            .first()
        )
        if not task:
            return self._json_error('Task not found for this run', 404)

        failed_step_code = ''
        failed_step_status = ''
        if mode == 'from_failed':
            failed_step = (
                AiAskSkillRunStep.query
                .filter(AiAskSkillRunStep.run_id == self._safe_str(run.run_id))
                .filter(func.upper(AiAskSkillRunStep.status).in_(['FAILED', 'ERROR']))
                .order_by(AiAskSkillRunStep.step_order.asc(), AiAskSkillRunStep.id.asc())
                .first()
            )
            if failed_step:
                failed_step_code = self._safe_str(failed_step.step_code)
                failed_step_status = self._safe_str(failed_step.status)
            else:
                mode = 'full'

        input_payload = parse_json_field(task.input_json, {})
        if not isinstance(input_payload, dict):
            input_payload = {}
        input_payload['rerun_hint'] = {
            'requested_mode': mode,
            'from_run_id': self._safe_str(run.run_id),
            'failed_step_code': failed_step_code,
            'failed_step_status': failed_step_status,
            'requested_at': beijing_now().isoformat(),
        }
        task.input_json = self._json_dumps(input_payload, ensure_ascii=False)

        task.status = 'PENDING'
        task.error_message = None
        task.started_at = None
        task.ended_at = None
        task.duration_sec = 0
        task.output_result_id = None
        task.skill_run_id = None
        db.session.commit()

        self._run_async(task.task_id)
        return self._json_ok(
            {
                'task': task.to_dict(),
                'rerun': {
                    'mode': mode,
                    'from_run_id': self._safe_str(run.run_id),
                    'failed_step_code': failed_step_code,
                },
            }
        )

    def retry_task(self, task_id):
        self.ensure_schema()
        user_id = self._current_user_id()
        task = (
            AiAskTask.query
            .join(AiAskSession, AiAskSession.session_id == AiAskTask.session_id)
            .filter(AiAskTask.task_id == task_id)
            .filter(AiAskSession.creator == user_id)
            .first()
        )
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404

        task.status = 'PENDING'
        task.error_message = None
        task.started_at = None
        task.ended_at = None
        task.duration_sec = 0
        task.output_result_id = None
        task.skill_run_id = None
        db.session.commit()

        self._run_async(task.task_id)
        return jsonify({'code': 200, 'message': 'success', 'data': task.to_dict()})


