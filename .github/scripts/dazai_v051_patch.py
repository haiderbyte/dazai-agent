#!/usr/bin/env python3
r'''Dazai Agent 0.5.1: wire the 0.5 orchestration features to the real engine (CI prepare).

Idempotent; run from the repository root:  python .github/scripts/dazai_v051_patch.py
Patches existing files only; the new modules and tests are committed in the same round.
'''

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "0.5.2"

RUN_AGENT_ANCHOR = "        init_agent(self, **init_kwargs)\n"
RUN_AGENT_INSERT = (
    "        init_agent(self, **init_kwargs)\n"
    "        # Dazai Agent 0.5.1: register the real sub-agent runner with the 0.5 runtime.\n"
    '        if getattr(self, "platform", None) != "subagent" and not getattr(self, "_dazai_subagent", False):\n'
    "            try:\n"
    "                from dazai_agent.v050.engine_runner import configure_engine\n"
    "\n"
    "                configure_engine(self)\n"
    "            except Exception:\n"
    "                pass\n"
)

CONV_HELPER = r'''def _dazai_v051_finish_answer(agent: Any, result: Any) -> Any:
    """0.5.1: append the self-check test result to an answer that edited files."""
    try:
        if not isinstance(result, dict) or result.get("failed") or result.get("interrupted"):
            return result
        text = result.get("final_response")
        if not isinstance(text, str) or not text.strip():
            return result
        from dazai_agent.v050.engine_runner import apply_selfcheck_to_answer

        updated = apply_selfcheck_to_answer(text, agent)
        if updated and updated != text:
            result["final_response"] = updated
            messages = result.get("messages")
            if (
                isinstance(messages, list)
                and messages
                and isinstance(messages[-1], dict)
                and messages[-1].get("role") == "assistant"
            ):
                messages[-1]["content"] = updated
    except Exception:
        pass
    return result


'''

CONV_RETURN_ANCHOR = (
    "    from agent.reply_delivery import export_pending_reply\n"
    "    export_pending_reply(agent, result)\n"
    "    return result\n"
)
CONV_RETURN_INSERT = (
    "    from agent.reply_delivery import export_pending_reply\n"
    "    export_pending_reply(agent, result)\n"
    "    result = _dazai_v051_finish_answer(agent, result)\n"
    "    return result\n"
)

BRIDGE_CONST_ANCHOR = "const APPROVAL_POLL_MS = 600\n"
BRIDGE_CONST_INSERT = (
    "const APPROVAL_POLL_MS = 600\n"
    "const V050_STATE_FILE = 'v050-state.json'\n"
    "const V050_POLL_MS = 400\n"
)

BRIDGE_STATE_ANCHOR = "  const configFile = path.join(deps.dazaiHome, DAZAI_CONFIG_FILE)\n"
BRIDGE_STATE_INSERT = (
    "  const configFile = path.join(deps.dazaiHome, DAZAI_CONFIG_FILE)\n"
    "  const v050StateFile = path.join(deps.dazaiHome, V050_STATE_FILE)\n"
    "  let lastV050Raw = ''\n"
    "  let v050Watcher: ((curr: fs.Stats, prev: fs.Stats) => void) | null = null\n"
)

BRIDGE_HELPERS_ANCHOR = "  // IPC must exist before any window loads its renderer.\n"
BRIDGE_HELPERS_INSERT = r'''  function readV050State(): unknown {
    try {
      const raw = fs.readFileSync(v050StateFile, 'utf8')

      return raw.trim() ? JSON.parse(raw) : null
    } catch {
      return null
    }
  }

  function broadcastV050State(): void {
    let raw = ''

    try {
      raw = fs.readFileSync(v050StateFile, 'utf8')
    } catch {
      return
    }

    if (!raw.trim() || raw === lastV050Raw) {
      return
    }

    let parsed: unknown = null

    try {
      parsed = JSON.parse(raw)
    } catch {
      return
    }

    lastV050Raw = raw

    for (const win of BrowserWindow.getAllWindows()) {
      if (!win.isDestroyed()) {
        win.webContents.send('dazai:dazai:v050-state', parsed)
      }
    }
  }

  // IPC must exist before any window loads its renderer.
'''

