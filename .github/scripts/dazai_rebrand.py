#!/usr/bin/env python3
"""Dazai rebrand (0.3.2+, fixed in 0.4.0): take Hermes out of every app surface.

Idempotent CI-time pass. Earlier versions skipped any directory named
``build`` or ``artifacts`` everywhere, which left ``@/hermes`` imports inside
``apps/desktop/src/app/artifacts`` and the root ``scripts/build`` untouched and
broke the renderer build. 0.4.0 skips only real dependency/output folders
anywhere plus the generated desktop output folders by relative path.

It rewrites source files (UI strings, menus, messages, settings, window
titles, CLI command, registrations, paths, env vars) to Dazai / دزاي naming
and renames files and folders whose own names carry the old brand. Only legal
attribution (LICENSE, CREDITS, README*, the Iki license, this script and the
guard test) keeps the original names.

Old user data paths stay compatible: the rebrand only changes identifiers;
apps/desktop/electron/data-paths.mjs already migrates the old app-data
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

# Directory names skipped at any depth (dependencies, caches, VCS).
SKIP_DIR_NAMES = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache",
    ".mypy_cache", ".ruff_cache",
}
# Output folders skipped by path relative to the repository root.
SKIP_REL_PREFIXES = {
    "apps/desktop/dist",
    "apps/desktop/build",
    "apps/desktop/release",
    "apps/desktop/out",
    "coverage",
    ".next",
    "tmp",
}
LEGAL_FILES = {
    "LICENSE", "LICENSE.md", "LICENSE.txt", "CREDITS.md", "IKI-LICENSE.txt",
    "check_no_hermes.py", "dazai_rebrand.py",
}
LEGAL_PREFIXES = ("README", "LICENSE.")
BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".icns", ".pdf", ".zip",
    ".gz", ".woff", ".woff2", ".ttf", ".otf", ".so", ".dll", ".exe", ".dylib",
    ".pyc", ".mp3", ".mp4", ".wav", ".ogg", ".m4a", ".wasm", ".node", ".asar",
    ".iki",
}

# Longest / most specific first, then the generic word.
REPLACEMENTS = [
    ("hermesagent.com", "github.com/haiderbyte/dazai-agent"),
    ("HermesAgent", "DazaiAgent"),
    ("hermes-agent", "dazai-agent"),
    ("hermes_agent", "dazai_agent"),
    ("HERMES_AGENT", "DAZAI_AGENT"),
    ("Hermes Agent", "Dazai Agent"),
    ("HERMES AGENT", "DAZAI AGENT"),
    ("Hermes", "Dazai"),
    ("HERMES", "DAZAI"),
    ("hermes", "dazai"),
]


def is_legal(rel: Path) -> bool:
    name = rel.name
    if name in LEGAL_FILES:
        return True
    if any(name.startswith(p) for p in LEGAL_PREFIXES):
        return True
    if rel.parts and rel.parts[0] == ".github":
        return True
    return False


def _skip_dir(rel_parts: tuple[str, ...]) -> bool:
    if any(part in SKIP_DIR_NAMES for part in rel_parts):
        return True
    rel = "/".join(rel_parts).lower()
    for pref in SKIP_REL_PREFIXES:
        if rel == pref or rel.startswith(pref + "/"):
            return True
    return False


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = Path(dirpath).relative_to(ROOT)
        dirnames[:] = [d for d in dirnames if not _skip_dir(rel_dir.parts + (d,))]
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = p.relative_to(ROOT)
            yield p, rel


def rename_paths() -> list[str]:
    renamed: list[str] = []
    all_paths: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = Path(dirpath).relative_to(ROOT)
        dirnames[:] = [d for d in dirnames if not _skip_dir(rel_dir.parts + (d,))]
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            rel = p.relative_to(ROOT)
            if is_legal(rel):
                continue
            if "hermes" in name.lower():
                all_paths.append(p)
    # deepest first so children move before parents
    for p in sorted(all_paths, key=lambda x: len(x.parts), reverse=True):
        if not p.exists():
            continue
        new_name = p.name
        for old, new in REPLACEMENTS:
            new_name = new_name.replace(old, new)
        if "hermes" in new_name.lower():
            new_name = re.sub("hermes", "dazai", new_name, flags=re.I)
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
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, IsADirectoryError, PermissionError):
            continue
        if "hermes" not in text.lower():
            continue
        new = text
        for old, rep in REPLACEMENTS:
            new = new.replace(old, rep)
        if new != text:
            p.write_text(new, encoding="utf-8")
            changed.append(str(rel))
    return changed


def set_version(version: str = "0.4.0") -> bool:
    path = ROOT / "apps/desktop/package.json"
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") == version:
        return False
    data["version"] = version
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def main() -> int:
    renamed = rename_paths()
    changed = rewrite_text()
    versioned = set_version("0.4.0")
    marker = ROOT / ".dazai-rebranded"
    if not marker.exists():
        marker.write_text("Dazai Agent 0.4.0: rebrand applied\n", encoding="utf-8")
    print(f"rebrand: renamed {len(renamed)} paths, rewrote {len(changed)} files"
          + (", version -> 0.4.0" if versioned else ""))
    for item in renamed:
        print(f"  mv {item}")
    for item in changed[:60]:
        print(f"  edit {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
