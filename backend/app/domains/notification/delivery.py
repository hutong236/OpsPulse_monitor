"""Explicit initial-stage verification. No automatic recipient selection or external I/O."""

from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.core.config import get_settings
from app.core.failures import AppError
from app.domains.identity.repository import insert_audit, load_principal

ROUTES = {"P1": ("WECOM", "SMS"), "P2": ("WECOM", "EMAIL"), "P3": ("INBOX",), "P4": ("INBOX",)}


@dataclass(frozen=True)
class Lease:
    id: UUID
    token: UUID
    key: str
    channel: str


def eligible(conn: Connection, user: UUID, scope: UUID, *, inbox: bool) -> bool:
    if not conn.scalar(
        text("""SELECT 1 FROM contacts c JOIN users u ON u.id=c.user_id
        WHERE c.scope_id=:s AND c.user_id=:u AND c.enabled AND u.enabled FOR SHARE"""),
        {"s": scope, "u": user},
    ):
        return False
    caller = load_principal(conn, user)
    return bool(
        caller
        and caller.enabled
        and ("alert.read", scope) in caller.grant_pairs
        and (not inbox or ("inbox.read", scope) in caller.grant_pairs)
    )


def _log(conn: Connection, job: UUID, scope: UUID, status: str) -> None:
    insert_audit(
        conn,
        scope_id=scope,
        actor_id=None,
        actor_type="SYSTEM",
        action="notification.delivery",
        object_type="notification_job",
        object_id=job,
        request_id=uuid4(),
        result="SUCCESS",
        before=None,
        after={"status": status},
    )


def plan(engine: Engine, event_id: UUID, user_id: UUID) -> None:
    """Synthetic fixture entry only. Requires an existing INITIAL intent and explicit contact."""
    if get_settings().app_env not in {"local", "test"}:
        raise AppError(403, "FORBIDDEN")
    # 延迟 import：policy 依赖本模块 ROUTES 常量，顶层互相引用会循环。
    from app.domains.notification.policy import resolve_initial

    with engine.begin() as conn:
        event = conn.execute(
            text("""SELECT e.scope_id,e.created_severity,e.notification_muted
            FROM alert_events e JOIN alert_notification_intents i ON e.id=i.event_id
            WHERE e.id=:event AND i.intent_type='EVENT_CREATED' AND i.status='PENDING'
            AND e.lifecycle_status IN ('FIRING','PROCESSING') FOR UPDATE OF e"""),
            {"event": event_id},
        ).one_or_none()
        if not event or event.notification_muted:
            raise AppError(409, "INVALID_STATE")
        # 路由决策（FR-NOTIFY-05）：业务 scope 启用策略优先，其次默认，均无回退常量。
        resolved = resolve_initial(conn, event.scope_id, event.created_severity)
        channels, policy_version_id = (
            resolved if resolved is not None else (list(ROUTES[event.created_severity]), None)
        )
        if not eligible(conn, user_id, event.scope_id, inbox="INBOX" in channels):
            raise AppError(403, "FORBIDDEN")
        for channel in channels:
            job = uuid4()
            key = sha256(f"{job}{channel}".encode()).hexdigest()
            if conn.scalar(
                text("""INSERT INTO notification_jobs
                (id,scope_id,event_id,recipient_user_id,channel_kind,simulated,provider_key,
                 policy_version_id)
                VALUES (:id,:scope,:event,:user,:channel,:simulated,:key,:pvid)
                ON CONFLICT(event_id,stage,recipient_user_id,channel_kind,interval_key)
                DO NOTHING RETURNING id"""),
                {
                    "id": job,
                    "scope": event.scope_id,
                    "event": event_id,
                    "user": user_id,
                    "channel": channel,
                    "simulated": channel != "INBOX",
                    "key": key,
                    "pvid": policy_version_id,
                },
            ):
                _log(conn, job, event.scope_id, "PENDING")


