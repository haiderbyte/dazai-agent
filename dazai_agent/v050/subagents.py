"""Parallel sub-agents: small in-process workers with their own mini-context.

Up to MAX_SUBAGENTS run at once. Each task gets a goal, a tool whitelist, a
timeout and a tiny private context it can report progress and notes into.
States are running / done / failed, labelled in Arabic (يعمل / خلّص / فشل).
"""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .labels import agent_state_label

MAX_SUBAGENTS = 4


class SubAgentLimitError(RuntimeError):
    pass


class ToolNotAllowed(PermissionError):
    pass


@dataclass
class SubAgentTask:
    id: str
    goal: str
    tools: list[str]
    timeout_s: float
    state: str = "running"
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    progress: list[str] = field(default_factory=list)
    result: Optional[str] = None
    error: Optional[str] = None
    done: threading.Event = field(default_factory=threading.Event, repr=False, compare=False)

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "goal": self.goal,
            "tools": list(self.tools),
            "state": self.state,
            "state_label": agent_state_label(self.state),
            "progress": list(self.progress),
            "result": self.result,
            "error": self.error,
            "duration_s": round((self.finished_at or time.time()) - (self.started_at or self.created_at), 3),
        }


class MiniContext:
    """A tiny, private context handed to one worker.

    It carries the task goal, the tool whitelist and a private note list, plus a
    call helper that refuses any tool outside the whitelist. A host that wants
    real tool execution can subclass this and override call().
    """

    def __init__(self, goal: str, tools: list[str], report: Callable[[str], None]):
        self.goal = goal
        self.tools = list(tools)
        self.notes: list[str] = []
        self._report = report

    def progress(self, message: str) -> None:
        text = str(message).strip()
        if text:
            self._report(text)

    def note(self, text: str) -> None:
        self.notes.append(str(text))

    def allows(self, tool_name: str) -> bool:
        return tool_name in self.tools

    def call(self, tool_name: str, args: Optional[dict[str, Any]] = None) -> Any:
        if not self.allows(tool_name):
            raise ToolNotAllowed(f"tool {tool_name!r} is not in this sub-agent's whitelist")
        raise RuntimeError("no tool dispatcher registered for sub-agents")


Runner = Callable[[str, MiniContext], str]


class SubAgentPool:
    def __init__(self, max_workers: int = MAX_SUBAGENTS, default_timeout: float = 60.0):
        self.max_workers = max(1, int(max_workers))
        self.default_timeout = float(default_timeout)
        self._executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="dazai-subagent")
        self._slots = threading.BoundedSemaphore(self.max_workers)
        self._lock = threading.RLock()
        self._tasks: dict[str, SubAgentTask] = {}
        self._order: list[str] = []

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for item in self._tasks.values() if not item.done.is_set())

    def spawn(
        self,
        goal: str,
        runner: Runner,
        tools: Optional[list[str]] = None,
        timeout: Optional[float] = None,
        on_complete: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> SubAgentTask:
        if not self._slots.acquire(blocking=False):
            raise SubAgentLimitError(f"sub-agent limit reached ({self.max_workers} running)")
        try:
            task = SubAgentTask(
                id=uuid.uuid4().hex[:8],
                goal=str(goal or "").strip(),
                tools=[str(name).strip() for name in (tools or []) if str(name).strip()],
                timeout_s=float(timeout if timeout is not None else self.default_timeout),
                started_at=time.time(),
            )
            context = MiniContext(task.goal, task.tools, self._report_for(task))
            with self._lock:
                self._tasks[task.id] = task
                self._order.append(task.id)
            self._executor.submit(self._run, task, runner, context, on_complete)
            return task
        except Exception:
            self._slots.release()
            raise

    def _report_for(self, task: SubAgentTask) -> Callable[[str], None]:
        def report(message: str) -> None:
            with self._lock:
                task.progress.append(str(message)[:500])

        return report

    def _run(self, task: SubAgentTask, runner: Runner, context: MiniContext,
             on_complete: Optional[Callable[[dict[str, Any]], None]] = None) -> None:
        box: dict[str, Any] = {}

        def target() -> None:
            try:
                box["result"] = runner(task.goal, context)
            except Exception as exc:  # noqa: BLE001 - a worker failure becomes task state
                box["error"] = f"{type(exc).__name__}: {exc}"

        worker = threading.Thread(target=target, name=f"dazai-subagent-{task.id}", daemon=True)
        try:
            worker.start()
            worker.join(task.timeout_s)
            with self._lock:
                task.finished_at = time.time()
                if worker.is_alive():
                    task.state = "failed"
                    task.error = f"timeout after {task.timeout_s:g}s"
                elif "error" in box:
                    task.state = "failed"
                    task.error = str(box["error"])
                else:
                    task.state = "done"
                    task.result = str(box.get("result", "")).strip()
        finally:
            if on_complete is not None:
                try:
                    on_complete(task.snapshot())
                except Exception:
                    pass
            task.done.set()
            self._slots.release()

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._tasks[task_id].snapshot() for task_id in self._order[-50:]]

    def result(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            task = self._tasks.get(str(task_id))
            if task is None:
                return {"error": f"no sub-agent with id {task_id!r}"}
            return {
                "id": task.id,
                "state": task.state,
                "state_label": agent_state_label(task.state),
                "result": task.result,
                "error": task.error,
            }

    def wait(self, task_id: Optional[str] = None, timeout: Optional[float] = None) -> list[dict[str, Any]]:
        with self._lock:
            if task_id is not None:
                tasks = [self._tasks[str(task_id)]] if str(task_id) in self._tasks else []
            else:
                tasks = [self._tasks[i] for i in self._order]
        for task in tasks:
            task.done.wait(timeout)
        return [task.snapshot() for task in tasks]
