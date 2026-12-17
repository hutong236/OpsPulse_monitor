"""Alertmanager 纳管与 Webhook inbox。202 只在事务提交之后返回。"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.identity.authz import Principal, allows
from app.domains.identity.catalog import QUARANTINE_SCOPE_ID
from app.domains.identity.repository import insert_audit
from app.domains.identity.tokens import digest, matches, new_secret
from app.domains.integration import alertmanager_repository as repo
from app.domains.integration.policy import authorize_endpoint, parse_allowlist, parse_cidrs
from app.domains.integration.probe import Probe
from app.domains.integration.repository import db_now, get_cluster, scope_ids
from app.domains.integration.webhook_validate import ParsedAlert, ParsedBatch, parse_webhook

logger = logging.getLogger("opspulse.alertmanager")

_SECRET = re.compile(r"^secret://[a-z0-9][a-z0-9._/-]{0,80}$")
_STATUSES = frozenset({"REGISTERED", "ACTIVE", "DISABLED", "ISOLATED"})
_DUMMY_HASH = digest("opspulse-webhook-reject")
_TEMPLATE_REF = "secret://alertmanager/webhook-token"


def list_alertmanagers(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    *,
    scope_id: UUID | None,
    status: str | None,
    page: int,
    page_size: int,
    request_id: UUID,
) -> dict[str, Any]:
    selected = _selected_scopes(engine, caller, scope_id, request_id, "alertmanager.list")
    with engine.connect() as conn:
        rows, total = repo.list_ams(
            conn,
            scope_ids_filter=selected,
            status=status,
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        items = []
        for row in rows:
            loaded = repo.get_am(conn, row["id"])
            if loaded is not None:
                items.append(_public(conn, loaded))
        as_of = db_now(conn)
    return _page(items, total, page, page_size, as_of, settings.business_tz)


def create_alertmanager(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    scope_id: UUID,
    name: str,
    api_endpoint: str,
    credential_ref: str | None,
    request_id: UUID,
) -> dict[str, Any]:
    _require_scope(engine, caller, scope_id, request_id, "alertmanager.create")
    display = _name(name)
    secret = _secret(credential_ref)
    endpoint = _endpoint(settings, api_endpoint)
    _probe_healthy(settings, probe, endpoint)
    token = new_secret()
    am_id = uuid4()
    with engine.begin() as conn:
        if repo.scope_kind(conn, scope_id) != "BUSINESS":
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"errors": [{"field": "scope_id", "reason": "unknown"}]},
            )
        try:
            repo.insert_am(
                conn,
                {
                    "id": am_id,
                    "name": display,
                    "api_endpoint": endpoint.url,
                    "credential_ref": secret,
                    "webhook_token_hash": digest(token),
                },
            )
        except IntegrityError as exc:
            raise AppError(409, "NAME_CONFLICT") from exc
        repo.insert_am_scope(conn, link_id=uuid4(), am_id=am_id, scope_id=scope_id)
        row = repo.get_am(conn, am_id)
        if row is None:
            raise AppError(500, "INTERNAL_ERROR")
        body = _public(conn, row)
        body["token_once"] = token
        insert_audit(
            conn,
            scope_id=scope_id,
            actor_id=caller.user_id,
            actor_type="USER",
            action="alertmanager.create",
            object_type="am_cluster",
            object_id=am_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after=_audit_cluster(body),
        )
    return body


def get_alertmanager(
    engine: Engine,
    caller: Principal,
    am_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    del request_id
    with engine.connect() as conn:
        row = repo.get_am(conn, am_id)
        scopes = [] if row is None else repo.am_scope_ids(conn, am_id)
        if row is None or not _can_see(caller, scopes):
            raise AppError(404, "NOT_FOUND")
        return _public(conn, row)


def patch_alertmanager(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    probe: Probe,
    *,
    am_id: UUID,
    version: int,
    name: str | None,
    api_endpoint: str | None,
    credential_ref: str | None,
    credential_set: bool,
    status: str | None,
    request_id: UUID,
) -> dict[str, Any]:
    current, scopes = _visible(engine, caller, am_id)
    _require_scope(engine, caller, scopes[0], request_id, "alertmanager.patch")
    fields: dict[str, Any] = {}
    bump = False
    if name is not None and _name(name) != current["name"]:
        fields["name"] = _name(name)
    if status is not None and status != current["status"]:
        if status not in _STATUSES:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"errors": [{"field": "status", "reason": "invalid"}]},
            )
        fields["status"] = status
        bump = True
    if credential_set and credential_ref != current["credential_ref"]:
        fields["credential_ref"] = _secret(credential_ref)
        bump = True
    if api_endpoint is not None and api_endpoint.strip() != current["api_endpoint"]:
        endpoint = _endpoint(settings, api_endpoint)
        _probe_healthy(settings, probe, endpoint)
        fields["api_endpoint"] = endpoint.url
        bump = True
    if not fields:
        return get_alertmanager(engine, caller, am_id, request_id)
    with engine.begin() as conn:
        updated = repo.update_am(conn, am_id=am_id, version=version, fields=fields, bump=bump)
        if updated is None:
            raise _version_conflict(conn, am_id)
        body = _public(conn, updated)
        insert_audit(
            conn,
            scope_id=scopes[0],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alertmanager.patch",
            object_type="am_cluster",
            object_id=am_id,
            request_id=request_id,
            result="SUCCESS",
            before={"status": current["status"], "config_epoch": int(current["config_epoch"])},
            after=_audit_cluster(body),
        )
        return body


def rotate_webhook_token(
    engine: Engine,
    caller: Principal,
    *,
    am_id: UUID,
    version: int,
    overlap_seconds: int,
    reason: str,
    request_id: UUID,
) -> dict[str, Any]:
    _current, scopes = _visible(engine, caller, am_id)
    _require_scope(engine, caller, scopes[0], request_id, "alertmanager.rotate_token")
    if "settings.manage" not in caller.global_permissions:
        _deny(engine, caller, request_id, "alertmanager.rotate_token", am_id)
    cleaned_reason = reason.strip()
    if cleaned_reason == "" or len(cleaned_reason) > 200:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "reason", "reason": "invalid"}]},
        )
    token = new_secret()
    with engine.begin() as conn:
        rotated = repo.rotate_token(
            conn,
            am_id=am_id,
            version=version,
            new_hash=digest(token),
            overlap_seconds=overlap_seconds,
        )
        if rotated is None:
            raise _version_conflict(conn, am_id)
        expires = rotated["previous_valid_until"]
        insert_audit(
            conn,
            scope_id=scopes[0],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alertmanager.rotate_token",
            object_type="am_cluster",
            object_id=am_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={
                "config_epoch": int(rotated["config_epoch"]),
                "overlap_seconds": overlap_seconds,
                "reason": cleaned_reason,
                "previous_retained": expires is not None,
            },
        )
    return {
        "token_once": token,
        "expires_old_at": expires,
        "version": int(rotated["version"]),
        "config_epoch": int(rotated["config_epoch"]),
    }


def bind_prometheus(
    engine: Engine,
    caller: Principal,
    *,
    am_id: UUID,
    version: int,
    prom_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    _current, scopes = _visible(engine, caller, am_id)
    _require_scope(engine, caller, scopes[0], request_id, "alertmanager.bind")
    unique_ids = list(dict.fromkeys(prom_ids))
    with engine.begin() as conn:
        locked = repo.lock_am(conn, am_id)
        if locked is None or int(locked["version"]) != version:
            raise _version_conflict(conn, am_id)
        desired = set(unique_ids)
        current_ids = set(repo.bound_prom_ids(conn, am_id))
        ordered = sorted(desired | current_ids, key=str)
        prom_scopes: dict[UUID, UUID] = {}
        for prom_id in ordered:
            prom = repo.lock_prom(conn, prom_id)
            if prom is None or not _can_see(caller, scope_ids(conn, prom_id)):
                raise AppError(404, "NOT_FOUND")
            visible = scope_ids(conn, prom_id)
            if not visible:
                raise AppError(404, "NOT_FOUND")
            prom_scopes[prom_id] = visible[0]
            holder = repo.lock_binding_for_prom(conn, prom_id)
            if holder is not None and holder != am_id and prom_id in desired:
                raise AppError(
                    409,
                    "BINDING_CONFLICT",
                    details={"prom_id": str(prom_id)},
                )
        changed = desired != current_ids
        for prom_id in current_ids - desired:
            repo.delete_binding(conn, am_id=am_id, prom_id=prom_id)
            repo.invalidate_prom_epoch(conn, prom_id)
        for prom_id in desired - current_ids:
            repo.insert_binding(
                conn,
                binding_id=uuid4(),
                prom_id=prom_id,
                am_id=am_id,
                scope_id=prom_scopes[prom_id],
            )
            repo.invalidate_prom_epoch(conn, prom_id)
        updated = locked
        if changed:
            updated = repo.update_am(
                conn,
                am_id=am_id,
                version=version,
                fields={},
                bump=True,
            )
            if updated is None:
                raise _version_conflict(conn, am_id)
        body = _public(conn, updated if updated is not None else locked)
        insert_audit(
            conn,
            scope_id=scopes[0],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alertmanager.bind",
            object_type="am_cluster",
            object_id=am_id,
            request_id=request_id,
            result="SUCCESS",
            before={"prom_ids": [str(item) for item in sorted(current_ids, key=str)]},
            after={"prom_ids": [str(item) for item in sorted(desired, key=str)]},
        )
        return body


def bind_alertmanagers_for_prom(
    engine: Engine,
    caller: Principal,
    *,
    prom_id: UUID,
    version: int,
    am_ids: list[UUID],
    request_id: UUID,
) -> dict[str, Any]:
    if len(set(am_ids)) > 1:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "am_ids", "reason": "limit"}]},
        )
    target = am_ids[0] if am_ids else None
    with engine.connect() as conn:
        preview = get_cluster(conn, prom_id)
        scopes = [] if preview is None else scope_ids(conn, prom_id)
        preview_holder = None if preview is None else repo.lock_binding_for_prom(conn, prom_id)
    if preview is None or not _can_see(caller, scopes):
        raise AppError(404, "NOT_FOUND")
    _require_scope(engine, caller, scopes[0], request_id, "alertmanager.bind")
    ams_to_lock = sorted({item for item in (preview_holder, target) if item is not None}, key=str)
    with engine.begin() as conn:
        locked_ams: dict[UUID, dict[str, Any]] = {}
        for am_id in ams_to_lock:
            locked = repo.lock_am(conn, am_id)
            am_scopes = [] if locked is None else repo.am_scope_ids(conn, am_id)
            if locked is None or not _can_see(caller, am_scopes):
                raise AppError(404, "NOT_FOUND")
            locked_ams[am_id] = locked
        prom = repo.lock_prom(conn, prom_id)
        prom_scopes = [] if prom is None else scope_ids(conn, prom_id)
        if prom is None or not _can_see(caller, prom_scopes):
            raise AppError(404, "NOT_FOUND")
        if int(prom["version"]) != version:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(prom["version"])},
            )
        holder = repo.lock_binding_for_prom(conn, prom_id)
        if holder is not None and holder not in locked_ams:
            raise AppError(
                409,
                "VERSION_CONFLICT",
                details={"current_version": int(prom["version"])},
            )
        if holder == target:
            return {"prom_id": prom_id, "am_ids": [] if target is None else [target]}
        if holder is not None:
            _detach_prom(
                conn,
                caller,
                holder,
                locked_ams[holder],
                prom_id,
                prom_scopes[0],
                request_id,
            )
        if target is not None:
            _attach_prom(
                conn,
                caller,
                target,
                locked_ams[target],
                prom_id,
                prom_scopes[0],
                request_id,
            )
        repo.invalidate_prom_epoch(conn, prom_id)
    return {"prom_id": prom_id, "am_ids": [] if target is None else [target]}


def _detach_prom(
    conn: Any,
    caller: Principal,
    am_id: UUID,
    locked: dict[str, Any],
    prom_id: UUID,
    scope_id: UUID,
    request_id: UUID,
) -> None:
    existing = repo.bound_prom_ids(conn, am_id)
    repo.delete_binding(conn, am_id=am_id, prom_id=prom_id)
    updated = repo.update_am(
        conn,
        am_id=am_id,
        version=int(locked["version"]),
        fields={},
        bump=True,
    )
    if updated is None:
        raise _version_conflict(conn, am_id)
    insert_audit(
        conn,
        scope_id=scope_id,
        actor_id=caller.user_id,
        actor_type="USER",
        action="alertmanager.bind",
        object_type="am_cluster",
        object_id=am_id,
        request_id=request_id,
        result="SUCCESS",
        before={"prom_ids": [str(item) for item in existing]},
        after={"prom_ids": [str(item) for item in existing if item != prom_id]},
    )


def _attach_prom(
    conn: Any,
    caller: Principal,
    am_id: UUID,
    locked: dict[str, Any],
    prom_id: UUID,
    scope_id: UUID,
    request_id: UUID,
) -> None:
    existing = [item for item in repo.bound_prom_ids(conn, am_id) if item != prom_id]
    other = repo.lock_binding_for_prom(conn, prom_id)
    if other is not None and other != am_id:
        raise AppError(409, "BINDING_CONFLICT", details={"prom_id": str(prom_id)})
    repo.insert_binding(
        conn,
        binding_id=uuid4(),
        prom_id=prom_id,
        am_id=am_id,
        scope_id=scope_id,
    )
    updated = repo.update_am(
        conn,
        am_id=am_id,
        version=int(locked["version"]),
        fields={},
        bump=True,
    )
    if updated is None:
        raise _version_conflict(conn, am_id)
    insert_audit(
        conn,
        scope_id=scope_id,
        actor_id=caller.user_id,
        actor_type="USER",
        action="alertmanager.bind",
        object_type="am_cluster",
        object_id=am_id,
        request_id=request_id,
        result="SUCCESS",
        before={"prom_ids": [str(item) for item in existing]},
        after={"prom_ids": [str(item) for item in [*existing, prom_id]]},
    )


def config_template(
    engine: Engine,
    settings: Settings,
    caller: Principal,
    am_id: UUID,
) -> dict[str, Any]:
    with engine.connect() as conn:
        row = repo.get_am(conn, am_id)
        scopes = [] if row is None else repo.am_scope_ids(conn, am_id)
        if row is None or not _can_see(caller, scopes):
            raise AppError(404, "NOT_FOUND")
    return {
        "yaml_template": render_template(
            am_id=am_id,
            public_base_url=settings.public_base_url,
        ),
        "required_refs": [_TEMPLATE_REF],
        "warnings": [
            "send_resolved 必须保持 true",
            "模板只含 secret 引用，不包含 webhook token",
            "webhook URL 指向平台公开基址，不是 Alertmanager 自身地址",
        ],
    }


def render_template(*, am_id: UUID, public_base_url: str) -> str:
    base = public_base_url.rstrip("/")
    webhook = f"{base}/api/v1/integrations/alertmanager/{am_id}/webhook"
    return (
        "route:\n"
        "  receiver: opspulse\n"
        "  group_by: ['alertname', 'platform_source_id']\n"
        "  group_wait: 30s\n"
        "  group_interval: 5m\n"
        "  repeat_interval: 4h\n"
        "receivers:\n"
        "  - name: opspulse\n"
        "    webhook_configs:\n"
        f"      - url: {webhook}\n"
        "        send_resolved: true\n"
        "        max_alerts: 0\n"
        "        http_config:\n"
        "          authorization:\n"
        "            type: Bearer\n"
        f"            credentials: {_TEMPLATE_REF}\n"
        "inhibit_rules: []\n"
    )


def create_test_receipt(
    engine: Engine,
    caller: Principal,
    *,
    am_id: UUID,
    expected_epoch: int,
    prom_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    current, scopes = _visible(engine, caller, am_id)
    _require_scope(engine, caller, scopes[0], request_id, "alertmanager.test")
    if int(current["config_epoch"]) != expected_epoch:
        raise AppError(409, "STALE_EPOCH")
    marker = new_secret()
    receipt_id = uuid4()
    with engine.begin() as conn:
        prom = repo.lock_prom(conn, prom_id)
        if prom is None or not _can_see(caller, scope_ids(conn, prom_id)):
            raise AppError(404, "NOT_FOUND")
        holder = repo.lock_binding_for_prom(conn, prom_id)
        if holder != am_id:
            raise AppError(409, "BINDING_CONFLICT", details={"prom_id": str(prom_id)})
        repo.insert_receipt(
            conn,
            {
                "id": receipt_id,
                "am_id": am_id,
                "prom_id": prom_id,
                "scope_id": scopes[0],
                "config_epoch": expected_epoch,
                "marker_hash": digest(marker),
                "detail": {"prom_id": str(prom_id)},
            },
        )
        insert_audit(
            conn,
            scope_id=scopes[0],
            actor_id=caller.user_id,
            actor_type="USER",
            action="alertmanager.test",
            object_type="webhook_test_receipt",
            object_id=receipt_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={"status": "PENDING", "config_epoch": expected_epoch},
        )
    return {"receipt_id": receipt_id, "status": "PENDING", "marker_once": marker}


def list_test_receipts(
    engine: Engine,
    caller: Principal,
    am_id: UUID,
) -> dict[str, Any]:
    with engine.connect() as conn:
        row = repo.get_am(conn, am_id)
        scopes = [] if row is None else repo.am_scope_ids(conn, am_id)
        if row is None or not _can_see(caller, scopes):
            raise AppError(404, "NOT_FOUND")
        items = [
            {
                "id": item["id"],
                "prom_id": item["prom_id"],
                "config_epoch": int(item["config_epoch"]),
                "status": item["status"],
                "created_at": item["created_at"],
                "received_at": item["received_at"],
            }
            for item in repo.list_receipts(conn, am_id)
        ]
    return {"items": items}


def reject_oversized_webhook(engine: Engine, *, am_id: UUID, request_id: UUID) -> None:
    _safe_audit(engine, request_id, am_id, "PAYLOAD_TOO_LARGE", "FAILURE")
    raise AppError(413, "PAYLOAD_TOO_LARGE")


def ingest_webhook(
    engine: Engine,
    settings: Settings,
    *,
    am_id: UUID,
    authorization: str | None,
    body: bytes,
    request_id: UUID,
) -> dict[str, Any]:
    presented = _bearer(authorization)
    if presented is None:
        _safe_audit(engine, request_id, am_id, "AUTH_REQUIRED", "DENIED")
        raise AppError(401, "AUTH_REQUIRED")
    if len(body) > settings.max_webhook_bytes:
        _safe_audit(engine, request_id, am_id, "PAYLOAD_TOO_LARGE", "FAILURE")
        raise AppError(413, "PAYLOAD_TOO_LARGE")
    try:
        parsed = parse_webhook(
            body,
            max_bytes=settings.max_webhook_bytes,
            max_alerts=settings.max_alerts_per_batch,
        )
    except AppError as exc:
        _safe_audit(engine, request_id, am_id, exc.code, "FAILURE")
        raise
    try:
        return _persist_batch(engine, am_id, presented, parsed, request_id)
    except AppError as exc:
        outcome = "DENIED" if exc.status_code == 403 else "FAILURE"
        _safe_audit(engine, request_id, am_id, exc.code, outcome)
        raise
    except Exception as exc:
        if _db_failure(exc):
            logger.warning("webhook_db_failure error_type=%s", type(exc).__name__)
            raise AppError(503, "SERVICE_UNAVAILABLE") from exc
        raise


def claim_raw(
    engine: Engine,
    *,
    limit: int,
    lease_seconds: int,
) -> list[dict[str, Any]]:
    if limit < 1 or lease_seconds < 1:
        raise AppError(422, "VALIDATION_ERROR")
    lease_token = uuid4()
    with engine.begin() as conn:
        rows = repo.claim_pending(
            conn,
            lease_token=lease_token,
            lease_seconds=lease_seconds,
            claim_limit=limit,
        )
    return [
        {
            "id": row["id"],
            "batch_id": row["batch_id"],
            "lease_token": row["lease_token"],
            "attempts": int(row["attempts"]),
        }
        for row in rows
    ]


def replay_raw(
    engine: Engine,
    caller: Principal,
    *,
    raw_id: UUID,
    request_id: UUID,
) -> dict[str, Any]:
    if "job.replay" not in caller.global_permissions:
        _deny(engine, caller, request_id, "raw.replay", raw_id)
    with engine.begin() as conn:
        current = repo.lock_raw(conn, raw_id)
        if current is None:
            raise AppError(404, "NOT_FOUND")
        updated = repo.replay_raw(conn, raw_id)
        if updated is None:
            raise AppError(404, "NOT_FOUND")
        insert_audit(
            conn,
            scope_id=current["receipt_scope_id"],
            actor_id=caller.user_id,
            actor_type="USER",
            action="raw.replay",
            object_type="raw_alert",
            object_id=raw_id,
            request_id=request_id,
            result="SUCCESS",
            before={"bucket": current["bucket"]},
            after={"bucket": updated["bucket"], "batch_id": str(updated["batch_id"])},
        )
    return {
        "id": updated["id"],
        "batch_id": updated["batch_id"],
        "bucket": updated["bucket"],
        "received_at": updated["received_at"],
        "attempts": int(updated["attempts"]),
    }


def _persist_batch(
    engine: Engine,
    am_id: UUID,
    presented: str,
    parsed: ParsedBatch,
    request_id: UUID,
) -> dict[str, Any]:
    with engine.begin() as conn:
        am = repo.lock_am_auth(conn, am_id)
        if not _token_ok(am, presented):
            raise AppError(403, "FORBIDDEN")
        assert am is not None
        batch_id = uuid4()
        sources = repo.logical_sources(conn, am_id)
        scopes = repo.am_scope_ids(conn, am_id)
        if not scopes:
            raise AppError(500, "INTERNAL_ERROR")
        business_scope = scopes[0]
        received = conn.execute(text_now()).scalar_one()
        batch_marker = "TRUNCATED_ALERTS" if parsed.truncated_count else None
        repo.insert_batch(
            conn,
            {
                "id": batch_id,
                "am_id": am_id,
                "truncated_count": parsed.truncated_count,
                "truncation_marker": batch_marker,
                "request_id": request_id,
                "alert_count": len(parsed.alerts),
                "group_key": parsed.group_key,
                "receiver": parsed.receiver,
                "payload": parsed.payload,
            },
        )
        isolated_count = 0
        test_count = 0
        receipt_updates: list[tuple[UUID, str]] = []
        for index, alert in enumerate(parsed.alerts):
            decision = _classify(
                conn,
                am_id,
                str(am["status"]),
                int(am["config_epoch"]),
                sources,
                alert,
            )
            if decision["bucket"] == "QUARANTINE":
                isolated_count += 1
            if decision["bucket"] == "TEST":
                test_count += 1
            if decision["receipt_id"] is not None:
                receipt_updates.append((decision["receipt_id"], decision["receipt_status"]))
            repo.insert_raw(
                conn,
                {
                    "id": uuid4(),
                    "batch_id": batch_id,
                    "item_index": index,
                    "received_at": received,
                    "receipt_scope_id": decision["receipt_scope_id"],
                    "scope_id": decision["scope_id"],
                    "source_key": decision["source_key"],
                    "identity_key": _identity(alert),
                    "source_status": alert.status,
                    "starts_at": alert.starts_at,
                    "starts_at_exact": alert.starts_at_exact,
                    "ends_at": alert.ends_at,
                    "ends_at_exact": alert.ends_at_exact,
                    "labels": alert.labels,
                    "annotations": alert.annotations,
                    "original_severity": alert.original_severity,
                    "severity": alert.severity,
                    "bucket": decision["bucket"],
                    "binding_state": decision["binding_state"],
                    "isolation_reason": decision["isolation_reason"],
                    "fingerprint": alert.fingerprint,
                    "generator_url": alert.generator_url,
                    "truncation_flags": list(alert.truncation_flags),
                    "field_truncations": list(alert.field_truncations),
                },
            )
        for receipt_id, status in receipt_updates:
            repo.mark_receipt(conn, receipt_id=receipt_id, status=status, batch_id=batch_id)
        insert_audit(
            conn,
            scope_id=business_scope,
            actor_id=None,
            actor_type="SYSTEM",
            action="webhook.ingest",
            object_type="webhook_batch",
            object_id=batch_id,
            request_id=request_id,
            result="SUCCESS",
            before=None,
            after={
                "accepted_count": len(parsed.alerts),
                "truncated_count": parsed.truncated_count,
                "isolated_count": isolated_count,
                "test_count": test_count,
            },
        )
        stored = {
            "batch_id": batch_id,
            "accepted_count": len(parsed.alerts),
            "truncated_count": parsed.truncated_count,
        }
    return stored


def text_now() -> Any:
    from sqlalchemy import text

    return text("SELECT clock_timestamp()")


def _classify(
    conn: Any,
    am_id: UUID,
    status: str,
    config_epoch: int,
    sources: list[str],
    alert: ParsedAlert,
) -> dict[str, Any]:
    source_key, unknown, reason = _source_decision(am_id, status, sources, alert.labels)
    receipt_id = None
    receipt_status = "RECEIVED"
    marker = alert.labels.get("platform_test_receipt")
    bucket = "PENDING"
    binding_state = "UNBOUND"
    isolation_reason = None
    receipt_scope = _business_scope(conn, am_id)
    scope_id = receipt_scope
    if isinstance(marker, str) and marker != "":
        found = repo.lock_receipt_by_hash(conn, am_id=am_id, marker_hash=digest(marker))
        if found is None:
            bucket = "QUARANTINE"
            binding_state = "QUARANTINE"
            isolation_reason = "test_marker_unknown"
            receipt_scope = QUARANTINE_SCOPE_ID
            scope_id = QUARANTINE_SCOPE_ID
            if not source_key.startswith("quarantine:"):
                source_key = f"quarantine:{am_id}:{source_key}"
        else:
            bucket = "TEST"
            binding_state = "TEST"
            isolation_reason = None
            receipt_id = found["id"]
            same_epoch = int(found["config_epoch"]) == config_epoch
            receipt_status = "RECEIVED" if same_epoch else "MISMATCH"
    elif unknown:
        bucket = "QUARANTINE"
        binding_state = "QUARANTINE"
        isolation_reason = reason
        receipt_scope = QUARANTINE_SCOPE_ID
        scope_id = QUARANTINE_SCOPE_ID
    return {
        "source_key": source_key,
        "bucket": bucket,
        "binding_state": binding_state,
        "isolation_reason": isolation_reason,
        "receipt_scope_id": receipt_scope,
        "scope_id": scope_id,
        "receipt_id": receipt_id,
        "receipt_status": receipt_status,
    }


def _business_scope(conn: Any, am_id: UUID) -> UUID:
    scopes = repo.am_scope_ids(conn, am_id)
    if not scopes:
        raise AppError(500, "INTERNAL_ERROR")
    return scopes[0]


def _source_decision(
    am_id: UUID,
    status: str,
    sources: list[str],
    labels: dict[str, str],
) -> tuple[str, bool, str | None]:
    label = labels.get("platform_source_id")
    if label:
        if label in sources:
            source_key, unknown, reason = label, False, None
        else:
            digest_hex = hashlib.sha256(label.encode("utf-8")).hexdigest()[:16]
            source_key, unknown, reason = f"quarantine:{am_id}:{digest_hex}", True, "unknown_source"
    elif len(sources) == 1:
        source_key, unknown, reason = sources[0], False, None
    else:
        source_key, unknown, reason = f"quarantine:{am_id}:missing", True, "missing_source"
    if status == "DISABLED":
        if not source_key.startswith("quarantine:"):
            source_key = f"quarantine:{am_id}:{source_key}"
        return source_key, True, "disabled"
    if status == "ISOLATED":
        if not source_key.startswith("quarantine:"):
            source_key = f"quarantine:{am_id}:{source_key}"
        return source_key, True, "isolated"
    return source_key, unknown, reason


def _identity(alert: ParsedAlert) -> str:
    if alert.fingerprint:
        return alert.fingerprint
    material = {
        "alertname": alert.labels.get("alertname", ""),
        "labels": {key: alert.labels[key] for key in sorted(alert.labels)},
    }
    encoded = json.dumps(material, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _token_ok(row: dict[str, Any] | None, presented: str) -> bool:
    current = bytes(row["webhook_token_hash"]) if row is not None else _DUMMY_HASH
    previous_live = bool(row["previous_live"]) if row is not None else False
    if previous_live and row is not None:
        previous = bytes(row["previous_token_hash"])
    else:
        previous = _DUMMY_HASH
    ok_current = matches(current, presented)
    ok_previous = matches(previous, presented)
    return row is not None and (ok_current or ok_previous)


def _bearer(header: str | None) -> str | None:
    if header is None:
        return None
    parts = header.split(" ", 1)
    if len(parts) != 2 or parts[0] != "Bearer":
        return None
    token = parts[1].strip()
    if token == "":
        return None
    return token


def _db_failure(exc: BaseException) -> bool:
    return isinstance(exc, (OperationalError, DBAPIError))


def _safe_audit(
    engine: Engine,
    request_id: UUID,
    am_id: UUID,
    code: str,
    result: str,
) -> None:
    try:
        with engine.begin() as conn:
            insert_audit(
                conn,
                scope_id=None,
                actor_id=None,
                actor_type="ANONYMOUS",
                action="webhook.ingest",
                object_type="am_cluster",
                object_id=am_id,
                request_id=request_id,
                result=result,
                before=None,
                after={"code": code},
            )
    except Exception as exc:
        if _db_failure(exc):
            logger.warning("webhook_audit_failed error_type=%s", type(exc).__name__)
            return
        raise


def _public(conn: Any, row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "api_endpoint": row["api_endpoint"],
        "credential_ref": row["credential_ref"],
        "config_epoch": int(row["config_epoch"]),
        "ready_epoch": None if row["ready_epoch"] is None else int(row["ready_epoch"]),
        "status": row["status"],
        "version": int(row["version"]),
        "scope_ids": repo.am_scope_ids(conn, row["id"]),
        "prom_ids": repo.bound_prom_ids(conn, row["id"]),
    }


def _audit_cluster(body: dict[str, Any]) -> dict[str, Any]:
    copied = {
        "name": body["name"],
        "status": body["status"],
        "config_epoch": body["config_epoch"],
        "credential_ref_set": body.get("credential_ref") is not None,
        "prom_ids": [str(item) for item in body.get("prom_ids", [])],
    }
    return copied


def _visible(engine: Engine, caller: Principal, am_id: UUID) -> tuple[dict[str, Any], list[UUID]]:
    with engine.connect() as conn:
        row = repo.get_am(conn, am_id)
        scopes = [] if row is None else repo.am_scope_ids(conn, am_id)
    if row is None or not _can_see(caller, scopes):
        raise AppError(404, "NOT_FOUND")
    return row, scopes


def _version_conflict(conn: Any, am_id: UUID) -> AppError:
    fresh = repo.get_am(conn, am_id)
    current_version = None if fresh is None else int(fresh["version"])
    return AppError(409, "VERSION_CONFLICT", details={"current_version": current_version})


def _selected_scopes(
    engine: Engine,
    caller: Principal,
    scope_id: UUID | None,
    request_id: UUID,
    action: str,
) -> list[UUID]:
    granted = [scope for perm, scope in caller.grant_pairs if perm == "integration.manage"]
    if scope_id is not None:
        if scope_id not in granted:
            _deny(engine, caller, request_id, action, None)
        return [scope_id]
    if not granted:
        _deny(engine, caller, request_id, action, None)
    return granted


def _can_see(caller: Principal, scopes: list[UUID]) -> bool:
    return any(allows(caller, "integration.manage", scope) for scope in scopes)


def _require_scope(
    engine: Engine,
    caller: Principal,
    scope_id: UUID,
    request_id: UUID,
    action: str,
) -> None:
    if not allows(caller, "integration.manage", scope_id):
        _deny(engine, caller, request_id, action, None)


def _deny(
    engine: Engine,
    caller: Principal,
    request_id: UUID,
    action: str,
    object_id: UUID | None,
) -> None:
    with engine.begin() as conn:
        insert_audit(
            conn,
            scope_id=None,
            actor_id=caller.user_id,
            actor_type="USER",
            action=action,
            object_type="am_cluster",
            object_id=object_id,
            request_id=request_id,
            result="DENIED",
            before=None,
            after={},
        )
    raise AppError(403, "FORBIDDEN")


def _name(value: str) -> str:
    cleaned = value.strip()
    if cleaned == "" or len(cleaned) > 128:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "name", "reason": "invalid"}]},
        )
    return cleaned


def _secret(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if _SECRET.fullmatch(value) is None:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            details={"errors": [{"field": "credential_ref", "reason": "invalid"}]},
        )
    return value


def _endpoint(settings: Settings, url: str) -> Any:
    return authorize_endpoint(
        url,
        allowlist=parse_allowlist(settings.prom_allowlist),
        cidrs=parse_cidrs(settings.prom_allow_cidrs),
    )


def _probe_healthy(settings: Settings, probe: Probe, endpoint: Any) -> None:
    health = probe.request(
        endpoint,
        "GET",
        "/-/healthy",
        ca_file=settings.prom_ca_file or None,
        timeout=settings.prom_http_timeout_seconds,
    )
    if health.ambiguous:
        raise AppError(504, "UPSTREAM_TIMEOUT")
    if health.error_code == "TLS_VERIFY_FAILED":
        raise AppError(422, "TLS_VERIFY_FAILED")
    if health.error_code is not None or health.status != 200:
        raise AppError(502, "UPSTREAM_ERROR")


def _page(
    items: list[dict[str, Any]],
    total: int,
    page: int,
    page_size: int,
    as_of: Any,
    timezone_name: str,
) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "as_of": as_of,
        "business_timezone": timezone_name,
    }
