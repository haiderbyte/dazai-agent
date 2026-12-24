"""Dazai Agent 0.5.1: real engine wiring for the 0.5 orchestration features.

Two seams live here:

* :func:`configure_engine` registers a real sub-agent runner with the 0.5
  runtime at agent startup. Each sub-agent runs on the same provider/model as
  the main chat, with its own small message list, the requested tool whitelist
  (shell / web / file read) and the engine's normal approval policy.
* :func:`apply_selfcheck_to_answer` lets the normal final-answer flow carry
  the self-check result after files were edited.
"""
from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

TOOL_ALIASES = {
    "shell": "terminal",
    "bash": "terminal",
    "sh": "terminal",
    "cmd": "terminal",
    "command": "terminal",
    "terminal": "terminal",
    "web": "web_search",
    "web search": "web_search",
    "web_search": "web_search",
    "search web": "web_search",
    "search_web": "web_search",
    "search": "web_search",
    "file": "read_file",
    "file read": "read_file",
    "file_read": "read_file",
    "read": "read_file",
    "read_file": "read_file",
    "search_files": "search_files",
    "list files": "search_files",
    "ls": "search_files",
    "write": "write_file",
    "write_file": "write_file",
    "patch": "patch",
}

DEFAULT_SUBAGENT_TOOLS = ("read_file", "search_files", "web_search")

SUBAGENT_SYSTEM_PROMPT = (
    "أنت وكيل فرعي داخل Dazai Agent. أنجز المهمة الموكلة إليك فقط، بخطوات قصيرة، ثم أعد خلاصة "
    "عربية مركّزة (٣–٨ أسطر) بما وجدته أو أنجزته. لا تطلب إذنًا ولا تسأل المستخدم، "
    "واستخدم الأدوات المتاحة ضمن قائمتك فقط."
)


def resolve_tool_whitelist(tools: Any) -> list[str]:
    """Map the requested tool names/aliases to engine tool names."""
    if isinstance(tools, str):
        tools = [part.strip() for part in tools.split(",")]
    names: list[str] = []
    for raw in tools or []:
        key = str(raw).strip().lower()
        if not key:
            continue
        engine_name = TOOL_ALIASES.get(key, key)
        if engine_name and engine_name not in names:
            names.append(engine_name)
    return names or list(DEFAULT_SUBAGENT_TOOLS)


def filter_child_tools(child: Any, allowed: list[str]) -> list[str]:
    """Keep only whitelisted tools on a child agent; returns the kept names."""
    keep = set(allowed)
    kept: list[str] = []
    tools = getattr(child, "tools", None)
    if isinstance(tools, list):
        filtered = []
        for tool in tools:
            fn = tool.get("function") if isinstance(tool, dict) else None
            name = str(fn.get("name") or "") if isinstance(fn, dict) else ""
            if name in keep:
                filtered.append(tool)
                kept.append(name)
        try:
            child.tools = filtered
        except Exception:
            pass
    valid = getattr(child, "valid_tool_names", None)
    if isinstance(valid, (list, tuple, set, frozenset)):
        valid_kept = [str(name) for name in valid if str(name) in keep]
        try:
            if isinstance(valid, set):
                child.valid_tool_names = set(valid_kept)
            elif isinstance(valid, frozenset):
                child.valid_tool_names = frozenset(valid_kept)
            elif isinstance(valid, tuple):
                child.valid_tool_names = tuple(valid_kept)
            else:
                child.valid_tool_names = list(valid_kept)
        except Exception:
            pass
        if valid_kept and not kept:
            kept = valid_kept
    return kept


def _connection_from_agent(agent: Any) -> dict[str, Any]:
    """Same provider/model/route as the main chat."""
    conn: dict[str, Any] = {}
    for key in ("model", "provider", "base_url", "api_mode", "requested_provider"):
        value = getattr(agent, key, None) if agent is not None else None
        if value:
            conn[key] = value
    api_key = getattr(agent, "api_key", None) if agent is not None else None
    if not api_key:
        kwargs = getattr(agent, "_client_kwargs", None)
        if isinstance(kwargs, dict):
            api_key = kwargs.get("api_key")
    if api_key:
        conn["api_key"] = api_key
    return conn


