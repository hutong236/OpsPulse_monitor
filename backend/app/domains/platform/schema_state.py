"""判断当前 PostgreSQL 是否处于唯一 Alembic head。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import Connection

DatabaseCheck = Literal["ok", "down"]
SchemaCheck = Literal["ok", "incompatible", "unknown"]


@dataclass(frozen=True)
class SchemaAssessment:
    database: DatabaseCheck
    schema_state: SchemaCheck


def expected_head(alembic_ini: str) -> str:
    script = ScriptDirectory.from_config(Config(alembic_ini))
    heads = script.get_heads()
    if len(heads) != 1:
        raise RuntimeError(f"Alembic head 必须唯一，当前为 {heads}")
    return heads[0]


def assess_connection(connection: Connection, head: str) -> SchemaAssessment:
    version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    marker = connection.execute(
        text("SELECT count(*) FROM platform_schema_meta WHERE id = 1")
    ).scalar()
    if version == head and marker == 1:
        return SchemaAssessment(database="ok", schema_state="ok")
    return SchemaAssessment(database="ok", schema_state="incompatible")
