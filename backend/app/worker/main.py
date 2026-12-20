"""独立 Worker 进程。与 API 不共享连接池。"""

from __future__ import annotations

import argparse
import logging
import signal

from app.core.config import get_settings
from app.core.db import create_db_engine
from app.core.health import check_ready
from app.core.logging import configure_logging
from app.core.paths import alembic_ini
from app.domains.alert.service import process_available
from app.domains.integration.probe import RealTlsProbe
from app.domains.maintenance import reconcile as reconcile_maintenance
from app.domains.notification.delivery import consume_pending_intents
from app.domains.notification.delivery import process as deliver
from app.domains.rule.release_service import reconcile_pending
from app.worker.runtime import WorkerRuntime

logger = logging.getLogger("opspulse.worker")


def database_status() -> str:
    settings = get_settings()
    engine = create_db_engine(settings, pool_size=1)
    try:
        report = check_ready(engine, alembic_ini())
        return report.status
    except Exception as exc:
        logger.warning("worker_database_check_failed error_type=%s", type(exc).__name__)
        return "unavailable"
    finally:
        if engine is not None:
            engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opspulse-worker")
    parser.add_argument("--check", action="store_true", help="检查数据库与 schema 后退出")
    parser.add_argument("--max-ticks", type=int, default=None)
    args = parser.parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    if args.check:
        return 0 if database_status() == "ok" else 1
    engine = create_db_engine(settings, pool_size=1)

    def _tick() -> None:
        if engine is None:
            return
        # 各阶段独立隔离：单一阶段失败不阻断后续（通知消费排在告警处理之后、
        # reconcile 之前——UAT 环境曾因 reconcile 异常吞掉整轮消费）。
        try:
            process_available(engine)
        except Exception as exc:
            logger.warning("worker_alert_process_failed error_type=%s", type(exc).__name__)
        try:
            consume_pending_intents(engine)
        except Exception as exc:
            logger.warning("worker_intent_consume_failed error_type=%s", type(exc).__name__)
        try:
            reconcile_pending(engine, settings, RealTlsProbe())
            reconcile_maintenance(engine, settings, RealTlsProbe())
        except Exception as exc:
            logger.warning("worker_reconcile_failed error_type=%s", type(exc).__name__)

        try:
            deliver(engine)
        except Exception as exc:
            logger.warning("inbox_tick_failed error_type=%s", type(exc).__name__)

    runtime = WorkerRuntime(tick_seconds=settings.worker_tick_seconds, process=_tick)

    def _handle(signum: int, _frame: object) -> None:
        logger.info("worker_signal signal=%s", signum)
        runtime.request_stop()

    signal.signal(signal.SIGTERM, _handle)
    signal.signal(signal.SIGINT, _handle)
    logger.info("worker_database_check status=%s", database_status())
    try:
        return runtime.run(max_ticks=args.max_ticks)
    finally:
        if engine is not None:
            engine.dispose()


def console() -> None:
    raise SystemExit(main())
