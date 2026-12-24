#!/usr/bin/env python3
r'''Dazai Agent 0.5.2: apply the existing-file changes for the jcode-inspired round.

Idempotent; run from the repository root:  python .github/scripts/dazai_v050_patch.py
It patches tools/calls.py (new tool hooks + file-edit tracking), package.json and
the prepare/rebrand scripts to version 0.5.2, the 0.4.2 patch README anchors, and
the README.ar.md / README.md feature lists. New modules, tests and the desktop
panel are committed in the same round.
'''

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "0.5.2"

CALLS_HELPERS = r'''_DAZAI_V050_TOOL_NAMES = {
    "spawn_subagent",
    "list_subagents",
    "agent_result",
    "load_tools",
    "sessions_status",
    "todo_add",
    "todo_confidence",
    "todo_complete",
    "todo_confirm",
    "goal_set",
    "goal_progress",
    "selfcheck",
    "finish_answer",
    "runtime_status",
}
_DAZAI_V050_EDIT_TOOLS = {"write_file", "patch", "edit_file", "apply_patch", "create_file"}


def _dazai_v050_tool_call(function_name: str, function_args: dict[str, Any], ids: CallIds,
                          session_id: Optional[str]) -> str:
    """Dazai 0.5 orchestration tools: sub-agents, lazy tools, todos, goals, self-check (fail-open)."""
    try:
        from dazai_agent.v050 import runtime as v050

        return v050.handle_tool_call(function_name, function_args, session_id=session_id or ids.session_id)
    except Exception as exc:
        logger.debug("dazai 0.5 tool failed: %s", exc)
        return tool_error(f"أداة Dazai 0.5 تعذّرت: {exc}")


def _dazai_v050_note_edit(function_args: dict[str, Any], session_id: Optional[str] = None) -> None:
    try:
        from dazai_agent.v050 import runtime as v050

        v050.note_file_edit(function_args, session_id=session_id)
    except Exception as exc:
        logger.debug("dazai 0.5 edit note failed: %s", exc)


'''

CALLS_ANCHOR_HELPER = "def handle_function_call(\n    function_name: str, function_args: dict[str, Any], task_id: Optional[str] = None,"

CALLS_ANCHOR_POLICY = (
    '    if refusal := _dazai_policy_refusal(function_name, function_args):\n'
    '        return _emit(tool_error(refusal), status="blocked", error_type="dazai_policy", error_message=refusal)\n'
    '\n'
    "    # Tool Search bridge: tool_search / tool_describe are catalog reads handled\n"
)

CALLS_INSERT_POLICY = (
    '    if refusal := _dazai_policy_refusal(function_name, function_args):\n'
    '        return _emit(tool_error(refusal), status="blocked", error_type="dazai_policy", error_message=refusal)\n'
    '\n'
    '    if function_name in _DAZAI_V050_TOOL_NAMES:\n'
    '        return _emit(\n'
    '            _dazai_v050_tool_call(function_name, function_args, ids, session_id),\n'
    '            duration_ms=_elapsed_ms(start),\n'
    '        )\n'
    '\n'
    "    # Tool Search bridge: tool_search / tool_describe are catalog reads handled\n"
)

CALLS_ANCHOR_EDIT = (
    '        duration_ms = _elapsed_ms(start)\n'
    '        if policy_blocks:\n'
)

CALLS_INSERT_EDIT = (
    '        if function_name in _DAZAI_V050_EDIT_TOOLS:\n'
    '            _dazai_v050_note_edit(function_args, session_id)\n'
    '        duration_ms = _elapsed_ms(start)\n'
    '        if policy_blocks:\n'
)

