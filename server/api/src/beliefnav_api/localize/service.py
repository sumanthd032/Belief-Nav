"""The localization queue (docs/06 §3.2, priority handling): one worker
owns the GPU; COLD and ACTIVE requests go before NORMAL ones, and a NORMAL
request still waiting is replaced by a newer NORMAL request of the same
device (only the latest is processed)."""

from __future__ import annotations

import itertools
import threading
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any

from beliefnav_core.schemas import api


class Superseded(Exception):
    """A NORMAL request replaced by a newer one of the same device."""


@dataclass(order=True)
class _Job:
    rank: int
    seq: int
    device: str = field(compare=False)
    priority: api.Priority = field(compare=False)
    work: Callable[[], Any] = field(compare=False)
    future: Future = field(compare=False)


class LocalizeQueue:
    def __init__(self) -> None:
        self._jobs: list[_Job] = []
        self._seq = itertools.count()
        self._cv = threading.Condition()
        self._stop = False
        self._worker = threading.Thread(target=self._run, name="localize", daemon=True)
        self._worker.start()

    def submit(
        self, device: str, priority: api.Priority, work: Callable[[], Any]
    ) -> Future:
        fut: Future = Future()
        rank = 1 if priority == api.Priority.NORMAL else 0
        with self._cv:
            if priority == api.Priority.NORMAL:
                for j in [
                    j
                    for j in self._jobs
                    if j.device == device and j.priority == api.Priority.NORMAL
                ]:
                    self._jobs.remove(j)
                    j.future.set_exception(Superseded(device))
            self._jobs.append(_Job(rank, next(self._seq), device, priority, work, fut))
            self._jobs.sort()
            self._cv.notify()
        return fut

    def waiting(self) -> int:
        with self._cv:
            return len(self._jobs)

    def close(self) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify()

    def _run(self) -> None:
        while True:
            with self._cv:
                while not self._jobs and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                job = self._jobs.pop(0)
            if not job.future.set_running_or_notify_cancel():
                continue
            try:
                job.future.set_result(job.work())
            except BaseException as e:  # reported to the caller
                job.future.set_exception(e)
