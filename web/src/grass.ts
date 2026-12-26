import * as THREE from 'three'
import { patch } from './light'
import { uniforms, type Quality } from './materials'

interface Ground { sample(x: number, z: number, ch: number): number; ground(x: number, z: number): number }

/** Пучки травы вокруг игрока: сетка ячеек с постоянным случайным сдвигом, поэтому трава не «плывёт». */
export class Grass {
  private mesh: THREE.InstancedMesh
  private last = new THREE.Vector3(1e9, 0, 0)
  private radius: number
  private step: number
  constructor(scene: THREE.Scene, private site: Ground, quality: Quality) {
    this.radius = quality === 'high' ? 20 : 13
    this.step = quality === 'high' ? .23 : .26
    const pos: number[] = [], nor: number[] = [], col: number[] = []
    for (let i = 0; i < 6; i++) {
      const a = i * 2.4, r = .02 + .09 * ((i * .37) % 1), x = Math.cos(a) * r, z = Math.sin(a) * r
      const h = .09 + .09 * ((i * .61) % 1), w = .006, lx = Math.cos(a) * h * .45, lz = Math.sin(a) * h * .45
      const px = -Math.sin(a) * w, pz = Math.cos(a) * w
      pos.push(x - px, 0, z - pz, x + px, 0, z + pz, x + lx, h, z + lz)
      for (let k = 0; k < 3; k++) { nor.push(Math.cos(a) * .3, 1, Math.sin(a) * .3); const c = k === 2 ? 1.5 : .75; col.push(c, c, c * .9) }
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3))
    g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3))
    const m = new THREE.MeshStandardMaterial({ color: new THREE.Color(.075, .125, .028), vertexColors: true, side: THREE.DoubleSide, roughness: .9 })
    patch(m, 'grass-blade', s => {
      s.uniforms.uTime = uniforms.uTime
      s.vertexShader = 'uniform float uTime;\n' + s.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
        transformed.x += position.y * position.y * 1.6 * sin(uTime * 2.1 + instanceMatrix[3].x * 1.7 + instanceMatrix[3].z);`)
      s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_begin>',
        THREE.ShaderChunk.normal_fragment_begin.replace('gl_FrontFacing ? 1.0 : - 1.0', '1.0'))
    }, true)
    const n = Math.ceil(2 * this.radius / this.step) ** 2
    this.mesh = new THREE.InstancedMesh(g, m, n)
    this.mesh.frustumCulled = false
    this.mesh.receiveShadow = true
    this.mesh.count = 0
    scene.add(this.mesh)
  }
  update(p: THREE.Vector3) {
    if (p.distanceToSquared(this.last) < 4) return
    this.last.copy(p)
    const e = this.mesh.instanceMatrix.array, s = this.step, R = this.radius
    let n = 0
    for (let i = Math.floor((p.x - R) / s); i * s < p.x + R; i++) for (let j = Math.floor((p.z - R) / s); j * s < p.z + R; j++) {
      const h = Math.abs(Math.sin(i * 127.1 + j * 311.7) * 43758.5453) % 1, h2 = (h * 91.7) % 1, h3 = (h * 517.3) % 1
      const x = (i + h) * s, z = (j + h2) * s, d = Math.hypot(x - p.x, z - p.z)
      if (d > R) continue
      const k = this.site.sample(x, z, 2)
      if (k < .2 || h3 > k) continue
      const size = (.55 + .75 * h3) * (1 - THREE.MathUtils.smoothstep(d, R * .6, R)), a = h * 6.28
      if (size < .05) continue
      const o = n++ * 16, c = Math.cos(a) * size, q = Math.sin(a) * size
      e[o] = c; e[o + 1] = 0; e[o + 2] = -q; e[o + 3] = 0
      e[o + 4] = 0; e[o + 5] = size; e[o + 6] = 0; e[o + 7] = 0
      e[o + 8] = q; e[o + 9] = 0; e[o + 10] = c; e[o + 11] = 0
      e[o + 12] = x; e[o + 13] = this.site.ground(x, z) + .115; e[o + 14] = z; e[o + 15] = 1
    }
    this.mesh.count = n
    this.mesh.visible = n > 0
    this.mesh.instanceMatrix.needsUpdate = true
  }
}
