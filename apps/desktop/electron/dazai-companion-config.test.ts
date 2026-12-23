import { describe, expect, it } from 'vitest'

import {
  applyApprovalChoice,
  applyDazaiConfigPatch,
  DAZAI_DEFAULT_HOTKEYS,
  defaultDazaiConfig,
  sanitizeDazaiConfig
} from './dazai-companion-config'

describe('dazai companion config', () => {
  it('keeps privacy-sensitive capabilities off by default', () => {
    const config = defaultDazaiConfig()

    expect(config.capabilities).toEqual({
      shell: false,
      browser: false,
      camera: false,
      screen: false,
      location: false,
      tts: true,
      stt: false
    })
    expect(config.guardbox.preset).toBe('balanced')
    expect(config.hotkeys).toEqual(DAZAI_DEFAULT_HOTKEYS)
    expect(config.companionWindow.enabled).toBe(true)
    expect(config.minimizeToTray).toBe(true)
  })

  it('sanitizes malformed values back to defaults', () => {
    const config = sanitizeDazaiConfig({
      capabilities: { shell: true, camera: 'yes' },
      guardbox: { preset: 'unknown', allowRoots: ['', '  /work  ', 42] },
      approvals: { allow: ['ls', 'ls'], deny: 'x' },
      hotkeys: { voiceInput: 'Ctrl+Shift+V' }
    })

    expect(config.capabilities.shell).toBe(true)
    expect(config.capabilities.camera).toBe(false)
    expect(config.guardbox.preset).toBe('balanced')
    expect(config.guardbox.allowRoots).toEqual(['/work'])
    expect(config.approvals.allow).toEqual(['ls'])
    expect(config.approvals.deny).toEqual([])
    expect(config.hotkeys.voiceInput).toBe('Ctrl+Shift+V')
    expect(config.hotkeys.companionSettings).toBe(DAZAI_DEFAULT_HOTKEYS.companionSettings)
  })

  it('applies partial patches without touching unrelated fields', () => {
    const base = defaultDazaiConfig()
    const next = applyDazaiConfigPatch(base, {
      capabilities: { shell: true },
      guardbox: { preset: 'strict' },
      muted: true
    })

    expect(next.capabilities.shell).toBe(true)
    expect(next.capabilities.browser).toBe(false)
    expect(next.guardbox.preset).toBe('strict')
    expect(next.muted).toBe(true)
    expect(base.capabilities.shell).toBe(false)
  })

  it('remembers per-pattern approval choices', () => {
    const base = defaultDazaiConfig()
    const allowed = applyApprovalChoice(base, 'npm install', 'always')
    expect(allowed.approvals.allow).toEqual(['npm install'])

    const denied = applyApprovalChoice(allowed, 'npm install', 'deny')
    expect(denied.approvals.allow).toEqual([])
    expect(denied.approvals.deny).toEqual(['npm install'])

    expect(applyApprovalChoice(denied, 'ls', 'once').approvals).toEqual(denied.approvals)
  })
})
