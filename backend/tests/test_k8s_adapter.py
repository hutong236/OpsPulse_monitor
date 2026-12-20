"""DD-07 K8sOperatorAdapter 单元测试：伪造最小 K8s 后端，不依赖真实集群。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.integration.adapter import FileAdapter
from app.domains.integration.adapter_factory import make_adapter
from app.domains.integration.k8s_adapter import (
    FENCE_ANNOTATION,
    SHA_ANNOTATION,
    K8sOperatorAdapter,
)

EMPTY_HASH = hashlib.sha256(b"").hexdigest()
RULES = b"groups:\n- name: opspulse_managed\n  rules: []\n"
RULES_SHA = hashlib.sha256(RULES).hexdigest()


class FakeOperatorBackend:
    """dict 态 ConfigMap/CR 存储加内联 Operator 模拟。

    mode 决定提交 CR 后的 Operator 行为：
    - applied：按 Operator 语义写 ConfigMap（fence 注记递增）并置 APPLIED；
    - mismatch：模拟回读摘要不一致，置 MISMATCH；
    - pending：CR 停留 PENDING，模拟 Operator 停摆（用于轮询超时）。
    """

    def __init__(self, mode: str = "applied") -> None:
        self.mode = mode
        self.configmaps: dict[str, dict[str, Any]] = {}
        self.crs: dict[str, dict[str, Any]] = {}

    def request(
        self, method: str, path: str, json_body: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        if path.startswith("/api/v1/namespaces/opspulse/configmaps"):
            return self._configmap(method, path, json_body)
        if path.startswith("/apis/opspulse.io/v1/namespaces/opspulse/promconfigwrites"):
            return self._promconfigwrite(method, path, json_body)
        raise AssertionError(f"fake backend 收到未知请求: {method} {path}")

    def _configmap(
        self, method: str, path: str, json_body: dict[str, Any] | None
    ) -> tuple[int, Any]:
        name = path.rsplit("/", 1)[1]
        if method == "GET":
            cm = self.configmaps.get(name)
            return (200, cm) if cm is not None else (404, {"reason": "NotFound"})
        assert json_body is not None, "ConfigMap 写入必须携带请求体"
        if method == "POST":
            created = json.loads(json.dumps(json_body))
            self.configmaps[created["metadata"]["name"]] = created
            return (201, created)
        if method == "PUT":
            self.configmaps[json_body["metadata"]["name"]] = json.loads(json.dumps(json_body))
            return (200, json_body)
        raise AssertionError(f"fake backend 不支持 ConfigMap {method}")

    def _promconfigwrite(
        self, method: str, path: str, json_body: dict[str, Any] | None
    ) -> tuple[int, Any]:
        if method == "POST":
            assert json_body is not None, "CR 提交必须携带请求体"
            cr = self._operator_apply(json.loads(json.dumps(json_body)))
            self.crs[cr["metadata"]["name"]] = cr
            return (201, cr)
        name = path.rsplit("/", 1)[1]
        if method == "GET":
            cr = self.crs.get(name)
            if cr is None:
                return (404, {"reason": "NotFound"})
            if cr["status"].get("state") == "PENDING" and self.mode == "applied":
                # 模拟 Operator 轮询到 PENDING CR 后重新 reconcile。
                cr = self._operator_apply(cr)
                self.crs[name] = cr
            return (200, cr)
        raise AssertionError(f"fake backend 不支持 PromConfigWrite {method}")

    def _operator_apply(self, cr: dict[str, Any]) -> dict[str, Any]:
        spec = cr["spec"]
        content = str(spec["content"]).encode("utf-8")
        sha = str(spec["sha256"])
        if hashlib.sha256(content).hexdigest() != sha:
            cr["status"] = {"state": "MISMATCH", "message": "spec hash mismatch"}
            return cr
        if self.mode == "pending":
            cr["status"] = {"state": "PENDING"}
            return cr
        if self.mode == "mismatch":
            cr["status"] = {"state": "MISMATCH", "message": "readback hash mismatch"}
            return cr
        cm_name = f"opspulse-config-{spec['clusterId']}"
        current = self.configmaps.get(cm_name)
        annotations = dict(((current or {}).get("metadata", {}) or {}).get("annotations", {}) or {})
        fence_raw = str(annotations.get(FENCE_ANNOTATION, "0"))
        annotations[FENCE_ANNOTATION] = str(int(fence_raw) + 1)
        annotations[SHA_ANNOTATION] = sha
        data = dict((current or {}).get("data", {}) or {})
        data["rules"] = str(spec["content"])
        self.configmaps[cm_name] = {
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "metadata": {
                "name": cm_name,
                "namespace": "opspulse",
                "annotations": annotations,
                "resourceVersion": "99",
            },
            "data": data,
        }
        cr["status"] = {
            "state": "APPLIED",
            "appliedSha256": sha,
            "resourceVersion": "99",
            "message": "",
        }
        return cr


class FakeTransportAdapter(K8sOperatorAdapter):
    """把 _request 指到伪造后端的适配器，其余行为与生产实现完全一致。"""

    def __init__(
        self,
        backend: FakeOperatorBackend,
        *,
        apply_timeout: float = 2.0,
        poll_interval: float = 0.01,
    ) -> None:
        super().__init__(
            api_server="https://k8s.example.invalid",
            token="synthetic-token-not-for-logs",
            namespace="opspulse",
            apply_timeout=apply_timeout,
            poll_interval=poll_interval,
        )
        self.backend = backend

    def _request(
        self, method: str, path: str, json_body: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        return self.backend.request(method, path, json_body)


def _seed_configmap(backend: FakeOperatorBackend, cluster: UUID, **extra: Any) -> None:
    name = f"opspulse-config-{cluster}"
    backend.configmaps[name] = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": name, "namespace": "opspulse", "annotations": {}},
        "data": {},
        **extra,
    }


def test_reads_default_to_empty_when_configmap_missing() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    assert adapter.read_rules_bytes(cluster) == b""
    assert adapter.read_live(cluster) == b""
    assert adapter.read_active(cluster) is None
    assert adapter.read_rules_fence(cluster) == 0
    assert adapter.rules_hash(cluster) == EMPTY_HASH
    assert backend.configmaps == {}


def test_rules_hash_follows_configmap_content() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    _seed_configmap(backend, cluster, data={"rules": RULES.decode("utf-8")})
    assert adapter.rules_hash(cluster) == RULES_SHA
    assert (
        adapter.rules_hash(cluster) == hashlib.sha256(adapter.read_rules_bytes(cluster)).hexdigest()
    )


def test_cas_rules_rejects_stale_fence_without_touching_cr() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    _seed_configmap(
        backend, cluster, metadata={"name": "cm", "annotations": {FENCE_ANNOTATION: "2"}}
    )
    with pytest.raises(AppError) as rejected:
        adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH)
    assert rejected.value.code == "FENCE_REJECTED"
    assert rejected.value.details == {"fence": 2, "expected_fence": 0}
    assert backend.crs == {}


def test_cas_rules_rejects_hash_mismatch() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    _seed_configmap(
        backend,
        cluster,
        metadata={"name": "cm", "annotations": {FENCE_ANNOTATION: "0", SHA_ANNOTATION: RULES_SHA}},
        data={"rules": RULES.decode("utf-8")},
    )
    with pytest.raises(AppError) as rejected:
        adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH)
    assert rejected.value.code == "CAS_REJECTED"
    assert rejected.value.details == {"hash": RULES_SHA, "expected_hash": EMPTY_HASH}
    assert backend.crs == {}


def test_corrupt_fence_annotation_is_unknown_blocked() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    _seed_configmap(
        backend, cluster, metadata={"name": "cm", "annotations": {FENCE_ANNOTATION: "drift"}}
    )
    with pytest.raises(AppError) as blocked:
        adapter.read_rules_fence(cluster)
    assert blocked.value.code == "UNKNOWN_BLOCKED"
    assert blocked.value.details == {"reason": "rules_fence"}


def test_cas_rules_applied_increments_fence_and_writes_configmap() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    new_fence = adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH)
    assert new_fence == 1
    cm = backend.configmaps[f"opspulse-config-{cluster}"]
    assert cm["data"]["rules"] == RULES.decode("utf-8")
    assert cm["metadata"]["annotations"][FENCE_ANNOTATION] == "1"
    assert cm["metadata"]["annotations"][SHA_ANNOTATION] == RULES_SHA
    # 同一内容在新 fence 上再次发布：新 CR，fence 继续递增。
    again = adapter.cas_rules(cluster, RULES, new_fence, RULES_SHA)
    assert again == 2
    cr_names = sorted(backend.crs)
    assert len(cr_names) == 2
    assert cr_names[0] != cr_names[1]


def test_cas_rules_mismatch_blocks_as_unknown() -> None:
    backend = FakeOperatorBackend("mismatch")
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    with pytest.raises(AppError) as blocked:
        adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH)
    assert blocked.value.status_code == 503
    assert blocked.value.code == "UNKNOWN"
    assert blocked.value.details["state"] == "MISMATCH"
    # Operator 未落 ConfigMap（本模式不写对象），适配器不得伪造成功。
    assert f"opspulse-config-{cluster}" not in backend.configmaps


def test_cas_rules_timeout_blocks_as_unknown() -> None:
    backend = FakeOperatorBackend("pending")
    adapter = FakeTransportAdapter(backend, apply_timeout=0.05, poll_interval=0.01)
    cluster = uuid4()
    with pytest.raises(AppError) as blocked:
        adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH)
    assert blocked.value.status_code == 503
    assert blocked.value.code == "UNKNOWN"
    assert blocked.value.details["state"] == "TIMEOUT"


def test_cas_rules_retries_reuse_existing_cr_after_timeout() -> None:
    # 超时后用同一 (cluster, fence, sha) 重试：适配器发现同名 CR 已存在则不重复提交，
    # 等到 Operator 恢复处理后返回成功，fence 正确递增为 1。
    backend = FakeOperatorBackend("pending")
    adapter = FakeTransportAdapter(backend, apply_timeout=0.05, poll_interval=0.01)
    cluster = uuid4()
    with pytest.raises(AppError) as blocked:
        adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH)
    assert blocked.value.details["state"] == "TIMEOUT"
    assert len(backend.crs) == 1
    backend.mode = "applied"
    assert adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH) == 1
    assert len(backend.crs) == 1  # 未产生第二个 CR


def test_write_active_read_active_roundtrip() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    assert adapter.read_active(cluster) is None
    adapter.write_active(cluster, {"b": 1, "a": "x"})
    assert adapter.read_active(cluster) == {"a": "x", "b": 1}


def test_stage_live_and_restore_live_roundtrip() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    previous = adapter.stage_live(cluster, b"live-1\n")
    assert previous == b""
    assert adapter.read_live(cluster) == b"live-1\n"
    cm = backend.configmaps[f"opspulse-config-{cluster}"]
    assert cm["data"]["live.staged"] == ""
    assert adapter.stage_live(cluster, b"live-2\n") == b"live-1\n"
    adapter.restore_live(cluster, b"live-1\n")
    assert adapter.read_live(cluster) == b"live-1\n"
    cm = backend.configmaps[f"opspulse-config-{cluster}"]
    assert "live.staged" not in cm["data"]
    adapter.restore_live(cluster, b"")
    assert adapter.read_live(cluster) == b""


def test_stage_live_preserves_operator_rules_content() -> None:
    backend = FakeOperatorBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    assert adapter.cas_rules(cluster, RULES, 0, EMPTY_HASH) == 1
    adapter.stage_live(cluster, b"live-1\n")
    assert adapter.read_rules_bytes(cluster) == RULES
    assert adapter.rules_hash(cluster) == RULES_SHA
    assert adapter.read_rules_fence(cluster) == 1


def test_resolve_validates_like_file_adapter_and_maps_to_keys() -> None:
    adapter = FakeTransportAdapter(FakeOperatorBackend())
    assert adapter.resolve("clusters/x/active.json") == Path("clusters/x/active.json")
    # Path 会把无害的 "." 段归一化（FileAdapter 同样接受 a/./b）。
    assert adapter.resolve("a/./b") == Path("a/b")
    for bad in ("", "/abs", "../etc", "a\\b", "..", "a/\x00b"):
        with pytest.raises(AppError) as rejected:
            adapter.resolve(bad)
        assert rejected.value.code == "PATH_REJECTED"


def test_main_config_publish_paths_are_guarded() -> None:
    # DD-07 范围外：主配置发布链未接 Operator CR，调用必须受控 503 而非 AttributeError。
    adapter = FakeTransportAdapter(FakeOperatorBackend())
    cluster = uuid4()
    with pytest.raises(AppError) as writer:
        with adapter.writer(cluster):
            pass
    assert writer.value.status_code == 503
    with pytest.raises(AppError) as fence:
        adapter.read_fence(cluster)
    assert fence.value.status_code == 503
    with pytest.raises(AppError) as revision:
        adapter.write_revision(cluster, 1, b"content\n", 0)
    assert revision.value.status_code == 503


def test_settings_rejects_unknown_prom_config_backend() -> None:
    with pytest.raises(ValidationError):
        Settings(prom_config_backend="redis")


def test_settings_accepts_k8s_backend() -> None:
    settings = Settings(
        prom_config_backend="k8s",
        k8s_api_server="https://127.0.0.1:6443",
        k8s_token="synthetic",
        k8s_namespace="opspulse",
    )
    assert settings.prom_config_backend == "k8s"


def test_make_adapter_defaults_to_file_backend(tmp_path: Path) -> None:
    settings = Settings(prom_config_root=str(tmp_path))
    adapter = make_adapter(settings)
    assert isinstance(adapter, FileAdapter)


def test_make_adapter_k8s_requires_api_server() -> None:
    settings = Settings(prom_config_backend="k8s")
    with pytest.raises(AppError) as unavailable:
        make_adapter(settings)
    assert unavailable.value.status_code == 503


def test_make_adapter_builds_k8s_operator_adapter() -> None:
    settings = Settings(
        prom_config_backend="k8s",
        k8s_api_server="https://127.0.0.1:6443",
        k8s_token="synthetic",
        k8s_namespace="opspulse",
    )
    adapter = make_adapter(settings)
    assert isinstance(adapter, K8sOperatorAdapter)
    assert adapter.namespace == "opspulse"


class _TamperedStatusBackend(FakeOperatorBackend):
    """Operator 误置 APPLIED 但 appliedSha256 与 spec 不符（评审 P2-2 补测）。"""

    def _operator_apply(self, cr: dict[str, Any]) -> dict[str, Any]:
        cr = super()._operator_apply(cr)
        if cr["status"]["state"] == "APPLIED":
            cr["status"] = {**cr["status"], "appliedSha256": "deadbeef" * 8}
        return cr


class _FenceDriftBackend(FakeOperatorBackend):
    """Operator 递增 +2 跳过 expected+1（FENCE_DRIFT 补测）。"""

    def _operator_apply(self, cr: dict[str, Any]) -> dict[str, Any]:
        cr = super()._operator_apply(cr)
        if cr["status"]["state"] == "APPLIED":
            cm = self.configmaps[f"opspulse-config-{cr['spec']['clusterId']}"]
            annotations = cm["metadata"]["annotations"]
            annotations[FENCE_ANNOTATION] = str(int(annotations[FENCE_ANNOTATION]) + 1)
        return cr


class _VanishBackend(FakeOperatorBackend):
    """CR 创建后消失（MISSING 补测）：POST 返回 PENDING 迫使适配器轮询，GET 404。"""

    def request(
        self, method: str, path: str, json_body: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        result = super().request(method, path, json_body)
        if method == "POST" and path.startswith("/apis/opspulse.io/"):
            status, body = result
            body = {**body, "status": {"state": "PENDING"}}
            return status, body
        if method == "GET" and path.startswith("/apis/opspulse.io/") and self.crs:
            return 404, {"reason": "NotFound"}
        return result


def test_cas_applied_digest_mismatch_is_unknown() -> None:
    backend = _TamperedStatusBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    _seed_configmap(backend, cluster, data={"rules": RULES.decode()})
    with pytest.raises(AppError) as blocked:
        adapter.cas_rules(cluster, RULES, 0, RULES_SHA)
    assert blocked.value.status_code == 503
    assert blocked.value.code == "UNKNOWN"
    assert blocked.value.details["state"] == "APPLIED"


def test_cas_fence_drift_is_unknown() -> None:
    backend = _FenceDriftBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    _seed_configmap(backend, cluster, data={"rules": RULES.decode()})
    with pytest.raises(AppError) as blocked:
        adapter.cas_rules(cluster, RULES, 0, RULES_SHA)
    assert blocked.value.status_code == 503
    assert blocked.value.code == "UNKNOWN"
    assert blocked.value.details["state"] == "FENCE_DRIFT"


def test_cas_missing_cr_is_unknown() -> None:
    backend = _VanishBackend()
    adapter = FakeTransportAdapter(backend)
    cluster = uuid4()
    _seed_configmap(backend, cluster, data={"rules": RULES.decode()})
    with pytest.raises(AppError) as blocked:
        adapter.cas_rules(cluster, RULES, 0, RULES_SHA)
    assert blocked.value.status_code == 503
    assert blocked.value.code == "UNKNOWN"
    assert blocked.value.details["state"] == "MISSING"


def test_transport_fault_is_service_unavailable() -> None:
    # 真实传输故障：API server 端口不可达（非伪造层，覆盖 _request 的统一包装）。
    adapter = K8sOperatorAdapter(
        api_server="http://127.0.0.1:1",
        token="bench",
        namespace="opspulse",
        timeout=0.2,
    )
    with pytest.raises(AppError) as blocked:
        adapter.read_rules_bytes(uuid4())
    assert blocked.value.status_code == 503
    assert blocked.value.code == "SERVICE_UNAVAILABLE"
