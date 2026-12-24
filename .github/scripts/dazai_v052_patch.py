#!/usr/bin/env python3
r'''Dazai Agent 0.5.2: version bump for the single-file Windows installer release (CI prepare).

Idempotent; run from the repository root:  python .github/scripts/dazai_v052_patch.py
'''

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "0.5.2"

AR_SECTION = (
    "## 0.5.2 — مثبّت ويندوز بملف واحد\n\n"
    "- **DazaiAgent-Setup-0.5.2.exe**: ملف تثبيت واحد ينزّل ويشتغل مباشرة، يثبّت التطبيق في "
    "%LOCALAPPDATA%\\Programs\\DazaiAgent ويضيف اختصارًا في قائمة ابدأ وعلى سطح المكتب مع أيقونة دزاي، "
    "ومعه أداة إزالة، ويشغّل التطبيق في النهاية.\n"
    "- **DazaiAgent-win-x64.zip**: النسخة المحمولة تُرفع جنبه في نفس الإصدار.\n\n"
)

EN_SECTION = (
    "### Dazai 0.5.2 single-file Windows installer\n\n"
    "- **DazaiAgent-Setup-0.5.2.exe**: one file to download and run; installs to "
    "`%LOCALAPPDATA%\\Programs\\DazaiAgent` with Start menu and desktop shortcuts (Dazai icon), "
    "an uninstaller, and an option to launch the app at the end.\n"
    "- **DazaiAgent-win-x64.zip**: the portable build is still published beside it.\n\n"
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def replace_all(rel: str, old: str, new_value: str, changed: list[str]) -> None:
    path = ROOT / rel
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    if old not in text:
        return
    new = text.replace(old, new_value)
    if new != text:
        path.write_text(new, encoding="utf-8")
        if rel not in changed:
            changed.append(rel)


def patch_package(changed: list[str]) -> None:
    rel = "apps/desktop/package.json"
    data = json.loads(read(rel))
    if data.get("version") != VERSION:
        data["version"] = VERSION
        write(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        changed.append(rel)


def patch_labels(changed: list[str]) -> None:
    replace_all("dazai_agent/v050/labels.py", 'VERSION = "0.5.1"', 'VERSION = "' + VERSION + '"', changed)
    replace_all("apps/desktop/src/dazai-v050/labels.ts", "version: '0.5.1'", "version: '" + VERSION + "'", changed)


def patch_tests(changed: list[str]) -> None:
    replace_all(
        "tests/test_dazai_v050.py",
        'snapshot["version"], "0.5.1"',
        'snapshot["version"], "' + VERSION + '"',
        changed,
    )


def patch_scripts(changed: list[str]) -> None:
    for rel in (
        ".github/scripts/dazai_prepare.py",
        ".github/scripts/dazai_rebrand.py",
        ".github/scripts/dazai_model.py",
        ".github/scripts/dazai_v050_patch.py",
    ):
        replace_all(rel, "0.5.1", VERSION, changed)
    replace_all(
        ".github/scripts/dazai_v051_patch.py",
        'VERSION = "0.5.1"',
        'VERSION = "' + VERSION + '"',
        changed,
    )


def patch_readmes(changed: list[str]) -> None:
    rel = "README.ar.md"
    text = read(rel)
    new = text.replace("الإصدار 0.5.1", "الإصدار " + VERSION)
    if "## 0.5.2" not in new and "## 0.5.1" in new:
        new = new.replace("## 0.5.1", AR_SECTION + "## 0.5.1", 1)
    if new != text:
        write(rel, new)
        changed.append(rel)

    rel = "README.md"
    text = read(rel)
    new = text.replace("Current version: 0.5.1.", "Current version: " + VERSION + ".")
    if "Dazai 0.5.2 single-file" not in new and "### Dazai 0.5.1 engine wiring" in new:
        new = new.replace("### Dazai 0.5.1 engine wiring", EN_SECTION + "### Dazai 0.5.1 engine wiring", 1)
    if new != text:
        write(rel, new)
        changed.append(rel)


def main() -> int:
    changed: list[str] = []
    patch_package(changed)
    patch_labels(changed)
    patch_tests(changed)
    patch_scripts(changed)
    patch_readmes(changed)
    print("0.5.2 patch changed:" if changed else "0.5.2 patch already applied")
    for item in changed:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
