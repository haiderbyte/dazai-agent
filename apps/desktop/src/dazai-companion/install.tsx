import { createRoot } from 'react-dom/client'

import { DazaiCompanion } from './DazaiCompanion'

const ROOT_ID = 'dazai-companion-root'

/** Mount the floating Dazai companion once, outside the app's React tree. */
export function installDazaiCompanion(): void {
  if (typeof document === 'undefined' || document.getElementById(ROOT_ID)) {
    return
  }

  const host = document.createElement('div')
  host.id = ROOT_ID
  document.body.appendChild(host)
  createRoot(host).render(<DazaiCompanion />)
}
