"""#31 管理端运维可观测验证：真实 PG16，health/死信/运行日志/审计筛选。"""

import json
import uuid
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.test_alert_disposal import disposal_env as disposal_env
from tests.test_alertmanager_webhook import _headers, _settings
from tests.test_identity_security import PASSWORD
from tests.test_manual_alerts import manual as manual
from tests.test_notifications import notify as notify

PROBE = uuid.uuid4()
ADMIN = "root.admin"


def _fresh_client(env):
    from app.main import create_app

    url = env["engine"].url.render_as_string(hide_password=False)
    client = TestClient(create_app(_settings(url)))
    client.__enter__()  # 触发 lifespan，挂载 DB engine
    return client


def _login_as(client, username, password):
    csrf = client.get("/api/v1/auth/csrf", headers={"Origin": "http://testserver"})
    assert csrf.status_code == 200, csrf.text
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _grant(env, role_id, codes):
    with env["engine"].begin() as db:
        db.execute(
            text(
                "INSERT INTO role_permissions(role_id,permission_id) "
                "SELECT :role,id FROM permissions WHERE code = ANY(:codes::text[]) "
                "ON CONFLICT DO NOTHING"
            ),
            {"role": role_id, "codes": codes},
        )


def _seed_dead_letter(env, scope_id):
    raw_id = uuid.uuid4()
    received = "2026-12-19T00:00:00Z"
    with env["engine"].begin() as db:
        db.execute(
            text(
                "INSERT INTO am_clusters(id,name,api_endpoint,credential_ref,"
                "webhook_token_hash,config_epoch,status) VALUES (gen_random_uuid(),"
                "'ops-am','https://10.30.9.11:19093','secret://dev/am',"
                "sha256(convert_to('ops-token','UTF8')),1,'REGISTERED')"
            )
        )
        db.execute(
            text(
                "INSERT INTO webhook_batches(id,am_id,received_at,version,payload,"
                "truncated_count,request_id,alert_count) "
                "SELECT gen_random_uuid(),id,:received,'4','[]'::jsonb,0,"
                "gen_random_uuid(),0 FROM am_clusters LIMIT 1"
            ),
            {"received": received},
        )
        db.execute(
            text(
                """INSERT INTO raw_alerts(id,batch_id,item_index,received_at,
            receipt_scope_id,scope_id,source_key,identity_key,source_status,starts_at,
            starts_at_exact,labels,annotations,severity,bucket,binding_state,attempts,
            available_at,processed_at,error_code,truncation_flags,field_truncations)
            VALUES (:id,(SELECT id FROM webhook_batches ORDER BY received_at DESC LIMIT 1),
            0,:received,:scope,:scope,'ops.am','ops-dl','FIRING',:received,
            '2026-12-19T00:00:00Z','{}'::jsonb,'{}'::jsonb,'P2','DEAD_LETTER','UNBOUND',
            3,:received,now(),'E_MAX_ATTEMPTS','{}'::text[],'{}'::jsonb)"""
            ),
            {"id": raw_id, "received": received, "scope": scope_id},
        )
    return raw_id


