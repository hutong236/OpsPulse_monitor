"""受控目录上的文件适配器。DD-07 仍是 Proposed，这里不是生产 CAS。"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol
from uuid import UUID

from app.core.failures import AppError

try:
    import fcntl
except ImportError:  # pragma: no cover - 本仓库只在 Linux 上跑
    fcntl = None


class FileAdapter:
    def __init__(self, root: Path) -> None:
        if not root.is_absolute():
            raise AppError(503, "SERVICE_UNAVAILABLE", "受控配置目录必须是绝对路径")
        self.root = root

    def resolve(self, relative: str) -> Path:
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
        current = self.root
        for part in raw.parts:
            if part != Path(part).name:
                raise AppError(422, "PATH_REJECTED")
            current = current / part
            if current.is_symlink():
                raise AppError(422, "PATH_REJECTED")
        root_resolved = self.root.resolve()
        parent = current.parent.resolve()
        final = parent / current.name
        if final != root_resolved and root_resolved not in final.parents:
            raise AppError(422, "PATH_REJECTED")
        return current

    @contextmanager
    def writer(self, cluster_id: UUID) -> Iterator[None]:
        if fcntl is None:
            raise AppError(503, "SERVICE_UNAVAILABLE", "当前系统没有文件锁")
        lock_path = self.resolve(f"clusters/{cluster_id}/writer.lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def read_fence(self, cluster_id: UUID) -> int:
        path = self.resolve(f"clusters/{cluster_id}/fence")
        if not path.exists():
            return 0
        text = path.read_text(encoding="utf-8").strip()
        if not text.isdigit():
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": "fence"})
        return int(text)

    def write_revision(
        self,
        cluster_id: UUID,
        revision: int,
        content: bytes,
        expected_fence: int,
    ) -> int:
        current = self.read_fence(cluster_id)
        if current != expected_fence:
            raise AppError(
                409,
                "FENCE_REJECTED",
                details={"fence": current, "expected_fence": expected_fence},
            )
        relative = f"clusters/{cluster_id}/revisions/{revision}/prometheus.yml"
        self._atomic_write(self.resolve(relative), content)
        new_fence = expected_fence + 1
        self._atomic_write(
            self.resolve(f"clusters/{cluster_id}/fence"),
            f"{new_fence}\n".encode("ascii"),
        )
        return new_fence

    def stage_live(self, cluster_id: UUID, content: bytes) -> bytes:
        path = self.resolve(f"clusters/{cluster_id}/live/prometheus.yml")
        previous = path.read_bytes() if path.exists() and not path.is_symlink() else b""
        self._atomic_write(path, content)
        return previous

    def restore_live(self, cluster_id: UUID, previous: bytes) -> None:
        path = self.resolve(f"clusters/{cluster_id}/live/prometheus.yml")
        if previous == b"":
            if path.exists() and not path.is_symlink():
                path.unlink()
            return
        self._atomic_write(path, previous)

    def read_live(self, cluster_id: UUID) -> bytes:
        path = self.resolve(f"clusters/{cluster_id}/live/prometheus.yml")
        if not path.exists() or path.is_symlink():
            return b""
        return path.read_bytes()

    def write_active(self, cluster_id: UUID, payload: dict[str, object]) -> None:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self._atomic_write(self.resolve(f"clusters/{cluster_id}/active.json"), raw)

    @contextmanager
    def rules_writer(self, cluster_id: UUID) -> Iterator[None]:
        """规则制品的外部写锁。持锁期间其他 worker 不能改同一集群的规则文件。"""
        if fcntl is None:
            raise AppError(503, "SERVICE_UNAVAILABLE", "当前系统没有文件锁")
        lock_path = self.resolve(f"clusters/{cluster_id}/rules/writer.lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def read_rules_bytes(self, cluster_id: UUID) -> bytes:
        path = self.resolve(f"clusters/{cluster_id}/rules/live/opspulse.rules.yml")
        if not path.exists() or path.is_symlink():
            return b""
        return path.read_bytes()

    def rules_hash(self, cluster_id: UUID) -> str:
        return hashlib.sha256(self.read_rules_bytes(cluster_id)).hexdigest()

    def read_rules_fence(self, cluster_id: UUID) -> int:
        path = self.resolve(f"clusters/{cluster_id}/rules/fence")
        if not path.exists():
            return 0
        if path.is_symlink():
            raise AppError(422, "PATH_REJECTED")
        text = path.read_text(encoding="utf-8").strip()
        if not text.isdigit():
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": "rules_fence"})
        return int(text)

    def cas_rules(
        self,
        cluster_id: UUID,
        content: bytes,
        expected_fence: int,
        expected_hash: str,
    ) -> int:
        """在外部文件边界比较 fence 与当前哈希。过期 fence 或哈希不符时不覆盖。"""
        current_fence = self.read_rules_fence(cluster_id)
        current_hash = self.rules_hash(cluster_id)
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
        live = self.resolve(f"clusters/{cluster_id}/rules/live/opspulse.rules.yml")
        new_fence = expected_fence + 1
        digest = hashlib.sha256(content).hexdigest()
        sidecar = json.dumps(
            {"fence": new_fence, "sha256": digest, "replaced": expected_hash},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        try:
            self._atomic_write(live, content)
            self._atomic_write(
                self.resolve(f"clusters/{cluster_id}/rules/fence"),
                f"{new_fence}\n".encode("ascii"),
            )
            self._atomic_write(
                self.resolve(f"clusters/{cluster_id}/rules/active.json"),
                sidecar,
            )
        except Exception as exc:
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": "rules_write"}) from exc
        return new_fence

    def read_active(self, cluster_id: UUID) -> dict[str, object] | None:
        path = self.resolve(f"clusters/{cluster_id}/active.json")
        if not path.exists() or path.is_symlink():
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise AppError(409, "UNKNOWN_BLOCKED", details={"reason": "active"})
        return value

    def _atomic_write(self, path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.is_symlink():
            raise AppError(422, "PATH_REJECTED")
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            os.write(fd, content)
            os.fchmod(fd, 0o644)
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            os.replace(tmp_name, path)
        except OSError:
            os.unlink(tmp_name)
            raise
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


class ConfigAdapter(Protocol):
    """配置写入适配器的公共协议面：FileAdapter 与 K8sOperatorAdapter 均结构化满足。

    file 后端操作受控目录上的文件；k8s 后端把同一语义映射到
    ConfigMap `opspulse-config-<cluster_id>`（data 与 `opspulse.io/*` 注记），
    规则内容写入经 PromConfigWrite CR 由 Operator 完成。
    """

    def resolve(self, relative: str) -> Path: ...

    def writer(self, cluster_id: UUID) -> Iterator[None]: ...

    def read_fence(self, cluster_id: UUID) -> int: ...

    def write_revision(
        self,
        cluster_id: UUID,
        revision: int,
        content: bytes,
        expected_fence: int,
    ) -> int: ...

    def stage_live(self, cluster_id: UUID, content: bytes) -> bytes: ...

    def restore_live(self, cluster_id: UUID, previous: bytes) -> None: ...

    def read_live(self, cluster_id: UUID) -> bytes: ...

    def write_active(self, cluster_id: UUID, payload: dict[str, object]) -> None: ...

    def rules_writer(self, cluster_id: UUID) -> Iterator[None]: ...

    def read_rules_bytes(self, cluster_id: UUID) -> bytes: ...

    def rules_hash(self, cluster_id: UUID) -> str: ...

    def read_rules_fence(self, cluster_id: UUID) -> int: ...

    def cas_rules(
        self,
        cluster_id: UUID,
        content: bytes,
        expected_fence: int,
        expected_hash: str,
    ) -> int: ...

    def read_active(self, cluster_id: UUID) -> dict[str, object] | None: ...
