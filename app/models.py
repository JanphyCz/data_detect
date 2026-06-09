from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import JSONB
from datetime import datetime, timedelta
import json

db = SQLAlchemy()

def beijing_now():
    """返回北京时间 (UTC+8)"""
    return datetime.utcnow() + timedelta(hours=8)

def beijing_now_default():
    """返回北京时间，用于 default 参数"""
    return beijing_now()

def beijing_now_onupdate():
    """返回北京时间，用于 onupdate 参数"""
    return beijing_now()

def parse_json_field(value, default):
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return default
        try:
            return json.loads(value)
        except Exception:
            return default
    return default

class DataSource(db.Model):
    __tablename__ = 'data_sources'
    
    source_id = db.Column(db.String(32), primary_key=True)
    source_name = db.Column(db.String(100), nullable=False)
    source_type = db.Column(db.String(20), nullable=False)
    host = db.Column(db.String(100))
    port = db.Column(db.Integer)
    username = db.Column(db.String(50))
    password = db.Column(db.String(200))
    database = db.Column(db.String(100))
    file_path = db.Column(db.String(500))
    connection_params = db.Column(db.Text)
    status = db.Column(db.String(20), default='ACTIVE')
    last_sync_time = db.Column(db.DateTime)
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    creator = db.Column(db.String(50))
    description = db.Column(db.Text)
    
    def to_dict(self):
        return {
            'source_id': self.source_id,
            'source_name': self.source_name,
            'source_type': self.source_type,
            'host': self.host,
            'port': self.port,
            'username': self.username,
            'database': self.database,
            'file_path': self.file_path,
            'status': self.status,
            'last_sync_time': self.last_sync_time.strftime('%Y-%m-%d %H:%M:%S') if self.last_sync_time else None,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
            'creator': self.creator,
            'description': self.description
        }

class DataSourceTable(db.Model):
    __tablename__ = 'datasource_tables'
    
    table_id = db.Column(db.String(32), primary_key=True)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'), nullable=False)
    table_name = db.Column(db.String(100), nullable=False)
    table_name_cn = db.Column(db.String(100))
    schema_name = db.Column(db.String(50))
    table_type = db.Column(db.String(20), default='TABLE')
    row_count = db.Column(db.BigInteger, default=0)
    data_size = db.Column(db.BigInteger, default=0)
    last_update_time = db.Column(db.DateTime)
    create_time = db.Column(db.DateTime, default=beijing_now)
    description = db.Column(db.Text)
    
    def to_dict(self):
        return {
            'table_id': self.table_id,
            'source_id': self.source_id,
            'table_name': self.table_name,
            'table_name_cn': self.table_name_cn,
            'schema_name': self.schema_name,
            'table_type': self.table_type,
            'row_count': self.row_count,
            'data_size': self.data_size,
            'last_update_time': self.last_update_time.strftime('%Y-%m-%d %H:%M:%S') if self.last_update_time else None,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'description': self.description
        }

class DataSourceField(db.Model):
    __tablename__ = 'datasource_fields'
    
    field_id = db.Column(db.String(32), primary_key=True)
    table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'), nullable=False)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'), nullable=False)
    field_name = db.Column(db.String(100), nullable=False)
    field_name_cn = db.Column(db.String(100))
    data_type = db.Column(db.String(50))
    is_primary_key = db.Column(db.Boolean, default=False)
    is_nullable = db.Column(db.Boolean, default=True)
    default_value = db.Column(db.String(200))
    position = db.Column(db.Integer, default=0)
    create_time = db.Column(db.DateTime, default=beijing_now)
    description = db.Column(db.Text)
    
    def to_dict(self):
        return {
            'field_id': self.field_id,
            'table_id': self.table_id,
            'source_id': self.source_id,
            'field_name': self.field_name,
            'field_name_cn': self.field_name_cn,
            'data_type': self.data_type,
            'is_primary_key': self.is_primary_key,
            'is_nullable': self.is_nullable,
            'default_value': self.default_value,
            'position': self.position,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'description': self.description
        }

class DataSourceFieldDistinctValue(db.Model):
    __tablename__ = 'datasource_fields_distinct_values'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    field_id = db.Column(
        db.String(32),
        db.ForeignKey('datasource_fields.field_id', ondelete='CASCADE'),
        nullable=False,
    )
    field_value = db.Column(db.Text, nullable=False)
    create_time = db.Column(db.DateTime, default=beijing_now)

    __table_args__ = (
        db.Index('idx_dfdv_field_id', 'field_id'),
    )

    def to_dict(self):
        return {
            'id': int(self.id or 0),
            'field_id': self.field_id,
            'field_value': self.field_value,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
        }

class DataQualityResult(db.Model):
    __tablename__ = 'data_quality_results'
    
    result_id = db.Column(db.String(32), primary_key=True)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'), nullable=False)
    table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'))
    field_id = db.Column(db.String(32), db.ForeignKey('datasource_fields.field_id'))
    table_name = db.Column(db.String(100))
    field_name = db.Column(db.String(100))
    check_type = db.Column(db.String(50), nullable=False)
    check_result = db.Column(db.Text)
    total_count = db.Column(db.BigInteger, default=0)
    valid_count = db.Column(db.BigInteger, default=0)
    invalid_count = db.Column(db.BigInteger, default=0)
    null_count = db.Column(db.BigInteger, default=0)
    unique_count = db.Column(db.BigInteger, default=0)
    duplicate_count = db.Column(db.BigInteger, default=0)
    completeness_rate = db.Column(db.Float, default=0.0)
    uniqueness_rate = db.Column(db.Float, default=0.0)
    validity_rate = db.Column(db.Float, default=0.0)
    sample_data = db.Column(db.Text)
    check_time = db.Column(db.DateTime, default=beijing_now)
    
    def to_dict(self):
        check_result = json.loads(self.check_result) if self.check_result else {}
        
        table_name = self.table_name
        field_name = self.field_name
        
        if not table_name and self.table_id:
            table = DataSourceTable.query.get(self.table_id)
            if table:
                table_name = table.table_name
        
        if not field_name and self.field_id:
            field = DataSourceField.query.get(self.field_id)
            if field:
                field_name = field.field_name
        
        return {
            'result_id': self.result_id,
            'source_id': self.source_id,
            'table_id': self.table_id,
            'table_name': table_name,
            'field_id': self.field_id,
            'field_name': field_name,
            'field_name_cn': check_result.get('field_name_cn'),
            'check_type': self.check_type,
            'check_result': check_result,
            'data_type': check_result.get('data_type'),
            'total_count': self.total_count,
            'valid_count': self.valid_count,
            'invalid_count': self.invalid_count,
            'null_count': self.null_count,
            'unique_count': self.unique_count,
            'duplicate_count': self.duplicate_count,
            'completeness_rate': round(self.completeness_rate, 2) if self.completeness_rate else 0,
            'uniqueness_rate': round(self.uniqueness_rate, 2) if self.uniqueness_rate else 0,
            'validity_rate': round(self.validity_rate, 2) if self.validity_rate else 0,
            'min_length': check_result.get('min_length', 0),
            'max_length': check_result.get('max_length', 0),
            'sample_data': json.loads(self.sample_data) if self.sample_data else [],
            'check_time': self.check_time.strftime('%Y-%m-%d %H:%M:%S') if self.check_time else None
        }

class SensitiveFieldDetection(db.Model):
    __tablename__ = 'sensitive_field_detections'
    
    detection_id = db.Column(db.String(32), primary_key=True)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'), nullable=False)
    table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'))
    field_id = db.Column(db.String(32), db.ForeignKey('datasource_fields.field_id'))
    field_name = db.Column(db.String(2000), nullable=False)
    table_name = db.Column(db.String(2000))
    sensitive_type = db.Column(db.String(50), nullable=False)
    sensitive_level = db.Column(db.String(20), default='MEDIUM')
    level_name = db.Column(db.String(500))
    total_score = db.Column(db.Float, default=0.0)
    result_type = db.Column(db.String(200))
    match_degree = db.Column(db.String(10))
    dimension_scores = db.Column(db.Text)
    detection_rule = db.Column(db.Text)
    match_count = db.Column(db.BigInteger, default=0)
    total_count = db.Column(db.BigInteger, default=0)
    match_rate = db.Column(db.Float, default=0.0)
    sample_values = db.Column(db.Text)
    is_desensitized = db.Column(db.Boolean, default=False)
    desensitize_rule = db.Column(db.Text)
    status = db.Column(db.String(20), default='DETECTED')
    detection_time = db.Column(db.DateTime, default=beijing_now)
    create_time = db.Column(db.DateTime, default=beijing_now)
    
    def to_dict(self):
        return {
            'detection_id': self.detection_id,
            'source_id': self.source_id,
            'table_id': self.table_id,
            'field_id': self.field_id,
            'field_name': self.field_name,
            'table_name': self.table_name,
            'sensitive_type': self.sensitive_type,
            'sensitive_level': self.sensitive_level,
            'level_name': self.level_name,
            'total_score': self.total_score,
            'result_type': self.result_type,
            'match_degree': self.match_degree,
            'dimension_scores': json.loads(self.dimension_scores) if self.dimension_scores else {},
            'detection_rule': self.detection_rule,
            'match_count': self.match_count,
            'total_count': self.total_count,
            'match_rate': round(self.match_rate, 2) if self.match_rate else 0,
            'sample_values': json.loads(self.sample_values) if self.sample_values else [],
            'is_desensitized': self.is_desensitized,
            'desensitize_rule': self.desensitize_rule,
            'status': self.status,
            'detection_time': self.detection_time.strftime('%Y-%m-%d %H:%M:%S') if self.detection_time else None,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None
        }

class GovernanceRule(db.Model):
    __tablename__ = 'governance_rules'
    
    rule_id = db.Column(db.String(32), primary_key=True)
    rule_name = db.Column(db.String(100), nullable=False)
    rule_type = db.Column(db.String(20), nullable=False)
    rule_config = db.Column(db.Text)
    apply_scope = db.Column(db.Text)
    detection_pattern = db.Column(db.Text)
    status = db.Column(db.String(20), default='ACTIVE')
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    creator = db.Column(db.String(50))
    description = db.Column(db.Text)
    
    def to_dict(self):
        return {
            'rule_id': self.rule_id,
            'rule_name': self.rule_name,
            'rule_type': self.rule_type,
            'rule_config': json.loads(self.rule_config) if self.rule_config else {},
            'apply_scope': json.loads(self.apply_scope) if self.apply_scope else {},
            'detection_pattern': self.detection_pattern,
            'status': self.status,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
            'creator': self.creator,
            'description': self.description
        }

