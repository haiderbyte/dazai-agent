// Animated 2D anime avatar for «رفيق دزاي»: renders the Iki model on a WebGL2
// canvas (transparent background), idles (blink / breath / gaze / hair),
// follows the mouse pointer, lip-syncs to active TTS and switches expressions
// with the companion mood. Falls back to the image companion on any failure.

import { useEffect, useRef } from 'react'

import type { IkiMotion, IkiPlayer } from '@ikijs/engine'
import type { IkiModel } from '@ikijs/format'

import { $voicePlayback } from '@/store/voice-playback'

import { isWebGl2Available, reportAvatarFallback, reportAvatarReady } from './avatar-status'

export type DazaiMood = 'angry' | 'cry' | 'happy' | 'laugh' | 'sad' | 'surprised' | 'think'

interface DazaiAvatarProps {
  mood: DazaiMood
  onFallback: (reason: string) => void
  onReady: () => void
}

// Model expression per companion mood (Iki's auto-rigged defaults);
// «think» uses the model's Thinking loop instead.
const MOOD_EXPRESSION: Record<DazaiMood, string | null> = {
  angry: 'angry',
  cry: 'sad',
  happy: 'smile',
  laugh: 'laugh',
  sad: 'sad',
  surprised: 'surprised',
  think: null
}

const MOOD_MOTION: Partial<Record<DazaiMood, string>> = {
  cry: 'Droop',
  laugh: 'Bounce'
}

const FRAME_MS = 1000 / 30

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value))
}

/** Approximate lip-sync amplitude (0..1) while TTS is speaking. */
function speechAmplitude(now: number): number {
  const t = now / 1000
  const waveA = 0.5 + 0.5 * Math.sin(t * 13.1)
  const waveB = 0.5 + 0.5 * Math.sin(t * 7.3 + 1.1)
  const waveC = 0.5 + 0.5 * Math.sin(t * 23.7 + 2.4)

  return Math.min(0.92, 0.12 + 0.62 * waveA * waveB + 0.14 * waveC)
}

