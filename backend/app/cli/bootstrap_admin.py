"""初始化第一个管理员。口令只来自环境变量或标准输入，代码里没有默认口令。"""

from __future__ import annotations

import argparse
import os
import sys
from uuid import uuid4

from app.core.config import get_settings
from app.core.db import create_db_engine
from app.core.failures import AppError
from app.domains.identity.service import bootstrap_admin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opspulse-bootstrap")
    parser.add_argument("--username", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args(argv)
    if args.password_stdin:
        password = sys.stdin.readline()
        if password.endswith("\n"):
            password = password[:-1]
    else:
        password = os.environ.get("OPSPULSE_BOOTSTRAP_PASSWORD", "")
    if password == "":
        sys.stderr.write("需要通过 OPSPULSE_BOOTSTRAP_PASSWORD 或 --password-stdin 提供口令\n")
        return 2
    settings = get_settings()
    if not settings.database_url:
        sys.stderr.write("OPSPULSE_DATABASE_URL 未设置\n")
        return 2
    engine = create_db_engine(settings)
    if engine is None:
        sys.stderr.write("OPSPULSE_DATABASE_URL 未设置\n")
        return 2
    try:
        user_id = bootstrap_admin(
            engine,
            username=args.username,
            display_name=args.display_name,
            password=password,
            request_id=uuid4(),
        )
    except AppError as exc:
        sys.stderr.write(f"{exc.message or exc.code}\n")
        return 3 if exc.status_code == 409 else 2
    finally:
        engine.dispose()
    sys.stdout.write(f"user_id={user_id}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
