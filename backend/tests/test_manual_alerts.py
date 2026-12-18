"""DD-T07, E2E-06 阶段测试。"""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from tests.test_alert_disposal import _if_match
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_alertmanager_webhook import _headers, _login


@pytest.fixture
def manual(disposal_env):
    env = disposal_env
    with env["engine"].begin() as db:
        db.execute(
            text("""INSERT INTO role_permissions(role_id,permission_id)
            SELECT :role,id FROM permissions WHERE code
            IN ('alert.manual','alert.recover','topology.read')"""),
            {"role": env["duty_role_id"]},
        )
        for side in ("a", "b"):
            node = str(uuid4())
            env["node_" + side] = node
            db.execute(
                text("INSERT INTO topology_nodes(id,scope_id,name) VALUES (:n,:s,'Gateway')"),
                {"n": node, "s": env["scope_" + side]},
            )
    return env


PATH = "/api/v1/alerts/manual"


def test_manual_lifecycle(manual):
    client = manual["client"]
    csrf = _login(client, "duty.a1")["csrf_token"]
    headers = {**_headers(csrf), "Idempotency-Key": "ticket-1"}
    body = {
        "title": "gateway",
        "severity": "P1",
        "description": "测" * 4096,
        "resource_id": manual["res_a"]["id"],
        "node_ids": [manual["node_a"]],
    }

    invalid = client.post(PATH, headers=headers, json={**body, "description": "测" * 4097})
    assert invalid.status_code == 422

    def create(_):
        return client.post(PATH, headers=headers, json=body)

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(create, range(2))
    assert first.status_code == second.status_code == 201, first.text
    event = first.json()
    assert event == second.json()
    assert event["description"] == body["description"]
    assert event["source_type"] == "MANUAL" and not event["source_still_firing"]
    assert event["node_ids"] == body["node_ids"]
    for active in ("true", "false"):
        page = client.get("/api/v1/alerts", params={"source_still_firing": active})
        assert page.json()["total"] == 0
    assert client.post(PATH, headers=headers, json={**body, "title": "other"}).status_code == 409
    path = "/api/v1/alerts/" + event["id"]
    with manual["engine"].connect() as db:
        for table, count in (
            ("alert_events", 1),
            ("raw_alerts", 0),
            ("alert_event_members", 0),
            ("alert_notification_intents", 1),
            ("alert_timelines", 1),
        ):
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == count
        assert (
            db.scalar(
                text("SELECT active_source_evidence FROM resource_health WHERE resource_id=:id"),
                {"id": body["resource_id"]},
            )[0]["event_id"]
            == event["id"]
        )
    assert client.post(path + "/recover", headers=_if_match(csrf, 2)).status_code == 409
    recovered = client.post(path + "/recover", headers=_if_match(csrf, 1))
    assert recovered.json()["lifecycle_status"] == "RECOVERED", recovered.text
    assert (
        client.post(
            path + "/close", headers=_if_match(csrf, 2), json={"reason": "RESOLVED_CONFIRMED"}
        ).status_code
        == 200
    )
    assert create(1).json()["id"] == event["id"]
    with manual["engine"].connect() as db:
        assert not db.scalar(
            text("SELECT active_source_evidence FROM resource_health WHERE resource_id=:id"),
            {"id": body["resource_id"]},
        )
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE alert_events SET resource_id=:r"), {"r": manual["res_b"]["id"]})


def test_manual_access_and_node_only(manual):
    client = manual["client"]
    csrf = _login(client, "duty.a1")["csrf_token"]
    body = {"title": "gateway", "severity": "P2"}
    options = client.get(PATH + "/targets").json()
    assert {x["id"] for x in options} == {manual["node_a"], manual["res_a"]["id"]}
    for data in (
        {},
        {"node_ids": [str(uuid4())]},
        {"node_ids": [manual["node_b"]], "resource_id": manual["res_a"]["id"]},
        {"resource_id": manual["res_b"]["id"]},
    ):
        assert (
            client.post(
                PATH,
                json={**body, **data},
                headers={**_headers(csrf), "Idempotency-Key": "invalid"},
            ).status_code
            == 422
        )
    for data in ({"node_ids": [manual["node_a"]]}, {"resource_id": manual["res_a"]["id"]}):
        assert (
            client.post(
                PATH,
                json={**body, **data},
                headers={**_headers(csrf), "Idempotency-Key": str(uuid4())},
            ).status_code
            == 201
        )
    client.post("/api/v1/auth/logout", headers=_headers(csrf))
    reader = _login(client, "reader.a1")["csrf_token"]
    assert client.get(PATH + "/targets").status_code == 403
    assert (
        client.post(
            PATH,
            json={**body, "node_ids": [manual["node_a"]]},
            headers={**_headers(reader), "Idempotency-Key": "deny"},
        ).status_code
        == 403
    )


