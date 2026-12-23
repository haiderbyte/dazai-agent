"""Resolve DAZAI_HOME for standalone skill scripts.

Skill scripts may run outside the Dazai process (system Python, nix env,
CI) where ``dazai_constants`` is not importable.  This module provides the
same ``get_dazai_home()`` contract without requiring it on ``sys.path``.

When ``dazai_constants`` IS available it is used directly so profile
resolution and any future enhancements are picked up automatically.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dazai_constants import get_dazai_home
except (ModuleNotFoundError, ImportError):

    def get_dazai_home() -> Path:
        """Return the Dazai home directory (default: ``~/.dazai``)."""
        val = os.environ.get("DAZAI_HOME", "").strip()
        return Path(val) if val else Path.home() / ".dazai"
