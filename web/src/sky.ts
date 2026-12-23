import * as THREE from 'three'
import type { Quality } from './materials'

/** Небо, солнце, тени и отражённый свет. Время суток и погода появятся на этапе 3. */
export class Sky {
  readonly sun = new THREE.DirectionalLight(0xfff1dc, 3.6)
  readonly dir = new THREE.Vector3(-.52, .62, .58).normalize()
  private dome: THREE.Mesh
  private span: number
  constructor(scene: THREE.Scene, renderer: THREE.WebGLRenderer, quality: Quality) {
    const mat = new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false, uniforms: { sun: { value: this.dir } },
      vertexShader: 'varying vec3 d; void main(){ d = position; vec4 p = projectionMatrix * vec4(mat3(modelViewMatrix) * position, 1.); gl_Position = p.xyww; }',
      fragmentShader: `varying vec3 d; uniform vec3 sun;
        float h(vec2 p){ p = fract(p * vec2(123.34, 345.45)); p += dot(p, p + 34.345); return fract(p.x * p.y); }
        float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
          return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
        float fbm(vec2 p){ float s = 0., a = .5; for (int i = 0; i < 5; i++){ s += a * n(p); p = p * 2.03 + 7.1; a *= .5; } return s; }
        void main(){
          vec3 v = normalize(d); float y = max(v.y, 0.);
          vec3 c = mix(vec3(.60,.71,.80), vec3(.14,.27,.50), pow(y, .55));
          float s = max(dot(v, sun), 0.);
          c += vec3(1.,.8,.55) * (.10 * pow(s, 6.) + .3 * pow(s, 90.)) + vec3(12.) * smoothstep(.99985, .99995, s);
          vec2 p = v.xz / (v.y + .16) * 1.5;
          float f = fbm(p), k = smoothstep(.50, .74, f) * smoothstep(.02, .22, v.y);
          float lit = clamp(.5 + 2.2 * (f - fbm(p + sun.xz * .13)), 0., 1.);
          c = mix(c, mix(vec3(.55,.60,.67), vec3(1.15,1.12,1.06), lit), k * .85);
          c = mix(c, vec3(.34,.32,.27), smoothstep(0., -.08, v.y));
          gl_FragColor = vec4(c, 1.);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    })
    this.dome = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 24), mat)
    this.dome.frustumCulled = false
    this.dome.renderOrder = 10
    const tmp = new THREE.Scene()
    tmp.add(this.dome)
    const pm = new THREE.PMREMGenerator(renderer)
    scene.environment = pm.fromScene(tmp, 0, .1, 10).texture
    pm.dispose()
    scene.environmentIntensity = 1.15
    scene.add(this.dome)
    scene.fog = new THREE.FogExp2(0xa3b6c4, .000135)
    this.span = { low: 45, mid: 70, high: 95 }[quality]
    const size = { low: 1024, mid: 2048, high: 4096 }[quality]
    this.sun.castShadow = true
    this.sun.shadow.mapSize.set(size, size)
    const c = this.sun.shadow.camera
    c.left = c.bottom = -this.span; c.right = c.top = this.span; c.near = 1; c.far = 420
    this.sun.shadow.bias = -.0004
    this.sun.shadow.normalBias = .05
    scene.add(this.sun, this.sun.target)
  }
  /** Карта теней едет за игроком шагами в тексель, поэтому тени не дрожат. */
  follow(p: THREE.Vector3, look: THREE.Vector3) {
    const t = this.sun.target.position.copy(p).addScaledVector(look, this.span * .55)
    const step = 2 * this.span / this.sun.shadow.mapSize.x
    const m = new THREE.Matrix4().lookAt(this.dir, new THREE.Vector3(), Y), inv = m.clone().invert()
    t.applyMatrix4(inv); t.x = Math.round(t.x / step) * step; t.y = Math.round(t.y / step) * step; t.applyMatrix4(m)
    this.sun.position.copy(t).addScaledVector(this.dir, 210)
  }
}
const Y = new THREE.Vector3(0, 1, 0)
