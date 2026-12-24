#!/usr/bin/env python3
"""Dazai Agent 0.5.2 pre-step: keep the 0.4.2 README patch runnable.

dazai_v042_patch.py refuses to run when README.md no longer carries its
own version anchors (it expects "Current version: 0.3.0." or its target
"Current version: 0.5.0."). Earlier bumps moved the line to 0.5.1, so
the prepare job failed on the next run. This step resets the English
version line to the anchor 0.4.2 expects; the chain 0.4.2 -> 0.5.1 ->
0.5.2 then advances it to the current version.

Idempotent; run from the repository root:  python .github/scripts/dazai_v052_pre.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    path = ROOT / "README.md"
    if not path.exists():
        print("README.md missing; nothing to reset")
        return 0
    text = path.read_text(encoding="utf-8")
    new = text
    for old in ("Current version: 0.5.0.", "Current version: 0.5.1.", "Current version: 0.5.2."):
        new = new.replace(old, "Current version: 0.3.0.")
    if new != text:
        path.write_text(new, encoding="utf-8")
        print("README.md version anchor reset for the 0.4.2 patch")
    else:
        print("README.md already at the 0.4.2 anchor")
    return 0


if __name__ == "__main__":
    sys.exit(main())
