#!/usr/bin/env python3
"""DD-07 PromConfigWrite headless 控制器。

轮询（间隔 2s）namespaced PromConfigWrite CR 并逐项 reconcile：

1. 校验 spec：sha256(spec.content UTF-8 字节) != spec.sha256 时，直接置
   status.state=MISMATCH（message=spec hash mismatch），不触碰 ConfigMap。
2. 幂等：status.state=APPLIED 且 status.appliedSha256 == spec.sha256 时跳过。
3. 落 ConfigMap `opspulse-config-<clusterId>`：
   - data["rules"] = spec.content（合并保留既有 data["live"] / data["live.staged"] /
     data["active"]，这些键由平台适配器维护）；
   - 注记 opspulse.io/fence = 当前注记 + 1（fence 递增归属 Operator）；
     注记缺失视为 0，注记存在但非数字视为外部漂移，置 MISMATCH
     （message=fence annotation corrupt），不写 ConfigMap；
   - 注记 opspulse.io/sha256 = spec.sha256。
4. 回读 ConfigMap：取 metadata.resourceVersion，重算 data["rules"] 的 sha256，
   与 spec.sha256 一致置 APPLIED（appliedSha256/resourceVersion），否则 MISMATCH。

认证（按优先级，二选一即可运行）：
- 环境变量覆盖：K8S_API_SERVER（+可选 K8S_TOKEN、K8S_CA_FILE、
  K8S_VERIFY_TLS=false 关闭校验）。本地验证可指向 `kubectl proxy`（无 token）。
- in-cluster：KUBERNETES_SERVICE_HOST/PORT + ServiceAccount token + ca.crt（强制校验）。
- kubeconfig：KUBECONFIG 或 ~/.kube/config。仅支持 kubectl 生成的标准子集
  （server / certificate-authority-data / client-certificate-data / client-key-data）。

依赖：httpx2（backend dev extra）+ 标准库。运行（注意 -P）：
    cd backend && uv run python -P ../deploy/k8s/operator.py
本文件名 operator.py 与标准库 operator 模块同名，必须以 `python -P` 启动，
避免把脚本目录加入 sys.path 遮蔽标准库（ssl 等会 import operator）。
"""

from __future__ import annotations

import base64
import hashlib
import os
import ssl
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx2

GROUP = "opspulse.io"
VERSION = "v1"
CR_PLURAL = "promconfigwrites"
FENCE_ANNOTATION = "opspulse.io/fence"
SHA_ANNOTATION = "opspulse.io/sha256"
RULES_KEY = "rules"
POLL_SECONDS = 2.0
HTTP_TIMEOUT = 10.0


class KubeAPI:
    """Kubernetes REST 轻封装。GET/PUT/POST JSON，404 返回 None。"""

    def __init__(
        self,
        api_server: str,
        token: str | None,
        *,
        ca_file: str | None = None,
        verify_tls: bool = True,
        cert: tuple[str, str] | None = None,
    ) -> None:
        verify: ssl.SSLContext | bool
        if verify_tls and ca_file:
            verify = ssl.create_default_context(cafile=ca_file)
        else:
            verify = verify_tls
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._client = httpx2.Client(
            base_url=api_server.rstrip("/"),
            headers=headers,
            verify=verify,
            cert=cert,
            timeout=HTTP_TIMEOUT,
            trust_env=False,
        )

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any | None:
        response = self._client.request(method, path, json=body)
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise RuntimeError(
                f"k8s api {method} {path} -> {response.status_code}: {response.text[:200]}"
            )
        return response.json()

    def cr_url(self, namespace: str, name: str | None = None) -> str:
        base = f"/apis/{GROUP}/{VERSION}/namespaces/{namespace}/{CR_PLURAL}"
        return base if name is None else f"{base}/{name}"

    def cr_status_url(self, namespace: str, name: str) -> str:
        return f"{self.cr_url(namespace, name)}/status"

    def cm_url(self, namespace: str, name: str) -> str:
        return f"/api/v1/namespaces/{namespace}/configmaps/{name}"


