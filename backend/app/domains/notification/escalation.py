"""Event-locked projections for local verification only. Never dispatches or updates events."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.notification.delivery import ROUTES
from app.domains.notification.service import write

ROLES = {
    "P1_UNCLAIMED_5": {"FIRST_ONCALL": ["WECOM", "SMS"], "SECOND_OWNER": ["WECOM"]},
    "P1_ACTIVE_30": {"MANAGER": ["WECOM", "SMS"]},
    "P2_UNCLAIMED_15": {"APP_OWNER": ["WECOM"]},
}


def due_stages(
    severity: str,
    lifecycle: str,
    created: datetime,
    claimed: datetime | None,
    resolved: datetime | None,
    now: datetime,
) -> dict[str, datetime]:
    if lifecycle == "CLOSED" or now < created:
        return {}
    half_hour = created + timedelta(minutes=30)
    if lifecycle == "RECOVERED":
        if not resolved or resolved > now:
            return {}
        result = {"RECOVERY": resolved}
        if severity == "P1" and now >= half_hour:
            result["P1_ARCHIVE_30"] = max(half_hour, resolved)
        return result
    result = {"INITIAL": created}
    if lifecycle == "FIRING" and not claimed and severity in ("P1", "P2"):
        delay = 5 if severity == "P1" else 15
        due = created + timedelta(minutes=delay)
        if now >= due:
            result[f"{severity}_UNCLAIMED_{delay}"] = due
    if severity == "P1" and now >= half_hour:
        result["P1_ACTIVE_30"] = half_hour
    return result


def preview(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    event_id: UUID,
    app_env: str,
    scope_id: UUID | None = None,
) -> dict[str, Any]:
    with write(engine, caller, request_id, "notification_stage.preview", event_id) as (db, changes):
        if app_env not in ("local", "test"):
            raise AppError(403, "FORBIDDEN")
        event = db.execute(
            text("""SELECT scope_id,resource_id,created_at,created_severity,
             lifecycle_status,claimed_at,resolved_at FROM alert_events
             WHERE id=:event FOR UPDATE"""),
            {"event": event_id},
        ).first()
        if (
            not event
            or (scope_id and event.scope_id != scope_id)
            or not allows(caller, "alert.read", event.scope_id)
        ):
            raise AppError(404, "NOT_FOUND")
        if not allows(caller, "policy.manage", event.scope_id):
            raise AppError(403, "FORBIDDEN")
        if event.resource_id and not (
            allows(caller, "resource.read", event.scope_id)
            or allows(caller, "resource.manage", event.scope_id)
        ):
            raise AppError(403, "FORBIDDEN")
        now = db.scalar(text("SELECT clock_timestamp()"))
        severity = event.created_severity
        active = event.lifecycle_status in ("FIRING", "PROCESSING")
        due = due_stages(
            severity,
            event.lifecycle_status,
            event.created_at,
            event.claimed_at,
            event.resolved_at,
            now,
        )
        params = {
            "scope": event.scope_id,
            "event": event_id,
            "resource": event.resource_id,
            "severity": severity,
            "created": event.created_at,
            "now": now,
        }
        intervals = db.execute(
            text("""
            SELECT lower(span) AS lo,upper(span) AS hi FROM unnest((
              SELECT range_agg(tstzrange(starts_at,ends_at,'[)'))
              FROM notification_windows WHERE enabled AND scope_id=:scope
                AND (severity IS NULL OR severity=:severity)
                AND (resource_id IS NULL OR resource_id=:resource)
                AND ends_at>:created AND starts_at<=:now
            )) span ORDER BY lo
        """),
            params,
        ).all()
        current = next((i for i in intervals if i.lo <= now < i.hi), None)
        # Keep every observed continuous interval. Never infer an end reminder after
        # an unobserved interval or a window edit that invalidated an observation.
        history = db.execute(
            text("""SELECT observed_start,observed_end
            FROM notification_observations WHERE event_id=:event ORDER BY observed_start"""),
            params,
        ).all()
        # Both inputs are time ordered. Consume each observation only once.
        gaps = False
        cursor = 0
        anchors = {}
        for span in intervals:
            while cursor < len(history) and history[cursor].observed_start < span.hi:
                seen = history[cursor]
                if seen.observed_start < span.lo or seen.observed_end > span.hi:
                    gaps = True
                else:
                    anchors.setdefault(span.lo, seen.observed_start)
                cursor += 1
            if span.hi <= now and span.lo not in anchors:
                gaps = True
        gaps = gaps or cursor < len(history)
        completed = [span for span in intervals if span.hi <= now]
        interval_key = "-"
        if completed and active and severity in ("P1", "P2") and not current and not gaps:
            last = completed[-1]
            due["MUTE_END"] = last.hi
            interval_key = anchors[last.lo].astimezone(UTC).isoformat()
        if current and active:
            anchor = anchors.get(current.lo, current.lo)
            db.execute(
                text("""INSERT INTO notification_observations
                (event_id,scope_id,observed_start,observed_end)
                VALUES(:event,:scope,:lo,:hi)
                ON CONFLICT(event_id,observed_start) DO UPDATE SET observed_end=GREATEST(
                    notification_observations.observed_end,EXCLUDED.observed_end)"""),
                dict(params, lo=anchor, hi=current.hi),
            )
        # 路由决策（FR-NOTIFY-05）：策略启用优先，键缺失回退常量 ROLES。
        # 解析键用事件 scope（与 notification_stages 落库口径一致），非 API 查询参数。
        from app.domains.notification.policy import resolve_stage

        _resolved_by_stage: dict[str, Any] = {}
        for stage in due:
            resolved_stage = resolve_stage(db, event.scope_id, stage)
            if resolved_stage is not None:
                _resolved_by_stage[stage] = resolved_stage[0]

        for stage, when in due.items():
            muted = stage != "MUTE_END" and any(i.lo <= when < i.hi for i in intervals)
            if stage in _resolved_by_stage:
                roles = _resolved_by_stage[stage]
            else:
                roles = ROLES.get(stage, {})
            channels = list(ROUTES[severity])
            if stage == "P1_ARCHIVE_30":
                channels = ["INBOX"]
            elif roles:
                channels = sorted({ch for route in roles.values() for ch in route})
            if muted:
                channels = ["INBOX"]
                roles = {k: ["INBOX"] for k in roles}
            db.execute(
                text("""INSERT INTO notification_stages
                (scope_id,event_id,stage,interval_key,due_at,channels,muted,roles)
                VALUES(:scope,:event,:stage,:key,:due,:channels,:muted,CAST(:roles AS jsonb))
                ON CONFLICT(event_id,stage,interval_key) DO NOTHING"""),
                dict(
                    params,
                    stage=stage,
                    key=interval_key if stage == "MUTE_END" else "-",
                    due=when,
                    channels=channels,
                    muted=muted,
                    roles=json.dumps(roles),
                ),
            )
        stages = (
            db.execute(
                text("""SELECT stage,interval_key,due_at,recorded_at,channels,
            muted,roles FROM notification_stages WHERE event_id=:event AND scope_id=:scope
            ORDER BY due_at DESC,stage,interval_key LIMIT 100"""),
                params,
            )
            .mappings()
            .all()
        )
        changes.update(scope_id=event.scope_id, eligible=list(due), gaps=gaps)
        return dict(
            event_id=event_id,
            scope_id=event.scope_id,
            as_of=now,
            muted=bool(current),
            eligible=list(due),
            stages=stages,
            delivery_enabled=False,
            gaps=gaps,
        )
