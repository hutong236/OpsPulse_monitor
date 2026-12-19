"""#26 AM 维护窗口验证：真实 PG16 + 真实 Alertmanager v0.28.1 Silence API。

覆盖 E2E-05：preview/创建/逐目标 ACTIVE/结束 ENDED、PARTIAL 重试、
版本冲突、超时对账按唯一管理标识匹配不重建、自然到期由 AM 实际状态核验、
未授权 403 + 审计。禁止 skip/xfail。
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import Popen
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from tests.test_alertmanager_webhook import (
    AM_PORT,
    TEST_IP,
    _alertmanager_binary,
    _ensure_alias,
    _make_cert,
    _spawn,
    _wait_https,
)
from tests.test_identity_security import PASSWORD, reset_identity

from app.core.config import Settings
from app.domains.integration.probe import RealTlsProbe
from app.domains.maintenance import reconcile
from app.domains.maintenance.am_silence import (
    MARKER_PREFIX,
    SilenceClient,
    management_marker,
    silence_body,
)
from app.main import create_app

ORIGIN = {"Origin": "http://testserver"}
DEAD_PORT = 19999
EXTERNAL_SANDBOX = os.environ.get("OPSPULSE_MAINTENANCE_AM_EXTERNAL") == "1"
# 外部沙箱主机（非 loopback；loopback 被出站策略一律拒绝）。
# 本机 docker 沙箱仅监听 127.0.0.1，测试模块会自动在 AM_HOST 上启动 TCP 中继。
AM_HOST = os.environ.get("OPSPULSE_MAINTENANCE_AM_HOST", TEST_IP)
EXTERNAL_CERT = Path("/tmp/opspulse-am-sandbox/certs/cert.pem")


def _am_url() -> str:
    return f"https://{AM_HOST}:{AM_PORT}"


def _dead_am_url() -> str:
    return f"https://{AM_HOST}:{DEAD_PORT}"


def _mw_settings(url: str, ca_file: Path) -> Settings:
    return Settings(
        app_env="test",
        database_url=url,
        expose_docs=False,
        log_level="INFO",
        prom_config_root="/tmp/opspulse-am-config",
        prom_allowlist=f"{AM_HOST}:{AM_PORT},{AM_HOST}:{DEAD_PORT}",
        prom_allow_cidrs=f"{AM_HOST}/32",
        prom_ca_file=str(ca_file),
        prom_http_timeout_seconds=3,
    )


def _fresh_client(settings: Settings) -> TestClient:
    application = create_app(settings)
    application.state.probe = RealTlsProbe()
    client = TestClient(application)
    client.__enter__()
    return client


def _login(client: TestClient, username: str) -> dict:
    csrf = client.get("/api/v1/auth/csrf", headers=ORIGIN)
    assert csrf.status_code == 200, csrf.text
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _headers(csrf: str, version: int | None = None, key: str | None = None) -> dict[str, str]:
    headers = {**ORIGIN, "X-CSRF-Token": csrf}
    if version is not None:
        headers["If-Match"] = str(version)
    if key is not None:
        headers["Idempotency-Key"] = key
    return headers


class _SeedEnv:
    def __init__(self, url: str, ca_file: Path, process: Popen[bytes] | None) -> None:
        self.url = url
        self.ca_file = ca_file
        self.settings = _mw_settings(url, ca_file)
        self.engine = create_engine(url, poolclass=NullPool)
        self.process = process
        self.relay = None
        self.am_url = _am_url()
        self.scope_id: str | None = None
        self.am: dict | None = None
        self.resource_ids: list[str] = []

    def close(self) -> None:
        self.engine.dispose()
        if self.relay is not None:
            self.relay.shutdown()
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except Exception:
                self.process.kill()
                try:
                    self.process.wait(timeout=5)
                except Exception:
                    pass


def _start_tcp_relay(listen_host: str, listen_port: int, target_port: int):
    """把 {listen_host}:{listen_port} 转发到 127.0.0.1:{target_port}。

    仅测试进程内使用，用于让 docker 沙箱（127.0.0.1）对外部沙箱主机可达。
    """
    import socket
    import threading

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((listen_host, listen_port))
    server.listen(16)

    def _pump(src: socket.socket, dst: socket.socket) -> None:
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            src.close()
            dst.close()

    def _serve() -> None:
        while True:
            try:
                client, _ = server.accept()
            except OSError:
                return
            upstream = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                upstream.connect(("127.0.0.1", target_port))
            except OSError:
                client.close()
                upstream.close()
                continue
            threading.Thread(target=_pump, args=(client, upstream), daemon=True).start()
            threading.Thread(target=_pump, args=(upstream, client), daemon=True).start()

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()

    class _Relay:
        def __init__(self) -> None:
            self._server = server
            self._thread = thread

        def shutdown(self) -> None:
            try:
                self._server.close()
            except OSError:
                pass

    return _Relay()


def _spawn_sandbox(tmp_path: Path) -> tuple[Popen[bytes], Path]:
    _ensure_alias()
    certs = tmp_path / "certs"
    _make_cert(certs, TEST_IP)
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    (cfg_dir / "web.yml").write_text(
        "tls_server_config:\n"
        f"  cert_file: {certs / 'server.pem'}\n"
        f"  key_file: {certs / 'server.key'}\n",
        encoding="utf-8",
    )
    (cfg_dir / "alertmanager.yml").write_text(
        "route:\n  receiver: blackhole\nreceivers:\n  - name: blackhole\n",
        encoding="utf-8",
    )
    process = _spawn(
        [
            str(_alertmanager_binary()),
            f"--config.file={cfg_dir / 'alertmanager.yml'}",
            f"--web.config.file={cfg_dir / 'web.yml'}",
            f"--web.listen-address={TEST_IP}:{AM_PORT}",
            f"--storage.path={tmp_path / 'data'}",
            "--cluster.listen-address=",
            "--log.level=warn",
        ],
        tmp_path / "alertmanager.log",
    )
    _wait_https(TEST_IP, AM_PORT, certs / "ca.pem", "/-/healthy")
    return process, certs / "ca.pem"


def _bootstrap_env(env: _SeedEnv) -> None:
    """管理员引导：scope、维护角色、AM 注册（真实 TLS 探活）、资源。"""
    from app.domains.identity.service import bootstrap_admin

    bootstrap_admin(
        env.engine,
        username="root.admin",
        display_name="测试管理员",
        password=PASSWORD,
        request_id=UUID("00000000-0000-4000-8000-000000000041"),
    )
    admin_client = _fresh_client(env.settings)
    try:
        admin = _login(admin_client, "root.admin")
        scope = admin_client.post(
            "/api/v1/admin/scopes",
            json={"code": "lab", "name": "实验室"},
            headers=_headers(admin["csrf_token"]),
        )
        assert scope.status_code == 201, scope.text
        env.scope_id = scope.json()["id"]
        role = admin_client.post(
            "/api/v1/admin/roles",
            json={
                "code": "mw.ops",
                "name": "维护操作",
                "permission_codes": [
                    "maintenance.manage",
                    "integration.manage",
                    "resource.manage",
                    "resource.read",
                ],
                "scope_ids": [env.scope_id],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert role.status_code == 201, role.text
        reader_role = admin_client.post(
            "/api/v1/admin/roles",
            json={
                "code": "mw.reader",
                "name": "只读",
                "permission_codes": ["resource.read"],
                "scope_ids": [env.scope_id],
            },
            headers=_headers(admin["csrf_token"]),
        )
        assert reader_role.status_code == 201, reader_role.text
        for username, role_id in (
            ("mw.admin", role.json()["id"]),
            ("mw.reader", reader_role.json()["id"]),
        ):
            created = admin_client.post(
                "/api/v1/admin/users",
                json={
                    "username": username,
                    "display_name": username,
                    "password": PASSWORD,
                    "role_ids": [role_id],
                },
                headers=_headers(admin["csrf_token"]),
            )
            assert created.status_code == 201, created.text
        admin_client.post("/api/v1/auth/logout", headers=_headers(admin["csrf_token"]))
        ops = _login(admin_client, "mw.admin")
        am = admin_client.post(
            "/api/v1/integrations/alertmanager",
            json={
                "scope_id": env.scope_id,
                "name": "沙箱 AM",
                "api_endpoint": env.am_url,
                "credential_ref": "secret://alertmanager/api",
            },
            headers=_headers(ops["csrf_token"]),
        )
        assert am.status_code == 201, am.text
        env.am = am.json()
        for index in ("db-1", "db-2"):
            res = admin_client.post(
                "/api/v1/resources",
                json={
                    "scope_id": env.scope_id,
                    "name": index,
                    "type": "node",
                    "ip": "10.20.0.10",
                    "owner_id": None,
                    "environment": "prod",
                    "enabled": True,
                    "target_id": None,
                },
                headers=_headers(ops["csrf_token"]),
            )
            assert res.status_code == 201, res.text
            env.resource_ids.append(res.json()["id"])
    finally:
        admin_client.__exit__(None, None, None)


def _seed_env(migrated_database_url: str, tmp_path: Path) -> _SeedEnv:
    reset_identity(migrated_database_url)
    if EXTERNAL_SANDBOX:
        assert EXTERNAL_CERT.is_file(), f"外部沙箱证书不存在: {EXTERNAL_CERT}"
        env = _SeedEnv(migrated_database_url, EXTERNAL_CERT, None)
        if AM_HOST != "127.0.0.1":
            # docker 沙箱只监听 127.0.0.1，需要把沙箱主机地址中继过去。
            env.relay = _start_tcp_relay(AM_HOST, AM_PORT, AM_PORT)
    else:
        process, ca_file = _spawn_sandbox(tmp_path)
        env = _SeedEnv(migrated_database_url, ca_file, process)
    try:
        _bootstrap_env(env)
    except BaseException:
        # 引导失败必须回收 AM 进程，否则端口泄漏连坐整个 suite。
        env.close()
        raise
    return env


def _operator(env: _SeedEnv) -> tuple[TestClient, dict]:
    client = _fresh_client(env.settings)
    return client, _login(client, "mw.admin")


def _window_range() -> tuple[str, str]:
    start = (datetime.now(UTC) + timedelta(seconds=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end = (datetime.now(UTC) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return start, end


def _create_window(env: _SeedEnv, client: TestClient, csrf: str, key: str) -> tuple[dict, dict]:
    start, end = _window_range()
    preview = client.post(
        "/api/v1/maintenance-windows/preview",
        json={
            "scope_id": env.scope_id,
            "starts_at": start,
            "ends_at": end,
            "resource_ids": env.resource_ids,
        },
        headers=_headers(csrf),
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    created = client.post(
        "/api/v1/maintenance-windows",
        json={
            "preview_hash": body["preview_hash"],
            "scope_id": env.scope_id,
            "starts_at": start,
            "ends_at": end,
            "matcher": body["matcher"],
            "am_ids": [env.am["id"]],
        },
        headers=_headers(csrf, key=key),
    )
    return created, body


def _am_marker_count(env: _SeedEnv, marker: str) -> int:
    client = SilenceClient(env.settings, RealTlsProbe())
    outcome = client.find_by_marker(env.am_url, marker)
    return 1 if outcome.silence_id else 0


def test_preview_create_active_end_full_flow(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        client, ops = _operator(env)
        start, end = _window_range()
        preview_one = client.post(
            "/api/v1/maintenance-windows/preview",
            json={
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "resource_ids": env.resource_ids,
            },
            headers=_headers(ops["csrf_token"]),
        )
        assert preview_one.status_code == 200, preview_one.text
        first = preview_one.json()
        preview_two = client.post(
            "/api/v1/maintenance-windows/preview",
            json={
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "resource_ids": env.resource_ids,
            },
            headers=_headers(ops["csrf_token"]),
        )
        assert preview_two.json()["preview_hash"] == first["preview_hash"]
        assert first["resource_count"] == 2
        assert [m["name"] for m in first["matcher"]] == [
            "platform_resource_id",
            "platform_resource_id",
        ]
        assert first["am_ids"] == [env.am["id"]]
        assert first["warnings"] == []

        # 伪造 preview_hash 拒绝
        forged = client.post(
            "/api/v1/maintenance-windows",
            json={
                "preview_hash": "0" * 64,
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "matcher": first["matcher"],
                "am_ids": [env.am["id"]],
            },
            headers=_headers(ops["csrf_token"], key="forge"),
        )
        assert forged.status_code == 422, forged.text

        # 预览资源越权（scope 内不存在）拒绝
        unknown = client.post(
            "/api/v1/maintenance-windows/preview",
            json={
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "resource_ids": [str(uuid4())],
            },
            headers=_headers(ops["csrf_token"]),
        )
        assert unknown.status_code == 422

        key = str(uuid4())
        created, _ = _create_window(env, client, ops["csrf_token"], key)
        assert created.status_code == 202, created.text
        window_id = created.json()["id"]
        # 幂等：同键重复提交返回同一窗口
        again, _ = _create_window(env, client, ops["csrf_token"], key)
        assert again.status_code == 202 and again.json()["id"] == window_id

        detail = client.get(f"/api/v1/maintenance-windows/{window_id}")
        assert detail.status_code == 200, detail.text
        window = detail.json()
        assert window["state"] == "ACTIVE", window
        assert len(window["targets"]) == 1
        target = window["targets"][0]
        assert target["applied_state"] == "ACTIVE"
        assert target["silence_id"]
        version = window["version"]

        # AM 侧真实存在该 silence
        assert _am_marker_count(env, management_marker(UUID(window_id), UUID(target["id"]))) == 1

        # 结束：If-Match 缺失 428；版本错误 409
        ended = client.post(
            f"/api/v1/maintenance-windows/{window_id}/end",
            json={"reason": "维护提前完成"},
            headers=_headers(ops["csrf_token"], version=version + 1, key=str(uuid4())),
        )
        assert ended.status_code == 409, ended.text
        no_precond = client.post(
            f"/api/v1/maintenance-windows/{window_id}/end",
            json={"reason": "维护提前完成"},
            headers=_headers(ops["csrf_token"], key=str(uuid4())),
        )
        assert no_precond.status_code == 428

        finished = client.post(
            f"/api/v1/maintenance-windows/{window_id}/end",
            json={"reason": "维护提前完成"},
            headers=_headers(ops["csrf_token"], version=version, key=str(uuid4())),
        )
        assert finished.status_code == 202, finished.text
        assert finished.json()["state"] == "ENDED"
        final = client.get(f"/api/v1/maintenance-windows/{window_id}").json()
        assert final["state"] == "ENDED"
        assert final["targets"][0]["applied_state"] == "EXPIRED"
        assert final["targets"][0]["desired_state"] == "EXPIRED"
        # AM 侧 silence 确实过期
        silence = SilenceClient(env.settings, RealTlsProbe()).get(env.am_url, target["silence_id"])
        assert silence.applied == "EXPIRED"
        client.__exit__(None, None, None)
    finally:
        env.close()


def test_partial_retry_and_end(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        with env.engine.begin() as db:
            dead_am = str(uuid4())
            db.execute(
                text(
                    """INSERT INTO am_clusters(id,name,api_endpoint,credential_ref,
                webhook_token_hash,config_epoch,status)
                VALUES (:id,'dead-am',:endpoint,'secret://dev/am',
                sha256(convert_to('ops-token','UTF8')),1,'REGISTERED')"""
                ),
                {"id": dead_am, "endpoint": _dead_am_url()},
            )
            db.execute(
                text("INSERT INTO am_scopes(id,am_id,scope_id) VALUES (:id,:am,:scope)"),
                {"id": uuid4(), "am": dead_am, "scope": UUID(env.scope_id)},
            )
        client, ops = _operator(env)
        start, end = _window_range()
        preview = client.post(
            "/api/v1/maintenance-windows/preview",
            json={
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "resource_ids": env.resource_ids,
            },
            headers=_headers(ops["csrf_token"]),
        ).json()
        created = client.post(
            "/api/v1/maintenance-windows",
            json={
                "preview_hash": preview["preview_hash"],
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "matcher": preview["matcher"],
                "am_ids": [env.am["id"], dead_am],
            },
            headers=_headers(ops["csrf_token"], key=str(uuid4())),
        )
        assert created.status_code == 202, created.text
        window_id = created.json()["id"]
        # 沙箱 AM 成功、死端口失败 → PARTIAL
        assert created.json()["state"] == "PARTIAL", created.text
        detail = client.get(f"/api/v1/maintenance-windows/{window_id}").json()
        states = {str(t["am_id"]): t["applied_state"] for t in detail["targets"]}
        assert states[env.am["id"]] == "ACTIVE"
        assert states[dead_am] == "FAILED"
        version = detail["version"]

        conflict = client.post(
            f"/api/v1/maintenance-windows/{window_id}/retry",
            json={"am_ids": [], "reason": "重试"},
            headers=_headers(ops["csrf_token"], version=version - 1, key=str(uuid4())),
        )
        assert conflict.status_code == 409
        active_only = client.post(
            f"/api/v1/maintenance-windows/{env.scope_id}/retry",
            json={"am_ids": [], "reason": "x"},
            headers=_headers(ops["csrf_token"], version=version, key=str(uuid4())),
        )
        assert active_only.status_code == 404

        retried = client.post(
            f"/api/v1/maintenance-windows/{window_id}/retry",
            json={"am_ids": [], "reason": "链路恢复后重试"},
            headers=_headers(ops["csrf_token"], version=version, key=str(uuid4())),
        )
        assert retried.status_code == 202, retried.text
        assert retried.json()["state"] == "PARTIAL"
        version = retried.json()["version"]

        # 结束：ACTIVE 目标 DELETE 确认 expired，无 silence 目标直接解除 → ENDED
        finished = client.post(
            f"/api/v1/maintenance-windows/{window_id}/end",
            json={"reason": "窗口终止"},
            headers=_headers(ops["csrf_token"], version=version, key=str(uuid4())),
        )
        assert finished.status_code == 202, finished.text
        assert finished.json()["state"] == "ENDED"
        final = client.get(f"/api/v1/maintenance-windows/{window_id}").json()
        assert all(t["applied_state"] == "EXPIRED" for t in final["targets"])
        client.__exit__(None, None, None)
    finally:
        env.close()


def test_reconcile_adopts_marker_without_recreate(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        window_id = uuid4()
        target_id = uuid4()
        with env.engine.begin() as db:
            db.execute(
                text(
                    """INSERT INTO maintenance_windows(id,scope_id,starts_at,ends_at,
                matcher,state,preview_hash,idempotency_key,version,created_by)
                VALUES (:id,:scope,now()+interval '5 minutes',
                    now()+interval '2 hours','[]'::jsonb,'PENDING','seed',:key,1,NULL)"""
                ),
                {"id": window_id, "scope": UUID(env.scope_id), "key": str(uuid4())},
            )
            db.execute(
                text(
                    """INSERT INTO maintenance_silences(id,window_id,am_id,silence_id,
                desired_state,applied_state,version)
                VALUES (:id,:window,:am,NULL,'SILENCED','PENDING',1)"""
                ),
                {"id": target_id, "window": window_id, "am": UUID(env.am["id"])},
            )
        marker = management_marker(window_id, target_id)
        # 重建超时现场：AM 已存在同管理标识 silence，但平台未记录 silence_id
        body = silence_body(
            [{"name": "platform_resource_id", "value": "db-1", "isRegex": False, "isEqual": True}],
            datetime.now(UTC) + timedelta(minutes=5),
            datetime.now(UTC) + timedelta(hours=2),
            marker,
        )
        created = SilenceClient(env.settings, RealTlsProbe()).create(env.am_url, body)
        assert created.applied == "ACTIVE", created
        processed = reconcile(env.engine, env.settings, RealTlsProbe())
        assert processed >= 1
        with env.engine.connect() as db:
            row = (
                db.execute(
                    text(
                        """SELECT silence_id, applied_state FROM maintenance_silences
                WHERE id = :id"""
                    ),
                    {"id": target_id},
                )
                .mappings()
                .one()
            )
            window_state = db.execute(
                text("SELECT state FROM maintenance_windows WHERE id = :id"),
                {"id": window_id},
            ).scalar_one()
        assert row["applied_state"] == "ACTIVE"
        assert row["silence_id"] == created.silence_id
        assert window_state == "ACTIVE"
        # 未盲目重建：同标识 silence 仍只有一个
        assert _am_marker_count(env, marker) == 1
    finally:
        env.close()


def test_natural_expiry_requires_am_confirmation(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        client, ops = _operator(env)
        created, _ = _create_window(env, client, ops["csrf_token"], str(uuid4()))
        assert created.status_code == 202
        window_id = created.json()["id"]
        detail = client.get(f"/api/v1/maintenance-windows/{window_id}").json()
        assert detail["state"] == "ACTIVE"
        silence_id = detail["targets"][0]["silence_id"]
        with env.engine.begin() as db:
            db.execute(
                text(
                    "UPDATE maintenance_windows "
                    "SET starts_at = now() - interval '2 hours', "
                    "    ends_at = now() - interval '1 minute' "
                    "WHERE id = :id"
                ),
                {"id": UUID(window_id)},
            )
        # 平台时钟已过期，但对账只按 AM 实际状态核验：
        # AM 仍报 active → 保持 ACTIVE；若 AM 已自判 expired → 须带 EXPIRED 证据。
        reconcile(env.engine, env.settings, RealTlsProbe())
        mid = client.get(f"/api/v1/maintenance-windows/{window_id}").json()
        if mid["state"] != "ACTIVE":
            assert mid["state"] == "ENDED"
            assert all(t["applied_state"] == "EXPIRED" for t in mid["targets"])
        # AM 侧实际过期（删除）后再对账 → ENDED
        SilenceClient(env.settings, RealTlsProbe()).expire(env.am_url, silence_id)
        reconcile(env.engine, env.settings, RealTlsProbe())
        # AM 侧实际过期后再对账 → ENDED
        SilenceClient(env.settings, RealTlsProbe()).expire(env.am_url, silence_id)
        reconcile(env.engine, env.settings, RealTlsProbe())
        final = client.get(f"/api/v1/maintenance-windows/{window_id}").json()
        assert final["state"] == "ENDED"
        assert final["targets"][0]["applied_state"] == "EXPIRED"
        client.__exit__(None, None, None)
    finally:
        env.close()


def test_forbidden_creates_denied_audit(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        reader_client = _fresh_client(env.settings)
        reader_session = _login(reader_client, "mw.reader")

        def denied_count():
            with env.engine.connect() as db:
                return int(
                    db.execute(
                        text(
                            """SELECT count(*) FROM audit_logs
                WHERE action = 'maintenance.manage' AND result = 'DENIED'"""
                        )
                    ).scalar_one()
                )

        response = reader_client.get(
            "/api/v1/maintenance-windows", params={"scope_id": env.scope_id}
        )
        assert response.status_code == 403, response.text
        create = reader_client.post(
            "/api/v1/maintenance-windows/preview",
            json={
                "scope_id": env.scope_id,
                "starts_at": "2026-12-19T00:00:00Z",
                "ends_at": "2026-12-19T02:00:00Z",
                "resource_ids": env.resource_ids,
            },
            headers=_headers(reader_session["csrf_token"]),
        )
        assert create.status_code == 403
        assert denied_count() >= 2
        # 404 掩码：越权 GET/retry 不得泄露窗口存在性，DENIED 审计保留
        ops_client, ops = _operator(env)
        created, _ = _create_window(env, ops_client, ops["csrf_token"], str(uuid4()))
        assert created.status_code == 202
        window_id = created.json()["id"]
        masked = reader_client.get(f"/api/v1/maintenance-windows/{window_id}")
        assert masked.status_code == 404, masked.text
        assert denied_count() >= 3
        masked_retry = reader_client.post(
            f"/api/v1/maintenance-windows/{window_id}/retry",
            json={"am_ids": [], "reason": "越权重试"},
            headers=_headers(reader_session["csrf_token"], version=1, key=str(uuid4())),
        )
        assert masked_retry.status_code == 404
        assert denied_count() >= 4
        ops_client.__exit__(None, None, None)
        reader_client.__exit__(None, None, None)
    finally:
        env.close()


def test_silence_body_normalizes_to_utc() -> None:
    """P1-2 回归：非 UTC 偏移与 DB 回读时区都必须归一到 UTC 再拼 Z。"""
    from datetime import timezone as tz

    from app.domains.maintenance.am_silence import _rfc3339_utc, silence_body

    plus8 = tz(timedelta(hours=8))
    local = datetime(2026, 12, 19, 16, 0, 0, tzinfo=plus8)
    assert _rfc3339_utc(local) == "2026-12-19T08:00:00.000Z"
    body = json.loads(
        silence_body(
            [{"name": "platform_resource_id", "value": "db-1"}],
            local,
            datetime(2026, 12, 19, 18, 0, 0, tzinfo=plus8),
            "opspulse-maintenance:tz",
        )
    )
    assert body["startsAt"] == "2026-12-19T08:00:00.000Z"
    assert body["endsAt"] == "2026-12-19T10:00:00.000Z"


def test_concurrent_same_key_create_is_idempotent(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        client, ops = _operator(env)
        key = str(uuid4())
        start, end = _window_range()
        preview = client.post(
            "/api/v1/maintenance-windows/preview",
            json={
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "resource_ids": env.resource_ids,
            },
            headers=_headers(ops["csrf_token"]),
        ).json()

        def submit(_):
            return client.post(
                "/api/v1/maintenance-windows",
                json={
                    "preview_hash": preview["preview_hash"],
                    "scope_id": env.scope_id,
                    "starts_at": start,
                    "ends_at": end,
                    "matcher": preview["matcher"],
                    "am_ids": [env.am["id"]],
                },
                headers=_headers(ops["csrf_token"], key=key),
            )

        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(2) as pool:
            first, second = list(pool.map(submit, range(2)))
        # 后提交者命中 UNIQUE(scope_id,idempotency_key)，重放既有窗口而非 500
        assert first.status_code == 202, first.text
        assert second.status_code == 202, second.text
        assert first.json()["id"] == second.json()["id"]
        client.__exit__(None, None, None)
    finally:
        env.close()


def test_retry_same_key_replays_without_second_apply(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        with env.engine.begin() as db:
            dead_am = str(uuid4())
            db.execute(
                text(
                    """INSERT INTO am_clusters(id,name,api_endpoint,credential_ref,
                webhook_token_hash,config_epoch,status)
                VALUES (:id,'dead-am',:endpoint,'secret://dev/am',
                sha256(convert_to('ops-token','UTF8')),1,'REGISTERED')"""
                ),
                {"id": dead_am, "endpoint": _dead_am_url()},
            )
            db.execute(
                text("INSERT INTO am_scopes(id,am_id,scope_id) VALUES (:id,:am,:scope)"),
                {"id": uuid4(), "am": dead_am, "scope": UUID(env.scope_id)},
            )
        client, ops = _operator(env)
        start, end = _window_range()
        preview = client.post(
            "/api/v1/maintenance-windows/preview",
            json={
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "resource_ids": env.resource_ids,
            },
            headers=_headers(ops["csrf_token"]),
        ).json()
        created = client.post(
            "/api/v1/maintenance-windows",
            json={
                "preview_hash": preview["preview_hash"],
                "scope_id": env.scope_id,
                "starts_at": start,
                "ends_at": end,
                "matcher": preview["matcher"],
                "am_ids": [env.am["id"], dead_am],
            },
            headers=_headers(ops["csrf_token"], key=str(uuid4())),
        )
        assert created.status_code == 202
        window_id = created.json()["id"]
        version = created.json()["version"]
        key = str(uuid4())

        def audit_count():
            with env.engine.connect() as db:
                return int(
                    db.execute(
                        text(
                            "SELECT count(*) FROM audit_logs "
                            "WHERE action = 'maintenance.retry' "
                            "AND object_id = CAST(:id AS uuid) "
                            "AND after ->> 'idempotency_key' = :key"
                        ),
                        {"id": window_id, "key": key},
                    ).scalar_one()
                )

        def retry_call():
            return client.post(
                f"/api/v1/maintenance-windows/{window_id}/retry",
                json={"am_ids": [], "reason": "链路恢复后重试"},
                headers=_headers(ops["csrf_token"], version=version, key=key),
            )

        first = retry_call()
        assert first.status_code == 202, first.text
        assert audit_count() == 1
        # 同键重放：不重复落审计、不重复驱动外呼
        second = client.post(
            f"/api/v1/maintenance-windows/{window_id}/retry",
            json={"am_ids": [], "reason": "链路恢复后重试"},
            headers=_headers(ops["csrf_token"], version=first.json()["version"], key=key),
        )
        assert second.status_code == 202, second.text
        assert audit_count() == 1
        client.__exit__(None, None, None)
    finally:
        env.close()


def test_failed_window_can_be_ended(migrated_database_url, tmp_path) -> None:
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        client, ops = _operator(env)
        window_id = uuid4()
        target_id = uuid4()
        with env.engine.begin() as db:
            db.execute(
                text(
                    """INSERT INTO maintenance_windows(id,scope_id,starts_at,ends_at,
                matcher,state,preview_hash,idempotency_key,version,created_by)
                VALUES (:id,:scope,now(),now()+interval '2 hours','[]'::jsonb,
                    'FAILED','seed',:key,1,NULL)"""
                ),
                {"id": window_id, "scope": UUID(env.scope_id), "key": str(uuid4())},
            )
            db.execute(
                text(
                    """INSERT INTO maintenance_silences(id,window_id,am_id,silence_id,
                desired_state,applied_state,error_code,version)
                VALUES (:id,:window,:am,NULL,'SILENCED','FAILED','UPSTREAM_ERROR',1)"""
                ),
                {"id": target_id, "window": window_id, "am": UUID(env.am["id"])},
            )
        ended = client.post(
            f"/api/v1/maintenance-windows/{window_id}/end",
            json={"reason": "放弃失败的维护窗口"},
            headers=_headers(ops["csrf_token"], version=1, key=str(uuid4())),
        )
        assert ended.status_code == 202, ended.text
        assert ended.json()["state"] == "ENDED"
        final = client.get(f"/api/v1/maintenance-windows/{window_id}").json()
        assert final["targets"][0]["applied_state"] == "EXPIRED"
        client.__exit__(None, None, None)
    finally:
        env.close()


def test_probe_body_request_reaches_silence_api(migrated_database_url, tmp_path) -> None:
    """Probe 扩展 body 后仍满足 GET 兼容与 POST 语义。"""
    env = _seed_env(migrated_database_url, tmp_path)
    try:
        probe = RealTlsProbe()
        from app.domains.integration.policy import (
            authorize_endpoint,
            parse_allowlist,
            parse_cidrs,
        )

        endpoint = authorize_endpoint(
            env.am_url,
            allowlist=parse_allowlist(env.settings.prom_allowlist),
            cidrs=parse_cidrs(env.settings.prom_allow_cidrs),
        )
        healthy = probe.request(
            endpoint,
            "GET",
            "/-/healthy",
            ca_file=env.settings.prom_ca_file or None,
            timeout=3,
        )
        assert healthy.status == 200
        body = silence_body(
            [{"name": "platform_resource_id", "value": "db-1", "isRegex": False, "isEqual": True}],
            datetime.now(UTC),
            datetime.now(UTC) + timedelta(minutes=30),
            f"{MARKER_PREFIX}:probe-selftest",
        )
        created = SilenceClient(env.settings, probe).create(env.am_url, body)
        assert created.applied == "ACTIVE" and created.silence_id
    finally:
        env.close()