def resolve_api() -> KubeAPI:
    """按环境变量覆盖 > in-cluster > kubeconfig 的顺序解析 API 连接。"""
    env_server = os.environ.get("K8S_API_SERVER", "").strip()
    if env_server:
        verify_tls = os.environ.get("K8S_VERIFY_TLS", "true").strip().lower() != "false"
        ca_file = os.environ.get("K8S_CA_FILE", "").strip() or None
        return KubeAPI(
            env_server,
            os.environ.get("K8S_TOKEN", "").strip() or None,
            ca_file=ca_file,
            verify_tls=verify_tls,
        )
    host = os.environ.get("KUBERNETES_SERVICE_HOST", "").strip()
    port = os.environ.get("KUBERNETES_SERVICE_PORT", "").strip()
    sa_dir = Path("/var/run/secrets/kubernetes.io/serviceaccount")
    if host and port and (sa_dir / "token").exists():
        return KubeAPI(
            f"https://{host}:{port}",
            (sa_dir / "token").read_text(encoding="utf-8").strip(),
            ca_file=str(sa_dir / "ca.crt"),
            verify_tls=True,
        )
    kubeconfig = load_kubeconfig(Path(os.environ.get("KUBECONFIG", "")).expanduser())
    if kubeconfig is not None:
        api_server, ca_file, cert = kubeconfig
        return KubeAPI(api_server, None, ca_file=ca_file, verify_tls=True, cert=cert)
    raise RuntimeError(
        "无法定位 Kubernetes API：设置 K8S_API_SERVER（可配合 kubectl proxy），"
        "或在集群内以 ServiceAccount 运行，或提供 kubeconfig"
    )


def load_kubeconfig(path: Path) -> tuple[str, str | None, tuple[str, str] | None] | None:
    """解析 kubeconfig 标准子集，返回 (server, ca_file, (cert_file, key_file))。

    只识别扁平标量键（server / certificate-authority-data / client-*-data），
    不做通用 YAML 解析。返回 None 表示没有可用的 kubeconfig。
    """
    if not path.is_file():
        home = Path.home() / ".kube" / "config"
        if not home.is_file():
            return None
        path = home
    text_value = path.read_text(encoding="utf-8")
    scalars: dict[str, str] = {}
    for line in text_value.splitlines():
        stripped = line.strip()
        if ":" not in stripped or stripped.startswith("#"):
            continue
        key, _, value = stripped.partition(":")
        value = value.strip().strip('"').strip("'")
        if value:
            scalars.setdefault(key.strip(), value)
    server = scalars.get("server")
    if not server:
        return None
    ca_file = _temp_pem("ca", scalars.get("certificate-authority-data"))
    cert_file = _temp_pem("cert", scalars.get("client-certificate-data"))
    key_file = _temp_pem("key", scalars.get("client-key-data"))
    cert = (cert_file, key_file) if cert_file and key_file else None
    return server, ca_file, cert


def _temp_pem(label: str, b64: str | None) -> str | None:
    if not b64:
        return None
    handle = tempfile.NamedTemporaryFile(
        prefix=f"opspulse-kube-{label}-", suffix=".pem", delete=False
    )
    handle.write(base64.b64decode(b64))
    handle.close()
    return handle.name


def annotation_fence(cm: dict[str, Any] | None) -> int | None:
    """读取注记 fence。缺失返回 0，非数字返回 None（视为外部漂移）。"""
    if cm is None:
        return 0
    raw = (cm.get("metadata", {}).get("annotations", {}) or {}).get(FENCE_ANNOTATION)
    if raw is None:
        return 0
    text_value = str(raw).strip()
    if not text_value.isdigit():
        return None
    return int(text_value)


