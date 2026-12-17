"""Worker 循环。当前没有任务表，停止时只结束循环。"""

from __future__ import annotations

import logging
import threading

logger = logging.getLogger("opspulse.worker")


class WorkerRuntime:
    def __init__(self, *, tick_seconds: float) -> None:
        self.tick_seconds = tick_seconds
        self._stop = threading.Event()

    def request_stop(self) -> None:
        self._stop.set()

    def run(self, *, max_ticks: int | None = None) -> int:
        logger.info("worker_started")
        ticks = 0
        try:
            while not self._stop.is_set():
                ticks += 1
                if max_ticks is not None and ticks >= max_ticks:
                    break
                if self._stop.wait(self.tick_seconds):
                    break
        finally:
            logger.info("worker_stopped")
        return 0
