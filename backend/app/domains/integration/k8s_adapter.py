"""DD-07 K8s Operator 配置写入适配器。

平台不直接写规则对象：`cas_rules` 先比较 ConfigMap `opspulse-config-<cluster_id>`
上的 fence（注记 `opspulse.io/fence`）与摘要（注记 `opspulse.io/sha256`），
一致则提交 CR `PromConfigWrite`（spec: clusterId / sha256 / content 原文），
由持写权的 Operator 落 ConfigMap 并回读实际对象更新 CR status。
适配器轮询 CR status：APPLIED 且回读摘要与 spec 一致 → 成功（并重读注记返回新
fence）；MISMATCH 或超时 → `AppError(503, "UNKNOWN")` 阻断，不冒充成功。

与 FileAdapter 的键位映射（ConfigMap data）：
- `rules`：规则 YAML（仅 Operator 写入），注记 fence/sha256 亦由 Operator 递增维护；
- `live` / `live.staged`：主配置 live 覆盖与 stage 前内容（适配器直写）；
- `active`：active.json 侧车 JSON（适配器直写）。

所有 REST 调用收口在 `_request`，测试可注入伪造传输层（零真实集群依赖）。
httpx2 属 dev extra，仅在默认 `_request` 真正发请求时懒加载。
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

from app.core.failures import AppError

CR_GROUP = "opspulse.io"
CR_VERSION = "v1"
CR_PLURAL = "promconfigwrites"
FENCE_ANNOTATION = "opspulse.io/fence"
SHA_ANNOTATION = "opspulse.io/sha256"
RULES_KEY = "rules"
LIVE_KEY = "live"
LIVE_STAGED_KEY = "live.staged"
ACTIVE_KEY = "active"


class K8sOperatorAdapter:
    """FileAdapter 协议面的 Kubernetes 实现（规则写入经 Operator CR）。"""

    def __init__(
        self,
        api_server: str,
        token: str | None,
        namespace: str,
        verify_tls: bool = False,
        timeout: float = 10.0,
        *,
        apply_timeout: float = 10.0,
        poll_interval: float = 0.5,
    ) -> None:
        self.api_server = api_server.rstrip("/")
        self.token = token
        self.namespace = namespace
        self.verify_tls = verify_tls
        self.timeout = timeout
        self.apply_timeout = apply_timeout
        self.poll_interval = poll_interval
        self._client: Any | None = None

    # ------------------------------------------------------------------ HTTP 收口

    def _request(
        self, method: str, path: str, json_body: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        """唯一的 K8s REST 入口，返回 (状态码, 已解析 JSON 或原文/None)。

        测试通过 monkeypatch 本方法注入伪造后端；默认实现懒加载 httpx2。
        传输层失败统一映射为 503 SERVICE_UNAVAILABLE，不携带任何凭证信息。
        """
        import httpx2  # 懒加载：dev extra，生产按部署形态提供

        client = self._client
        if client is None:
            headers = {"Accept": "application/json"}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            client = httpx2.Client(
                base_url=self.api_server,
                headers=headers,
                verify=self.verify_tls,
                timeout=self.timeout,
                trust_env=False,
            )
            self._client = client
        try:
            response = client.request(method, path, json=json_body)
        except Exception as exc:
            raise AppError(503, "SERVICE_UNAVAILABLE", details={"reason": "k8s_api_error"}) from exc
        body: Any = None
        if response.content:
            try:
                body = response.json()
            except ValueError:
                body = response.text
        return response.status_code, body

    def _require(self, status: int, body: Any, ok: tuple[int, ...]) -> Any:
        """非预期响应统一抛 503，避免把 API 故障伪装成业务结论。"""
        if status not in ok:
            raise AppError(503, "SERVICE_UNAVAILABLE", details={"reason": "k8s_api_error"})
        return body

    # ------------------------------------------------------------------ 资源定位

    def _cm_name(self, cluster_id: UUID) -> str:
        return f"opspulse-config-{cluster_id}"

    def _cm_path(self, name: str) -> str:
        return f"/api/v1/namespaces/{self.namespace}/configmaps/{name}"

    def _cr_collection_path(self) -> str:
        return f"/apis/{CR_GROUP}/{CR_VERSION}/namespaces/{self.namespace}/{CR_PLURAL}"

    def _cr_path(self, name: str) -> str:
        return f"{self._cr_collection_path()}/{name}"

    # ------------------------------------------------------------------ ConfigMap 读写

    def _get_configmap(self, cluster_id: UUID) -> dict[str, Any] | None:
        status, body = self._request("GET", self._cm_path(self._cm_name(cluster_id)))
        if status == 404:
            return None
        return self._require(status, body, (200,))

    def _put_configmap(
        self,
        cluster_id: UUID,
        *,
        data_set: dict[str, str] | None = None,
        data_delete: list[str] | None = None,
    ) -> None:
        """读-合并-写 ConfigMap data，保留 Operator 维护的 rules、注记与标签。"""
        current = self._get_configmap(cluster_id)
        data: dict[str, str] = dict((current or {}).get("data", {}) or {})
        for key in data_delete or []:
            data.pop(key, None)
        if data_set:
            data.update(data_set)
        old_metadata = (current or {}).get("metadata", {}) or {}
        metadata: dict[str, Any] = {
            "name": self._cm_name(cluster_id),
            "namespace": self.namespace,
        }
        # PUT 是整体替换：必须回带既有注记（fence/sha256）与标签，否则会抹掉
        # Operator 维护的 CAS 状态。
        for field in ("annotations", "labels"):
            if old_metadata.get(field):
                metadata[field] = old_metadata[field]
        body = {
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "metadata": metadata,
            "data": data,
        }
        if current is None:
            if not data:
                return  # 空写入（如对不存在的集群 restore 空值）不凭空创建 ConfigMap
            status, _ = self._request(
                "POST", f"/api/v1/namespaces/{self.namespace}/configmaps", json_body=body
            )
            if status == 409:  # 并发创建：退化为整体更新
                status, _ = self._request(
                    "PUT", self._cm_path(self._cm_name(cluster_id)), json_body=body
                )
            self._require(status, None, (200, 201))
            return
        status, _ = self._request("PUT", self._cm_path(self._cm_name(cluster_id)), json_body=body)
        self._require(status, None, (200,))

    def _annotations(self, cm: dict[str, Any] | None) -> dict[str, str]:
        raw = (cm or {}).get("metadata", {}).get("annotations", {}) or {}
        return {str(key): str(value) for key, value in raw.items()}

    def _data_text(self, cm: dict[str, Any] | None, key: str) -> bytes:
        value = ((cm or {}).get("data", {}) or {}).get(key)
        if value is None:
            return b""
        if not isinstance(value, str):
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": key})
        return value.encode("utf-8")

    # ------------------------------------------------------------------ 协议面

    def resolve(self, relative: str) -> Path:
        """兼容方法：K8s 后端没有文件系统路径。

        仅执行与 FileAdapter 相同的词法校验（拒绝空串、NUL、反斜杠、绝对路径与
        `.`/`..` 段），返回相对 `Path` 对象，不触碰任何文件系统。相对键到
        ConfigMap 的映射规则：`clusters/<clusterId>/rules/...` → data["rules"] 与
        `opspulse.io/fence`、`opspulse.io/sha256` 注记；`clusters/<clusterId>/live/...`
        → data["live"] / data["live.staged"]；`clusters/<clusterId>/active.json`
        → data["active"]。
        """
        if (
            not isinstance(relative, str)
            or relative == ""
            or "\x00" in relative
            or "\\" in relative
            or relative.startswith("/")
        ):
            raise AppError(422, "PATH_REJECTED")
        raw = Path(relative)
        if raw.is_absolute() or any(part in {"", ".", ".."} for part in raw.parts):
            raise AppError(422, "PATH_REJECTED")
        for part in raw.parts:
            if part != Path(part).name:
                raise AppError(422, "PATH_REJECTED")
        return raw

    @contextmanager
    def writer(self, cluster_id: UUID) -> Iterator[None]:
        """DD-07 范围外：主配置发布链未接入 Operator CR，调用即受控 503。"""
        del cluster_id
        raise AppError(
            503,
            "SERVICE_UNAVAILABLE",
            "K8s 后端不支持主配置发布路径（DD-07 仅覆盖规则面）",
        )
        yield  # pragma: no cover - 保证本方法为生成器，使异常在 __enter__ 时抛出

    def read_fence(self, cluster_id: UUID) -> int:
        """DD-07 范围外：主配置 fence 未映射到 K8s，调用即受控 503。"""
        del cluster_id
        raise AppError(
            503,
            "SERVICE_UNAVAILABLE",
            "K8s 后端不支持主配置发布路径（DD-07 仅覆盖规则面）",
        )

    def write_revision(
        self,
        cluster_id: UUID,
        revision: int,
        content: bytes,
        expected_fence: int,
    ) -> int:
        """DD-07 范围外：主配置发布链未接入 Operator CR，调用即受控 503。"""
        del cluster_id, revision, content, expected_fence
        raise AppError(
            503,
            "SERVICE_UNAVAILABLE",
            "K8s 后端不支持主配置发布路径（DD-07 仅覆盖规则面）",
        )

    def stage_live(self, cluster_id: UUID, content: bytes) -> bytes:
        """以 data["live"] 覆盖、data["live.staged"] 保存 stage 前内容。

        返回 stage 前的 live 内容（无则为 b""），与 FileAdapter 语义一致。
        """
        previous = self.read_live(cluster_id)
        text = self._to_text(content)
        staged: dict[str, str] = {LIVE_KEY: text, LIVE_STAGED_KEY: previous.decode("utf-8")}
        self._put_configmap(cluster_id, data_set=staged)
        return previous

    def restore_live(self, cluster_id: UUID, previous: bytes) -> None:
        """以显式 previous 恢复 data["live"]，并清除 data["live.staged"] 备份键。

        previous 为 b"" 表示 stage 前不存在 live，删除 data["live"] 键，
        与 FileAdapter 删除文件的语义对应。
        """
        if previous == b"":
            self._put_configmap(cluster_id, data_delete=[LIVE_KEY, LIVE_STAGED_KEY])
            return
        self._put_configmap(
            cluster_id,
            data_set={LIVE_KEY: self._to_text(previous)},
            data_delete=[LIVE_STAGED_KEY],
        )

    def read_live(self, cluster_id: UUID) -> bytes:
        cm = self._get_configmap(cluster_id)
        return self._data_text(cm, LIVE_KEY)

    def write_active(self, cluster_id: UUID, payload: dict[str, object]) -> None:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self._put_configmap(cluster_id, data_set={ACTIVE_KEY: raw.decode("utf-8")})

    @contextmanager
    def rules_writer(self, cluster_id: UUID) -> Iterator[None]:
        """规则制品的外部写锁兼容实现：K8s 后端无咨询文件锁，保持协议面的空实现。

        互斥由 cas_rules 的 fence/hash CAS 与 Kubernetes resourceVersion 保证。
        """
        del cluster_id
        yield

    def read_rules_bytes(self, cluster_id: UUID) -> bytes:
        cm = self._get_configmap(cluster_id)
        return self._data_text(cm, RULES_KEY)

    def rules_hash(self, cluster_id: UUID) -> str:
        return hashlib.sha256(self.read_rules_bytes(cluster_id)).hexdigest()

    def read_rules_fence(self, cluster_id: UUID) -> int:
        return self._current_fence(self._get_configmap(cluster_id))

    def _current_fence(self, cm: dict[str, Any] | None) -> int:
        raw = self._annotations(cm).get(FENCE_ANNOTATION)
        if raw is None:
            return 0
        if not raw.isdigit():
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": "rules_fence"})
        return int(raw)

    def cas_rules(
        self,
        cluster_id: UUID,
        content: bytes,
        expected_fence: int,
        expected_hash: str,
    ) -> int:
        """fence/hash CAS 命中后提交 PromConfigWrite CR，轮询 status 得出结论。

        fence 递增归属 Operator（读注记 +1 回写）。成功路径重读 ConfigMap 注记
        并校验 new_fence == expected_fence + 1，防止并发提交造成的丢失更新。
        边界：hash 以 sha 注记为权威（仅 Operator apply 同步）；注记过期而字节完好的
        外部漂移会持续 CAS_REJECTED，直至下次 Operator apply；
        漂移按 UNKNOWN 阻断。MISMATCH/超时/APPLIED 摘要不符均抛
        AppError(503, "UNKNOWN", details={"state": ...})。
        """
        content_text = self._to_text(content)
        spec_sha = hashlib.sha256(content).hexdigest()
        cm = self._get_configmap(cluster_id)
        current_fence = self._current_fence(cm)
        annotations = self._annotations(cm)
        current_hash = annotations.get(SHA_ANNOTATION) or self.rules_hash(cluster_id)
        if current_fence != expected_fence:
            raise AppError(
                409,
                "FENCE_REJECTED",
                details={"fence": current_fence, "expected_fence": expected_fence},
            )
        if current_hash != expected_hash:
            raise AppError(
                409,
                "CAS_REJECTED",
                details={"hash": current_hash, "expected_hash": expected_hash},
            )
        # CR 名 = (集群, 基准 fence, 内容摘要)：同一内容在新 fence 上的再次发布
        # 会生成新 CR（Operator 再次递增 fence），超时重试同名复用保持幂等。
        cr_name = f"promconfigwrite-{cluster_id}-f{expected_fence}-{spec_sha[:12]}"
        cr_body = {
            "apiVersion": f"{CR_GROUP}/{CR_VERSION}",
            "kind": "PromConfigWrite",
            "metadata": {"name": cr_name, "namespace": self.namespace},
            "spec": {
                "clusterId": str(cluster_id),
                "sha256": spec_sha,
                "content": content_text,
            },
        }
        status, body = self._request("GET", self._cr_path(cr_name))
        if status == 404:
            status, body = self._request("POST", self._cr_collection_path(), json_body=cr_body)
            if status == 409:  # 同名 CR 已由并发请求创建：幂等复用其 status
                status, body = self._request("GET", self._cr_path(cr_name))
        body = self._require(status, body, (200, 201))
        deadline = time.monotonic() + self.apply_timeout
        while True:
            state = self._cr_state(body, spec_sha)
            if state is not None:
                break
            if time.monotonic() >= deadline:
                raise AppError(503, "UNKNOWN", details={"state": "TIMEOUT"})
            time.sleep(self.poll_interval)
            poll_status, body = self._request("GET", self._cr_path(cr_name))
            if poll_status == 404:
                raise AppError(503, "UNKNOWN", details={"state": "MISSING"})
            body = self._require(poll_status, body, (200,))
        cm_after = self._get_configmap(cluster_id)
        new_fence = self._current_fence(cm_after) if cm_after is not None else -1
        if new_fence != expected_fence + 1:
            raise AppError(
                503,
                "UNKNOWN",
                details={
                    "state": "FENCE_DRIFT",
                    "fence": new_fence,
                    "expected_fence": expected_fence,
                },
            )
        return new_fence

    def _cr_state(self, body: Any, spec_sha: str) -> int | None:
        """从 CR body 判定终态；返回 None 表示需要继续轮询。终态即抛 UNKNOWN。"""
        if not isinstance(body, dict):
            raise AppError(503, "SERVICE_UNAVAILABLE", details={"reason": "k8s_api_error"})
        cr_status = body.get("status") or {}
        state = cr_status.get("state")
        applied_sha = cr_status.get("appliedSha256")
        if state == "MISMATCH":
            raise AppError(
                503,
                "UNKNOWN",
                details={"state": "MISMATCH", "message": str(cr_status.get("message", ""))},
            )
        if state == "APPLIED":
            if applied_sha == spec_sha:
                return 1
            raise AppError(
                503,
                "UNKNOWN",
                details={
                    "state": "APPLIED",
                    "applied_sha256": str(applied_sha),
                    "expected_sha256": spec_sha,
                },
            )
        return None

    def read_active(self, cluster_id: UUID) -> dict[str, object] | None:
        cm = self._get_configmap(cluster_id)
        raw = ((cm or {}).get("data", {}) or {}).get(ACTIVE_KEY)
        if raw is None:
            return None
        try:
            value = json.loads(raw if isinstance(raw, str) else str(raw))
        except ValueError as exc:
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": "active"}) from exc
        if not isinstance(value, dict):
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": "active"})
        return value

    def _to_text(self, content: bytes) -> str:
        """ConfigMap data 只接受 UTF-8 文本；二进制内容直接拒绝，不静默转码。"""
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AppError(422, "VALIDATION_ERROR", details={"reason": "content_not_utf8"}) from exc