def _claim_intent(conn: Connection, event_id: UUID, intent_type: str) -> dict[str, Any] | None:
    """锁定 PENDING 意图（FOR UPDATE OF e 事件行排他锁串行化竞态）；无则返回 None。

    CLOSED 事件可认领：消费侧对关闭事件置 CANCELLED 终态，避免 PENDING 意图
    滞留饿死扫描窗口（评审 P1-1）。
    """
    return (
        conn.execute(
            text(
                """SELECT e.scope_id,e.created_severity,e.notification_muted,
                e.resource_id,e.lifecycle_status,i.id AS intent_id
                FROM alert_events e JOIN alert_notification_intents i ON i.event_id=e.id
                WHERE e.id=:event AND i.intent_type=:type AND i.status='PENDING'
                AND e.lifecycle_status IN ('FIRING','PROCESSING','RECOVERED','CLOSED')
                FOR UPDATE OF e"""
            ),
            {"event": event_id, "type": intent_type},
        )
        .mappings()
        .first()
    )


def _mark_intent(conn: Connection, intent_id: UUID, status: str) -> None:
    conn.execute(
        text("UPDATE alert_notification_intents SET status=:s WHERE id=:id"),
        {"s": status, "id": intent_id},
    )


def _insert_job(
    conn: Connection,
    *,
    scope_id: UUID,
    event_id: UUID,
    stage: str,
    recipient: UUID,
    channel: str,
    policy_version_id: UUID | None,
) -> bool:
    job = uuid4()
    key = sha256(f"{job}{channel}".encode()).hexdigest()
    inserted = conn.execute(
        text(
            """INSERT INTO notification_jobs
            (id,scope_id,event_id,recipient_user_id,channel_kind,simulated,provider_key,
             policy_version_id,stage)
            VALUES (:id,:scope,:event,:user,:channel,:simulated,:key,:pvid,:stage)
            ON CONFLICT(event_id,stage,recipient_user_id,channel_kind,interval_key)
            DO NOTHING RETURNING id"""
        ),
        {
            "id": job,
            "scope": scope_id,
            "event": event_id,
            "user": recipient,
            "channel": channel,
            "simulated": channel != "INBOX",
            "key": key,
            "pvid": policy_version_id,
            "stage": stage,
        },
    )
    if inserted.scalar_one_or_none() is not None:
        _log(conn, job, scope_id, "PENDING")
        return True
    return False


def plan_default(engine: Engine, event_id: UUID) -> bool:
    """生产入口：EVENT_CREATED 意图 → 默认收件人梯子 × 渠道解析。消费后置 CONSUMED。"""
    # 延迟 import：policy 依赖本模块 ROUTES 常量，顶层互相引用会循环。
    from app.domains.notification.policy import resolve_initial
    from app.domains.notification.recipients import resolve_default_recipients

    with engine.begin() as conn:
        event = _claim_intent(conn, event_id, "EVENT_CREATED")
        if event is None:
            return False
        if event["lifecycle_status"] == "CLOSED":
            _mark_intent(conn, event["intent_id"], "CANCELLED")
            return False
        if event["notification_muted"]:
            _mark_intent(conn, event["intent_id"], "SKIPPED_MUTED")
            return False
        resolved = resolve_initial(conn, event["scope_id"], event["created_severity"])
        channels, policy_version_id = (
            resolved if resolved is not None else (list(ROUTES[event["created_severity"]]), None)
        )
        recipients, hit_role = resolve_default_recipients(conn, event["scope_id"])
        eligible_users = [
            user
            for user in recipients
            if eligible(conn, user, event["scope_id"], inbox="INBOX" in channels)
        ]
        if not eligible_users:
            _mark_intent(conn, event["intent_id"], "SKIPPED_NO_RECIPIENT")
            return False
        for user in eligible_users:
            for channel in channels:
                _insert_job(
                    conn,
                    scope_id=event["scope_id"],
                    event_id=event_id,
                    stage="INITIAL",
                    recipient=user,
                    channel=channel,
                    policy_version_id=policy_version_id,
                )
        _mark_intent(conn, event["intent_id"], "CONSUMED")
        insert_audit(
            conn,
            scope_id=event["scope_id"],
            actor_id=None,
            actor_type="SYSTEM",
            action="notification.recipients",
            object_type="alert_event",
            object_id=event_id,
            request_id=uuid4(),
            result="SUCCESS",
            before=None,
            after={"ladder_role": hit_role, "recipients": [str(u) for u in eligible_users]},
        )
        return True


