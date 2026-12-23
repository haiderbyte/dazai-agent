import { useCallback, useEffect, useMemo, useState } from 'react'

type CapabilityId = 'browser' | 'camera' | 'location' | 'screen' | 'shell' | 'stt' | 'tts'
type GuardPreset = 'balanced' | 'open' | 'strict'
type HotkeySlot = 'companionSettings' | 'voiceInput'
type TabId = 'diagnostics' | 'guardbox' | 'hotkeys' | 'permissions'

interface CapabilityMeta {
  description: string
  id: CapabilityId
  label: string
}

const CAPABILITIES: CapabilityMeta[] = [
  { id: 'shell', label: 'أوامر النظام', description: 'تشغيل أوامر الطرفية على الجهاز' },
  { id: 'browser', label: 'التحكم بالمتصفح', description: 'فتح الصفحات والتحكم بالمتصفح' },
  { id: 'camera', label: 'الكاميرا', description: 'التقاط صور من الكاميرا' },
  { id: 'screen', label: 'الشاشة (لقطات)', description: 'أخذ لقطات من الشاشة' },
  { id: 'location', label: 'الموقع', description: 'قراءة موقع الجهاز' },
  { id: 'tts', label: 'النطق (TTS)', description: 'قراءة الردود بصوت مسموع' },
  { id: 'stt', label: 'السماع (STT/ميكروفون)', description: 'تحويل كلامك إلى نص بالميكروفون' }
]

const PRESETS: Array<{ description: string; id: GuardPreset; label: string }> = [
  {
    id: 'strict',
    label: 'صارم',
    description: 'يعمل الأمر داخل مجلد المشروع فقط، ويمنع أوامر الشبكة والحافظة، ومهلة قصيرة 15 ثانية.'
  },
  {
    id: 'balanced',
    label: 'متوازن (الافتراضي)',
    description: 'يعمل داخل مجلد المشروع أو مجلد المستخدم، ويطلب موافقة لأوامر الشبكة والحافظة، ومهلة 60 ثانية.'
  },
  {
    id: 'open',
    label: 'مفتوح',
    description: 'يعمل من أي مجلد، ويسمح بأوامر الشبكة والحافظة، ومهلة 5 دقائق.'
  }
]

interface HotkeyStatus {
  accelerator: string
  error: 'invalid' | 'taken' | null
  registered: boolean
}

interface CompanionConfig {
  approvals: { allow: string[]; deny: string[] }
  capabilities: Record<CapabilityId, boolean>
  companionWindow: { alwaysOnTop: boolean; enabled: boolean }
  guardbox: { allowRoots: string[]; preset: GuardPreset }
  hotkeys: { companionSettings: string; voiceInput: string }
  minimizeToTray: boolean
  muted: boolean
  version: number
}

interface Snapshot {
  config: CompanionConfig
  hotkeys: Record<HotkeySlot, HotkeyStatus>
}

interface Diagnostics {
  appVersion: string
  configPath: string
  electron: string
  hermesHome: string
  model: string | null
  node: string
  platform: string
  provider: string | null
  recentErrors: string[]
}

interface GuardEvaluation {
  decision: 'allow' | 'deny' | 'prompt'
  matched: string
  messageAr: string
  pattern: string
  reasons: string[]
  timeoutMs: number
}

const TABS: Array<{ id: TabId; label: string }> = [
  { id: 'permissions', label: 'الصلاحيات' },
  { id: 'guardbox', label: 'صندوق الحماية' },
  { id: 'hotkeys', label: 'الاختصارات' },
  { id: 'diagnostics', label: 'التشخيص' }
]

function hotkeyErrorText(status: HotkeyStatus | undefined): string {
  if (!status) {
    return 'غير معروف'
  }

  if (status.registered) {
    return `مسجّل: ${status.accelerator}`
  }

  if (status.error === 'taken') {
    return `غير متاح: ${status.accelerator} مستخدم من تطبيق آخر`
  }

  if (status.error === 'invalid') {
    return `اختصار غير صالح: ${status.accelerator || '—'}`
  }

  return `غير مسجّل: ${status.accelerator}`
}

