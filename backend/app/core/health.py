"""就绪判断。数据库异常只记录类型，不记录异常文本。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.domains.platform.schema_state import SchemaAssessment, assess_connection, expected_head

logger = logging.getLogger("opspulse.health")


class ReadyChecks(BaseModel):
    database: Literal["ok", "down"]
    schema_state: Literal["ok", "incompatible", "unknown"]


class HealthLive(BaseModel):
    status: Literal["ok"]


class HealthReady(BaseModel):
    status: Literal["ok", "unavailable"]
    checks: ReadyChecks


def _unavailable(database: str, schema_state: str) -> HealthReady:
    return HealthReady(
        status="unavailable",
        checks=ReadyChecks(database=database, schema_state=schema_state),
    )


def _from_assessment(assessment: SchemaAssessment) -> HealthReady:
    if assessment.database == "ok" and assessment.schema_state == "ok":
        return HealthReady(
            status="ok",
            checks=ReadyChecks(database="ok", schema_state="ok"),
        )
    return _unavailable(assessment.database, assessment.schema_state)


def check_ready(engine: Engine | None, alembic_ini: Path) -> HealthReady:
    if engine is None:
        return _unavailable("down", "unknown")
    try:
        head = expected_head(str(alembic_ini))
    except Exception as exc:
        logger.warning("ready_check_failed error_type=%s", type(exc).__name__)
        return _unavailable("down", "unknown")
    try:
        with engine.connect() as connection:
            try:
                connection.execute(text("SELECT 1"))
                assessment = assess_connection(connection, head)
            except ProgrammingError:
                connection.rollback()
                logger.warning("ready_check_failed error_type=ProgrammingError")
                return _unavailable("ok", "incompatible")
    except OperationalError:
        logger.warning("ready_check_failed error_type=OperationalError")
        return _unavailable("down", "unknown")
    except Exception as exc:
        logger.warning("ready_check_failed error_type=%s", type(exc).__name__)
        return _unavailable("down", "unknown")
    return _from_assessment(assessment)
