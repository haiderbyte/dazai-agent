// Dazai companion settings — one JSON file shared by the Electron app and the
// Python agent backend (both resolve it under HERMES_HOME). Pure data + pure
// helpers so the defaults, sanitising and patching are unit-testable without
// Electron.

export const DAZAI_CONFIG_FILE = 'dazai-companion.json'
export const DAZAI_CONFIG_VERSION = 1 as const

export type DazaiCapabilityId = 'browser' | 'camera' | 'location' | 'screen' | 'shell' | 'stt' | 'tts'

export const DAZAI_CAPABILITIES: readonly DazaiCapabilityId[] = [
  'shell',
  'browser',
  'camera',
  'screen',
  'location',
  'tts',
  'stt'
]

export const DAZAI_CAPABILITY_LABELS: Record<DazaiCapabilityId, string> = {
  shell: 'أوامر النظام',
  browser: 'التحكم بالمتصفح',
  camera: 'الكاميرا',
  screen: 'الشاشة (لقطات)',
  location: 'الموقع',
  tts: 'النطق (TTS)',
  stt: 'السماع (STT/ميكروفون)'
}

export const DAZAI_CAPABILITY_HINTS: Record<DazaiCapabilityId, string> = {
  shell: 'تشغيل أوامر الطرفية على الجهاز',
  browser: 'فتح الصفحات والتحكم بالمتصفح',
  camera: 'التقاط صور من الكاميرا',
  screen: 'أخذ لقطات من الشاشة',
  location: 'قراءة موقع الجهاز',
  tts: 'قراءة الردود بصوت مسموع',
  stt: 'تحويل كلامك إلى نص بالميكروفون'
}

export type DazaiGuardPreset = 'balanced' | 'open' | 'strict'

export interface DazaiCompanionHotkeys {
  companionSettings: string
  voiceInput: string
}

export const DAZAI_DEFAULT_HOTKEYS: DazaiCompanionHotkeys = {
  voiceInput: 'Ctrl+Alt+Shift+V',
  companionSettings: 'Ctrl+Alt+;'
}

export interface DazaiCompanionConfig {
  approvals: {
    allow: string[]
    deny: string[]
  }
  capabilities: Record<DazaiCapabilityId, boolean>
  companionWindow: {
    alwaysOnTop: boolean
    enabled: boolean
  }
  guardbox: {
    allowRoots: string[]
    preset: DazaiGuardPreset
  }
  hotkeys: DazaiCompanionHotkeys
  minimizeToTray: boolean
  muted: boolean
  version: typeof DAZAI_CONFIG_VERSION
}

const DEFAULT_CAPABILITIES: Record<DazaiCapabilityId, boolean> = {
  // Privacy-sensitive capabilities start OFF. TTS only speaks output aloud.
  shell: false,
  browser: false,
  camera: false,
  screen: false,
  location: false,
  tts: true,
  stt: false
}