def reconcile(api: KubeAPI, namespace: str, cr: dict[str, Any]) -> None:
    """单个 CR 的 reconcile。所有结论经 status 子资源回写。"""
    name = str(cr.get("metadata", {}).get("name", ""))
    cr_rv = str(cr.get("metadata", {}).get("resourceVersion", ""))
    spec = cr.get("spec", {}) or {}
    cluster_id = str(spec.get("clusterId", ""))
    expected_sha = str(spec.get("sha256", ""))
    content = str(spec.get("content", "")).encode("utf-8")
    status = (cr.get("status", {}) or {})
    if status.get("state") == "APPLIED" and status.get("appliedSha256") == expected_sha:
        return  # 幂等：该 CR 已确认生效且摘要一致

    def fail(state: str, message: str, applied_sha: str | None = None) -> None:
        # status 子资源的 PUT 要求携带 CR 当前 resourceVersion（乐观并发）。
        body = {
            "apiVersion": f"{GROUP}/{VERSION}",
            "kind": "PromConfigWrite",
            "metadata": {
                "name": name,
                "namespace": namespace,
                "resourceVersion": cr_rv,
            },
            "status": {
                "state": state,
                "appliedSha256": applied_sha or "",
                "resourceVersion": "",
                "message": message,
            },
        }
        api.request("PUT", api.cr_status_url(namespace, name), body)
        print(f"operator: {name} -> {state} ({message})", flush=True)

    if hashlib.sha256(content).hexdigest() != expected_sha:
        fail("MISMATCH", "spec hash mismatch")
        return

    cm_name = f"opspulse-config-{cluster_id}"
    cm = api.request("GET", api.cm_url(namespace, cm_name))
    fence = annotation_fence(cm)
    if fence is None:
        fail("MISMATCH", "fence annotation corrupt")
        return
    metadata: dict[str, Any] = {"name": cm_name, "namespace": namespace}
    existing_annotations = (cm or {}).get("metadata", {}).get("annotations", {}) or {}
    new_annotations = dict(existing_annotations)
    new_annotations[FENCE_ANNOTATION] = str(fence + 1)
    new_annotations[SHA_ANNOTATION] = expected_sha
    metadata["annotations"] = new_annotations
    data = dict((cm or {}).get("data", {}) or {})
    data[RULES_KEY] = content.decode("utf-8")
    desired = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": metadata, "data": data}
    if cm is None:
        api.request("POST", f"/api/v1/namespaces/{namespace}/configmaps", desired)
    else:
        api.request("PUT", api.cm_url(namespace, cm_name), desired)

    readback = api.request("GET", api.cm_url(namespace, cm_name))
    if readback is None:
        fail("MISMATCH", "configmap readback missing")
        return
    actual = str((readback.get("data", {}) or {}).get(RULES_KEY, "")).encode("utf-8")
    actual_sha = hashlib.sha256(actual).hexdigest()
    resource_version = str(readback.get("metadata", {}).get("resourceVersion", ""))
    if actual_sha == expected_sha:
        body = {
            "apiVersion": f"{GROUP}/{VERSION}",
            "kind": "PromConfigWrite",
            "metadata": {
                "name": name,
                "namespace": namespace,
                "resourceVersion": cr_rv,
            },
            "status": {
                "state": "APPLIED",
                "appliedSha256": actual_sha,
                "resourceVersion": resource_version,
                "message": "",
            },
        }
        api.request("PUT", api.cr_status_url(namespace, name), body)
        print(
            f"operator: {name} -> APPLIED sha={actual_sha[:12]} rv={resource_version}",
            flush=True,
        )
    else:
        fail("MISMATCH", "readback hash mismatch", applied_sha=actual_sha)


def main() -> int:
    namespace = os.environ.get("NAMESPACE", "opspulse").strip() or "opspulse"
    api = resolve_api()
    print(f"operator: watching {CR_PLURAL}.{GROUP} in namespace {namespace}", flush=True)
    while True:
        try:
            listing = api.request("GET", api.cr_url(namespace))
            for item in (listing or {}).get("items", []) or []:
                try:
                    reconcile(api, namespace, item)
                except Exception as exc:  # noqa: BLE001 - 单个 CR 失败不中断轮询
                    print(f"operator: reconcile error: {exc}", file=sys.stderr, flush=True)
        except Exception as exc:  # noqa: BLE001 - API 短暂不可用时保持轮询
            print(f"operator: api error: {exc}", file=sys.stderr, flush=True)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
