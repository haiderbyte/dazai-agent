"""Confidence-stepped todos (speculative -> plausible -> validated -> verified).

A task that jumps straight to verified without passing through validated asks
for one extra self-check before it can be closed.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from .labels import CONFIDENCE_LABELS, confidence_label

CONFIDENCE_LEVELS = ("speculative", "plausible", "validated", "verified")

SELF_CHECK_PROMPT = (
    "قفزة الثقة إلى «مؤكد» تحتاج فحصًا إضافيًا قبل الإغلاق: راجع الملفات أو شغّل "
    "الاختبار ثم أكّد النتيجة عبر todo_confirm."
)


@dataclass
class TodoItem:
    id: str
    text: str
    confidence: str = "speculative"
    status: str = "open"
    needs_selfcheck: bool = False
    selfcheck_done: bool = False
    seen_validated: bool = False
    created_at: float = field(default_factory=time.time)

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "confidence": self.confidence,
            "confidence_label": confidence_label(self.confidence),
            "done": self.status == "done",
            "needs_selfcheck": self.needs_selfcheck,
            "selfcheck_done": self.selfcheck_done,
        }


class ConfidenceTodoList:
    def __init__(self):
        self._items: dict[str, TodoItem] = {}
        self._order: list[str] = []

    @staticmethod
    def _check(confidence: str) -> str:
        value = str(confidence or "").strip().lower()
        if value not in CONFIDENCE_LEVELS:
            raise ValueError(f"unknown confidence: {confidence!r}")
        return value

    def add(self, text: str, confidence: str = "speculative") -> TodoItem:
        level = self._check(confidence)
        item = TodoItem(
            id=uuid.uuid4().hex[:8],
            text=str(text).strip(),
            confidence=level,
            seen_validated=(level == "validated"),
        )
        self._items[item.id] = item
        self._order.append(item.id)
        return item

    def get(self, todo_id: str) -> TodoItem:
        return self._items[str(todo_id)]

    def set_confidence(self, todo_id: str, confidence: str) -> TodoItem:
        item = self._items[str(todo_id)]
        level = self._check(confidence)
        if level != item.confidence:
            if level == "validated":
                item.seen_validated = True
            item.confidence = level
        return item

    def complete(self, todo_id: str, confidence: Optional[str] = None) -> dict[str, Any]:
        item = self._items[str(todo_id)]
        if confidence is not None:
            self.set_confidence(todo_id, confidence)
        if item.confidence == "verified" and not item.seen_validated and not item.selfcheck_done:
            item.needs_selfcheck = True
            return {
                "id": item.id,
                "done": False,
                "needs_selfcheck": True,
                "prompt": SELF_CHECK_PROMPT,
                "item": item.snapshot(),
            }
        item.status = "done"
        item.needs_selfcheck = False
        return {"id": item.id, "done": True, "needs_selfcheck": False, "prompt": None, "item": item.snapshot()}

    def confirm_selfcheck(self, todo_id: str) -> TodoItem:
        item = self._items[str(todo_id)]
        item.selfcheck_done = True
        item.needs_selfcheck = False
        item.status = "done"
        return item

    def list(self) -> list[TodoItem]:
        return [self._items[todo_id] for todo_id in self._order]

    def snapshot(self) -> list[dict[str, Any]]:
        return [item.snapshot() for item in self.list()]
