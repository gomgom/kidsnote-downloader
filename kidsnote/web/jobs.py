"""오래 걸리는 일(모델 받기·키즈노트 받기·얼굴 찾기·폴더 저장)을 뒤에서 하나씩 처리.

화면은 /api/events(SSE)로 진행 상황을 받습니다. 한 번에 하나씩만 돌아
노트북이 버벅이지 않게 하고, 언제든 멈출 수 있습니다.
"""

from __future__ import annotations

import itertools
import queue
import threading
import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Optional


class Stop(Exception):
    pass


class JobError(Exception):
    """화면에 그대로 보여 줄 오류. action 이 있으면 화면이 그 일을 이어서 한다(예: 'login')."""

    def __init__(self, message: str, action: str = ""):
        super().__init__(message)
        self.action = action


@dataclass
class Job:
    id: int
    kind: str                     # models / download / index / export
    title: str
    child: Optional[str] = None
    state: str = "queued"         # queued / running / done / failed / cancelled
    stage: str = ""
    done: int = 0
    total: int = 0
    eta: Optional[float] = None
    result: dict = field(default_factory=dict)
    error: str = ""
    action: str = ""              # 실패 뒤 화면이 할 일 (login)
    created: float = field(default_factory=time.time)
    finished: Optional[float] = None
    cancel: threading.Event = field(default_factory=threading.Event, repr=False)
    fn: Optional[Callable[["Job"], dict]] = field(default=None, repr=False)

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("id", "kind", "title", "child", "state", "stage", "done",
                                              "total", "eta", "result", "error", "action", "created", "finished")}


class Jobs:
    def __init__(self):
        self._ids = itertools.count(1)
        self._jobs: list[Job] = []
        self._q: "queue.Queue[Job]" = queue.Queue()
        self._cond = threading.Condition()
        self.version = 0
        threading.Thread(target=self._worker, daemon=True, name="jobs").start()

    # ----- 알림 -----

    def touch(self) -> None:
        with self._cond:
            self.version += 1
            self._cond.notify_all()

    def wait(self, version: int, timeout: float = 15.0) -> int:
        with self._cond:
            self._cond.wait_for(lambda: self.version != version, timeout=timeout)
            return self.version

    # ----- 목록 -----

    def submit(self, kind: str, title: str, fn: Callable[[Job], dict], child: Optional[str] = None) -> Job:
        for j in self._jobs:  # 같은 일이 이미 줄 서 있으면 그것을 돌려줌
            if j.kind == kind and j.child == child and j.state in ("queued", "running"):
                return j
        job = Job(next(self._ids), kind, title, child=child, fn=fn)
        self._jobs.append(job)
        self._jobs[:] = self._jobs[-30:]
        self._q.put(job)
        self.touch()
        return job

    def get(self, job_id: int) -> Optional[Job]:
        return next((j for j in self._jobs if j.id == job_id), None)

    def cancel(self, job_id: int) -> bool:
        j = self.get(job_id)
        if not j or j.state not in ("queued", "running"):
            return False
        j.cancel.set()
        if j.state == "queued":
            j.state = "cancelled"
            j.finished = time.time()
        self.touch()
        return True

    def snapshot(self) -> list[dict]:
        return [j.as_dict() for j in self._jobs]

    def busy(self, child: Optional[str] = None) -> bool:
        return any(j.state in ("queued", "running") and (child is None or j.child == child) for j in self._jobs)

    # ----- 진행 -----

    def report(self, job: Job, stage: Optional[str] = None, done: Optional[int] = None,
               total: Optional[int] = None, eta: Optional[float] = None) -> None:
        if job.cancel.is_set():
            raise Stop()
        if stage is not None:
            job.stage = stage
        if done is not None:
            job.done = done
        if total is not None:
            job.total = total
        job.eta = eta
        self.touch()

    def _worker(self) -> None:
        while True:
            job = self._q.get()
            if job.state == "cancelled":
                continue
            job.state = "running"
            self.touch()
            try:
                job.result = job.fn(job) or {}
                job.state = "cancelled" if job.cancel.is_set() else "done"
            except (Stop, InterruptedError):
                job.state = "cancelled"
            except JobError as exc:
                job.state = "failed"
                job.error = str(exc)
                job.action = exc.action
            except Exception as exc:  # noqa: BLE001 - 화면에 그대로 보여 줌
                job.state = "failed"
                job.error = str(exc) or exc.__class__.__name__
                traceback.print_exc()
            job.finished = time.time()
            job.eta = None
            self.touch()
