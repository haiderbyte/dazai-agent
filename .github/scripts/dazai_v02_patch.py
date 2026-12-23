#!/usr/bin/env python3
"""One-time, idempotent source patches for Dazai Agent 0.2.0 (companion
behaviours): wires the Dazai bridge into Electron main/preload, adds the aux
window branches to the renderer entry, hooks the Python tool-call path into
dazai_policy, and bumps the desktop package version.

Run from the repository root: python .github/scripts/dazai_v02_patch.py
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def edit(rel: str, old: str, new: str) -> bool:
    path = ROOT / rel
    if not path.exists():
        raise SystemExit(f"missing file: {rel}")
    text = path.read_text(encoding="utf-8")
    if new in text:
        return False
    if old not in text:
        raise SystemExit(f"anchor not found in {rel}: {old[:80]!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return True


MAIN_IMPORT_OLD = "import { createMinimizeToTray } from './minimize-to-tray'\n"
MAIN_IMPORT_NEW = (
    "import { createMinimizeToTray } from './minimize-to-tray'\n"
    "import { type DazaiCompanionBridge, createDazaiCompanionBridge } from './dazai-companion-bridge'\n"
)

MAIN_BRIDGE_OLD = "  log: rememberLog\n})\nregisterLocalGatewayService({"
MAIN_BRIDGE_NEW = "  log: rememberLog\n})\nlet dazaiBridge: DazaiCompanionBridge | null = null\nregisterLocalGatewayService({"

MAIN_ATTACH_OLD = "  minimizeToTray.registerWindow(createdMainWindow, { closeToTray: true })\n"
MAIN_ATTACH_NEW = (
    "  minimizeToTray.registerWindow(createdMainWindow, { closeToTray: true })\n"
    "  dazaiBridge?.attachMainWindow(createdMainWindow)\n"
)

MAIN_START_OLD = (
    "  applyQuickEntrySettings(readQuickEntrySettings())\n"
    "  const bootRenderer = DEV_SERVER ? null : resolveRendererIndexWithMissing()\n"
    "  const bootRendererUrl = DEV_SERVER || pathToFileURL(bootRenderer!.index).toString()\n"
    "  installCommandScreenshot({ rendererUrl: bootRendererUrl })\n"
    "  installHudModifierTap({\n"
    "    rendererUrl: bootRendererUrl,\n"
    "    summon: () => {\n"
    "      if (!isQuittingForHandoff && !backendShutdown.hasStarted()) {\n"
    "        openHudWindow(null, null)\n"
    "      }\n"
    "    }\n"
    "  })\n"
)
MAIN_START_NEW = MAIN_START_OLD + (
    "  dazaiBridge = createDazaiCompanionBridge({\n"
    "    appVersion: () => app.getVersion(),\n"
    "    getMainWindow: () => mainWindow,\n"
    "    hermesHome: HERMES_HOME,\n"
    "    iconPath: getAppIconPath,\n"
    "    log: rememberLog,\n"
    "    preloadPath: PRELOAD_PATH,\n"
    "    quitApp: () => app.quit(),\n"
    "    recentLogs: () => hermesLog.slice(-200),\n"
    "    rendererUrl: bootRendererUrl,\n"
    "    showMainWindow: () => {\n"
    "      const win = mainWindow\n"
    "      if (!win || win.isDestroyed()) {\n"
    "        return\n"
    "      }\n"
    "      if (win.isMinimized()) {\n"
    "        win.restore()\n"
    "      }\n"
    "      if (process.platform === 'win32') {\n"
    "        win.setSkipTaskbar(false)\n"
    "      }\n"
    "      win.show()\n"
    "      win.focus()\n"
    "    }\n"
    "  })\n"
    "  dazaiBridge.start()\n"
)

PRELOAD_OLD = "  getBootProgress: () => ipcRenderer.invoke('hermes:boot-progress:get'),\n"
PRELOAD_NEW = """  dazai: {
    getConfig: () => ipcRenderer.invoke('hermes:dazai:config:get'),
    setConfig: patch => ipcRenderer.invoke('hermes:dazai:config:set', patch),
    onConfigChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('hermes:dazai:config-changed', listener)

      return () => ipcRenderer.removeListener('hermes:dazai:config-changed', listener)
    },
    onAction: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('hermes:dazai:action', listener)

      return () => ipcRenderer.removeListener('hermes:dazai:action', listener)
    },
    evaluateCommand: request => ipcRenderer.invoke('hermes:dazai:guardbox:evaluate', request),
    approvalCurrent: () => ipcRenderer.invoke('hermes:dazai:approval:current'),
    approvalDecide: (id, choice) => ipcRenderer.invoke('hermes:dazai:approval:decide', { id, choice }),
    onApprovalRequest: callback => {
      const listener = (_event, request) => callback(request)
      ipcRenderer.on('hermes:dazai:approval-request', listener)

      return () => ipcRenderer.removeListener('hermes:dazai:approval-request', listener)
    },
    diagnostics: () => ipcRenderer.invoke('hermes:dazai:diagnostics'),
    openSettings: () => ipcRenderer.invoke('hermes:dazai:open-settings'),
    openCompanion: () => ipcRenderer.invoke('hermes:dazai:companion:open'),
    newChat: () => ipcRenderer.invoke('hermes:dazai:new-chat'),
    removeApproval: (list, pattern) => ipcRenderer.invoke('hermes:dazai:approvals:remove', { list, pattern }),
    addApproval: (list, pattern) => ipcRenderer.invoke('hermes:dazai:approvals:add', { list, pattern })
  },
