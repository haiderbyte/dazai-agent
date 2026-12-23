#!/usr/bin/env python3
"""Dazai Agent 0.4.2 build fixes. Idempotent; runs in the CI prepare job.

1. @ikijs/format refuses loop clips that animate procedural parameters
   (blink, breath and the ambient sway stay host-driven), so the Dazai model
   loops must not carry ParamBreath or ParamAmbientSway curves.
2. dazai_rebrand.py reset apps/desktop/package.json to 0.4.0 on every
   prepare; keep the product version at 0.4.2 instead.

Run from the repository root:  python .github/scripts/dazai_v042_fix.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

MODEL = ".github/scripts/dazai_model.py"
REBRAND = ".github/scripts/dazai_rebrand.py"

LOOP_CURVE_LINES = (
    '                {"parameter": "ParamBreath", "keys": [[0, 0], [2.25, 1], [4.5, 0], [6.75, 1], [9, 0]]},\n',
    '                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [2.4, 0.7], [4.8, 0.1], [7.2, -0.6], [9, 0]]},\n',
    '                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [4, 0.6], [9, 0]]},\n',
    '                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [4.5, 0.5], [9, -0.2], [13.5, 0.4], [18, 0]]},\n',
    '                {"parameter": "ParamAmbientSway", "keys": [[0, 0], [3, 0.5], [6, -0.3], [9, 0.4], [12, 0]]},\n',
)


def fix_model_loops(changed: list[str]) -> None:
    path = ROOT / MODEL
    text = path.read_text(encoding="utf-8")
    new = text
    for line in LOOP_CURVE_LINES:
        new = new.replace(line, "")
    if new != text:
        path.write_text(new, encoding="utf-8")
        changed.append(MODEL)


def fix_rebrand_version(changed: list[str]) -> None:
    path = ROOT / REBRAND
    text = path.read_text(encoding="utf-8")
    if "0.4.0" not in text:
        return
    path.write_text(text.replace("0.4.0", "0.4.2"), encoding="utf-8")
    changed.append(REBRAND)


def main() -> int:
    changed: list[str] = []
    fix_model_loops(changed)
    fix_rebrand_version(changed)
    print("0.4.2 fix changed:" if changed else "0.4.2 fix already applied")
    for item in changed:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
