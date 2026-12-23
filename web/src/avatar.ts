import * as THREE from 'three'

/** Походка, бег, прыжок и дыхание: повороты костей считаются на ходу и плавно смешиваются. */
export class Avatar {
  readonly root = new THREE.Group()
  private bones = new Map<string, { b: THREE.Object3D; q: THREE.Quaternion; w: THREE.Quaternion; y: number }>()
  private phase = 0
  private walk = 0
  private run = 0
  private air = 0
  private t = 0
  constructor(model: THREE.Object3D) {
    model.rotation.y = Math.PI // модель смотрит в +Z, вперёд у нас -Z
    this.root.add(model)
    model.updateMatrixWorld(true)
    const inv = model.getWorldQuaternion(new THREE.Quaternion()).invert()
    model.traverse(o => {
      if ((o as THREE.Bone).isBone) this.bones.set(o.name, {
        b: o, q: o.quaternion.clone(), w: inv.clone().multiply(o.getWorldQuaternion(new THREE.Quaternion())), y: o.position.y,
      })
    })
  }
  private set(name: string, x: number, y = 0, z = 0) {
    const o = this.bones.get(name)
    if (!o) return
    R.setFromEuler(E.set(x, y, z, 'YXZ'))
    // поворот задан в осях модели, переводим в оси кости
    o.b.quaternion.copy(o.q).multiply(Q.copy(o.w).invert()).multiply(R).multiply(o.w)
  }
  update(dt: number, speed: number, grounded: boolean) {
    const k = 1 - Math.exp(-dt * 9)
    this.t += dt
    this.walk += (THREE.MathUtils.clamp(speed / 1.6, 0, 1) - this.walk) * k
    this.run += (THREE.MathUtils.clamp((speed - 2.2) / 2.6, 0, 1) - this.run) * k
    this.air += (+!grounded - this.air) * (1 - Math.exp(-dt * 12))
    const stride = 1.45 + 1.25 * this.run
    this.phase += dt * speed / stride * Math.PI * 2
    const w = this.walk * (1 - this.air), r = this.run, a = this.air, p = this.phase
    const breath = Math.sin(this.t * 1.7) * .012
    for (const [s, o] of [['L', 0], ['R', Math.PI]] as const) {
      const f = Math.sin(p + o), lift = Math.max(0, Math.cos(p + o))
      const sg = s === 'L' ? 1 : -1
      // положительный поворот вокруг X уводит ногу назад (модель смотрит в +Z)
      this.set('leg' + s, -f * w * (.46 + .38 * r) - r * w * .14 - a * (s === 'L' ? .75 : .1), 0, 0)
      this.set('shin' + s, w * (.10 + lift * (.72 + .85 * r) + r * .2) + a * (s === 'L' ? 1.1 : .5))
      this.set('foot' + s, w * (f * .22 - lift * .15) + a * .35)
      this.set('arm' + s, f * w * (.38 + .5 * r) + breath - a * .5, 0, sg * (.05 + a * .22 + .05 * r))
      this.set('fore' + s, -(.16 + w * (.12 + r * 1.25) + Math.max(0, -f) * w * .22 + a * .5))
    }
    this.set('hips', r * w * .07, Math.sin(p) * w * .09, 0)
    this.set('spine', w * .03 + r * w * .07, -Math.sin(p) * w * .09, 0)
    this.set('chest', breath + r * w * .05, -Math.sin(p) * w * .08)
    this.set('head', -r * w * .14 - breath, Math.sin(p) * w * .05)
    const h = this.bones.get('hips')
    if (h) h.b.position.y = h.y - w * (.018 + .02 * r) + Math.abs(Math.cos(p)) * w * (.026 + .035 * r) - .03
  }
}
const R = new THREE.Quaternion(), Q = new THREE.Quaternion(), E = new THREE.Euler()
