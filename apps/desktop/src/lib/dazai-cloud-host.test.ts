/**
 * `servedByDazaiCloud` is what tells a Webapp tab its own (`local`) agents are Dazai Cloud
 * machines: only a browser-hosted tab on a Dazai Cloud origin qualifies.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'

const platform = vi.hoisted(() => ({ browser: true }))

vi.mock('@/lib/platform', () => ({ isBrowserHostedDesktop: () => platform.browser }))

import { servedByDazaiCloud } from './dazai-cloud-host'

function at(origin: string, browser = true) {
  platform.browser = browser
  vi.stubGlobal('window', { location: { origin } })
}

afterEach(() => {
  vi.unstubAllGlobals()
  platform.browser = true
})

describe('servedByDazaiCloud', () => {
  it('is true for a Webapp served by a production or staging Dazai Cloud agent', () => {
    at('https://my-bot.agents.nousresearch.com')
    expect(servedByDazaiCloud()).toBe(true)
    at('https://my-bot.agents.staging-nousresearch.com')
    expect(servedByDazaiCloud()).toBe(true)
  })

  it('is false for a self-hosted Webapp', () => {
    at('https://my-box.example.com')
    expect(servedByDazaiCloud()).toBe(false)
    at('http://localhost:8765')
    expect(servedByDazaiCloud()).toBe(false)
  })

  it('is false in native Desktop', () => {
    at('https://my-bot.agents.nousresearch.com', false)
    expect(servedByDazaiCloud()).toBe(false)
  })
})
