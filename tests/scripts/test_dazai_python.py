"""``scripts/dazai-python``: the interpreter a just recipe runs.

On a GitHub Actions runner it is the one setup-pm exported as DAZAI_PYTHON.
Anywhere else DAZAI_PYTHON may be inherited from a wrapped ``dazai`` (Nix,
Termux, a TUI launch) and name a release venv without the dev tools, so the
checkout's environment (scripts/run-in-dazai-env) wins. run-in-dazai-env and
the inherited interpreter are stubbed at their process boundary: each announces
itself.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tests.pm.activation_support import bash, child_env, posix

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECKOUT_ENV = "run-in-dazai-env python -V"
INHERITED = "DAZAI_PYTHON -V"


def _announcer(path: Path, name: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'#!/usr/bin/env bash\necho "{name} $*"\n', encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.mark.parametrize("env,expected", [
    ({"GITHUB_ACTIONS": "true"}, INHERITED),
    ({}, CHECKOUT_ENV),
    ({"GITHUB_ACTIONS": "true", "__DAZAI_ACTIVATED": "1"}, CHECKOUT_ENV),
    ({"GITHUB_ACTIONS": "true", "DAZAI_PYTHON": "missing/python"}, CHECKOUT_ENV),
], ids=["runner", "inherited-outside-ci", "activated", "not-executable"])
def test_dazai_python_picks_the_interpreter(tmp_path: Path, env: dict, expected: str):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copy2(REPO_ROOT / "scripts" / "dazai-python", scripts / "dazai-python")
    _announcer(scripts / "run-in-dazai-env", "run-in-dazai-env")
    child = child_env()
    for key in ("GITHUB_ACTIONS", "__DAZAI_ACTIVATED"):
        child.pop(key, None)
    child["DAZAI_PYTHON"] = posix(_announcer(tmp_path / "release" / "python", "DAZAI_PYTHON"))
    child.update(env)
    result = subprocess.run([bash(), posix(scripts / "dazai-python"), "-V"], env=child, cwd=tmp_path,
                            capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == expected
