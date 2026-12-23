"""Dazai companion policy: capability gates, the shell guardbox and the exec
approval prompt.

Reads the same ``dazai-companion.json`` the Electron settings window writes
(under HERMES_HOME). Kept to the standard library so it can be unit-tested
without the Hermes environment. Every entry point fails open on an internal
error: a policy bug must not brick every tool.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sys
import time
from pathlib import Path
from typing import Any, Optional

CONFIG_FILE_NAME = "dazai-companion.json"
APPROVALS_DIR_NAME = "dazai-approvals"
DESKTOP_MARKER_NAME = ".desktop-active"
DEFAULT_APPROVAL_TIMEOUT = 120.0

CAPABILITY_LABELS = {
    "shell": "أوامر النظام",
    "browser": "التحكم بالمتصفح",
    "camera": "الكاميرا",
    "screen": "الشاشة (لقطات)",
    "location": "الموقع",
    "tts": "النطق (TTS)",
    "stt": "السماع (STT/ميكروفون)",
}

DEFAULT_CAPABILITIES = {
    "shell": False,
    "browser": False,
    "camera": False,
    "screen": False,
    "location": False,
    "tts": True,
    "stt": False,
}

GUARD_PRESETS: dict[str, dict[str, Any]] = {
    "strict": {"cwd_scope": "workspace", "network": "deny", "clipboard": "deny", "timeout_ms": 15_000},
    "balanced": {"cwd_scope": "workspace-home", "network": "prompt", "clipboard": "prompt", "timeout_ms": 60_000},
    "open": {"cwd_scope": "anywhere", "network": "allow", "clipboard": "allow", "timeout_ms": 300_000},
}

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "capabilities": dict(DEFAULT_CAPABILITIES),
    "guardbox": {"preset": "balanced", "allowRoots": []},
    "hotkeys": {"voiceInput": "Ctrl+Alt+Shift+V", "companionSettings": "Ctrl+Alt+;"},
    "approvals": {"allow": [], "deny": []},
    "muted": False,
    "companionWindow": {"enabled": True, "alwaysOnTop": True},
    "minimizeToTray": True,
}

_NETWORK_RE = re.compile(
    r"\b(?:curl|wget|nc|ncat|netcat|telnet|ssh|scp|sftp|ftp)\b"
    r"|\b(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm|Start-BitsTransfer)\b"
    r"|\b(?:npm|pnpm|yarn|bun)\s+(?:install|i|add|update|publish)\b"
    r"|\b(?:pip3?|uv\s+pip)\s+install\b"
    r"|\bgit\s+(?:clone|fetch|pull|push|submodule)\b"
    r"|\bdocker\s+(?:pull|push|login|compose\s+pull)\b"
    r"|\b(?:apt-get|apt|dnf|apk|brew)\s+(?:install|update|upgrade)\b"
    r"|https?://",
    re.IGNORECASE,
)

_CLIPBOARD_RE = re.compile(
    r"\b(?:clip|pbcopy|pbpaste|xclip|xsel|wl-copy|wl-paste|Set-Clipboard|Get-Clipboard|xdotool)\b",
    re.IGNORECASE,
)

_SHELL_TOOLS = {"terminal", "read_terminal", "close_terminal", "execute_code", "process", "shell", "bash", "run_command"}
_CAMERA_TOOLS = {"camera", "camera_capture", "webcam", "take_photo"}
_SCREEN_TOOLS = {"screenshot", "screen_capture", "take_screenshot", "screen_shot", "computer", "computer_use"}
_LOCATION_TOOLS = {"location", "get_location", "geolocation", "geocode"}
_TTS_TOOLS = {"tts", "text_to_speech", "speak", "say"}
_STT_TOOLS = {"stt", "speech_to_text", "transcribe", "voice_input", "listen"}

_config_cache: dict[str, Any] = {"key": None, "config": None}


def hermes_home() -> Path:
    home = os.environ.get("HERMES_HOME")
    if home:
        return Path(home).expanduser()
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        if appdata:
            candidate = Path(appdata) / "DazaiAgent"
            if candidate.exists():
                return candidate
    return Path.home() / ".hermes"


def config_path() -> Path:
    override = os.environ.get("DAZAI_COMPANION_CONFIG")
    if override:
        return Path(override).expanduser()
    return hermes_home() / CONFIG_FILE_NAME


def _deep_merge(base: dict[str, Any], raw: Any) -> dict[str, Any]:
    merged = json.loads(json.dumps(base))
    if not isinstance(raw, dict):
        return merged
    caps = raw.get("capabilities")
    if isinstance(caps, dict):
        for key in DEFAULT_CAPABILITIES:
            value = caps.get(key)
            if isinstance(value, bool):
                merged["capabilities"][key] = value
    guard = raw.get("guardbox")
    if isinstance(guard, dict):
        preset = guard.get("preset")
        if preset in GUARD_PRESETS:
            merged["guardbox"]["preset"] = preset
        roots = guard.get("allowRoots")
        if isinstance(roots, list):
            merged["guardbox"]["allowRoots"] = [r.strip() for r in roots if isinstance(r, str) and r.strip()][:32]
    approvals = raw.get("approvals")
    if isinstance(approvals, dict):
        for name in ("allow", "deny"):
            values = approvals.get(name)
            if isinstance(values, list):
                merged["approvals"][name] = [v.strip() for v in values if isinstance(v, str) and v.strip()][:200]
    if isinstance(raw.get("muted"), bool):
        merged["muted"] = raw["muted"]
    return merged


def load_config(path: Optional[Path] = None) -> dict[str, Any]:
    file = path or config_path()
    try:
        stat = file.stat()
        key = (str(file), stat.st_mtime_ns, stat.st_size)
        if _config_cache.get("key") == key and _config_cache.get("config") is not None:
            return _config_cache["config"]
        raw = json.loads(file.read_text(encoding="utf-8"))
        config = _deep_merge(DEFAULT_CONFIG, raw)
        _config_cache["key"] = key
        _config_cache["config"] = config
        return config
    except Exception:
        return json.loads(json.dumps(DEFAULT_CONFIG))


def capability_for_tool(tool_name: str) -> Optional[str]:
    name = (tool_name or "").strip().lower()
    if not name:
        return None
    if name in _SHELL_TOOLS:
        return "shell"
    if name in _CAMERA_TOOLS or name.endswith("_camera"):
        return "camera"
    if name in _SCREEN_TOOLS or "screenshot" in name or name.startswith("computer"):
        return "screen"
    if name in _LOCATION_TOOLS or "location" in name:
        return "location"
    if name in _TTS_TOOLS or name.endswith("_tts") or "text_to_speech" in name:
        return "tts"
    if name in _STT_TOOLS or name.endswith("_stt") or "speech_to_text" in name:
        return "stt"
    if "browser" in name:
        return "browser"
    return None


def normalize_pattern(command: str) -> str:
    first_line = str(command or "").strip().splitlines()[0].strip() if str(command or "").strip() else ""
    if not first_line:
        return ""
    tokens = first_line.split()
    program = tokens[0].strip("'\"")
    program = re.split(r"[\\/]", program)[-1] or program
    candidate = ""
    for token in tokens[1:]:
        if token.startswith("-") or re.match(r"^[A-Za-z_]\w*=", token):
            continue
        candidate = token.strip("'\"")
        break
    subcommand = candidate if re.match(r"^[A-Za-z][A-Za-z0-9_-]*$", candidate) else ""
    return " ".join(part for part in (program, subcommand) if part)[:80]


def _is_within(parent: str, child: str) -> bool:
    try:
        parent_path = Path(parent).expanduser().resolve()
        child_path = Path(child).expanduser().resolve()
    except Exception:
        return False
    try:
        child_path.relative_to(parent_path)
        return True
    except ValueError:
        return False


def evaluate_command(config: dict[str, Any], command: str, cwd: Optional[str] = None) -> dict[str, Any]:
    preset_name = config.get("guardbox", {}).get("preset", "balanced")
    rule = GUARD_PRESETS.get(preset_name, GUARD_PRESETS["balanced"])
    pattern = normalize_pattern(command)
    reasons: list[str] = []
    base = {
        "pattern": pattern,
        "timeoutMs": rule["timeout_ms"],
        "reasons": reasons,
        "preset": preset_name,
        "matched": "preset",
    }

    if not config.get("capabilities", {}).get("shell", False):
        return {**base, "decision": "deny", "messageAr": "صلاحية «أوامر النظام» معطّلة. فعّلها من إعدادات رفيق دزاي ← الصلاحيات."}

    if not str(command or "").strip():
        return {**base, "decision": "deny", "messageAr": "الأمر فارغ."}

    approvals = config.get("approvals", {})
    if pattern and pattern in approvals.get("deny", []):
        return {**base, "decision": "deny", "matched": "deny-list", "messageAr": f"هذا الأمر مرفوض دائمًا: {pattern}"}

    working_dir = cwd or os.getcwd()
    if rule["cwd_scope"] != "anywhere":
        roots = [os.getcwd(), *config.get("guardbox", {}).get("allowRoots", [])]
        if rule["cwd_scope"] == "workspace-home":
            roots.extend([str(Path.home()), os.environ.get("TEMP", ""), os.environ.get("TMPDIR", ""), "/tmp"])
        roots = [root for root in roots if root]
        if roots and not any(_is_within(root, working_dir) for root in roots):
            reasons.append("cwd-outside-workspace" if rule["cwd_scope"] == "workspace" else "cwd-outside-workspace-home")
            return {
                **base,
                "decision": "deny",
                "messageAr": "صارم: مجلد العمل خارج مجلد المشروع." if rule["cwd_scope"] == "workspace"
                else "متوازن: مجلد العمل خارج مجلد المشروع ومجلد المستخدم.",
            }

    text = str(command or "")
    if _NETWORK_RE.search(text):
        reasons.append("network")
        if rule["network"] == "deny":
            return {**base, "decision": "deny", "messageAr": "صارم: أوامر الشبكة ممنوعة في هذا الوضع."}
    if _CLIPBOARD_RE.search(text):
        reasons.append("clipboard")
        if rule["clipboard"] == "deny":
            return {**base, "decision": "deny", "messageAr": "صارم: أوامر الحافظة ممنوعة في هذا الوضع."}

    if pattern and pattern in approvals.get("allow", []):
        return {**base, "decision": "allow", "matched": "allow-list", "messageAr": f"مسموح دائمًا: {pattern}"}

    return {**base, "decision": "prompt", "matched": "approval", "messageAr": f"يتطلب موافقتك قبل التشغيل: {pattern or command}"}


def _desktop_bridge_active() -> bool:
    marker = config_path().parent / APPROVALS_DIR_NAME / DESKTOP_MARKER_NAME
    try:
        return (time.time() - marker.stat().st_mtime) < 45
    except Exception:
        return False


def _approval_timeout() -> float:
    try:
        return float(os.environ.get("DAZAI_APPROVAL_TIMEOUT", DEFAULT_APPROVAL_TIMEOUT))
    except ValueError:
        return DEFAULT_APPROVAL_TIMEOUT


def _save_allow_pattern(pattern: str) -> None:
    """Record an "always for this command" choice in the shared config file."""
    file = config_path()
    try:
        raw = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    except Exception:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    approvals = raw.get("approvals") if isinstance(raw.get("approvals"), dict) else {}
    allow = approvals.get("allow") if isinstance(approvals.get("allow"), list) else []
    deny = approvals.get("deny") if isinstance(approvals.get("deny"), list) else []
    allow = [entry for entry in allow if entry != pattern] + [pattern]
    deny = [entry for entry in deny if entry != pattern]
    raw["approvals"] = {"allow": allow[:200], "deny": deny[:200]}
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, file)
    _config_cache["key"] = None


def request_approval(command: str, pattern: str, cwd: Optional[str], evaluation: dict[str, Any]) -> str:
    """Ask the desktop app for a decision through the approvals directory.

    Returns "once", "always", "deny" or "timeout". Without a live desktop
    bridge (CLI runs) it returns "unavailable" so the caller leaves the
    decision to Hermes' own approval gate instead of hanging.
    """
    if os.environ.get("DAZAI_APPROVAL_PROMPT", "1") == "0":
        return "unavailable"
    if not _desktop_bridge_active():
        return "unavailable"
    approvals_dir = config_path().parent / APPROVALS_DIR_NAME / "pending"
    try:
        approvals_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        return "unavailable"
    request_id = secrets.token_hex(8)
    request_file = approvals_dir / f"{request_id}.request.json"
    decision_file = approvals_dir / f"{request_id}.decision.json"
    payload = {
        "id": request_id,
        "command": command,
        "cwd": cwd or os.getcwd(),
        "pattern": pattern,
        "preset": evaluation.get("preset"),
        "reasons": evaluation.get("reasons", []),
        "messageAr": evaluation.get("messageAr", ""),
        "createdAt": int(time.time() * 1000),
    }
    tmp = request_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, request_file)
    deadline = time.monotonic() + _approval_timeout()
    choice = "timeout"
    try:
        while time.monotonic() < deadline:
            if decision_file.exists():
                try:
                    decision = json.loads(decision_file.read_text(encoding="utf-8"))
                    answer = decision.get("choice") if isinstance(decision, dict) else None
                    if answer in ("once", "always", "deny"):
                        choice = answer
                        break
                except Exception:
                    pass
            time.sleep(0.2)
    finally:
        for path in (request_file, decision_file):
            try:
                path.unlink()
            except Exception:
                pass
    if choice == "always" and pattern:
        try:
            _save_allow_pattern(pattern)
        except Exception:
            pass
    return choice


def _extract_command(args: dict[str, Any]) -> str:
    for key in ("command", "cmd", "script"):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def guard_tool_call(tool_name: str, args: Optional[dict[str, Any]]) -> Optional[str]:
    """Return an Arabic refusal when the Dazai policy blocks this tool call, else None."""
    config = load_config()
    capability = capability_for_tool(tool_name)
    if capability and not config["capabilities"].get(capability, DEFAULT_CAPABILITIES[capability]):
        label = CAPABILITY_LABELS.get(capability, capability)
        return f"⛔ صلاحية «{label}» معطّلة في إعدادات رفيق دزاي. فعّلها من «الإعدادات ← الصلاحيات» ثم أعد المحاولة."

    if capability != "shell" or not isinstance(args, dict):
        return None

    command = _extract_command(args)
    if not command:
        return None

    cwd = args.get("workdir") if isinstance(args.get("workdir"), str) else None
    evaluation = evaluate_command(config, command, cwd)
    decision = evaluation["decision"]
    if decision == "allow":
        _clamp_timeout(args, evaluation.get("timeoutMs"))
        return None
    if decision == "deny":
        return f"⛔ {evaluation['messageAr']}"

    choice = request_approval(command, evaluation["pattern"], cwd, evaluation)
    if choice in ("once", "always"):
        _clamp_timeout(args, evaluation.get("timeoutMs"))
        return None
    if choice == "deny":
        return f"🚫 رفض المستخدم تشغيل الأمر: {command[:200]}"
    if choice == "timeout":
        return f"⏳ انتهت مهلة انتظار الموافقة على تشغيل الأمر: {command[:200]}"
    # No desktop bridge (CLI / server runs): leave approval to Hermes' own gate.
    return None


def _clamp_timeout(args: dict[str, Any], timeout_ms: Any) -> None:
    try:
        limit_seconds = max(1, int(timeout_ms) // 1000)
    except Exception:
        return
    value = args.get("timeout")
    if isinstance(value, (int, float)) and value > limit_seconds:
        args["timeout"] = limit_seconds
