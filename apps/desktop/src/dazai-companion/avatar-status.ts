// Shared status of the animated Dazai avatar. The companion (panel or floating
// window) writes it; the settings window reads it to explain any fallback.
// localStorage is shared by every Electron renderer window on the same origin.

export type DazaiAvatarMode = 'fallback' | 'iki'

export interface DazaiAvatarStatus {
  mode: DazaiAvatarMode
  reason?: string
  updatedAt: number
}

const STORAGE_KEY = 'dazai.avatar.status'

export function isWebGl2Available(): boolean {
  if (typeof document === 'undefined') {
    return false
  }

  try {
    const probe = document.createElement('canvas')
    const gl = probe.getContext('webgl2')

    if (!gl) {
      return false
    }

    gl.getExtension('WEBGL_lose_context')?.loseContext()

    return true
  } catch {
    return false
  }
}

export function readAvatarStatus(): DazaiAvatarStatus | null {
  if (typeof window === 'undefined') {
    return null
  }

  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)

    if (!raw) {
      return null
    }

    const parsed = JSON.parse(raw) as Partial<DazaiAvatarStatus> | null

    if (!parsed || (parsed.mode !== 'iki' && parsed.mode !== 'fallback')) {
      return null
    }

    return {
      mode: parsed.mode,
      reason: typeof parsed.reason === 'string' && parsed.reason.trim() ? parsed.reason : undefined,
      updatedAt: typeof parsed.updatedAt === 'number' ? parsed.updatedAt : 0
    }
  } catch {
    return null
  }
}

function writeAvatarStatus(next: Omit<DazaiAvatarStatus, 'updatedAt'>): void {
  if (typeof window === 'undefined') {
    return
  }

  const status: DazaiAvatarStatus = { ...next, updatedAt: Date.now() }

  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(status))
  } catch {
    // Storage may be unavailable in a locked-down renderer; the event below still updates this window.
  }

  window.dispatchEvent(new CustomEvent<DazaiAvatarStatus>('dazai-avatar-status', { detail: status }))
}

export function reportAvatarReady(): void {
  writeAvatarStatus({ mode: 'iki' })
}

export function reportAvatarFallback(reason: string): void {
  writeAvatarStatus({ mode: 'fallback', reason })
}
