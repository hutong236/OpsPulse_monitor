"""Worker 循环。每个 tick 处理到期的 raw，停止时只结束循环。"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

logger = logging.getLogger("opspulse.worker")


class WorkerRuntime:
    def __init__(self, *, tick_seconds: float, process: Callable[[], None] | None = None) -> None:
        self.tick_seconds = tick_seconds
        self._process = process
        self._stop = threading.Event()

    def request_stop(self) -> None:
        self._stop.set()

    def run(self, *, max_ticks: int | None = None) -> int:
        logger.info("worker_started")
        ticks = 0
        try:
            while not self._stop.is_set():
                if self._process is not None:
                    self._process()
                ticks += 1
                if max_ticks is not None and ticks >= max_ticks:
                    break
                if self._stop.wait(self.tick_seconds):
                    break
        finally:
            logger.info("worker_stopped")
        return 0
