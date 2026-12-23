// Thin typed access to the Dazai companion IPC methods the preload exposes on
// window.dazaiDesktop.dazai. Every call is optional so the companion still
// renders in a plain browser preview (no Electron bridge).

export interface DazaiCompanionBridge {
  bubbleHidden?: () => void
  companionIgnoreMouse?: (ignore: boolean) => void
  companionMoveBy?: (delta: { dx: number; dy: number }) => void
  companionSay?: (text: string) => void
  onBubbleText?: (callback: (text: string) => void) => () => void
}

export function dazaiCompanionBridge(): DazaiCompanionBridge {
  if (typeof window === 'undefined') {
    return {}
  }

  const desktop = window.dazaiDesktop as unknown as { dazai?: DazaiCompanionBridge } | undefined

  return desktop?.dazai ?? {}
}