BRIDGE_IPC_ANCHOR = "  ipcMain.handle('dazai:dazai:diagnostics', () => diagnostics())\n"
BRIDGE_IPC_INSERT = (
    "  ipcMain.handle('dazai:dazai:diagnostics', () => diagnostics())\n"
    "  ipcMain.handle('dazai:dazai:v050-state:get', () => readV050State())\n"
)

BRIDGE_WATCH_ANCHOR = "      fs.watchFile(configFile, { interval: 1500, persistent: false }, configWatcher)\n"
BRIDGE_WATCH_INSERT = (
    "      fs.watchFile(configFile, { interval: 1500, persistent: false }, configWatcher)\n"
    "      v050Watcher = (curr: fs.Stats, prev: fs.Stats) => {\n"
    "        if (curr.mtimeMs === prev.mtimeMs) {\n"
    "          return\n"
    "        }\n"
    "        broadcastV050State()\n"
    "      }\n"
    "      fs.watchFile(v050StateFile, { interval: V050_POLL_MS, persistent: false }, v050Watcher)\n"
    "      broadcastV050State()\n"
)

BRIDGE_DISPOSE_ANCHOR = (
    "      if (configWatcher) {\n"
    "        fs.unwatchFile(configFile, configWatcher)\n"
    "        configWatcher = null\n"
    "      }\n"
)
BRIDGE_DISPOSE_INSERT = (
    "      if (configWatcher) {\n"
    "        fs.unwatchFile(configFile, configWatcher)\n"
    "        configWatcher = null\n"
    "      }\n"
    "\n"
    "      if (v050Watcher) {\n"
    "        fs.unwatchFile(v050StateFile, v050Watcher)\n"
    "        v050Watcher = null\n"
    "      }\n"
)

PRELOAD_ANCHOR = "    diagnostics: () => ipcRenderer.invoke('dazai:dazai:diagnostics'),\n"
PRELOAD_INSERT = (
    "    diagnostics: () => ipcRenderer.invoke('dazai:dazai:diagnostics'),\n"
    "    v050State: () => ipcRenderer.invoke('dazai:dazai:v050-state:get'),\n"
    "    onV050State: callback => {\n"
    "      const listener = (_event, payload) => callback(payload)\n"
    "      ipcRenderer.on('dazai:dazai:v050-state', listener)\n"
    "\n"
    "      return () => ipcRenderer.removeListener('dazai:dazai:v050-state', listener)\n"
    "    },\n"
)

PANEL_OLD_READER = """function bridgeStateReader(): (() => Promise<unknown>) | null {
  if (typeof window === 'undefined') {
    return null
  }

  const desktop = (window as unknown as { dazaiDesktop?: { dazai?: { v050State?: () => Promise<unknown> } } })
    .dazaiDesktop
  const reader = desktop?.dazai?.v050State

  return typeof reader === 'function' ? reader : null
}
"""

PANEL_NEW_READER = """type V050Bridge = {
  v050State?: () => Promise<unknown>
  onV050State?: (callback: (raw: unknown) => void) => (() => void) | void
}

function bridgeApi(): V050Bridge | null {
  if (typeof window === 'undefined') {
    return null
  }

  const desktop = (window as unknown as { dazaiDesktop?: { dazai?: V050Bridge } }).dazaiDesktop

  return desktop?.dazai ?? null
}

function bridgeStateReader(): (() => Promise<unknown>) | null {
  const reader = bridgeApi()?.v050State

  return typeof reader === 'function' ? reader : null
}
"""

PANEL_OLD_EFFECT = """  useEffect(() => {
    reload()
    const onState = (event: Event) => {
      const detail = (event as CustomEvent).detail

      if (detail && typeof detail === 'object') {
        const next = normalizeV050State(detail)
        setState(next)
        try {
          localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
        } catch {
          // ignore storage failures
        }
      }
    }
    const onStorage = () => reload()

    window.addEventListener(STATE_EVENT, onState)
    window.addEventListener('storage', onStorage)

    return () => {
      window.removeEventListener(STATE_EVENT, onState)
      window.removeEventListener('storage', onStorage)
    }
  }, [reload])
"""

