// Arabic exec-approval prompt: the desktop half of the file-bridged approval
// the Python policy module waits on. Shows the exact command and asks
// سماح مرة واحدة / سماح دائمًا لهذا الأمر / رفض.

import { useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'

import '../dazai-settings/dazai-settings.css'
import './approval-root.css'

interface ApprovalRequest {
  command: string
  cwd?: string
  id: string
  messageAr?: string
  pattern: string
  preset?: string
  reasons?: string[]
}

interface DazaiApi {
  approvalCurrent: () => Promise<ApprovalRequest | null>
  approvalDecide: (id: string, choice: 'always' | 'deny' | 'once') => Promise<{ ok: boolean }>
  onApprovalRequest: (callback: (request: ApprovalRequest) => void) => () => void
}

function presetLabel(preset?: string): string {
  if (preset === 'strict') {
    return 'صارم'
  }

  if (preset === 'open') {
    return 'مفتوح'
  }

  return 'متوازن'
}

function DazaiApprovalPrompt() {
  const api = (window.hermesDesktop?.dazai as unknown as DazaiApi | undefined) ?? undefined
  const [request, setRequest] = useState<ApprovalRequest | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!api) {
      return
    }

    let alive = true

    api
      .approvalCurrent()
      .then(current => {
        if (alive && current) {
          setRequest(current)
        }
      })
      .catch(() => undefined)

    const off = api.onApprovalRequest(next => {
      if (alive) {
        setRequest(next)
        setBusy(false)
      }
    })

    return () => {
      alive = false
      off?.()
    }
  }, [api])

  const decide = useCallback(
    async (choice: 'always' | 'deny' | 'once') => {
      if (!api || !request || busy) {
        return
      }

      setBusy(true)

      try {
        await api.approvalDecide(request.id, choice)
      } catch {
        setBusy(false)

        return
      }

      window.close()
    },
    [api, busy, request]
  )

  if (!request) {
    return (
      <main className="dazai-approval" dir="rtl">
        <p className="dazai-muted">لا يوجد طلب موافقة حاليًا.</p>
      </main>
    )
  }

  return (
    <main className="dazai-approval" dir="rtl">
      <header>
        <h1>طلب تشغيل أمر</h1>
        <span className="dazai-approval-preset">صندوق الحماية: {presetLabel(request.preset)}</span>
      </header>

      <p className="dazai-approval-lead">يريد دزاي تشغيل هذا الأمر على جهازك:</p>

      <pre className="dazai-approval-command" dir="ltr">
        {request.command}
      </pre>

      <div className="dazai-approval-meta">
        {request.cwd && (
          <span>
            مجلد العمل: <code dir="ltr">{request.cwd}</code>
          </span>
        )}
        {request.pattern && (
          <span>
            النمط المحفوظ: <code dir="ltr">{request.pattern}</code>
          </span>
        )}
        {request.messageAr && <span>{request.messageAr}</span>}
      </div>

      <div className="dazai-approval-actions">
        <button className="is-primary" disabled={busy} onClick={() => void decide('once')} type="button">
          سماح مرة واحدة
        </button>
        <button disabled={busy} onClick={() => void decide('always')} type="button">
          سماح دائمًا لهذا الأمر
        </button>
        <button className="is-danger" disabled={busy} onClick={() => void decide('deny')} type="button">
          رفض
        </button>
      </div>

      <p className="dazai-approval-hint">
        «دائمًا لهذا الأمر» يحفظ النمط في قائمة السماح، ويمكن إزالته من إعدادات رفيق دزاي. بدون إجابة ينتهي الطلب
        ويُرفض الأمر تلقائيًا.
      </p>
    </main>
  )
}

export function mountDazaiApproval(): void {
  const root = document.getElementById('root')

  if (!root) {
    return
  }

  document.documentElement.dataset.dazaiWindow = 'approval'
  document.documentElement.dir = 'rtl'
  document.title = 'طلب موافقة'
  createRoot(root).render(<DazaiApprovalPrompt />)
}