def test_manual_close_mask_and_projection(manual):
    from app.domains.resource.repository import commit_projection, schedule

    client = manual["client"]
    csrf = _login(client, "duty.a1")["csrf_token"]
    body = {"title": "Gateway", "severity": "P2", "node_ids": [manual["node_a"]]}
    created = client.post(PATH, json=body, headers={**_headers(csrf), "Idempotency-Key": "node"})
    path = "/api/v1/alerts/" + created.json()["id"]
    with manual["engine"].connect() as db:
        assert not db.scalar(
            text("SELECT count(*) FROM resource_health WHERE active_source_evidence!='[]'::jsonb")
        )
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE alert_event_nodes SET node_id=:n"), {"n": manual["node_b"]})
    assert client.post(path + "/recover", headers=_headers(csrf)).status_code == 428
    assert (
        client.post(
            path + "/close", headers=_if_match(csrf, 1), json={"reason": "OTHER"}
        ).status_code
        == 422
    )
    rid = manual["res_a"]["id"]
    body["resource_id"] = rid
    created = client.post(PATH, json=body, headers={**_headers(csrf), "Idempotency-Key": "both"})
    path = "/api/v1/alerts/" + created.json()["id"]
    with manual["engine"].begin() as db:
        token = schedule(db, rid)["token"]
    close = client.post(
        path + "/close",
        headers=_if_match(csrf, 1),
        json={"reason": "OTHER", "description": "resolved offline"},
    )
    assert close.status_code == 200 and not close.json()["source_residual"]
    with manual["engine"].begin() as db:
        assert not commit_projection(
            db,
            resource_id=rid,
            token=token,
            status="CRITICAL",
            freshness="MISSING",
            reason={},
            metrics={},
            last_good_metrics={},
            metrics_observed_at=None,
            refresh_error_code=None,
        )
    client.post("/api/v1/auth/logout", headers=_headers(csrf))
    _login(client, "reader.a1")
    detail = client.get(path).json()
    assert not detail["node_ids"] and not detail["node_names"] and not detail["resource_id"]
    assert client.get("/api/v1/alerts", params={"resource_id": rid}).json()["total"] == 0


def test_db_error_rolls_back_and_retries(manual):
    from fastapi.testclient import TestClient

    with TestClient(manual["app"], raise_server_exceptions=False) as client:
        csrf = _login(client, "duty.a1")["csrf_token"]
        body = {"title": "Gateway", "severity": "P1", "node_ids": [manual["node_a"]]}
        headers = {**_headers(csrf), "Idempotency-Key": "rollback"}
        with manual["engine"].begin() as db:
            db.execute(
                text("ALTER TABLE alert_notification_intents ADD CONSTRAINT fault CHECK(false)")
            )
        try:
            assert client.post(PATH, json=body, headers=headers).status_code == 500
            with manual["engine"].connect() as db:
                for table in ("alert_events", "alert_event_nodes", "alert_timelines"):
                    assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
        finally:
            with manual["engine"].begin() as db:
                db.execute(text("ALTER TABLE alert_notification_intents DROP CONSTRAINT fault"))
        assert client.post(PATH, json=body, headers=headers).status_code == 201


def test_auto_recovery_denied(manual):
    from tests.test_alert_disposal import START, _alert, _batch, _post_webhook, process_available

    am = manual["am_a"]
    client = manual["client"]
    alert = _alert(
        fingerprint="auto",
        alertname="Down",
        severity="P2",
        starts_at=START,
        extra_labels={
            "platform_resource_id": manual["res_a"]["id"],
            "platform_source_id": "lab.prom",
        },
    )
    assert _post_webhook(client, am["id"], am["token_once"], _batch([alert])).status_code == 202
    assert process_available(manual["engine"], limit=10) == 1
    csrf = _login(client, "duty.a1")["csrf_token"]
    event = client.get("/api/v1/alerts").json()["items"][0]
    path = "/api/v1/alerts/" + event["id"]
    assert (
        client.post(path + "/recover", headers=_if_match(csrf, event["version"])).status_code == 409
    )
    assert client.get(path).json()["source_still_firing"]
