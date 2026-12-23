// Bridges speech playback state to the animated companion across every
// renderer window. The main window owns TTS ($voicePlayback) and speechSynthesis;
// the floating companion window is a separate renderer, so the state is
// relayed through the Electron window relay (or BroadcastChannel), and the
// avatar listens for the local `dazai-speech` CustomEvent.

import { $voicePlayback } from '@/store/voice-playback'

interface SpeechPayload {
  dazai: 'speech'
  speaking: boolean
}

let installed = false
let channel: BroadcastChannel | null = null

function emitLocal(speaking: boolean): void {
  window.dispatchEvent(new CustomEvent<{ speaking: boolean }>('dazai-speech', { detail: { speaking } }))
}

function isSpeechPayload(payload: unknown): payload is SpeechPayload {
  return (
    typeof payload === 'object' &&
    payload !== null &&
    (payload as { dazai?: unknown }).dazai === 'speech' &&
    typeof (payload as { speaking?: unknown }).speaking === 'boolean'
  )
}

function broadcastSpeaking(speaking: boolean): void {
  emitLocal(speaking)

  const payload: SpeechPayload = { dazai: 'speech', speaking }

  try {
    channel?.postMessage(payload)
  } catch {
    // Closed channel: the relay below still carries the state where available.
  }

  try {
    window.hermesDesktop?.windowRelay?.send(payload)
  } catch {
    // No cross-window relay in this host (browser preview); local event is enough.
  }
}

function patchSpeechSynthesis(): void {
  const synth = window.speechSynthesis

  if (!synth || typeof synth.speak !== 'function') {
    return
  }

  const originalSpeak = synth.speak.bind(synth)

  synth.speak = (utterance: SpeechSynthesisUtterance) => {
    const previousStart = utterance.onstart
    const previousEnd = utterance.onend
    const previousError = utterance.onerror

    utterance.onstart = event => {
      broadcastSpeaking(true)
      previousStart?.call(utterance, event)
    }

    const afterSpeechEvent = () => {
      window.setTimeout(() => {
        if (!synth.speaking && !synth.pending) {
          broadcastSpeaking(false)
        }
      }, 60)
    }

    utterance.onend = event => {
      previousEnd?.call(utterance, event)
      afterSpeechEvent()
    }

    utterance.onerror = event => {
      previousError?.call(utterance, event)
      afterSpeechEvent()
    }

    broadcastSpeaking(true)
    originalSpeak(utterance)
  }
}

/** Install once per renderer window; safe to call from every entry point. */
export function installDazaiSpeechBridge(): void {
  if (installed || typeof window === 'undefined') {
    return
  }

  installed = true

  try {
    if (typeof BroadcastChannel !== 'undefined') {
      channel = new BroadcastChannel('dazai-companion')
      channel.addEventListener('message', event => {
        if (isSpeechPayload(event.data)) {
          emitLocal(event.data.speaking)
        }
      })
    }
  } catch {
    channel = null
  }

  try {
    window.hermesDesktop?.windowRelay?.onMessage(payload => {
      if (isSpeechPayload(payload)) {
        emitLocal(payload.speaking)
      }
    })
  } catch {
    // Relay unavailable; BroadcastChannel still works in the browser preview.
  }

  $voicePlayback.subscribe(state => {
    broadcastSpeaking(state.status === 'speaking')
  })

  patchSpeechSynthesis()
}
