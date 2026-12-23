// Companion Settings — the Arabic RTL window opened from the tray («الإعدادات»)
// or the Ctrl+Alt+; global hotkey. Self-contained so it renders without the
// app shell or the i18n catalogue.

import { createRoot } from 'react-dom/client'

import { AvatarStatusBanner } from './AvatarStatusBanner'
import { DazaiSettings } from './DazaiSettings'
import './dazai-settings.css'

export function mountDazaiSettings(): void {
  const root = document.getElementById('root')

  if (!root) {
    return
  }

  document.documentElement.dataset.dazaiWindow = 'settings'
  document.documentElement.dir = 'rtl'
  document.title = 'إعدادات رفيق دزاي'
  createRoot(root).render(
    <>
      <AvatarStatusBanner />
      <DazaiSettings />
    </>
  )
}