""" + PRELOAD_OLD

GLOBAL_OLD = (
    "      onOpenFindBarRequested?: (callback: () => void) => () => void\n"
    "    }\n"
    "  }\n"
    "}\n"
)
GLOBAL_NEW = (
    "      onOpenFindBarRequested?: (callback: () => void) => () => void\n"
    "      // Dazai companion: config, hotkeys, approvals and diagnostics (electron/dazai-companion-bridge.ts).\n"
    "      dazai?: DazaiDesktopBridge\n"
    "    }\n"
    "  }\n"
    "}\n"
)
GLOBAL_APPEND = """

export interface DazaiHotkeyStatus {
  accelerator: string
  error: 'invalid' | 'taken' | null
  registered: boolean
}

export interface DazaiGuardEvaluation {
  decision: 'allow' | 'deny' | 'prompt'
  matched: string
  messageAr: string
  needsApproval: boolean
  pattern: string
  reasons: string[]
  timeoutMs: number
}

export interface DazaiApprovalRequest {
  command: string
  createdAt?: number
  cwd?: string
  id: string
  messageAr?: string
  pattern: string
  preset?: string
  reasons?: string[]
}

export interface DazaiDiagnostics {
  appVersion: string
  configPath: string
  electron: string
  hermesHome: string
  model: string | null
  node: string
  platform: string
  provider: string | null
  recentErrors: string[]
}

