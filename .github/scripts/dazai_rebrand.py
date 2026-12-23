#!/usr/bin/env python3
"""Dazai rebrand (0.3.2): take Hermes out of every app surface.

Idempotent CI-time pass run after the other prepare patches. It rewrites
source files (UI strings, menus, messages, settings, window titles, CLI
command, registrations, paths, env vars) to Dazai / دزاي naming and renames
files and folders whose own names carry the old brand. Only legal attribution
(LICENSE, CREDITS, README*, the Iki license) keeps the original names.

Old user data paths stay compatible: the rebrand only changes identifiers;
`apps/desktop/electron/data-paths.mjs` already migrates the old app-data
folder to DazaiAgent and falls back to the legacy location when it exists.

Run from the repository root:  python .github/scripts/dazai_rebrand.py
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SKIP_DIRS = {
    '.git', 'node_modules', 'dist', 'build', 'release', '.github',
    '__pycache__', '.venv', 'venv', 'tmp', 'coverage', '.next', 'artifacts',
}
LEGAL_FILES = {
    'LICENSE', 'LICENSE.md', 'LICENSE.txt', 'CREDITS.md', 'IKI-LICENSE.txt',
    'check_no_hermes.py', 'dazai_rebrand.py',
}
LEGAL_PREFIXES = ('README', 'LICENSE.')
BINARY_EXT = {
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.icns', '.pdf', '.zip',
    '.gz', '.woff', '.woff2', '.ttf', '.otf', '.so', '.dll', '.exe', '.dylib',
    '.pyc', '.mp3', '.mp4', '.wav', '.ogg', '.m4a', '.wasm', '.node', '.asar',
}

# Longest / most specific first, then the generic word.
REPLACEMENTS = [
    ('hermesagent.com', 'github.com/haiderbyte/dazai-agent'),
    ('HermesAgent', 'DazaiAgent'),
    ('hermes-agent', 'dazai-agent'),
    ('hermes_agent', 'dazai_agent'),
    ('HERMES_AGENT', 'DAZAI_AGENT'),
    ('Hermes Agent', 'Dazai Agent'),
    ('HERMES AGENT', 'DAZAI AGENT'),
    ('Hermes', 'Dazai'),
    ('HERMES', 'DAZAI'),
    ('hermes', 'dazai'),
]


def is_legal(rel: Path) -> bool:
    name = rel.name
    if name in LEGAL_FILES:
        return True
    if any(name.startswith(p) for p in LEGAL_PREFIXES):
        return True
    return False


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = p.relative_to(ROOT)
            if rel.parts and rel.parts[0] == '.github':
                continue
            yield p, rel


def rename_paths() -> list[str]:
    renamed: list[str] = []
    all_paths = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        rel_dir = Path(dirpath).relative_to(ROOT)
        if rel_dir.parts and rel_dir.parts[0] == '.github':
            continue
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            rel = p.relative_to(ROOT)
            if is_legal(rel):
                continue
            if 'hermes' in name.lower():
                all_paths.append(p)
    # deepest first so children move before parents
    for p in sorted(all_paths, key=lambda x: len(x.parts), reverse=True):
        if not p.exists():
            continue
        new_name = p.name
        for old, new in REPLACEMENTS:
            new_name = new_name.replace(old, new)
        if 'hermes' in new_name.lower():
            new_name = re.sub('hermes', 'dazai', new_name, flags=re.I)
        target = p.with_name(new_name)
        if target.exists():
            continue
        p.rename(target)
        renamed.append(f"{p.relative_to(ROOT)} -> {target.relative_to(ROOT)}")
    return renamed


def rewrite_text() -> list[str]:
    changed: list[str] = []
    for p, rel in iter_files():
        if is_legal(rel):
            continue
        if p.suffix.lower() in BINARY_EXT:
            continue
        try:
            text = p.read_text(encoding='utf-8')
        except (UnicodeDecodeError, IsADirectoryError):
            continue
        if 'hermes' not in text.lower():
            continue
        new = text
        for old, rep in REPLACEMENTS:
            new = new.replace(old, rep)
        if new != text:
            p.write_text(new, encoding='utf-8')
            changed.append(str(rel))
    return changed


def set_version(version: str = '0.3.2') -> bool:
    path = ROOT / 'apps/desktop/package.json'
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('version') == version:
        return False
    data['version'] = version
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return True


def main() -> int:
    renamed = rename_paths()
    changed = rewrite_text()
    versioned = set_version('0.3.2')
    marker = ROOT / '.dazai-rebranded'
    if not marker.exists():
        marker.write_text('Dazai Agent 0.3.2: rebrand applied\n', encoding='utf-8')
    print(f"rebrand: renamed {len(renamed)} paths, rewrote {len(changed)} files"
          + (", version -> 0.3.2" if versioned else ""))
    for item in renamed:
        print(f"  mv {item}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
