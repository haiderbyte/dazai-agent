import { describe, expect, it, vi } from 'vitest'

import { createDazaiHotkeys, normalizeDazaiAccelerator, type DazaiGlobalShortcutLike } from './dazai-hotkeys'

function fakeShortcut(taken = new Set<string>()): DazaiGlobalShortcutLike & { handlers: Map<string, () => void> } {
  const handlers = new Map<string, () => void>()

  return {
    handlers,
    isRegistered: accelerator => taken.has(accelerator),
    register(accelerator, callback) {
      if (taken.has(accelerator)) {
        return false
      }

      taken.add(accelerator)
      handlers.set(accelerator, callback)

      return true
    },
    unregister(accelerator) {
      taken.delete(accelerator)
      handlers.delete(accelerator)
    }
  }
}

describe('dazai hotkeys', () => {
  it('normalizes valid accelerators and rejects bare or broken ones', () => {
    expect(normalizeDazaiAccelerator('Ctrl+Alt+Shift+V')).toEqual({ accelerator: 'Control+Alt+Shift+V', ok: true })
    expect(normalizeDazaiAccelerator('Ctrl+Alt+;')).toEqual({ accelerator: 'Control+Alt+;', ok: true })
    expect(normalizeDazaiAccelerator('V')).toEqual({ ok: false, reason: 'no-modifier' })
    expect(normalizeDazaiAccelerator('Ctrl+Alt+')).toEqual({ ok: false, reason: 'invalid' })
    expect(normalizeDazaiAccelerator('')).toEqual({ ok: false, reason: 'empty' })
  })

  it('registers both shortcuts and reports them as registered', () => {
    const shortcut = fakeShortcut()
    const voice = vi.fn()
    const settings = vi.fn()
    const controller = createDazaiHotkeys(shortcut, { onVoiceInput: voice, onCompanionSettings: settings })

    const state = controller.apply({ voiceInput: 'Ctrl+Alt+Shift+V', companionSettings: 'Ctrl+Alt+;' })

    expect(state.voiceInput.registered).toBe(true)
    expect(state.companionSettings.registered).toBe(true)

    shortcut.handlers.get('Control+Alt+Shift+V')?.()
    shortcut.handlers.get('Control+Alt+;')?.()
    expect(voice).toHaveBeenCalledOnce()
    expect(settings).toHaveBeenCalledOnce()
  })

  it('surfaces a taken shortcut instead of swallowing it', () => {
    const shortcut = fakeShortcut(new Set(['Control+Alt+;']))
    const controller = createDazaiHotkeys(shortcut, { onVoiceInput: () => {}, onCompanionSettings: () => {} })
    const state = controller.apply({ voiceInput: 'Ctrl+Alt+Shift+V', companionSettings: 'Ctrl+Alt+;' })

    expect(state.companionSettings).toMatchObject({ error: 'taken', registered: false })
    expect(state.voiceInput.registered).toBe(true)
  })

  it('releases old accelerators when reconfigured', () => {
    const shortcut = fakeShortcut()
    const controller = createDazaiHotkeys(shortcut, { onVoiceInput: () => {}, onCompanionSettings: () => {} })

    controller.apply({ voiceInput: 'Ctrl+Alt+Shift+V', companionSettings: 'Ctrl+Alt+;' })
    controller.apply({ voiceInput: 'Ctrl+Shift+M', companionSettings: 'Ctrl+Alt+;' })

    expect(shortcut.isRegistered('Control+Alt+Shift+V')).toBe(false)
    expect(shortcut.isRegistered('Control+Shift+M')).toBe(true)
    expect(shortcut.isRegistered('Control+Alt+;')).toBe(true)
  })

  it('refuses two actions on the same chord', () => {
    const shortcut = fakeShortcut()
    const controller = createDazaiHotkeys(shortcut, { onVoiceInput: () => {}, onCompanionSettings: () => {} })
    const state = controller.apply({ voiceInput: 'Ctrl+Alt+V', companionSettings: 'Ctrl+Alt+V' })

    expect(state.voiceInput.registered).toBe(true)
    expect(state.companionSettings).toMatchObject({ error: 'taken', registered: false })
  })
})
