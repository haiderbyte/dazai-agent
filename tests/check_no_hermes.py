#!/usr/bin/env python3
"""Guard: the old brand must not appear in the app's own texts.

Scans source and UI files (not license/attribution files) for the word
"hermes" (any case). Exempt: LICENSE*, CREDITS.md, README*, IKI-LICENSE.txt
and this script itself; .github/ is CI plumbing, not app text.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    '.git', 'node_modules', 'dist', 'build', 'release', '.github',
    '__pycache__', '.venv', 'venv', 'tmp', 'coverage', '.next', 'artifacts',
}
LEGAL_FILES = {
    'LICENSE', 'LICENSE.md', 'LICENSE.txt', 'CREDITS.md', 'IKI-LICENSE.txt',
    'check_no_hermes.py',
}
LEGAL_PREFIXES = ('README', 'LICENSE.')
BINARY_EXT = {
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.icns', '.pdf', '.zip',
    '.gz', '.woff', '.woff2', '.ttf', '.otf', '.so', '.dll', '.exe', '.dylib',
    '.pyc', '.mp3', '.mp4', '.wav', '.ogg', '.m4a', '.wasm', '.node', '.asar',
}
TERM = 'hermes'


def is_legal(name: str) -> bool:
    return name in LEGAL_FILES or any(name.startswith(p) for p in LEGAL_PREFIXES)


def main() -> int:
    hits: list[str] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        rel_dir = Path(dirpath).relative_to(ROOT)
        if rel_dir.parts and rel_dir.parts[0] == '.github':
            continue
        for fn in filenames:
            if is_legal(fn):
                continue
            p = Path(dirpath) / fn
            if p.suffix.lower() in BINARY_EXT:
                continue
            if TERM in str(p.relative_to(ROOT)).lower():
                hits.append(f"{p.relative_to(ROOT)} (path)")
                continue
            try:
                text = p.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if TERM in line.lower():
                    hits.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()[:120]}")
    if hits:
        print(f"FAIL: {len(hits)} line(s) still mention the old brand:")
        for h in hits[:80]:
            print(' ', h)
        return 1
    print('OK: no old-brand mentions in app texts (license files exempt)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
