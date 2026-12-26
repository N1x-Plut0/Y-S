import * as THREE from 'three'
import { patch } from './light'

export type Quality = 'low' | 'mid' | 'high'
const FACADE = new Set(['panel', 'brick', 'plaster', 'office', 'siding', 'metal', 'shop', 'blank'])
const GROUND = new Set(['asphalt', 'paving', 'plaza', 'grass', 'yard', 'gravel', 'sleepers', 'bitumen', 'roofmetal', 'concrete', 'bark', 'birch'])

/** Общие параметры окружения: сюда на этапе 3 добавятся сезон и погода. */
export const uniforms = { uTime: { value: 0 }, uNight: { value: 0 } }

export class Materials {
  private cache = new Map<string, THREE.Material>()
  private loader: THREE.TextureLoader
  constructor(private base: string, manager: THREE.LoadingManager, private aniso: number, private quality: Quality) {
    this.loader = new THREE.TextureLoader(manager)
  }
  private files = new Map<string, THREE.Texture>()
  private tex(file: string, color = false) {
    const old = this.files.get(file)
    if (old) return old
    const t = this.loader.load(`${this.base}tex/${file}.webp`)
    t.wrapS = t.wrapT = THREE.RepeatWrapping
    t.flipY = false
    t.anisotropy = this.aniso
    if (color) t.colorSpace = THREE.SRGBColorSpace
    this.files.set(file, t)
    return t
  }
  get(name: string): THREE.Material {
    let m = this.cache.get(name)
    if (!m) { m = this.make(name); m.name = name; this.cache.set(name, m) }
    return m
  }
  private make(name: string): THREE.Material {
    if (FACADE.has(name)) return this.facade(name)
    if (name.startsWith('leaf')) return this.leaf(name)
    const S = (p: THREE.MeshStandardMaterialParameters) => patch(new THREE.MeshStandardMaterial({ vertexColors: true, ...p }), 'std')
    switch (name) {
      case 'paint': return S({ roughness: .7, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })
      case 'steel': return S({ roughness: .45, metalness: .35 })
      case 'glass': return S({ color: 0x5b666c, roughness: .06, metalness: .8, side: THREE.DoubleSide })
      case 'water': return S({ color: 0x2f5560, roughness: .05, metalness: .3, vertexColors: false })
      case 'lamp': return S({ color: 0xf4f0e0, emissive: 0xfff0cc, emissiveIntensity: .1, vertexColors: false })
      case 'signal': return S({ roughness: .4 })
      case 'far': return S({ roughness: 1 })
      case 'walk': { const m = this.ground('asphalt'); m.color.setScalar(1.55); return m }
      case 'fence': return this.fence()
      case 'court': { const m = this.ground('asphalt'); m.color.set(0xb86a4a); return m }
      case 'bronze': return S({ color: 0x4a4238, roughness: .42, metalness: .75, vertexColors: false })
      case 'skin': return S({ roughness: .6 })
      case 'hair': return S({ roughness: .55 })
      case 'eye': return S({ roughness: .2 })
      case 'cloth': return S({ roughness: .92 })
    }
    if (GROUND.has(name)) return this.ground(name)
    return S({ roughness: .75 })
  }
  private ground(name: string) {
    const tinted = ['roofmetal', 'concrete', 'bark', 'plaza', 'bitumen'].includes(name)
    const m = new THREE.MeshStandardMaterial({
      map: this.tex(name + '_c', true), roughness: name === 'roofmetal' ? .5 : .93, vertexColors: tinted,
      normalMap: this.quality === 'low' ? null : this.tex(name + '_n'),
    })
    // крупные пятна поверх плитки: повтор текстуры не бросается в глаза
    const wide = ['grass', 'yard', 'asphalt', 'paving', 'plaza', 'gravel'].includes(name)
    return patch(m, 'ground-' + (wide ? name : 'plain'), s => {
        if (!wide) return
        s.fragmentShader = s.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
          vec2 turn = mat2(.8, .6, -.6, .8) * vMapUv;
          float sw = smoothstep(.35, .65, .5 + .5 * sin(vMapUv.x * .83 + 1.7 * sin(vMapUv.y * .61)) * cos(vMapUv.y * .71 + 1.3 * sin(vMapUv.x * .47)));
          ${['grass', 'yard'].includes(name) ? 'diffuseColor.rgb = mix(diffuseColor.rgb, texture2D(map, turn * .73 + .37).rgb, sw);' : ''}
          vec3 mac = texture2D(map, turn * .137).rgb;
          vec3 avg = textureLod(map, vMapUv, 12.).rgb;
          diffuseColor.rgb *= mix(vec3(1.), clamp(mac / max(avg, vec3(.01)), .5, 1.7), .55);
          ${name === 'asphalt' ? `// ямочный ремонт: прямоугольные заплатки свежего асфальта
          vec2 cel = turn * vec2(.62, .9), id = floor(cel), f = fract(cel);
          vec3 h = fract(sin(vec3(dot(id, vec2(127.1, 311.7)), dot(id, vec2(269.5, 183.3)), dot(id, vec2(419.2, 371.9)))) * 4375.5);
          vec2 hs = .12 + .3 * h.yz, dd = abs(f - .5) - hs;
          float edge = max(dd.x, dd.y);
          if (h.x > .86) diffuseColor.rgb *= mix(1., edge > -.012 ? .5 : .74, step(edge, 0.));` : ''}`)
    })
  }
  private facade(name: string) {
    const map = this.tex(name + '_c', true)
    const rx = name === 'blank' ? 1 : .25, ry = name === 'blank' || name === 'shop' ? 1 : .25
    const fit = (t: THREE.Texture) => { t.repeat.set(rx, ry); t.offset.y = 1 - ry; return t }
    fit(map)
    const m = new THREE.MeshStandardMaterial({
      map, vertexColors: true, roughness: 1, metalness: 1, side: name === 'blank' ? THREE.DoubleSide : THREE.FrontSide,
      normalMap: this.quality === 'low' ? null : fit(this.tex(name + '_n')),
    })
    const mask = this.tex(name + '_m')
    return patch(m, name === 'shop' ? 'shop' : 'facade', s => {
      s.uniforms.uMask = { value: mask }
      s.uniforms.uNight = uniforms.uNight
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
          #ifndef USE_UV1
          attribute vec2 uv1;
          #endif
          varying vec2 vCell; varying float vSeed;`)
        .replace('#include <uv_vertex>', '#include <uv_vertex>\nvCell = vec2(uv.x, 1. - uv.y); vSeed = uv1.x;')
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
          uniform sampler2D uMask; uniform float uNight; varying vec2 vCell; varying float vSeed;
          float h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }`)
        .replace('#include <color_fragment>', `
          vec4 fm = texture2D(uMask, vMapUv);
          float rnd = h21(floor(vCell + .001) + floor(vSeed + .5) * vec2(.137, .271));
          ${name === 'shop' ? `// вывеска есть не над каждой витриной
          if (fract(vCell.y) > .765 && rnd > .3) { diffuseColor.rgb = vec3(.62); fm = vec4(0., .8, 1., 1.); }` : ''}
          diffuseColor.rgb *= mix(vec3(1.), vColor.rgb, fm.b);
          diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * (.5 + 1.3 * rnd) + vec3(.13, .14, .145), fm.r);`)
        .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
          // стёкла стоят чуть вразнобой, поэтому отражения ломаются от окна к окну
          normal = normalize(normal + fm.r * .05 * (vec3(rnd, fract(rnd * 7.3), fract(rnd * 13.7)) - .5));`)
        .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = mix(fm.g, .07, fm.r);')
        .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = fm.r * .85;')
        .replace('#include <emissivemap_fragment>', `
          totalEmissiveRadiance += uNight * fm.r * step(.45, rnd) * mix(vec3(1., .62, .28), vec3(.85, .9, 1.), step(.86, rnd)) * (.5 + rnd);`)
    })
  }
  private leaf(name: string) {
    const map = this.tex(name, true)
    const m = new THREE.MeshStandardMaterial({ map, alphaTest: .42, side: THREE.DoubleSide, roughness: .85 })
    return patch(m, 'leaf', s => {
      s.uniforms.uTime = uniforms.uTime
      s.vertexShader = 'uniform float uTime;\n' + s.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
          #ifdef USE_INSTANCING
          float ph = instanceMatrix[3].x * .7 + instanceMatrix[3].z * .5;
          #else
          float ph = 0.;
          #endif
          float bend = .006 * position.y;
          transformed.x += bend * sin(uTime * 1.3 + ph) + .03 * sin(uTime * 3.1 + position.x * 2. + ph);
          transformed.z += bend * cos(uTime * 1.1 + ph) + .03 * cos(uTime * 2.7 + position.z * 2.);`)
      // нормали кроны не переворачиваем на изнанке карточек
      s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_begin>',
        THREE.ShaderChunk.normal_fragment_begin.replace('gl_FrontFacing ? 1.0 : - 1.0', '1.0'))
        // мип-уровни не должны проедать крону вдали
        .replace('#include <alphatest_fragment>', `
          vec2 px = vMapUv * 512.;
          float lod = max(0., .5 * log2(max(dot(dFdx(px), dFdx(px)), dot(dFdy(px), dFdy(px)))));
          diffuseColor.a *= 1. + lod * .28;
          #include <alphatest_fragment>`)
    }, true)
  }
  private fence() {
    const m = new THREE.MeshStandardMaterial({ map: this.tex('fence', true), alphaTest: .5, side: THREE.DoubleSide, roughness: .6, metalness: .2 })
    return patch(m, 'fence')
  }
}
