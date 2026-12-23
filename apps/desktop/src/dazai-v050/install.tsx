import { createRoot } from 'react-dom/client'

import { DazaiV050Panel } from './DazaiV050Panel'

const ROOT_ID = 'dazai-v050-root'
const AUX_WINDOWS = new Set(['dazai-approval', 'dazai-bubble', 'dazai-companion', 'dazai-settings'])

/** Mount the «الوكلاء» panel once in the main window. */
export function installDazaiV050(): void {
  if (typeof document === 'undefined' || document.getElementById(ROOT_ID)) {
    return
  }

  if (typeof window !== 'undefined') {
    const win = new URLSearchParams(window.location.search).get('win')

    if (win && AUX_WINDOWS.has(win)) {
      return
    }
  }

  const host = document.createElement('div')

  host.id = ROOT_ID
  document.body.appendChild(host)
  createRoot(host).render(<DazaiV050Panel />)
}
