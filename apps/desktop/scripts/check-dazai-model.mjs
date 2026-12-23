// Validates the bundled `.iki` model with the exact @ikijs/format version the
// desktop app ships, then exercises its animation catalogue with the engine's
// IkiMotion (pure logic, no WebGL needed). Runs in CI before the expensive
// desktop build.
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { IkiMotion } from '@ikijs/engine'
import { loadIkiModel } from '@ikijs/format'

const here = dirname(fileURLToPath(import.meta.url))
const modelPath = resolve(here, '../src/assets/dazai/dazai.iki')
const model = loadIkiModel(readFileSync(modelPath, 'utf8'))
const expressions = (model.expressions ?? []).map(item => item.id)
const loops = Object.keys(model.loops ?? {})
const motions = Object.keys(model.motions ?? {})

if (model.name !== 'dazai') {
  throw new Error(`expected the Dazai character model, got "${model.name}"`)
}

if (!model.parameters.some(param => param.id === 'ParamMouthOpenY')) {
  throw new Error('Dazai Iki model has no ParamMouthOpenY for lip-sync')
}

// Ids the desktop companion plays (see src/dazai-companion/DazaiAvatar.tsx).
for (const id of ['smile', 'sad', 'angry', 'nervous', 'surprised', 'laugh']) {
  if (!expressions.includes(id)) {
    throw new Error(`Dazai Iki model is missing expression "${id}"`)
  }
}

for (const id of ['Droop', 'Bounce']) {
  if (!motions.includes(id)) {
    throw new Error(`Dazai Iki model is missing motion "${id}"`)
  }
}

for (const id of ['Idle', 'Thinking']) {
  if (!loops.includes(id)) {
    throw new Error(`Dazai Iki model is missing loop "${id}"`)
  }
}

const parts = new Set(model.parts.map(part => part.id))
for (const id of ['face', 'hair_front', 'eye_L', 'eye_R', 'brow_L', 'brow_R', 'mouth_neutral']) {
  if (!parts.has(id)) {
    throw new Error(`Dazai Iki model is missing part "${id}"`)
  }
}

// Drive the runtime headlessly: IkiMotion needs only the model and callbacks.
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
if (!motion.playMotion('Bounce', 0)) {
  throw new Error('IkiMotion refused the "Bounce" motion')
}
if (!motion.setLoop('Thinking')) {
  throw new Error('IkiMotion refused the "Thinking" loop')
}
if (!motion.setLoop('Idle')) {
  throw new Error('IkiMotion refused the "Idle" loop')
}
for (let i = 0; i < 40; i++) {
  now += 33
  motion.update(now)
}
motion.stopExpression()
motion.update(now + 33)

console.log(
  `Dazai Iki model "${model.name}": ${model.parts.length} parts, ${model.parameters.length} parameters, ` +
    `expressions [${expressions.join(', ')}], motions [${motions.join(', ')}], loops [${loops.join(', ')}]`
)
