// Dazai companion integration for the Electron main process: the Arabic tray
// menu, the always-on-top companion window, the companion settings window,
// global hotkeys, the shared config file, and the file-bridged exec approval
// prompt that the Python policy module waits on.

import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

import {
  app,
  BrowserWindow,
  globalShortcut,
  ipcMain,
  Menu,
  nativeImage,
  screen,
  Tray
} from 'electron'

import {
  applyApprovalChoice,
  applyDazaiConfigPatch,
  DAZAI_CONFIG_FILE,
  type DazaiCompanionConfig,
  sanitizeDazaiConfig
} from './dazai-companion-config'
import {
  DAZAI_GUARD_PRESET_DESCRIPTIONS,
  DAZAI_GUARD_PRESETS,
  evaluateGuardboxRequest,
  recordApprovalChoice
} from './dazai-guardbox'
import { createDazaiHotkeys, type DazaiHotkeyState } from './dazai-hotkeys'

const APPROVALS_DIR = 'dazai-approvals'
const PENDING_DIR = 'pending'
const DESKTOP_MARKER = '.desktop-active'
const APPROVAL_POLL_MS = 600
const V050_STATE_FILE = 'v050-state.json'
const V050_POLL_MS = 400
const HEARTBEAT_MS = 10_000
const APPROVAL_STALE_MS = 10 * 60 * 1000
const COMPANION_SIZE = 140
const COMPANION_BUBBLE_WIDTH = 280
const COMPANION_BUBBLE_HEIGHT = 104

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

export interface DazaiBridgeSnapshot {
  config: DazaiCompanionConfig
  hotkeys: DazaiHotkeyState
}

export interface DazaiDiagnostics {
  appVersion: string
  configPath: string
  electron: string
  dazaiHome: string
  model: string | null
  node: string
  platform: string
  provider: string | null
  recentErrors: string[]
}

export interface DazaiCompanionBridgeDeps {
  appVersion: () => string
  getMainWindow: () => BrowserWindow | null
  dazaiHome: string
  iconPath: () => string | undefined
  log: (message: string) => void
  preloadPath: string
  quitApp: () => void
  recentLogs: () => string[]
  rendererUrl: string
  showMainWindow: () => void
}

export interface DazaiCompanionBridge {
  attachMainWindow(win: BrowserWindow): void
  config(): DazaiCompanionConfig
  dispose(): void
  openCompanionWindow(): void
  openSettingsWindow(): void
  start(): void
}