class SensitiveRuleDefault(db.Model):
    __tablename__ = 'sensitive_rules_default'
    
    rule_code = db.Column(db.String(50), primary_key=True)
    rule_name = db.Column(db.String(100), nullable=False)
    rule_level = db.Column(db.String(20), nullable=False)
    level_name = db.Column(db.String(50))
    detection_pattern = db.Column(db.Text)
    data_types = db.Column(db.Text)
    length_range = db.Column(db.String(50))
    cn_keywords = db.Column(db.Text)
    en_keywords = db.Column(db.Text)
    description = db.Column(db.Text)
    validation_config = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    create_time = db.Column(db.DateTime, default=beijing_now)
    
    def to_dict(self):
        return {
            'rule_code': self.rule_code,
            'rule_name': self.rule_name,
            'rule_level': self.rule_level,
            'level_name': self.level_name,
            'detection_pattern': self.detection_pattern,
            'data_types': json.loads(self.data_types) if self.data_types else [],
            'length_range': json.loads(self.length_range) if self.length_range else [0, 999],
            'cn_keywords': json.loads(self.cn_keywords) if self.cn_keywords else {},
            'en_keywords': json.loads(self.en_keywords) if self.en_keywords else {},
            'description': self.description,
            'validation_config': json.loads(self.validation_config) if self.validation_config else None,
            'is_active': self.is_active,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None
        }

class RuleExecutionLog(db.Model):
    __tablename__ = 'rule_execution_logs'
    
    log_id = db.Column(db.String(32), primary_key=True)
    rule_id = db.Column(db.String(32), db.ForeignKey('governance_rules.rule_id'))
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'))
    table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'))
    field_id = db.Column(db.String(32), db.ForeignKey('datasource_fields.field_id'))
    execute_time = db.Column(db.DateTime, default=beijing_now)
    execute_result = db.Column(db.String(20))
    execute_duration = db.Column(db.Float, default=0.0)
    affected_count = db.Column(db.BigInteger, default=0)
    error_message = db.Column(db.Text)
    details = db.Column(db.Text)
    
    def to_dict(self):
        return {
            'log_id': self.log_id,
            'rule_id': self.rule_id,
            'source_id': self.source_id,
            'table_id': self.table_id,
            'field_id': self.field_id,
            'execute_time': self.execute_time.strftime('%Y-%m-%d %H:%M:%S') if self.execute_time else None,
            'execute_result': self.execute_result,
            'execute_duration': self.execute_duration,
            'affected_count': self.affected_count,
            'error_message': self.error_message,
            'details': json.loads(self.details) if self.details else {}
        }

class TableRelation(db.Model):
    __tablename__ = 'table_relations'
    
    relation_id = db.Column(db.String(32), primary_key=True)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'), nullable=False)
    source_table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'), nullable=False)
    target_table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'), nullable=False)
    source_field = db.Column(db.String(100))
    target_field = db.Column(db.String(100))
    relation_type = db.Column(db.String(20), default='UNKNOWN')
    confidence = db.Column(db.Float, default=0.0)
    create_time = db.Column(db.DateTime, default=beijing_now)
    
    def to_dict(self):
        return {
            'relation_id': self.relation_id,
            'source_id': self.source_id,
            'source_table_id': self.source_table_id,
            'target_table_id': self.target_table_id,
            'source_field': self.source_field,
            'target_field': self.target_field,
            'relation_type': self.relation_type,
            'confidence': self.confidence,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None
        }

class FieldLineage(db.Model):
    __tablename__ = 'field_lineage'
    
    lineage_id = db.Column(db.String(32), primary_key=True)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'), nullable=False)
    field_id = db.Column(db.String(32), db.ForeignKey('datasource_fields.field_id'))
    field_name = db.Column(db.String(100), nullable=False)
    table_name = db.Column(db.String(100))
    data_type = db.Column(db.String(50))
    source_field = db.Column(db.String(100))
    source_table = db.Column(db.String(100))
    transformation = db.Column(db.Text)
    governance_applied = db.Column(db.Text)
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    
    def to_dict(self):
        return {
            'lineage_id': self.lineage_id,
            'source_id': self.source_id,
            'field_id': self.field_id,
            'field_name': self.field_name,
            'table_name': self.table_name,
            'data_type': self.data_type,
            'source_field': self.source_field,
            'source_table': self.source_table,
            'transformation': json.loads(self.transformation) if self.transformation else {},
            'governance_applied': json.loads(self.governance_applied) if self.governance_applied else [],
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None
        }

class ExceptionRecord(db.Model):
    __tablename__ = 'exception_records'
    
    exception_id = db.Column(db.String(32), primary_key=True)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'))
    table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'))
    field_id = db.Column(db.String(32), db.ForeignKey('datasource_fields.field_id'))
    field_name = db.Column(db.String(100))
    table_name = db.Column(db.String(100))
    exception_type = db.Column(db.String(50), nullable=False)
    exception_description = db.Column(db.Text)
    exception_layer = db.Column(db.String(20))
    exception_time = db.Column(db.DateTime, default=beijing_now)
    root_cause = db.Column(db.Text)
    impact_scope = db.Column(db.Text)
    suggestions = db.Column(db.Text)
    status = db.Column(db.String(20), default='PENDING')
    create_time = db.Column(db.DateTime, default=beijing_now)
    
    def to_dict(self):
        return {
            'exception_id': self.exception_id,
            'source_id': self.source_id,
            'table_id': self.table_id,
            'field_id': self.field_id,
            'field_name': self.field_name,
            'table_name': self.table_name,
            'exception_type': self.exception_type,
            'exception_description': self.exception_description,
            'exception_layer': self.exception_layer,
            'exception_time': self.exception_time.strftime('%Y-%m-%d %H:%M:%S') if self.exception_time else None,
            'root_cause': self.root_cause,
            'impact_scope': json.loads(self.impact_scope) if self.impact_scope else [],
            'suggestions': json.loads(self.suggestions) if self.suggestions else [],
            'status': self.status,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None
        }

class SearchHistory(db.Model):
    __tablename__ = 'search_history'
    
    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    user_id = db.Column(db.String(50))
    keyword = db.Column(db.String(200), nullable=False)
    search_type = db.Column(db.String(20), default='FIELD')
    search_time = db.Column(db.DateTime, default=beijing_now)
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'keyword': self.keyword,
            'search_type': self.search_type,
            'search_time': self.search_time.strftime('%Y-%m-%d %H:%M:%S') if self.search_time else None
        }

class ProbeTask(db.Model):
    __tablename__ = 'probe_tasks'
    
    task_id = db.Column(db.String(32), primary_key=True)
    task_type = db.Column(db.String(20), nullable=False)
    source_id = db.Column(db.String(32), db.ForeignKey('data_sources.source_id'))
    table_id = db.Column(db.String(32), db.ForeignKey('datasource_tables.table_id'))
    status = db.Column(db.String(20), default='PENDING')
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)
    duration = db.Column(db.Float, default=0.0)
    error_message = db.Column(db.Text)
    results = db.Column(db.Text)
    create_time = db.Column(db.DateTime, default=beijing_now)
    creator = db.Column(db.String(50))
    
    def to_dict(self):
        try:
            source = DataSource.query.get(self.source_id) if self.source_id else None
            table = DataSourceTable.query.get(self.table_id) if self.table_id else None

            results_data = {}
            if self.results:
                try:
                    if len(self.results) > 0:
                        results_data = json.loads(self.results)
                except:
                    results_data = {}

            table_name = None
            if isinstance(results_data, dict):
                table_name = results_data.get('table_name')
            if not table_name and table:
                table_name = table.table_name
            if not table_name and isinstance(results_data, dict):
                result_table_id = results_data.get('table_id')
                if result_table_id:
                    result_table = DataSourceTable.query.get(result_table_id)
                    if result_table:
                        table_name = result_table.table_name
            if not table_name and not self.table_id:
                table_name = '全部数据表'

            return {
                'task_id': self.task_id,
                'task_type': self.task_type,
                'source_id': self.source_id,
                'source_name': source.source_name if source else None,
                'table_id': self.table_id,
                'table_name': table_name,
                'status': self.status,
                'start_time': self.start_time.strftime('%Y-%m-%d %H:%M:%S') if self.start_time else None,
                'end_time': self.end_time.strftime('%Y-%m-%d %H:%M:%S') if self.end_time else None,
                'duration': self.duration,
                'error_message': self.error_message,
                'results': results_data if isinstance(results_data, dict) else {},
                'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
                'creator': self.creator
            }
        except Exception as e:
            return {
                'task_id': self.task_id if self.task_id else None,
                'task_type': self.task_type if self.task_type else None,
                'source_id': self.source_id,
                'source_name': None,
                'table_id': self.table_id,
                'table_name': None,
                'status': self.status if self.status else None,
                'start_time': None,
                'end_time': None,
                'duration': self.duration if self.duration else 0,
                'error_message': self.error_message,
                'results': {},
                'create_time': None,
                'creator': self.creator
            }

