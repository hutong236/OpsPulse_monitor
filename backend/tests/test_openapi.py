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


def test_openapi_contains_only_health_paths() -> None:
    app = create_app(Settings(database_url=None, expose_docs=False, app_env="local"))
    schema = app.openapi()
    assert schema["openapi"].startswith("3.")
    assert set(schema["paths"]) == {"/health/live", "/health/ready"}
    assert schema["info"]["version"] == "0.1.0"
    assert schema["servers"] == [{"url": "http://127.0.0.1:8000", "description": "local"}]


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