export function DazaiSettings() {
  const api = typeof window !== 'undefined' ? window.hermesDesktop?.dazai : undefined
  const [tab, setTab] = useState<TabId>('permissions')
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [savedNote, setSavedNote] = useState('')
  const [hotkeyDraft, setHotkeyDraft] = useState({ companionSettings: '', voiceInput: '' })
  const [diagnostics, setDiagnostics] = useState<Diagnostics | null>(null)
  const [runtime, setRuntime] = useState<{ gateway: string }>({ gateway: '—' })
  const [testCommand, setTestCommand] = useState('')
  const [evaluation, setEvaluation] = useState<GuardEvaluation | null>(null)
  const [copied, setCopied] = useState(false)

  const applySnapshot = useCallback((next: Snapshot) => {
    setSnapshot(next)
    setHotkeyDraft({
      voiceInput: next.config.hotkeys.voiceInput,
      companionSettings: next.config.hotkeys.companionSettings
    })
  }, [])

  useEffect(() => {
    if (!api) {
      return
    }

    let alive = true

    api
      .getConfig()
      .then(next => {
        if (alive) {
          applySnapshot(next)
        }
      })
      .catch(() => undefined)

    const off = api.onConfigChanged(next => {
      if (alive) {
        applySnapshot(next)
      }
    })

    return () => {
      alive = false
      off?.()
    }
  }, [api, applySnapshot])

  const flash = useCallback((text: string) => {
    setSavedNote(text)
    window.setTimeout(() => setSavedNote(current => (current === text ? '' : current)), 2200)
  }, [])

  const patchConfig = useCallback(
    async (patch: Record<string, unknown>) => {
      if (!api) {
        return
      }

      try {
        const next = await api.setConfig(patch)
        applySnapshot(next)
        flash('تم الحفظ')
      } catch {
        flash('تعذّر الحفظ')
      }
    },
    [api, applySnapshot, flash]
  )

  const toggleCapability = useCallback(
    (id: CapabilityId) => {
      if (!snapshot) {
        return
      }

      void patchConfig({ capabilities: { [id]: !snapshot.config.capabilities[id] } })
    },
    [patchConfig, snapshot]
  )

  const loadDiagnostics = useCallback(async () => {
    if (!api) {
      return
    }

    try {
      const data = await api.diagnostics()
      setDiagnostics(data)
    } catch {
      setDiagnostics(null)
    }

    try {
      const gateway = await window.hermesDesktop?.gatewayService?.get()
      const enabled = Boolean((gateway as { enabled?: boolean } | undefined)?.enabled)
      setRuntime({ gateway: enabled ? 'مفعّل' : 'غير مفعّل' })
    } catch {
      setRuntime({ gateway: 'غير معروف' })
    }
  }, [api])

  useEffect(() => {
    if (tab === 'diagnostics') {
      void loadDiagnostics()
    }
  }, [tab, loadDiagnostics])

  const diagnosticsText = useMemo(() => {
    if (!diagnostics) {
      return ''
    }

    const lines = [
      `إصدار التطبيق: ${diagnostics.appVersion}`,
      `Electron: ${diagnostics.electron} — Node: ${diagnostics.node}`,
      `النظام: ${diagnostics.platform}`,
      `المزوّد: ${diagnostics.provider ?? 'غير محدد'}`,
      `الموديل: ${diagnostics.model ?? 'غير محدد'}`,
      `حالة البوابة: ${runtime.gateway}`,
      `ملف الإعدادات: ${diagnostics.configPath}`,
      '',
      'أحدث الأخطاء:',
      ...(diagnostics.recentErrors.length > 0 ? diagnostics.recentErrors : ['لا توجد أخطاء مسجّلة'])
    ]

    return lines.join('\n')
  }, [diagnostics, runtime.gateway])

  const copyDiagnostics = useCallback(async () => {
    if (!diagnosticsText) {
      return
    }

    try {
      await navigator.clipboard.writeText(diagnosticsText)
    } catch {
      await window.hermesDesktop?.writeClipboard?.(diagnosticsText)
    }

    setCopied(true)
    window.setTimeout(() => setCopied(false), 1800)
  }, [diagnosticsText])

  if (!api) {
    return (
      <main className="dazai-settings" dir="rtl">
        <p className="dazai-settings-empty">إعدادات رفيق دزاي متاحة من تطبيق سطح المكتب فقط.</p>
      </main>
    )
  }

  if (!snapshot) {
    return (
      <main className="dazai-settings" dir="rtl">
        <p className="dazai-settings-empty">جارٍ التحميل…</p>
      </main>
    )
  }

  const { config, hotkeys } = snapshot

  return (
    <main className="dazai-settings" dir="rtl">
      <header className="dazai-settings-header">
        <div>
          <h1>إعدادات رفيق دزاي</h1>
          <p>الصلاحيات وصندوق الحماية والاختصارات والتشخيص.</p>
        </div>
        {savedNote && <span className="dazai-saved">{savedNote}</span>}
      </header>

      <nav className="dazai-tabs" role="tablist">
        {TABS.map(item => (
          <button
            aria-selected={tab === item.id}
            className={`dazai-tab${tab === item.id ? ' is-active' : ''}`}
            key={item.id}
            onClick={() => setTab(item.id)}
            role="tab"
            type="button"
          >
            {item.label}
          </button>
        ))}
      </nav>

      {tab === 'permissions' && (
        <section className="dazai-panel">
          <p className="dazai-panel-hint">
            كل صلاحية تُفعَّل على حدة. الصلاحيات الحساسة معطّلة افتراضيًا، وأي أداة تحتاج صلاحية معطّلة تُرفض برسالة
            عربية قصيرة.
          </p>
          <ul className="dazai-list">
            {CAPABILITIES.map(item => (
              <li className="dazai-row" key={item.id}>
                <div>
                  <strong>{item.label}</strong>
                  <span>{item.description}</span>
                </div>
                <button
                  aria-checked={config.capabilities[item.id]}
                  aria-label={item.label}
                  className={`dazai-switch${config.capabilities[item.id] ? ' is-on' : ''}`}
                  onClick={() => toggleCapability(item.id)}
                  role="switch"
                  type="button"
                >
                  <span className="dazai-switch-knob" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {tab === 'guardbox' && (
        <section className="dazai-panel">
          <p className="dazai-panel-hint">
            «صندوق الحماية» يضبط مجال مجلد العمل وأوامر الشبكة والحافظة والمهلة قبل أي أمر طرفية. أي أمر غير محفوظ
            يطلب موافقتك أولًا (سماح مرة واحدة / دائمًا لهذا الأمر / رفض).
          </p>

          <div className="dazai-presets">
            {PRESETS.map(preset => (
              <button
                aria-pressed={config.guardbox.preset === preset.id}
                className={`dazai-preset${config.guardbox.preset === preset.id ? ' is-active' : ''}`}
                key={preset.id}
                onClick={() => void patchConfig({ guardbox: { preset: preset.id } })}
                type="button"
              >
                <strong>{preset.label}</strong>
                <span>{preset.description}</span>
              </button>
            ))}
          </div>

          <div className="dazai-approvals">
            <div>
              <h2>أوامر مسموح بها دائمًا</h2>
              {config.approvals.allow.length === 0 ? (
                <p className="dazai-muted">لا شيء بعد.</p>
              ) : (
                <ul className="dazai-chip-list">
                  {config.approvals.allow.map(pattern => (
                    <li key={pattern}>
                      <code>{pattern}</code>
                      <button
                        aria-label={`إزالة ${pattern}`}
                        onClick={() => void api.removeApproval('allow', pattern)}
                        type="button"
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h2>أوامر مرفوضة دائمًا</h2>
              {config.approvals.deny.length === 0 ? (
                <p className="dazai-muted">لا شيء بعد.</p>
              ) : (
                <ul className="dazai-chip-list">
                  {config.approvals.deny.map(pattern => (
                    <li key={pattern}>
                      <code>{pattern}</code>
                      <button
                        aria-label={`إزالة ${pattern}`}
                        onClick={() => void api.removeApproval('deny', pattern)}
                        type="button"
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div className="dazai-tester">
            <h2>تجربة أمر</h2>
            <div className="dazai-tester-row">
              <input
                dir="ltr"
                onChange={event => setTestCommand(event.target.value)}
                placeholder="اكتب أمرًا لمعرفة قرار صندوق الحماية"
                value={testCommand}
              />
              <button
                onClick={() => {
                  void api
                    .evaluateCommand({ command: testCommand, cwd: diagnostics?.hermesHome })
                    .then(result => setEvaluation(result))
                    .catch(() => setEvaluation(null))
                }}
                type="button"
              >
                افحص
              </button>
            </div>
            {evaluation && (
              <p className={`dazai-eval is-${evaluation.decision}`}>
                {evaluation.decision === 'allow' ? 'مسموح' : evaluation.decision === 'prompt' ? 'يطلب موافقة' : 'مرفوض'} —{' '}
                {evaluation.messageAr}
              </p>
            )}
          </div>
        </section>
      )}

      {tab === 'hotkeys' && (
        <section className="dazai-panel">
          <p className="dazai-panel-hint">
            اختصارات عامة تعمل من أي تطبيق. اكتب الاختصار بصيغة Electron مثل Ctrl+Alt+Shift+V.
          </p>

          <label className="dazai-field">
            <span>تشغيل/إيقاف إدخال الصوت (الميكروفون)</span>
            <input
              dir="ltr"
              onChange={event => setHotkeyDraft(prev => ({ ...prev, voiceInput: event.target.value }))}
              value={hotkeyDraft.voiceInput}
            />
            <small>{hotkeyErrorText(hotkeys.voiceInput)}</small>
          </label>

          <label className="dazai-field">
            <span>فتح إعدادات رفيق دزاي</span>
            <input
              dir="ltr"
              onChange={event => setHotkeyDraft(prev => ({ ...prev, companionSettings: event.target.value }))}
              value={hotkeyDraft.companionSettings}
            />
            <small>{hotkeyErrorText(hotkeys.companionSettings)}</small>
          </label>

          <div className="dazai-actions">
            <button className="is-primary" onClick={() => void patchConfig({ hotkeys: hotkeyDraft })} type="button">
              حفظ وتفعيل
            </button>
            <button
              onClick={() =>
                setHotkeyDraft({ voiceInput: 'Ctrl+Alt+Shift+V', companionSettings: 'Ctrl+Alt+;' })
              }
              type="button"
            >
              استعادة الافتراضي
            </button>
          </div>

          <div className="dazai-toggle-row">
            <span>الرفيق العائم دائمًا في الأعلى</span>
            <button
              aria-checked={config.companionWindow.alwaysOnTop}
              aria-label="الرفيق العائم دائمًا في الأعلى"
              className={`dazai-switch${config.companionWindow.alwaysOnTop ? ' is-on' : ''}`}
              onClick={() =>
                void patchConfig({ companionWindow: { alwaysOnTop: !config.companionWindow.alwaysOnTop } })
              }
              role="switch"
              type="button"
            >
              <span className="dazai-switch-knob" />
            </button>
          </div>

          <div className="dazai-toggle-row">
            <span>إظهار نافذة رفيق دزاي العائمة</span>
            <button
              aria-checked={config.companionWindow.enabled}
              aria-label="إظهار نافذة رفيق دزاي العائمة"
              className={`dazai-switch${config.companionWindow.enabled ? ' is-on' : ''}`}
              onClick={() => void patchConfig({ companionWindow: { enabled: !config.companionWindow.enabled } })}
              role="switch"
              type="button"
            >
              <span className="dazai-switch-knob" />
            </button>
          </div>

          <div className="dazai-toggle-row">
            <span>التصغير إلى شريط النظام</span>
            <button
              aria-checked={config.minimizeToTray}
              aria-label="التصغير إلى شريط النظام"
              className={`dazai-switch${config.minimizeToTray ? ' is-on' : ''}`}
              onClick={() => void patchConfig({ minimizeToTray: !config.minimizeToTray })}
              role="switch"
              type="button"
            >
              <span className="dazai-switch-knob" />
            </button>
          </div>
        </section>
      )}

      {tab === 'diagnostics' && (
        <section className="dazai-panel">
          <div className="dazai-diag-head">
            <h2>التشخيص</h2>
            <div className="dazai-actions">
              <button onClick={() => void loadDiagnostics()} type="button">
                تحديث
              </button>
              <button className="is-primary" onClick={() => void copyDiagnostics()} type="button">
                {copied ? 'تم النسخ' : 'نسخ التقرير'}
              </button>
            </div>
          </div>

          {!diagnostics ? (
            <p className="dazai-muted">جارٍ جمع البيانات…</p>
          ) : (
            <>
              <dl className="dazai-facts">
                <div>
                  <dt>إصدار التطبيق</dt>
                  <dd>{diagnostics.appVersion}</dd>
                </div>
                <div>
                  <dt>المزوّد / الموديل</dt>
                  <dd>
                    {diagnostics.provider ?? 'غير محدد'} / {diagnostics.model ?? 'غير محدد'}
                  </dd>
                </div>
                <div>
                  <dt>Node / Electron</dt>
                  <dd>
                    {diagnostics.node} / {diagnostics.electron}
                  </dd>
                </div>
                <div>
                  <dt>حالة البوابة</dt>
                  <dd>{runtime.gateway}</dd>
                </div>
              </dl>

              <h3>أحدث الأخطاء</h3>
              <pre className="dazai-errors" dir="ltr">
                {diagnostics.recentErrors.length > 0
                  ? diagnostics.recentErrors.join('\n')
                  : 'لا توجد أخطاء مسجّلة'}
              </pre>
            </>
          )}
        </section>
      )}
    </main>
  )
}