PANEL_NEW_EFFECT = """  useEffect(() => {
    reload()
    const applyRaw = (raw: unknown) => {
      if (!raw || typeof raw !== 'object') {
        return
      }

      const next = normalizeV050State(raw)
      setState(next)
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
      } catch {
        // ignore storage failures
      }
    }
    const onState = (event: Event) => {
      const detail = (event as CustomEvent).detail

      if (detail && typeof detail === 'object') {
        applyRaw(detail)
      }
    }
    const onStorage = () => reload()
    const bridge = bridgeApi()
    let unsubscribe: (() => void) | void
    if (bridge && typeof bridge.onV050State === 'function') {
      unsubscribe = bridge.onV050State(applyRaw)
    }
    // Fallback polling: picks up state changes even when no push arrives.
    const timer = window.setInterval(() => {
      const reader = bridgeStateReader()
      if (reader) {
        reader()
          .then(raw => {
            if (raw && typeof raw === 'object') {
              applyRaw(raw)
            }
          })
          .catch(() => {})
      }
    }, 1500)

    window.addEventListener(STATE_EVENT, onState)
    window.addEventListener('storage', onStorage)

    return () => {
      window.removeEventListener(STATE_EVENT, onState)
      window.removeEventListener('storage', onStorage)
      window.clearInterval(timer)
      if (typeof unsubscribe === 'function') {
        unsubscribe()
      }
    }
  }, [reload])
"""

AR_SECTION = (
    "\n## 0.5.1 — ربط الميزات بالمحرك\n\n"
    "- **الوكلاء الفرعيون يعملون فعلًا**: كل وكيل فرعي يُشغَّل كنموذج حقيقي بنفس مزوّد وموديل "
    "المحادثة الرئيسية، بقائمة رسائل مستقلة خاصة به، وأدواته المسموحة فقط (shell/web/قراءة ملفات) "
    "وبنفس سياسة الموافقات.\n"
    "- **نتائج الوكلاء ترجع للمحادثة**: عند اكتمال وكيل تصل خلاصته كرسالة مع أول أداة تالية، "
    "ولوحة «الوكلاء» تقرأ `v050-state.json` مباشرة وتتحدّث لحظيًا مع تحديث دوري احتياطي.\n"
    "- **الفحص الذاتي في الجواب العادي**: إذا عدّل الوكيل ملفات، يُشغَّل فحص المشروع تلقائيًا "
    "ويُلحق ناتجه بالرد النهائي.\n\n"
)

