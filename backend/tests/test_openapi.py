from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tests.conftest import BACKEND

from app.api.openapi_export import render_openapi
from app.core.config import Settings
from app.main import create_app

ARTIFACT = BACKEND / "openapi" / "openapi.json"


def test_openapi_repeat_is_byte_stable() -> None:
    assert render_openapi() == render_openapi()


def test_openapi_contains_health_and_identity_paths() -> None:
    app = create_app(Settings(database_url=None, expose_docs=False, app_env="local"))
    schema = app.openapi()
    assert schema["openapi"].startswith("3.")
    assert set(schema["paths"]) == {
        "/health/live",
        "/health/ready",
        "/api/v1/auth/csrf",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/admin/users",
        "/api/v1/admin/users/{user_id}",
        "/api/v1/admin/users/{user_id}/roles",
        "/api/v1/admin/users/{user_id}/disable",
        "/api/v1/admin/users/{user_id}/password",
        "/api/v1/admin/roles",
        "/api/v1/admin/roles/{role_id}",
        "/api/v1/admin/roles/{role_id}/scopes",
        "/api/v1/admin/scopes",
        "/api/v1/admin/scopes/{scope_id}",
        "/api/v1/admin/audit-logs",
        "/api/v1/admin/audit-logs/{audit_id}",
        "/api/v1/integrations/prometheus",
        "/api/v1/integrations/prometheus/{prom_id}",
        "/api/v1/integrations/prometheus/{prom_id}/check",
        "/api/v1/integrations/prometheus/{prom_id}/publish",
        "/api/v1/integrations/prometheus/{prom_id}/targets",
        "/api/v1/integrations/prometheus/{prom_id}/targets/{target_id}/mappings",
        "/api/v1/integrations/prometheus/{prom_id}/alertmanagers",
        "/api/v1/integrations/alertmanager",
        "/api/v1/integrations/alertmanager/raw/{raw_id}/replay",
        "/api/v1/integrations/alertmanager/{am_id}",
        "/api/v1/integrations/alertmanager/{am_id}/rotate-token",
        "/api/v1/integrations/alertmanager/{am_id}/config-template",
        "/api/v1/integrations/alertmanager/{am_id}/prometheus",
        "/api/v1/integrations/alertmanager/{am_id}/test",
        "/api/v1/integrations/alertmanager/{am_id}/test-receipts",
        "/api/v1/integrations/alertmanager/{am_id}/webhook",
        "/api/v1/resources",
        "/api/v1/resources/refresh",
        "/api/v1/resources/{resource_id}",
        "/api/v1/resources/{resource_id}/metrics",
        "/api/v1/resources/{resource_id}/refresh",
        "/api/v1/contacts",
        "/api/v1/channels",
        "/api/v1/channels/{kind}/test",
        "/api/v1/notification-windows",
        "/api/v1/notification-windows/{window_id}",
        "/api/v1/alerts/{event_id}/notification-preview",
        "/api/v1/inbox",
        "/api/v1/inbox/{message_id}/read",
        "/api/v1/notification-policies",
        "/api/v1/notification-policies/preflight",
        "/api/v1/notification-jobs",
        "/api/v1/notification-jobs/{job_id}/retry",
        "/api/v1/notification-jobs/{job_id}/reconcile",
        "/api/v1/alerts",
        "/api/v1/alerts/manual",
        "/api/v1/alerts/manual/targets",
        "/api/v1/alerts/{event_id}/recover",
        "/api/v1/alerts/quarantine",
        "/api/v1/alerts/{event_id}",
        "/api/v1/alerts/{event_id}/annotations",
        "/api/v1/alerts/{event_id}/members",
        "/api/v1/alerts/{event_id}/claim",
        "/api/v1/alerts/{event_id}/assign",
        "/api/v1/alerts/{event_id}/handover",
        "/api/v1/alerts/{event_id}/notes",
        "/api/v1/alerts/{event_id}/close",
        "/api/v1/alerts/{event_id}/suggestions",
        "/api/v1/alerts/{event_id}/notification-intents",
        "/api/v1/alerts/{event_id}/timeline",
        "/api/v1/rules",
        "/api/v1/rules/preview",
        "/api/v1/rules/{rule_id}",
        "/api/v1/rules/{rule_id}/diff",
        "/api/v1/rules/{rule_id}/publish",
        "/api/v1/rules/{rule_id}/rollback",
        "/api/v1/rules/{rule_id}/releases",
        "/api/v1/rules/{rule_id}/versions",
        "/api/v1/rules/{rule_id}/versions/{version_id}",
        "/api/v1/releases/{release_id}",
        "/api/v1/releases/{release_id}/reconcile",
        "/api/v1/dashboard/summary",
        "/api/v1/reports/alerts",
        "/api/v1/reports/alerts/drilldown",
        "/api/v1/reports/raw-deliveries",
        "/api/v1/topologies",
        "/api/v1/topologies/{graph_id}",
        "/api/v1/topologies/{graph_id}/nodes",
        "/api/v1/topologies/{graph_id}/nodes/{node_id}",
        "/api/v1/topologies/{graph_id}/nodes/{node_id}/resources",
        "/api/v1/topologies/{graph_id}/edges",
        "/api/v1/topologies/{graph_id}/edges/{edge_id}",
        "/api/v1/admin/health",
        "/api/v1/admin/dead-letters",
        "/api/v1/admin/dead-letters/{raw_id}/replay",
        "/api/v1/admin/logs",
        "/api/v1/admin/settings",
        "/api/v1/admin/settings/impact",
        "/api/v1/maintenance-windows",
        "/api/v1/maintenance-windows/preview",
        "/api/v1/maintenance-windows/{window_id}",
        "/api/v1/maintenance-windows/{window_id}/retry",
        "/api/v1/maintenance-windows/{window_id}/end",
        "/api/v1/resource-groups",
        "/api/v1/resource-groups/{group_id}",
        "/api/v1/notification-policies/scoped",
        "/api/v1/notification-policies/{policy_id}",
        "/api/v1/notification-policies/{policy_id}/validate",
        "/api/v1/notification-policies/{policy_id}/enable",
        "/api/v1/notification-policies/{policy_id}/disable",
    }
    assert schema["info"]["version"] == "0.1.0"
    assert schema["servers"] == [{"url": "http://127.0.0.1:8000", "description": "local"}]
    assert "Proposed" in schema["info"]["description"]


def test_checked_in_openapi_matches_generator() -> None:
    generated = render_openapi()
    assert ARTIFACT.is_file()
    assert ARTIFACT.read_text(encoding="utf-8") == generated


def test_export_script_two_processes_match(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND)
    env["OPSPULSE_DATABASE_URL"] = "postgresql+psycopg://opspulse:secret@127.0.0.1:5432/opspulse"
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    for target in (first, second):
        result = subprocess.run(
            [sys.executable, "scripts/export_openapi.py"],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        assert "secret" not in result.stdout + result.stderr
        target.write_bytes(ARTIFACT.read_bytes())
    assert first.read_bytes() == second.read_bytes()
    again = subprocess.run(
        [sys.executable, "scripts/export_openapi.py", "--check"],
        cwd=BACKEND,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert again.returncode == 0


def test_export_check_fails_on_drift() -> None:
    original = ARTIFACT.read_bytes()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND)
    try:
        ARTIFACT.write_bytes(original + b"\n")
        result = subprocess.run(
            [sys.executable, "scripts/export_openapi.py", "--check"],
            cwd=BACKEND,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0
        assert "不一致" in result.stderr
        assert "backend/openapi/openapi.json" in result.stderr
    finally:
        ARTIFACT.write_bytes(original)
