"""Resolve DAZAI_HOME for standalone skill scripts.

Skill scripts may run outside the Dazai process (e.g. system Python,
nix env, CI) where ``dazai_constants`` is not importable.  This module
provides the same ``get_dazai_home()`` and ``display_dazai_home()``
contracts as ``dazai_constants`` without requiring it on ``sys.path``.

When ``dazai_constants`` IS available it is used directly so that any
future enhancements (profile resolution, Docker detection, etc.) are
picked up automatically.  The fallback path replicates the core logic
from ``dazai_constants.py`` using only the stdlib.

All scripts under ``google-workspace/scripts/`` should import from here
instead of duplicating the ``DAZAI_HOME = Path(os.getenv(...))`` pattern.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dazai_constants import display_dazai_home
    from dazai_constants import get_dazai_home
except (ModuleNotFoundError, ImportError):

    def get_dazai_home() -> Path:
        """Return the Dazai home directory (default: ~/.dazai).

        Mirrors ``dazai_constants.get_dazai_home()``."""
        val = os.environ.get("DAZAI_HOME", "").strip()
        return Path(val) if val else Path.home() / ".dazai"

    def display_dazai_home() -> str:
        """Return a user-friendly ``~/``-shortened display string.

        Mirrors ``dazai_constants.display_dazai_home()``."""
        home = get_dazai_home()
        try:
            return "~/" + home.relative_to(Path.home()).as_posix()
        except ValueError:
            return str(home)
