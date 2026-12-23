// Main-window half of the Dazai global hotkeys: the main process owns the OS
// shortcuts and sends actions here; this module acts on them inside the app.

interface DazaiActionPayload {
  action: 'mute-changed' | 'new-chat' | 'open-settings' | 'toggle-voice'
}

const VOICE_SELECTOR = [
  '[data-dazai-voice-toggle]',
  '[data-voice-input]',
  'button[aria-label*="microphone" i]',
  'button[aria-label*="mic" i]',
  'button[aria-label*="dictate" i]',
  'button[aria-label*="صوت"]',
  'button[aria-label*="ميكروفون"]',
  'button[title*="microphone" i]',
  'button[title*="mic" i]'
].join(',')

let installed = false

function toggleVoiceInput(): void {
  if (document.documentElement.dataset.dazaiMuted === '1') {
    return
  }

  const control = document.querySelector<HTMLElement>(VOICE_SELECTOR)

  if (control) {
    control.click()
  }

  // A custom event other surfaces (or a future composer integration) can listen to.
  window.dispatchEvent(new CustomEvent('dazai:voice-toggle'))
}

/** Subscribe once to the main process's companion actions. Safe to call in any window. */
export function installDazaiHotkeyBridge(): void {
  const api = window.hermesDesktop?.dazai

  if (installed || !api) {
    return
  }

  installed = true

  api.onAction((payload: DazaiActionPayload) => {
    switch (payload?.action) {
      case 'new-chat': {
        window.location.hash = '#/'
        break
      }
      case 'toggle-voice': {
        toggleVoiceInput()
        break
      }
      default: {
        break
      }
    }
  })

  api.onConfigChanged(snapshot => {
    document.documentElement.dataset.dazaiMuted = snapshot?.config?.muted ? '1' : '0'
  })
}
