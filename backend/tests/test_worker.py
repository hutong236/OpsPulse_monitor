from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

from tests.conftest import BACKEND

from app.worker.runtime import WorkerRuntime


def test_runtime_stops_before_loop() -> None:
    runtime = WorkerRuntime(tick_seconds=30)
    runtime.request_stop()
    assert runtime.run() == 0


def test_runtime_max_ticks_returns() -> None:
    assert WorkerRuntime(tick_seconds=30).run(max_ticks=1) == 0


def test_worker_check_against_real_postgres(migrated_database_url: str) -> None:
    env = _env(migrated_database_url)
    result = subprocess.run(
        [sys.executable, "-m", "app.worker", "--check"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "opspulse_dev_only" not in result.stdout + result.stderr


def test_worker_check_fails_when_database_missing(migrate_database_url: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "app.worker", "--check"],
        cwd=BACKEND,
        env=_env(migrate_database_url),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1


def test_worker_process_stops_on_sigterm(migrated_database_url: str) -> None:
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.worker"],
        cwd=BACKEND,
        env=_env(migrated_database_url),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert proc.stdout is not None
    output = ""
    deadline = time.time() + 10
    while "worker_started" not in output:
        if time.time() > deadline:
            proc.kill()
            raise AssertionError(output)
        line = proc.stdout.readline()
        if line == "":
            break
        output += line
    proc.send_signal(signal.SIGTERM)
    rest = proc.stdout.read()
    code = proc.wait(timeout=5)
    output += rest
    assert code == 0, output
    assert "worker_stopped" in output
    assert "worker_signal" in output


def _env(url: str) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND)
    env["OPSPULSE_APP_ENV"] = "test"
    env["OPSPULSE_LOG_LEVEL"] = "INFO"
    env["OPSPULSE_DATABASE_URL"] = url
    env["OPSPULSE_WORKER_TICK_SECONDS"] = "0.2"
    env["OPSPULSE_EXPOSE_DOCS"] = "false"
    return env
