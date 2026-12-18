"""#21 stage verification against PG16. No provider or production routing."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_alertmanager_webhook import _headers, _login
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import create
from tests.test_notifications import notify as notify

from app.domains.notification.escalation import due_stages

BASE = "/api/v1/notification-windows"


def preview(env, event):
    result = env["client"].post(
        f"/api/v1/alerts/{event}/notification-preview", headers=_headers(env["csrf"])
    )
    assert result.status_code == 200, result.text
    return result.json()


def window(env, start, end, matchers):
    return {
        "scope_id": env["scope_a"],
        "starts_at": start.isoformat(),
        "ends_at": end.isoformat(),
        "matchers": matchers,
    }


def headers(env):
    return {**_headers(env["csrf"]), "Idempotency-Key": str(uuid4())}


@pytest.mark.parametrize(
    ("severity", "seconds", "stage"),
    [("P1", 300, "P1_UNCLAIMED_5"), ("P1", 1800, "P1_ACTIVE_30"), ("P2", 900, "P2_UNCLAIMED_15")],
)
def test_boundary(severity, seconds, stage):
    created = datetime.now(UTC)
    due = created + timedelta(seconds=seconds)

    def stages(now):
        return due_stages(severity, "FIRING", created, None, None, now)

    assert stage not in stages(due - timedelta(microseconds=1))
    assert stages(due)[stage] == due
    assert stage not in due_stages(severity, "CLOSED", created, None, None, due)


def test_window_api(notify):
    client = notify["client"]
    now = datetime.now(UTC)
    body = window(notify, now, now + timedelta(hours=1), {"severity": "P1"})
    for matchers in (
        {},
        {"resource_id": notify["res_b"]["id"]},
        {"all_scope": True, "severity": "P2"},
    ):
        assert (
            client.post(
                BASE, json={**body, "matchers": matchers}, headers=headers(notify)
            ).status_code
            == 422
        )
    assert (
        client.post(
            BASE, json={**body, "scope_id": notify["scope_b"]}, headers=headers(notify)
        ).status_code
        == 403
    )
    h = headers(notify)
    first = client.post(BASE, json=body, headers=h)
    assert first.status_code == 201, first.text
    assert client.post(BASE, json=body, headers=h).json() == first.json()
    assert client.post(BASE, json={**body, "enabled": False}, headers=h).status_code == 409
    path = BASE + "/" + first.json()["id"]
    assert client.get(path).json()["version"] == 1
    assert (
        client.patch(path, json={"enabled": False}, headers=_headers(notify["csrf"])).status_code
        == 428
    )
    v1 = _headers(notify["csrf"], 1)
    assert client.patch(path, json={"enabled": False}, headers=v1).status_code == 200
    assert client.delete(path, headers=v1).status_code == 409
    assert client.delete(path, headers=_headers(notify["csrf"], 2)).status_code == 204
    assert (
        client.get(BASE, params={"scope_id": notify["scope_a"], "active": "true"}).json()["total"]
        == 0
    )
    client.post("/api/v1/auth/logout", headers=_headers(notify["csrf"]))
    _login(client, "reader.a1")
    assert client.get(path).status_code == 404
    assert client.get(BASE, params={"scope_id": notify["scope_a"]}).status_code == 403


def age(env, event, seconds):
    with env["engine"].begin() as db:
        db.execute(
            text("""UPDATE alert_events SET repeat_count=99,
            created_at=clock_timestamp()-make_interval(secs=>:seconds) WHERE id=:id"""),
            {"seconds": seconds, "id": event},
        )


def test_overlap_and_claim_recover_close(notify):
    event = create(notify, "P1")
    age(notify, event, 1801)
    client = notify["client"]
    now = datetime.now(UTC)
    for a, b in ((-40, 2), (-5, 4)):
        body = window(
            notify, now + timedelta(minutes=a), now + timedelta(minutes=b), {"severity": "P1"}
        )
        assert client.post(BASE, headers=headers(notify), json=body).status_code == 201
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(lambda _: preview(notify, event), range(2))
    assert first["muted"]
    assert first["stages"] == second["stages"]
    assert {s["stage"] for s in first["stages"]} == {"INITIAL", "P1_UNCLAIMED_5", "P1_ACTIVE_30"}
    assert all(s["channels"] == ["INBOX"] for s in first["stages"])

    def action(name, version, body):
        r = client.post(
            f"/api/v1/alerts/{event}/" + name, headers=_headers(notify["csrf"], version), json=body
        )
        assert r.status_code == 200, r.text

    action("claim", 1, {})
    result = preview(notify, event)
    assert "P1_UNCLAIMED_5" not in result["eligible"] and "P1_ACTIVE_30" in result["eligible"]
    action("recover", 2, None)
    assert set(preview(notify, event)["eligible"]) == {"RECOVERY", "P1_ARCHIVE_30"}
    action("close", 3, {"reason": "RESOLVED_CONFIRMED"})
    assert not preview(notify, event)["eligible"]
    with notify["engine"].connect() as db:
        assert db.scalar(text("SELECT count(*) FROM notification_jobs")) == 0
        assert db.scalar(text("SELECT count(*) FROM notification_stages")) == 5


def test_first_claim_suppresses_unclaimed(notify):
    event = create(notify, "P2")
    assert (
        notify["client"]
        .post(f"/api/v1/alerts/{event}/claim", headers=_headers(notify["csrf"], 1), json={})
        .status_code
        == 200
    )
    age(notify, event, 901)
    assert preview(notify, event)["eligible"] == ["INITIAL"]


def test_observed_end_once_and_missed_interval(notify):
    event = create(notify, "P1")
    age(notify, event, 3600)
    engine = notify["engine"]
    base = datetime.now(UTC) - timedelta(minutes=59)

    def seed(a, b, observed):
        params = {
            "lo": base + timedelta(minutes=a),
            "hi": base + timedelta(minutes=b),
            "event": event,
            "s": notify["scope_a"],
        }
        with engine.begin() as db:
            db.execute(
                text("""INSERT INTO notification_windows(scope_id,starts_at,ends_at,all_scope)
                VALUES(:s,:lo,:hi,true)"""),
                params,
            )
            if observed:
                db.execute(
                    text("""INSERT INTO notification_observations
                    (scope_id,event_id,observed_start,observed_end)
                    VALUES(:s,:event,:lo,:hi)"""),
                    params,
                )

    seed(0, 8, True)
    seed(6, 10, False)

    def endings(result):
        return [item for item in result["stages"] if item["stage"] == "MUTE_END"]

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: preview(notify, event), range(2)))
    assert all(len(endings(r)) == 1 for r in results)
    assert all(not r["gaps"] for r in results)
    seed(14, 18, True)
    second = preview(notify, event)
    assert len(endings(second)) == 2 and not second["gaps"]
    seed(20, 23, True)
    seed(25, 29, False)
    missed = preview(notify, event)
    assert missed["gaps"] and "MUTE_END" not in missed["eligible"]
    assert len(endings(missed)) == 2


def test_half_open_and_scope_guard(notify):
    event = create(notify, "P2")
    age(notify, event, 901)
    with notify["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO notification_windows(scope_id,starts_at,ends_at,severity)
           SELECT scope_id,created_at,created_at+interval '15 minutes','P2'
           FROM alert_events WHERE id=:id"""),
            {"id": event},
        )
    path = f"/api/v1/alerts/{event}/notification-preview"
    assert (
        notify["client"]
        .post(path, params={"scope_id": notify["scope_b"]}, headers=_headers(notify["csrf"]))
        .status_code
        == 404
    )
    result = preview(notify, event)
    assert result["gaps"] and not result["muted"]
    by_name = {item["stage"]: item for item in result["stages"]}
    assert by_name["INITIAL"]["muted"] and not by_name["P2_UNCLAIMED_15"]["muted"]
    assert by_name["P2_UNCLAIMED_15"]["channels"] == ["WECOM"]
    assert "MUTE_END" not in by_name


