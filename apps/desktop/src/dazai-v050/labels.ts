export type AgentState = 'running' | 'done' | 'failed'
export type Confidence = 'speculative' | 'plausible' | 'validated' | 'verified'
export type SessionStatus = 'active' | 'idle' | 'closed'

export const AGENT_STATE_LABELS: Record<AgentState, string> = {
  running: 'يعمل',
  done: 'خلّص',
  failed: 'فشل',
}

export const CONFIDENCE_LABELS: Record<Confidence, string> = {
  speculative: 'تخميني',
  plausible: 'محتمل',
  validated: 'متحقق جزئيًا',
  verified: 'مؤكد',
}

export const SESSION_STATUS_LABELS: Record<SessionStatus, string> = {
  active: 'نشطة',
  idle: 'خاملة',
  closed: 'مغلقة',
}

export interface AgentSnapshot {
  id: string
  goal: string
  state: AgentState
  state_label?: string
  progress?: string[]
  result?: string | null
  error?: string | null
}

export interface SessionSnapshot {
  id: string
  title?: string
  status: SessionStatus
  status_label?: string
  messages?: number
  loaded_tools?: number
  context_bytes?: number
}

export interface TodoSnapshot {
  id: string
  text: string
  confidence: Confidence
  confidence_label?: string
  done?: boolean
  needs_selfcheck?: boolean
}

export interface GoalSnapshot {
  goal: string
  objective: string
  check?: { kind?: string; value?: string; expect?: string }
  steps?: number
  current?: number | null
  best?: number | null
  progress_pct?: number | null
}

export interface SelfcheckSnapshot {
  ran?: boolean
  passed?: boolean | null
  command?: string | null
  summary?: string
}

export interface V050State {
  version: string
  agents: AgentSnapshot[]
  sessions: { count: number; active: number; idle: number; items: SessionSnapshot[] }
  todos: TodoSnapshot[]
  goal: GoalSnapshot | null
  selfcheck: SelfcheckSnapshot
}

export const EMPTY_V050_STATE: V050State = {
  version: '0.5.2',
  agents: [],
  sessions: { count: 0, active: 0, idle: 0, items: [] },
  todos: [],
  goal: null,
  selfcheck: { ran: false, passed: null, summary: 'لم يُشغَّل فحص بعد.' },
}

export function agentStateLabel(state: string): string {
  return AGENT_STATE_LABELS[state as AgentState] ?? state
}

export function confidenceLabel(confidence: string): string {
  return CONFIDENCE_LABELS[confidence as Confidence] ?? confidence
}

export function sessionStatusLabel(status: string): string {
  return SESSION_STATUS_LABELS[status as SessionStatus] ?? status
}

export function normalizeV050State(raw: unknown): V050State {
  if (!raw || typeof raw !== 'object') {
    return EMPTY_V050_STATE
  }

  const value = raw as Partial<V050State>
  const sessions = value.sessions && typeof value.sessions === 'object' ? value.sessions : EMPTY_V050_STATE.sessions

  return {
    version: typeof value.version === 'string' ? value.version : EMPTY_V050_STATE.version,
    agents: Array.isArray(value.agents) ? value.agents : [],
    sessions: {
      count: typeof sessions.count === 'number' ? sessions.count : 0,
      active: typeof sessions.active === 'number' ? sessions.active : 0,
      idle: typeof sessions.idle === 'number' ? sessions.idle : 0,
      items: Array.isArray(sessions.items) ? sessions.items : [],
    },
    todos: Array.isArray(value.todos) ? value.todos : [],
    goal: value.goal && typeof value.goal === 'object' ? value.goal : null,
    selfcheck: value.selfcheck && typeof value.selfcheck === 'object' ? value.selfcheck : EMPTY_V050_STATE.selfcheck,
  }
}
