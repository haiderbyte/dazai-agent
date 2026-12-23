// Global hotkeys for the Dazai companion: Ctrl+Alt+Shift+V toggles voice input
// and Ctrl+Alt+; opens companion settings. Registration and validation are
// pure so the settings UI shows exactly what the OS accepted.

import type { DazaiCompanionHotkeys } from './dazai-companion-config'

export interface DazaiGlobalShortcutLike {
  isRegistered: (accelerator: string) => boolean
  register: (accelerator: string, callback: () => void) => boolean
  unregister: (accelerator: string) => void
}

export type DazaiHotkeyError = 'invalid' | 'taken'

export interface DazaiHotkeyStatus {
  accelerator: string
  error: DazaiHotkeyError | null
  registered: boolean
}

export interface DazaiHotkeyState {
  companionSettings: DazaiHotkeyStatus
  voiceInput: DazaiHotkeyStatus
}

export type DazaiAcceleratorParse = { accelerator: string; ok: true } | { ok: false; reason: 'empty' | 'invalid' | 'no-modifier' }

const MODIFIERS: Record<string, string> = {
  alt: 'Alt',
  altgr: 'AltGr',
  cmd: 'Command',
  cmdorctrl: 'CommandOrControl',
  command: 'Command',
  commandorcontrol: 'CommandOrControl',
  control: 'Control',
  ctrl: 'Control',
  meta: 'Super',
  option: 'Option',
  shift: 'Shift',
  super: 'Super'
}

const MODIFIER_ORDER = ['CommandOrControl', 'Command', 'Control', 'Super', 'Alt', 'Option', 'AltGr', 'Shift']

const NAMED_KEYS: Record<string, string> = {
  backspace: 'Backspace',
  delete: 'Delete',
  down: 'Down',
  end: 'End',
  enter: 'Enter',
  home: 'Home',
  insert: 'Insert',
  left: 'Left',
  pagedown: 'PageDown',
  pageup: 'PageUp',
  plus: 'Plus',
  printscreen: 'PrintScreen',
  return: 'Return',
  right: 'Right',
  space: 'Space',
  tab: 'Tab',
  up: 'Up'
}

const PUNCTUATION = new Set('!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~'.split(''))

export function normalizeDazaiAccelerator(raw: unknown): DazaiAcceleratorParse {
  if (typeof raw !== 'string' || !raw.trim()) {
    return { ok: false, reason: 'empty' }
  }

  const parts = raw
    .split('+')
    .map(part => part.trim())
    .filter(Boolean)

  if (parts.length === 0) {
    return { ok: false, reason: 'empty' }
  }

  // A trailing '+' can also be the literal '+' key ("Ctrl+Alt++").
  if (raw.trim().endsWith('++')) {
    parts.push('+')
  }

  const modifiers: string[] = []
  let key: null | string = null

  for (const part of parts) {
    const lower = part.toLowerCase()

    if (MODIFIERS[lower]) {
      if (key) {
        return { ok: false, reason: 'invalid' }
      }

      modifiers.push(lower)

      continue
    }

    if (key) {
      return { ok: false, reason: 'invalid' }
    }

    const validKey =
      NAMED_KEYS[lower] !== undefined ||
      /^f([1-9]|1[0-9]|2[0-4])$/.test(lower) ||
      (lower.length === 1 && (/^[a-z0-9]$/.test(lower) || PUNCTUATION.has(lower)))

    if (!validKey) {
      return { ok: false, reason: 'invalid' }
    }

    key = lower
  }

  if (!key) {
    return { ok: false, reason: 'invalid' }
  }

  if (modifiers.length === 0) {
    return { ok: false, reason: 'no-modifier' }
  }

  const seen = new Set<string>()

  const canonicalModifiers = modifiers
    .map(modifier => MODIFIERS[modifier] ?? modifier)
    .filter(modifier => (seen.has(modifier) ? false : (seen.add(modifier), true)))
    .sort((a, b) => MODIFIER_ORDER.indexOf(a) - MODIFIER_ORDER.indexOf(b))

  const canonicalKey = NAMED_KEYS[key] ?? (/^f([1-9]|1[0-9]|2[0-4])$/.test(key) || /^[a-z]$/.test(key) ? key.toUpperCase() : key)

  return { ok: true, accelerator: [...canonicalModifiers, canonicalKey].join('+') }
}

export interface DazaiHotkeyHandlers {
  onCompanionSettings: () => void
  onVoiceInput: () => void
}

export interface DazaiHotkeysController {
  apply(config: DazaiCompanionHotkeys): DazaiHotkeyState
  current(): DazaiHotkeyState
  dispose(): void
}

export function createDazaiHotkeys(
  globalShortcut: DazaiGlobalShortcutLike,
  handlers: DazaiHotkeyHandlers
): DazaiHotkeysController {
  let active: { companionSettings: null | string; voiceInput: null | string } = {
    companionSettings: null,
    voiceInput: null
  }

  let state: DazaiHotkeyState = {
    companionSettings: { accelerator: '', error: null, registered: false },
    voiceInput: { accelerator: '', error: null, registered: false }
  }

  const release = (slot: 'companionSettings' | 'voiceInput') => {
    const accelerator = active[slot]

    if (!accelerator) {
      return
    }

    try {
      globalShortcut.unregister(accelerator)
    } catch {
      // A dead accelerator must not block registering a new one.
    }

    active[slot] = null
  }

  const registerOne = (
    raw: string,
    slot: 'companionSettings' | 'voiceInput',
    callback: () => void
  ): DazaiHotkeyStatus => {
    const parsed = normalizeDazaiAccelerator(raw)

    if (!parsed.ok) {
      return { accelerator: raw, error: 'invalid', registered: false }
    }

    // Two companions must not fight over the same chord.
    const other = slot === 'voiceInput' ? active.companionSettings : active.voiceInput

    if (other && other === parsed.accelerator) {
      return { accelerator: parsed.accelerator, error: 'taken', registered: false }
    }

    let ok = false

    try {
      ok = globalShortcut.isRegistered(parsed.accelerator)
        ? false
        : globalShortcut.register(parsed.accelerator, callback)
    } catch {
      ok = false
    }

    active[slot] = ok ? parsed.accelerator : null

    return { accelerator: parsed.accelerator, error: ok ? null : 'taken', registered: ok }
  }

  return {
    apply(config) {
      release('companionSettings')
      release('voiceInput')

      const companionSettings = registerOne(config.companionSettings, 'companionSettings', handlers.onCompanionSettings)
      const voiceInput = registerOne(config.voiceInput, 'voiceInput', handlers.onVoiceInput)

      state = { companionSettings, voiceInput }

      return state
    },
    current() {
      return state
    },
    dispose() {
      release('companionSettings')
      release('voiceInput')
      state = {
        companionSettings: { accelerator: state.companionSettings.accelerator, error: null, registered: false },
        voiceInput: { accelerator: state.voiceInput.accelerator, error: null, registered: false }
      }
    }
  }
}