class CodeFieldProbeTask(db.Model):
    __tablename__ = 'code_field_probe_tasks'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    task_id = db.Column(db.String(32), unique=True, nullable=False)
    task_name = db.Column(db.String(200))
    datasource_id = db.Column(db.BigInteger)
    database_name = db.Column(db.String(100))
    table_name = db.Column(db.String(200))
    params_config = db.Column(JSONB)
    status = db.Column(db.String(20), default='PENDING')
    created_at = db.Column(db.DateTime, default=beijing_now)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    duration = db.Column(db.Float, default=0.0)
    result_summary = db.Column(db.Text)
    error_message = db.Column(db.Text)
    creator = db.Column(db.String(100))

    __table_args__ = (
        db.Index('idx_cf_probe_tasks_datasource', 'datasource_id'),
        db.Index('idx_cf_probe_tasks_status', 'status'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'task_id': self.task_id,
            'task_name': self.task_name,
            'datasource_id': self.datasource_id,
            'database_name': self.database_name,
            'table_name': self.table_name,
            'params_config': parse_json_field(self.params_config, {}),
            'status': self.status,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None,
            'started_at': self.started_at.strftime('%Y-%m-%d %H:%M:%S') if self.started_at else None,
            'completed_at': self.completed_at.strftime('%Y-%m-%d %H:%M:%S') if self.completed_at else None,
            'duration': self.duration,
            'result_summary': self.result_summary,
            'error_message': self.error_message,
            'creator': self.creator
        }

class CodeFieldProbeResult(db.Model):
    __tablename__ = 'code_field_probe_results'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    task_id = db.Column(db.String(32))
    database_name = db.Column(db.String(100))
    table_name = db.Column(db.String(200))
    params_config = db.Column(db.Text)
    field_name = db.Column(db.String(100), nullable=False)
    data_type = db.Column(db.String(50))
    is_nullable = db.Column(db.Boolean, default=True)
    probe_result = db.Column(db.String(20))
    result_sub_type = db.Column(db.String(30))
    enum_count = db.Column(db.Integer, default=0)
    enum_samples = db.Column(JSONB)
    judgment_details = db.Column(JSONB)
    standard_code_match = db.Column(JSONB)
    total_count = db.Column(db.BigInteger, default=0)
    distinct_count = db.Column(db.BigInteger, default=0)
    probed_at = db.Column(db.DateTime, default=beijing_now)

    __table_args__ = (
        db.Index('idx_cf_probe_results_task', 'task_id'),
    )

    def to_dict(self):
        enum_samples = parse_json_field(self.enum_samples, [])
        judgment_details = parse_json_field(self.judgment_details, {})
        standard_code_match = parse_json_field(self.standard_code_match, None)

        return {
            'id': self.id,
            'task_id': self.task_id,
            'database_name': self.database_name,
            'table_name': self.table_name,
            'field_name': self.field_name,
            'data_type': self.data_type,
            'is_nullable': self.is_nullable,
            'probe_result': self.probe_result,
            'result_sub_type': self.result_sub_type,
            'enum_count': self.enum_count,
            'enum_samples': enum_samples,
            'judgment_details': judgment_details,
            'standard_code_match': standard_code_match,
            'total_count': self.total_count,
            'distinct_count': self.distinct_count,
            'probed_at': self.probed_at.strftime('%Y-%m-%d %H:%M:%S') if self.probed_at else None
        }

class CodeFieldEnumValue(db.Model):
    __tablename__ = 'code_field_enum_values'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    result_id = db.Column(
        db.BigInteger,
        db.ForeignKey('code_field_probe_results.id', ondelete='CASCADE')
    )
    enum_value = db.Column(db.Text)
    value_count = db.Column(db.BigInteger, default=0)
    value_frequency = db.Column(db.Numeric(10, 4), default=0)
    value_length = db.Column(db.Integer, default=0)
    value_type = db.Column(db.String(20))

    __table_args__ = (
        db.Index('idx_cf_enum_values_result', 'result_id'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'result_id': self.result_id,
            'enum_value': self.enum_value,
            'value_count': self.value_count,
            'value_frequency': self.value_frequency,
            'value_length': self.value_length,
            'value_type': self.value_type
        }

class CodeFieldRulesConfig(db.Model):
    __tablename__ = 'code_field_rules_config'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    rule_category = db.Column(db.String(50))
    rule_code = db.Column(db.String(50), unique=True, nullable=False)
    rule_name = db.Column(db.String(100))
    rule_params = db.Column(JSONB)
    is_enabled = db.Column(db.Boolean, default=True)
    priority = db.Column(db.Integer, default=0)
    version = db.Column(db.String(20))
    effective_time = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'id': self.id,
            'rule_category': self.rule_category,
            'rule_code': self.rule_code,
            'rule_name': self.rule_name,
            'rule_params': parse_json_field(self.rule_params, {}),
            'is_enabled': self.is_enabled,
            'priority': self.priority,
            'version': self.version,
            'effective_time': self.effective_time.strftime('%Y-%m-%d %H:%M:%S') if self.effective_time else None,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None,
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None
        }

class StandardCodeInfo(db.Model):
    __tablename__ = 'standard_code_info'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    code_table_id = db.Column(db.String(32), unique=True, nullable=False)
    category = db.Column(db.String(100))
    code_name = db.Column(db.String(200), nullable=False)
    english_name = db.Column(db.String(200))
    encoding_rule = db.Column(db.String(500))
    description = db.Column(db.Text)
    standard_status = db.Column(db.String(20))
    item_count = db.Column(db.Integer, default=0)
    creator = db.Column(db.String(100))
    is_enabled = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'id': self.id,
            'code_table_id': self.code_table_id,
            'category': self.category,
            'code_name': self.code_name,
            'english_name': self.english_name,
            'encoding_rule': self.encoding_rule,
            'description': self.description,
            'standard_status': self.standard_status,
            'item_count': self.item_count,
            'creator': self.creator,
            'is_enabled': self.is_enabled,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None,
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None
        }

class StandardCodeItem(db.Model):
    __tablename__ = 'standard_code_items'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    code_table_id = db.Column(
        db.String(32),
        db.ForeignKey('standard_code_info.code_table_id', ondelete='CASCADE'),
        nullable=False
    )
    code_type = db.Column(db.String(200))
    code_value = db.Column(db.String(100), nullable=False)
    code_name = db.Column(db.Text)
    parent_code = db.Column(db.String(100))
    code_description = db.Column(db.Text)
    sort_order = db.Column(db.Integer, default=0)
    is_enabled = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=beijing_now)

    __table_args__ = (
        db.Index('idx_std_code_items_table', 'code_table_id'),
        db.Index('idx_std_code_items_value', 'code_value'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'code_table_id': self.code_table_id,
            'code_type': self.code_type,
            'code_number': self.code_value,
            'code_value': self.code_value,
            'code_name': self.code_name,
            'parent_code': self.parent_code,
            'code_description': self.code_description,
            'sort_order': self.sort_order,
            'is_enabled': self.is_enabled,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }

class TagTaxonomyItem(db.Model):
    __tablename__ = 'tag_taxonomy_items'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    tag_type = db.Column(db.String(20), nullable=False, index=True)  # business / lifecycle
    level = db.Column(db.Integer, nullable=False, default=1)  # 1 / 2
    parent_id = db.Column(db.Integer, db.ForeignKey('tag_taxonomy_items.id'), index=True)
    tag_code = db.Column(db.String(100), nullable=False, index=True)
    tag_name = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(400))
    status = db.Column(db.String(20), nullable=False, default='enabled')  # enabled / disabled
    sort_order = db.Column(db.Integer, nullable=False, default=100)
    synonyms_json = db.Column(db.Text)
    include_keywords_json = db.Column(db.Text)
    exclude_keywords_json = db.Column(db.Text)
    notes = db.Column(db.Text)
    is_deleted = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    parent = db.relationship(
        'TagTaxonomyItem',
        remote_side=[id],
        backref=db.backref('children', lazy='dynamic')
    )

    __table_args__ = (
        db.Index('idx_tag_taxonomy_type_level', 'tag_type', 'level'),
    )

    def to_dict(self):
        synonyms = parse_json_field(self.synonyms_json, [])
        include_keywords = parse_json_field(self.include_keywords_json, [])
        exclude_keywords = parse_json_field(self.exclude_keywords_json, [])
        return {
            'id': self.id,
            'tag_type': self.tag_type,
            'level': int(self.level or 1),
            'parent_id': self.parent_id,
            'tag_code': self.tag_code,
            'tag_name': self.tag_name,
            'full_name': self.full_name,
            'status': self.status or 'enabled',
            'sort_order': int(self.sort_order or 100),
            'synonyms': synonyms if isinstance(synonyms, list) else [],
            'include_keywords': include_keywords if isinstance(include_keywords, list) else [],
            'exclude_keywords': exclude_keywords if isinstance(exclude_keywords, list) else [],
            'notes': self.notes,
            'is_deleted': bool(self.is_deleted),
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None,
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None
        }

