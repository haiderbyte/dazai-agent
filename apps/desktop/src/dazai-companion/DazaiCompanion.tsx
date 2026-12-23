import { useCallback, useEffect, useRef, useState } from 'react'
import type { PointerEvent as ReactPointerEvent } from 'react'

import angry from '../assets/dazai/mascot_angry.jpg'
import cry from '../assets/dazai/mascot_cry.jpg'
import happy from '../assets/dazai/mascot_happy.jpg'
import laugh from '../assets/dazai/mascot_laugh.jpg'
import sad from '../assets/dazai/mascot_sad.jpg'
import surprised from '../assets/dazai/mascot_surprised.jpg'
import think from '../assets/dazai/mascot_think.jpg'
import { DazaiAvatar, type DazaiMood } from './DazaiAvatar'
import './dazai-companion.css'

export type { DazaiMood } from './DazaiAvatar'

const FACES: Record<DazaiMood, string> = { angry, cry, happy, laugh, sad, surprised, think }

const LINES: Record<DazaiMood, string[]> = {
  angry: ['لا تعصّب عليّ', 'وش سويت أنا؟', 'أوكي أوكي بهدوء'],
  cry: ['آه… خلاااص', 'ليش كذا؟', 'ما توقعت'],
  happy: ['أنا هنا لو تبغى شي', 'وش ناوي تسوي؟', 'خلّنا ننجز حاجة'],
  laugh: ['هههه حلوة', 'الله يسعدك', 'هذي عجبتني'],
  sad: ['أوكي…', 'خلّها على الله', 'مالها إلا الصبر'],
  surprised: ['واو!', 'كرا مرة وحدة؟', 'ما توقعت هذي'],
  think: ['أفكر…', 'محاولة أشوف', 'دعني أراجع']
}

const MOOD_RING: DazaiMood[] = ['happy', 'think', 'surprised', 'laugh', 'happy']

// A line pops up, stays readable for a few seconds, then fades away. A new
// line replaces the old one and resets the timer; nothing stays on screen.
const BUBBLE_VISIBLE_MS = 4500
const BUBBLE_FADE_MS = 350

function pickMood(raw: unknown): DazaiMood | null {
  return typeof raw === 'string' && raw in FACES ? (raw as DazaiMood) : null
}

export interface DazaiCompanionProps {
  /** True inside the small round companion window: no chip, no hide button. */
  compact?: boolean
  /** When set, speech goes to the external bubble window instead of the DOM. */
  onSpeak?: (text: string) => void
  /** When set, dragging the face moves the companion window by the delta. */
  onDragBy?: (dx: number, dy: number) => void
}

