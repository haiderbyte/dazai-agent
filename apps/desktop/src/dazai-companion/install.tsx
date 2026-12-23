import { createRoot } from 'react-dom/client'

import { DazaiCompanion } from './DazaiCompanion'
import { installDazaiHotkeyBridge } from './hotkeys'
import { installDazaiSpeechBridge } from './speech-bridge'

const ROOT_ID = 'dazai-companion-root'
const AUX_WINDOWS = new Set(['dazai-approval', 'dazai-bubble', 'dazai-companion', 'dazai-settings'])

function currentWindowKind(): string | null {
  if (typeof window === 'undefined') {
    return null
  }

  return new URLSearchParams(window.location.search).get('win')
}

/** Mount the floating Dazai companion once, outside the app's React tree. */
export function installDazaiCompanion(): void {
  if (typeof document === 'undefined' || document.getElementById(ROOT_ID)) {
    return
  }

  // The companion/settings/approval windows render their own dedicated roots.
  if (AUX_WINDOWS.has(currentWindowKind() ?? '')) {
    return
  }

  installDazaiHotkeyBridge()
  installDazaiSpeechBridge()

  const host = document.createElement('div')
  host.id = ROOT_ID
  document.body.appendChild(host)
  createRoot(host).render(<DazaiCompanion />)
}
