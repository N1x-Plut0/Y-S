import * as THREE from 'three'
import { Input, press } from './input'
import { Materials, uniforms, type Quality } from './materials'
import { Player } from './player'
import { light } from './light'
import { Post } from './post'
import { Sky } from './sky'
import { World } from './world'

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T
const store = {
  get: (k: string) => { try { return localStorage.getItem(k) } catch { return null } },
  set: (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* хранилище закрыто */ } },
}
const BASE = './city/'
const EXPOSURE = .9
const coarse = matchMedia('(pointer: coarse)').matches
const saved = store.get('quality')
const quality: Quality = saved === 'low' || saved === 'mid' || saved === 'high' ? saved : coarse ? 'low' : 'mid'

function fail(text: string) { $('state').textContent = text; $('bar').hidden = true }

async function start() {
  const canvas = $<HTMLCanvasElement>('view')
  let renderer: THREE.WebGLRenderer
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: quality === 'low', powerPreference: 'high-performance' }) }
  catch { fail('Браузер не дал доступ к трёхмерной графике (WebGL 2). Попробуйте другой браузер или включите аппаратное ускорение.'); return }
  renderer.toneMapping = THREE.CustomToneMapping
  renderer.toneMappingExposure = 1
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFShadowMap
  const ratio = Math.min(devicePixelRatio, { low: 1, mid: 1.5, high: 2 }[quality])
  renderer.setPixelRatio(ratio)
  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(68, 1, .1, 14000)
  const post = quality === 'low' ? null : new Post(renderer, scene, camera, quality)
  const draw = () => { if (post) return post.render(); renderer.render(scene, camera); return { ...renderer.info.render } }
  const resize = () => {
    renderer.setSize(innerWidth, innerHeight, false)
    camera.aspect = innerWidth / innerHeight
    camera.fov = camera.aspect < 1 ? 78 : 66
    camera.updateProjectionMatrix()
    post?.resize(innerWidth, innerHeight)
  }
  addEventListener('resize', resize)
  resize()

  const manager = new THREE.LoadingManager()
  const bar = document.querySelector<HTMLElement>('#bar i')!
  manager.onProgress = (_u, n, total) => {
    bar.style.width = `${100 * n / total}%`
    $('state').textContent = `Загружено ${n} из ${total} файлов`
  }
  const failed: string[] = []
  manager.onError = u => { failed.push(u); console.error('не загрузилось', u) }
  const sky = new Sky(scene, renderer, quality)
  const mats = new Materials(BASE, manager, Math.min(quality === 'low' ? 2 : 8, renderer.capabilities.getMaxAnisotropy()), quality)
  const world = new World(scene, mats, manager, quality)
  const idle = new Promise<void>(r => { manager.onLoad = r })
  try { await world.load(BASE); await idle } catch (e) { console.error(e); fail('Не удалось загрузить город. Обновите страницу.'); return }

  let player: Player
  let paused = true
  const cover = $('cover'), hud = $('hud')
  const menu = (open: boolean) => {
    paused = open
    input.enabled = !open
    input.reset()
    cover.hidden = !open
    hud.hidden = open
    if (open) document.exitPointerLock?.(); else input.lock()
  }
  const swap = () => { player.first = !player.first; store.set('first', player.first ? '1' : '') }
  const input = new Input(canvas, { camera: swap, menu: () => { if (ready) menu(!paused) } })
  let ready = false
  player = new Player(world, input, camera)
  player.first = store.get('first') === '1'
  scene.add(player.avatar.root)

  $('go').onclick = () => { menu(false); $('go').textContent = 'Продолжить' }
  $('b-menu').onclick = () => menu(true)
  press($('b-cam'), swap)
  const q = $<HTMLInputElement>('q-' + quality)
  q.checked = true
  document.querySelectorAll<HTMLInputElement>('input[name=q]').forEach(r => r.onchange = () => {
    store.set('quality', r.value)
    $('state').textContent = 'Качество изменится после перезагрузки страницы.'
  })

  const note = $('note')
  let clock = performance.now(), frames = 0, since = clock, slow = 0
  const tick = (dt: number) => {
    player.update(dt)
    uniforms.uTime.value += dt
    world.update(player.pos)
    sky.update(dt, camera)
    // глаз привыкает к тени и к открытому месту
    const want = EXPOSURE * (1.32 - .32 * world.openness(player.pos))
    renderer.toneMappingExposure += (want - renderer.toneMappingExposure) * (dt ? 1 - Math.exp(-dt * 1.4) : 1)
    const over = player.edge ? 'Дальше город откроется на одном из следующих этапов' : ''
    if (over && note.textContent !== over) note.textContent = over
    note.classList.toggle('on', !!over)
  }
  const frame = (now: number) => {
    const dt = Math.min((now - clock) / 1000, .1)
    clock = now
    if (!manual) {
      if (!paused || !ready) tick(ready ? dt : 0)
      draw()
    }
    frames++
    if (now - since > 500) {
      const fps = Math.round(frames * 1000 / (now - since))
      $('stats').textContent = `${fps} кадров/с`
      if (ready && !paused) $('street').textContent = world.street(player.pos)
      frames = 0; since = now
      // если устройство не справляется, понижаем разрешение
      slow = fps < 24 && !paused ? slow + 1 : 0
      if (slow > 5 && renderer.getPixelRatio() > .75) { renderer.setPixelRatio(renderer.getPixelRatio() * .8); resize(); slow = 0 }
    }
  }
  let manual = false
  renderer.setAnimationLoop(frame)
  tick(0)
  draw()
  bar.style.width = '100%'
  $('state').textContent = failed.length ? `Город готов, но не загрузилось файлов: ${failed.length}` : 'Город готов'
  $('go').hidden = false
  cover.classList.add('over')
  ready = true
  /** Для автоматических проверок: шаги без привязки к скорости отрисовки. */
  Object.assign(window, { game: {
    player, world, renderer, camera, input, scene, menu, failed,
    manual(v: boolean) { manual = v },
    steps(n: number, dt = 1 / 60) { for (let i = 0; i < n; i++) tick(dt) },
    draw() { tick(0); return draw() }, raw: draw, sky, light,
  } })
}
start()
