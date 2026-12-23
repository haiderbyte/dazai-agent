import { describe, expect, it } from 'vitest'

import { applyDazaiConfigPatch, defaultDazaiConfig } from './dazai-companion-config'
import {
  containsClipboardCommand,
  containsNetworkCommand,
  evaluateGuardboxRequest,
  normalizeGuardboxPattern
} from './dazai-guardbox'

const shellOn = (preset: 'balanced' | 'open' | 'strict' = 'balanced') =>
  applyDazaiConfigPatch(defaultDazaiConfig(), { capabilities: { shell: true }, guardbox: { preset } })

describe('dazai guardbox', () => {
  it('normalizes commands to a stable pattern', () => {
    expect(normalizeGuardboxPattern('  npm   install left-pad --save ')).toBe('npm install')
    expect(normalizeGuardboxPattern('ls -la /tmp')).toBe('ls')
    expect(normalizeGuardboxPattern('C:\\Windows\\curl.exe https://example.com')).toBe('curl.exe')
    expect(normalizeGuardboxPattern('')).toBe('')
  })

  it('classifies network and clipboard commands', () => {
    expect(containsNetworkCommand('curl https://example.com')).toBe(true)
    expect(containsNetworkCommand('npm install')).toBe(true)
    expect(containsNetworkCommand('ls -la')).toBe(false)
    expect(containsClipboardCommand('echo hi | pbcopy')).toBe(true)
    expect(containsClipboardCommand('Set-Clipboard -Value hi')).toBe(true)
    expect(containsClipboardCommand('git status')).toBe(false)
  })

  it('refuses shell commands when the capability is off', () => {
    const result = evaluateGuardboxRequest(defaultDazaiConfig(), { command: 'ls', cwd: '/work' })

    expect(result.decision).toBe('deny')
    expect(result.messageAr).toContain('أوامر النظام')
  })

  it('strict denies network and out-of-workspace commands', () => {
    const config = shellOn('strict')

    expect(
      evaluateGuardboxRequest(config, { command: 'curl x', cwd: '/work', workspaceRoots: ['/work'] }).decision
    ).toBe('deny')
    expect(
      evaluateGuardboxRequest(config, { command: 'ls', cwd: '/elsewhere', workspaceRoots: ['/work'] }).decision
    ).toBe('deny')
    expect(
      evaluateGuardboxRequest(config, { command: 'ls', cwd: '/work', workspaceRoots: ['/work'] }).decision
    ).toBe('prompt')
  })

  it('balanced asks for risky commands and remembers patterns', () => {
    const config = shellOn('balanced')
    const risky = evaluateGuardboxRequest(config, {
      command: 'curl https://example.com',
      cwd: '/work',
      homeDir: '/home/u',
      workspaceRoots: ['/work']
    })

    expect(risky.decision).toBe('prompt')
    expect(risky.reasons).toContain('network')

    const allowed = applyDazaiConfigPatch(config, { approvals: { allow: ['curl'] } })
    const remembered = evaluateGuardboxRequest(allowed, {
      command: 'curl https://example.com',
      cwd: '/work',
      homeDir: '/home/u',
      workspaceRoots: ['/work']
    })

    expect(remembered.decision).toBe('allow')
    expect(remembered.matched).toBe('allow-list')
  })

  it('open allows network and clipboard but still prompts for unremembered commands', () => {
    const config = shellOn('open')
    const result = evaluateGuardboxRequest(config, { command: 'curl https://example.com' })

    expect(result.decision).toBe('prompt')
    expect(result.reasons).toContain('network')
  })

  it('denies remembered deny patterns before anything else', () => {
    const config = applyDazaiConfigPatch(shellOn('open'), { approvals: { deny: ['rm'] } })
    const result = evaluateGuardboxRequest(config, { command: 'rm -rf /' })

    expect(result.decision).toBe('deny')
    expect(result.matched).toBe('deny-list')
  })
})