AR_FEATURES = (
    "\n## 0.5.2 — أفكار من jcode (MIT)\n\n"
    "خمس إضافات على نمط jcode (jcode.sh، رخصة MIT)، عربية أولًا:\n\n"
    "- **وكلاء متوازيون**: الوكيل يشغّل وكلاء فرعيين في الخلفية (حتى 4 معًا) لكل واحد سياق مصغّر "
    "وقائمة أدوات مسموحة ومهلة، يبلّغون عن التقدّم ويرجعون النتيجة للمحادثة، ولوحة «الوكلاء» تعرض "
    "حالة كل واحد: يعمل / خلّص / فشل، مع نتيجته.\n"
    "- **جلسات خفيفة**: تعريفات الأدوات الكثيرة تبقى مؤجلة وتُحمَّل عند الطلب عبر `load_tools`، "
    "والملفات الكبيرة من السياق تُقرأ عند الحاجة فقط؛ لوحة الجلسات تعرض العدد والحالة.\n"
    "- **مهام بثقة متدرجة**: كل مهمة تحمل مستوى ثقة: تخميني / محتمل / متحقق جزئيًا / مؤكد، وإذا "
    "قفزت الثقة إلى «مؤكد» بلا المرور بـ«متحقق جزئيًا» يطلب المحرك فحصًا إضافيًا قبل الإغلاق، "
    "والشريحة تظهر بالعربية في واجهة المهام.\n"
    "- **أهداف قابلة للتسلّق**: الهدف العام يُقيَّم؛ إذا ما كان قابلًا للقياس يقترح المحرك هدفًا "
    "محددًا مع فحص (أمر أو اختبار أو مقياس) ويتابع التقدّم (الحالي/الأفضل/عدد الخطوات).\n"
    "- **فحص ذاتي قبل الإغلاق**: إذا عدّل الوكيل ملفات في المشروع يشغّل اختبارات المشروع إن "
    "وُجدت ويذكر نتيجتها في الجواب.\n\n"
    "الأدوات الجديدة: `spawn_subagent`، `list_subagents`، `agent_result`، `load_tools`، "
    "`sessions_status`، `todo_add`، `todo_confidence`، `todo_complete`، `todo_confirm`، "
    "`goal_set`، `goal_progress`، `selfcheck`، `finish_answer` — مربوطة في `tools/calls.py`، "
    "والتنفيذ في `dazai_agent/v050/` واللوحة في `apps/desktop/src/dazai-v050/`.\n\n"
)

AR_BULLET_NEW = (
    "- **وكلاء متوازيون**: حتى 4 وكلاء في الخلفية بسياق مصغّر وقائمة أدوات ومهلة، ولوحة «الوكلاء» "
    "بحالات يعمل / خلّص / فشل.\n"
    "- **جلسات خفيفة**: أدوات مؤجلة عبر `load_tools` وسياق يُقرأ عند الحاجة.\n"
    "- **مهام بثقة متدرجة**: تخميني / محتمل / متحقق جزئيًا / مؤكد، وفحص إضافي عند القفز إلى «مؤكد».\n"
    "- **أهداف قابلة للتسلّق**: هدف قابل للقياس مع فحص وتتبع للتقدّم.\n"
    "- **فحص ذاتي**: تشغيل اختبارات المشروع بعد تعديل الملفات وذكر النتيجة."
)

