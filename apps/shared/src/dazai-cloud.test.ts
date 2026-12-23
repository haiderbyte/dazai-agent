import { describe, expect, it } from 'vitest'

import { isDazaiCloudUrl } from './dazai-cloud'

describe('isDazaiCloudUrl', () => {
  it('recognises production and staging agent hosts, nothing else', () => {
    expect(isDazaiCloudUrl('https://ares-3009.agents.nousresearch.com')).toBe(true)
    expect(isDazaiCloudUrl('https://ares--app.agents.staging-nousresearch.com/')).toBe(true)
    expect(isDazaiCloudUrl('https://agents.nousresearch.com.evil.example')).toBe(false)
    expect(isDazaiCloudUrl('https://my-box.tailnet.ts.net')).toBe(false)
    expect(isDazaiCloudUrl('not a url')).toBe(false)
    expect(isDazaiCloudUrl(undefined)).toBe(false)
  })
})
