import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { MeshBVH } from 'three-mesh-bvh'
import { Grass } from './grass'
import { light } from './light'
import { Materials, type Quality } from './materials'

type Placed = Record<string, number[][]>
interface Manifest { half: number; tiles: { file: string; pos: [number, number, number] }[]; spawn: [number, number, number]; site: { file: string; low: number; range: number }; heights: { cell: number; n: number; z: number[] } }
/** Радиусы препятствий, через которые нельзя пройти. */
const SOLID: Record<string, number> = { tree_a: .22, tree_b: .25, tree_c: .16, fir: .22, fir_blue: .2, lamp: .12, signal: .1, statue: 2.6, bin: .24 }

class Forest {
  private near: THREE.InstancedMesh[]
  private mid: THREE.InstancedMesh[]
  private far: THREE.InstancedMesh[]
  private last = new THREE.Vector3(1e9, 0, 0)
  constructor(scene: THREE.Scene, near: THREE.Mesh[], far: THREE.Mesh[], private m: THREE.Matrix4[], private at: THREE.Vector3[], private radius: number, private shade: number) {
    const mk = (src: THREE.Mesh, shadow: boolean) => {
      const i = new THREE.InstancedMesh(src.geometry, src.material, m.length)
      i.frustumCulled = false; i.castShadow = shadow; i.receiveShadow = true; i.count = 0
      scene.add(i); return i
    }
    this.near = near.map(x => mk(x, true)); this.mid = far.map(x => mk(x, true)); this.far = far.map(x => mk(x, false))
  }
  update(p: THREE.Vector3) {
    if (p.distanceToSquared(this.last) < 16) return
    this.last.copy(p)
    const sets = [this.near, this.mid, this.far], n = [0, 0, 0]
    this.m.forEach((m, i) => {
      const d = this.at[i].distanceToSquared(p), k = d < this.radius ** 2 ? 0 : d < this.shade ** 2 ? 1 : 2
      for (const x of sets[k]) x.setMatrixAt(n[k], m)
      n[k]++
    })
    sets.forEach((s, k) => s.forEach(x => { x.count = n[k]; x.visible = n[k] > 0; x.instanceMatrix.needsUpdate = true }))
  }
}

export class World {
  bvh!: MeshBVH
  manifest!: Manifest
  person!: THREE.Object3D
  private forests: Forest[] = []
  private grid = new Map<string, [number, number, number, number][]>()
  private streets: [string, number[][][]][] = []

  constructor(private scene: THREE.Scene, private mats: Materials, private manager: THREE.LoadingManager, private quality: Quality) {}

  async load(base: string) {
    const gltf = new GLTFLoader(this.manager)
    const json = async (f: string) => { const r = await fetch(base + f); if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json() }
    const [manifest, placed, streets] = await Promise.all([json('manifest.json'), json('props.json'), json('streets.json')])
    this.manifest = manifest
    this.streets = Object.entries(streets)
    await this.loadSite(base)
    const [tiles, around, far, models, person] = await Promise.all([
      Promise.all(this.manifest.tiles.map(t => gltf.loadAsync(base + t.file))),
      ...['around.glb', 'far.glb', 'models.glb', 'person.glb'].map(f => gltf.loadAsync(base + f)),
    ])
    const col: THREE.BufferGeometry[] = []
    tiles.forEach((g, i) => {
      g.scene.position.set(...this.manifest.tiles[i].pos)
      g.scene.updateMatrixWorld(true)
      const drop: THREE.Object3D[] = []
      g.scene.traverse(o => {
        if (!(o instanceof THREE.Mesh)) return
        if ((o.material as THREE.Material).name === 'col') { drop.push(o); col.push(plain(o)); return }
        this.dress(o, !['asphalt', 'walk', 'paint', 'grass', 'yard', 'paving', 'plaza', 'gravel', 'sleepers', 'court'].includes(o.material.name))
      })
      drop.forEach(o => o.removeFromParent())
      this.scene.add(g.scene)
    })
    for (const g of [around, far]) {
      g.scene.traverse(o => { if (o instanceof THREE.Mesh) { this.dress(o, false); o.receiveShadow = false } })
      this.scene.add(g.scene)
    }
    this.instances(models.scene, placed as Placed, col)
    person.scene.traverse(o => { if (o instanceof THREE.Mesh) { this.dress(o, true); o.frustumCulled = false } })
    this.person = person.scene
    this.bvh = new MeshBVH(mergeGeometries(col), { targetLeafSize: 8 })
  }

  private dress(o: THREE.Mesh, shadow: boolean) {
    o.material = this.mats.get((o.material as THREE.Material).name)
    o.castShadow = shadow
    o.receiveShadow = true
  }

