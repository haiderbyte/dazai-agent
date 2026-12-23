"""Hill-climbable goals: make open-ended goals measurable and track progress."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

_MEASURE_PATTERNS = (
    r"\d+(?:\.\d+)?\s*(?:%|ms|s|sec|seconds|minutes|mb|gb|kb|x|fps|tests?|errors?|warnings?)",
    r"\b(?:under|below|above|at least|at most|less than|more than|<=|>=|<|>)\s*\d+",
    r"\b\d+\s*(?:%|percent)\b",
    r"\d+(?:\.\d+)?\s*(?:ثانية|ثواني|دقيقة|دقائق|مللي|كيلوبايت|ميجابايت|أخطاء|خطأ)",
    r"(?:تحت|أقل من|أكثر من|فوق|على الأقل|بحد أقصى)\s*\d+",
)
_METRIC_WORDS = (
    "test", "tests", "اختبار", "اختبارات", "زمن", "وقت", "سرعة", "أداء",
    "حجم", "عدد", "نسبة", "خطأ", "أخطاء", "%",
)
_COMMAND_WORDS = (
    "pytest", "unittest", "npm test", "pnpm test", "cargo test", "go test",
    "jest", "vitest", "lint", "build",
)


@dataclass
class GoalCheck:
    kind: str
    value: str
    expect: str = "exit 0"

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value, "expect": self.expect}


@dataclass
class GoalEvaluation:
    goal: str
    measurable: bool
    reason: str
    objective: str
    check: GoalCheck

    def as_dict(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "measurable": self.measurable,
            "reason": self.reason,
            "objective": self.objective,
            "check": self.check.as_dict(),
        }


def _check_for(text: str) -> GoalCheck:
    lower = text.lower()
    for word in _COMMAND_WORDS:
        if word in lower:
            kind = "test" if ("test" in word or "اختبار" in word) else "command"
            return GoalCheck(kind=kind, value=word, expect="exit 0")
    match = re.search(r"([\w\-\.]+\s+(?:test|tests|lint|build|pytest)[^,.;\n]*)", text)
    if match:
        return GoalCheck(kind="test", value=match.group(1).strip(), expect="exit 0")
    match = re.search(r"(\d+(?:\.\d+)?\s*(?:%|ms|s|seconds|minutes|mb|gb|ثانية|ثواني|دقيقة|دقائق))", lower)
    return GoalCheck(kind="metric", value=match.group(1).strip() if match else "metric", expect="progress")


def propose_objective(goal: str) -> tuple[str, GoalCheck]:
    text = str(goal or "").strip()
    lower = text.lower()
    if any(word in lower for word in ("test", "tests", "اختبار", "اختبارات", "bug", "خطأ", "أخطاء")):
        return (
            f"أن تنجح اختبارات المشروع كلها أوّلًا مع بقاء الهدف: {text}",
            GoalCheck("test", "pytest -q", "exit 0"),
        )
    if any(word in lower for word in ("أسرع", "speed", "fast", "performance", "أداء", "وقت", "زمن")):
        return (
            f"تقليل زمن التنفيذ 20% على الأقل مع قياسه قبل وبعد: {text}",
            GoalCheck("metric", "elapsed_ms", "أقل بـ20%"),
        )
    if any(word in lower for word in ("أصغر", "size", "حجم", "خفيف", "lightweight")):
        return (
            f"تقليل الحجم 10% على الأقل مع قياسه قبل وبعد: {text}",
            GoalCheck("metric", "size_bytes", "أقل بـ10%"),
        )
    return (
        f"إنجاز الهدف بشرط نجاح فحص آلي: {text}",
        GoalCheck("test", "pytest -q", "exit 0"),
    )


def evaluate(goal: str) -> GoalEvaluation:
    text = str(goal or "").strip()
    lower = text.lower()
    measurable = any(re.search(pattern, lower) for pattern in _MEASURE_PATTERNS) or any(
        word in lower for word in _COMMAND_WORDS
    )
    if measurable:
        return GoalEvaluation(
            goal=text,
            measurable=True,
            reason="الهدف قابل للقياس: فيه رقم أو اختبار أو أمر واضح.",
            objective=text,
            check=_check_for(text),
        )
    objective, check = propose_objective(text)
    return GoalEvaluation(
        goal=text,
        measurable=False,
        reason="الهدف عامّ بلا مقياس محدد، فاقتُرح هدف قابل للقياس مع فحص.",
        objective=objective,
        check=check,
    )


@dataclass
class GoalState:
    goal: str
    objective: str
    check: GoalCheck
    direction: str = "max"
    target: Optional[float] = None
    history: list[float] = field(default_factory=list)


class GoalTracker:
    def __init__(self):
        self.goal: Optional[GoalState] = None

    def set_goal(
        self,
        goal: str,
        objective: Optional[str] = None,
        target: Optional[float] = None,
        direction: str = "max",
    ) -> dict[str, Any]:
        evaluation = evaluate(goal)
        final_objective = str(objective).strip() if objective else evaluation.objective
        check = _check_for(final_objective) if objective else evaluation.check
        self.goal = GoalState(
            goal=evaluation.goal,
            objective=final_objective,
            check=check,
            direction=direction if direction in ("max", "min") else "max",
            target=float(target) if target is not None else None,
        )
        return {"evaluation": evaluation.as_dict(), "goal": self.snapshot()}

    def record(self, value: float) -> dict[str, Any]:
        if self.goal is None:
            raise RuntimeError("no goal set")
        number = float(value)
        state = self.goal
        previous_best = (
            max(state.history) if state.history and state.direction == "max"
            else (min(state.history) if state.history else None)
        )
        state.history.append(number)
        if previous_best is None:
            improved = True
        elif state.direction == "max":
            improved = number > previous_best
        else:
            improved = number < previous_best
        snapshot = self.snapshot() or {}
        snapshot["improved"] = improved
        return snapshot

    def snapshot(self) -> Optional[dict[str, Any]]:
        state = self.goal
        if state is None:
            return None
        best = None
        if state.history:
            best = max(state.history) if state.direction == "max" else min(state.history)
        current = state.history[-1] if state.history else None
        progress_pct = None
        if state.target is not None and best is not None and state.direction == "max" and state.target > 0:
            progress_pct = round(min(100.0, max(0.0, (best / state.target) * 100.0)), 1)
        return {
            "goal": state.goal,
            "objective": state.objective,
            "check": state.check.as_dict(),
            "direction": state.direction,
            "target": state.target,
            "steps": len(state.history),
            "current": current,
            "best": best,
            "progress_pct": progress_pct,
            "history": list(state.history),
        }