class TableLevelProbeResult(db.Model):
    __tablename__ = 'table_level_probe_results'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    source_id = db.Column(db.String(32), nullable=False, index=True)
    table_id = db.Column(db.String(32), index=True)
    table_name = db.Column(db.String(200), nullable=False, index=True)
    table_name_cn = db.Column(db.String(200))
    schema_name = db.Column(db.String(100))
    row_count = db.Column(db.BigInteger, default=0)
    table_type = db.Column(db.String(20))
    table_type_label = db.Column(db.String(20))
    table_type_confidence = db.Column(db.Float, default=0.0)
    rule_table_type = db.Column(db.String(20))
    rule_confidence = db.Column(db.Float)
    rule_detail_json = db.Column(db.Text)
    ai_table_type = db.Column(db.String(20))
    ai_confidence = db.Column(db.Float)
    ai_reason = db.Column(db.Text)
    ai_model = db.Column(db.String(100))
    ai_status = db.Column(db.String(20))
    ai_error = db.Column(db.Text)
    ai_business_tags = db.Column(db.Text)
    ai_business_tags_conf = db.Column(db.Text)
    ai_business_tags_reason = db.Column(db.Text)
    final_table_type = db.Column(db.String(20))
    final_confidence = db.Column(db.Float)
    decision_source = db.Column(db.String(20))
    judged_at = db.Column(db.DateTime)
    final_business_tags = db.Column(db.Text)
    business_tags_source = db.Column(db.String(20))
    lifecycle_stage_lv1 = db.Column(db.String(200))
    lifecycle_stage_lv2 = db.Column(db.String(200))
    lifecycle_stage_full = db.Column(db.String(500))
    lifecycle_confidence = db.Column(db.Float)
    lifecycle_source = db.Column(db.String(20))
    analysis_report_text = db.Column(db.Text)
    analysis_report_json = db.Column(db.Text)
    analysis_report_status = db.Column(db.String(20))
    analysis_report_model = db.Column(db.String(100))
    analysis_report_error = db.Column(db.Text)
    analysis_report_generated_at = db.Column(db.DateTime)
    analysis_input_snapshot_json = db.Column(db.Text)
    analysis_elapsed_ms = db.Column(db.Integer)
    business_semantic_json = db.Column(db.Text)
    business_semantic_status = db.Column(db.String(20))
    business_semantic_model = db.Column(db.String(100))
    business_semantic_error = db.Column(db.Text)
    business_semantic_generated_at = db.Column(db.DateTime)

    physical_primary_keys = db.Column(db.Text)
    logical_primary_keys = db.Column(db.Text)

    time_increment_field = db.Column(db.String(100))
    time_increment_min = db.Column(db.String(100))
    time_increment_max = db.Column(db.String(100))
    avg_daily_increment_7d = db.Column(db.Float)
    increment_trend_7d = db.Column(db.Text)

    sensitive_field_count = db.Column(db.Integer, default=0)
    high_completeness_fields = db.Column(db.Integer, default=0)
    mid_completeness_fields = db.Column(db.Integer, default=0)
    low_completeness_fields = db.Column(db.Integer, default=0)

    code_field_count = db.Column(db.Integer, default=0)
    suspect_field_count = db.Column(db.Integer, default=0)
    non_code_field_count = db.Column(db.Integer, default=0)
    logical_foreign_key_count = db.Column(db.Integer, default=0)
    avg_standard_match_rate = db.Column(db.Float)

    quality_last_probe_time = db.Column(db.DateTime)
    sensitive_last_probe_time = db.Column(db.DateTime)
    code_last_probe_time = db.Column(db.DateTime)

    aggregated_at = db.Column(db.DateTime, default=beijing_now, index=True)
    task_id = db.Column(db.String(32), index=True)

    __table_args__ = (
        db.UniqueConstraint('source_id', 'table_name', name='uq_tl_source_table_name'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'source_id': self.source_id,
            'table_id': self.table_id,
            'table_name': self.table_name,
            'table_name_cn': self.table_name_cn,
            'schema_name': self.schema_name,
            'row_count': int(self.row_count or 0),
            'table_type': self.table_type,
            'table_type_label': self.table_type_label,
            'table_type_confidence': round(float(self.table_type_confidence or 0), 2),
            'rule_table_type': self.rule_table_type,
            'rule_confidence': round(float(self.rule_confidence or 0), 2) if self.rule_confidence is not None else None,
            'rule_detail': parse_json_field(self.rule_detail_json, {}),
            'ai_table_type': self.ai_table_type,
            'ai_confidence': round(float(self.ai_confidence or 0), 2) if self.ai_confidence is not None else None,
            'ai_reason': self.ai_reason,
            'ai_model': self.ai_model,
            'ai_status': self.ai_status,
            'ai_error': self.ai_error,
            'ai_business_tags': parse_json_field(self.ai_business_tags, []),
            'ai_business_tags_conf': parse_json_field(self.ai_business_tags_conf, []),
            'ai_business_tags_reason': parse_json_field(self.ai_business_tags_reason, []),
            'final_table_type': self.final_table_type or self.table_type,
            'final_confidence': round(float(self.final_confidence or 0), 2) if self.final_confidence is not None else (round(float(self.table_type_confidence or 0), 2) if self.table_type_confidence is not None else None),
            'decision_source': self.decision_source or 'RULE',
            'judged_at': self.judged_at.strftime('%Y-%m-%d %H:%M:%S') if self.judged_at else None,
            'final_business_tags': parse_json_field(self.final_business_tags, []),
            'business_tags_source': self.business_tags_source or 'RULE',
            'lifecycle_stage_lv1': self.lifecycle_stage_lv1,
            'lifecycle_stage_lv2': self.lifecycle_stage_lv2,
            'lifecycle_stage_full': self.lifecycle_stage_full,
            'lifecycle_confidence': round(float(self.lifecycle_confidence or 0), 2) if self.lifecycle_confidence is not None else None,
            'lifecycle_source': self.lifecycle_source or 'RULE',
            'analysis_report_text': self.analysis_report_text,
            'analysis_report_json': parse_json_field(self.analysis_report_json, {}),
            'analysis_report_status': self.analysis_report_status,
            'analysis_report_model': self.analysis_report_model,
            'analysis_report_error': self.analysis_report_error,
            'analysis_report_generated_at': self.analysis_report_generated_at.strftime('%Y-%m-%d %H:%M:%S') if self.analysis_report_generated_at else None,
            'analysis_input_snapshot': parse_json_field(self.analysis_input_snapshot_json, {}),
            'analysis_elapsed_ms': int(self.analysis_elapsed_ms or 0) if self.analysis_elapsed_ms is not None else None,
            'business_semantic': parse_json_field(self.business_semantic_json, {}),
            'business_semantic_status': self.business_semantic_status,
            'business_semantic_model': self.business_semantic_model,
            'business_semantic_error': self.business_semantic_error,
            'business_semantic_generated_at': self.business_semantic_generated_at.strftime('%Y-%m-%d %H:%M:%S') if self.business_semantic_generated_at else None,
            'physical_primary_keys': parse_json_field(self.physical_primary_keys, []),
            'logical_primary_keys': parse_json_field(self.logical_primary_keys, []),
            'time_increment_field': self.time_increment_field,
            'time_increment_min': self.time_increment_min,
            'time_increment_max': self.time_increment_max,
            'avg_daily_increment_7d': self.avg_daily_increment_7d,
            'daily_increment_trend_7d': parse_json_field(self.increment_trend_7d, []),
            'sensitive_field_count': int(self.sensitive_field_count or 0),
            'high_completeness_fields': int(self.high_completeness_fields or 0),
            'mid_completeness_fields': int(self.mid_completeness_fields or 0),
            'low_completeness_fields': int(self.low_completeness_fields or 0),
            'code_field_count': int(self.code_field_count or 0),
            'suspect_field_count': int(self.suspect_field_count or 0),
            'non_code_field_count': int(self.non_code_field_count or 0),
            'logical_foreign_key_count': int(self.logical_foreign_key_count or 0),
            'avg_standard_match_rate': round(float(self.avg_standard_match_rate or 0), 2) if self.avg_standard_match_rate is not None else None,
            'quality_last_probe_time': self.quality_last_probe_time.strftime('%Y-%m-%d %H:%M:%S') if self.quality_last_probe_time else None,
            'sensitive_last_probe_time': self.sensitive_last_probe_time.strftime('%Y-%m-%d %H:%M:%S') if self.sensitive_last_probe_time else None,
            'code_last_probe_time': self.code_last_probe_time.strftime('%Y-%m-%d %H:%M:%S') if self.code_last_probe_time else None,
            'aggregated_at': self.aggregated_at.strftime('%Y-%m-%d %H:%M:%S') if self.aggregated_at else None,
            'task_id': self.task_id
        }


def _format_dt(value):
    return value.strftime('%Y-%m-%d %H:%M:%S') if value else None


class SysUser(db.Model):
    __tablename__ = 'sys_users'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    user_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    username = db.Column(db.String(100), unique=True, nullable=False, index=True)
    display_name = db.Column(db.String(100))
    password_hash = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(200))
    mobile = db.Column(db.String(50))
    status = db.Column(db.String(20), nullable=False, default='ACTIVE', index=True)
    is_super_admin = db.Column(db.Boolean, nullable=False, default=False)
    last_login_at = db.Column(db.DateTime)
    last_login_ip = db.Column(db.String(64))
    password_changed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    created_by = db.Column(db.String(32))
    remarks = db.Column(db.Text)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'username': self.username,
            'display_name': self.display_name,
            'email': self.email,
            'mobile': self.mobile,
            'status': self.status,
            'is_super_admin': bool(self.is_super_admin),
            'last_login_at': _format_dt(self.last_login_at),
            'last_login_ip': self.last_login_ip,
            'password_changed_at': _format_dt(self.password_changed_at),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'created_by': self.created_by,
            'remarks': self.remarks,
        }


class SysRole(db.Model):
    __tablename__ = 'sys_roles'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    role_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    role_code = db.Column(db.String(100), unique=True, nullable=False, index=True)
    role_name = db.Column(db.String(100), nullable=False)
    role_desc = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='ACTIVE', index=True)
    is_system = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    created_by = db.Column(db.String(32))

    def to_dict(self):
        return {
            'id': self.id,
            'role_id': self.role_id,
            'role_code': self.role_code,
            'role_name': self.role_name,
            'role_desc': self.role_desc,
            'status': self.status,
            'is_system': bool(self.is_system),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'created_by': self.created_by,
        }


class SysPermission(db.Model):
    __tablename__ = 'sys_permissions'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    perm_code = db.Column(db.String(120), unique=True, nullable=False, index=True)
    perm_name = db.Column(db.String(120), nullable=False)
    perm_group = db.Column(db.String(80), nullable=False, index=True)
    perm_desc = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='ACTIVE', index=True)
    is_system = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'id': self.id,
            'perm_code': self.perm_code,
            'perm_name': self.perm_name,
            'perm_group': self.perm_group,
            'perm_desc': self.perm_desc,
            'status': self.status,
            'is_system': bool(self.is_system),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
        }


