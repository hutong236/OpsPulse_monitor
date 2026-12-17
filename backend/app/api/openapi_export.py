"""生成与运行环境无关的 OpenAPI 文档。"""

from __future__ import annotations

import json

from app.core.config import Settings
from app.main import create_app


def render_openapi() -> str:
    settings = Settings(
        app_env="local",
        log_level="INFO",
        database_url=None,
        expose_docs=False,
        business_tz="Asia/Shanghai",
        api_host="127.0.0.1",
        api_port=8000,
        worker_tick_seconds=1,
        db_connect_timeout_seconds=2,
    )
    application = create_app(settings)
    schema = application.openapi()
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
