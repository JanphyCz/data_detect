from dataclasses import dataclass, field
from typing import Any


@dataclass
class LogicalField:
    entity_id: str
    entity_code: str
    stage: str
    link: str
    event: str
    table_cn: str
    field_code: str
    field_comment: str
    pg_type: str
    semantic_role: str = "general"
    field_weight: float = 1.0


@dataclass
class LogicalEntity:
    entity_id: str
    entity_code: str
    stage: str
    link: str
    event: str
    table_cn: str
    fields: list[LogicalField] = field(default_factory=list)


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
    tokens: set = field(default_factory=set)


@dataclass
class PhysicalTable:
    source_id: str
    source_name: str
    source_database: str
    table_id: str
    schema_name: str
    table_name: str
    table_name_cn: str
    description: str
    row_count: int
    data_size: int
    word_bag: set = field(default_factory=set)
    table_level: dict = field(default_factory=dict)
    fields: list[PhysicalField] = field(default_factory=list)


def entity_key(stage, link, event, table_cn):
    return f"{stage}|{link}|{event}|{table_cn}"
