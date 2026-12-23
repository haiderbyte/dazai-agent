import { describe, expect, it } from 'vitest'

import {
  normalizeDazaiOpenString,
  pathFromDazaiDeepLink,
  pathFromOpenDeepLink,
  resolveDazaiOpenPath
} from './dazai-open-target'

describe('normalizeDazaiOpenString', () => {
  it('accepts hash-router paths and strips a leading hash', () => {
    expect(normalizeDazaiOpenString('/index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeDazaiOpenString('#/index-network/intent/1')).toBe('/index-network/intent/1')
  })

  it('maps plugin-scoped dazai:// deep links to the same path', () => {
    expect(normalizeDazaiOpenString('dazai://index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeDazaiOpenString('dazai://index-network/intent/1?focus=true')).toBe(
      '/index-network/intent/1?focus=true'
    )
  })

  it('maps dazai://open/… deep links by stripping the open host', () => {
    expect(normalizeDazaiOpenString('dazai://open/index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeDazaiOpenString('dazai://open/settings/plugins')).toBe('/settings/plugins')
  })

  it('rejects reserved dazai kinds and unsafe paths', () => {
    expect(normalizeDazaiOpenString('dazai://blueprint/morning-brief')).toBeNull()
    expect(normalizeDazaiOpenString('dazai://plugin/install')).toBeNull()
    expect(normalizeDazaiOpenString('https://example.com/x')).toBeNull()
    expect(normalizeDazaiOpenString('/../etc/passwd')).toBeNull()
    expect(normalizeDazaiOpenString('index-network')).toBeNull()
  })
})

describe('resolveDazaiOpenPath', () => {
  it('merges structured path + params', () => {
    expect(resolveDazaiOpenPath({ path: '/index-network/intent/1', params: { focus: 'true' } })).toBe(
      '/index-network/intent/1?focus=true'
    )
  })

  it('resolves href the same as a bare string', () => {
    expect(resolveDazaiOpenPath({ href: 'dazai://index-network/intent/1' })).toBe('/index-network/intent/1')
  })
})

describe('pathFromDazaiDeepLink', () => {
  it('builds the navigate path from a plugin-scoped deep-link payload', () => {
    expect(pathFromDazaiDeepLink('index-network', 'intent/1')).toBe('/index-network/intent/1')
  })

  it('builds the navigate path from dazai://open/… payloads', () => {
    expect(pathFromOpenDeepLink('index-network/intent/1')).toBe('/index-network/intent/1')
    expect(pathFromDazaiDeepLink('open', 'agent/42')).toBe('/agent/42')
  })

  it('ignores reserved kinds', () => {
    expect(pathFromDazaiDeepLink('blueprint', 'morning-brief')).toBeNull()
    expect(pathFromDazaiDeepLink('plugin', 'install')).toBeNull()
  })
})
