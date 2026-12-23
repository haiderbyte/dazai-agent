"""Arabic labels for the Dazai 0.5.0 orchestration features."""
from __future__ import annotations

VERSION = "0.5.0"

AGENT_STATE_LABELS = {
    "running": "يعمل",
    "done": "خلّص",
    "failed": "فشل",
}

CONFIDENCE_LABELS = {
    "speculative": "تخميني",
    "plausible": "محتمل",
    "validated": "متحقق جزئيًا",
    "verified": "مؤكد",
}

SESSION_STATUS_LABELS = {
    "active": "نشطة",
    "idle": "خاملة",
    "closed": "مغلقة",
}

TODO_STATUS_LABELS = {
    "open": "مفتوحة",
    "done": "منجزة",
}


def agent_state_label(state: str) -> str:
    return AGENT_STATE_LABELS.get(state, state)


def confidence_label(confidence: str) -> str:
    return CONFIDENCE_LABELS.get(confidence, confidence)


def session_status_label(status: str) -> str:
    return SESSION_STATUS_LABELS.get(status, status)