def plan_recovery(engine: Engine, event_id: UUID) -> bool:
    """生产入口：EVENT_RECOVERED 意图 → 恢复通知（站内原收件人集合）+ 待归档通知（owner）。"""
    from app.domains.notification.recipients import (
        resolve_archive_recipients,
        resolve_original_recipients,
    )

    with engine.begin() as conn:
        event = _claim_intent(conn, event_id, "EVENT_RECOVERED")
        if event is None:
            return False
        if event["lifecycle_status"] == "CLOSED":
            _mark_intent(conn, event["intent_id"], "CANCELLED")
            return False
        if event["notification_muted"]:
            _mark_intent(conn, event["intent_id"], "SKIPPED_MUTED")
            return False
        originals = [
            user
            for user in resolve_original_recipients(conn, event_id)
            if eligible(conn, user, event["scope_id"], inbox=True)
        ]
        archive = [
            user
            for user in resolve_archive_recipients(conn, event["scope_id"], event["resource_id"])
            if eligible(conn, user, event["scope_id"], inbox=True)
        ]
        if not originals and not archive:
            _mark_intent(conn, event["intent_id"], "SKIPPED_NO_RECIPIENT")
            return False
        for user in originals:
            _insert_job(
                conn,
                scope_id=event["scope_id"],
                event_id=event_id,
                stage="RECOVERY",
                recipient=user,
                channel="INBOX",
                policy_version_id=None,
            )
        for user in archive:
            if user not in originals:
                _insert_job(
                    conn,
                    scope_id=event["scope_id"],
                    event_id=event_id,
                    stage="ARCHIVE",
                    recipient=user,
                    channel="INBOX",
                    policy_version_id=None,
                )
        _mark_intent(conn, event["intent_id"], "CONSUMED")
        insert_audit(
            conn,
            scope_id=event["scope_id"],
            actor_id=None,
            actor_type="SYSTEM",
            action="notification.recipients",
            object_type="alert_event",
            object_id=event_id,
            request_id=uuid4(),
            result="SUCCESS",
            before=None,
            after={
                "originals": [str(u) for u in originals],
                "archive": [str(u) for u in archive],
                "resource_id": str(event["resource_id"]) if event["resource_id"] else None,
            },
        )
        return True


def consume_pending_intents(engine: Engine, *, limit: int = 50) -> int:
    """Worker tick 入口：按创建顺序消费 PENDING 的初始/恢复意图。返回处理条数。"""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """SELECT event_id,intent_type FROM alert_notification_intents
                WHERE status='PENDING' AND intent_type IN ('EVENT_CREATED','EVENT_RECOVERED')
                ORDER BY created_at,id LIMIT :limit"""
            ),
            {"limit": limit},
        ).all()
    handled = 0
    for row in rows:
        if row.intent_type == "EVENT_CREATED":
            if plan_default(engine, row.event_id):
                handled += 1
        else:
            if plan_recovery(engine, row.event_id):
                handled += 1
    return handled


def _transition(
    conn: Connection, job_id: UUID, state: str, error: str | None = None, delay: int = 0
) -> None:
    scope = conn.scalar(
        text("""UPDATE notification_jobs SET status=:state,version=version+1,
            lease_token=NULL,lease_until=NULL,last_error=:error,
            available_at=clock_timestamp()+make_interval(secs=>:delay)
            WHERE id=:id RETURNING scope_id"""),
        {"state": state, "error": error, "delay": delay, "id": job_id},
    )
    _log(conn, job_id, scope, state)


