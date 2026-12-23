// Validates the bundled 0.4.0 head-only `.iki` model with the exact
// @ikijs/format version the desktop app ships, then exercises its
// expressions, motions and loops with the engine's IkiMotion (pure logic, no
// WebGL needed). Runs in CI before the expensive desktop build.
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { IkiMotion } from '@ikijs/engine'
import { loadIkiModel } from '@ikijs/format'

const here = dirname(fileURLToPath(import.meta.url))
const modelPath = resolve(here, '../src/assets/dazai/dazai.iki')
const model = loadIkiModel(readFileSync(modelPath, 'utf8'))

if (model.name !== 'dazai') {
  throw new Error(`expected the Dazai character model, got "${model.name}"`)
}

const partIds = new Set(model.parts.map(part => part.id))
const paramIds = new Set(model.parameters.map(param => param.id))
const expressionIds = (model.expressions ?? []).map(item => item.id)
const motionIds = Object.keys(model.motions ?? {})
const loopIds = Object.keys(model.loops ?? {})
const deformerIds = new Set((model.deformers ?? []).map(item => item.id))

// ---- head-only rig: required layers (0.4.0) -----------------------------
const REQUIRED_PARTS = [
  'hair_back', 'hair_front', 'face', 'neck',
  'eye_L_white', 'eye_L_iris', 'eye_L_highlight', 'eye_L_glint',
  'eye_R_white', 'eye_R_iris', 'eye_R_highlight', 'eye_R_glint',
  'lid_L', 'lid_R', 'brow_L', 'brow_R',
  'mouth_neutral', 'mouth_smile', 'mouth_frown', 'mouth_laugh',
  'mouth_open', 'mouth_open_A', 'mouth_open_I', 'mouth_open_U', 'mouth_open_E', 'mouth_open_O',
]
for (const id of REQUIRED_PARTS) {
  if (!partIds.has(id)) {
    throw new Error(`Dazai Iki model is missing layer "${id}"`)
  }
}

// Owner's direction: the character is head/face only — no body, arms, coat or hands.
for (const banned of ['body', 'arm_L', 'arm_R', 'hand_R', 'collar']) {
  if (partIds.has(banned)) {
    throw new Error(`Dazai Iki model must stay head-only, found layer "${banned}"`)
  }
}

// ---- required parameters ------------------------------------------------
const REQUIRED_PARAMS = [
  'ParamAngleX', 'ParamAngleY', 'ParamAngleZ', 'ParamBreath',
  'ParamEyeLOpen', 'ParamEyeROpen', 'ParamEyeBallX', 'ParamEyeBallY', 'ParamEyeSparkle',
  'ParamMouthOpenY', 'ParamMouthForm', 'ParamBrowLY', 'ParamBrowLAngle', 'ParamBrowRY', 'ParamBrowRAngle',
  'ParamBrowTalk', 'ParamHairSwayX', 'ParamHairSwayZ', 'ParamHairBackSway', 'ParamAmbientSway',
]
for (const id of REQUIRED_PARAMS) {
  if (!paramIds.has(id)) {
    throw new Error(`Dazai Iki model is missing parameter "${id}"`)
  }
}

// ---- required expressions / motions / loops -----------------------------
for (const id of ['smile', 'sad', 'angry', 'nervous', 'surprised', 'laugh', 'think']) {
  if (!expressionIds.includes(id)) {
    throw new Error(`Dazai Iki model is missing expression "${id}"`)
  }
}
for (const id of ['Nod', 'Shake', 'Tilt', 'Flinch', 'Bounce', 'Droop', 'Perk']) {
  if (!motionIds.includes(id)) {
    throw new Error(`Dazai Iki model is missing motion "${id}"`)
  }
}
for (const id of ['Idle', 'Thinking', 'Listening', 'Talking']) {
  if (!loopIds.includes(id)) {
    throw new Error(`Dazai Iki model is missing loop "${id}"`)
  }
}

// ---- rig sanity ---------------------------------------------------------
if (!deformerIds.has('headDeformer')) {
  throw new Error('Dazai Iki model is missing the headDeformer')
}
if ((model.physics ?? []).length < 3) {
  throw new Error('Dazai Iki model is missing hair physics rigs')
}
for (const part of model.parts) {
  if (!part.texture || !part.texture.uv) {
    throw new Error(`part "${part.id}" has no atlas texture`)
  }
  if (!(part.width > 0) || !(part.height > 0)) {
    throw new Error(`part "${part.id}" has non-positive size`)
  }
  if (part.deformer && !deformerIds.has(part.deformer)) {
    throw new Error(`part "${part.id}" references unknown deformer "${part.deformer}"`)
  }
}
const atlas = model.textures?.[0]?.source ?? ''
if (!atlas.startsWith('data:image/png;base64,')) {
  throw new Error('model atlas is not an embedded PNG data URI')
}

// ---- drive the runtime headlessly: IkiMotion needs only the model -------
const values = new Map(model.parameters.map(param => [param.id, param.default]))
const motion = new IkiMotion(
  model,
  id => values.get(id) ?? 0,
  (id, value) => {
    values.set(id, value)
  }
)

let now = 1000
motion.update(now)
if (!motion.playExpression('laugh')) {
  throw new Error('IkiMotion refused the "laugh" expression')
}
for (let i = 0; i < 12; i++) {
  now += 33
  motion.update(now)
}
if (!((values.get('ParamMouthLaugh') ?? 0) > 0.5)) {
  throw new Error('laugh expression did not drive ParamMouthLaugh')
}
if (!motion.playExpression('think')) {
  throw new Error('IkiMotion refused the "think" expression')
}
now += 33
motion.update(now)
for (const clip of ['Perk', 'Bounce', 'Tilt', 'Nod']) {
  if (!motion.playMotion(clip, 0)) {
    throw new Error(`IkiMotion refused the "${clip}" motion`)
  }
}
for (const loop of ['Talking', 'Listening', 'Thinking', 'Idle']) {
  if (!motion.setLoop(loop)) {
    throw new Error(`IkiMotion refused the "${loop}" loop`)
  }
  for (let i = 0; i < 8; i++) {
    now += 33
    motion.update(now)
  }
}
motion.stopExpression()
motion.update(now + 33)

console.log(
  `Dazai Iki model "${model.name}": ${model.parts.length} layers (head-only), ${model.parameters.length} parameters, ` +
    `${model.deformers?.length ?? 0} deformers, ${model.physics?.length ?? 0} physics rigs, ` +
    `expressions [${expressionIds.join(', ')}], motions [${motionIds.join(', ')}], loops [${loopIds.join(', ')}]`
)