EN_FEATURES = (
    "\n### Dazai 0.5 orchestration (ideas from jcode, MIT)\n\n"
    "- **Parallel sub-agents**: up to 4 background workers, each with a mini-context, a tool "
    "whitelist, a timeout and progress updates; the «الوكلاء» panel shows each one as "
    "يعمل / خلّص / فشل with its result.\n"
    "- **Lightweight sessions**: rare tool definitions stay deferred behind `load_tools`, big "
    "context files load on demand, and the panel shows session count and status.\n"
    "- **Confidence-stepped todos**: every task carries تخميني / محتمل / متحقق جزئيًا / مؤكد; "
    "a jump straight to «مؤكد» asks for one extra self-check before it closes.\n"
    "- **Hill-climbable goals**: open-ended goals are checked for measurability; when they are "
    "not, the agent proposes a concrete objective with a check (command, test or metric) and "
    "tracks progress.\n"
    "- **Self-check pass**: before finalizing an answer after file edits, the project's tests "
    "run when present and their result is reported.\n\n"
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def replace_all(rel: str, old: str, new: str, changed: list[str]) -> None:
    if not (ROOT / rel).exists():
        return
    text = read(rel)
    if old not in text:
        return
    write(rel, text.replace(old, new))
    if rel not in changed:
        changed.append(rel)


def patch_calls(changed: list[str]) -> None:
    rel = "tools/calls.py"
    text = read(rel)
    if "_dazai_v050_tool_call" not in text:
        if CALLS_ANCHOR_HELPER not in text:
            raise RuntimeError("tools/calls.py: handle_function_call anchor not found")
        text = text.replace(CALLS_ANCHOR_HELPER, CALLS_HELPERS + CALLS_ANCHOR_HELPER, 1)
    if "if function_name in _DAZAI_V050_TOOL_NAMES:" not in text:
        if CALLS_ANCHOR_POLICY not in text:
            raise RuntimeError("tools/calls.py: policy anchor not found")
        text = text.replace(CALLS_ANCHOR_POLICY, CALLS_INSERT_POLICY, 1)
    if "if function_name in _DAZAI_V050_EDIT_TOOLS:" not in text:
        if CALLS_ANCHOR_EDIT not in text:
            raise RuntimeError("tools/calls.py: edit anchor not found")
        text = text.replace(CALLS_ANCHOR_EDIT, CALLS_INSERT_EDIT, 1)
    if text != read(rel):
        write(rel, text)
        changed.append(rel)


def patch_package_json(changed: list[str]) -> None:
    rel = "apps/desktop/package.json"
    data = json.loads(read(rel))
    if data.get("version") == VERSION:
        return
    data["version"] = VERSION
    write(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    changed.append(rel)


def patch_version_scripts(changed: list[str]) -> None:
    for rel in (".github/scripts/dazai_prepare.py", ".github/scripts/dazai_rebrand.py", ".github/scripts/dazai_model.py"):
        path = ROOT / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        new = text.replace("0.4.2", VERSION).replace("0.4.1", VERSION)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(rel)
    rel = ".github/scripts/dazai_v042_patch.py"
    replace_all(rel, '"الإصدار الحالي 0.4.2."', '"الإصدار الحالي 0.5.2."', changed)
    replace_all(rel, '"Current version: 0.4.2."', '"Current version: 0.5.2."', changed)


def patch_readmes(changed: list[str]) -> None:
    rel = "README.ar.md"
    text = read(rel)
    if "## 0.5.2" not in text and "## التشغيل على ويندوز" in text:
        text = text.replace("## التشغيل على ويندوز", AR_FEATURES + "## التشغيل على ويندوز", 1)
    text = text.replace("الإصدار 0.3.0", "الإصدار 0.5.2")
    if "python tests/test_dazai_v050.py" not in text:
        text = text.replace(
            "python tests/test_dazai_policy.py\n",
            "python tests/test_dazai_policy.py\npython tests/test_dazai_v050.py\n",
            1,
        )
    if text != read(rel):
        write(rel, text)
        changed.append(rel)

    rel = "README.md"
    text = read(rel)
    text = text.replace("الإصدار الحالي 0.4.2.", "الإصدار الحالي 0.5.2.")
    text = text.replace("Current version: 0.4.2.", "Current version: 0.5.2.")
    if "Dazai 0.5 orchestration" not in text:
        install_anchor = "### Install on Windows"
        bullet_anchor = "- **Subagents**: parallel work in isolated sessions.\n"
        if install_anchor in text:
            text = text.replace(install_anchor, EN_FEATURES + install_anchor, 1)
        elif bullet_anchor in text:
            text = text.replace(bullet_anchor, bullet_anchor + EN_FEATURES, 1)
    if "**وكلاء متوازيون**" not in text:
        anchor = "## المزايا\n\n"
        if anchor in text:
            text = text.replace(anchor, anchor + AR_BULLET_NEW + "\n\n", 1)
    if text != read(rel):
        write(rel, text)
        changed.append(rel)


def main() -> int:
    changed: list[str] = []
    patch_calls(changed)
    patch_package_json(changed)
    patch_version_scripts(changed)
    patch_readmes(changed)
    print("0.5.2 patch changed:" if changed else "0.5.2 patch already applied")
    for item in changed:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