EN_SECTION = (
    "\n### Dazai 0.5.1 engine wiring\n\n"
    "- **Sub-agents really run**: each sub-agent runs a real model call on the main chat's "
    "provider/model with its own small message list, whitelisted tools (shell/web/file read) "
    "and the same approval policy; its summary returns to the main conversation as a ready note.\n"
    "- **Live «الوكلاء» panel**: the Electron bridge tails `v050-state.json`, pushes it to the "
    "renderer, and the panel falls back to polling.\n"
    "- **Self-check in the normal answer**: editing files makes the final reply run the project "
    "tests and include their result.\n\n"
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def replace_one(rel: str, marker: str, anchor: str, replacement: str, changed: list[str]) -> None:
    text = read(rel)
    if marker in text:
        return
    if anchor not in text:
        raise RuntimeError(f"{rel}: anchor not found for {marker!r}")
    write(rel, text.replace(anchor, replacement, 1))
    if rel not in changed:
        changed.append(rel)


def patch_run_agent(changed: list[str]) -> None:
    replace_one("run_agent.py", "configure_engine(self)", RUN_AGENT_ANCHOR, RUN_AGENT_INSERT, changed)


def patch_conversation_loop(changed: list[str]) -> None:
    rel = "agent/conversation_loop.py"
    text = read(rel)
    if "def _dazai_v051_finish_answer" not in text:
        anchor = "def run_conversation(\n"
        if anchor not in text:
            raise RuntimeError(f"{rel}: run_conversation anchor not found")
        text = text.replace(anchor, CONV_HELPER + anchor, 1)
        write(rel, text)
        changed.append(rel)
    replace_one(rel, "result = _dazai_v051_finish_answer(agent, result)", CONV_RETURN_ANCHOR, CONV_RETURN_INSERT, changed)


def patch_desktop(changed: list[str]) -> None:
    rel = "apps/desktop/electron/dazai-companion-bridge.ts"
    replace_one(rel, "const V050_STATE_FILE", BRIDGE_CONST_ANCHOR, BRIDGE_CONST_INSERT, changed)
    replace_one(rel, "const v050StateFile", BRIDGE_STATE_ANCHOR, BRIDGE_STATE_INSERT, changed)
    replace_one(rel, "function readV050State()", BRIDGE_HELPERS_ANCHOR, BRIDGE_HELPERS_INSERT, changed)
    replace_one(rel, "dazai:dazai:v050-state:get", BRIDGE_IPC_ANCHOR, BRIDGE_IPC_INSERT, changed)
    replace_one(rel, "v050Watcher = (curr", BRIDGE_WATCH_ANCHOR, BRIDGE_WATCH_INSERT, changed)
    replace_one(rel, "fs.unwatchFile(v050StateFile", BRIDGE_DISPOSE_ANCHOR, BRIDGE_DISPOSE_INSERT, changed)

    replace_one("apps/desktop/electron/preload.ts", "v050State: () =>", PRELOAD_ANCHOR, PRELOAD_INSERT, changed)

    rel = "apps/desktop/src/dazai-v050/DazaiV050Panel.tsx"
    replace_one(rel, "type V050Bridge", PANEL_OLD_READER, PANEL_NEW_READER, changed)
    replace_one(rel, "const applyRaw = (raw: unknown)", PANEL_OLD_EFFECT, PANEL_NEW_EFFECT, changed)

    rel = "apps/desktop/src/dazai-v050/labels.ts"
    text = read(rel)
    if "version: '0.5.1'" not in text:
        write(rel, text.replace("version: '0.5.0'", "version: '0.5.1'"))
        changed.append(rel)


def patch_versions(changed: list[str]) -> None:
    rel = "apps/desktop/package.json"
    data = json.loads(read(rel))
    if data.get("version") != VERSION:
        data["version"] = VERSION
        write(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        changed.append(rel)

    for rel in (
        ".github/scripts/dazai_prepare.py",
        ".github/scripts/dazai_rebrand.py",
        ".github/scripts/dazai_model.py",
        ".github/scripts/dazai_v050_patch.py",
    ):
        path = ROOT / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        new = text.replace("0.5.0", VERSION)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(rel)

    rel = "tests/test_dazai_v050.py"
    text = read(rel)
    new = text.replace('snapshot["version"], "0.5.0"', 'snapshot["version"], "0.5.1"')
    if new != text:
        write(rel, new)
        changed.append(rel)


def patch_readmes(changed: list[str]) -> None:
    rel = "README.ar.md"
    text = read(rel)
    if "## 0.5.1" not in text and "## التشغيل على ويندوز" in text:
        text = text.replace("## التشغيل على ويندوز", AR_SECTION + "## التشغيل على ويندوز", 1)
    text = text.replace("الإصدار 0.5.0", "الإصدار 0.5.1")
    if "python tests/test_dazai_v051.py" not in text:
        text = text.replace(
            "python tests/test_dazai_v050.py\n",
            "python tests/test_dazai_v050.py\npython tests/test_dazai_v051.py\n",
            1,
        )
    if text != read(rel):
        write(rel, text)
        changed.append(rel)

    rel = "README.md"
    text = read(rel)
    text = text.replace("Current version: 0.5.0.", "Current version: 0.5.1.")
    if "Dazai 0.5.1 engine wiring" not in text and "### Install on Windows" in text:
        text = text.replace("### Install on Windows", EN_SECTION + "### Install on Windows", 1)
    if text != read(rel):
        write(rel, text)
        changed.append(rel)


def main() -> int:
    changed: list[str] = []
    patch_run_agent(changed)
    patch_conversation_loop(changed)
    patch_desktop(changed)
    patch_versions(changed)
    patch_readmes(changed)
    print("0.5.1 patch changed:" if changed else "0.5.1 patch already applied")
    for item in changed:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
