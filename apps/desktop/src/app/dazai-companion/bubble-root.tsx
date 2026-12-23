// The companion's speech bubble: one line at a time, shown above the round
// avatar, fading out after a few seconds. A new line replaces the old one; the
// window hides itself once the line has faded, so nothing stays on screen.

import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'

import { dazaiCompanionBridge } from '../../dazai-companion/dazai-bridge'
import './bubble-root.css'

const VISIBLE_MS = 4500
const FADE_MS = 350

function Bubble() {
  const [text, setText] = useState('')
  const [leaving, setLeaving] = useState(false)
  const timers = useRef<Array<ReturnType<typeof setTimeout>>>([])

  useEffect(() => {
    const bridge = dazaiCompanionBridge()
    const clearTimers = () => {
      for (const timer of timers.current) {
        clearTimeout(timer)
      }
      timers.current = []
    }

    const off = bridge.onBubbleText?.(next => {
      clearTimers()
      setText(next)
      setLeaving(false)
      timers.current.push(setTimeout(() => setLeaving(true), VISIBLE_MS))
      timers.current.push(
        setTimeout(() => {
          setText('')
          setLeaving(false)
          bridge.bubbleHidden?.()
        }, VISIBLE_MS + FADE_MS)
      )
    })

    return () => {
      off?.()
      clearTimers()
    }
  }, [])

  if (!text) {
    return null
  }

  return (
    <div className={leaving ? 'dazai-bubble is-leaving' : 'dazai-bubble'} dir="rtl" role="status">
      {text}
    </div>
  )
}

function mount(): void {
  const root = document.getElementById('root')

  if (!root) {
    return
  }

  document.documentElement.dataset.dazaiWindow = 'bubble'
  document.documentElement.dir = 'rtl'
  createRoot(root).render(<Bubble />)
}

export function mountDazaiBubbleWindow(): void {
  mount()
}
