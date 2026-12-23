// Validates the bundled `.iki` model with the exact @ikijs/format version the
// desktop app ships. Runs in CI before the expensive desktop build.
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { loadIkiModel } from '@ikijs/format'

const here = dirname(fileURLToPath(import.meta.url))
const modelPath = resolve(here, '../src/assets/dazai/dazai.iki')
const model = loadIkiModel(readFileSync(modelPath, 'utf8'))
const expressions = (model.expressions ?? []).map(item => item.id)
const loops = Object.keys(model.loops ?? {})
const motions = Object.keys(model.motions ?? {})

if (!model.parameters.some(param => param.id === 'ParamMouthOpenY')) {
  throw new Error('Dazai Iki model has no ParamMouthOpenY for lip-sync')
}

console.log(
  `Dazai Iki model "${model.name}": ${model.parts.length} parts, ${model.parameters.length} parameters, ` +
    `expressions [${expressions.join(', ')}], motions [${motions.join(', ')}], loops [${loops.join(', ')}]`
)