export function createDazaiCompanionBridge(deps: DazaiCompanionBridgeDeps): DazaiCompanionBridge {
  const configFile = path.join(deps.dazaiHome, DAZAI_CONFIG_FILE)
  const v050StateFile = path.join(deps.dazaiHome, V050_STATE_FILE)
  let lastV050Raw = ''
  let v050Watcher: ((curr: fs.Stats, prev: fs.Stats) => void) | null = null
  const approvalsRoot = path.join(deps.dazaiHome, APPROVALS_DIR)
  const pendingDir = path.join(approvalsRoot, PENDING_DIR)
  const markerFile = path.join(approvalsRoot, DESKTOP_MARKER)

  let config = readConfig()
  let lastWritten = JSON.stringify(config)
  let tray: Tray | null = null
  let companionWindow: BrowserWindow | null = null
  let companionBubbleWindow: BrowserWindow | null = null
  let settingsWindow: BrowserWindow | null = null
  let approvalWindow: BrowserWindow | null = null
  let activeApproval: DazaiApprovalRequest | null = null
  let pollTimer: ReturnType<typeof setInterval> | null = null
  let heartbeatTimer: ReturnType<typeof setInterval> | null = null
  let configWatcher: ((curr: fs.Stats, prev: fs.Stats) => void) | null = null
  const seenRequests = new Set<string>()
  const minimizedToTray = new WeakSet<BrowserWindow>()
  const hotkeys = createDazaiHotkeys(globalShortcut, {
    onVoiceInput: () => sendAction('toggle-voice', true),
    onCompanionSettings: () => openSettingsWindow()
  })
  let hotkeyState: DazaiHotkeyState = hotkeys.current()

  function readConfig(): DazaiCompanionConfig {
    try {
      return sanitizeDazaiConfig(JSON.parse(fs.readFileSync(configFile, 'utf8')))
    } catch {
      return sanitizeDazaiConfig(null)
    }
  }

  function writeConfig(next: DazaiCompanionConfig): void {
    config = next
    lastWritten = JSON.stringify(next)

    try {
      fs.mkdirSync(path.dirname(configFile), { recursive: true })
      const temp = `${configFile}.tmp`
      fs.writeFileSync(temp, `${JSON.stringify(next, null, 2)}\n`, 'utf8')
      fs.renameSync(temp, configFile)
    } catch (error) {
      deps.log(`[dazai] could not save companion config: ${String(error)}`)
    }
  }

  function snapshot(): DazaiBridgeSnapshot {
    return { config, hotkeys: hotkeyState }
  }

  function broadcastConfig(): void {
    const payload = snapshot()

    for (const win of BrowserWindow.getAllWindows()) {
      if (!win.isDestroyed()) {
        win.webContents.send('dazai:dazai:config-changed', payload)
      }
    }
  }

  function windowUrl(kind: string): string {
    const url = new URL(deps.rendererUrl)
    url.searchParams.set('win', kind)
    url.hash = '#/'

    return url.toString()
  }

  function loadWindow(win: BrowserWindow, kind: string, label: string): void {
    win.loadURL(windowUrl(kind)).catch(error => deps.log(`[dazai] ${label} failed to load: ${String(error)}`))
  }

  function windowIcon(): Electron.NativeImage | undefined {
    const file = deps.iconPath()

    if (!file) {
      return undefined
    }

    try {
      const image = nativeImage.createFromPath(file)

      return image.isEmpty() ? undefined : image
    } catch {
      return undefined
    }
  }

  function baseWebPreferences() {
    return {
      preload: deps.preloadPath,
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      devTools: true
    }
  }

  function openSettingsWindow(): void {
    if (settingsWindow && !settingsWindow.isDestroyed()) {
      settingsWindow.show()
      settingsWindow.focus()

      return
    }

    const icon = windowIcon()
    settingsWindow = new BrowserWindow({
      width: 820,
      height: 660,
      minWidth: 640,
      minHeight: 520,
      title: 'إعدادات رفيق دزاي',
      icon,
      backgroundColor: '#151517',
      show: false,
      webPreferences: baseWebPreferences()
    })
    settingsWindow.setMenuBarVisibility(false)
    settingsWindow.once('ready-to-show', () => settingsWindow?.show())
    settingsWindow.on('closed', () => {
      settingsWindow = null
    })
    loadWindow(settingsWindow, 'dazai-settings', 'Companion settings')
  }

  function openCompanionWindow(): void {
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

  function closeCompanionWindow(): void {
    if (companionWindow && !companionWindow.isDestroyed()) {
      companionWindow.close()
    }

    companionWindow = null
  }

  function ensureCompanionWindow(): void {
    if (config.companionWindow.enabled) {
      openCompanionWindow()
    } else {
      closeCompanionWindow()
    }
  }

  function sendAction(action: string, restore = false): void {
    if (restore) {
      deps.showMainWindow()
    }

    const win = deps.getMainWindow()

    if (!win || win.isDestroyed()) {
      return
    }

    const deliver = () => win.webContents.send('dazai:dazai:action', { action })

    if (win.webContents.isLoading()) {
      win.webContents.once('did-finish-load', deliver)
    } else {
      deliver()
    }
  }

  function refreshAudioMute(): void {
    for (const win of BrowserWindow.getAllWindows()) {
      if (!win.isDestroyed()) {
        win.webContents.setAudioMuted(config.muted)
      }
    }
  }

  function buildTrayMenu(): Menu {
    return Menu.buildFromTemplate([
      { label: 'فتح', click: () => deps.showMainWindow() },
      { label: 'محادثة جديدة', click: () => sendAction('new-chat', true) },
      {
        label: config.muted ? 'تشغيل الصوت' : 'كتم الصوت',
        click: () => {
          commitConfig({ ...config, muted: !config.muted })
        }
      },
      { label: 'الإعدادات', click: () => openSettingsWindow() },
      { type: 'separator' },
      { label: 'خروج', click: () => deps.quitApp() }
    ])
  }

  function refreshTrayMenu(): void {
    if (tray && !tray.isDestroyed()) {
      tray.setContextMenu(buildTrayMenu())
    }
  }

  function createTray(): void {
    if (tray && !tray.isDestroyed()) {
      return
    }

    const icon = windowIcon()

    if (!icon) {
      deps.log('[dazai] tray icon unavailable; the companion tray is skipped')
      return
    }

    try {
      const size = process.platform === 'darwin' ? 18 : 24
      tray = new Tray(icon.resize({ width: size, height: size }))
      tray.setToolTip('رفيق دزاي')
      tray.setContextMenu(buildTrayMenu())
      tray.on('click', () => deps.showMainWindow())
      tray.on('double-click', () => deps.showMainWindow())
    } catch (error) {
      tray = null
      deps.log(`[dazai] tray unavailable: ${String(error)}`)
    }
  }

  function destroyTray(): void {
    if (tray && !tray.isDestroyed()) {
      tray.destroy()
    }

    tray = null
  }

  function applyHotkeys(): void {
    hotkeyState = hotkeys.apply(config.hotkeys)

    for (const slot of ['voiceInput', 'companionSettings'] as const) {
      const status = hotkeyState[slot]

      if (status.error === 'taken') {
        deps.log(`[dazai] hotkey ${status.accelerator} is already taken by another application`)
      } else if (status.error === 'invalid') {
        deps.log(`[dazai] hotkey ${status.accelerator} is not a valid accelerator`)
      }
    }
  }

  function applySideEffects(): void {
    applyHotkeys()
    refreshAudioMute()
    refreshTrayMenu()
    ensureCompanionWindow()
    broadcastConfig()
  }

  function commitConfig(next: DazaiCompanionConfig): DazaiBridgeSnapshot {
    writeConfig(next)
    applySideEffects()

    return snapshot()
  }

  function approvalDirReady(): void {
    try {
      fs.mkdirSync(pendingDir, { recursive: true })
    } catch {
      // Best effort: the Python policy treats an unreachable bridge as absent.
    }
  }

  function touchMarker(): void {
    try {
      approvalDirReady()
      fs.writeFileSync(markerFile, `${Date.now()}\n`, 'utf8')
    } catch {
      // best effort
    }
  }

  function closeApprovalWindow(): void {
    if (approvalWindow && !approvalWindow.isDestroyed()) {
      approvalWindow.close()
    }

    approvalWindow = null
  }

  function openApprovalWindow(request: DazaiApprovalRequest): void {
    activeApproval = request

    if (!approvalWindow || approvalWindow.isDestroyed()) {
      const icon = windowIcon()
      approvalWindow = new BrowserWindow({
        width: 520,
        height: 340,
        minWidth: 460,
        minHeight: 300,
        title: 'طلب موافقة',
        icon,
        resizable: false,
        alwaysOnTop: true,
        backgroundColor: '#151517',
        webPreferences: baseWebPreferences()
      })
      approvalWindow.setMenuBarVisibility(false)
      approvalWindow.on('closed', () => {
        approvalWindow = null
      })
      approvalWindow.webContents.once('did-finish-load', () => {
        if (activeApproval && approvalWindow && !approvalWindow.isDestroyed()) {
          approvalWindow.webContents.send('dazai:dazai:approval-request', activeApproval)
        }
      })
      loadWindow(approvalWindow, 'dazai-approval', 'Approval prompt')
    } else {
      approvalWindow.show()
      approvalWindow.focus()
      approvalWindow.webContents.send('dazai:dazai:approval-request', request)
    }
  }

  function finishApproval(id: string, choice: 'always' | 'deny' | 'once'): void {
    if (!activeApproval || activeApproval.id !== id) {
      return
    }

    const request = activeApproval

    try {
      const decisionFile = path.join(pendingDir, `${id}.decision.json`)
      const temp = `${decisionFile}.tmp`
      fs.writeFileSync(temp, `${JSON.stringify({ choice, id, at: Date.now() })}\n`, 'utf8')
      fs.renameSync(temp, decisionFile)
    } catch (error) {
      deps.log(`[dazai] could not write approval decision: ${String(error)}`)
    }

    if (choice !== 'once') {
      const next = recordApprovalChoice(config, request.pattern, choice)

      if (next.approvals.allow.join('|') !== config.approvals.allow.join('|') || next.approvals.deny.join('|') !== config.approvals.deny.join('|')) {
        writeConfig(next)
        applySideEffects()
      }
    }

    try {
      fs.rmSync(path.join(pendingDir, `${id}.request.json`), { force: true })
    } catch {
      // Python removes its own request file too.
    }

    activeApproval = null
    closeApprovalWindow()
    pollApprovals()
  }

  function readRequest(file: string): DazaiApprovalRequest | null {
    try {
      const raw = JSON.parse(fs.readFileSync(file, 'utf8'))

      if (!raw || typeof raw !== 'object') {
        return null
      }

      const id = typeof raw.id === 'string' && raw.id ? raw.id : path.basename(file, '.request.json')
      const command = typeof raw.command === 'string' ? raw.command : ''

      if (!command) {
        return null
      }

      return {
        id,
        command,
        cwd: typeof raw.cwd === 'string' ? raw.cwd : undefined,
        pattern: typeof raw.pattern === 'string' ? raw.pattern : '',
        preset: typeof raw.preset === 'string' ? raw.preset : undefined,
        reasons: Array.isArray(raw.reasons) ? raw.reasons.filter((r: unknown): r is string => typeof r === 'string') : [],
        messageAr: typeof raw.messageAr === 'string' ? raw.messageAr : undefined,
        createdAt: typeof raw.createdAt === 'number' ? raw.createdAt : undefined
      }
    } catch {
      return null
    }
  }

  function pollApprovals(): void {
    let files: string[] = []

    try {
      files = fs.readdirSync(pendingDir).filter(name => name.endsWith('.request.json'))
    } catch {
      return
    }

    const now = Date.now()

    for (const name of files) {
      const file = path.join(pendingDir, name)
      const request = readRequest(file)

      if (!request) {
        continue
      }

      if (request.createdAt && now - request.createdAt > APPROVAL_STALE_MS) {
        try {
          fs.rmSync(file, { force: true })
        } catch {
          // ignore
        }

        continue
      }

      if (!seenRequests.has(request.id)) {
        seenRequests.add(request.id)

        if (!activeApproval) {
          openApprovalWindow(request)
        }
      }
    }
  }

  function parseProviderModel(): { model: string | null; provider: string | null } {
    try {
      const text = fs.readFileSync(path.join(deps.dazaiHome, 'config.yaml'), 'utf8')
      const provider = text.match(/^\s{0,2}provider:\s*['"]?([^'"\n#]+)/m)?.[1]?.trim() ?? null
      const modelBlock = text.match(/^\s{0,2}model:\s*\n(?:[ \t]+.*\n)*?[ \t]{2,}(?:default|name):\s*['"]?([^'"\n#]+)/m)?.[1]?.trim()
      const modelInline = text.match(/^\s{0,2}model:\s*['"]?([^'"\n#]+)/m)?.[1]?.trim()

      return { provider, model: modelBlock ?? modelInline ?? null }
    } catch {
      return { model: null, provider: null }
    }
  }

  function diagnostics(): DazaiDiagnostics {
    const { model, provider } = parseProviderModel()
    const errors = (deps.recentLogs() ?? [])
      .filter(line => /error|fail|exception|fatal|خطأ/i.test(line))
      .slice(-40)

    return {
      appVersion: deps.appVersion(),
      electron: process.versions.electron ?? '',
      node: process.version,
      platform: process.platform,
      dazaiHome: deps.dazaiHome,
      configPath: configFile,
      provider,
      model,
      recentErrors: errors
    }
  }

  function evaluateForRenderer(request: unknown): ReturnType<typeof evaluateGuardboxRequest> {
    const record = request && typeof request === 'object' ? (request as Record<string, unknown>) : {}

    return evaluateGuardboxRequest(config, {
      command: typeof record.command === 'string' ? record.command : '',
      cwd: typeof record.cwd === 'string' ? record.cwd : os.homedir(),
      homeDir: os.homedir(),
      workspaceRoots: [process.cwd(), path.join(os.homedir(), 'Documents')]
    })
  }

  function readV050State(): unknown {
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
  ipcMain.handle('dazai:dazai:config:get', () => snapshot())
  ipcMain.handle('dazai:dazai:config:set', (_event, patch) => {
    const next = applyDazaiConfigPatch(config, patch)

    return commitConfig(next)
  })
  ipcMain.handle('dazai:dazai:guardbox:evaluate', (_event, request) => evaluateForRenderer(request))
  ipcMain.handle('dazai:dazai:guardbox:describe', () => ({
    descriptions: DAZAI_GUARD_PRESET_DESCRIPTIONS,
    presets: DAZAI_GUARD_PRESETS
  }))
  ipcMain.handle('dazai:dazai:approval:current', () => activeApproval)
  ipcMain.handle('dazai:dazai:approval:decide', (_event, payload) => {
    const record = payload && typeof payload === 'object' ? (payload as Record<string, unknown>) : {}
    const id = typeof record.id === 'string' ? record.id : ''
    const choice = record.choice === 'always' || record.choice === 'deny' || record.choice === 'once' ? record.choice : null

    if (!id || !choice) {
      return { ok: false }
    }

    finishApproval(id, choice)

    return { ok: true }
  })
  ipcMain.handle('dazai:dazai:diagnostics', () => diagnostics())
  ipcMain.handle('dazai:dazai:v050-state:get', () => readV050State())
  ipcMain.handle('dazai:dazai:open-settings', () => {
    openSettingsWindow()

    return { ok: true }
  })
  ipcMain.handle('dazai:dazai:companion:open', () => {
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
  ipcMain.handle('dazai:dazai:new-chat', () => {
    sendAction('new-chat', true)

    return { ok: true }
  })
  ipcMain.handle('dazai:dazai:approvals:remove', (_event, payload) => {
    const record = payload && typeof payload === 'object' ? (payload as Record<string, unknown>) : {}
    const list = record.list === 'deny' ? 'deny' : 'allow'
    const pattern = typeof record.pattern === 'string' ? record.pattern : ''
    const next = {
      ...config,
      approvals: {
        ...config.approvals,
        [list]: config.approvals[list].filter(entry => entry !== pattern)
      }
    }

    return commitConfig(next)
  })
  ipcMain.handle('dazai:dazai:approvals:add', (_event, payload) => {
    const record = payload && typeof payload === 'object' ? (payload as Record<string, unknown>) : {}
    const pattern = typeof record.pattern === 'string' ? record.pattern.trim() : ''
    const choice = record.list === 'deny' ? 'deny' : 'always'

    if (!pattern) {
      return snapshot()
    }

    const next = applyApprovalChoice(config, pattern, choice)

    return commitConfig(next)
  })

  const api: DazaiCompanionBridge = {
    config: () => config,
    start() {
      createTray()
      touchMarker()
      applySideEffects()
      approvalDirReady()
      pollTimer = setInterval(pollApprovals, APPROVAL_POLL_MS)
      heartbeatTimer = setInterval(() => {
        touchMarker()
        pollApprovals()
      }, HEARTBEAT_MS)
      pollApprovals()

      configWatcher = (curr: fs.Stats, prev: fs.Stats) => {
        if (curr.mtimeMs === prev.mtimeMs) {
          return
        }

        try {
          const raw = fs.readFileSync(configFile, 'utf8')

          if (raw.trim() === lastWritten.trim()) {
            return
          }

          const next = sanitizeDazaiConfig(JSON.parse(raw))

          config = next
          lastWritten = JSON.stringify(next)
          applySideEffects()
        } catch {
          // A half-written file; the next change picks it up.
        }
      }
      fs.watchFile(configFile, { interval: 1500, persistent: false }, configWatcher)
      v050Watcher = (curr: fs.Stats, prev: fs.Stats) => {
        if (curr.mtimeMs === prev.mtimeMs) {
          return
        }
        broadcastV050State()
      }
      fs.watchFile(v050StateFile, { interval: V050_POLL_MS, persistent: false }, v050Watcher)
      broadcastV050State()
      app.on('will-quit', () => {
        api.dispose()
      })
    },
    attachMainWindow(win: BrowserWindow) {
      win.on('minimize', () => {
        if (!config.minimizeToTray) {
          return
        }

        setImmediate(() => {
          if (win.isDestroyed() || !win.isMinimized()) {
            return
          }

          if (process.platform === 'win32') {
            win.setSkipTaskbar(true)
            win.blur()
          }

          minimizedToTray.add(win)
          win.hide()
        })
      })
      win.on('show', () => {
        if (minimizedToTray.has(win)) {
          minimizedToTray.delete(win)

          if (process.platform === 'win32') {
            win.setSkipTaskbar(false)
          }
        }
      })
      win.on('closed', () => {
        minimizedToTray.delete(win)
      })
    },
    openCompanionWindow,
    openSettingsWindow,
    dispose() {
      if (pollTimer) {
        clearInterval(pollTimer)
        pollTimer = null
      }

      if (heartbeatTimer) {
        clearInterval(heartbeatTimer)
        heartbeatTimer = null
      }

      if (configWatcher) {
        fs.unwatchFile(configFile, configWatcher)
        configWatcher = null
      }

      if (v050Watcher) {
        fs.unwatchFile(v050StateFile, v050Watcher)
        v050Watcher = null
      }

      hotkeys.dispose()
      destroyTray()
      closeApprovalWindow()
      closeCompanionWindow()
      closeBubbleWindow()

      if (settingsWindow && !settingsWindow.isDestroyed()) {
        settingsWindow.close()
      }

      try {
        fs.rmSync(markerFile, { force: true })
      } catch {
        // ignore
      }
    }
  }

  return api
}
