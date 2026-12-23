// Animated 2D anime avatar for «رفيق دزاي»: renders the 0.4.0 head-only Iki
// model on a WebGL2 canvas (transparent background). It stays "alive" with
// irregular blinking, wandering gaze that follows the pointer and eases back,
// calm breathing, breeze-driven hair physics, an eye-sparkle pulse on replies
// and expressions, a brow lift while talking, occasional soft expressions,
// and pointer hover/click reactions. Falls back to the image companion on any
// failure. Respects prefers-reduced-motion and drops to a low frame rate
// while idle.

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

// Model expression per companion mood; «think» uses the model's Thinking loop.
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

const FRAME_MS_ACTIVE = 1000 / 30
const FRAME_MS_IDLE = 1000 / 15

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value))
}

function rand(min: number, max: number): number {
  return min + Math.random() * (max - min)
}

function smoothstep(t: number): number {
  const c = clamp(t, 0, 1)
  return c * c * (3 - 2 * c)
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
  const sparkleRef = useRef(0)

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
    let lastNow = 0
    let hasGaze = false
    let reducedUntil = 0
    const media = window.matchMedia('(prefers-reduced-motion: reduce)')
    let reduced = media.matches
    const pointer = { active: false, x: 0, y: 0 }

    // --- life-state -------------------------------------------------------
    const paramValues = new Map<string, number>()
    let blinkStart = -1
    let nextBlinkAt = 1.4
    let pendingDoubleBlinkAt = -1
    let gazeX = 0
    let gazeY = 0
    let gazeTargetX = 0
    let gazeTargetY = 0
    let nextWanderAt = 1.5
    let sparkle = 0
    let browTalk = 0
    let nextAutoAt = 6
    let autoExprId: string | null = null
    let autoExprUntil = 0
    let lastHoverAt = -10
    let lastClickAt = -10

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

    const applyMoodExpression = (next: DazaiMood) => {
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
    }

    const applyMood = (next: DazaiMood) => {
      if (!motion) {
        return
      }

      applyMoodExpression(next)

      const clip = MOOD_MOTION[next]

      if (clip) {
        motion.playMotion(clip, 0)
      }

      if (next === 'happy' || next === 'laugh' || next === 'surprised') {
        sparkle = Math.max(sparkle, 0.85)
      }
    }

    const playSoftGesture = (kind: 'smile' | 'tilt' | 'perk', now: number) => {
      if (!motion) {
        return
      }

      if (kind === 'smile') {
        if (motion.playExpression('smile')) {
          autoExprId = 'smile'
          autoExprUntil = now / 1000 + 2.4
        }
      } else if (kind === 'tilt') {
        motion.playMotion('Tilt', 0)
        autoExprUntil = now / 1000 + 1.5
      } else {
        motion.playMotion('Perk', 0)
        autoExprUntil = now / 1000 + 1.3
      }
    }

    const triggerSparkle = (amount = 1) => {
      sparkleRef.current = Math.max(sparkleRef.current, amount)
      sparkle = Math.max(sparkle, amount)
    }

    const drawFrame = (now: number) => {
      if (!player || !motion || !standardParameter) {
        return
      }

      const t = now / 1000
      const dt = lastNow > 0 ? clamp((now - lastNow) / 1000, 0, 0.25) : 0.016
      lastNow = now

      if (pointer.active) {
        motion.setGazeTarget(pointer.x, pointer.y)
        hasGaze = true
      } else if (hasGaze) {
        motion.clearGazeTarget()
        hasGaze = false
      }

      // ---- life timers (skipped under reduced motion) ---------------------
      let blinkAmt = 0

      if (!reduced) {
        // breathing: calm 4.2s cycle
        const breath = 0.5 + 0.5 * Math.sin((now / 4200) * Math.PI * 2 - Math.PI / 2)

        // irregular blink (occasional double blink)
        if (pendingDoubleBlinkAt > 0 && t >= pendingDoubleBlinkAt && blinkStart < 0) {
          blinkStart = t
          pendingDoubleBlinkAt = -1
        }

        if (blinkStart < 0 && t >= nextBlinkAt) {
          blinkStart = t
          nextBlinkAt = t + rand(2.0, 6.2)

          if (Math.random() < 0.18) {
            pendingDoubleBlinkAt = t + rand(0.24, 0.34)
          }
        }

        if (blinkStart >= 0) {
          const p = (t - blinkStart) / 0.17
          blinkAmt = p < 0.45 ? smoothstep(p / 0.45) : 1 - smoothstep((p - 0.45) / 0.55)

          if (p >= 1) {
            blinkStart = -1
            blinkAmt = 0
          }
        }

        // gaze: follow pointer, otherwise wander and ease back
        if (pointer.active) {
          gazeTargetX = clamp(pointer.x, -1, 1)
          gazeTargetY = clamp(pointer.y, -1, 1)
        } else {
          if (t >= nextWanderAt) {
            if (Math.random() < 0.35) {
              gazeTargetX = 0
              gazeTargetY = 0
            } else {
              gazeTargetX = rand(-0.45, 0.45)
              gazeTargetY = rand(-0.3, 0.4)
            }
            nextWanderAt = t + rand(1.8, 5.2)
          }
        }

        const ease = 1 - Math.exp(-dt * (pointer.active ? 9 : 2.6))
        gazeX += (gazeTargetX - gazeX) * ease
        gazeY += (gazeTargetY - gazeY) * ease

        // brow lift while talking
        const speakingNow =
          speakingRef.current || (typeof window.speechSynthesis !== 'undefined' && window.speechSynthesis.speaking)
        const browTarget = speakingNow ? 0.5 + 0.35 * Math.sin(t * 3.7) : 0
        browTalk += (browTarget - browTalk) * (1 - Math.exp(-dt * 8))

        // sparkle decay
        sparkle = Math.max(0, sparkle * Math.exp(-dt * 4.2), sparkleRef.current)
        sparkleRef.current = Math.max(0, sparkleRef.current * Math.exp(-dt * 4.2))

        // occasional soft expression when idle
        if (autoExprUntil > 0 && t >= autoExprUntil) {
          autoExprUntil = 0

          if (autoExprId) {
            autoExprId = null
            applyMoodExpression(moodRef.current)
          }
        }

        if (!speakingNow && autoExprUntil === 0 && t >= nextAutoAt) {
          const roll = Math.random()
          playSoftGesture(roll < 0.4 ? 'smile' : roll < 0.72 ? 'perk' : 'tilt', now)
          nextAutoAt = t + rand(8, 16)
        }

        // expose breath for the model's translateY binding (written below)
        paramValues.set('__breathHost', breath)
      } else {
        blinkAmt = 0
        browTalk = 0
        gazeX = 0
        gazeY = 0
      }

      motion.update(now)

      const speaking =
        speakingRef.current || (typeof window.speechSynthesis !== 'undefined' && window.speechSynthesis.speaking)
      const target = speaking ? speechAmplitude(now) : 0

      mouth += (target - mouth) * (speaking ? 0.5 : 0.28)

      if (!speaking && mouth < 0.01) {
        mouth = 0
      }

      // ---- host-owned signals (written AFTER update() so they win) --------
      const baseEyeL = paramValues.get('ParamEyeLOpen') ?? 1
      const baseEyeR = paramValues.get('ParamEyeROpen') ?? 1
      const blinkKeep = 1 - blinkAmt

      player.setParameter('ParamEyeLOpen', baseEyeL * blinkKeep)
      player.setParameter('ParamEyeROpen', baseEyeR * blinkKeep)

      if (!reduced) {
        const baseGazeX = paramValues.get('ParamEyeBallX') ?? 0
        const baseGazeY = paramValues.get('ParamEyeBallY') ?? 0
        const pull = pointer.active ? 1 : 0.55
        player.setParameter('ParamEyeBallX', clamp(baseGazeX * (pointer.active ? 0 : 1) + gazeX * pull, -1, 1))
        player.setParameter('ParamEyeBallY', clamp(baseGazeY * (pointer.active ? 0 : 1) + gazeY * pull, -1, 1))

        const baseBreath = paramValues.get('ParamBreath') ?? 0
        const hostBreath = paramValues.get('__breathHost') ?? 0
        player.setParameter('ParamBreath', Math.max(baseBreath, hostBreath))

        const baseBrow = paramValues.get('ParamBrowTalk') ?? 0
        player.setParameter('ParamBrowTalk', clamp(baseBrow + browTalk, 0, 1))

        const baseSparkle = paramValues.get('ParamEyeSparkle') ?? 0
        player.setParameter('ParamEyeSparkle', clamp(baseSparkle + sparkle, 0, 1))
      }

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

      // low frame rate when idle; 30 fps while talking, hovering or gesturing
      const busy =
        speakingRef.current ||
        pointer.active ||
        autoExprUntil > now / 1000 ||
        blinkStart >= 0 ||
        sparkle > 0.05
      const frameMs = busy ? FRAME_MS_ACTIVE : FRAME_MS_IDLE

      if (now - lastDraw >= frameMs - 0.5) {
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
      // ease back toward the centre, then resume wandering
      gazeTargetX = 0
      gazeTargetY = 0
      nextWanderAt = performance.now() / 1000 + rand(1.2, 2.4)
    }

    const onCanvasEnter = () => {
      if (reduced || !motion) {
        return
      }

      const t = performance.now() / 1000

      if (t - lastHoverAt < 3) {
        return
      }

      lastHoverAt = t
      triggerSparkle(0.6)

      if (!motion.playMotion('Perk', 0)) {
        motion.playMotion('Tilt', 0)
      }
    }

    const onCanvasDown = () => {
      if (reduced || !motion) {
        return
      }

      const t = performance.now() / 1000

      if (t - lastClickAt < 1.5) {
        return
      }

      lastClickAt = t
      triggerSparkle(1)

      if (motion.playExpression('smile')) {
        autoExprId = 'smile'
        autoExprUntil = t + 1.8
      }

      if (!motion.playMotion('Bounce', 0)) {
        motion.playMotion('Perk', 0)
      }
    }

    const onSpeech = (event: Event) => {
      const detail = (event as CustomEvent<{ speaking?: boolean }>).detail

      if (detail && typeof detail.speaking === 'boolean') {
        const wasSpeaking = speakingRef.current
        speakingRef.current = detail.speaking

        if (detail.speaking && !wasSpeaking) {
          // a reply starts: quick glint so the avatar "wakes up" to speak
          triggerSparkle(0.9)
        }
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
    canvas.addEventListener('pointerenter', onCanvasEnter)
    canvas.addEventListener('pointerdown', onCanvasDown)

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
          (id, value) => {
            paramValues.set(id, value)
            instance.setParameter(id, value)
          }
        )

        motion.update(performance.now())
        applyMood(moodRef.current)
        ready = true
        triggerSparkle(0.8) // wake-up glint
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
      canvas.removeEventListener('pointerenter', onCanvasEnter)
      canvas.removeEventListener('pointerdown', onCanvasDown)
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
