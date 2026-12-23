import * as THREE from 'three'
import type { Input } from './input'
import type { World } from './world'
import { Avatar } from './avatar'

const RADIUS = .3, HEIGHT = 1.75, WALK = 1.9, RUN = 5.6, JUMP = 4.6, GRAVITY = 13

export class Player {
  readonly pos = new THREE.Vector3()
  readonly avatar: Avatar
  yaw = Math.PI / 2
  pitch = -.06
  first = false
  grounded = false
  edge = false
  private vel = new THREE.Vector3()
  private boom = 3.4
  private eyeY = 0
  private ray = new THREE.Ray()

  constructor(private world: World, private input: Input, readonly camera: THREE.PerspectiveCamera) {
    this.avatar = new Avatar(world.person)
    this.pos.set(...world.manifest.spawn)
    this.eyeY = this.pos.y
    this.avatar.root.rotation.y = this.yaw
  }
  get speed() { return Math.hypot(this.vel.x, this.vel.z) }

  update(dt: number) {
    const i = this.input
    this.yaw -= i.look.x * .0023
    this.pitch = THREE.MathUtils.clamp(this.pitch - i.look.y * .0021, -1.35, 1.25)
    i.look.x = i.look.y = 0
    const m = i.read()
    // короткие подшаги: на скорости нельзя проскочить стену
    const n = Math.max(1, Math.ceil(dt / (1 / 90)))
    for (let k = 0; k < n; k++) this.step(dt / n, m)
    if (this.pos.y < -80) { this.pos.set(...this.world.manifest.spawn); this.vel.set(0, 0, 0) }
    this.show(dt)
  }

  private step(dt: number, m: { x: number; y: number }) {
    const s = Math.sin(this.yaw), c = Math.cos(this.yaw), top = this.input.run ? RUN : WALK
    const tx = (m.x * c - m.y * s) * top, tz = (-m.x * s - m.y * c) * top
    const k = 1 - Math.exp(-dt * (this.grounded ? 11 : 2.2))
    this.vel.x += (tx - this.vel.x) * k
    this.vel.z += (tz - this.vel.z) * k
    if (this.input.jump) { if (this.grounded) { this.vel.y = JUMP; this.grounded = false } this.input.jump = false }
    this.vel.y = this.grounded ? -2 : this.vel.y - GRAVITY * dt
    const before = V.copy(this.pos).clone()
    this.pos.addScaledVector(this.vel, dt)
    this.world.pushOut(this.pos, RADIUS)
    const lim = this.world.manifest.half - 4
    this.edge = Math.abs(this.pos.x) > lim || Math.abs(this.pos.z) > lim
    this.pos.x = THREE.MathUtils.clamp(this.pos.x, -lim, lim)
    this.pos.z = THREE.MathUtils.clamp(this.pos.z, -lim, lim)
    // капсула против треугольников города
    const a = new THREE.Vector3(this.pos.x, this.pos.y + RADIUS, this.pos.z)
    const seg = new THREE.Line3(a, new THREE.Vector3(a.x, this.pos.y + HEIGHT - RADIUS, a.z))
    const box = new THREE.Box3(), y0 = a.y
    const fit = () => box.makeEmpty().expandByPoint(seg.start).expandByPoint(seg.end).expandByScalar(RADIUS)
    fit()
    this.world.bvh.shapecast({
      intersectsBounds: b => b.intersectsBox(box),
      intersectsTriangle: t => {
        const d = t.closestPointToSegment(seg, P1, P2)
        if (d >= RADIUS) return
        const push = V.copy(P2).sub(P1)
        if (d < 1e-6) t.getNormal(push); else push.divideScalar(d)
        // пологие склоны и бордюры поднимают, стены только отталкивают
        if (push.y > .5) push.set(0, 1, 0).multiplyScalar(Math.min((RADIUS - d) / Math.max(push.y, .5), .2))
        else push.multiplyScalar(RADIUS - d)
        seg.start.add(push); seg.end.add(push)
        fit()
      },
    })
    const dy = seg.start.y - y0
    this.pos.copy(seg.start).y -= RADIUS
    if (this.vel.y <= 0 && dy > Math.abs(dt * this.vel.y * .2)) this.grounded = true
    else if (this.grounded) {
      // прилипаем к земле, спускаясь с бордюра
      const h = this.down(this.pos, .5)
      if (h !== null && this.pos.y - h < .3 && this.vel.y <= 0) this.pos.y = h
      else { this.grounded = false; this.vel.y = 0 }
    }
    // упёрлись в стену: гасим скорость, чтобы анимация не бежала на месте
    const real = Math.hypot(this.pos.x - before.x, this.pos.z - before.z) / dt
    const want = Math.hypot(this.vel.x, this.vel.z)
    if (want > .1 && real < want) { const q = Math.max(.15, real / want); this.vel.x *= q; this.vel.z *= q }
  }
  /** Высота поверхности под точкой. */
  down(p: THREE.Vector3, reach: number) {
    this.ray.origin.set(p.x, p.y + .5, p.z)
    this.ray.direction.set(0, -1, 0)
    const h = this.world.bvh.raycastFirst(this.ray, THREE.DoubleSide, 0, reach + .5)
    return h ? h.point.y : null
  }

  private show(dt: number) {
    const root = this.avatar.root
    root.position.copy(this.pos)
    if (this.speed > .25) {
      const want = Math.atan2(-this.vel.x, -this.vel.z)
      root.rotation.y += Math.atan2(Math.sin(want - root.rotation.y), Math.cos(want - root.rotation.y)) * (1 - Math.exp(-dt * 10))
    }
    this.avatar.update(dt, this.speed, this.grounded)
    root.visible = !this.first
    this.eyeY += (this.pos.y - this.eyeY) * (1 - Math.exp(-dt * 16))
    const cam = this.camera
    cam.rotation.set(this.pitch, this.yaw, 0, 'YXZ')
    const head = V.set(this.pos.x, this.eyeY + (this.first ? 1.64 : 1.58), this.pos.z)
    if (this.first) { cam.position.copy(head); return }
    // камера за плечом, не проходит сквозь стены
    const off = D.set(.38, .14, 3.5).applyEuler(cam.rotation)
    const len = off.length()
    this.ray.origin.copy(head)
    this.ray.direction.copy(off).divideScalar(len)
    const hit = this.world.bvh.raycastFirst(this.ray, THREE.DoubleSide, 0, len + .3)
    const free = hit ? Math.max(.5, hit.distance - .28) : len
    this.boom = free < this.boom ? free : this.boom + (free - this.boom) * (1 - Math.exp(-dt * 5))
    cam.position.copy(head).addScaledVector(this.ray.direction, this.boom)
    if (this.boom < .8) root.visible = false
  }
}
const V = new THREE.Vector3(), P1 = new THREE.Vector3(), P2 = new THREE.Vector3(), D = new THREE.Vector3()
