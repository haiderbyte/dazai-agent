// One short Arabic line in the settings window describing the animated
// companion: working, ready, or the reason it fell back to the static images.

import { useEffect, useState } from 'react'

import {
  type DazaiAvatarStatus,
  isWebGl2Available,
  readAvatarStatus
} from '../../dazai-companion/avatar-status'
import './avatar-status-banner.css'

export function AvatarStatusBanner() {
  const [status, setStatus] = useState<DazaiAvatarStatus | null>(() => readAvatarStatus())
  const [webgl2] = useState(() => isWebGl2Available())

  useEffect(() => {
    const update = () => setStatus(readAvatarStatus())

    window.addEventListener('storage', update)
    window.addEventListener('dazai-avatar-status', update)
    update()

    return () => {
      window.removeEventListener('storage', update)
      window.removeEventListener('dazai-avatar-status', update)
    }
  }, [])

  let text: string
  let failed = false

  if (status?.mode === 'iki') {
    text = 'الشخصية المتحركة تعمل (Iki على WebGL2).'
  } else if (status?.mode === 'fallback') {
    failed = true
    text = `الشخصية المتحركة غير متاحة — ${status.reason ?? 'تعذّر التشغيل'}؛ يُعرض الرفيق الثابت بدلًا منها.`
  } else if (webgl2) {
    text = 'الشخصية المتحركة جاهزة (Iki على WebGL2) وتُشغَّل مع رفيق دزاي.'
  } else {
    failed = true
    text = 'الشخصية المتحركة غير متاحة — المتصفح أو الجهاز لا يدعم WebGL2؛ يُعرض الرفيق الثابت بدلًا منها.'
  }

  return (
    <p className={`dazai-avatar-status${failed ? ' is-fallback' : ''}`} dir="rtl" role="status">
      {text}
    </p>
  )
}
