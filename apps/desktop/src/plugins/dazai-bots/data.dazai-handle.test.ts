/**
 * @dazai belongs to the default bot only while its source has no real
 * (pre-reservation) `dazai` profile. With one, the roster shows exactly one
 * @dazai — the real profile — and the default answers to @default, so a
 * typed @dazai reaches the same profile the backend's message_agent does.
 */

import { describe, expect, it, vi } from 'vitest'

import { botHandle, botMentionTag, claimDefaultHandles, mergeMultiSourceRoster, resolveRosterMentions } from './data'
import { previewKind } from './row-helpers'
import type { RosterRow } from './types'

vi.mock('@dazai/plugin-sdk', async () => {
  const { atom } = await import('nanostores')

  return { atom, host: {}, queryClient: undefined, useQuery: vi.fn(), useValue: vi.fn() }
})

vi.mock('./shared', () => ({ getPluginCtx: () => null, ID: 'dazai-bots' }))

function roster(names: string[]): RosterRow[] {
  const local = { profiles: names.map(name => ({ name })) }

  // What Electron's buildAgentRoster reports for a single local source: bare-name handles.
  const union = {
    agents: names.map(profile => ({
      connectionId: 'local',
      connectionKind: 'local' as const,
      connectionLabel: 'This device',
      handle: profile,
      profile,
      targetProfile: profile
    })),
    primaryConnectionId: 'local'
  }

  return mergeMultiSourceRoster(local, union, 'local').profiles as RosterRow[]
}

describe('the @dazai handle', () => {
  it.each([
    [['default', 'researcher'], 'default'],
    [['default', 'dazai', 'researcher'], 'dazai']
  ])('roster %j shows one @dazai and a typed @dazai reaches %s', (names, owner) => {
    const rows = roster(names)
    const handles = rows.map(row => botHandle(row.name, row))

    expect(handles.filter(handle => handle === 'dazai')).toHaveLength(1)
    expect(rows.map(row => botMentionTag(row)).filter(tag => tag === 'dazai')).toHaveLength(1)
    expect(resolveRosterMentions('@dazai ping', rows, { name: 'researcher' }).map(row => row.name)).toEqual([owner])
  })

  it('names the default @default once a real dazai profile holds the handle', () => {
    const rows = roster(['default', 'dazai', 'researcher'])
    const byName = Object.fromEntries(rows.map(row => [row.name, botHandle(row.name, row)]))

    expect(byName).toEqual({ default: 'default', dazai: 'dazai', researcher: 'researcher' })
    expect(resolveRosterMentions('@default ping', rows, { name: 'researcher' }).map(row => row.name)).toEqual(['default'])
  })

  it('keeps each source separate: a remote dazai profile does not rename the local default', () => {
    const rows = claimDefaultHandles<Partial<RosterRow>>([
      { connectionId: 'local', name: 'default' },
      { connectionId: 'mini', name: 'default' },
      { connectionId: 'mini', name: 'dazai' }
    ])

    expect(rows.map(row => botHandle(String(row.name), row))).toEqual(['dazai', 'default', 'dazai'])
  })

  it("never lets a source's stale 'dazai' handle on its default answer @dazai", () => {
    // An older backend labels its default @dazai even beside a real dazai profile.
    const rows = claimDefaultHandles<RosterRow>([
      { connectionId: 'mini', handle: 'dazai', name: 'default', remoteSource: true },
      { connectionId: 'mini', handle: 'dazai', name: 'dazai', remoteSource: true },
      { connectionId: 'local', name: 'researcher' }
    ])

    expect(resolveRosterMentions('@dazai ping', rows, { name: 'researcher' }).map(row => row.name)).toEqual(['dazai'])
  })

  it('names a DM sender in a row preview by its roster handle', () => {
    const rows = claimDefaultHandles<RosterRow>(
      ['default', 'dazai', 'researcher'].map(name => ({ connectionId: 'local', name }))
    )

    const sender = (name: string, list: RosterRow[]) =>
      previewKind(`Message from 🤖 ${name} (@x): hi`, list, 'local').fromBot

    expect([sender('default', rows), sender('dazai', rows)]).toEqual(['default', 'dazai'])
    // No real dazai profile: the default is still @dazai (#89484).
    expect(sender('default', claimDefaultHandles<RosterRow>([{ connectionId: 'local', name: 'default' }]))).toBe(
      'dazai'
    )
  })
})