def _result(conn: Connection, token: UUID, outcome: str) -> None:
    conn.execute(
        text("""INSERT INTO notification_results(lease_token,result)
         VALUES (:token,:outcome)"""),
        {"token": token, "outcome": outcome},
    )


def claim(engine: Engine, *, simulation: bool = False) -> Lease | None:
    if simulation and get_settings().app_env not in {"local", "test"}:
        raise AppError(403, "FORBIDDEN")
    with engine.begin() as conn:
        expired = conn.execute(
            text("""SELECT id,lease_token FROM notification_jobs
            WHERE status='SENDING' AND lease_until<=clock_timestamp()
            ORDER BY lease_until LIMIT 50 FOR UPDATE SKIP LOCKED""")
        ).all()
        for lost in expired:
            _result(conn, lost.lease_token, "AMBIGUOUS")
            _transition(conn, lost.id, "UNKNOWN", "LEASE_EXPIRED")
        token = uuid4()
        row = conn.execute(
            text("""WITH next AS (
              SELECT id FROM notification_jobs WHERE simulated=:simulation AND (
                (status IN ('PENDING','RETRY_WAIT') AND available_at<=now())
                OR (status='LEASED' AND lease_until<=now()))
              ORDER BY available_at,id LIMIT 1 FOR UPDATE SKIP LOCKED)
            UPDATE notification_jobs j SET status='LEASED',lease_token=:token,
              version=version+1,lease_until=clock_timestamp()+interval '60 seconds'
            FROM next WHERE next.id=j.id
            RETURNING j.id,j.provider_key,j.channel_kind,j.scope_id"""),
            {"simulation": simulation, "token": token},
        ).first()
        if row:
            _log(conn, row.id, row.scope_id, "LEASED")
        return Lease(row.id, token, row.provider_key, row.channel_kind) if row else None


def start(engine: Engine, job: Lease) -> bool:
    """Commit SENDING before adapter work. Local inbox delivery is one transaction.

    TEST 测试任务（event_id IS NULL，stage='TEST'）不关联告警事件：仅校验渠道启用与
    显式联系人，独立执行，不产生真实告警事件（设计 05 §4）。
    """
    with engine.begin() as conn:
        row = conn.execute(
            text("""SELECT * FROM notification_jobs WHERE id=:id AND status='LEASED'
            AND lease_token=:token AND lease_until>clock_timestamp() FOR UPDATE"""),
            {"id": job.id, "token": job.token},
        ).first()
        if row is None:
            return False
        if row.event_id is None:
            enabled = conn.scalar(
                text("SELECT enabled FROM channels WHERE kind=:kind"),
                {"kind": row.channel_kind},
            )
            contact = conn.scalar(
                text("SELECT 1 FROM contacts WHERE user_id=:u AND enabled"),
                {"u": row.recipient_user_id},
            )
            if not enabled or not contact:
                _transition(conn, job.id, "CANCELLED")
                return False
            attempt = conn.scalar(
                text("""UPDATE notification_jobs SET status='SENDING',
                attempt_count=attempt_count+1,version=version+1
                WHERE id=:id AND lease_until>clock_timestamp() RETURNING attempt_count"""),
                {"id": job.id},
            )
            if not attempt:
                return False
            conn.execute(
                text("""INSERT INTO notification_attempts
                (job_id,attempt_no,lease_token,provider_key) VALUES (:id,:attempt,:token,:key)"""),
                {"id": job.id, "attempt": attempt, "token": job.token, "key": row.provider_key},
            )
            _log(conn, job.id, row.scope_id, "SENDING")
            return True
        event = conn.execute(
            text("""SELECT title,lifecycle_status,notification_muted
            FROM alert_events WHERE id=:id FOR UPDATE"""),
            {"id": row.event_id},
        ).one()
        inbox = row.channel_kind == "INBOX"
        if row.stage in ("RECOVERY", "ARCHIVE"):
            # DD-05：恢复/待归档任务恰在事件 RECOVERED 后创建，生命周期不符才取消。
            if event.lifecycle_status != "RECOVERED":
                _transition(conn, job.id, "CANCELLED")
                return False
        elif event.lifecycle_status not in ("FIRING", "PROCESSING"):
            _transition(conn, job.id, "CANCELLED")
            return False
        if event.notification_muted and not inbox:
            _transition(conn, job.id, "SKIPPED_MUTED")
            return False
        if not eligible(conn, row.recipient_user_id, row.scope_id, inbox=inbox):
            _transition(conn, job.id, "SKIPPED_AUTH")
            return False
        attempt = conn.scalar(
            text("""UPDATE notification_jobs SET status='SENDING',
            attempt_count=attempt_count+1,version=version+1
            WHERE id=:id AND lease_until>clock_timestamp() RETURNING attempt_count"""),
            {"id": job.id},
        )
        if not attempt:
            return False
        conn.execute(
            text("""INSERT INTO notification_attempts
            (job_id,attempt_no,lease_token,provider_key) VALUES (:id,:attempt,:token,:key)"""),
            {"id": job.id, "attempt": attempt, "token": job.token, "key": row.provider_key},
        )
        if inbox:
            conn.execute(
                text("""INSERT INTO inbox_messages
                (job_id,event_id,scope_id,recipient_user_id,subject)
                VALUES (:id,:event,:scope,:user,:subject)"""),
                {
                    "id": row.id,
                    "event": row.event_id,
                    "scope": row.scope_id,
                    "user": row.recipient_user_id,
                    "subject": event.title,
                },
            )
            _result(conn, job.token, "INBOX_WRITTEN")
            _transition(conn, job.id, "SENT")
            return False
        _log(conn, job.id, row.scope_id, "SENDING")
        return True


