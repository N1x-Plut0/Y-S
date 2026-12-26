import * as THREE from 'three'
import { SunLight } from 'three/examples/jsm/lights/SunLight.js'
import { Sky as Dome } from 'three/examples/jsm/objects/Sky.js'
import { light } from './light'
import type { Quality } from './materials'

const LAT = 46.96 * Math.PI / 180

/** Направление на солнце в Южно-Сахалинске: день года и местное время (UTC+11). */
export function sunAt(day: number, hour: number) {
  const decl = 23.44 * Math.PI / 180 * Math.sin(2 * Math.PI * (day - 81) / 365)
  const h = (hour - 1.49 - 12) * Math.PI / 12 // истинный полдень около 13:29
  const up = Math.sin(LAT) * Math.sin(decl) + Math.cos(LAT) * Math.cos(decl) * Math.cos(h)
  const east = -Math.cos(decl) * Math.sin(h)
  const north = Math.cos(LAT) * Math.sin(decl) - Math.sin(LAT) * Math.cos(decl) * Math.cos(h)
  return new THREE.Vector3(east, up, -north).normalize()
}

export class Sky {
  readonly sun = new SunLight(0xffffff, 1)
  private dome = new Dome()
  private env: THREE.Scene
  private ground: THREE.MeshBasicMaterial
  private blocks: THREE.InstancedMesh
  private pmrem: THREE.PMREMGenerator
  private map: THREE.WebGLRenderTarget | null = null

  constructor(private scene: THREE.Scene, private renderer: THREE.WebGLRenderer, quality: Quality) {
    this.dome.scale.setScalar(13000)
    this.dome.renderOrder = 10
    this.dome.frustumCulled = false
    // небо из three ярче настоящего: сжимаем до ~1/5 солнечной освещённости, диск солнца не трогаем
    const dm = this.dome.material
    dm.fragmentShader = dm.fragmentShader.replace('#include <tonemapping_fragment>', `
      float skyL = dot(gl_FragColor.rgb, vec3(.2126, .7152, .0722));
      vec3 skyC = mix(vec3(skyL), gl_FragColor.rgb, .82);
      gl_FragColor.rgb = skyC * 1.9 / (skyL + 2.3) + max(gl_FragColor.rgb - 30., 0.) * .15;
      #include <tonemapping_fragment>`)
    const u = dm.uniforms
    u.rayleigh.value = 1.15
    u.mieCoefficient.value = .0045
    u.mieDirectionalG.value = .8
    u.cloudCoverage.value = .42
    u.cloudDensity.value = .45
    scene.add(this.dome)

    // отражения: небо, земля и силуэты домов вокруг
    this.env = new THREE.Scene()
    this.ground = new THREE.MeshBasicMaterial({ color: 0x777777 })
    const disc = new THREE.Mesh(new THREE.CircleGeometry(900, 40).rotateX(-Math.PI / 2), this.ground)
    disc.position.y = -1.7
    this.blocks = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial(), 46)
    let s = 5
    const r = () => (s = (s * 16807) % 2147483647) / 2147483647
    const m = new THREE.Matrix4(), q = new THREE.Quaternion()
    for (let i = 0; i < 46; i++) {
      const a = i / 46 * Math.PI * 2, d = 55 + r() * 60, h = 6 + r() * r() * 20
      m.compose(new THREE.Vector3(Math.cos(a) * d, h / 2 - 1.7, Math.sin(a) * d), q.setFromAxisAngle(Y, -a), new THREE.Vector3(10, h, 7 + r() * 12))
      this.blocks.setMatrixAt(i, m)
    }
    this.env.add(disc, this.blocks)
    this.pmrem = new THREE.PMREMGenerator(renderer)