export interface DazaiDesktopBridge {
  addApproval: (list: 'allow' | 'deny', pattern: string) => Promise<unknown>
  approvalCurrent: () => Promise<DazaiApprovalRequest | null>
  approvalDecide: (id: string, choice: 'always' | 'deny' | 'once') => Promise<{ ok: boolean }>
  diagnostics: () => Promise<DazaiDiagnostics>
  evaluateCommand: (request: { command: string; cwd?: string | null }) => Promise<DazaiGuardEvaluation>
  getConfig: () => Promise<{ config: Record<string, unknown>; hotkeys: Record<string, DazaiHotkeyStatus> }>
  newChat: () => Promise<{ ok: boolean }>
  onAction: (callback: (payload: { action: string }) => void) => () => void
  onApprovalRequest: (callback: (request: DazaiApprovalRequest) => void) => () => void
  onConfigChanged: (callback: (snapshot: { config: { muted?: boolean } }) => void) => () => void
  openCompanion: () => Promise<{ ok: boolean }>
  openSettings: () => Promise<{ ok: boolean }>
  removeApproval: (list: 'allow' | 'deny', pattern: string) => Promise<unknown>
  setConfig: (patch: Record<string, unknown>) => Promise<{ config: Record<string, unknown>; hotkeys: Record<string, DazaiHotkeyStatus> }>
}
"""

MAIN_TSX_OLD = """} else if (winParam === 'wake') {
  void import('./app/wake-indicator/wake-indicator-root').then(({ mountWakeIndicator }) => mountWakeIndicator())
} else {"""
MAIN_TSX_NEW = """} else if (winParam === 'wake') {
  void import('./app/wake-indicator/wake-indicator-root').then(({ mountWakeIndicator }) => mountWakeIndicator())
} else if (winParam === 'dazai-companion') {
  void import('./app/dazai-companion/companion-root').then(({ mountDazaiCompanionWindow }) => mountDazaiCompanionWindow())
} else if (winParam === 'dazai-settings') {
  void import('./app/dazai-settings/dazai-settings-root').then(({ mountDazaiSettings }) => mountDazaiSettings())
} else if (winParam === 'dazai-approval') {
  void import('./app/dazai-approval/approval-root').then(({ mountDazaiApproval }) => mountDazaiApproval())
} else {"""

CALLS_HELPER = '''def _dazai_policy_refusal(function_name: str, function_args: dict[str, Any]) -> Optional[str]:
    """Dazai companion policy: capability gates and the shell guardbox (dazai_policy.py).

    Fail-open on an internal error so a policy bug never bricks every tool.
    """
    try:
        import dazai_policy

        return dazai_policy.guard_tool_call(function_name, function_args) or None
    except Exception as _err:
        logger.debug("dazai policy check failed: %s", _err)
        return None


def handle_function_call('''

CALLS_HOOK_OLD = '''    def _emit(result: Any, **extra: Any) -> Any:
        """Emit post_tool_call with this call's identity fields; returns *result*."""
        _emit_post_tool_call_hook(function_name=function_name, function_args=function_args, result=result,
                                  **asdict(ids), middleware_trace=list(trace), **extra)
        return result
'''
CALLS_HOOK_NEW = CALLS_HOOK_OLD + '''
    if refusal := _dazai_policy_refusal(function_name, function_args):
        return _emit(tool_error(refusal), status="blocked", error_type="dazai_policy", error_message=refusal)
'''


def main() -> int:
    changed: list[str] = []

    if edit("apps/desktop/electron/main.ts", MAIN_IMPORT_OLD, MAIN_IMPORT_NEW):
        changed.append("main.ts:import")
    if edit("apps/desktop/electron/main.ts", MAIN_BRIDGE_OLD, MAIN_BRIDGE_NEW):
        changed.append("main.ts:bridge-var")
    if edit("apps/desktop/electron/main.ts", MAIN_ATTACH_OLD, MAIN_ATTACH_NEW):
        changed.append("main.ts:attach")
    if edit("apps/desktop/electron/main.ts", MAIN_START_OLD, MAIN_START_NEW):
        changed.append("main.ts:start")

    if edit("apps/desktop/electron/preload.ts", PRELOAD_OLD, PRELOAD_NEW):
        changed.append("preload.ts:dazai")

    if edit("apps/desktop/src/global.d.ts", GLOBAL_OLD, GLOBAL_NEW):
        changed.append("global.d.ts:bridge")
    global_path = ROOT / "apps/desktop/src/global.d.ts"
    global_text = global_path.read_text(encoding="utf-8")
    if "export interface DazaiDesktopBridge" not in global_text:
        global_path.write_text(global_text + GLOBAL_APPEND, encoding="utf-8")
        changed.append("global.d.ts:types")

    if edit("apps/desktop/src/main.tsx", MAIN_TSX_OLD, MAIN_TSX_NEW):
        changed.append("main.tsx:aux-windows")

    package_path = ROOT / "apps/desktop/package.json"
    package_text = package_path.read_text(encoding="utf-8")
    if '"version": "0.0.0"' in package_text:
        package_path.write_text(package_text.replace('"version": "0.0.0"', '"version": "0.2.0"', 1), encoding="utf-8")
        changed.append("package.json:0.2.0")

    if edit("tools/calls.py", "def handle_function_call(", CALLS_HELPER):
        changed.append("tools/calls.py:helper")
    if edit("tools/calls.py", CALLS_HOOK_OLD, CALLS_HOOK_NEW):
        changed.append("tools/calls.py:hook")

    print("changed:" if changed else "already up to date")
    for item in changed:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