def build_engine_runner(
    host_agent_getter: Callable[[], Any],
    child_factory: Optional[Callable[..., Any]] = None,
) -> Callable[[str, Any], str]:
    """Runner for ``SubAgentPool.spawn``: runs one real child agent per task."""

    def runner(goal: str, ctx: Any) -> str:
        agent = host_agent_getter() if callable(host_agent_getter) else host_agent_getter
        tools = resolve_tool_whitelist(getattr(ctx, "tools", None) or [])
        try:
            ctx.progress("أبدأ المهمة")
        except Exception:
            pass

        def on_progress(*args: Any, **kwargs: Any) -> None:
            try:
                text = args[-1] if args else kwargs.get("message")
                if isinstance(text, str) and text.strip():
                    ctx.progress(text.strip()[:200])
            except Exception:
                pass

        kwargs: dict[str, Any] = {
            "model": "",
            "max_iterations": 12,
            "quiet_mode": True,
            "side_agent": True,
            "platform": "subagent",
            "skip_context_files": True,
            "skip_memory": True,
            "load_soul_identity": False,
            "ephemeral_system_prompt": SUBAGENT_SYSTEM_PROMPT,
            "session_id": f"v050-sub-{uuid.uuid4().hex[:8]}",
            "tool_progress_callback": on_progress,
        }
        kwargs.update(_connection_from_agent(agent))
        factory = child_factory
        if factory is None:
            from run_agent import AIAgent

            factory = AIAgent
        child = factory(**kwargs)
        try:
            kept = filter_child_tools(child, tools)
            if not kept and getattr(child, "tools", None):
                try:
                    ctx.progress("لا أدوات مسموحة ضمن القائمة المطلوبة")
                except Exception:
                    pass
            result = child.run_conversation(goal)
            if isinstance(result, dict):
                text = result.get("final_response") or result.get("error") or ""
            else:
                text = str(result or "")
            return str(text).strip()
        finally:
            close = getattr(child, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass

    return runner


_HOST_LOCK = threading.RLock()
_HOST: dict[str, Any] = {"agent": None}
_CONFIGURED = False


def deliver_ready_message(text: str) -> bool:
    """Best-effort: tell the live main agent a sub-agent result is ready."""
    agent = _HOST.get("agent")
    if agent is None:
        return False
    for name in ("steer", "send_steer"):
        method = getattr(agent, name, None)
        if callable(method):
            try:
                method(text)
                return True
            except Exception:
                continue
    return False


def configure_engine(agent: Any = None, *, child_factory: Optional[Callable[..., Any]] = None) -> Any:
    """Register the real sub-agent runner with the 0.5 runtime at agent startup."""
    global _CONFIGURED
    from . import runtime as v050

    with _HOST_LOCK:
        if agent is not None:
            _HOST["agent"] = agent
        runner = build_engine_runner(lambda: _HOST.get("agent"), child_factory=child_factory)
        root: Optional[Path] = None
        for attr in ("cwd", "working_dir"):
            value = getattr(agent, attr, None) if agent is not None else None
            if isinstance(value, str) and value:
                root = Path(value)
                break
        if root is None:
            root = Path.cwd()
        previous = v050.get_runtime()
        if not _CONFIGURED or getattr(previous, "runner", None) is None:
            runtime = v050.configure(runner=runner, project_root=root)
        else:
            previous.runner = runner
            previous.selfcheck.root = root
            runtime = previous
        _CONFIGURED = True
        if hasattr(runtime, "set_notifier"):
            runtime.set_notifier(deliver_ready_message)
        return runtime


def apply_selfcheck_to_answer(answer: str, agent: Any = None) -> str:
    """Append the self-check test result to an answer when files were edited."""
    text = str(answer or "")
    try:
        from . import runtime as v050

        runtime = v050.get_runtime()
    except Exception:
        return text
    selfcheck = getattr(runtime, "selfcheck", None)
    if selfcheck is None or not selfcheck.has_edits:
        return text
    if agent is not None:
        for attr in ("cwd", "working_dir"):
            value = getattr(agent, attr, None)
            if isinstance(value, str) and value:
                try:
                    selfcheck.root = Path(value)
                except Exception:
                    pass
                break
    try:
        updated = selfcheck.finish(text)
        runtime.save()
        return updated
    except Exception:
        return text