def test_replay_audit_and_deleted_resource_disable(notify):
    client = notify["client"]
    now = datetime.now(UTC)
    resource = notify["res_a"]["id"]
    body = window(notify, now, now + timedelta(hours=1), {"resource_id": resource})
    h = headers(notify)
    first = client.post(BASE, headers=h, json=body)
    assert first.status_code == 201
    assert client.post(BASE, headers=h, json=body).json() == first.json()
    with notify["engine"].begin() as db:
        ids = db.scalars(
            text("""SELECT object_id FROM audit_logs
            WHERE action='notification_window.create' AND result='SUCCESS'""")
        ).all()
        assert len(ids) == 2 and all(str(i) == first.json()["id"] for i in ids)
        db.execute(text("UPDATE resources SET deleted_at=now() WHERE id=:id"), {"id": resource})
    path = BASE + "/" + first.json()["id"]
    assert client.delete(path, headers=_headers(notify["csrf"], 1)).status_code == 204
    assert not client.get(path).json()["enabled"]


@pytest.mark.parametrize("environment", ["stage", "prod"])
def test_no_production_preview(notify, environment):
    from app.core.failures import AppError
    from app.domains.identity.repository import load_principal
    from app.domains.notification.escalation import preview as calculate

    engine = notify["engine"]
    event = create(notify, "P1")
    with engine.connect() as db:
        caller = load_principal(db, notify["u1"]["id"])
    with pytest.raises(AppError) as error:
        calculate(engine, caller, uuid4(), event, environment)
    assert error.value.status_code == 403
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM notification_stages")) == 0