export function defaultDazaiConfig(): DazaiCompanionConfig {
  return {
    version: DAZAI_CONFIG_VERSION,
    capabilities: { ...DEFAULT_CAPABILITIES },
    guardbox: { preset: 'balanced', allowRoots: [] },
    hotkeys: { ...DAZAI_DEFAULT_HOTKEYS },
    approvals: { allow: [], deny: [] },
    muted: false,
    companionWindow: { enabled: true, alwaysOnTop: true },
    minimizeToTray: true
  }
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

const stringList = (value: unknown, max = 200): string[] => {
  if (!Array.isArray(value)) {
    return []
  }

  const seen = new Set<string>()

  for (const entry of value) {
    if (typeof entry === 'string' && entry.trim() && entry.length <= 200) {
      seen.add(entry.trim())

      if (seen.size >= max) {
        break
      }
    }
  }

  return [...seen]
}

function booleanOr(value: unknown, fallback: boolean): boolean {
  return typeof value === 'boolean' ? value : fallback
}

/** Raw JSON → a complete, valid config. Unknown or malformed fields fall back to the defaults. */
export function sanitizeDazaiConfig(raw: unknown): DazaiCompanionConfig {
  const defaults = defaultDazaiConfig()

  if (!isRecord(raw)) {
    return defaults
  }

  const capabilitiesRaw = isRecord(raw.capabilities) ? raw.capabilities : {}
  const guardboxRaw = isRecord(raw.guardbox) ? raw.guardbox : {}
  const hotkeysRaw = isRecord(raw.hotkeys) ? raw.hotkeys : {}
  const approvalsRaw = isRecord(raw.approvals) ? raw.approvals : {}
  const companionRaw = isRecord(raw.companionWindow) ? raw.companionWindow : {}
  const preset = guardboxRaw.preset

  return {
    version: DAZAI_CONFIG_VERSION,
    capabilities: Object.fromEntries(
      DAZAI_CAPABILITIES.map(id => [id, booleanOr(capabilitiesRaw[id], defaults.capabilities[id])])
    ) as Record<DazaiCapabilityId, boolean>,
    guardbox: {
      preset: preset === 'strict' || preset === 'balanced' || preset === 'open' ? preset : defaults.guardbox.preset,
      allowRoots: stringList(guardboxRaw.allowRoots, 32)
    },
    hotkeys: {
      voiceInput: typeof hotkeysRaw.voiceInput === 'string' && hotkeysRaw.voiceInput.trim() ? hotkeysRaw.voiceInput.trim() : defaults.hotkeys.voiceInput,
      companionSettings:
        typeof hotkeysRaw.companionSettings === 'string' && hotkeysRaw.companionSettings.trim()
          ? hotkeysRaw.companionSettings.trim()
          : defaults.hotkeys.companionSettings
    },
    approvals: {
      allow: stringList(approvalsRaw.allow),
      deny: stringList(approvalsRaw.deny)
    },
    muted: booleanOr(raw.muted, defaults.muted),
    companionWindow: {
      enabled: booleanOr(companionRaw.enabled, defaults.companionWindow.enabled),
      alwaysOnTop: booleanOr(companionRaw.alwaysOnTop, defaults.companionWindow.alwaysOnTop)
    },
    minimizeToTray: booleanOr(raw.minimizeToTray, defaults.minimizeToTray)
  }
}

/** Merge a renderer-supplied patch into a config. Only known fields are copied. */
export function applyDazaiConfigPatch(current: DazaiCompanionConfig, patch: unknown): DazaiCompanionConfig {
  if (!isRecord(patch)) {
    return current
  }

  const next: DazaiCompanionConfig = {
    ...current,
    capabilities: { ...current.capabilities },
    guardbox: { ...current.guardbox, allowRoots: [...current.guardbox.allowRoots] },
    hotkeys: { ...current.hotkeys },
    approvals: { allow: [...current.approvals.allow], deny: [...current.approvals.deny] },
    companionWindow: { ...current.companionWindow }
  }

  if (isRecord(patch.capabilities)) {
    for (const id of DAZAI_CAPABILITIES) {
      if (typeof patch.capabilities[id] === 'boolean') {
        next.capabilities[id] = patch.capabilities[id] as boolean
      }
    }
  }

  if (isRecord(patch.guardbox)) {
    const preset = patch.guardbox.preset

    if (preset === 'strict' || preset === 'balanced' || preset === 'open') {
      next.guardbox.preset = preset
    }

    if (Array.isArray(patch.guardbox.allowRoots)) {
      next.guardbox.allowRoots = stringList(patch.guardbox.allowRoots, 32)
    }
  }

  if (isRecord(patch.hotkeys)) {
    if (typeof patch.hotkeys.voiceInput === 'string') {
      next.hotkeys.voiceInput = patch.hotkeys.voiceInput.trim()
    }

    if (typeof patch.hotkeys.companionSettings === 'string') {
      next.hotkeys.companionSettings = patch.hotkeys.companionSettings.trim()
    }
  }

  if (isRecord(patch.approvals)) {
    if (Array.isArray(patch.approvals.allow)) {
      next.approvals.allow = stringList(patch.approvals.allow)
    }

    if (Array.isArray(patch.approvals.deny)) {
      next.approvals.deny = stringList(patch.approvals.deny)
    }
  }

  if (typeof patch.muted === 'boolean') {
    next.muted = patch.muted
  }

  if (typeof patch.minimizeToTray === 'boolean') {
    next.minimizeToTray = patch.minimizeToTray
  }

  if (isRecord(patch.companionWindow)) {
    if (typeof patch.companionWindow.enabled === 'boolean') {
      next.companionWindow.enabled = patch.companionWindow.enabled
    }

    if (typeof patch.companionWindow.alwaysOnTop === 'boolean') {
      next.companionWindow.alwaysOnTop = patch.companionWindow.alwaysOnTop
    }
  }

  return next
}

/** Remember an approval choice for one command pattern. `once` leaves the lists untouched. */
export function applyApprovalChoice(
  config: DazaiCompanionConfig,
  pattern: string,
  choice: 'always' | 'deny' | 'once'
): DazaiCompanionConfig {
  const key = pattern.trim()

  if (!key || choice === 'once') {
    return config
  }

  const allow = new Set(config.approvals.allow)
  const deny = new Set(config.approvals.deny)

  if (choice === 'always') {
    deny.delete(key)
    allow.add(key)
  } else {
    allow.delete(key)
    deny.add(key)
  }

  return {
    ...config,
    approvals: { allow: [...allow].slice(0, 200), deny: [...deny].slice(0, 200) }
  }
}
