"""单条 raw 的水位转移。调用方已打开事务，本模块不再提交。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.engine import Connection

from app.domains.alert import repository as repo
from app.domains.alert.identity import (
    canonical_identity,
    compare_generation,
    display_title,
    highest_severity,
    severity_of,
)
from app.domains.alert.intents import cancel_pending_escalation_intents, enqueue_intent
from app.domains.resource.evidence import sync_resource_health_evidence
from app.domains.rule.snapshot import attach_event_snapshot, resolve_published

_ACTIVE_LIFECYCLE = frozenset({"FIRING", "PROCESSING"})
_SEVERITY_RANK = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
_EXPLICIT_AGG_LABELS = ("aggregation_group", "opspulse_aggregation_group")


@dataclass(frozen=True)
class _Source:
    quarantine: bool
    reason: str | None
    source_key: str


@dataclass(frozen=True)
class _Mapping:
    conflict: bool
    reason: str | None
    resource_id: UUID | None
    scope_id: UUID | None
    state: str | None


def apply_claimed(conn: Connection, raw_id: UUID, lease_token: UUID) -> None:
    raw = repo.lock_raw(conn, raw_id)
    if raw is None or raw["bucket"] != "PENDING" or raw["lease_token"] != lease_token:
        return
    if repo.outcome_for(conn, raw_id) is not None:
        _restore(conn, raw_id, lease_token)
        return
    source = _source(conn, raw)
    if source.quarantine:
        _quarantine(conn, raw, lease_token, source.source_key, source.reason or "source_untrusted")
        return
    mapping = _mapping(conn, raw, source.source_key)
    if mapping.conflict or mapping.scope_id is None or mapping.state is None:
        _quarantine(
            conn,
            raw,
            lease_token,
            source.source_key,
            mapping.reason or "resource_conflict",
        )
        return
    labels = _string_map(raw.get("labels"))
    severity, anomaly, original = severity_of(raw)
    identity_key = canonical_identity(
        raw.get("fingerprint") if isinstance(raw.get("fingerprint"), str) else None,
        labels,
        mapping.resource_id,
    )
    repo.insert_identity(
        conn,
        identity_id=uuid4(),
        source_key=source.source_key,
        identity_key=identity_key,
        scope_id=mapping.scope_id,
    )
    identity = repo.lock_identity(conn, source.source_key, identity_key)
    if identity["scope_id"] != mapping.scope_id:
        repo.delete_unused_identity(conn, identity["id"])
        _quarantine(conn, raw, lease_token, source.source_key, "scope_conflict", identity_key)
        return
    if identity["bound_severity"] is not None and identity["bound_severity"] != severity:
        _quarantine(conn, raw, lease_token, source.source_key, "severity_conflict", identity_key)
        return
    if identity["mapping_state"] is not None and identity["resource_id"] != mapping.resource_id:
        _quarantine(conn, raw, lease_token, source.source_key, "resource_conflict", identity_key)
        return
    _transition(
        conn,
        raw,
        lease_token,
        source.source_key,
        identity_key,
        mapping,
        identity,
        severity,
        anomaly,
        original,
        labels,
    )


def _transition(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    mapping: _Mapping,
    identity: dict[str, Any],
    severity: str,
    anomaly: bool,
    original: str | None,
    labels: dict[str, str],
) -> None:
    exact = str(raw["starts_at_exact"])
    watermark = identity["latest_starts_at_exact"]
    status = str(raw["source_status"])
    if watermark is None:
        if status == "FIRING":
            _open_event(
                conn,
                raw,
                lease_token,
                source_key,
                identity_key,
                mapping,
                identity,
                severity,
                anomaly,
                original,
                labels,
                action="NEW_EVENT",
                bucket="NEW_EVENT",
                allow_aggregation=True,
            )
        else:
            _resolved_only(
                conn,
                raw,
                lease_token,
                source_key,
                identity_key,
                mapping,
                identity,
                severity,
                anomaly,
                original,
                labels,
            )
        return
    order = compare_generation(exact, str(watermark))
    if order < 0:
        _close_raw(
            conn,
            raw,
            lease_token,
            source_key,
            identity_key,
            "STALE",
            None,
            None,
            identity["resource_id"],
        )
        return
    member = repo.lock_member(conn, identity["current_member_id"])
    if member is None:
        raise RuntimeError("watermark member missing")
    event = repo.lock_event(conn, member["event_id"]) if member["event_id"] else None
    if order == 0:
        _same(
            conn,
            raw,
            lease_token,
            source_key,
            identity_key,
            identity,
            member,
            event,
            status,
        )
        return
    _newer(
        conn,
        raw,
        lease_token,
        source_key,
        identity_key,
        mapping,
        identity,
        member,
        event,
        severity,
        anomaly,
        original,
        labels,
        status,
    )


def _same(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    identity: dict[str, Any],
    member: dict[str, Any],
    event: dict[str, Any] | None,
    status: str,
) -> None:
    generation = identity["generation_status"]
    if generation == "RESOLVED" and status == "FIRING":
        _close_raw(
            conn,
            raw,
            lease_token,
            source_key,
            identity_key,
            "STALE",
            event["id"] if event else None,
            member["id"],
            identity["resource_id"],
        )
        return
    if generation == "RESOLVED" and status == "RESOLVED":
        repo.mark_member(
            conn,
            member_id=member["id"],
            source_state="RESOLVED",
            received_at=raw["received_at"],
        )
        repo.remember_identity(conn, identity["id"])
        _close_raw(
            conn,
            raw,
            lease_token,
            source_key,
            identity_key,
            "RESOLVED",
            event["id"] if event else None,
            member["id"],
            identity["resource_id"],
        )
        return
    if generation == "ACTIVE" and status == "FIRING":
        if event is None:
            raise RuntimeError("active generation has no event")
        life = str(event["lifecycle_status"])
        if life in _ACTIVE_LIFECYCLE:
            _merge_firing(conn, raw, event, member, repeat_delta=1, action="REPEAT")
            _close_raw(
                conn,
                raw,
                lease_token,
                source_key,
                identity_key,
                "MERGED",
                event["id"],
                member["id"],
                identity["resource_id"],
            )
            return
        if life == "CLOSED":
            repo.mark_member(
                conn,
                member_id=member["id"],
                source_state="ACTIVE",
                received_at=raw["received_at"],
            )
            _timeline(conn, event, "CLOSED_ACTIVE", raw)
            repo.touch_event(
                conn,
                event_id=event["id"],
                repeat_delta=0,
                received_at=raw["received_at"],
                touch_firing=False,
                lifecycle=None,
                recover=False,
                current_severity=str(event["current_severity"]),
                source_still_firing=True,
            )
            sync_resource_health_evidence(conn, identity["resource_id"])
            _close_raw(
                conn,
                raw,
                lease_token,
                source_key,
                identity_key,
                "CLOSED_ACTIVE",
                event["id"],
                member["id"],
                identity["resource_id"],
            )
            return
        _close_raw(
            conn,
            raw,
            lease_token,
            source_key,
            identity_key,
            "STALE",
            event["id"],
            member["id"],
            identity["resource_id"],
        )
        return
    if generation == "ACTIVE" and status == "RESOLVED":
        _resolve_active(conn, raw, lease_token, source_key, identity_key, identity, member, event)
        return
    raise RuntimeError("unhandled same-generation state")


def _newer(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    mapping: _Mapping,
    identity: dict[str, Any],
    member: dict[str, Any],
    event: dict[str, Any] | None,
    severity: str,
    anomaly: bool,
    original: str | None,
    labels: dict[str, str],
    status: str,
) -> None:
    if status == "FIRING":
        life = str(event["lifecycle_status"]) if event else None
        if event is not None and life in _ACTIVE_LIFECYCLE:
            if member["source_state"] == "ACTIVE":
                repo.mark_member(
                    conn,
                    member_id=member["id"],
                    source_state="SUPERSEDED",
                    received_at=raw["received_at"],
                )
            new_member = _add_member(
                conn,
                raw,
                identity,
                source_key,
                identity_key,
                event["id"],
                event["scope_id"],
                identity["resource_id"],
                severity,
                anomaly,
                original,
                labels,
                "ACTIVE",
            )
            _merge_firing(conn, raw, event, new_member, repeat_delta=1, action="MERGED")
            _write_watermark(
                conn,
                identity,
                mapping,
                severity,
                anomaly,
                raw,
                new_member,
                "ACTIVE",
            )
            _close_raw(
                conn,
                raw,
                lease_token,
                source_key,
                identity_key,
                "MERGED",
                event["id"],
                new_member,
                identity["resource_id"],
            )
            return
        if member["source_state"] == "ACTIVE":
            repo.mark_member(
                conn,
                member_id=member["id"],
                source_state="SUPERSEDED",
                received_at=raw["received_at"],
            )
        if event is not None:
            # 旧事件已 CLOSED/RECOVERED：对账其 source_still_firing 与 current_severity（DD-04）
            _reconcile_after_member_inactive(conn, event, raw)
        _open_event(
            conn,
            raw,
            lease_token,
            source_key,
            identity_key,
            mapping,
            identity,
            severity,
            anomaly,
            original,
            labels,
            action="NEW_EVENT",
            bucket="NEW_EVENT",
            allow_aggregation=event is None,
        )
        return
    if member["source_state"] == "ACTIVE":
        repo.mark_member(
            conn,
            member_id=member["id"],
            source_state="SUPERSEDED",
            received_at=raw["received_at"],
        )
    if event is not None:
        _reconcile_after_member_inactive(conn, event, raw)
    sync_resource_health_evidence(conn, identity["resource_id"])
    new_member = _add_member(
        conn,
        raw,
        identity,
        source_key,
        identity_key,
        None,
        identity["scope_id"],
        identity["resource_id"],
        severity,
        anomaly,
        original,
        labels,
        "RESOLVED",
    )
    _write_watermark(conn, identity, mapping, severity, anomaly, raw, new_member, "RESOLVED")
    _close_raw(
        conn,
        raw,
        lease_token,
        source_key,
        identity_key,
        "RESOLVED",
        None,
        new_member,
        identity["resource_id"],
    )


def _resolve_active(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    identity: dict[str, Any],
    member: dict[str, Any],
    event: dict[str, Any] | None,
) -> None:
    repo.mark_member(
        conn,
        member_id=member["id"],
        source_state="RESOLVED",
        received_at=raw["received_at"],
    )
    repo.update_identity(
        conn,
        {
            "id": identity["id"],
            "mapping_state": identity["mapping_state"],
            "severity": identity["bound_severity"],
            "resource_id": identity["resource_id"],
            "anomaly": False,
            "starts_at": raw["starts_at"],
            "exact": raw["starts_at_exact"],
            "generation_status": "RESOLVED",
            "member_id": member["id"],
        },
    )
    if event is not None:
        _reconcile_after_member_inactive(conn, event, raw)
    sync_resource_health_evidence(conn, identity["resource_id"])
    _close_raw(
        conn,
        raw,
        lease_token,
        source_key,
        identity_key,
        "RESOLVED",
        event["id"] if event else None,
        member["id"],
        identity["resource_id"],
    )


def _open_event(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    mapping: _Mapping,
    identity: dict[str, Any],
    severity: str,
    anomaly: bool,
    original: str | None,
    labels: dict[str, str],
    *,
    action: str,
    bucket: str,
    allow_aggregation: bool = False,
) -> None:
    scope_id = identity["scope_id"]
    resource_id = identity["resource_id"] if identity["mapping_state"] else mapping.resource_id
    mapping_state = identity["mapping_state"] or mapping.state
    agg_key = _aggregation_key(
        conn,
        raw=raw,
        source_key=source_key,
        scope_id=scope_id,
        resource_id=resource_id,
        mapping_state=mapping_state,
        severity=severity,
        labels=labels,
    )
    if allow_aggregation and agg_key is not None:
        repo.lock_aggregation_group(conn, group_key=agg_key, scope_id=scope_id)
        existing = repo.find_aggregatable_event(
            conn,
            scope_id=scope_id,
            aggregation_key=agg_key,
        )
        if existing is not None:
            member_id = _add_member(
                conn,
                raw,
                identity,
                source_key,
                identity_key,
                existing["id"],
                scope_id,
                resource_id,
                severity,
                anomaly,
                original,
                labels,
                "ACTIVE",
            )
            _merge_firing(conn, raw, existing, member_id, repeat_delta=1, action="AGGREGATED")
            _write_watermark(conn, identity, mapping, severity, anomaly, raw, member_id, "ACTIVE")
            sync_resource_health_evidence(conn, resource_id)
            _close_raw(
                conn,
                raw,
                lease_token,
                source_key,
                identity_key,
                "MERGED",
                existing["id"],
                member_id,
                resource_id,
            )
            return

    title, alertname = display_title(labels)
    event_id = uuid4()
    repo.insert_event(
        conn,
        {
            "id": event_id,
            "scope_id": scope_id,
            "title": title,
            "alertname": alertname,
            "source_key": source_key,
            "identity_key": identity_key,
            "fingerprint": raw.get("fingerprint"),
            "resource_id": resource_id,
            "created_severity": severity,
            "current_severity": severity,
            "last_firing_at": raw["received_at"],
            "mapping_state": mapping_state,
            "severity_anomaly": bool(identity["severity_anomaly"] or anomaly),
            "aggregation_key": agg_key,
            "source_still_firing": True,
        },
    )
    member_id = _add_member(
        conn,
        raw,
        identity,
        source_key,
        identity_key,
        event_id,
        scope_id,
        resource_id,
        severity,
        anomaly,
        original,
        labels,
        "ACTIVE",
    )
    event = {"id": event_id, "scope_id": scope_id}
    _timeline(conn, event, action, raw)
    enqueue_intent(
        conn,
        scope_id=scope_id,
        event_id=event_id,
        intent_type="EVENT_CREATED",
        severity=severity,
        lifecycle_status="FIRING",
        source_still_firing=True,
        dedupe_key=f"created:{event_id}",
        payload={
            "event_id": str(event_id),
            "title": title,
            "severity": severity,
            "resource_id": str(resource_id) if resource_id else None,
        },
    )
    _write_watermark(conn, identity, mapping, severity, anomaly, raw, member_id, "ACTIVE")
    sync_resource_health_evidence(conn, resource_id)
    _close_raw(
        conn,
        raw,
        lease_token,
        source_key,
        identity_key,
        bucket,
        event_id,
        member_id,
        resource_id,
    )


def _resolved_only(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    mapping: _Mapping,
    identity: dict[str, Any],
    severity: str,
    anomaly: bool,
    original: str | None,
    labels: dict[str, str],
) -> None:
    member_id = _add_member(
        conn,
        raw,
        identity,
        source_key,
        identity_key,
        None,
        identity["scope_id"],
        mapping.resource_id if identity["mapping_state"] is None else identity["resource_id"],
        severity,
        anomaly,
        original,
        labels,
        "RESOLVED",
    )
    _write_watermark(conn, identity, mapping, severity, anomaly, raw, member_id, "RESOLVED")
    resource_id = (
        mapping.resource_id if identity["mapping_state"] is None else identity["resource_id"]
    )
    _close_raw(
        conn,
        raw,
        lease_token,
        source_key,
        identity_key,
        "RESOLVED",
        None,
        member_id,
        resource_id,
    )


def _merge_firing(
    conn: Connection,
    raw: dict[str, Any],
    event: dict[str, Any],
    member: dict[str, Any] | UUID,
    *,
    repeat_delta: int,
    action: str,
) -> None:
    member_id = member if isinstance(member, UUID) else member["id"]
    if not isinstance(member, UUID):
        repo.mark_member(
            conn,
            member_id=member_id,
            source_state="ACTIVE",
            received_at=raw["received_at"],
        )
    previous = str(event["current_severity"])
    current = highest_severity(repo.active_severities(conn, event["id"])) or previous
    repo.touch_event(
        conn,
        event_id=event["id"],
        repeat_delta=repeat_delta,
        received_at=raw["received_at"],
        touch_firing=True,
        lifecycle=None,
        recover=False,
        current_severity=current,
        source_still_firing=True,
    )
    _timeline(conn, event, action, raw)
    if _SEVERITY_RANK.get(current, 9) < _SEVERITY_RANK.get(previous, 9):
        enqueue_intent(
            conn,
            scope_id=event["scope_id"],
            event_id=event["id"],
            intent_type="EVENT_ESCALATED",
            severity=current,
            lifecycle_status=str(event["lifecycle_status"]),
            source_still_firing=True,
            dedupe_key=f"escalated:{event['id']}:{member_id}:{current}",
            payload={
                "event_id": str(event["id"]),
                "from_severity": previous,
                "to_severity": current,
            },
        )
    sync_resource_health_evidence(conn, event.get("resource_id"))


def _reconcile_after_member_inactive(
    conn: Connection, event: dict[str, Any], raw: dict[str, Any]
) -> None:
    remaining = repo.active_severities(conn, event["id"])
    life = str(event["lifecycle_status"])
    if remaining:
        new_severity = highest_severity(remaining) or str(event["current_severity"])
        repo.touch_event(
            conn,
            event_id=event["id"],
            repeat_delta=0,
            received_at=raw["received_at"],
            touch_firing=False,
            lifecycle=None,
            recover=False,
            current_severity=new_severity,
            source_still_firing=True,
        )
        _timeline(conn, event, "MEMBER_RESOLVED", raw)
        return
    if life in _ACTIVE_LIFECYCLE:
        _recover(conn, event, raw)
        return
    if life == "CLOSED":
        repo.touch_event(
            conn,
            event_id=event["id"],
            repeat_delta=0,
            received_at=raw["received_at"],
            touch_firing=False,
            lifecycle=None,
            recover=False,
            current_severity=str(event["current_severity"]),
            source_still_firing=False,
        )
        _timeline(conn, event, "SOURCE_RECOVERED", raw)


def _recover(conn: Connection, event: dict[str, Any], raw: dict[str, Any]) -> None:
    current = str(event["current_severity"])
    repo.touch_event(
        conn,
        event_id=event["id"],
        repeat_delta=0,
        received_at=raw["received_at"],
        touch_firing=False,
        lifecycle="RECOVERED",
        recover=True,
        current_severity=current,
        source_still_firing=False,
    )
    _timeline(conn, event, "RECOVERED", raw)
    cancel_pending_escalation_intents(conn, event_id=event["id"])
    enqueue_intent(
        conn,
        scope_id=event["scope_id"],
        event_id=event["id"],
        intent_type="EVENT_RECOVERED",
        severity=current,
        lifecycle_status="RECOVERED",
        source_still_firing=False,
        dedupe_key=f"recovered:{event['id']}:{raw['id']}",
        payload={
            "event_id": str(event["id"]),
            "severity": current,
        },
    )


def _aggregation_key(
    conn: Connection,
    *,
    raw: dict[str, Any],
    source_key: str,
    scope_id: UUID,
    resource_id: UUID | None,
    mapping_state: str | None,
    severity: str,
    labels: dict[str, str],
) -> str | None:
    """D02：默认不聚合；仅已绑定资源且显式配置聚合标签时生成同域聚合键。"""
    if mapping_state != "BOUND" or resource_id is None:
        return None
    group_label: str | None = None
    group_value: str | None = None
    for candidate in _EXPLICIT_AGG_LABELS:
        val = labels.get(candidate, "").strip()
        if val:
            group_label = candidate
            group_value = val
            break
    if group_label is None:
        published = resolve_published(
            conn,
            scope_id=scope_id,
            labels=labels,
            annotations=_string_map(raw.get("annotations")),
        )
        if published is not None:
            agg_label = published.get("aggregation_label")
            if isinstance(agg_label, str) and agg_label.strip():
                val = labels.get(agg_label.strip(), "").strip()
                if val:
                    group_label = agg_label.strip()
                    group_value = val
    if group_label is None or not group_value:
        return None
    raw_key = f"v1|{source_key}|{scope_id}|{resource_id}|{group_label}={group_value}|{severity}"
    if len(raw_key) <= 512:
        return raw_key
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    return f"v1|{scope_id}|{digest}"


def _add_member(
    conn: Connection,
    raw: dict[str, Any],
    identity: dict[str, Any],
    source_key: str,
    identity_key: str,
    event_id: UUID | None,
    scope_id: UUID,
    resource_id: UUID | None,
    severity: str,
    anomaly: bool,
    original: str | None,
    labels: dict[str, str],
    source_state: str,
) -> UUID:
    member_id = uuid4()
    repo.insert_member(
        conn,
        {
            "id": member_id,
            "identity_id": identity["id"],
            "source_key": source_key,
            "identity_key": identity_key,
            "starts_at": raw["starts_at"],
            "starts_at_exact": raw["starts_at_exact"],
            "event_id": event_id,
            "scope_id": scope_id,
            "resource_id": resource_id,
            "severity": severity,
            "severity_anomaly": anomaly,
            "original_severity": original,
            "source_state": source_state,
            "last_received_at": raw["received_at"],
            "raw_id": raw["id"],
            "labels": labels,
            "annotations": _string_map(raw.get("annotations")),
        },
    )
    return member_id


def _write_watermark(
    conn: Connection,
    identity: dict[str, Any],
    mapping: _Mapping,
    severity: str,
    anomaly: bool,
    raw: dict[str, Any],
    member_id: UUID,
    generation_status: str,
) -> None:
    repo.update_identity(
        conn,
        {
            "id": identity["id"],
            "mapping_state": mapping.state,
            "severity": severity,
            "resource_id": mapping.resource_id,
            "anomaly": anomaly,
            "starts_at": raw["starts_at"],
            "exact": raw["starts_at_exact"],
            "generation_status": generation_status,
            "member_id": member_id,
        },
    )


def _timeline(conn: Connection, event: dict[str, Any], action: str, raw: dict[str, Any]) -> None:
    repo.insert_timeline(
        conn,
        {
            "id": uuid4(),
            "event_id": event["id"],
            "scope_id": event["scope_id"],
            "seq": repo.next_seq(conn, event["id"]),
            "action": action,
            "metadata": {
                "raw_id": str(raw["id"]),
                "starts_at_exact": str(raw["starts_at_exact"]),
                "source_status": str(raw["source_status"]),
            },
        },
    )


def _close_raw(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    bucket: str,
    event_id: UUID | None,
    member_id: UUID | None,
    resource_id: UUID | None,
) -> None:
    binding = "UNBOUND"
    reason = None
    linked = attach_event_snapshot(conn, raw, event_id)
    _store(
        conn,
        raw,
        lease_token,
        source_key,
        identity_key,
        bucket,
        binding,
        reason,
        event_id,
        member_id,
        resource_id,
        linked,
    )


def _quarantine(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    reason: str,
    identity_key: str | None = None,
) -> None:
    key = identity_key or str(raw["identity_key"])
    _store(
        conn,
        raw,
        lease_token,
        source_key,
        key,
        "QUARANTINE",
        "QUARANTINE",
        reason,
        None,
        None,
        None,
    )


def _store(
    conn: Connection,
    raw: dict[str, Any],
    lease_token: UUID,
    source_key: str,
    identity_key: str,
    bucket: str,
    binding: str,
    reason: str | None,
    event_id: UUID | None,
    member_id: UUID | None,
    resource_id: UUID | None,
    linked: dict[str, Any] | None = None,
) -> None:
    repo.insert_outcome(
        conn,
        {
            "raw_id": raw["id"],
            "result_bucket": bucket,
            "binding_state": binding,
            "isolation_reason": reason,
            "event_id": event_id,
            "member_id": member_id,
            "resource_id": resource_id,
            "source_key": source_key,
            "identity_key": identity_key,
        },
    )
    repo.finish_raw(
        conn,
        {
            "id": raw["id"],
            "lease_token": lease_token,
            "bucket": bucket,
            "binding_state": binding,
            "isolation_reason": reason,
            "event_id": event_id,
            "resource_id": resource_id,
            "source_key": source_key,
            "identity_key": identity_key,
            "set_rule_link": linked is not None,
            "rule_version_id": None if linked is None else linked["version_id"],
            "rule_release_id": None if linked is None else linked["release_id"],
        },
    )


def _restore(conn: Connection, raw_id: UUID, lease_token: UUID) -> None:
    outcome = repo.outcome_for(conn, raw_id)
    if outcome is None:
        return
    repo.finish_raw(
        conn,
        {
            "id": raw_id,
            "lease_token": lease_token,
            "bucket": outcome["result_bucket"],
            "binding_state": outcome["binding_state"],
            "isolation_reason": outcome["isolation_reason"],
            "event_id": outcome["event_id"],
            "resource_id": outcome["resource_id"],
            "source_key": outcome["source_key"],
            "identity_key": outcome["identity_key"],
            "set_rule_link": False,
            "rule_version_id": None,
            "rule_release_id": None,
        },
    )


def _source(conn: Connection, raw: dict[str, Any]) -> _Source:
    rows = repo.source_rows(conn, raw["batch_id"])
    if not rows:
        return _Source(True, "source_untrusted", "quarantine:missing")
    am_id = rows[0]["am_id"]
    status = str(rows[0]["am_status"])
    sources = [str(row["logical_source_id"]) for row in rows if row["logical_source_id"]]
    labels = _string_map(raw.get("labels"))
    label = labels.get("platform_source_id", "")
    if label:
        if label in sources:
            source_key, unknown, reason = label, False, None
        else:
            digest = hashlib.sha256(label.encode("utf-8")).hexdigest()[:16]
            source_key, unknown, reason = f"quarantine:{am_id}:{digest}", True, "unknown_source"
    elif len(sources) == 1:
        source_key, unknown, reason = sources[0], False, None
    else:
        source_key, unknown, reason = f"quarantine:{am_id}:missing", True, "missing_source"
    if status == "DISABLED":
        if not source_key.startswith("quarantine:"):
            source_key = f"quarantine:{am_id}:{source_key}"
        return _Source(True, "disabled", source_key)
    if status == "ISOLATED":
        if not source_key.startswith("quarantine:"):
            source_key = f"quarantine:{am_id}:{source_key}"
        return _Source(True, "isolated", source_key)
    if unknown:
        return _Source(True, reason, source_key)
    return _Source(False, None, source_key)


def _mapping(conn: Connection, raw: dict[str, Any], source_key: str) -> _Mapping:
    labels = _string_map(raw.get("labels"))
    platform = labels.get("platform_resource_id", "")
    job = labels.get("job", "")
    instance = labels.get("instance", "")
    if platform:
        try:
            resource_id = UUID(platform)
        except ValueError:
            return _Mapping(True, "resource_conflict", None, None, None)
        found = repo.resources_for_id(conn, source_key, resource_id)
        if len(found) != 1:
            return _Mapping(True, "resource_conflict", None, None, None)
        if job and instance:
            exact = repo.resources_for_job(conn, source_key, job, instance)
            ids = {row["id"] for row in exact}
            if len(ids) > 1 or (ids and found[0]["id"] not in ids):
                return _Mapping(True, "resource_conflict", None, None, None)
        return _Mapping(False, None, found[0]["id"], found[0]["scope_id"], "BOUND")
    if job and instance:
        exact = repo.resources_for_job(conn, source_key, job, instance)
        if len(exact) == 1:
            return _Mapping(False, None, exact[0]["id"], exact[0]["scope_id"], "BOUND")
        if len(exact) > 1:
            return _Mapping(True, "resource_conflict", None, None, None)
    chosen = _by_selector(conn, source_key, labels)
    if len(chosen) == 1:
        return _Mapping(False, None, chosen[0]["id"], chosen[0]["scope_id"], "BOUND")
    if len(chosen) > 1:
        return _Mapping(True, "resource_conflict", None, None, None)
    return _Mapping(False, None, None, raw["scope_id"], "PENDING_BIND")


def _by_selector(conn: Connection, source_key: str, labels: dict[str, str]) -> list[dict[str, Any]]:
    matched: dict[UUID, dict[str, Any]] = {}
    for row in repo.selector_targets(conn, source_key):
        selector = row["selector"] if isinstance(row["selector"], dict) else {}
        if not selector:
            continue
        if any(not isinstance(value, str) for value in selector.values()):
            continue
        if all(labels.get(str(key)) == value for key, value in selector.items()):
            matched[row["id"]] = row
    return list(matched.values())


def _string_map(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items() if isinstance(item, str)}