export function DazaiAvatar({ mood, onFallback, onReady }: DazaiAvatarProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const moodRef = useRef(mood)
  const speakingRef = useRef(false)
  const fallbackRef = useRef(false)
  const onFallbackRef = useRef(onFallback)
  const onReadyRef = useRef(onReady)
  const applyMoodRef = useRef<((next: DazaiMood) => void) | null>(null)

  useEffect(() => {
    moodRef.current = mood
  }, [mood])

  useEffect(() => {
    onFallbackRef.current = onFallback
    onReadyRef.current = onReady
  }, [onFallback, onReady])

  useEffect(() => {
    applyMoodRef.current?.(mood)
  }, [mood])

  useEffect(() => {
    const canvas = canvasRef.current

    if (!canvas) {
      return
    }

    let cancelled = false
    let player: IkiPlayer | null = null
    let motion: IkiMotion | null = null
    let standardParameter: typeof import('@ikijs/format').StandardParameter | null = null
    let rafId = 0
    let ready = false
    let paused = document.hidden
    let mouth = 0
    let lastDraw = 0
    let hasGaze = false
    let reducedUntil = 0
    const media = window.matchMedia('(prefers-reduced-motion: reduce)')
    let reduced = media.matches
    const pointer = { active: false, x: 0, y: 0 }

    const fail = (reason: string) => {
      if (cancelled || fallbackRef.current) {
        return
      }

      fallbackRef.current = true

      if (rafId) {
        cancelAnimationFrame(rafId)
        rafId = 0
      }

      const current = player
      player = null
      motion = null

      if (current) {
        try {
          current.destroy()
        } catch {
          // Already lost context; nothing to release.
        }
      }

      reportAvatarFallback(reason)
      onFallbackRef.current(reason)
    }

    const applyMood = (next: DazaiMood) => {
      if (!motion) {
        return
      }

      if (next === 'think') {
        if (motion.setLoop('Thinking')) {
          motion.stopExpression()
        } else {
          motion.setLoop('Idle')

          if (!motion.playExpression('nervous')) {
            motion.stopExpression()
          }
        }
      } else {
        motion.setLoop('Idle')
        const expression = MOOD_EXPRESSION[next]

        if (!expression || !motion.playExpression(expression)) {
          motion.stopExpression()
        }
      }

      const clip = MOOD_MOTION[next]

      if (clip) {
        motion.playMotion(clip, 0)
      }
    }

    const drawFrame = (now: number) => {
      if (!player || !motion || !standardParameter) {
        return
      }

      if (pointer.active) {
        motion.setGazeTarget(pointer.x, pointer.y)
        hasGaze = true
      } else if (hasGaze) {
        motion.clearGazeTarget()
        hasGaze = false
      }

      motion.update(now)

      const speaking =
        speakingRef.current || (typeof window.speechSynthesis !== 'undefined' && window.speechSynthesis.speaking)
      const target = speaking ? speechAmplitude(now) : 0

      mouth += (target - mouth) * (speaking ? 0.5 : 0.28)

      if (!speaking && mouth < 0.01) {
        mouth = 0
      }

      // Host-owned signal: write AFTER update() so it wins over expressions.
      player.setParameter(standardParameter.MouthOpen, mouth)
      player.renderFrame()
    }

    const schedule = () => {
      if (cancelled || !ready || paused || rafId !== 0) {
        return
      }

      rafId = requestAnimationFrame(tick)
    }

    const tick = (now: number) => {
      rafId = 0

      if (cancelled || !ready || paused) {
        return
      }

      if (reduced) {
        if (now <= reducedUntil) {
          drawFrame(now)
          rafId = requestAnimationFrame(tick)
        } else {
          drawFrame(now)
        }

        return
      }

      if (now - lastDraw >= FRAME_MS - 0.5) {
        lastDraw = now
        drawFrame(now)
      }

      schedule()
    }

    const onPointerMove = (event: PointerEvent) => {
      const rect = canvas.getBoundingClientRect()

      if (rect.width === 0 || rect.height === 0) {
        return
      }

      const centerX = rect.left + rect.width / 2
      const centerY = rect.top + rect.height / 2
      const span = Math.max(140, Math.min(window.innerWidth, window.innerHeight) * 0.45)

      pointer.x = clamp((event.clientX - centerX) / span, -1, 1)
      pointer.y = clamp(-(event.clientY - centerY) / span, -1, 1)
      pointer.active = true
    }

    const onPointerLeave = () => {
      pointer.active = false
    }

    const onSpeech = (event: Event) => {
      const detail = (event as CustomEvent<{ speaking?: boolean }>).detail

      if (detail && typeof detail.speaking === 'boolean') {
        speakingRef.current = detail.speaking
      }
    }

    const onVisibility = () => {
      paused = document.hidden

      if (paused) {
        if (rafId) {
          cancelAnimationFrame(rafId)
          rafId = 0
        }
      } else {
        schedule()
      }
    }

    const onMotionPreference = () => {
      reduced = media.matches

      if (reduced) {
        reducedUntil = 0

        if (rafId) {
          cancelAnimationFrame(rafId)
          rafId = 0
        }

        drawFrame(performance.now())
      } else {
        lastDraw = 0
        schedule()
      }
    }

    const onContextLost = (event: Event) => {
      event.preventDefault()
      fail('انقطع WebGL2')
    }

    speakingRef.current =
      $voicePlayback.get().status === 'speaking' ||
      (typeof window.speechSynthesis !== 'undefined' && window.speechSynthesis.speaking)

    window.addEventListener('pointermove', onPointerMove, { passive: true })
    window.addEventListener('blur', onPointerLeave)
    document.addEventListener('pointerleave', onPointerLeave)
    window.addEventListener('dazai-speech', onSpeech)
    document.addEventListener('visibilitychange', onVisibility)
    media.addEventListener('change', onMotionPreference)
    canvas.addEventListener('webglcontextlost', onContextLost)

    const resizeObserver =
      typeof ResizeObserver === 'undefined'
        ? null
        : new ResizeObserver(() => {
            if (ready && player) {
              player.renderFrame()
            }
          })

    resizeObserver?.observe(canvas)

    applyMoodRef.current = (next: DazaiMood) => {
      applyMood(next)

      if (ready) {
        if (reduced) {
          reducedUntil = performance.now() + 450
          schedule()
        } else {
          schedule()
        }
      }
    }

    const load = async () => {
      if (!isWebGl2Available()) {
        fail('المتصفح أو الجهاز لا يدعم WebGL2')

        return
      }

      try {
        const [engine, format, rawModel] = await Promise.all([
          import('@ikijs/engine'),
          import('@ikijs/format'),
          import('../assets/dazai/dazai.iki?raw')
        ])

        if (cancelled) {
          return
        }

        standardParameter = format.StandardParameter

        let model: IkiModel

        try {
          model = format.loadIkiModel(rawModel.default)
        } catch {
          fail('ملف شخصية دزاي المتحركة غير صالح')

          return
        }

        const instance = new engine.IkiPlayer(canvas)
        player = instance
        const result = await instance.load(model)

        if (cancelled) {
          return
        }

        if (result.superseded) {
          return
        }

        if (result.failedTextures.length > 0) {
          fail('تعذّر تحميل صور شخصية دزاي المتحركة')

          return
        }

        motion = new engine.IkiMotion(
          model,
          id => instance.getParameter(id),
          (id, value) => instance.setParameter(id, value)
        )

        motion.update(performance.now())
        applyMood(moodRef.current)
        ready = true
        reportAvatarReady()
        onReadyRef.current()
        lastDraw = performance.now()
        drawFrame(lastDraw)
        schedule()
      } catch {
        fail('تعذّر تشغيل شخصية دزاي المتحركة')
      }
    }

    void load()

    return () => {
      cancelled = true

      if (rafId) {
        cancelAnimationFrame(rafId)
        rafId = 0
      }

      applyMoodRef.current = null
      window.removeEventListener('pointermove', onPointerMove)
      window.removeEventListener('blur', onPointerLeave)
      document.removeEventListener('pointerleave', onPointerLeave)
      window.removeEventListener('dazai-speech', onSpeech)
      document.removeEventListener('visibilitychange', onVisibility)
      media.removeEventListener('change', onMotionPreference)
      canvas.removeEventListener('webglcontextlost', onContextLost)
      resizeObserver?.disconnect()

      const current = player
      player = null
      motion = null

      if (current) {
        try {
          current.destroy()
        } catch {
          // Nothing left to release.
        }
      }
    }
  }, [])

  return <canvas aria-hidden="true" className="dazai-companion-canvas" ref={canvasRef} />
}
