"""领取 raw 并在独立事务里事件化。外部调用不放在持有事件锁的事务中。"""

from __future__ import annotations

import logging
from uuid import UUID, uuid4

from sqlalchemy.engine import Engine

from app.domains.alert import repository as repo
from app.domains.alert.engine import apply_claimed
from app.domains.alert.identity import backoff_seconds
from app.domains.integration.alertmanager_repository import claim_pending

logger = logging.getLogger("opspulse.alert")


def process_available(engine: Engine, *, limit: int = 20, lease_seconds: int = 15) -> int:
    if limit < 1 or lease_seconds < 1:
        raise ValueError("limit and lease_seconds must be positive")
    lease_token = uuid4()
    with engine.begin() as conn:
        claimed = claim_pending(
            conn,
            lease_token=lease_token,
            lease_seconds=lease_seconds,
            claim_limit=limit,
        )
    done = 0
    for row in claimed:
        raw_id = row["id"]
        try:
            with engine.begin() as conn:
                apply_claimed(conn, raw_id, lease_token)
            done += 1
        except Exception as exc:
            logger.warning(
                "alert_raw_failed error_type=%s",
                type(exc).__name__,
            )
            _defer(engine, raw_id, lease_token)
    return done


def _defer(engine: Engine, raw_id: UUID, lease_token: UUID) -> None:
    try:
        with engine.begin() as conn:
            locked = repo.lock_raw(conn, raw_id)
            if (
                locked is None
                or locked["lease_token"] != lease_token
                or locked["bucket"] != "PENDING"
            ):
                return
            delay = backoff_seconds(int(locked["attempts"]))
            repo.schedule_failure(
                conn,
                raw_id=raw_id,
                lease_token=lease_token,
                dead=delay is None,
                delay_seconds=0 if delay is None else delay,
            )
    except Exception as exc:
        logger.warning("alert_raw_defer_failed error_type=%s", type(exc).__name__)
