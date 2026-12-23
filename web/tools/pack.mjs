// Проверка и сжатие GLB: квантование координат, нормалей и цвета. UV остаются float,
// в них номера окон и метры.  node tools/pack.mjs
import { readdirSync, statSync, readFileSync } from 'node:fs'
import { NodeIO } from '@gltf-transform/core'
import { KHRONOS_EXTENSIONS } from '@gltf-transform/extensions'
import { quantize, dedup, prune } from '@gltf-transform/functions'
import validator from 'gltf-validator'
const src = new URL('../../data/glb/', import.meta.url).pathname
const dir = new URL('../public/city/', import.meta.url).pathname
const io = new NodeIO().registerExtensions(KHRONOS_EXTENSIONS)
let bad = 0
for (const f of readdirSync(src).filter(f => f.endsWith('.glb'))) {
  const before = statSync(src + f).size
  const doc = await io.read(src + f)
  const names = doc.getRoot().listMaterials().length
  for (const mesh of doc.getRoot().listMeshes())
    for (const p of mesh.listPrimitives())
      if (p.getMaterial()?.getName() === 'col')
        for (const s of p.listSemantics()) if (s !== 'POSITION') p.setAttribute(s, null)
  await doc.transform(dedup({ propertyTypes: ['Accessor'] }), prune({ propertyTypes: ['Accessor'], keepAttributes: true }),
    quantize({ pattern: /^(POSITION|NORMAL|COLOR_0)$/, quantizePosition: 16, quantizeNormal: 8, quantizeColor: 8 }))
  if (doc.getRoot().listMaterials().length !== names) throw new Error(f + ': потеряны материалы')
  await io.write(dir + f, doc)
  const rep = await validator.validateBytes(new Uint8Array(readFileSync(dir + f)))
  bad += rep.issues.numErrors
  console.log(f, (before / 1e6).toFixed(1), '->', (statSync(dir + f).size / 1e6).toFixed(1), 'МБ, ошибок', rep.issues.numErrors,
    rep.issues.messages.filter(m => m.severity === 0).slice(0, 2).map(m => m.message).join('; '))
}
process.exit(bad ? 1 : 0)