def _seed_failed_job(env, scope_id, recipient_id):
    event_id = uuid.uuid4()
    node_id = uuid.uuid4()
    with env["engine"].begin() as db:
        db.execute(
            text(
                "INSERT INTO topology_nodes(id,scope_id,name) "
                "VALUES (:id,:scope,'ops-node') ON CONFLICT DO NOTHING"
            ),
            {"id": node_id, "scope": scope_id},
        )
        # fk_event_anchor 为 DEFERRABLE：同事务先建节点链接，提交时通过校验
        db.execute(text("SET CONSTRAINTS fk_event_anchor DEFERRED"))
        db.execute(
            text(
                """INSERT INTO alert_events(id,scope_id,source_type,title,source_key,
            identity_key,created_severity,current_severity,lifecycle_status,mapping_state,
            anchor_node_id)
            VALUES (:id,:scope,'MANUAL','ops 事件','manual','ops-ev','P1','P1',
            'FIRING','BOUND',:anchor)"""
            ),
            {"id": event_id, "scope": scope_id, "anchor": node_id},
        )
        db.execute(
            text(
                "INSERT INTO alert_event_nodes(scope_id,event_id,node_id) "
                "VALUES (:scope,:event,:node)"
            ),
            {"scope": scope_id, "event": event_id, "node": node_id},
        )
        db.execute(
            text(
                "INSERT INTO contacts(scope_id,user_id) VALUES (:scope,:user) "
                "ON CONFLICT DO NOTHING"
            ),
            {"scope": scope_id, "user": recipient_id},
        )
        db.execute(
            text(
                """INSERT INTO notification_jobs(id,scope_id,event_id,recipient_user_id,
            stage,channel_kind,simulated,status,available_at,provider_key,last_error)
            VALUES (gen_random_uuid(),:scope,:event,:recipient,'INITIAL','INBOX',false,
            'FAILED',now()-make_interval(secs=>300),'ops-provider','E_SEND_FAILED')"""
            ),
            {"scope": scope_id, "event": event_id, "recipient": recipient_id},
        )


def _seed_integration_check(env):
    with env["engine"].begin() as db:
        db.execute(
            text(
                """INSERT INTO prom_clusters(id,logical_source_id,name,query_endpoint,
            credential_ref,adapter_type,config_locator_ref,status,scrape_interval_seconds)
            VALUES (gen_random_uuid(),'ops-prom','ops-prom',
            'https://10.30.9.12:9090','secret://dev/prom','file',
            'secret://dev/locator','REGISTERED',15)"""
            )
        )
        import random

        epoch = random.randint(1000, 999999)
        db.execute(
            text(
                """INSERT INTO integration_checks(id,kind,cluster_id,config_epoch,step,
            checked_at,result,error_code,detail)
            SELECT gen_random_uuid(),'prometheus',id,:epoch,'connectivity',
            now()-interval '1 minute','FAIL','E_PROM_QUERY','{}'::jsonb
            FROM prom_clusters LIMIT 1"""
            ),
            {"epoch": epoch},
        )


def test_admin_ops_health_dead_letters_logs(notify):
    env = notify
    admin_client = _fresh_client(env)
    admin = _login_as(admin_client, ADMIN, PASSWORD)
    scope_id = env["scope_a"]
    recipient_id = env["u1"]["id"]

    # 审计：root.admin 创建 scope 已有 scope.create 审计
    dead_id = _seed_dead_letter(env, scope_id)
    _seed_failed_job(env, scope_id, recipient_id)
    _seed_integration_check(env)

    health = admin_client.get("/api/v1/admin/health")
    assert health.status_code == 200, health.text
    body = health.json()
    assert set(body) >= {
        "as_of",
        "queue_lag_seconds",
        "dead_letters",
        "integrations",
        "notification_failures",
        "drift",
        "worker_heartbeat",
    }
    assert body["dead_letters"] >= 1
    assert body["notification_failures"]["failed"] >= 1

    letters = admin_client.get("/api/v1/admin/dead-letters", params={"scope_id": scope_id})
    assert letters.status_code == 200, letters.text
    letter_body = letters.json()
    assert len(letter_body["items"]) >= 1
    assert letter_body["items"][0]["error_code"] == "E_MAX_ATTEMPTS"
    assert "labels" not in letter_body["items"][0]
    assert "annotations" not in letter_body["items"][0]

    replay = admin_client.post(
        f"/api/v1/admin/dead-letters/{dead_id}/replay",
        json={"reason": "ops 重放验证"},
        headers=_headers(admin["csrf_token"]),
    )
    assert replay.status_code == 202, replay.text
    assert replay.json()["bucket"] == "PENDING"

    logs = admin_client.get("/api/v1/admin/logs", params={"level": "error"})
    assert logs.status_code == 200, logs.text
    log_body = logs.json()
    assert len(log_body["items"]) >= 1
    components = {entry["component"] for entry in log_body["items"]}
    assert components <= {"integration", "notification"}
    for entry in log_body["items"]:
        assert set(entry) <= {"component", "level", "request_id", "message", "occurred_at"}
        assert "password" not in json.dumps(entry).lower()


