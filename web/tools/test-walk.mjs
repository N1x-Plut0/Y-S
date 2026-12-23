// Проверка прогулки в браузере: node tools/test-walk.mjs [desktop|phone]
import assert from 'node:assert/strict'
import { open } from './shot.mjs'
const phone = process.argv[2] === 'phone'
const { page, errors, close } = await open({ phone, w: 480, h: 300, quality: 'low' })
const ok = s => console.log('  ok', s)
const state = () => page.evaluate(() => { const p = game.player; return { x: p.pos.x, y: p.pos.y, z: p.pos.z, first: p.first, g: p.grounded, yaw: p.yaw, v: p.speed } })
const steps = n => page.evaluate(n => game.steps(n), n)
try {
  await page.evaluate(() => game.manual(true))
  await page.locator('#go')[phone ? 'tap' : 'click']()
  assert(await page.locator('#cover').isHidden()); ok('старт')
  await steps(60)
  assert((await state()).g); ok('персонаж стоит на земле')
  let a = await state(), b
  if (phone) {
    const cdp = await page.context().newCDPSession(page)
    const t = (type, x, y) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y, id: 1 }] })
    await t('touchStart', 80, 700); await t('touchMove', 80, 640); await steps(120)
    b = await state(); assert(Math.hypot(b.x - a.x, b.z - a.z) > 2); ok('джойстик ведёт')
    const at = async sel => { const b = await page.locator(sel).boundingBox(); return { x: b.x + b.width / 2, y: b.y + b.height / 2, id: 2 } }
    const run = await at('#b-run'), hold = { x: 80, y: 640, id: 1 }
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [hold, run] })
    await steps(60); assert((await state()).v > 4); ok('бег вторым пальцем, не отпуская джойстик')
    await t('touchEnd'); await steps(60); assert((await state()).v < .2); ok('отпустил и остановился')
    await t('touchStart', 320, 400); await t('touchMove', 250, 400); await steps(2); await t('touchEnd')
    assert(Math.abs((await state()).yaw - b.yaw) > .1); ok('взгляд поворачивается')
    await page.locator('#b-jump').tap(); await steps(10); assert(!(await state()).g); ok('кнопка прыжка')
    await page.locator('#b-cam').tap(); assert((await state()).first); ok('смена вида')
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); ok('экран не шире телефона')
  } else {
    await page.keyboard.down('KeyW'); await steps(120); b = await state()
    const walk = Math.hypot(b.x - a.x, b.z - a.z)
    await page.keyboard.down('ShiftLeft'); await steps(120); const c = await state()
    const run = Math.hypot(c.x - b.x, c.z - b.z)
    assert(walk > 2.5 && run > walk * 1.8, `${walk} ${run}`); ok(`ходьба ${(walk / 2).toFixed(1)} м/с, бег ${(run / 2).toFixed(1)} м/с`)
    await page.keyboard.up('KeyW'); await page.keyboard.up('ShiftLeft'); await steps(60)
    await page.keyboard.press('Space'); await steps(12); const j = await state()
    await steps(90); const l = await state(); assert(j.y > l.y + .3 && l.g); ok('прыжок и приземление')
    await page.keyboard.press('KeyV'); assert((await state()).first); await page.keyboard.press('KeyV'); ok('смена вида')
    await page.keyboard.press('KeyM'); assert(await page.locator('#cover').isVisible()); await page.keyboard.press('KeyM'); ok('меню')
    // бег из сотни точек во все стороны: не провалиться и не попасть внутрь дома
    const bad = await page.evaluate(() => {
      const p = game.player, w = game.world, bad = []; let s = 7
      const r = () => (s = (s * 16807) % 2147483647) / 2147483647
      const up = q => { const ray = p.ray; ray.origin.set(q.x, q.y + 1, q.z); ray.direction.set(0, 1, 0); return w.bvh.raycastFirst(ray, 2, 0, 80) }
      const stops = q => { let near = false; game.scene.traverse(o => { if (o.isInstancedMesh && o.material.name === 'wood') { const e = o.instanceMatrix.array; for (let i = 0; i < e.length; i += 16) near ||= Math.hypot(e[i + 12] - q.x, e[i + 14] - q.z) < 4 } }); return near }
      let n = 0
      while (n < 100) {
        p.pos.set(r() * 900 - 450, 60, r() * 900 - 450)
        const y = p.down(p.pos, 120); if (y === null) { bad.push(['дыра', p.pos.x, p.pos.z]); n++; continue }
        p.pos.y = y; const roof = up(p.pos); if (roof) continue
        const x = p.pos.x, z = p.pos.z; p.yaw = r() * 6.28; p.vel.set(0, 0, 0); n++
        game.input.move.y = 1; game.input.runLock = true; let low = 0
        for (let i = 0; i < 40; i++) { game.steps(6, 1 / 30); const g = p.down(p.pos, 80); if (g === null) low++ }
        if (low > 1 || p.pos.y < -20) bad.push(['провалился', x, z, p.yaw])
        else if (up(p.pos) && !stops(p.pos)) bad.push(['внутри дома', x, z, p.pos.x, p.pos.z])
      }
      game.input.move.y = 0; game.input.runLock = false
      return bad
    })
    assert.equal(bad.length, 0, JSON.stringify(bad.slice(0, 6))); ok('100 забегов на 8 с: стены держат, дыр нет')
    const e = await page.evaluate(() => { const p = game.player; p.pos.set(470, 60, 0); p.pos.y = p.down(p.pos, 120); p.yaw = -Math.PI / 2; game.input.move.y = 1; game.input.runLock = true; for (let i = 0; i < 20; i++) { p.pos.x = Math.max(p.pos.x, 494); game.steps(3) } game.input.move.y = 0; game.input.runLock = false; return [p.pos.x, p.edge] })
    assert(e[0] <= 496.01 && e[1]); ok('край квартала останавливает')
  }
  assert.deepEqual(errors, []); ok('ошибок в консоли нет')
} finally { await close() }
