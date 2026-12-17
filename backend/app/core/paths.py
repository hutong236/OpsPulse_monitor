"""定位源码树中的 Alembic 配置。"""

from __future__ import annotations

from pathlib import Path


def backend_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "alembic.ini").is_file() and (parent / "migrations").is_dir():
            return parent
    raise FileNotFoundError("找不到 alembic.ini 与 migrations 目录")


def alembic_ini() -> Path:
    return backend_root() / "alembic.ini"