class SysUserRole(db.Model):
    __tablename__ = 'sys_user_roles'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    user_id = db.Column(db.String(32), nullable=False, index=True)
    role_id = db.Column(db.String(32), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now)
    created_by = db.Column(db.String(32))

    __table_args__ = (
        db.UniqueConstraint('user_id', 'role_id', name='uq_sys_user_role'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'role_id': self.role_id,
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class SysRolePermission(db.Model):
    __tablename__ = 'sys_role_permissions'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    role_id = db.Column(db.String(32), nullable=False, index=True)
    perm_code = db.Column(db.String(120), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now)
    created_by = db.Column(db.String(32))

    __table_args__ = (
        db.UniqueConstraint('role_id', 'perm_code', name='uq_sys_role_perm'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'role_id': self.role_id,
            'perm_code': self.perm_code,
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class SysUserScope(db.Model):
    __tablename__ = 'sys_user_scopes'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    user_id = db.Column(db.String(32), nullable=False, index=True)
    scope_type = db.Column(db.String(50), nullable=False, index=True)  # datasource / schema / table
    scope_value = db.Column(db.String(300), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now)
    created_by = db.Column(db.String(32))

    __table_args__ = (
        db.UniqueConstraint('user_id', 'scope_type', 'scope_value', name='uq_sys_user_scope'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'scope_type': self.scope_type,
            'scope_value': self.scope_value,
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class SysAuthSession(db.Model):
    __tablename__ = 'sys_auth_sessions'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    session_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    user_id = db.Column(db.String(32), nullable=False, index=True)
    refresh_token_hash = db.Column(db.String(128), nullable=False, index=True)
    token_version = db.Column(db.Integer, nullable=False, default=1)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    last_used_at = db.Column(db.DateTime)
    revoked_at = db.Column(db.DateTime, index=True)
    revoke_reason = db.Column(db.String(120))
    login_ip = db.Column(db.String(64))
    user_agent = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'id': self.id,
            'session_id': self.session_id,
            'user_id': self.user_id,
            'token_version': self.token_version,
            'expires_at': _format_dt(self.expires_at),
            'last_used_at': _format_dt(self.last_used_at),
            'revoked_at': _format_dt(self.revoked_at),
            'revoke_reason': self.revoke_reason,
            'login_ip': self.login_ip,
            'user_agent': self.user_agent,
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
        }


class SysAuditLog(db.Model):
    __tablename__ = 'sys_audit_logs'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    log_id = db.Column(db.String(40), unique=True, nullable=False, index=True)
    user_id = db.Column(db.String(32), index=True)
    username = db.Column(db.String(100))
    action = db.Column(db.String(120), nullable=False, index=True)
    resource_type = db.Column(db.String(80), index=True)
    resource_id = db.Column(db.String(100))
    http_method = db.Column(db.String(16))
    request_path = db.Column(db.String(500))
    client_ip = db.Column(db.String(64))
    status_code = db.Column(db.Integer)
    message = db.Column(db.String(500))
    details_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'log_id': self.log_id,
            'user_id': self.user_id,
            'username': self.username,
            'action': self.action,
            'resource_type': self.resource_type,
            'resource_id': self.resource_id,
            'http_method': self.http_method,
            'request_path': self.request_path,
            'client_ip': self.client_ip,
            'status_code': self.status_code,
            'message': self.message,
            'details': parse_json_field(self.details_json, {}),
            'created_at': _format_dt(self.created_at),
        }


class AiAskSession(db.Model):
    __tablename__ = 'ai_ask_sessions'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    session_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_name = db.Column(db.String(200), nullable=False)
    source_id = db.Column(db.String(32), index=True)
    status = db.Column(db.String(20), nullable=False, default='ACTIVE', index=True)
    context_json = db.Column(db.Text)
    last_message_at = db.Column(db.DateTime, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    creator = db.Column(db.String(50))

    def to_dict(self):
        return {
            'id': self.id,
            'session_id': self.session_id,
            'session_name': self.session_name,
            'source_id': self.source_id,
            'status': self.status,
            'context': parse_json_field(self.context_json, {}),
            'last_message_at': _format_dt(self.last_message_at),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'creator': self.creator,
        }


class AiAskMessage(db.Model):
    __tablename__ = 'ai_ask_messages'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    message_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False, default='USER', index=True)
    content_text = db.Column(db.Text)
    content_json = db.Column(db.Text)
    attachments_json = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='SENT', index=True)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    creator = db.Column(db.String(50))

    def to_dict(self):
        return {
            'id': self.id,
            'message_id': self.message_id,
            'session_id': self.session_id,
            'role': self.role,
            'content_text': self.content_text,
            'content': parse_json_field(self.content_json, {}),
            'attachments': parse_json_field(self.attachments_json, []),
            'status': self.status,
            'created_at': _format_dt(self.created_at),
            'creator': self.creator,
        }


class AiAskAttachment(db.Model):
    __tablename__ = 'ai_ask_attachments'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    attachment_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    message_id = db.Column(db.String(32), nullable=False, index=True)
    file_path = db.Column(db.String(800), nullable=False)
    filename = db.Column(db.String(260))
    original_filename = db.Column(db.String(260))
    mime_type = db.Column(db.String(120))
    file_size_bytes = db.Column(db.BigInteger)
    extra_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'attachment_id': self.attachment_id,
            'session_id': self.session_id,
            'message_id': self.message_id,
            'file_path': self.file_path,
            'filename': self.filename,
            'original_filename': self.original_filename,
            'mime_type': self.mime_type,
            'file_size_bytes': self.file_size_bytes,
            'extra': parse_json_field(self.extra_json, {}),
            'created_at': _format_dt(self.created_at),
        }


class AiAskTask(db.Model):
    __tablename__ = 'ai_ask_tasks'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    task_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    message_id = db.Column(db.String(32), nullable=False, index=True)
    source_id = db.Column(db.String(32), index=True)
    task_type = db.Column(db.String(50), nullable=False, default='CHAT_ANALYSIS', index=True)
    task_mode = db.Column(db.String(20), nullable=False, default='CHAT', index=True)
    analysis_type = db.Column(db.String(80), nullable=False, default='general', index=True)
    skill_code = db.Column(db.String(80), index=True)
    skill_version = db.Column(db.Integer, default=1)
    skill_run_id = db.Column(db.String(32), index=True)
    status = db.Column(db.String(20), nullable=False, default='PENDING', index=True)
    input_json = db.Column(db.Text)
    plan_json = db.Column(db.Text)
    memory_state_json = db.Column(db.Text)
    active_plan_step = db.Column(db.String(120), index=True)
    output_result_id = db.Column(db.String(32), index=True)
    error_message = db.Column(db.Text)
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)
    duration_sec = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    creator = db.Column(db.String(50))

    def to_dict(self):
        return {
            'id': self.id,
            'task_id': self.task_id,
            'session_id': self.session_id,
            'message_id': self.message_id,
            'source_id': self.source_id,
            'task_type': self.task_type,
            'task_mode': self.task_mode,
            'analysis_type': self.analysis_type,
            'skill_code': self.skill_code,
            'skill_version': int(self.skill_version or 1),
            'skill_run_id': self.skill_run_id,
            'status': self.status,
            'input': parse_json_field(self.input_json, {}),
            'plan': parse_json_field(self.plan_json, {}),
            'memory_state': parse_json_field(self.memory_state_json, {}),
            'active_plan_step': self.active_plan_step,
            'output_result_id': self.output_result_id,
            'error_message': self.error_message,
            'started_at': _format_dt(self.started_at),
            'ended_at': _format_dt(self.ended_at),
            'duration_sec': float(self.duration_sec or 0.0),
            'created_at': _format_dt(self.created_at),
            'creator': self.creator,
        }


class AiAskResult(db.Model):
    __tablename__ = 'ai_ask_results'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    result_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    task_id = db.Column(db.String(32), nullable=False, index=True)
    source_id = db.Column(db.String(32), index=True)
    result_type = db.Column(db.String(80), nullable=False, default='general', index=True)
    skill_code = db.Column(db.String(80), index=True)
    skill_version = db.Column(db.Integer, default=1)
    result_view_type = db.Column(db.String(20), default='mixed')
    title = db.Column(db.String(200))
    summary_text = db.Column(db.Text)
    detail_markdown = db.Column(db.Text)
    structured_json = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='SUCCESS', index=True)
    model_name = db.Column(db.String(120))
    tokens_input = db.Column(db.Integer, default=0)
    tokens_output = db.Column(db.Integer, default=0)
    generated_at = db.Column(db.DateTime, default=beijing_now, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'result_id': self.result_id,
            'session_id': self.session_id,
            'task_id': self.task_id,
            'source_id': self.source_id,
            'result_type': self.result_type,
            'skill_code': self.skill_code,
            'skill_version': int(self.skill_version or 1),
            'result_view_type': self.result_view_type,
            'title': self.title,
            'summary_text': self.summary_text,
            'detail_markdown': self.detail_markdown,
            'structured': parse_json_field(self.structured_json, {}),
            'status': self.status,
            'model_name': self.model_name,
            'tokens_input': int(self.tokens_input or 0),
            'tokens_output': int(self.tokens_output or 0),
            'generated_at': _format_dt(self.generated_at),
            'created_at': _format_dt(self.created_at),
        }


class AiAskResultEvidence(db.Model):
    __tablename__ = 'ai_ask_result_evidences'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    result_id = db.Column(db.String(32), nullable=False, index=True)
    evidence_type = db.Column(db.String(80), nullable=False, index=True)
    evidence_key = db.Column(db.String(200), nullable=False, index=True)
    evidence_value = db.Column(db.Text)
    score = db.Column(db.Float)
    extra_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'result_id': self.result_id,
            'evidence_type': self.evidence_type,
            'evidence_key': self.evidence_key,
            'evidence_value': self.evidence_value,
            'score': float(self.score) if self.score is not None else None,
            'extra': parse_json_field(self.extra_json, {}),
            'created_at': _format_dt(self.created_at),
        }


class AiAskAgentMemoryBlock(db.Model):
    __tablename__ = 'ai_ask_agent_memory_blocks'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    block_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    task_id = db.Column(db.String(32), nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    block_type = db.Column(db.String(40), nullable=False, index=True)  # raw / summary / episodic / working
    block_scope = db.Column(db.String(80), index=True)
    source_ref = db.Column(db.String(120), index=True)
    summary_text = db.Column(db.Text)
    content_json = db.Column(db.Text)
    tokens_est = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), nullable=False, default='ACTIVE', index=True)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'block_id': self.block_id,
            'task_id': self.task_id,
            'session_id': self.session_id,
            'block_type': self.block_type,
            'block_scope': self.block_scope,
            'source_ref': self.source_ref,
            'summary_text': self.summary_text,
            'content': parse_json_field(self.content_json, {}),
            'tokens_est': int(self.tokens_est or 0),
            'status': self.status,
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
        }


class AiAskAgentPlanStep(db.Model):
    __tablename__ = 'ai_ask_agent_plan_steps'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    plan_step_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    task_id = db.Column(db.String(32), nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    run_id = db.Column(db.String(32), index=True)
    parent_plan_step_id = db.Column(db.String(32), index=True)
    step_no = db.Column(db.Integer, default=1, index=True)
    step_code = db.Column(db.String(120), nullable=False, index=True)
    step_name = db.Column(db.String(200))
    step_type = db.Column(db.String(40), nullable=False, default='AGENT', index=True)
    status = db.Column(db.String(20), nullable=False, default='PENDING', index=True)
    goal_text = db.Column(db.Text)
    acceptance_text = db.Column(db.Text)
    dependency_json = db.Column(db.Text)
    input_json = db.Column(db.Text)
    output_json = db.Column(db.Text)
    error_message = db.Column(db.Text)
    duration_ms = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)

    def to_dict(self):
        return {
            'id': self.id,
            'plan_step_id': self.plan_step_id,
            'task_id': self.task_id,
            'session_id': self.session_id,
            'run_id': self.run_id,
            'parent_plan_step_id': self.parent_plan_step_id,
            'step_no': int(self.step_no or 0),
            'step_code': self.step_code,
            'step_name': self.step_name,
            'step_type': self.step_type,
            'status': self.status,
            'goal_text': self.goal_text,
            'acceptance_text': self.acceptance_text,
            'dependencies': parse_json_field(self.dependency_json, []),
            'input': parse_json_field(self.input_json, {}),
            'output': parse_json_field(self.output_json, {}),
            'error_message': self.error_message,
            'duration_ms': int(self.duration_ms or 0),
            'created_at': _format_dt(self.created_at),
            'started_at': _format_dt(self.started_at),
            'ended_at': _format_dt(self.ended_at),
        }


class AiAskAgentRetrievalHit(db.Model):
    __tablename__ = 'ai_ask_agent_retrieval_hits'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    hit_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    task_id = db.Column(db.String(32), nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    run_id = db.Column(db.String(32), index=True)
    step_code = db.Column(db.String(120), index=True)
    turn_no = db.Column(db.Integer, default=1, index=True)
    source_type = db.Column(db.String(80), nullable=False, index=True)
    source_ref = db.Column(db.String(200), index=True)
    score = db.Column(db.Float, default=0.0)
    snippet_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'hit_id': self.hit_id,
            'task_id': self.task_id,
            'session_id': self.session_id,
            'run_id': self.run_id,
            'step_code': self.step_code,
            'turn_no': int(self.turn_no or 0),
            'source_type': self.source_type,
            'source_ref': self.source_ref,
            'score': float(self.score or 0.0),
            'snippet': parse_json_field(self.snippet_json, {}),
            'created_at': _format_dt(self.created_at),
        }


class AiAskGraphSnapshot(db.Model):
    __tablename__ = 'ai_ask_graph_snapshots'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    snapshot_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    task_id = db.Column(db.String(32), nullable=False, index=True)
    result_id = db.Column(db.String(32), nullable=False, index=True)
    graph_type = db.Column(db.String(80), nullable=False, default='table_relation', index=True)
    graph_json = db.Column(db.Text)
    node_count = db.Column(db.Integer, default=0)
    edge_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)

    def to_dict(self):
        graph_payload = parse_json_field(self.graph_json, {})
        return {
            'id': self.id,
            'snapshot_id': self.snapshot_id,
            'session_id': self.session_id,
            'task_id': self.task_id,
            'result_id': self.result_id,
            'graph_type': self.graph_type,
            'graph': graph_payload,
            'node_count': int(self.node_count or len(graph_payload.get('nodes') or [])),
            'edge_count': int(self.edge_count or len(graph_payload.get('edges') or [])),
            'created_at': _format_dt(self.created_at),
        }


class AiAskTemplate(db.Model):
    __tablename__ = 'ai_ask_templates'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    template_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    template_code = db.Column(db.String(120), unique=True, nullable=False, index=True)
    template_name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(80), index=True)
    prompt_text = db.Column(db.Text, nullable=False)
    output_schema_json = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='ACTIVE', index=True)
    is_system = db.Column(db.Boolean, nullable=False, default=True)
    sort_order = db.Column(db.Integer, nullable=False, default=100)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'id': self.id,
            'template_id': self.template_id,
            'template_code': self.template_code,
            'template_name': self.template_name,
            'category': self.category,
            'prompt_text': self.prompt_text,
            'output_schema': parse_json_field(self.output_schema_json, {}),
            'status': self.status,
            'is_system': bool(self.is_system),
            'sort_order': int(self.sort_order or 0),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
        }