  private instances(lib: THREE.Object3D, placed: Placed, col: THREE.BufferGeometry[]) {
    lib.updateMatrixWorld(true)
    const model = (k: string) => {
      const out: THREE.Mesh[] = []
      lib.getObjectByName(k)?.traverse(o => {
        if (!(o instanceof THREE.Mesh)) return
        const m = new THREE.Mesh(o.geometry.clone(), this.mats.get((o.material as THREE.Material).name))
        bake(m.geometry, o.matrixWorld)
        out.push(m)
      })
      if (!out.length) throw new Error('нет модели ' + k)
      return out
    }
    const R: Record<Quality, number> = { low: 22, mid: 48, high: 85 }
    for (const [k, list] of Object.entries(placed)) {
      if (!list.length) continue
      const at = list.map(([x, y, z]) => new THREE.Vector3(x, z, -y))
      const m = list.map((v, i) => new THREE.Matrix4().compose(at[i], new THREE.Quaternion().setFromAxisAngle(Y, v[3]), new THREE.Vector3().setScalar(v[4])))
      const rad = SOLID[k]
      if (rad) list.forEach((v, i) => this.solid(at[i].x, at[i].z, rad * v[4], at[i].y))
      if (k.startsWith('tree') || k.startsWith('fir')) {
        this.forests.push(new Forest(this.scene, model(k), model(k + '_low'), m, at, R[this.quality], { low: 80, mid: 165, high: 245 }[this.quality]))
        continue
      }
      for (const part of model(k)) {
        const inst = new THREE.InstancedMesh(part.geometry, part.material, list.length)
        m.forEach((x, i) => inst.setMatrixAt(i, x))
        inst.castShadow = inst.receiveShadow = true
        inst.computeBoundingSphere()
        this.scene.add(inst)
        if (k === 'bench' || k === 'stop') m.forEach(x => col.push(plain(part).applyMatrix4(x)))
      }
    }
  }
  private solid(x: number, z: number, r: number, y: number) {
    const key = `${Math.floor(x / 8)},${Math.floor(z / 8)}`
    if (!this.grid.has(key)) this.grid.set(key, [])
    this.grid.get(key)!.push([x, z, r, y])
  }
  /** Выталкивает точку из стволов и столбов. */
  pushOut(p: THREE.Vector3, radius: number) {
    const cx = Math.floor(p.x / 8), cz = Math.floor(p.z / 8)
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++)
      for (const [x, z, r, y] of this.grid.get(`${cx + i},${cz + j}`) ?? []) {
        const dx = p.x - x, dz = p.z - z, d = Math.hypot(dx, dz), min = r + radius
        if (d < min && p.y < y + 7) { const k = min / Math.max(d, .001); p.x = x + dx * k; p.z = z + dz * k }
      }
  }
  update(p: THREE.Vector3) { for (const f of this.forests) f.update(p); this.grass?.update(p) }

  private grass: Grass | null = null
  private px: Uint8ClampedArray | null = null
  private size = 0
  /** Карта участка: R видимость неба, G высота земли, B трава. */
  private async loadSite(base: string) {
    const { site, half } = this.manifest
    const tex = await new THREE.TextureLoader(this.manager).loadAsync(base + site.file)
    tex.flipY = false
    tex.generateMipmaps = false
    tex.minFilter = THREE.LinearFilter
    light.uSite.value = tex
    light.uSiteBox.value.set(half, site.low, site.range, 1)
    const img = tex.image as HTMLImageElement, c = document.createElement('canvas')
    c.width = c.height = this.size = img.width
    const g = c.getContext('2d', { willReadFrequently: true })!
    g.drawImage(img, 0, 0)
    this.px = g.getImageData(0, 0, img.width, img.width).data
    if (this.quality !== 'low') this.grass = new Grass(this.scene, this, this.quality)
  }
  sample(x: number, z: number, ch: number) {
    const k = this.size / (2 * this.manifest.half), h = this.manifest.half
    const i = Math.floor((x + h) * k), j = Math.floor((z + h) * k)
    return i < 0 || j < 0 || i >= this.size || j >= this.size ? 0 : this.px![(j * this.size + i) * 4 + ch] / 255
  }
  openness(p: THREE.Vector3) { return this.sample(p.x, p.z, 0) }
  /** Точная высота рельефа по той же сетке треугольников, что и в Blender. */
  ground(x: number, z: number) {
    const { cell, n, z: H } = this.manifest.heights, h = this.manifest.half
    const fx = (x + h) / cell, fy = (h - z) / cell
    const i = THREE.MathUtils.clamp(Math.floor(fx), 0, n - 2), j = THREE.MathUtils.clamp(Math.floor(fy), 0, n - 2)
    const u = fx - i, v = fy - j, a = H[j * n + i], b = H[j * n + i + 1], c = H[(j + 1) * n + i], d = H[(j + 1) * n + i + 1]
    return u >= v ? a + u * (b - a) + v * (d - b) : a + v * (c - a) + u * (d - c)
  }

  street(p: THREE.Vector3) {
    let best = 45, name = ''
    for (const [n, lines] of this.streets) for (const l of lines) for (let i = 1; i < l.length; i++) {
      const [ax, ay] = l[i - 1], [bx, by] = l[i], dx = bx - ax, dy = by - ay
      const t = THREE.MathUtils.clamp(((p.x - ax) * dx + (-p.z - ay) * dy) / (dx * dx + dy * dy || 1), 0, 1)
      const d = Math.hypot(p.x - ax - t * dx, -p.z - ay - t * dy)
      if (d < best) { best = d; name = n }
    }
    return Math.hypot(p.x, p.z) < 62 ? 'Площадь Ленина' : name
  }
}

const Y = new THREE.Vector3(0, 1, 0)

/** Переводит квантованные атрибуты во float и применяет матрицу узла. */
function bake(g: THREE.BufferGeometry, m: THREE.Matrix4) {
  for (const n of ['position', 'normal']) {
    const a = g.getAttribute(n)
    if (!a) continue
    const f = new Float32Array(a.count * 3)
    for (let i = 0; i < a.count; i++) { f[i * 3] = a.getX(i); f[i * 3 + 1] = a.getY(i); f[i * 3 + 2] = a.getZ(i) }
    g.setAttribute(n, new THREE.BufferAttribute(f, 3))
  }
  g.applyMatrix4(m)
}
/** Только треугольники в мировых координатах: для столкновений. */
function plain(o: THREE.Mesh) {
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', o.geometry.getAttribute('position'))
  if (o.geometry.index) g.setIndex(o.geometry.index.clone())
  bake(g, o.matrixWorld)
  if (g.index && !(g.index.array instanceof Uint32Array)) g.setIndex(new THREE.BufferAttribute(new Uint32Array(g.index.array), 1))
  return g
}
