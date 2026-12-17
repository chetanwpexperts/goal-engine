"""Retraining off the request path. No AI.

The first model of each brain is trained before the first visitor (app/services/runtime.py). After that, when people
have taught a brain something new, the new model is trained on a background thread while every request keeps answering
with the model it already has, so nobody waits for training. One training at a time per brain; if it fails, the old
model simply stays in use and the next request tries again.
"""

import logging
import threading
from collections.abc import Callable

logger = logging.getLogger(__name__)


class Retrainer:
    def __init__(self, name: str):
        self.name = name
        self._guard = threading.Lock()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self, job: Callable[[], None]) -> bool:
        """Run job() on a background thread unless this brain is already training. True when it started."""
        with self._guard:
            if self.running:
                return False
            self._thread = threading.Thread(target=self._run, args=(job,), name=f"retrain-{self.name}", daemon=True)
            self._thread.start()
            return True

    def _run(self, job: Callable[[], None]) -> None:
        try:
            job()
        except Exception:  # noqa: BLE001 - a failed retrain must never take the current model away
            logger.warning("Background retraining of %s failed; the current model stays in use", self.name, exc_info=True)

    def wait(self, timeout: float | None = None) -> None:
        """For tests and shutdown: let a running retrain finish."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