class AiAskSkill(db.Model):
    __tablename__ = 'ai_ask_skills'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    skill_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    skill_code = db.Column(db.String(120), unique=True, nullable=False, index=True)
    skill_name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='DRAFT', index=True)
    version_no = db.Column(db.Integer, nullable=False, default=1)
    routing_keywords_json = db.Column(db.Text)
    runtime_config_json = db.Column(db.Text)
    output_contract_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now, index=True)
    created_by = db.Column(db.String(50))
    updated_by = db.Column(db.String(50))

    def to_dict(self):
        return {
            'id': self.id,
            'skill_id': self.skill_id,
            'skill_code': self.skill_code,
            'skill_name': self.skill_name,
            'description': self.description,
            'status': self.status,
            'version_no': int(self.version_no or 1),
            'routing_keywords': parse_json_field(self.routing_keywords_json, []),
            'runtime_config': parse_json_field(self.runtime_config_json, {}),
            'output_contract': parse_json_field(self.output_contract_json, {}),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'created_by': self.created_by,
            'updated_by': self.updated_by,
        }


class AiAskSkillStep(db.Model):
    __tablename__ = 'ai_ask_skill_steps'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    step_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    skill_code = db.Column(db.String(120), nullable=False, index=True)
    step_code = db.Column(db.String(120), nullable=False, index=True)
    step_name = db.Column(db.String(200), nullable=False)
    step_type = db.Column(db.String(40), nullable=False, default='RULE')
    step_order = db.Column(db.Integer, nullable=False, default=100)
    enabled = db.Column(db.Boolean, nullable=False, default=True, index=True)
    input_contract_json = db.Column(db.Text)
    output_contract_json = db.Column(db.Text)
    runtime_config_json = db.Column(db.Text)
    timeout_sec = db.Column(db.Integer, default=120)
    retry_count = db.Column(db.Integer, default=1)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now, index=True)

    __table_args__ = (
        db.UniqueConstraint('skill_code', 'step_code', name='uq_ai_ask_skill_step_code'),
        db.Index('idx_ai_ask_skill_steps_skill_order', 'skill_code', 'step_order'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'step_id': self.step_id,
            'skill_code': self.skill_code,
            'step_code': self.step_code,
            'step_name': self.step_name,
            'step_type': self.step_type,
            'step_order': int(self.step_order or 0),
            'enabled': bool(self.enabled),
            'input_contract': parse_json_field(self.input_contract_json, {}),
            'output_contract': parse_json_field(self.output_contract_json, {}),
            'runtime_config': parse_json_field(self.runtime_config_json, {}),
            'timeout_sec': int(self.timeout_sec or 0),
            'retry_count': int(self.retry_count or 0),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
        }


class AiAskSkillRun(db.Model):
    __tablename__ = 'ai_ask_skill_runs'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    run_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    task_id = db.Column(db.String(32), index=True)
    session_id = db.Column(db.String(32), index=True)
    source_id = db.Column(db.String(32), index=True)
    skill_code = db.Column(db.String(120), nullable=False, index=True)
    skill_version = db.Column(db.Integer, nullable=False, default=1)
    analysis_type = db.Column(db.String(80), default='general', index=True)
    status = db.Column(db.String(20), nullable=False, default='PENDING', index=True)
    input_payload_json = db.Column(db.Text)
    output_payload_json = db.Column(db.Text)
    error_message = db.Column(db.Text)
    tokens_input = db.Column(db.Integer, default=0)
    tokens_output = db.Column(db.Integer, default=0)
    duration_sec = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)
    created_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'run_id': self.run_id,
            'task_id': self.task_id,
            'session_id': self.session_id,
            'source_id': self.source_id,
            'skill_code': self.skill_code,
            'skill_version': int(self.skill_version or 1),
            'analysis_type': self.analysis_type,
            'status': self.status,
            'input_payload': parse_json_field(self.input_payload_json, {}),
            'output_payload': parse_json_field(self.output_payload_json, {}),
            'error_message': self.error_message,
            'tokens_input': int(self.tokens_input or 0),
            'tokens_output': int(self.tokens_output or 0),
            'duration_sec': float(self.duration_sec or 0),
            'created_at': _format_dt(self.created_at),
            'started_at': _format_dt(self.started_at),
            'ended_at': _format_dt(self.ended_at),
            'created_by': self.created_by,
        }


class AiAskSkillRunStep(db.Model):
    __tablename__ = 'ai_ask_skill_run_steps'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    run_step_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    run_id = db.Column(db.String(32), nullable=False, index=True)
    step_code = db.Column(db.String(120), nullable=False, index=True)
    step_name = db.Column(db.String(200))
    step_order = db.Column(db.Integer, default=100)
    step_type = db.Column(db.String(40), default='RULE')
    status = db.Column(db.String(20), nullable=False, default='PENDING', index=True)
    input_json = db.Column(db.Text)
    output_json = db.Column(db.Text)
    sql_text = db.Column(db.Text)
    row_count = db.Column(db.Integer, default=0)
    duration_ms = db.Column(db.Integer, default=0)
    error_message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)

    __table_args__ = (
        db.UniqueConstraint('run_id', 'step_code', name='uq_ai_ask_run_step_once'),
        db.Index('idx_ai_ask_skill_run_steps_run_order', 'run_id', 'step_order'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'run_step_id': self.run_step_id,
            'run_id': self.run_id,
            'step_code': self.step_code,
            'step_name': self.step_name,
            'step_order': int(self.step_order or 0),
            'step_type': self.step_type,
            'status': self.status,
            'input': parse_json_field(self.input_json, {}),
            'output': parse_json_field(self.output_json, {}),
            'sql_text': self.sql_text,
            'row_count': int(self.row_count or 0),
            'duration_ms': int(self.duration_ms or 0),
            'error_message': self.error_message,
            'created_at': _format_dt(self.created_at),
            'started_at': _format_dt(self.started_at),
            'ended_at': _format_dt(self.ended_at),
        }


class AiAskSkillArtifact(db.Model):
    __tablename__ = 'ai_ask_skill_artifacts'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    artifact_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    run_id = db.Column(db.String(32), index=True)
    result_id = db.Column(db.String(32), index=True)
    artifact_type = db.Column(db.String(80), nullable=False, index=True)
    file_path = db.Column(db.String(800))
    file_name = db.Column(db.String(260))
    file_size_bytes = db.Column(db.BigInteger, default=0)
    meta_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'artifact_id': self.artifact_id,
            'run_id': self.run_id,
            'result_id': self.result_id,
            'artifact_type': self.artifact_type,
            'file_path': self.file_path,
            'file_name': self.file_name,
            'file_size_bytes': int(self.file_size_bytes or 0),
            'meta': parse_json_field(self.meta_json, {}),
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class AiAgentPromptAsset(db.Model):
    __tablename__ = 'ai_agent_prompt_assets'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    asset_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    agent_code = db.Column(db.String(120), unique=True, nullable=False, index=True)
    agent_name = db.Column(db.String(200), nullable=False)
    module_code = db.Column(db.String(80), nullable=False, index=True)
    scenario_code = db.Column(db.String(120), nullable=False, index=True)
    description = db.Column(db.Text)
    llm_provider = db.Column(db.String(40), nullable=False, default='openai_compatible')
    llm_model = db.Column(db.String(120))
    response_format = db.Column(db.String(20), nullable=False, default='json')
    prompt_system = db.Column(db.Text)
    prompt_user_template = db.Column(db.Text)
    input_schema_json = db.Column(db.Text)
    output_schema_json = db.Column(db.Text)
    runtime_config_json = db.Column(db.Text)
    guardrail_json = db.Column(db.Text)
    tags_json = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='DRAFT', index=True)
    enabled = db.Column(db.Boolean, nullable=False, default=True, index=True)
    version_no = db.Column(db.Integer, nullable=False, default=1)
    last_published_version = db.Column(db.Integer, nullable=False, default=0)
    is_system = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now, index=True)
    created_by = db.Column(db.String(50))
    updated_by = db.Column(db.String(50))

    def to_dict(self):
        return {
            'id': self.id,
            'asset_id': self.asset_id,
            'agent_code': self.agent_code,
            'agent_name': self.agent_name,
            'module_code': self.module_code,
            'scenario_code': self.scenario_code,
            'description': self.description,
            'llm_provider': self.llm_provider,
            'llm_model': self.llm_model,
            'response_format': self.response_format,
            'prompt_system': self.prompt_system,
            'prompt_user_template': self.prompt_user_template,
            'input_schema': parse_json_field(self.input_schema_json, {}),
            'output_schema': parse_json_field(self.output_schema_json, {}),
            'runtime_config': parse_json_field(self.runtime_config_json, {}),
            'guardrail': parse_json_field(self.guardrail_json, {}),
            'tags': parse_json_field(self.tags_json, []),
            'status': self.status,
            'enabled': bool(self.enabled),
            'version_no': int(self.version_no or 1),
            'last_published_version': int(self.last_published_version or 0),
            'is_system': bool(self.is_system),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'created_by': self.created_by,
            'updated_by': self.updated_by,
        }


