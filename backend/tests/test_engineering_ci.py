from __future__ import annotations

import subprocess
import sys

from tests.conftest import BACKEND

ROOT = BACKEND.parent


def _run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, script, *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
    )


def test_secret_scan_self_test_blocks_formats() -> None:
    result = _run("scripts/scan_secrets.py", "--self-test")
    assert result.returncode == 0, result.stderr
    assert "secret scan ok" in result.stdout


def test_python_audit_policy_self_test() -> None:
    result = _run("scripts/check_python_audit.py", "--self-test-only")
    assert result.returncode == 0, result.stderr
    assert "python audit self-test ok" in result.stdout


def test_python_license_snapshot_matches_installed_metadata() -> None:
    result = _run("scripts/check_python_licenses.py", "--self-test")
    assert result.returncode == 0, result.stderr
    assert "pending=psycopg,psycopg-binary" in result.stdout
    assert "已批准" not in result.stdout


def test_engineering_workflow_is_least_privilege() -> None:
    text = (ROOT / ".github" / "workflows" / "engineering.yml").read_text(encoding="utf-8")
    assert "permissions:\n  contents: read\n" in text
    assert "contents: write" not in text
    assert "pull-requests:" not in text
    assert "id-token:" not in text
    assert "actions: write" not in text
    assert "secrets." not in text
    assert "|| true" not in text
    assert "ubuntu-24.04" in text
    assert "postgres:16" in text
    assert "pg_isready -U opspulse -d opspulse" in text
    assert 'python-version: "3.12"' in text
    assert 'node-version: "22.24.0"' in text
    assert "make ci-backend" in text
    assert "make ci-frontend" in text
    assert "make ci-supply-chain" in text
    assert "persist-credentials: false" in text
    install = (ROOT / "scripts" / "install-uv.sh").read_text(encoding="utf-8")
    assert "0.13.17" in install
    assert "aed32e5d7f83da8d91dc5cd266791282eb2c4d0393ae825d26786d1cf72ac55c" in install


def test_prototype_workflow_remains_independent() -> None:
    text = (ROOT / ".github" / "workflows" / "prototype-ux.yml").read_text(encoding="utf-8")
    assert "Prototype UX browser regression" in text
    assert "contents: read" in text
    assert "prototype/uat/browser/test_browser.py" in text
    assert "ubuntu-24.04" in text
    assert "engineering.yml" not in text
