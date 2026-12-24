import { useCallback, useEffect, useState } from 'react'

import {
  EMPTY_V050_STATE,
  agentStateLabel,
  confidenceLabel,
  normalizeV050State,
  sessionStatusLabel,
  type V050State,
} from './labels'
import './dazai-v050.css'

const STORAGE_KEY = 'dazai.v050.state'
const STATE_EVENT = 'dazai-v050-state'

function readStoredState(): V050State {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)

    return raw ? normalizeV050State(JSON.parse(raw)) : EMPTY_V050_STATE
  } catch {
    return EMPTY_V050_STATE
  }
}

type V050Bridge = {
  v050State?: () => Promise<unknown>
  onV050State?: (callback: (raw: unknown) => void) => (() => void) | void
}

function bridgeApi(): V050Bridge | null {
  if (typeof window === 'undefined') {
    return null
  }

  const desktop = (window as unknown as { dazaiDesktop?: { dazai?: V050Bridge } }).dazaiDesktop

  return desktop?.dazai ?? null
}

function bridgeStateReader(): (() => Promise<unknown>) | null {
  const reader = bridgeApi()?.v050State

  return typeof reader === 'function' ? reader : null
}

/** لوحة «الوكلاء»: الوكلاء الفرعيون والجلسات والمهام بثقة متدرجة والهدف والفحص الذاتي. */
export function DazaiV050Panel() {
  const [open, setOpen] = useState(false)
  const [state, setState] = useState<V050State>(EMPTY_V050_STATE)

  const reload = useCallback(() => {
    const reader = bridgeStateReader()

    if (reader) {
      reader()
        .then(raw => setState(normalizeV050State(raw)))
        .catch(() => setState(readStoredState()))

      return
    }

    setState(readStoredState())
  }, [])

  useEffect(() => {
    reload()
    const applyRaw = (raw: unknown) => {
      if (!raw || typeof raw !== 'object') {
        return
      }

      const next = normalizeV050State(raw)
      setState(next)
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
      } catch {
        // ignore storage failures
      }
    }
    const onState = (event: Event) => {
      const detail = (event as CustomEvent).detail

      if (detail && typeof detail === 'object') {
        applyRaw(detail)
      }
    }
    const onStorage = () => reload()
    const bridge = bridgeApi()
    let unsubscribe: (() => void) | void
    if (bridge && typeof bridge.onV050State === 'function') {
      unsubscribe = bridge.onV050State(applyRaw)
    }
    // Fallback polling: picks up state changes even when no push arrives.
    const timer = window.setInterval(() => {
      const reader = bridgeStateReader()
      if (reader) {
        reader()
          .then(raw => {
            if (raw && typeof raw === 'object') {
              applyRaw(raw)
            }
          })
          .catch(() => {})
      }
    }, 1500)

    window.addEventListener(STATE_EVENT, onState)
    window.addEventListener('storage', onStorage)

    return () => {
      window.removeEventListener(STATE_EVENT, onState)
      window.removeEventListener('storage', onStorage)
      window.clearInterval(timer)
      if (typeof unsubscribe === 'function') {
        unsubscribe()
      }
    }
  }, [reload])

  if (!open) {
    return (
      <button
        className="dazai-v050-toggle"
        dir="rtl"
        onClick={() => {
          reload()
          setOpen(true)
        }}
        type="button"
      >
        الوكلاء
      </button>
    )
  }

  return (
    <section aria-label="الوكلاء" className="dazai-v050-panel" dir="rtl">
      <header className="dazai-v050-head">
        <strong>الوكلاء</strong>
        <span className="dazai-v050-version">الإصدار {state.version}</span>
        <button aria-label="إغلاق لوحة الوكلاء" className="dazai-v050-close" onClick={() => setOpen(false)} type="button">
          ×
        </button>
      </header>

      <div className="dazai-v050-body">
        <section className="dazai-v050-section">
          <h3>الوكلاء الفرعيون ({state.agents.length})</h3>
          {state.agents.length === 0 ? (
            <p className="dazai-v050-empty">لا وكلاء بعد.</p>
          ) : (
            <ul>
              {state.agents.map(agent => (
                <li key={agent.id}>
                  <div className="dazai-v050-row">
                    <span>{agent.goal}</span>
                    <span className={`dazai-v050-chip is-${agent.state}`}>
                      {agent.state_label ?? agentStateLabel(agent.state)}
                    </span>
                  </div>
                  {agent.progress && agent.progress.length > 0 && (
                    <p className="dazai-v050-progress">{agent.progress[agent.progress.length - 1]}</p>
                  )}
                  {(agent.result || agent.error) && (
                    <p className="dazai-v050-result">{agent.result ?? agent.error}</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="dazai-v050-section">
          <h3>
            الجلسات: {state.sessions.count} (نشطة {state.sessions.active}، خاملة {state.sessions.idle})
          </h3>
          {state.sessions.items.length > 0 && (
            <ul>
              {state.sessions.items.map(session => (
                <li className="dazai-v050-row" key={session.id}>
                  <span>{session.title || session.id}</span>
                  <span>{session.status_label ?? sessionStatusLabel(session.status)}</span>
                  <span>{session.loaded_tools ?? 0} أداة</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="dazai-v050-section">
          <h3>المهام والثقة ({state.todos.length})</h3>
          {state.todos.length === 0 ? (
            <p className="dazai-v050-empty">لا مهام بعد.</p>
          ) : (
            <ul>
              {state.todos.map(todo => (
                <li key={todo.id}>
                  <div className="dazai-v050-row">
                    <span>
                      {todo.done ? '✓ ' : ''}
                      {todo.text}
                    </span>
                    <span className={`dazai-v050-chip is-${todo.confidence}`}>
                      {todo.confidence_label ?? confidenceLabel(todo.confidence)}
                    </span>
                  </div>
                  {todo.needs_selfcheck && <p className="dazai-v050-progress">تحتاج فحصًا إضافيًا قبل الإغلاق</p>}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="dazai-v050-section">
          <h3>الهدف</h3>
          {state.goal ? (
            <div>
              <p>{state.goal.objective}</p>
              {state.goal.check && (
                <p className="dazai-v050-progress">
                  الفحص: {state.goal.check.kind ?? '—'} — {state.goal.check.value ?? '—'} (
                  {state.goal.check.expect ?? 'exit 0'})
                </p>
              )}
              <p className="dazai-v050-progress">
                الخطوات: {state.goal.steps ?? 0} · الأفضل: {state.goal.best ?? '—'} · الحالي: {state.goal.current ?? '—'}
              </p>
            </div>
          ) : (
            <p className="dazai-v050-empty">لا هدف نشط.</p>
          )}
        </section>

        <section className="dazai-v050-section">
          <h3>الفحص الذاتي</h3>
          <p className="dazai-v050-progress">
            {state.selfcheck.summary ||
              (state.selfcheck.ran ? (state.selfcheck.passed ? 'نجح' : 'فشل') : 'لم يُشغَّل فحص بعد.')}
          </p>
        </section>
      </div>
    </section>
  )
}
