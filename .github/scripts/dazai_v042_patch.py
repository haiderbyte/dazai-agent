#!/usr/bin/env python3
"""Apply the Dazai Agent 0.4.2 changes to the desktop sources.

Idempotent: safe to run on every CI prepare job. Covers:

  * the round 140px companion window (circular avatar mask + thin mint ring,
    drag by pointer, click-through outside the circle, always on top)
  * the companion speech bubble window: appears above the circle, fades away
    after a few seconds, a new line replaces the old one, never stays on screen
  * the built-in «ابحث عن مهارات» (Find Skills) label in the Arabic skills UI
  * the 0.4.2 version strings in the prepare/model scripts and the README

Run from the repository root:  python .github/scripts/dazai_v042_patch.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

BRIDGE = "apps/desktop/electron/dazai-companion-bridge.ts"
PRELOAD = "apps/desktop/electron/preload.ts"
MAIN_TSX = "apps/desktop/src/main.tsx"
INSTALL_TSX = "apps/desktop/src/dazai-companion/install.tsx"
AR_CAPABILITIES = "apps/desktop/src/i18n/ar_capabilities.ts"
README = "README.md"


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    (ROOT / rel).write_text(text, encoding="utf-8")


def replace_once(rel: str, old: str, new: str, changed: list[str]) -> None:
    text = read(rel)
    if new in text:
        return
    if old not in text:
        raise RuntimeError(f"{rel}: anchor not found: {old[:70]!r}")
    write(rel, text.replace(old, new, 1))
    changed.append(rel)


def replace_region(rel: str, start: str, end: str, new: str, changed: list[str]) -> None:
    text = read(rel)
    if new.strip() in text:
        return
    i = text.find(start)
    j = text.find(end, i + len(start)) if i >= 0 else -1
    if i < 0 or j < 0:
        raise RuntimeError(f"{rel}: region not found ({start[:50]!r} .. {end[:50]!r})")
    write(rel, text[:i] + new + text[j:])
    changed.append(rel)


OPEN_COMPANION = '''  function openCompanionWindow(): void {
    if (companionWindow && !companionWindow.isDestroyed()) {
      companionWindow.showInactive()

      return
    }

    const display = screen.getPrimaryDisplay().workArea
    const x = Math.round(display.x + display.width - COMPANION_SIZE - 24)
    const y = Math.round(display.y + display.height - COMPANION_SIZE - 24)
    const isMac = process.platform === 'darwin'

    companionWindow = new BrowserWindow({
      width: COMPANION_SIZE,
      height: COMPANION_SIZE,
      x,
      y,
      frame: false,
      transparent: true,
      resizable: false,
      minimizable: false,
      maximizable: false,
      fullscreenable: false,
      skipTaskbar: !isMac,
      hasShadow: false,
      alwaysOnTop: config.companionWindow.alwaysOnTop,
      focusable: true,
      show: false,
      backgroundColor: '#00000000',
      webPreferences: { ...baseWebPreferences(), backgroundThrottling: false }
    })
    companionWindow.setAlwaysOnTop(config.companionWindow.alwaysOnTop, isMac ? 'floating' : 'screen-saver')
    companionWindow.setVisibleOnAllWorkspaces(true, isMac ? { visibleOnFullScreen: true } : undefined)
    companionWindow.setIgnoreMouseEvents(false)
    companionWindow.once('ready-to-show', () => companionWindow?.showInactive())
    companionWindow.on('closed', () => {
      companionWindow = null
      closeBubbleWindow()
    })
    loadWindow(companionWindow, 'dazai-companion', 'Companion window')
  }

  function ensureBubbleWindow(): BrowserWindow | null {
    if (!companionWindow || companionWindow.isDestroyed()) {
      return null
    }

    if (companionBubbleWindow && !companionBubbleWindow.isDestroyed()) {
      return companionBubbleWindow
    }

    const isMac = process.platform === 'darwin'
    companionBubbleWindow = new BrowserWindow({
      width: COMPANION_BUBBLE_WIDTH,
      height: COMPANION_BUBBLE_HEIGHT,
      frame: false,
      transparent: true,
      resizable: false,
      minimizable: false,
      maximizable: false,
      fullscreenable: false,
      skipTaskbar: true,
      hasShadow: false,
      alwaysOnTop: true,
      focusable: false,
      show: false,
      backgroundColor: '#00000000',
      webPreferences: { ...baseWebPreferences(), backgroundThrottling: false }
    })
    companionBubbleWindow.setAlwaysOnTop(true, isMac ? 'floating' : 'screen-saver')
    companionBubbleWindow.setVisibleOnAllWorkspaces(true, isMac ? { visibleOnFullScreen: true } : undefined)
    companionBubbleWindow.setIgnoreMouseEvents(true)
    companionBubbleWindow.on('closed', () => {
      companionBubbleWindow = null
    })
    loadWindow(companionBubbleWindow, 'dazai-bubble', 'Companion speech bubble')

    return companionBubbleWindow
  }

  function positionBubbleWindow(): void {
    if (
      !companionWindow ||
      !companionBubbleWindow ||
      companionWindow.isDestroyed() ||
      companionBubbleWindow.isDestroyed()
    ) {
      return
    }

    const [cx, cy] = companionWindow.getPosition()
    const [cw] = companionWindow.getSize()
    const area = screen.getDisplayNearestPoint({ x: cx + Math.round(cw / 2), y: cy }).workArea
    const targetX = cx + Math.round((cw - COMPANION_BUBBLE_WIDTH) / 2)
    const targetY = cy - COMPANION_BUBBLE_HEIGHT - 6
    const x = Math.min(Math.max(targetX, area.x), area.x + area.width - COMPANION_BUBBLE_WIDTH)
    const y = Math.min(Math.max(targetY, area.y), area.y + area.height - COMPANION_BUBBLE_HEIGHT)
    companionBubbleWindow.setPosition(Math.round(x), Math.round(y))
  }

  function sayInCompanion(text: string): void {
    if (!config.companionWindow.enabled) {
      return
    }

    const bubble = ensureBubbleWindow()

    if (!bubble) {
      return
    }

    positionBubbleWindow()
    const deliver = () => bubble.webContents.send('dazai:dazai:bubble:text', text)

    if (bubble.webContents.isLoading()) {
      bubble.webContents.once('did-finish-load', deliver)
    } else {
      deliver()
    }

    bubble.showInactive()
  }

  function closeBubbleWindow(): void {
    if (companionBubbleWindow && !companionBubbleWindow.isDestroyed()) {
      companionBubbleWindow.close()
    }

    companionBubbleWindow = null
  }

'''

IPC_HANDLERS = '''  ipcMain.handle('dazai:dazai:companion:open', () => {
    openCompanionWindow()

    return { ok: true }
  })
  ipcMain.on('dazai:dazai:companion:ignore-mouse', (_event, ignore) => {
    if (companionWindow && !companionWindow.isDestroyed()) {
      companionWindow.setIgnoreMouseEvents(Boolean(ignore), { forward: true })
    }
  })
  ipcMain.on('dazai:dazai:companion:move-by', (_event, delta) => {
    if (!companionWindow || companionWindow.isDestroyed()) {
      return
    }

    const record = delta && typeof delta === 'object' ? (delta as Record<string, unknown>) : {}
    const dx = typeof record.dx === 'number' ? Math.round(record.dx) : 0
    const dy = typeof record.dy === 'number' ? Math.round(record.dy) : 0

    if (!dx && !dy) {
      return
    }

    const [x, y] = companionWindow.getPosition()
    companionWindow.setPosition(x + dx, y + dy)

    if (companionBubbleWindow && !companionBubbleWindow.isDestroyed() && companionBubbleWindow.isVisible()) {
      positionBubbleWindow()
    }
  })
  ipcMain.on('dazai:dazai:companion:say', (_event, text) => {
    if (typeof text === 'string' && text.trim()) {
      sayInCompanion(text.trim())
    }
  })
  ipcMain.on('dazai:dazai:bubble:hidden', () => {
    if (companionBubbleWindow && !companionBubbleWindow.isDestroyed()) {
      companionBubbleWindow.hide()
    }
  })
'''

PRELOAD_ADDITIONS = '''    openCompanion: () => ipcRenderer.invoke('dazai:dazai:companion:open'),
    companionIgnoreMouse: ignore => ipcRenderer.send('dazai:dazai:companion:ignore-mouse', Boolean(ignore)),
    companionMoveBy: delta => ipcRenderer.send('dazai:dazai:companion:move-by', delta),
    companionSay: text => ipcRenderer.send('dazai:dazai:companion:say', text),
    onBubbleText: callback => {
      const listener = (_event, text) => callback(text)
      ipcRenderer.on('dazai:dazai:bubble:text', listener)

      return () => ipcRenderer.removeListener('dazai:dazai:bubble:text', listener)
    },
    bubbleHidden: () => ipcRenderer.send('dazai:dazai:bubble:hidden'),
'''


def patch_versions(changed: list[str]) -> None:
    for rel in (".github/scripts/dazai_prepare.py", ".github/scripts/dazai_model.py"):
        text = read(rel)
        if "0.4.1" not in text:
            continue
        write(rel, text.replace("0.4.1", "0.4.2"))
        changed.append(rel)


def patch_bridge(changed: list[str]) -> None:
    replace_once(
        BRIDGE,
        "const COMPANION_WIDTH = 300\nconst COMPANION_HEIGHT = 360\n",
        "const COMPANION_SIZE = 140\nconst COMPANION_BUBBLE_WIDTH = 280\nconst COMPANION_BUBBLE_HEIGHT = 104\n",
        changed,
    )
    replace_once(
        BRIDGE,
        "  let companionWindow: BrowserWindow | null = null\n",
        "  let companionWindow: BrowserWindow | null = null\n  let companionBubbleWindow: BrowserWindow | null = null\n",
        changed,
    )
    replace_region(BRIDGE, "  function openCompanionWindow(): void {\n", "  function closeCompanionWindow(): void {\n", OPEN_COMPANION, changed)
    replace_once(
        BRIDGE,
        "  ipcMain.handle('dazai:dazai:companion:open', () => {\n    openCompanionWindow()\n\n    return { ok: true }\n  })\n",
        IPC_HANDLERS,
        changed,
    )
    replace_once(
        BRIDGE,
        "      closeApprovalWindow()\n      closeCompanionWindow()\n",
        "      closeApprovalWindow()\n      closeCompanionWindow()\n      closeBubbleWindow()\n",
        changed,
    )


def patch_preload(changed: list[str]) -> None:
    replace_once(
        PRELOAD,
        "    openCompanion: () => ipcRenderer.invoke('dazai:dazai:companion:open'),\n",
        PRELOAD_ADDITIONS,
        changed,
    )


def patch_main(changed: list[str]) -> None:
    replace_once(
        MAIN_TSX,
        "} else if (winParam === 'dazai-companion') {\n",
        "} else if (winParam === 'dazai-bubble') {\n"
        "  void import('./app/dazai-companion/bubble-root').then(({ mountDazaiBubbleWindow }) => mountDazaiBubbleWindow())\n"
        "} else if (winParam === 'dazai-companion') {\n",
        changed,
    )


def patch_install(changed: list[str]) -> None:
    replace_once(
        INSTALL_TSX,
        "const AUX_WINDOWS = new Set(['dazai-approval', 'dazai-companion', 'dazai-settings'])\n",
        "const AUX_WINDOWS = new Set(['dazai-approval', 'dazai-bubble', 'dazai-companion', 'dazai-settings'])\n",
        changed,
    )


def patch_arabic_label(changed: list[str]) -> None:
    replace_once(
        AR_CAPABILITIES,
        "    searchSkills: 'البحث في المهارات',\n",
        "    searchSkills: 'ابحث عن مهارات',\n",
        changed,
    )


def patch_readme(changed: list[str]) -> None:
    replace_once(README, "الإصدار الحالي 0.3.0.", "الإصدار الحالي 0.4.2.", changed)
    replace_once(README, "Current version: 0.3.0.", "Current version: 0.4.2.", changed)
    replace_once(
        README,
        "- **مهارات**: إجراءات قابلة لإعادة الاستخدام يبنيها ويحسّنها بعد المهام المعقدة.\n",
        "- **مهارات**: إجراءات قابلة لإعادة الاستخدام يبنيها ويحسّنها بعد المهام المعقدة.\n"
        "- **ابحث عن مهارات**: مهارة مدمجة تبحث عن مهارة تناسب حاجتك وتعرض معاينتها وتثبّتها في `~/.dazai/skills` بعد موافقتك، مع رسالة عربية واضحة إذا انقطع الإنترنت.\n",
        changed,
    )
    replace_once(
        README,
        "- **Skills**: reusable procedures built and improved after complex tasks.\n",
        "- **Skills**: reusable procedures built and improved after complex tasks.\n"
        "- **Find Skills**: a built-in skill that searches for a skill matching your need, previews it, and installs it into `~/.dazai/skills` with your approval, with a clear Arabic message when offline.\n",
        changed,
    )
    replace_once(
        README,
        "في لوحة جانبية ونافذة عائمة فوق البرامج. تعود تلقائيًا لصورة ثابتة",
        "في لوحة جانبية ونافذة عائمة دائرية صغيرة (140 بكسل بإطار نعناعي رفيع) قابلة للسحب وفوق البرامج دائمًا، مع فقاعة كلام تختفي تلقائيًا بعد ثوانٍ. تعود تلقائيًا لصورة ثابتة",
        changed,
    )
    replace_once(
        README,
        "in a side panel and a floating always-on-top window. Falls back to a static image",
        "in a side panel and a small round floating always-on-top window (140px, thin mint ring, draggable) whose speech bubble fades away after a few seconds. Falls back to a static image",
        changed,
    )


def main() -> int:
    changed: list[str] = []
    patch_versions(changed)
    patch_bridge(changed)
    patch_preload(changed)
    patch_main(changed)
    patch_install(changed)
    patch_arabic_label(changed)
    patch_readme(changed)
    print("0.4.2 patch changed:" if changed else "0.4.2 patch already applied")
    for item in changed:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
