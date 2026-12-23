// The always-on-top companion window: the round Dazai mascot (140px circle,
// thin mint ring) opening into a frameless transparent aux window. Speech
// lines go to the separate auto-hiding bubble window owned by the main process.

import { createRoot } from 'react-dom/client'

import { DazaiCompanion } from '../../dazai-companion/DazaiCompanion'
import { dazaiCompanionBridge } from '../../dazai-companion/dazai-bridge'
import { installDazaiSpeechBridge } from '../../dazai-companion/speech-bridge'
import '../../dazai-companion/dazai-companion.css'
import './companion-root.css'

function CompanionWindow() {
  const bridge = dazaiCompanionBridge()

  const onSpeak = (text: string) => {
    bridge.companionSay?.(text)
  }

  const onDragBy = (dx: number, dy: number) => {
    bridge.companionMoveBy?.({ dx, dy })
  }

  return <DazaiCompanion compact onSpeak={onSpeak} onDragBy={onDragBy} />
}

function mount(): void {
  const root = document.getElementById('root')

  if (!root) {
    return
  }

  document.documentElement.dataset.dazaiWindow = 'companion'
  document.documentElement.dir = 'rtl'
  installDazaiSpeechBridge()

  // Click-through outside the circle: while the cursor is over the transparent
  // corner of the window, forward the mouse to whatever is underneath.
  const bridge = dazaiCompanionBridge()
  let passThrough = false
  const setPassThrough = (next: boolean) => {
    if (next === passThrough) {
      return
    }
    passThrough = next
    bridge.companionIgnoreMouse?.(next)
  }
  window.addEventListener('mousemove', event => {
    const radius = Math.min(window.innerWidth, window.innerHeight) / 2 - 2
    const dx = event.clientX - window.innerWidth / 2
    const dy = event.clientY - window.innerHeight / 2
    setPassThrough(Math.sqrt(dx * dx + dy * dy) > radius)
  })
  document.addEventListener('mouseleave', () => setPassThrough(true))

  createRoot(root).render(<CompanionWindow />)
}

export function mountDazaiCompanionWindow(): void {
  mount()
}
