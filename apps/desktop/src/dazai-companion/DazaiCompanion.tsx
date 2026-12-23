import { useCallback, useEffect, useRef, useState } from 'react'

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
  angry: ['لا تعصب عليّ', 'وش سويت أنا؟', 'أوكي أوكي بهدوء'],
  cry: ['آه… خلاص', 'ليش كذا؟', 'ما توقعت'],
  happy: ['أنا هنا لو تبغى شي', 'وش ناوي تسوي؟', 'خلّنا ننجز حاجة'],
  laugh: ['ههه حلوة', 'الله يسعدك', 'هذي عجبتني'],
  sad: ['أوكي…', 'خلّها على الله', 'مالها إلا الصبر'],
  surprised: ['واو!', 'كذا مرة وحدة؟', 'ما توقعت هذا'],
  think: ['أفكر…', 'لحظة أشوف', 'دعني أراجع']
}

const MOOD_RING: DazaiMood[] = ['happy', 'think', 'surprised', 'laugh', 'happy']

function pickMood(raw: unknown): DazaiMood | null {
  return typeof raw === 'string' && raw in FACES ? (raw as DazaiMood) : null
}

/** «رفيق دزاي»: a small floating mascot panel in the main window. */
export function DazaiCompanion() {
  const [mood, setMood] = useState<DazaiMood>('happy')
  const [line, setLine] = useState<string>('')
  const [hidden, setHidden] = useState(false)
  const [bubble, setBubble] = useState(true)
  const [avatar, setAvatar] = useState<'fallback' | 'loading' | 'ready'>('loading')
  const [fallbackReason, setFallbackReason] = useState('')
  const ringRef = useRef(0)
  const bubbleTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  const say = useCallback((next: DazaiMood, text?: string) => {
    setMood(next)
    const pool = LINES[next]
    setLine(text ?? pool[Math.floor(Math.random() * pool.length)])
    setBubble(true)
    clearTimeout(bubbleTimer.current)

    if (!text) {
      bubbleTimer.current = setTimeout(() => setBubble(false), 7000)
    }
  }, [])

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
      clearTimeout(bubbleTimer.current)
    }
  }, [say])

  // Gentle idle drift so the companion feels alive.
  useEffect(() => {
    const timer = setInterval(() => {
      ringRef.current = (ringRef.current + 1) % MOOD_RING.length
      setMood(MOOD_RING[ringRef.current])
    }, 45000)

    return () => clearInterval(timer)
  }, [])

  if (hidden) {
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
    <div className="dazai-companion" data-avatar={avatar} data-fallback-reason={fallbackReason || undefined} dir="rtl">
      {bubble && line && (
        <div className="dazai-companion-bubble" role="status">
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
            ringRef.current = (ringRef.current + 1) % MOOD_RING.length
            say(MOOD_RING[ringRef.current])
          }}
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

        <button
          aria-label="إخفاء رفيق دزاي"
          className="dazai-companion-hide"
          onClick={() => setHidden(true)}
          type="button"
        >
          ×
        </button>
      </div>
    </div>
  )
}
