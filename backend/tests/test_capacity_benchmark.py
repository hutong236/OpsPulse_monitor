"""合成容量基准工具单元测试（S8-03 Phase 1）。

纯函数全覆盖；种子-注入-排空-增长统计走真实 PG16 小规模冒烟。
全量候选曲线（1000 资源/10 万历史/突发 60s）不在 CI 运行，见 docs/acceptance 证据。
"""

from __future__ import annotations

import pytest
from scripts.capacity_benchmark import (
    TABLES_FOR_GROWTH,
    ReadSampler,
    _StubProbe,
    alert_payload,
    batch_schedule,
    build_settings,
    db_growth,
    drain,
    history_phase,
    percentile,
    prepare,
)


def test_percentile_empty_is_none() -> None:
    assert percentile([], 0.95) is None


def test_percentile_single_and_boundaries() -> None:
    assert percentile([7.0], 0.0) == 7.0
    assert percentile([7.0], 0.95) == 7.0
    samples = [float(value) for value in range(1, 21)]
    assert percentile(samples, 0.0) == 1.0
    assert percentile(samples, 1.0) == 20.0
    # 最近邻口径：p50 落在中位附近元素，p95 落在第 19 个样本。
    assert percentile(samples, 0.50) in (10.0, 11.0)
    assert percentile(samples, 0.95) == 19.0


def test_batch_schedule_exact_and_remainder() -> None:
    assert list(batch_schedule(10, 60, 100)) == [[10]] * 60
    assert list(batch_schedule(100, 60, 100)) == [[100]] * 60
    assert list(batch_schedule(25, 2, 100)) == [[25], [25]]
    assert list(batch_schedule(100, 1, 30)) == [[30, 30, 30, 10]]
    assert list(batch_schedule(0, 5, 100)) == [[]] * 5


def test_alert_payload_firing_vs_resolved() -> None:
    firing = alert_payload("fp-1", firing=True, starts_at="2026-12-20T00:00:00Z", ends_at="x")
    assert firing["status"] == "firing"
    assert firing["endsAt"] == "0001-01-01T00:00:00Z"
    assert firing["labels"]["platform_source_id"] == "bench.source01"
    assert firing["fingerprint"] == "fp-1"
    resolved = alert_payload("fp-2", firing=False, starts_at="s", ends_at="2026-12-20T01:00:00Z")
    assert resolved["status"] == "resolved"
    assert resolved["endsAt"] == "2026-12-20T01:00:00Z"


def test_stub_probe_returns_ok() -> None:
    response = _StubProbe().request(object(), "GET", "/-/healthy", ca_file=None, timeout=2)
    assert response.status == 200
    assert response.error_code is None


def test_build_settings_binds_bench_database() -> None:
    settings = build_settings("postgresql+psycopg://u:p@127.0.0.1:5432/opspulse_bench")
    assert settings.database_url.endswith("opspulse_bench")
    assert settings.app_env == "test"


def test_growth_tables_are_declared() -> None:
    assert TABLES_FOR_GROWTH == (
        "webhook_batches",
        "raw_alerts",
        "alert_identities",
        "alert_events",
    )


@pytest.fixture()
def bench_settings(migrate_database_url: str):
    return build_settings(migrate_database_url)


def test_prepare_ingest_drain_growth_smoke(migrate_database_url: str, bench_settings) -> None:
    """小规模全链冒烟：种子→内联注入→排空→增长统计（真实 PG16）。"""
    seeded = prepare(migrate_database_url, bench_settings, resource_total=2)
    assert seeded["am_id"]
    assert seeded["webhook_token"]
    history = history_phase(
        migrate_database_url,
        bench_settings,
        seeded["am_id"],
        seeded["webhook_token"],
        pairs=2,
        batch_size=4,
    )
    assert history["raw_rows_ingested"] == 4

    drain_report = drain(migrate_database_url, bench_settings, timeout_seconds=120)
    assert drain_report["initial_pending"] == 4
    assert drain_report["remaining_pending"] == 0
    assert drain_report["timeout_reached"] is False

    growth = db_growth(migrate_database_url)
    assert growth["row_counts"]["webhook_batches"] >= 1
    assert growth["row_counts"]["raw_alerts"] >= 4
    assert growth["row_counts"]["alert_identities"] >= 2
    assert growth["total_bytes"] > 0


def test_read_sampler_summary_shape_and_error_path() -> None:
    """ReadSampler.summary() 键结构与错误计数（acceptance 证据表 reads 段口径）。"""

    class _FailingClient:
        def get(self, url: str):  # noqa: ARG002 - 模拟 403/网络失败路径
            raise RuntimeError("403 FORBIDDEN")

    sampler = ReadSampler(_FailingClient(), "00000000-0000-4000-8000-000000000001", 1)
    sampler.sample_once("2026-12-20T00:00:00Z", "2026-12-20T01:00:00Z")
    summary = sampler.summary()
    assert set(summary) == {"count", "errors", "p50_ms", "p95_ms", "p99_ms"}
    assert summary["count"] == 0
    assert summary["errors"] == 1
    assert summary["p95_ms"] is None
