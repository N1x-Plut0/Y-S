import * as THREE from 'three'
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'
import { FullScreenQuad } from 'three/examples/jsm/postprocessing/Pass.js'
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js'
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js'
import type { Quality } from './materials'

const VERT = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }'

/** Кадр: сцена в HDR, контактные тени по глубине (высокое качество), свечение, тональная кривая. */
export class Post {
  private rt: THREE.WebGLRenderTarget
  private ao: THREE.WebGLRenderTarget | null = null
  private quad: FullScreenQuad | null = null
  private mat: THREE.ShaderMaterial | null = null
  private mix: ShaderPass
  private composer: EffectComposer
  constructor(private renderer: THREE.WebGLRenderer, private scene: THREE.Scene, private camera: THREE.PerspectiveCamera, quality: Quality) {
    const high = quality === 'high'
    this.rt = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4, depthTexture: high ? new THREE.DepthTexture(4, 4, THREE.UnsignedIntType) : null })
    if (high) {
      this.ao = new THREE.WebGLRenderTarget(4, 4, { depthBuffer: false })
      this.mat = new THREE.ShaderMaterial({
        vertexShader: VERT, depthTest: false, depthWrite: false,
        uniforms: { tDepth: { value: this.rt.depthTexture }, inv: { value: new THREE.Matrix4() }, proj: { value: new THREE.Matrix4() }, size: { value: new THREE.Vector2() } },
        fragmentShader: /* glsl */`
          varying vec2 vUv; uniform sampler2D tDepth; uniform mat4 inv, proj; uniform vec2 size;
          vec3 at(vec2 u) { vec4 p = inv * vec4(vec3(u, texture2D(tDepth, u).r) * 2. - 1., 1.); return p.xyz / p.w; }
          void main() {
            vec3 p = at(vUv);
            if (-p.z > 90.) { gl_FragColor = vec4(1.); return; }
            vec2 e = 1. / size;
            vec3 r = at(vUv + vec2(e.x, 0.)) - p, l = p - at(vUv - vec2(e.x, 0.));
            vec3 t = at(vUv + vec2(0., e.y)) - p, b = p - at(vUv - vec2(0., e.y));
            vec3 n = normalize(cross(abs(r.z) < abs(l.z) ? r : l, abs(t.z) < abs(b.z) ? t : b));
            float R = .9, px = clamp(R * proj[1][1] / -p.z * .5, 3. * e.y, .16);
            float a = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) * 6.2832, o = 0.;
            for (int i = 0; i < 12; i++) {
              float k = (float(i) + .5) / 12., g = a + float(i) * 2.39996;
              vec3 v = at(vUv + vec2(cos(g) * size.y / size.x, sin(g)) * px * sqrt(k)) - p;
              float d = length(v);
              o += max(dot(n, v / max(d, .001)) - .12, 0.) * smoothstep(R * 1.6, R * .4, d);
            }
            gl_FragColor = vec4(vec3(1. - clamp(o / 12. * 1.9, 0., .8)), 1.);
          }` })
      this.quad = new FullScreenQuad(this.mat)
    }
    this.mix = new ShaderPass(new THREE.ShaderMaterial({
      vertexShader: VERT, defines: high ? { AO: 1 } : {},
      uniforms: { tScene: { value: null }, tAO: { value: null }, e: { value: new THREE.Vector2() } },
      fragmentShader: /* glsl */`
        varying vec2 vUv; uniform sampler2D tScene, tAO; uniform vec2 e;
        void main() {
          vec3 c = texture2D(tScene, vUv).rgb;
          #ifdef AO
          float o = 0.;
          for (int x = -1; x <= 2; x++) for (int y = -1; y <= 2; y++) o += texture2D(tAO, vUv + (vec2(x, y) - .5) * e).r;
          c *= mix(vec3(o / 16.), vec3(1.), .12 + .35 * clamp(dot(c, vec3(.25)), 0., 1.)); // солнечные места темнеют меньше
          #endif
          gl_FragColor = vec4(min(c, vec3(60.)), 1.);
        }` }))
    this.composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, depthBuffer: false }))
    this.composer.addPass(this.mix)
    this.composer.addPass(new UnrealBloomPass(new THREE.Vector2(4, 4), .10, .55, 1.6))
    this.composer.addPass(new OutputPass())
  }
  resize(w: number, h: number) {
    const r = this.renderer.getPixelRatio(), W = Math.max(1, Math.floor(w * r)), H = Math.max(1, Math.floor(h * r))
    this.rt.setSize(W, H)
    this.composer.setPixelRatio(r)
    this.composer.setSize(w, h)
    if (this.ao && this.mat) {
      this.ao.setSize(W >> 1, H >> 1)
      this.mat.uniforms.size.value.set(W >> 1, H >> 1)
      this.mix.uniforms.e.value.set(2 / W, 2 / H)
    }
  }
  render() {
    this.renderer.setRenderTarget(this.rt)
    this.renderer.render(this.scene, this.camera)
    const info = { ...this.renderer.info.render }
    if (this.ao && this.mat && this.quad) {
      this.mat.uniforms.inv.value.copy(this.camera.projectionMatrixInverse)
      this.mat.uniforms.proj.value.copy(this.camera.projectionMatrix)
      this.renderer.setRenderTarget(this.ao)
      this.quad.render(this.renderer)
    }
    this.renderer.setRenderTarget(null)
    this.mix.uniforms.tScene.value = this.rt.texture
    this.mix.uniforms.tAO.value = this.ao?.texture ?? null
    this.composer.render()
    return info
  }
}
