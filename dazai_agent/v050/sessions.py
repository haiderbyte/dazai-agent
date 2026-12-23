"""Lightweight sessions: lazy tool definitions and lazy context files.

Only a small core of tools is advertised up front. The rest stay deferred until
load_tools(names) asks for them, and big context files are read on demand, so
idle sessions stay small.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from .labels import session_status_label

CORE_TOOLS = ("read_file", "write_file", "patch", "terminal")


@dataclass
class ToolDef:
    name: str
    description: str = ""
    schema: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "schema": self.schema}


class LazyToolCatalog:
    def __init__(self, core_tools: tuple[str, ...] = CORE_TOOLS):
        self.core_tools = tuple(core_tools)
        self._defs: dict[str, ToolDef] = {}
        self._loaded: set[str] = set(self.core_tools)
        self._deferred: set[str] = set()

    def register(self, definition: Any, core: bool = False) -> None:
        if isinstance(definition, dict):
            schema = definition.get("schema") or definition.get("parameters") or {}
            definition = ToolDef(
                name=str(definition.get("name", "")).strip(),
                description=str(definition.get("description", "")),
                schema=dict(schema) if isinstance(schema, dict) else {},
            )
        if not isinstance(definition, ToolDef) or not definition.name:
            return
        self._defs[definition.name] = definition
        if core or definition.name in self.core_tools:
            self._loaded.add(definition.name)
            self._deferred.discard(definition.name)
        elif definition.name not in self._loaded:
            self._deferred.add(definition.name)

    def register_many(self, definitions: list[Any], core: bool = False) -> None:
        for definition in definitions or []:
            self.register(definition, core=core)

    def visible(self) -> list[dict[str, Any]]:
        return [self._defs[name].as_dict() for name in sorted(self._loaded) if name in self._defs]

    def visible_names(self) -> list[str]:
        return sorted(name for name in self._loaded if name in self._defs)

    def deferred_names(self) -> list[str]:
        return sorted(self._deferred)

    def load(self, names: list[str]) -> dict[str, Any]:
        loaded: list[str] = []
        missing: list[str] = []
        definitions: list[dict[str, Any]] = []
        for raw in names or []:
            name = str(raw).strip()
            if not name:
                continue
            if name in self._defs:
                self._loaded.add(name)
                self._deferred.discard(name)
                loaded.append(name)
                definitions.append(self._defs[name].as_dict())
            elif name in self.core_tools:
                self._loaded.add(name)
                loaded.append(name)
                definitions.append({"name": name, "description": "", "schema": {}})
            else:
                missing.append(name)
        return {"loaded": loaded, "missing": missing, "definitions": definitions}

    def is_loaded(self, name: str) -> bool:
        return name in self._loaded

    def stats(self) -> dict[str, int]:
        return {
            "loaded": len(self.visible_names()),
            "deferred": len(self._deferred),
            "total": len(set(self._defs) | self._loaded),
        }


class LazyContext:
    """Big context files stay on disk until someone asks for them."""

    MAX_INLINE_BYTES = 16_384

    def __init__(self, max_inline_bytes: int = MAX_INLINE_BYTES):
        self.max_inline_bytes = int(max_inline_bytes)
        self._loaders: dict[str, Callable[[], str]] = {}
        self._sizes: dict[str, int] = {}
        self._loaded: dict[str, str] = {}

    def register(self, name: str, loader: Callable[[], str], size: Optional[int] = None) -> None:
        key = str(name)
        self._loaders[key] = loader
        if size is not None:
            self._sizes[key] = int(size)

    def register_path(self, name: str, path: Path) -> None:
        p = Path(path)
        size = p.stat().st_size if p.exists() else 0
        self.register(name, lambda p=p: p.read_text(encoding="utf-8", errors="replace"), size=size)

    def load(self, name: str) -> str:
        key = str(name)
        if key in self._loaded:
            return self._loaded[key]
        loader = self._loaders.get(key)
        if loader is None:
            raise KeyError(key)
        text = str(loader())
        self._loaded[key] = text
        return text

    def preload_small(self) -> list[str]:
        loaded: list[str] = []
        for name, size in list(self._sizes.items()):
            if size <= self.max_inline_bytes and name not in self._loaded:
                self.load(name)
                loaded.append(name)
        return loaded

    def loaded_names(self) -> list[str]:
        return sorted(self._loaded)

    def pending_names(self) -> list[str]:
        return sorted(name for name in self._loaders if name not in self._loaded)

    def loaded_bytes(self) -> int:
        return sum(len(value.encode("utf-8")) for value in self._loaded.values())


@dataclass
class SessionInfo:
    id: str
    title: str = ""
    status: str = "active"
    messages: int = 0
    loaded_tools: list[str] = field(default_factory=list)
    context_bytes: int = 0
    last_active: float = field(default_factory=time.time)

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "status_label": session_status_label(self.status),
            "messages": self.messages,
            "loaded_tools": len(self.loaded_tools),
            "context_bytes": self.context_bytes,
            "last_active": self.last_active,
        }


class SessionRegistry:
    def __init__(self, idle_after_s: float = 1800.0):
        self.idle_after_s = float(idle_after_s)
        self._sessions: dict[str, SessionInfo] = {}

    def touch(
        self,
        session_id: str,
        *,
        title: str = "",
        messages: Optional[int] = None,
        loaded_tools: Optional[list[str]] = None,
        context_bytes: Optional[int] = None,
    ) -> SessionInfo:
        key = str(session_id or "default")
        info = self._sessions.get(key)
        if info is None:
            info = SessionInfo(id=key, title=title)
            self._sessions[key] = info
        if title:
            info.title = title
        if messages is not None:
            info.messages = int(messages)
        if loaded_tools is not None:
            info.loaded_tools = list(loaded_tools)
        if context_bytes is not None:
            info.context_bytes = int(context_bytes)
        info.status = "active"
        info.last_active = time.time()
        return info

    def close(self, session_id: str) -> None:
        info = self._sessions.get(str(session_id))
        if info is not None:
            info.status = "closed"

    def mark_idle(self, now: Optional[float] = None) -> list[str]:
        moment = time.time() if now is None else float(now)
        marked: list[str] = []
        for info in self._sessions.values():
            if info.status == "active" and moment - info.last_active >= self.idle_after_s:
                info.status = "idle"
                marked.append(info.id)
        return marked

    def snapshot(self) -> dict[str, Any]:
        self.mark_idle()
        items = sorted(self._sessions.values(), key=lambda item: item.last_active, reverse=True)
        return {
            "count": len(items),
            "active": sum(1 for item in items if item.status == "active"),
            "idle": sum(1 for item in items if item.status == "idle"),
            "items": [item.snapshot() for item in items],
        }