class AiAgentPromptPublishRecord(db.Model):
    __tablename__ = 'ai_agent_prompt_publish_records'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    publish_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    agent_code = db.Column(db.String(120), nullable=False, index=True)
    version_no = db.Column(db.Integer, nullable=False, default=1, index=True)
    action = db.Column(db.String(20), nullable=False, default='PUBLISH', index=True)
    status = db.Column(db.String(20), nullable=False, default='SUCCESS', index=True)
    notes = db.Column(db.Text)
    payload_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'publish_id': self.publish_id,
            'agent_code': self.agent_code,
            'version_no': int(self.version_no or 1),
            'action': self.action,
            'status': self.status,
            'notes': self.notes,
            'payload': parse_json_field(self.payload_json, {}),
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class AiAgentPromptTestLog(db.Model):
    __tablename__ = 'ai_agent_prompt_test_logs'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    test_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    agent_code = db.Column(db.String(120), nullable=False, index=True)
    source_id = db.Column(db.String(32), index=True)
    input_text = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='SUCCESS', index=True)
    llm_model = db.Column(db.String(120))
    response_format = db.Column(db.String(20))
    output_text = db.Column(db.Text)
    output_json = db.Column(db.Text)
    tokens_input = db.Column(db.Integer, default=0)
    tokens_output = db.Column(db.Integer, default=0)
    latency_ms = db.Column(db.Integer, default=0)
    error_message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'test_id': self.test_id,
            'agent_code': self.agent_code,
            'source_id': self.source_id,
            'input_text': self.input_text,
            'status': self.status,
            'llm_model': self.llm_model,
            'response_format': self.response_format,
            'output_text': self.output_text,
            'output': parse_json_field(self.output_json, {}),
            'tokens_input': int(self.tokens_input or 0),
            'tokens_output': int(self.tokens_output or 0),
            'latency_ms': int(self.latency_ms or 0),
            'error_message': self.error_message,
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class AiAgentPromptInvocationLog(db.Model):
    __tablename__ = 'ai_agent_prompt_invocation_logs'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    invoke_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    agent_code = db.Column(db.String(120), nullable=False, index=True)
    scene_code = db.Column(db.String(120), index=True)
    source_id = db.Column(db.String(32), index=True)
    request_json = db.Column(db.Text)
    response_json = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default='SUCCESS', index=True)
    llm_model = db.Column(db.String(120))
    tokens_input = db.Column(db.Integer, default=0)
    tokens_output = db.Column(db.Integer, default=0)
    latency_ms = db.Column(db.Integer, default=0)
    error_message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'invoke_id': self.invoke_id,
            'agent_code': self.agent_code,
            'scene_code': self.scene_code,
            'source_id': self.source_id,
            'request': parse_json_field(self.request_json, {}),
            'response': parse_json_field(self.response_json, {}),
            'status': self.status,
            'llm_model': self.llm_model,
            'tokens_input': int(self.tokens_input or 0),
            'tokens_output': int(self.tokens_output or 0),
            'latency_ms': int(self.latency_ms or 0),
            'error_message': self.error_message,
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class AiAgentProvider(db.Model):
    __tablename__ = 'ai_agent_providers'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    provider_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    provider_code = db.Column(db.String(80), unique=True, nullable=False, index=True)
    provider_name = db.Column(db.String(200), nullable=False)
    endpoint = db.Column(db.String(500))
    auth_type = db.Column(db.String(40), default='bearer')
    auth_secret_ref = db.Column(db.String(120))
    enabled = db.Column(db.Boolean, nullable=False, default=True, index=True)
    timeout_sec = db.Column(db.Integer, default=120)
    retry_count = db.Column(db.Integer, default=1)
    extra_config_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)
    updated_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'provider_id': self.provider_id,
            'provider_code': self.provider_code,
            'provider_name': self.provider_name,
            'endpoint': self.endpoint,
            'auth_type': self.auth_type,
            'auth_secret_ref': self.auth_secret_ref,
            'enabled': bool(self.enabled),
            'timeout_sec': int(self.timeout_sec or 0),
            'retry_count': int(self.retry_count or 0),
            'extra_config': parse_json_field(self.extra_config_json, {}),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'created_by': self.created_by,
            'updated_by': self.updated_by,
        }


class AiAskSkillProviderBinding(db.Model):
    __tablename__ = 'ai_ask_skill_provider_bindings'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    binding_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    skill_code = db.Column(db.String(120), nullable=False, index=True)
    provider_code = db.Column(db.String(80), nullable=False, default='local', index=True)
    remote_app_id = db.Column(db.String(120))
    remote_flow_id = db.Column(db.String(120))
    request_template_json = db.Column(db.Text)
    response_mapping_json = db.Column(db.Text)
    version_no = db.Column(db.Integer, nullable=False, default=1)
    status = db.Column(db.String(20), nullable=False, default='DRAFT', index=True)
    is_default = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)
    updated_by = db.Column(db.String(50), index=True)

    __table_args__ = (
        db.UniqueConstraint('skill_code', name='uq_ai_ask_skill_provider_binding_skill'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'binding_id': self.binding_id,
            'skill_code': self.skill_code,
            'provider_code': self.provider_code,
            'remote_app_id': self.remote_app_id,
            'remote_flow_id': self.remote_flow_id,
            'request_template': parse_json_field(self.request_template_json, {}),
            'response_mapping': parse_json_field(self.response_mapping_json, {}),
            'version_no': int(self.version_no or 1),
            'status': self.status,
            'is_default': bool(self.is_default),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'created_by': self.created_by,
            'updated_by': self.updated_by,
        }


class AiProviderInvocationLog(db.Model):
    __tablename__ = 'ai_provider_invocation_logs'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    log_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    run_id = db.Column(db.String(32), index=True)
    step_id = db.Column(db.String(32), index=True)
    skill_code = db.Column(db.String(120), index=True)
    provider_code = db.Column(db.String(80), index=True)
    request_digest = db.Column(db.Text)
    response_digest = db.Column(db.Text)
    http_status = db.Column(db.Integer)
    latency_ms = db.Column(db.Integer, default=0)
    tokens_input = db.Column(db.Integer, default=0)
    tokens_output = db.Column(db.Integer, default=0)
    error_message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'log_id': self.log_id,
            'run_id': self.run_id,
            'step_id': self.step_id,
            'skill_code': self.skill_code,
            'provider_code': self.provider_code,
            'request_digest': self.request_digest,
            'response_digest': self.response_digest,
            'http_status': int(self.http_status or 0) if self.http_status is not None else None,
            'latency_ms': int(self.latency_ms or 0),
            'tokens_input': int(self.tokens_input or 0),
            'tokens_output': int(self.tokens_output or 0),
            'error_message': self.error_message,
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


class AiConfigRelease(db.Model):
    __tablename__ = 'ai_config_releases'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    release_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    scope = db.Column(db.String(40), nullable=False, index=True)
    scope_ref = db.Column(db.String(120), nullable=False, index=True)
    version_no = db.Column(db.Integer, nullable=False, default=1)
    snapshot_json = db.Column(db.Text)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    created_by = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'release_id': self.release_id,
            'scope': self.scope,
            'scope_ref': self.scope_ref,
            'version_no': int(self.version_no or 1),
            'snapshot': parse_json_field(self.snapshot_json, {}),
            'notes': self.notes,
            'created_at': _format_dt(self.created_at),
            'created_by': self.created_by,
        }


# --- 文件智能解析 ---

class DocTemplate(db.Model):
    __tablename__ = 'doc_template'

    template_id = db.Column(db.String(32), primary_key=True)
    template_code = db.Column(db.String(64), unique=True, nullable=False)
    template_name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100))
    status = db.Column(db.String(20), default='ACTIVE')
    version = db.Column(db.Integer, default=1)
    keywords = db.Column(db.Text)
    field_schema_json = db.Column(db.Text)
    extraction_rules_json = db.Column(db.Text)
    review_prompt = db.Column(db.Text)
    sample_file_path = db.Column(db.String(500))
    description = db.Column(db.Text)
    creator = db.Column(db.String(50))
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'template_id': self.template_id,
            'template_code': self.template_code,
            'template_name': self.template_name,
            'category': self.category,
            'status': self.status,
            'version': int(self.version or 1),
            'keywords': parse_json_field(self.keywords, []),
            'field_schema': parse_json_field(self.field_schema_json, []),
            'extraction_rules': parse_json_field(self.extraction_rules_json, {}),
            'review_prompt': self.review_prompt or '',
            'sample_file_path': self.sample_file_path,
            'description': self.description,
            'creator': self.creator,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
        }


class DocParseBatch(db.Model):
    __tablename__ = 'doc_parse_batch'

    batch_id = db.Column(db.String(32), primary_key=True)
    batch_name = db.Column(db.String(200))
    status = db.Column(db.String(30), default='PENDING')
    total_files = db.Column(db.Integer, default=0)
    success_count = db.Column(db.Integer, default=0)
    failed_count = db.Column(db.Integer, default=0)
    progress_pct = db.Column(db.Float, default=0.0)
    template_id = db.Column(db.String(32))
    parse_engine = db.Column(db.String(50))
    auto_match_template = db.Column(db.Boolean, default=True)
    error_message = db.Column(db.Text)
    creator = db.Column(db.String(50))
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)

    def to_dict(self, include_files=False):
        total = int(self.total_files or 0)
        success = int(self.success_count or 0)
        failed = int(self.failed_count or 0)
        data = {
            'batch_id': self.batch_id,
            'batch_name': self.batch_name,
            'status': self.status,
            'total_files': total,
            'success_count': success,
            'failed_count': failed,
            'pending_count': max(0, total - success - failed),
            'progress_pct': float(self.progress_pct or 0),
            'template_id': self.template_id,
            'parse_engine': self.parse_engine,
            'auto_match_template': bool(self.auto_match_template),
            'error_message': self.error_message,
            'creator': self.creator,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
            'start_time': self.start_time.strftime('%Y-%m-%d %H:%M:%S') if self.start_time else None,
            'end_time': self.end_time.strftime('%Y-%m-%d %H:%M:%S') if self.end_time else None,
        }
        if include_files:
            files = DocParseFile.query.filter_by(batch_id=self.batch_id).order_by(DocParseFile.create_time.asc()).all()
            data['files'] = [f.to_dict() for f in files]
        return data


class DocParseFile(db.Model):
    __tablename__ = 'doc_parse_file'

    file_id = db.Column(db.String(32), primary_key=True)
    batch_id = db.Column(db.String(32), db.ForeignKey('doc_parse_batch.batch_id', ondelete='CASCADE'), nullable=False)
    original_name = db.Column(db.String(500), nullable=False)
    storage_path = db.Column(db.String(1000), nullable=False)
    file_type = db.Column(db.String(20))
    file_size = db.Column(db.BigInteger, default=0)
    status = db.Column(db.String(30), default='UPLOADED')
    template_id = db.Column(db.String(32))
    template_match_confidence = db.Column(db.Float)
    ocr_text = db.Column(db.Text)
    layout_json = db.Column(db.Text)
    extracted_fields_json = db.Column(db.Text)
    extracted_tables_json = db.Column(db.Text)
    parse_meta_json = db.Column(db.Text)
    parse_error = db.Column(db.Text)
    parse_duration_sec = db.Column(db.Float, default=0.0)
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self, include_ocr=False):
        data = {
            'file_id': self.file_id,
            'batch_id': self.batch_id,
            'original_name': self.original_name,
            'storage_path': self.storage_path,
            'file_type': self.file_type,
            'file_size': int(self.file_size or 0),
            'status': self.status,
            'template_id': self.template_id,
            'template_match_confidence': self.template_match_confidence,
            'extracted_fields': parse_json_field(self.extracted_fields_json, {}),
            'extracted_tables': parse_json_field(self.extracted_tables_json, {}),
            'parse_meta': parse_json_field(self.parse_meta_json, {}),
            'parse_error': self.parse_error,
            'parse_duration_sec': float(self.parse_duration_sec or 0),
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
        }
        if include_ocr:
            data['ocr_text'] = self.ocr_text or ''
            data['layout_blocks'] = parse_json_field(self.layout_json, [])
        return data