def test_admin_ops_requires_global_permissions(notify):
    env = notify
    admin_client = _fresh_client(env)
    admin = _login_as(admin_client, ADMIN, PASSWORD)
    scope_id = env["scope_a"]

    # 创建仅 alert.read + audit.read（scope 内）的用户：无 health.read/job.replay
    role = admin_client.post(
        "/api/v1/admin/roles",
        json={
            "code": f"limited-{PROBE}",
            "name": "受限验证",
            "permission_codes": ["alert.read", "audit.read"],
            "scope_ids": [scope_id],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert role.status_code == 201, role.text
    user = admin_client.post(
        "/api/v1/admin/users",
        json={
            "username": f"lim-{PROBE}",
            "display_name": "受限用户",
            "password": "Lim-Only-24x",
            "role_ids": [role.json()["id"]],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert user.status_code == 201, user.text

    limited_client = _fresh_client(env)
    _login_as(limited_client, f"lim-{PROBE}", "Lim-Only-24x")
    assert limited_client.get("/api/v1/admin/health").status_code == 403
    assert limited_client.get("/api/v1/admin/logs").status_code == 403
    assert limited_client.get("/api/v1/admin/dead-letters").status_code == 403

    # audit.read 持有者可查询审计（该 scope 内）
    audit = limited_client.get("/api/v1/admin/audit-logs")
    assert audit.status_code == 200


def test_audit_actor_object_filters(notify):
    env = notify
    admin_client = _fresh_client(env)
    admin = _login_as(admin_client, ADMIN, PASSWORD)
    scope_id = env["scope_a"]
    auditor_role = admin_client.post(
        "/api/v1/admin/roles",
        json={
            "code": f"auditor-{PROBE}",
            "name": "审计查看者",
            "permission_codes": ["audit.read"],
            "scope_ids": [scope_id],
        },
        headers=_headers(admin["csrf_token"]),
    )
    assert auditor_role.status_code == 201, auditor_role.text
    admin_client.post(
        "/api/v1/admin/users",
        json={
            "username": f"auditor-{PROBE}",
            "display_name": "审计查看者",
            "password": "Audit-Only-24x",
            "role_ids": [auditor_role.json()["id"]],
        },
        headers=_headers(admin["csrf_token"]),
    )
    client = _fresh_client(env)
    _login_as(client, f"auditor-{PROBE}", "Audit-Only-24x")

    from app.domains.identity.repository import insert_audit

    with env["engine"].begin() as conn:
        actor_id = conn.scalar(text("SELECT id FROM users WHERE username='root.admin'"))
        insert_audit(
            conn,
            scope_id=UUID(scope_id),
            actor_id=actor_id,
            actor_type="USER",
            action="rule.update",
            object_type="rule",
            object_id=uuid.uuid4(),
            request_id=uuid.uuid4(),
            result="SUCCESS",
            before=None,
            after={},
        )
        insert_audit(
            conn,
            scope_id=None,
            actor_id=actor_id,
            actor_type="USER",
            action="raw.replay",
            object_type="raw_alert",
            object_id=uuid.uuid4(),
            request_id=uuid.uuid4(),
            result="SUCCESS",
            before=None,
            after={},
        )

    hit = client.get(
        "/api/v1/admin/audit-logs",
        params={"actor": ADMIN, "object": "rule"},
    )
    assert hit.status_code == 200, hit.text
    assert hit.json()["total"] == 1
    assert hit.json()["items"][0]["action"] == "rule.update"

    replay_hit = client.get(
        "/api/v1/admin/audit-logs",
        params={"object": "raw_alert", "result": "SUCCESS"},
    )
    assert replay_hit.status_code == 200
    assert replay_hit.json()["total"] == 1

    none = client.get(
        "/api/v1/admin/audit-logs",
        params={"actor": "nobody", "object": "rule"},
    )
    assert none.status_code == 200
    assert none.json()["total"] == 0
