import { describe, expect, it } from 'vitest'

import {
  AGENT_STATE_LABELS,
  CONFIDENCE_LABELS,
  SESSION_STATUS_LABELS,
  normalizeV050State,
} from './labels'

describe('Dazai 0.5 Arabic labels', () => {
  it('names every agent state', () => {
    expect(AGENT_STATE_LABELS.running).toBe('يعمل')
    expect(AGENT_STATE_LABELS.done).toBe('خلّص')
    expect(AGENT_STATE_LABELS.failed).toBe('فشل')
  })

  it('names every confidence step', () => {
    expect(CONFIDENCE_LABELS.speculative).toBe('تخميني')
    expect(CONFIDENCE_LABELS.plausible).toBe('محتمل')
    expect(CONFIDENCE_LABELS.validated).toBe('متحقق جزئيًا')
    expect(CONFIDENCE_LABELS.verified).toBe('مؤكد')
  })

  it('names every session status', () => {
    expect(SESSION_STATUS_LABELS.active).toBe('نشطة')
    expect(SESSION_STATUS_LABELS.idle).toBe('خاملة')
    expect(SESSION_STATUS_LABELS.closed).toBe('مغلقة')
  })

  it('normalizes an empty or partial snapshot', () => {
    const empty = normalizeV050State(undefined)

    expect(empty.sessions.count).toBe(0)
    expect(empty.agents).toEqual([])

    const partial = normalizeV050State({ agents: [{ id: 'a', goal: 'g', state: 'done' }] })

    expect(partial.agents).toHaveLength(1)
    expect(partial.sessions.items).toEqual([])
  })
})