class DocParseTable(db.Model):
    """解析文件内的附录表（表级）。"""
    __tablename__ = 'doc_parse_table'

    table_record_id = db.Column(db.String(80), primary_key=True)
    file_id = db.Column(db.String(32), nullable=False, index=True)
    batch_id = db.Column(db.String(32), nullable=False, index=True)
    table_id = db.Column(db.String(50), nullable=False)
    title = db.Column(db.String(500))
    row_count = db.Column(db.Integer, default=0)
    page_start = db.Column(db.Integer)
    page_end = db.Column(db.Integer)
    extract_method = db.Column(db.String(50))
    review_status = db.Column(db.String(20))
    quality_json = db.Column(db.Text)
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self, include_rows=False):
        data = {
            'table_record_id': self.table_record_id,
            'file_id': self.file_id,
            'batch_id': self.batch_id,
            'table_id': self.table_id,
            'title': self.title or '',
            'row_count': int(self.row_count or 0),
            'page_start': self.page_start,
            'page_end': self.page_end,
            'extract_method': self.extract_method or '',
            'review_status': self.review_status or '',
            'quality': parse_json_field(self.quality_json, {}),
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
        }
        if include_rows:
            rows = (
                DocParseTableRow.query.filter_by(table_record_id=self.table_record_id)
                .order_by(DocParseTableRow.row_index.asc())
                .all()
            )
            data['rows'] = [r.to_dict() for r in rows]
        return data


class DocParseTableRow(db.Model):
    """附录表行级数据。"""
    __tablename__ = 'doc_parse_table_row'

    row_record_id = db.Column(db.String(120), primary_key=True)
    file_id = db.Column(db.String(32), nullable=False, index=True)
    table_record_id = db.Column(db.String(80), nullable=False, index=True)
    row_index = db.Column(db.Integer, default=0)
    cells_json = db.Column(db.Text)
    extracted_cells_json = db.Column(db.Text)
    corrected_cells_json = db.Column(db.Text)
    is_corrected = db.Column(db.Boolean, default=False)
    review_status = db.Column(db.String(20))
    review_reason = db.Column(db.Text)
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        extracted = parse_json_field(self.extracted_cells_json, {})
        corrected = parse_json_field(self.corrected_cells_json, {})
        display = corrected if self.is_corrected and corrected else extracted
        return {
            'row_record_id': self.row_record_id,
            'file_id': self.file_id,
            'table_record_id': self.table_record_id,
            'row_index': int(self.row_index or 0),
            'cells': parse_json_field(self.cells_json, extracted),
            'extracted_cells': extracted,
            'corrected_cells': corrected,
            'display_cells': display,
            'is_corrected': bool(self.is_corrected),
            'review_status': self.review_status or '',
            'review_reason': self.review_reason or '',
        }


class DocAiReviewBatch(db.Model):
    __tablename__ = 'doc_ai_review_batch'

    review_batch_id = db.Column(db.String(32), primary_key=True)
    review_name = db.Column(db.String(200))
    source_batch_id = db.Column(db.String(32))
    status = db.Column(db.String(30), default='PENDING')
    total_files = db.Column(db.Integer, default=0)
    success_count = db.Column(db.Integer, default=0)
    failed_count = db.Column(db.Integer, default=0)
    progress_pct = db.Column(db.Float, default=0.0)
    llm_model = db.Column(db.String(100))
    file_ids_json = db.Column(db.Text)
    error_message = db.Column(db.Text)
    creator = db.Column(db.String(50))
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)

    def to_dict(self, include_results=False):
        data = {
            'review_batch_id': self.review_batch_id,
            'review_name': self.review_name,
            'source_batch_id': self.source_batch_id,
            'status': self.status,
            'total_files': int(self.total_files or 0),
            'success_count': int(self.success_count or 0),
            'failed_count': int(self.failed_count or 0),
            'progress_pct': float(self.progress_pct or 0),
            'llm_model': self.llm_model,
            'file_ids': parse_json_field(self.file_ids_json, []),
            'error_message': self.error_message,
            'creator': self.creator,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
            'start_time': self.start_time.strftime('%Y-%m-%d %H:%M:%S') if self.start_time else None,
            'end_time': self.end_time.strftime('%Y-%m-%d %H:%M:%S') if self.end_time else None,
        }
        if include_results:
            rows = DocAiReviewResult.query.filter_by(review_batch_id=self.review_batch_id).all()
            data['results'] = [r.to_dict() for r in rows]
        return data


class DocAiReviewResult(db.Model):
    __tablename__ = 'doc_ai_review_result'

    result_id = db.Column(db.String(32), primary_key=True)
    file_id = db.Column(db.String(32), nullable=False)
    review_batch_id = db.Column(db.String(32), db.ForeignKey('doc_ai_review_batch.review_batch_id', ondelete='CASCADE'), nullable=False)
    overall_status = db.Column(db.String(20))
    overall_confidence = db.Column(db.Float)
    field_reviews_json = db.Column(db.Text)
    corrected_fields_json = db.Column(db.Text)
    original_fields_json = db.Column(db.Text)
    template_review_json = db.Column(db.Text)
    llm_raw_json = db.Column(db.Text)
    review_error = db.Column(db.Text)
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'result_id': self.result_id,
            'file_id': self.file_id,
            'review_batch_id': self.review_batch_id,
            'overall_status': self.overall_status,
            'overall_confidence': self.overall_confidence,
            'field_reviews': parse_json_field(self.field_reviews_json, []),
            'corrected_fields': parse_json_field(self.corrected_fields_json, {}),
            'original_fields': parse_json_field(self.original_fields_json, {}),
            'template_review': parse_json_field(self.template_review_json, {}),
            'llm_raw': parse_json_field(self.llm_raw_json, {}),
            'review_error': self.review_error,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
        }


class DocStructuredFieldResult(db.Model):
    """结构化结果：文件 + 字段粒度，含规则抽取值与 AI 纠正值。"""
    __tablename__ = 'doc_structured_field_result'

    result_id = db.Column(db.String(80), primary_key=True)
    file_id = db.Column(db.String(32), nullable=False, index=True)
    batch_id = db.Column(db.String(32), nullable=False, index=True)
    file_name = db.Column(db.String(500))
    template_id = db.Column(db.String(32))
    template_type = db.Column(db.String(200))
    field_code = db.Column(db.String(100), nullable=False, index=True)
    field_name = db.Column(db.String(200))
    field_group = db.Column(db.String(50))
    extracted_value = db.Column(db.Text)
    corrected_value = db.Column(db.Text)
    display_value = db.Column(db.Text)
    is_corrected = db.Column(db.Boolean, default=False)
    review_status = db.Column(db.String(20))
    issue_type = db.Column(db.String(50))
    field_confidence = db.Column(db.Float)
    review_reason = db.Column(db.Text)
    review_batch_id = db.Column(db.String(32))
    latest_parse_time = db.Column(db.DateTime)
    latest_review_time = db.Column(db.DateTime)
    create_time = db.Column(db.DateTime, default=beijing_now)
    update_time = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)

    def to_dict(self):
        return {
            'result_id': self.result_id,
            'file_id': self.file_id,
            'batch_id': self.batch_id,
            'file_name': self.file_name,
            'template_id': self.template_id,
            'template_type': self.template_type,
            'field_code': self.field_code,
            'field_name': self.field_name,
            'field_group': self.field_group,
            'extracted_value': self.extracted_value or '',
            'corrected_value': self.corrected_value or '',
            'display_value': self.display_value or '',
            'is_corrected': bool(self.is_corrected),
            'review_status': self.review_status,
            'issue_type': self.issue_type,
            'field_confidence': self.field_confidence,
            'review_reason': self.review_reason,
            'review_batch_id': self.review_batch_id,
            'latest_parse_time': self.latest_parse_time.strftime('%Y-%m-%d %H:%M:%S') if self.latest_parse_time else None,
            'latest_review_time': self.latest_review_time.strftime('%Y-%m-%d %H:%M:%S') if self.latest_review_time else None,
            'create_time': self.create_time.strftime('%Y-%m-%d %H:%M:%S') if self.create_time else None,
            'update_time': self.update_time.strftime('%Y-%m-%d %H:%M:%S') if self.update_time else None,
        }


class CursorAgentSession(db.Model):
    __tablename__ = 'cursor_agent_sessions'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    session_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_name = db.Column(db.String(200), nullable=False)
    cursor_agent_id = db.Column(db.String(64), index=True)
    repo_url = db.Column(db.String(500))
    repo_branch = db.Column(db.String(120))
    status = db.Column(db.String(20), nullable=False, default='ACTIVE', index=True)
    last_run_status = db.Column(db.String(40))
    context_json = db.Column(db.Text)
    last_message_at = db.Column(db.DateTime, index=True)
    created_at = db.Column(db.DateTime, default=beijing_now)
    updated_at = db.Column(db.DateTime, default=beijing_now, onupdate=beijing_now)
    creator = db.Column(db.String(50), index=True)

    def to_dict(self):
        return {
            'session_id': self.session_id,
            'session_name': self.session_name,
            'cursor_agent_id': self.cursor_agent_id,
            'repo_url': self.repo_url,
            'repo_branch': self.repo_branch,
            'status': self.status,
            'last_run_status': self.last_run_status,
            'context': parse_json_field(self.context_json, {}),
            'last_message_at': _format_dt(self.last_message_at),
            'created_at': _format_dt(self.created_at),
            'updated_at': _format_dt(self.updated_at),
            'creator': self.creator,
        }


class CursorAgentMessage(db.Model):
    __tablename__ = 'cursor_agent_messages'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    message_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False, default='USER', index=True)
    content_text = db.Column(db.Text)
    content_json = db.Column(db.Text)
    cursor_run_id = db.Column(db.String(64), index=True)
    status = db.Column(db.String(20), nullable=False, default='SENT', index=True)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)
    creator = db.Column(db.String(50))

    def to_dict(self):
        return {
            'message_id': self.message_id,
            'session_id': self.session_id,
            'role': self.role,
            'content_text': self.content_text,
            'content': parse_json_field(self.content_json, {}),
            'cursor_run_id': self.cursor_run_id,
            'status': self.status,
            'created_at': _format_dt(self.created_at),
            'creator': self.creator,
        }


class CursorAgentRun(db.Model):
    __tablename__ = 'cursor_agent_runs'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    run_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(32), nullable=False, index=True)
    cursor_run_id = db.Column(db.String(64), index=True)
    cursor_agent_id = db.Column(db.String(64), index=True)
    status = db.Column(db.String(20), nullable=False, default='PENDING', index=True)
    prompt_text = db.Column(db.Text)
    result_text = db.Column(db.Text)
    error_message = db.Column(db.Text)
    events_json = db.Column(db.Text)
    security_json = db.Column(db.Text)
    pr_url = db.Column(db.String(500))
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)
    duration_ms = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=beijing_now, index=True)

    def to_dict(self):
        return {
            'run_id': self.run_id,
            'session_id': self.session_id,
            'cursor_run_id': self.cursor_run_id,
            'cursor_agent_id': self.cursor_agent_id,
            'status': self.status,
            'prompt_text': self.prompt_text,
            'result_text': self.result_text,
            'error_message': self.error_message,
            'events': parse_json_field(self.events_json, []),
            'security': parse_json_field(self.security_json, {}),
            'pr_url': self.pr_url,
            'started_at': _format_dt(self.started_at),
            'ended_at': _format_dt(self.ended_at),
            'duration_ms': int(self.duration_ms or 0),
            'created_at': _format_dt(self.created_at),
        }
