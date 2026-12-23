// The always-on-top companion window: the Dazai mascot + «رفيق دزاي» panel in
// a frameless transparent aux window (opened by the Electron main process).

import { createRoot } from 'react-dom/client'

import { DazaiCompanion } from '../../dazai-companion/DazaiCompanion'
import { installDazaiSpeechBridge } from '../../dazai-companion/speech-bridge'
import '../../dazai-companion/dazai-companion.css'
import './companion-root.css'

function mount(): void {
  const root = document.getElementById('root')

  if (!root) {
    return
  }

  document.documentElement.dataset.dazaiWindow = 'companion'
  document.documentElement.dir = 'rtl'
  installDazaiSpeechBridge()
  createRoot(root).render(<DazaiCompanion />)
}

export function mountDazaiCompanionWindow(): void {
  mount()
}
