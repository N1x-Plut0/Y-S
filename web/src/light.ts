import * as THREE from 'three'

/** Параметры света, общие для всех материалов. Этап 3 будет менять их на ходу. */
export const light = {
  uSun: { value: new THREE.Vector3(0, 1, 0) },
  uSunCol: { value: new THREE.Color(1, 1, 1) },
  uHaze: { value: new THREE.Color(.6, .7, .8) },
  uGlow: { value: new THREE.Color(1, .9, .7) },
  uDensity: { value: .00017 },
  uSite: { value: null as THREE.Texture | null },
  /** половина стороны карты, нижняя отметка, размах высот, вес карты */
  uSiteBox: { value: new THREE.Vector4(500, 0, 1, 0) },
}

const COMMON = /* glsl */`
uniform vec3 uSun, uSunCol, uHaze, uGlow;
uniform float uDensity;
uniform sampler2D uSite;
uniform vec4 uSiteBox;
vec3 worldNormalOf(vec3 n) { return normalize(n * mat3(viewMatrix)); }
/** x: видимая доля неба, y: высота над землёй */
vec2 site(vec3 wp, vec3 wn) {
  vec2 q = (wp.xz + wn.xz * 1.6) / (2. * uSiteBox.x) + .5;
  vec2 e = smoothstep(vec2(0.), vec2(.01), q) * smoothstep(vec2(0.), vec2(.01), 1. - q);
  vec3 s = texture2D(uSite, q).rgb;
  float k = e.x * e.y * uSiteBox.w;
  return vec2(mix(1., s.r, k), mix(50., wp.y - uSiteBox.y - s.g * uSiteBox.z, k));
}
`
type Hook = (s: { uniforms: Record<string, THREE.IUniform>; vertexShader: string; fragmentShader: string }) => void

// AgX мягко сводит яркие места, но сам по себе вялый: добавляем контраст и насыщенность
THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace(
  'vec3 CustomToneMapping( vec3 color ) { return color; }', /* glsl */`
  vec3 CustomToneMapping( vec3 color ) {
    vec3 c = max(color * toneMappingExposure, 0.);
    float l = max(dot(c, vec3(.2126, .7152, .0722)), 1e-5);
    c = max(mix(vec3(l), c, 1.28), 0.) * pow(l / .18, .36);
    return AgXToneMapping(c / max(toneMappingExposure, 1e-4));
  }`)

/** Подключает к материалу дымку, затенение от домов и крон и отражённый свет. */
export function patch<T extends THREE.MeshStandardMaterial>(m: T, key: string, hook?: Hook, leaf = false): T {
  m.onBeforeCompile = s => {
    hook?.(s)
    Object.assign(s.uniforms, light)
    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', '#include <common>\n' + COMMON)
      .replace('#include <aomap_fragment>', /* glsl */`
        vec3 ray = normalize(-vViewPosition) * mat3(viewMatrix);
        vec3 wPos = cameraPosition + ray * length(vViewPosition);
        vec3 wNor = worldNormalOf(normal);
        vec2 st = site(wPos, wNor);
        float open = mix(st.x, 1., smoothstep(0., 16., st.y));
        float sky = open * mix(.72, 1., smoothstep(-.1, 1.1, st.y + abs(wNor.y)));
        reflectedLight.indirectDiffuse *= sky;
        reflectedLight.indirectSpecular *= mix(sky, 1., .25);
        // свет, отскочивший от освещённой земли: тёплый, сильнее внизу стен
        float up = .5 - .5 * wNor.y;
        reflectedLight.indirectDiffuse += diffuseColor.rgb * uSunCol * max(uSun.y, 0.) * vec3(.062, .054, .042)
          * up * mix(.45, 1., st.x) * mix(1., .35, smoothstep(0., 14., st.y));
        ${leaf ? /* glsl */`
        reflectedLight.indirectSpecular *= .2; reflectedLight.directSpecular *= .35;
        float against = pow(max(dot(ray, uSun), 0.), 5.);
        float back = max(-dot(wNor, uSun), 0.);
        reflectedLight.directDiffuse += diffuseColor.rgb * vec3(.95, 1.05, .5) * uSunCol * (.09 * back + .17 * against) * mix(.3, 1., st.x);` : ''}`)
      .replace('#include <fog_fragment>', /* glsl */`
        float far_ = length(vViewPosition);
        float rise = ray.y * far_ / 260.;
        float thick = uDensity * far_ * exp(-max(cameraPosition.y, 0.) / 260.) * (abs(rise) < .001 ? 1. : (1. - exp(-rise)) / rise);
        vec3 haze = mix(uHaze, uGlow, pow(max(dot(ray, uSun), 0.), 5.));
        gl_FragColor.rgb = mix(gl_FragColor.rgb, haze, clamp(1. - exp(-thick), 0., 1.));`)
      // дымка складывается в линейном свете, до тональной кривой
    const fr = s.fragmentShader, a = fr.indexOf('#include <tonemapping_fragment>'), b = fr.indexOf('float far_ =')
    if (a >= 0 && b > a) {
      const end = fr.indexOf('clamp(1. - exp(-thick), 0., 1.));') + 'clamp(1. - exp(-thick), 0., 1.));'.length
      s.fragmentShader = fr.slice(0, a) + fr.slice(b, end) + '\n' + fr.slice(a, b) + fr.slice(end)
    }
  }
  m.customProgramCacheKey = () => key + leaf
  return m
}
