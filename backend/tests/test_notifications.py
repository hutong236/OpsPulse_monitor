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