    this.sun.castShadow = true
    const size = { low: 1024, mid: 2048, high: 3072 }[quality]
    this.sun.shadow.mapSize.set(size, size)
    this.sun.shadow.camera.far = { low: 70, mid: 150, high: 230 }[quality]
    this.sun.shadow.bias = -.0003
    this.sun.shadow.normalBias = .04
    this.sun.shadow.radius = quality === 'low' ? 1 : 1.6
    scene.add(this.sun)
    this.set(sunAt(166, 17.6))
  }

  /** Перестраивает небо, цвет солнца, дымку и отражения под положение солнца. */
  set(dir: THREE.Vector3) {
    this.sun.position.copy(dir)
    this.sun.updateMatrixWorld()
    light.uSun.value.copy(dir)
    // поглощение в атмосфере: низкое солнце теплее и слабее
    const mass = 1 / Math.max(dir.y + .15 * Math.pow(3.885 + Math.max(0, Math.asin(dir.y)) * 57.3, -1.253), .03)
    const t = (k: number) => Math.exp(-k * mass)
    const col = new THREE.Color(t(.10), t(.17), t(.31))
    const top = Math.max(col.r, .001)
    this.sun.color.setRGB(1, col.g / top, col.b / top)
    this.sun.intensity = 7.2 * col.r * THREE.MathUtils.smoothstep(dir.y, -.02, .08)
    light.uSunCol.value.copy(this.sun.color).multiplyScalar(this.sun.intensity)
    const u = this.dome.material.uniforms
    u.sunPosition.value.copy(dir)

    const side = new THREE.Vector3(-dir.z, 0, dir.x).normalize()
    const flat = new THREE.Vector3(dir.x, 0, dir.z).normalize()
    u.showSunDisc.value = 0
    light.uHaze.value.copy(this.probe(side)).lerp(this.probe(flat.clone().negate()), .5)
    light.uGlow.value.copy(this.probe(flat))
    const sky = this.probe(new THREE.Vector3(side.x * .5, .8, side.z * .5))
    // освещённая земля и стены для отражений
    const lit = new THREE.Color().copy(light.uSunCol.value).multiplyScalar(dir.y / Math.PI).add(sky)
    this.ground.color.copy(lit).multiply(new THREE.Color(.17, .165, .13))
    const wall = new THREE.Color(), c = new THREE.Vector3(), m = new THREE.Matrix4()
    for (let i = 0; i < this.blocks.count; i++) {
      this.blocks.getMatrixAt(i, m)
      const face = Math.max(0, -c.setFromMatrixPosition(m).setY(0).normalize().dot(dir))
      wall.copy(light.uSunCol.value).multiplyScalar(face / Math.PI).add(sky.clone().multiplyScalar(.55))
      this.blocks.setColorAt(i, wall.multiply(new THREE.Color(.42, .38 + .05 * (i % 3), .32 + .05 * (i % 4))))
    }
    this.blocks.instanceColor!.needsUpdate = true
    this.env.add(this.dome)
    this.map?.dispose()
    this.map = this.pmrem.fromScene(this.env, 0, .1, 30000)
    this.scene.add(this.dome)
    this.scene.environment = this.map.texture
    u.showSunDisc.value = 1
  }

  /** Средняя яркость неба в направлении. */
  private probe(dir: THREE.Vector3) {
    const n = 8, rt = new THREE.WebGLRenderTarget(n, n, { type: THREE.HalfFloatType })
    const cam = new THREE.PerspectiveCamera(6, 1, .1, 30000)
    cam.lookAt(dir.x, dir.y + .055, dir.z)
    const tmp = new THREE.Scene()
    tmp.add(this.dome)
    const tone = this.renderer.toneMapping
    this.renderer.toneMapping = THREE.NoToneMapping
    this.renderer.setRenderTarget(rt)
    this.renderer.render(tmp, cam)
    const px = new Uint16Array(n * n * 4)
    this.renderer.readRenderTargetPixels(rt, 0, 0, n, n, px)
    this.renderer.setRenderTarget(null)
    this.renderer.toneMapping = tone
    rt.dispose()
    this.scene.add(this.dome)
    const c = [0, 0, 0]
    for (let i = 0; i < px.length; i++) if (i % 4 < 3) c[i % 4] += THREE.DataUtils.fromHalfFloat(px[i]) / (n * n)
    return new THREE.Color(...c as [number, number, number])
  }
  update(dt: number, camera: THREE.Camera) {
    this.dome.position.copy(camera.position)
    this.dome.material.uniforms.time.value += dt
  }
}
const Y = new THREE.Vector3(0, 1, 0)
