"""Dazai Agent 0.5.0 runtime: wires the five orchestration features together.

Tools handled here (called from tools/calls.py):
  spawn_subagent, list_subagents, agent_result, load_tools, sessions_status,
  todo_add, todo_confidence, todo_complete, todo_confirm, goal_set,
  goal_progress, selfcheck, finish_answer
"""
from __future__ import annotations

import json
import os
import shlex
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from .goals import GoalTracker
from .labels import VERSION
from .selfcheck import SelfCheckPass
from .sessions import LazyContext, LazyToolCatalog, SessionRegistry
from .subagents import MiniContext, SubAgentLimitError, SubAgentPool
from .todos import CONFIDENCE_LEVELS, ConfidenceTodoList

FEATURES = (
    "parallel_subagents",
    "lightweight_sessions",
    "confidence_todos",
    "hill_climb_goals",
    "self_check_pass",
)


def state_dir() -> Path:
    env = os.environ.get("DAZAI_HOME")
    if env:
        return Path(env).expanduser()
    if sys.platform.startswith("win") and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "DazaiAgent"
    return Path.home() / ".dazai-agent"


class DazaiRuntime:
    def __init__(
        self,
        state_path: Optional[Path] = None,
        runner: Optional[Callable[[str, MiniContext], str]] = None,
        project_root: Optional[Path] = None,
        test_runner: Optional[Callable[..., Any]] = None,
    ):
        self.state_path = Path(state_path) if state_path else state_dir() / "v050-state.json"
        self.runner = runner
        self.tools = LazyToolCatalog()
        self.context = LazyContext()
        self.sessions = SessionRegistry()
        self.agents = SubAgentPool()
        self.todos = ConfidenceTodoList()
        self.goals = GoalTracker()
        self.selfcheck = SelfCheckPass(root=project_root, runner=test_runner)
        self.notifier: Optional[Callable[[str], Any]] = None
        self.ready_messages: list[str] = []
        self._lock = threading.RLock()

    def set_notifier(self, notifier: Optional[Callable[[str], Any]]) -> None:
        self.notifier = notifier

    def snapshot(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "agents": self.agents.list(),
            "sessions": self.sessions.snapshot(),
            "todos": self.todos.snapshot(),
            "goal": self.goals.snapshot(),
            "selfcheck": self.selfcheck.last.as_dict(),
            "edited_files": list(self.selfcheck.edited_files),
            "ready_messages": len(self.ready_messages),
        }

    def save(self) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.state_path)
        except Exception:
            pass

    def _subagent_done(self, info: dict[str, Any]) -> None:
        """A sub-agent finished: keep a short ready note for the main conversation."""
        result = str(info.get("result") or info.get("error") or "").strip()
        if len(result) > 600:
            result = result[:600].rstrip() + "…"
        goal = str(info.get("goal") or "")
        if len(goal) > 80:
            goal = goal[:80].rstrip() + "…"
        state_label = info.get("state_label") or info.get("state") or ""
        text = f"الوكيل الفرعي {info.get('id')} ({state_label}): {goal} — {result}".strip()
        with self._lock:
            self.ready_messages.append(text)
        notifier = self.notifier
        if notifier is not None:
            try:
                notifier(text)
            except Exception:
                pass
        self.save()

    def dispatch(
        self,
        tool_name: str,
        args: Optional[dict[str, Any]] = None,
        session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        payload = dict(args or {})
        sid = str(session_id or payload.get("session_id") or "default")
        self.sessions.touch(
            sid,
            title=str(payload.get("title") or ""),
            loaded_tools=self.tools.visible_names(),
            context_bytes=self.context.loaded_bytes(),
        )
        with self._lock:
            result = self._dispatch_inner(str(tool_name), payload, sid)
            ready = list(self.ready_messages) if self.ready_messages else []
            self.ready_messages.clear()
        if ready and isinstance(result, dict) and not result.get("subagent_messages"):
            result["subagent_messages"] = ready
        self.save()
        return result

    def _dispatch_inner(self, name: str, args: dict[str, Any], sid: str) -> dict[str, Any]:
        if name == "spawn_subagent":
            goal = str(args.get("goal") or "").strip()
            if not goal:
                return {"error": "goal is required"}
            if self.runner is None:
                return {"error": "no sub-agent runner configured for this runtime"}
            tools = args.get("tools") or []
            if isinstance(tools, str):
                tools = [part.strip() for part in tools.split(",") if part.strip()]
            try:
                task = self.agents.spawn(
                    goal,
                    self.runner,
                    tools=list(tools),
                    timeout=args.get("timeout", args.get("timeout_s")),
                    on_complete=self._subagent_done,
                )
            except SubAgentLimitError as exc:
                return {"error": str(exc)}
            return {
                "id": task.id,
                "state": task.state,
                "state_label": task.snapshot()["state_label"],
                "note": "الوكيل يعمل في الخلفية؛ ستصل نتيجته كرسالة مع أول أداة تالية أو عبر agent_result.",
            }

        if name == "list_subagents":
            return {"agents": self.agents.list()}

        if name == "agent_result":
            return self.agents.result(str(args.get("id") or ""))

        if name == "load_tools":
            names = args.get("names") or args.get("tools") or []
            if isinstance(names, str):
                names = [part.strip() for part in names.split(",") if part.strip()]
            outcome = self.tools.load(list(names))
            outcome["visible"] = self.tools.visible_names()
            outcome["deferred"] = self.tools.deferred_names()
            return outcome

        if name == "sessions_status":
            return self.sessions.snapshot()

        if name == "todo_add":
            text = str(args.get("text") or "").strip()
            if not text:
                return {"error": "text is required"}
            try:
                item = self.todos.add(text, str(args.get("confidence") or "speculative"))
            except ValueError as exc:
                return {"error": str(exc)}
            return {"item": item.snapshot()}

        if name == "todo_confidence":
            try:
                item = self.todos.set_confidence(str(args.get("id") or ""), str(args.get("confidence") or ""))
            except (KeyError, ValueError) as exc:
                return {"error": str(exc)}
            return {"item": item.snapshot()}

        if name == "todo_complete":
            try:
                return self.todos.complete(str(args.get("id") or ""), args.get("confidence"))
            except (KeyError, ValueError) as exc:
                return {"error": str(exc)}

        if name == "todo_confirm":
            try:
                item = self.todos.confirm_selfcheck(str(args.get("id") or ""))
            except KeyError as exc:
                return {"error": str(exc)}
            return {"item": item.snapshot()}

        if name == "goal_set":
            goal = str(args.get("goal") or "").strip()
            if not goal:
                return {"error": "goal is required"}
            return self.goals.set_goal(
                goal,
                objective=args.get("objective"),
                target=args.get("target"),
                direction=str(args.get("direction") or "max"),
            )

        if name == "goal_progress":
            if self.goals.goal is None:
                return {"error": "no goal set"}
            if args.get("value") is not None:
                try:
                    return self.goals.record(float(args["value"]))
                except (TypeError, ValueError) as exc:
                    return {"error": str(exc)}
            return self.goals.snapshot() or {"error": "no goal set"}

        if name == "selfcheck":
            raw_command = args.get("command")
            command = shlex.split(raw_command) if isinstance(raw_command, str) and raw_command.strip() else raw_command
            if isinstance(command, list) and command:
                command = [str(part) for part in command]
            else:
                command = None
            return self.selfcheck.run(command=command).as_dict()

        if name == "finish_answer":
            raw_command = args.get("command")
            command = shlex.split(raw_command) if isinstance(raw_command, str) and raw_command.strip() else None
            answer = self.selfcheck.finish(str(args.get("answer") or ""), command=command)
            return {"answer": answer, "selfcheck": self.selfcheck.last.as_dict()}

        if name == "runtime_status":
            return self.snapshot()

        return {"error": f"unknown tool {name!r}"}


_RUNTIME: Optional[DazaiRuntime] = None
_RUNTIME_LOCK = threading.Lock()


def get_runtime() -> DazaiRuntime:
    global _RUNTIME
    with _RUNTIME_LOCK:
        if _RUNTIME is None:
            _RUNTIME = DazaiRuntime()
        return _RUNTIME


def set_runtime(runtime: Optional[DazaiRuntime]) -> None:
    global _RUNTIME
    with _RUNTIME_LOCK:
        _RUNTIME = runtime


def configure(
    *,
    runner: Optional[Callable[[str, MiniContext], str]] = None,
    project_root: Optional[Path] = None,
    test_runner: Optional[Callable[..., Any]] = None,
    state_path: Optional[Path] = None,
) -> DazaiRuntime:
    runtime = DazaiRuntime(
        state_path=state_path,
        runner=runner,
        project_root=project_root,
        test_runner=test_runner,
    )
    set_runtime(runtime)
    return runtime


def handle_tool_call(tool_name: str, args: Optional[dict[str, Any]] = None, session_id: Optional[str] = None) -> str:
    try:
        payload = get_runtime().dispatch(tool_name, args, session_id=session_id)
    except Exception as exc:  # noqa: BLE001 - always answer the model with JSON
        payload = {"error": f"{type(exc).__name__}: {exc}"}
    return json.dumps(payload, ensure_ascii=False)


def _edited_path(args: dict[str, Any]) -> str:
    for key in ("path", "file_path", "filename", "file", "target"):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    for key in ("patch", "diff", "input"):
        value = args.get(key)
        if isinstance(value, str) and value:
            for line in value.splitlines():
                if line.startswith("+++ b/"):
                    return line[6:].strip()
                if line.startswith("*** Update File:") or line.startswith("*** Add File:"):
                    return line.split(":", 1)[1].strip()
    return ""


def note_file_edit(args: Optional[dict[str, Any]], session_id: Optional[str] = None) -> None:
    path = _edited_path(dict(args or {}))
    if path:
        runtime = get_runtime()
        runtime.selfcheck.note_edit(path)
        if session_id:
            runtime.sessions.touch(str(session_id))
