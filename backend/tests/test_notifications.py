"""#20 real PostgreSQL, synthetic recipients, no provider network calls."""

from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_alertmanager_webhook import _headers, _login
from tests.test_manual_alerts import manual as manual

from app.domains.notification import delivery


@pytest.fixture
def notify(manual):
    with manual["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO role_permissions(role_id,permission_id)
            SELECT :role,id FROM permissions WHERE code IN
            ('inbox.read','inbox.mark_read','notification.retry','notification.reconcile',
             'contact.manage','policy.manage','channel.manage')"""),
            {"role": manual["duty_role_id"]},
        )
        db.execute(
            text("INSERT INTO contacts(scope_id,user_id) VALUES (:scope,:user)"),
            {"scope": manual["scope_a"], "user": manual["u1"]["id"]},
        )
    csrf = _login(manual["client"], "duty.a1")["csrf_token"]
    manual["csrf"] = csrf
    return manual


def create(env, severity="P3"):
    response = env["client"].post(
        "/api/v1/alerts/manual",
        headers={**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())},
        json={"title": "Synthetic", "severity": severity, "node_ids": [env["node_a"]]},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


def test_inbox_unique_read_and_revoke(notify):
    engine = notify["engine"]
    client = notify["client"]
    user = UUID(notify["u1"]["id"])
    event = create(notify)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: delivery.plan(engine, event, user), range(2)))
        list(pool.map(lambda _: delivery.process(engine), range(2)))
    page = client.get("/api/v1/inbox").json()
    assert page["total"] == page["unread_count"] == 1
    message = page["items"][0]
    assert message["event_id"] == str(event)
    path = "/api/v1/inbox/" + message["id"] + "/read"

    def mark(_):
        return client.patch(path, headers=_headers(notify["csrf"]), json={"read": True})

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(mark, range(2))
    assert first.status_code == second.status_code == 200
    assert first.json()["read_at"] == second.json()["read_at"]
    assert client.get("/api/v1/inbox?unread=true").json()["total"] == 0
    client.post("/api/v1/auth/logout", headers=_headers(notify["csrf"]))
    csrf = _login(client, "duty.a2")["csrf_token"]
    assert client.get("/api/v1/inbox").json()["total"] == 0
    assert client.patch(path, headers=_headers(csrf), json={"read": True}).status_code == 404
    client.post("/api/v1/auth/logout", headers=_headers(csrf))
    _login(client, "duty.a1")
    with engine.begin() as db:
        db.execute(
            text("""DELETE FROM role_permissions WHERE role_id=:id AND permission_id IN
        (SELECT id FROM permissions WHERE code='alert.read')"""),
            {"id": notify["duty_role_id"]},
        )
    assert client.get("/api/v1/inbox").status_code == 403


def test_disabled_recipient_and_close(notify):
    engine = notify["engine"]
    user = UUID(notify["u1"]["id"])
    event = create(notify, "P4")
    delivery.plan(engine, event, user)
    with engine.begin() as db:
        db.execute(text("UPDATE users SET enabled=false WHERE id=:id"), {"id": user})
    delivery.process(engine)
    with engine.connect() as db:
        assert db.scalar(text("SELECT status FROM notification_jobs")) == "SKIPPED_AUTH"
        assert db.scalar(text("SELECT count(*) FROM inbox_messages")) == 0


def test_ambiguous_and_expired_sending(notify):
    engine = notify["engine"]
    user = UUID(notify["u1"]["id"])
    event = create(notify, "P1")
    delivery.plan(engine, event, user)
    with engine.connect() as db:
        assert set(db.scalars(text("SELECT channel_kind FROM notification_jobs"))) == {
            "WECOM",
            "SMS",
        }
    job = delivery.claim(engine, simulation=True)
    assert delivery.start(engine, job)
    with engine.begin() as db:
        db.execute(text("UPDATE notification_jobs SET lease_until=now() WHERE status='SENDING'"))
    delivery.process(engine, simulation=True, outcome="AMBIGUOUS")
    assert not delivery.finish(engine, job, "ACCEPTED")
    assert not delivery.claim(engine, simulation=True)
    with engine.connect() as db:
        assert list(db.scalars(text("SELECT status FROM notification_jobs"))) == ["UNKNOWN"] * 2
        assert db.scalar(text("SELECT count(*) FROM notification_attempts")) == 2
    path = "/api/v1/notification-jobs/" + str(job.id)
    headers = {**_headers(notify["csrf"]), "Idempotency-Key": str(uuid4())}
    client = notify["client"]
    version = next(
        x["version"]
        for x in client.get("/api/v1/notification-jobs").json()["items"]
        if x["id"] == str(job.id)
    )
    body = {"reason": "synthetic check", "expected_version": version}
    assert client.post(path + "/retry", headers=headers, json=body).status_code == 409
    body.update(outcome="FAILED", evidence_ref="evidence-1")
    result = client.post(path + "/reconcile", headers=headers, json=body)
    assert result.status_code == 200, result.text
    assert client.post(path + "/reconcile", headers=headers, json=body).json() == result.json()


def test_epoch_and_scoped_oncall(notify):
    client = notify["client"]
    headers = _headers(notify["csrf"])
    scope = notify["scope_a"]

    def check():
        return client.post(
            "/api/v1/notification-policies/preflight", headers=headers, json={"scope_id": scope}
        ).json()

    assert "SMS_DISABLED" in check()["issues"]
    contact = {
        "scope_id": scope,
        "user_id": notify["u1"]["id"],
        "enabled": True,
        "roles": ["FIRST_ONCALL"],
        "endpoint_refs": {"SMS": "secret://sms_route"},
    }
    path = "/api/v1/contacts"
    assert client.put(path, headers=_headers(notify["csrf"], 1), json=contact).status_code == 200
    assert client.put(path, headers=_headers(notify["csrf"], 1), json=contact).status_code == 409
    assert "FIRST_ONCALL_MISSING" not in check()["issues"]
    for field, value, code in (
        ("scope_id", notify["scope_b"], 403),
        ("user_id", notify["ub"]["id"], 422),
    ):
        resp = client.put(path, headers=_headers(notify["csrf"], 0), json={**contact, field: value})
        assert resp.status_code == code, resp.text
    body = {
        "kind": "SMS",
        "enabled": True,
        "credential_ref": "secret://mock",
        "endpoint_ref": "secret://route",
    }
    path = "/api/v1/channels"
    response = client.put(path, json=body, headers=_headers(notify["csrf"], 0))
    assert response.status_code == 200, response.text
    assert "SMS_UNVERIFIED" in check()["issues"]
    with notify["engine"].begin() as db:
        db.execute(text("UPDATE channels SET verified_epoch=config_epoch"))
    assert "SMS_UNVERIFIED" not in check()["issues"]
    response = client.put(
        path, json={**body, "enabled": False}, headers=_headers(notify["csrf"], 1)
    )
    assert response.json()["verified_epoch"] is None
    assert "SMS_DISABLED" in check()["issues"]
    assert (
        client.put(
            path,
            json={**body, "endpoint_ref": "http://not-allowed"},
            headers=_headers(notify["csrf"], 2),
        ).status_code
        == 422
    )
    assert not check()["delivery_enabled"]


@pytest.mark.parametrize("action", ["recover", "close"])
def test_event_change_before_send_and_stale_lease(notify, action):
    engine = notify["engine"]
    event = create(notify)
    delivery.plan(engine, event, UUID(notify["u1"]["id"]))
    first = delivery.claim(engine)
    with engine.begin() as db:
        db.execute(text("UPDATE notification_jobs SET lease_until=now()"))
    next_job = delivery.claim(engine)
    assert first.id == next_job.id and first.token != next_job.token
    assert not delivery.start(engine, first)
    response = notify["client"].post(
        f"/api/v1/alerts/{event}/{action}",
        headers=_headers(notify["csrf"], 1),
        json={"reason": "OTHER", "description": "closed"} if action == "close" else None,
    )
    assert response.status_code == 200, response.text
    assert not delivery.start(engine, next_job)
    with engine.connect() as db:
        assert db.scalar(text("SELECT status FROM notification_jobs")) == "CANCELLED"
        assert db.scalar(text("SELECT count(*) FROM notification_attempts")) == 0


def test_not_accepted_backoff_and_attempt_cap(notify):
    engine = notify["engine"]
    event = create(notify, "P2")
    delivery.plan(engine, event, UUID(notify["u1"]["id"]))
    for attempt in range(1, 6):
        delivery.process(engine, simulation=True, outcome="RETRYABLE_NOT_ACCEPTED")
        with engine.begin() as db:
            states = dict(
                db.execute(text("SELECT channel_kind,status FROM notification_jobs")).all()
            )
            expected = "RETRY_WAIT" if attempt < 5 else "FAILED"
            assert states == {"WECOM": expected, "EMAIL": expected}
            assert db.scalar(text("SELECT count(*) FROM notification_attempts")) == attempt * 2
            db.execute(text("UPDATE notification_jobs SET available_at=now()"))
    assert not delivery.claim(engine, simulation=True)
    with engine.connect() as db:
        assert (
            db.scalar(text("SELECT count(DISTINCT provider_key) FROM notification_attempts")) == 2
        )


def test_job_filters_and_explicit_retry(notify):
    client = notify["client"]
    engine = notify["engine"]
    event = create(notify, "P1")
    delivery.plan(engine, event, UUID(notify["u1"]["id"]))
    delivery.process(engine, simulation=True, outcome="PERMANENT_FAILURE")
    base = "/api/v1/notification-jobs"
    assert client.get(base, params={"scope_id": notify["scope_b"]}).status_code == 403
    for field, value in (("event_id", str(uuid4())), ("status", "UNKNOWN"), ("stage", "RECOVERY")):
        assert client.get(base, params={field: value}).json()["total"] == 0
    data = client.get(
        base, params={"event_id": str(event), "status": "FAILED", "stage": "INITIAL"}
    ).json()
    assert data["total"] == 2
    job = data["items"][0]
    path = base + "/" + job["id"] + "/retry"
    body = {"expected_version": job["version"], "reason": "synthetic test"}
    headers = {**_headers(notify["csrf"]), "Idempotency-Key": str(uuid4())}
    first = client.post(path, headers=headers, json=body)
    assert first.status_code == 202, first.text
    assert first.json() == client.post(path, headers=headers, json=body).json()
    delivery.process(engine)
    assert client.get(base, params={"status": "PENDING"}).json()["total"] == 1
    delivery.process(engine, simulation=True, outcome="ACCEPTED")
    assert client.get(base, params={"status": "SIMULATED"}).json()["total"] == 1
    client.post("/api/v1/auth/logout", headers=_headers(notify["csrf"]))
    csrf = _login(client, "reader.a1")["csrf_token"]
    headers = {**_headers(csrf), "Idempotency-Key": str(uuid4())}
    assert client.post(path, headers=headers, json=body).status_code == 403
    assert (
        client.post(
            base + "/" + job["id"] + "/reconcile",
            headers=headers,
            json={**body, "outcome": "FAILED", "evidence_ref": "test"},
        ).status_code
        == 403
    )


def test_inbox_failure_atomic(notify):
    from sqlalchemy.exc import IntegrityError

    engine = notify["engine"]
    event = create(notify)
    delivery.plan(engine, event, UUID(notify["u1"]["id"]))
    job = delivery.claim(engine)
    with engine.begin() as db:
        db.execute(text("ALTER TABLE inbox_messages ADD CONSTRAINT fail_check CHECK(false)"))
    try:
        with pytest.raises(IntegrityError):
            delivery.start(engine, job)
        with engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM notification_attempts")) == 0
            assert db.scalar(text("SELECT status FROM notification_jobs")) == "LEASED"
    finally:
        with engine.begin() as db:
            db.execute(text("ALTER TABLE inbox_messages DROP CONSTRAINT fail_check"))
    delivery.start(engine, job)
    assert notify["client"].get("/api/v1/inbox").json()["unread_count"] == 1


def test_draft_epoch_changes(notify):
    client = notify["client"]
    base = "/api/v1/notification-policies"
    scope = {"scope_id": notify["scope_a"]}
    headers = _headers(notify["csrf"])
    initial = client.post(base + "/preflight", headers=headers, json=scope).json()
    assert initial["version"] == 0 and not initial["current"]
    result = client.post(base, headers=_headers(notify["csrf"], 0), json=scope)
    assert result.status_code == 201, result.text
    assert client.post(base + "/preflight", headers=headers, json=scope).json()["current"]
    assert client.post(base, headers=_headers(notify["csrf"], 0), json=scope).status_code == 409
    channel = {
        "kind": "WECOM",
        "enabled": True,
        "endpoint_ref": "secret://service",
        "credential_ref": "secret://credential",
    }
    assert (
        client.put(
            "/api/v1/channels", headers=_headers(notify["csrf"], 0), json=channel
        ).status_code
        == 200
    )
    assert not client.post(base + "/preflight", headers=headers, json=scope).json()["current"]


def test_concurrent_draft_version(notify):
    def submit(_):
        return (
            notify["client"]
            .post(
                "/api/v1/notification-policies",
                headers=_headers(notify["csrf"], 0),
                json={"scope_id": notify["scope_a"]},
            )
            .status_code
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, range(2))) == [201, 409]


def test_equivalent_recipient_revocation_invalidates_draft(notify):
    engine = notify["engine"]
    client = notify["client"]
    scope = {"scope_id": notify["scope_a"]}
    base = "/api/v1/notification-policies"
    with engine.begin() as db:
        db.execute(
            text("INSERT INTO contacts(scope_id,user_id) VALUES (:s,:u)"),
            {"s": notify["scope_a"], "u": notify["u2"]["id"]},
        )
        db.execute(
            text("""INSERT INTO notification_groups(scope_id,user_id,role)
            SELECT scope_id,user_id,'FIRST_ONCALL' FROM contacts""")
        )
    response = client.post(base, headers=_headers(notify["csrf"], 0), json=scope)
    assert response.status_code == 201

    def check():
        return client.post(base + "/preflight", headers=_headers(notify["csrf"]), json=scope).json()

    initial = check()
    assert initial["current"]
    with engine.begin() as db:
        db.execute(text("UPDATE users SET enabled=false WHERE id=:id"), {"id": notify["u2"]["id"]})
    updated = check()
    assert updated["issues"] == initial["issues"]
    assert not updated["current"]