/** «رفيق دزاي»: a small floating mascot — round face, thin mint ring. */
export function DazaiCompanion({ compact = false, onSpeak, onDragBy }: DazaiCompanionProps = {}) {
  const [mood, setMood] = useState<DazaiMood>('happy')
  const [line, setLine] = useState('')
  const [hidden, setHidden] = useState(false)
  const [bubble, setBubble] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const [avatar, setAvatar] = useState<'failure' | 'loading' | 'ready'>('loading')
  const [fallbackReason, setFallbackReason] = useState('')
  const ringRef = useRef(0)
  const timers = useRef<Array<ReturnType<typeof setTimeout>>>([])
  const speakRef = useRef(onSpeak)
  const dragRef = useRef<{ moved: boolean; x: number; y: number } | null>(null)
  const suppressClickRef = useRef(false)

  speakRef.current = onSpeak

  const clearTimers = useCallback(() => {
    for (const timer of timers.current) {
      clearTimeout(timer)
    }
    timers.current = []
  }, [])

  const showBubble = useCallback(
    (text: string) => {
      const external = speakRef.current

      if (external) {
        external(text)

        return
      }

      clearTimers()
      setLine(text)
      setBubble(true)
      setLeaving(false)
      timers.current.push(setTimeout(() => setLeaving(true), BUBBLE_VISIBLE_MS))
      timers.current.push(
        setTimeout(() => {
          setBubble(false)
          setLeaving(false)
        }, BUBBLE_VISIBLE_MS + BUBBLE_FADE_MS)
      )
    },
    [clearTimers]
  )

  const say = useCallback(
    (next: DazaiMood, text?: string) => {
      setMood(next)
      const pool = LINES[next]
      showBubble(text ?? pool[Math.floor(Math.random() * pool.length)])
    },
    [showBubble]
  )

  // Other app code can drive the mood: window.dispatchEvent(new CustomEvent('dazai-mood', { detail: 'think' }))
  useEffect(() => {
    const onMood = (event: Event) => {
      const next = pickMood((event as CustomEvent).detail)

      if (next) {
        say(next)
      }
    }

    window.addEventListener('dazai-mood', onMood)

    return () => {
      window.removeEventListener('dazai-mood', onMood)
      clearTimers()
    }
  }, [say, clearTimers])

  // Gentle idle drift so the companion feels alive.
  useEffect(() => {
    const timer = setInterval(() => {
      ringRef.current = (ringRef.current + 1) % MOOD_RING.length
      setMood(MOOD_RING[ringRef.current])
    }, 45000)

    return () => clearInterval(timer)
  }, [])

  const cycleMood = () => {
    ringRef.current = (ringRef.current + 1) % MOOD_RING.length
    say(MOOD_RING[ringRef.current])
  }

  const onPointerDown = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (!onDragBy) {
      return
    }

    dragRef.current = { moved: false, x: event.clientX, y: event.clientY }
  }

  const onPointerMove = (event: ReactPointerEvent<HTMLButtonElement>) => {
    const drag = dragRef.current

    if (!drag || !onDragBy) {
      return
    }

    const dx = event.clientX - drag.x
    const dy = event.clientY - drag.y

    if (!dx && !dy) {
      return
    }

    if (Math.abs(dx) + Math.abs(dy) > 3) {
      drag.moved = true
    }

    drag.x = event.clientX
    drag.y = event.clientY
    onDragBy(dx, dy)
  }

  const onPointerUp = () => {
    if (dragRef.current?.moved) {
      suppressClickRef.current = true
      setTimeout(() => {
        suppressClickRef.current = false
      }, 0)
    }

    dragRef.current = null
  }

  if (hidden && !compact) {
    return (
      <button
        aria-label="إظهار رفيق دزاي"
        className="dazai-companion-chip"
        onClick={() => setHidden(false)}
        type="button"
      >
        دزاي
      </button>
    )
  }

  return (
    <div
      className={compact ? 'dazai-companion is-compact' : 'dazai-companion'}
      data-avatar={avatar}
      data-fallback-reason={fallbackReason || undefined}
      dir="rtl"
    >
      {bubble && line && !onSpeak && (
        <div className={leaving ? 'dazai-companion-bubble is-leaving' : 'dazai-companion-bubble'} role="status">
          {line}
        </div>
      )}

      <div className="dazai-companion-stage">
        <button
          aria-label="رفيق دزاي"
          className={`dazai-companion-face is-${mood}${avatar === 'ready' ? ' has-avatar' : ''}${
            avatar === 'fallback' ? ' is-fallback' : ''
          }`}
          onClick={() => {
            if (suppressClickRef.current) {
              return
            }

            cycleMood()
          }}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          title="رفيق دزاي"
          type="button"
        >
          <img
            alt=""
            className={`dazai-companion-fallback${avatar === 'ready' ? ' is-hidden' : ''}`}
            draggable={false}
            src={FACES[mood]}
          />
          {avatar !== 'fallback' && (
            <DazaiAvatar
              mood={mood}
              onFallback={reason => {
                setFallbackReason(reason)
                setAvatar('fallback')
              }}
              onReady={() => setAvatar('ready')}
            />
          )}
        </button>

        {!compact && (
          <button
            aria-label="إخفاء رفيق دزاي"
            className="dazai-companion-hide"
            onClick={() => setHidden(true)}
            type="button"
          >
            ×
          </button>
        )}
      </div>
    </div>
  )
}