def finish(engine: Engine, job: Lease, outcome: str) -> bool:
    """Only synthetic adapters are available. Never claim a simulated delivery was sent."""
    with engine.begin() as conn:
        attempt = (
            conn.execute(
                text("""SELECT attempt_count,stage,channel_kind FROM notification_jobs
            WHERE id=:id AND simulated AND status='SENDING' AND lease_token=:token
            AND lease_until>clock_timestamp() FOR UPDATE"""),
                {"id": job.id, "token": job.token},
            )
            .mappings()
            .first()
        )
        if not attempt:
            return False
        if outcome not in {"ACCEPTED", "RETRYABLE_NOT_ACCEPTED", "PERMANENT_FAILURE"}:
            outcome = "AMBIGUOUS"
        _result(conn, job.token, outcome)
        if outcome == "ACCEPTED":
            _transition(conn, job.id, "SIMULATED")
            if attempt.stage == "TEST":
                # TEST 任务发送成功即视为该渠道配置已验证（E2E-13 预检闭环）。
                # AND enabled：start 与 finish 之间渠道被并发禁用时 0 行命中，
                # 不标记验证（否则违反 channels CHECK verified=epoch AND enabled）。
                conn.execute(
                    text(
                        "UPDATE channels SET verified_epoch = config_epoch "
                        "WHERE kind = :kind AND enabled"
                    ),
                    {"kind": attempt.channel_kind},
                )
        elif outcome == "AMBIGUOUS":
            _transition(conn, job.id, "UNKNOWN", outcome)
        elif outcome == "RETRYABLE_NOT_ACCEPTED" and attempt["attempt_count"] < 5:
            _transition(
                conn,
                job.id,
                "RETRY_WAIT",
                outcome,
                (30, 120, 600, 1800)[attempt["attempt_count"] - 1],
            )
        else:
            _transition(conn, job.id, "FAILED", outcome)
        return True


def process(
    engine: Engine, *, simulation: bool = False, outcome: str = "AMBIGUOUS", limit: int = 20
) -> None:
    for _ in range(limit):
        job = claim(engine, simulation=simulation)
        if not job:
            break
        if start(engine, job):
            # Synthetic result injection only, no network or DB transaction here.
            finish(engine, job, outcome)
