"""Self-check pass: before finalizing an answer that edited files, run project tests."""
from __future__ import annotations

import json
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional


@dataclass
class SelfCheckResult:
    ran: bool = False
    passed: Optional[bool] = None
    command: Optional[str] = None
    exit_code: Optional[int] = None
    output: str = ""
    summary: str = "لم يُشغَّل فحص بعد."

    def as_dict(self) -> dict[str, Any]:
        return {
            "ran": self.ran,
            "passed": self.passed,
            "command": self.command,
            "exit_code": self.exit_code,
            "summary": self.summary,
        }


def detect_test_command(root: Path) -> Optional[list[str]]:
    root = Path(root)
    package = root / "package.json"
    if package.exists():
        try:
            data = json.loads(package.read_text(encoding="utf-8"))
            script = str((data.get("scripts") or {}).get("test") or "").strip()
            if script and "no test specified" not in script.lower():
                return ["npm", "test", "--silent"]
        except Exception:
            pass
    has_pytest = (root / "pytest.ini").exists() or (root / "tests").is_dir() or (root / "test").is_dir()
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        try:
            if "pytest" in pyproject.read_text(encoding="utf-8", errors="replace"):
                has_pytest = True
        except Exception:
            pass
    setup_cfg = root / "setup.cfg"
    if setup_cfg.exists():
        try:
            if "pytest" in setup_cfg.read_text(encoding="utf-8", errors="replace"):
                has_pytest = True
        except Exception:
            pass
    if has_pytest:
        return ["python", "-m", "pytest", "-q"]
    makefile = root / "Makefile"
    if makefile.exists():
        try:
            if "test:" in makefile.read_text(encoding="utf-8", errors="replace"):
                return ["make", "test"]
        except Exception:
            pass
    return None


def run_checks(
    root: Path,
    runner: Optional[Callable[..., Any]] = None,
    timeout: float = 120.0,
    command: Optional[list[str]] = None,
) -> SelfCheckResult:
    root = Path(root)
    cmd = list(command) if command else detect_test_command(root)
    if not cmd:
        return SelfCheckResult(ran=False, passed=None, summary="الفحص الذاتي: ما لقيت اختبارات في المشروع.")
    shown = " ".join(shlex.quote(str(part)) for part in cmd)
    try:
        if runner is not None:
            proc = runner(cmd, root, timeout)
        else:
            proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return SelfCheckResult(
            ran=True,
            passed=False,
            command=shown,
            exit_code=None,
            output="",
            summary=f"الفحص الذاتي: انتهت المهلة ({timeout:g} ث) قبل أن يخلص `{shown}`.",
        )
    except FileNotFoundError:
        return SelfCheckResult(
            ran=True,
            passed=False,
            command=shown,
            exit_code=None,
            output="",
            summary=f"الفحص الذاتي: الأمر `{shown}` غير متوفّر.",
        )
    out = (str(getattr(proc, "stdout", "") or "") + "\n" + str(getattr(proc, "stderr", "") or "")).strip()
    code = int(getattr(proc, "returncode", 1))
    passed = code == 0
    tail = "\n".join(out.splitlines()[-6:])
    summary = f"الفحص الذاتي: {'نجحت' if passed else 'فشلت'} `{shown}` (رمز الخروج {code})."
    if tail:
        summary += "\n" + tail
    return SelfCheckResult(ran=True, passed=passed, command=shown, exit_code=code, output=out, summary=summary)


class SelfCheckPass:
    def __init__(self, root: Optional[Path] = None, runner: Optional[Callable[..., Any]] = None, timeout: float = 120.0):
        self.root = Path(root) if root else Path.cwd()
        self.runner = runner
        self.timeout = float(timeout)
        self.edited_files: list[str] = []
        self.last = SelfCheckResult()
        self._ran_for: set[str] = set()

    def note_edit(self, path: str) -> None:
        cleaned = str(path or "").strip()
        if cleaned and cleaned not in self.edited_files:
            self.edited_files.append(cleaned)

    @property
    def has_edits(self) -> bool:
        return any(path not in self._ran_for for path in self.edited_files)

    def run(self, command: Optional[list[str]] = None) -> SelfCheckResult:
        self.last = run_checks(self.root, runner=self.runner, timeout=self.timeout, command=command)
        return self.last

    def finish(self, answer: str, command: Optional[list[str]] = None) -> str:
        text = str(answer or "")
        pending = [path for path in self.edited_files if path not in self._ran_for]
        if not pending:
            return text
        self.run(command=command)
        self._ran_for.update(pending)
        if self.last.summary and self.last.summary not in text:
            return f"{text}\n\n{self.last.summary}".strip()
        return text
