"""合成容量基准（S8-03 Phase 1，DD-T09 前置方法学）。

按设计 08 §4 候选曲线（1000 资源/10 万历史事件/20 并发读/10 firing/s 稳态/100/s 突发 60s）
对运行中栈合成注入，实测 API P95、接收 P95、积压排空、DB 增长，输出 JSON 指标报告。

边界（docs/plans/issue-34.md 未决决策边界）：
- 仅合成数据与合成 token，不真实外发；默认绑定 127.0.0.1。
- 候选基线方法学验证：本机结果不得外推为生产容量结论（D10 未批准）。
- 排空阶段以内联循环调用 worker 同款处理函数（process_available/deliver），
  测量 DB 侧吞吐；独立 worker 进程的调度差异在报告中以字段声明。

用法（backend 目录，需先建 opspulse_bench 库并启动 API 栈）：
  export OPSPULSE_DATABASE_URL=postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:5432/opspulse_bench
  uv run uvicorn app.main:app --port 8001
  uv run python scripts/capacity_benchmark.py \
    --base-url http://127.0.0.1:8001 --output /tmp/capacity-report.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx2 as httpx
import sqlalchemy as sa
from sqlalchemy.pool import NullPool

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import Settings  # noqa: E402
from app.domains.identity.repository import load_principal  # noqa: E402
from app.domains.identity.service import bootstrap_admin, create_scope  # noqa: E402
from app.domains.integration.alertmanager_service import (  # noqa: E402
    bind_prometheus,
    create_alertmanager,
    ingest_webhook,
)
from app.domains.integration.probe import Probe, ProbeResponse  # noqa: E402
from app.domains.integration.service import create_integration  # noqa: E402
from app.domains.resource.service import create_resource  # noqa: E402

BENCH_PASSWORD = "Bench-Synthetic-9f3c"
SOURCE_ID = "bench.source01"
SCOPE_CODE = "bench"
ORIGIN = {"Origin": "http://127.0.0.1:5173"}
TABLES_FOR_GROWTH = ("webhook_batches", "raw_alerts", "alert_identities", "alert_events")


class _StubProbe(Probe):
    """进程内种子桩：仅用于基准准备阶段，被测路径不经过它。"""

    def request(
        self,
        endpoint: object,
        method: str,
        path: str,
        *,
        ca_file: str | None,
        timeout: float,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> ProbeResponse:
        del endpoint, method, path, ca_file, timeout, body, content_type
        return ProbeResponse(status=200, body=b"ok", error_code=None, ambiguous=False)


def build_settings(database_url: str) -> Settings:
    return Settings(
        app_env="test",
        database_url=database_url,
        expose_docs=False,
        log_level="INFO",
        prom_config_root="/tmp/opspulse-bench-config",
        prom_allowlist="127.0.0.1:8001,10.14.0.14:19090,10.14.0.14:19093",
        prom_allow_cidrs="10.14.0.14/32",
        prom_http_timeout_seconds=2,
    )


def percentile(samples: list[float], ratio: float) -> float | None:
    """最近邻百分位；空样本返回 None（与报表零分母 null 口径一致）。"""
    if not samples:
        return None
    ordered = sorted(samples)
    index = min(len(ordered) - 1, max(0, round(ratio * (len(ordered) - 1))))
    return ordered[index]


def batch_schedule(rate_per_second: int, seconds: int, batch_size: int) -> Iterator[list[int]]:
    """按秒产出该秒的批次条数列表（批次内并发一条请求）。

    稳态 10/s、批上限 100 → 每秒 [10]；突发 100/s、批上限 30 → 每秒 [30,30,30,10]。
    """
    for _ in range(seconds):
        remaining = rate_per_second
        batches: list[int] = []
        while remaining > 0:
            size = min(batch_size, remaining)
            batches.append(size)
            remaining -= size
        yield batches


def alert_payload(
    fingerprint: str, *, firing: bool, starts_at: str, ends_at: str
) -> dict[str, Any]:
    labels = {
        "alertname": "BenchLoad",
        "platform_source_id": SOURCE_ID,
        "severity": "P3",
        "instance": fingerprint,
    }
    body: dict[str, Any] = {
        "status": "firing" if firing else "resolved",
        "labels": labels,
        "annotations": {"summary": "synthetic capacity load"},
        "startsAt": starts_at,
        "endsAt": "0001-01-01T00:00:00Z" if firing else ends_at,
        "fingerprint": fingerprint,
    }
    return body


def reset_schema(url: str) -> None:
    engine = sa.create_engine(url, poolclass=NullPool)
    with engine.begin() as conn:
        conn.execute(sa.text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(sa.text("CREATE SCHEMA public"))
        conn.execute(sa.text("GRANT ALL ON SCHEMA public TO public"))
    engine.dispose()


def migrate(url: str) -> None:
    import os

    env = os.environ.copy()
    env["OPSPULSE_DATABASE_URL"] = url
    env["OPSPULSE_APP_ENV"] = "test"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def prepare(
    database_url: str, settings: Settings, resource_total: int, *, fresh: bool = True
) -> dict[str, Any]:
    """种子：管理员、业务域、Prom/AM 链、资源。全部走生产服务函数。

    fresh=False 供 resume 复用已种子库（跳过 schema 重置与迁移）。
    """
    if fresh:
        reset_schema(database_url)
        migrate(database_url)
    engine = sa.create_engine(database_url, poolclass=NullPool)
    admin_id = bootstrap_admin(
        engine,
        username="root.admin",
        display_name="基准管理员",
        password=BENCH_PASSWORD,
        request_id=uuid4(),
    )
    with engine.connect() as conn:
        caller = load_principal(conn, admin_id)
    assert caller is not None, "引导管理员后必须可加载 Principal"
    scope = create_scope(engine, caller, code=SCOPE_CODE, name="容量基准域", request_id=uuid4())
    scope_id = UUID(str(scope["id"]))
    # 业务域权限：admin 全局权限不含业务域授权（先例 test_alertmanager_webhook._operator）。
    from app.domains.identity.repository import list_role_ids
    from app.domains.identity.service import create_role, set_user_roles

    bench_role = create_role(
        engine,
        caller,
        code="bench.ops",
        name="基准操作",
        permission_codes=[
            "integration.manage",
            "settings.manage",
            "resource.manage",
            "dashboard.read",
            "report.read",
            "alert.read",
            "job.replay",
        ],
        scope_ids=[scope_id],
        request_id=uuid4(),
    )
    with engine.connect() as conn:
        user_version = int(
            conn.execute(
                sa.text("SELECT version FROM users WHERE id = :id"), {"id": admin_id}
            ).scalar_one()
        )
        existing_roles = list_role_ids(conn, admin_id)
    set_user_roles(
        engine,
        caller,
        user_id=admin_id,
        version=user_version,
        role_ids=[UUID(bench_role["id"]), *existing_roles],
        request_id=uuid4(),
    )
    with engine.connect() as conn:
        caller = load_principal(conn, admin_id)
    assert caller is not None
    prom = create_integration(
        engine,
        settings,
        caller,
        _StubProbe(),
        scope_id=scope_id,
        logical_source_id=SOURCE_ID,
        name="bench-prom",
        query_endpoint="https://10.14.0.14:19090",
        credential_ref=None,
        scrape_interval_seconds=15,
        request_id=uuid4(),
    )
    am = create_alertmanager(
        engine,
        settings,
        caller,
        _StubProbe(),
        scope_id=scope_id,
        name="bench-am",
        api_endpoint="https://10.14.0.14:19093",
        credential_ref="secret://bench/am-credential",
        request_id=uuid4(),
    )
    bind_prometheus(
        engine,
        caller,
        am_id=UUID(str(am["id"])),
        version=int(am["version"]),
        prom_ids=[UUID(str(prom["id"]))],
        request_id=uuid4(),
    )
    started = time.monotonic()
    for index in range(resource_total):
        create_resource(
            engine,
            caller,
            scope_id=scope_id,
            name=f"bench-node-{index:04d}",
            resource_type="host",
            ip=None,
            owner_id=None,
            environment="synthetic",
            enabled=True,
            target_id=None,
            request_id=uuid4(),
        )
    engine.dispose()
    return {
        "scope_id": str(scope_id),
        "am_id": str(am["id"]),
        "webhook_token": am["token_once"],
        "resource_seed_seconds": round(time.monotonic() - started, 3),
    }


def post_batch(
    client: httpx.Client,
    base_url: str,
    am_id: str,
    token: str,
    fingerprints: list[str],
    *,
    firing: bool,
    started_at: datetime,
) -> float:
    """一次 HTTP 注入批次，返回耗时秒。失败抛 httpx.HTTPError。"""
    prefix = started_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    body = {
        "version": "4",
        "alerts": [
            alert_payload(
                fingerprint,
                firing=firing,
                starts_at=prefix,
                ends_at=(started_at + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
            for fingerprint in fingerprints
        ],
    }
    started = time.monotonic()
    response = client.post(
        f"{base_url}/api/v1/integrations/alertmanager/{am_id}/webhook",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
    )
    elapsed = time.monotonic() - started
    response.raise_for_status()
    return elapsed


def login_session(base_url: str) -> httpx.Client:
    """读负载会话：CSRF→登录，复用 cookie。"""
    client = httpx.Client(base_url=base_url, timeout=10.0, headers=ORIGIN)
    csrf = client.get("/api/v1/auth/csrf")
    csrf.raise_for_status()
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "root.admin", "password": BENCH_PASSWORD},
        headers={**ORIGIN, "X-CSRF-Token": csrf.json()["csrf_token"]},
    )
    login.raise_for_status()
    return client


class ReadSampler:
    """并发读采样：dashboard summary + reports alerts。"""

    def __init__(self, client: httpx.Client, scope_id: str, readers: int) -> None:
        self._client = client
        self._scope_id = scope_id
        self._readers = readers
        self._lock = threading.Lock()
        self.latencies: list[float] = []
        self.errors = 0

    def sample_once(self, window_start: str, window_end: str) -> None:
        started = time.monotonic()
        try:
            summary = self._client.get(f"/api/v1/dashboard/summary?scope_id={self._scope_id}")
            summary.raise_for_status()
            report = self._client.get(
                f"/api/v1/reports/alerts?scope_id={self._scope_id}"
                f"&start={window_start}&end={window_end}"
            )
            report.raise_for_status()
        except Exception:
            with self._lock:
                self.errors += 1
            return
        with self._lock:
            self.latencies.append(time.monotonic() - started)

    def start(self, window_start: str, window_end: str) -> threading.Event:
        stop = threading.Event()

        def _loop() -> None:
            while not stop.is_set():
                self.sample_once(window_start, window_end)
                time.sleep(0.05)

        threads = [threading.Thread(target=_loop, daemon=True) for _ in range(self._readers)]
        for thread in threads:
            thread.start()
        return stop

    def summary(self) -> dict[str, Any]:
        return {
            "count": len(self.latencies),
            "errors": self.errors,
            "p50_ms": _ms(percentile(self.latencies, 0.50)),
            "p95_ms": _ms(percentile(self.latencies, 0.95)),
            "p99_ms": _ms(percentile(self.latencies, 0.99)),
        }


def _ms(seconds: float | None) -> float | None:
    return None if seconds is None else round(seconds * 1000, 1)


def run_phase(
    client: httpx.Client,
    base_url: str,
    am_id: str,
    token: str,
    *,
    label: str,
    rate_per_second: int,
    seconds: int,
    batch_size: int,
    sampler: ReadSampler | None,
    window_start: str,
    window_end: str,
) -> dict[str, Any]:
    stop = sampler.start(window_start, window_end) if sampler is not None else None
    latencies: list[float] = []
    alerts_total = 0
    failures = 0
    started = time.monotonic()
    for second_batches in batch_schedule(rate_per_second, seconds, batch_size):
        second_started = time.monotonic()
        for size in second_batches:
            fingerprints = [f"bench-{label}-{alerts_total + offset}" for offset in range(size)]
            try:
                latencies.append(
                    post_batch(
                        client,
                        base_url,
                        am_id,
                        token,
                        fingerprints,
                        firing=True,
                        started_at=datetime.now(UTC),
                    )
                )
                alerts_total += size
            except Exception:
                failures += 1
        # 按秒节流：扣除本秒已耗时间，保持目标速率。
        remainder = 1.0 - (time.monotonic() - second_started)
        if remainder > 0:
            time.sleep(remainder)
    elapsed = time.monotonic() - started
    if stop is not None:
        stop.set()
        # 静默窗口覆盖读 P99（候选门 3s，实测 3.7s），避免在途样本漏计。
        time.sleep(5.0)
    return {
        "phase": label,
        "rate_target_per_second": rate_per_second,
        "seconds": seconds,
        "alerts_posted": alerts_total,
        "batch_failures": failures,
        "elapsed_seconds": round(elapsed, 3),
        "achieved_per_second": round(alerts_total / elapsed, 2) if elapsed else None,
        "ingest_p50_ms": _ms(percentile(latencies, 0.50)),
        "ingest_p95_ms": _ms(percentile(latencies, 0.95)),
        "ingest_p99_ms": _ms(percentile(latencies, 0.99)),
    }


def raw_pending(engine: sa.Engine) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                sa.text("SELECT count(*) FROM raw_alerts WHERE processed_at IS NULL")
            ).scalar_one()
        )


def drain(url: str, settings: Settings, *, timeout_seconds: int) -> dict[str, Any]:
    """内联排空：与 worker tick 同款处理函数，测 DB 侧吞吐。"""
    from app.domains.alert.service import process_available
    from app.domains.notification.delivery import process as deliver

    engine = sa.create_engine(url, poolclass=NullPool)
    try:
        started = time.monotonic()
        ticks = 0
        initial = raw_pending(engine)
        while time.monotonic() - started < timeout_seconds:
            if raw_pending(engine) == 0:
                break
            process_available(engine)
            deliver(engine)
            ticks += 1
        elapsed = time.monotonic() - started
        remaining = raw_pending(engine)
    finally:
        engine.dispose()
    return {
        "initial_pending": initial,
        "remaining_pending": remaining,
        "ticks": ticks,
        "elapsed_seconds": round(elapsed, 3),
        "throughput_per_second": round((initial - remaining) / elapsed, 1) if elapsed else None,
        "timeout_reached": remaining > 0,
    }


def db_growth(url: str) -> dict[str, Any]:
    engine = sa.create_engine(url, poolclass=NullPool)
    counts: dict[str, int] = {}
    try:
        with engine.connect() as conn:
            for table in TABLES_FOR_GROWTH:
                exists = conn.execute(
                    sa.text("SELECT to_regclass(:name) IS NOT NULL"), {"name": f"public.{table}"}
                ).scalar_one()
                if exists:
                    counts[table] = int(
                        conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()
                    )
            total_bytes = int(
                conn.execute(
                    sa.text(
                        "SELECT coalesce(sum(pg_total_relation_size(quote_ident(t))), 0) "
                        "FROM unnest(CAST(:tables AS text[])) AS t"
                    ),
                    {"tables": list(TABLES_FOR_GROWTH)},
                ).scalar_one()
            )
    finally:
        engine.dispose()
    return {"row_counts": counts, "total_bytes": total_bytes}


def history_phase(
    database_url: str,
    settings: Settings,
    am_id: str,
    token: str,
    *,
    pairs: int,
    batch_size: int,
) -> dict[str, Any]:
    """历史事件种子：firing→resolved 成对内联注入（不走 HTTP，测种子吞吐）。"""
    engine = sa.create_engine(database_url, poolclass=NullPool)
    authorization = f"Bearer {token}"
    target_id = am_id if isinstance(am_id, UUID) else UUID(str(am_id))
    now = datetime.now(UTC)
    posted = 0
    started = time.monotonic()
    for offset in range(0, pairs, batch_size):
        batch: list[dict[str, Any]] = []
        for index in range(offset, min(offset + batch_size, pairs)):
            firing = alert_payload(
                f"bench-hist-{index}",
                firing=True,
                starts_at=(now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                ends_at="0001-01-01T00:00:00Z",
            )
            resolved = alert_payload(
                f"bench-hist-{index}",
                firing=False,
                starts_at=(now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                ends_at=(now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
            batch.extend([firing, resolved])
        ingest_webhook(
            engine,
            settings,
            am_id=target_id,
            authorization=authorization,
            body=json.dumps({"version": "4", "alerts": batch}).encode(),
            request_id=uuid4(),
        )
        posted += len(batch)
    elapsed = time.monotonic() - started
    engine.dispose()
    return {
        "raw_rows_ingested": posted,
        "elapsed_seconds": round(elapsed, 3),
        "seed_per_second": round(posted / elapsed, 1) if elapsed else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpsPulse 合成容量基准（候选方法学）")
    parser.add_argument("--database", default="opspulse_bench")
    parser.add_argument(
        "--admin-base", default="postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:5432"
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--resources", type=int, default=1000)
    parser.add_argument("--history-pairs", type=int, default=50000)
    parser.add_argument("--steady-rate", type=int, default=10)
    parser.add_argument("--steady-seconds", type=int, default=60)
    parser.add_argument("--burst-rate", type=int, default=100)
    parser.add_argument("--burst-seconds", type=int, default=60)
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--drain-timeout", type=int, default=900)
    parser.add_argument("--readers", type=int, default=20)
    parser.add_argument("--state", default="/tmp/capacity-state.json")
    parser.add_argument("--resume", default=None, help="从 setup 状态文件继续负载阶段")
    parser.add_argument("--stop-after", choices=("setup", "history", "all"), default="all")
    parser.add_argument("--output", default="/tmp/capacity-report.json")
    args = parser.parse_args(argv)

    database_url = f"{args.admin_base.rstrip('/')}/{args.database}"
    settings = build_settings(database_url)
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "database": args.database,
        "base_url": args.base_url,
        "candidate_curve": {
            "resources": args.resources,
            "history_pairs": args.history_pairs,
            "steady_rate": args.steady_rate,
            "burst_rate": args.burst_rate,
            "burst_seconds": args.burst_seconds,
        },
        "disclaimer": "候选基线方法学验证；本机合成结果不得外推为生产容量结论（D10 未批准）。",
    }

    resume = args.resume is not None
    if resume:
        # 复用已种子库：token/am/scope 取自状态文件，不再触碰引导（bootstrap 拒绝重复引导）。
        state = json.loads(Path(args.resume).read_text(encoding="utf-8"))
        report["setup"] = {**state["setup"], "resumed": True}
        token = state["setup"]["webhook_token"]
        am_id = state["setup"]["am_id"]
        scope_id = state["setup"]["scope_id"]
    else:
        started = time.monotonic()
        seeded = prepare(database_url, settings, args.resources)
        # 报告不含 webhook_token（--output 用户可控）；token 仅入本机状态文件。
        token = seeded["webhook_token"]
        report["setup"] = {key: value for key, value in seeded.items() if key != "webhook_token"}
        report["setup"]["total_seconds"] = round(time.monotonic() - started, 3)
        am_id = report["setup"]["am_id"]
        scope_id = report["setup"]["scope_id"]
        Path(args.state).write_text(
            json.dumps(
                {
                    "setup": seeded,
                    "candidate": {
                        "resources": args.resources,
                        "history_pairs": args.history_pairs,
                        "batch_size": args.batch_size,
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"setup 完成，状态已写入 {args.state}；重启 API 后用 --resume 继续负载阶段")
        if args.stop_after == "setup":
            return 0

    if not resume:
        started = time.monotonic()
        report["history"] = history_phase(
            database_url,
            settings,
            am_id,
            token,
            pairs=args.history_pairs,
            batch_size=args.batch_size,
        )
        report["history"]["drain"] = drain(
            database_url, settings, timeout_seconds=args.drain_timeout
        )
        report["history"]["total_seconds"] = round(time.monotonic() - started, 3)
        if args.stop_after == "history":
            print("history 种子与排空完成；重启 API 后用 --resume 继续负载阶段")
            return 0

    session = login_session(args.base_url)
    sampler = ReadSampler(session, scope_id, args.readers)
    now = datetime.now(UTC)
    window_start = (now - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    window_end = (now + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    ingest_client = httpx.Client(timeout=30.0)
    report["steady"] = run_phase(
        ingest_client,
        args.base_url,
        am_id,
        token,
        label="steady",
        rate_per_second=args.steady_rate,
        seconds=args.steady_seconds,
        batch_size=args.batch_size,
        sampler=sampler,
        window_start=window_start,
        window_end=window_end,
    )
    report["burst"] = run_phase(
        ingest_client,
        args.base_url,
        am_id,
        token,
        label="burst",
        rate_per_second=args.burst_rate,
        seconds=args.burst_seconds,
        batch_size=args.batch_size,
        sampler=sampler,
        window_start=window_start,
        window_end=window_end,
    )
    report["reads"] = sampler.summary()
    report["drain_after_burst"] = drain(database_url, settings, timeout_seconds=args.drain_timeout)
    report["db_growth"] = db_growth(database_url)
    ingest_client.close()
    session.close()

    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tail = {key: report[key] for key in ("steady", "burst", "reads", "drain_after_burst")}
    print(json.dumps(tail, ensure_ascii=False, indent=2))
    print(f"完整报告已写入 {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
