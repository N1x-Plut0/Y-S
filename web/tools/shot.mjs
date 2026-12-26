// Снимки: node tools/shot.mjs папка [имя=x,z,yaw,pitch[,h][,f]] ...
import { createRequire } from 'node:module'
import { createServer } from 'node:http'
import { readFile, writeFile } from 'node:fs/promises'
import { extname } from 'node:path'
const { chromium } = createRequire(import.meta.url)('playwright')
const root = new URL('../dist/', import.meta.url).pathname
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.webp': 'image/webp', '.glb': 'model/gltf-binary' }
export async function open({ phone = false, w = 1280, h = 720, quality } = {}) {
  const srv = createServer(async (q, r) => {
    try { const f = root + decodeURIComponent(q.url.split('?')[0]).replace(/^\/$/, '/index.html'); r.setHeader('content-type', types[extname(f)] ?? 'application/octet-stream'); r.end(await readFile(f)) }
    catch { r.statusCode = 404; r.end() }
  }).listen(0)
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] })
  const ctx = await browser.newContext(phone ? { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true } : { viewport: { width: w, height: h } })
  if (quality) await ctx.addInitScript(v => localStorage.setItem('quality', v), quality)
  const page = await ctx.newPage()
  const errors = []
  page.on('console', m => { if (m.type() === 'error' || /THREE|WebGL.*(error|invalid)/i.test(m.text())) errors.push(m.text().slice(0, 600)) })
  page.on('pageerror', e => errors.push(String(e)))
  page.on('requestfailed', r => errors.push('нет файла ' + r.url()))
  await page.goto(`http://localhost:${srv.address().port}/`)
  try { await page.waitForSelector('#go:not([hidden])', { timeout: 90000 }) }
  catch { console.log('не запустилось:', await page.textContent('#state'), errors.slice(0, 5)); await browser.close(); srv.close(); process.exit(1) }
  return { page, errors, close: async () => { await browser.close(); srv.close() } }
}
if (process.argv[1].endsWith('shot.mjs')) {
  const [dir, ...views] = process.argv.slice(2)
  const t0 = Date.now()
  const { page, errors, close } = await open({ quality: process.env.QUALITY })
  console.log('загрузка', Date.now() - t0, 'мс')
  await page.evaluate(() => { game.menu(false); game.manual(true) })
  for (const v of views) {
    const [name, args] = v.split('=')
    const a = args.split(',')
    const info = await page.evaluate(([x, z, yaw, pitch, h, first]) => {
      const p = game.player
      p.pos.set(+x, 40, +z)
      const y = p.down(p.pos, 90) ?? 0
      p.pos.y = y; p.yaw = +yaw; p.pitch = +pitch; p.first = !!first; p.avatar.root.rotation.y = +yaw
      game.steps(12)
      let hi = null
      if (+h) { const c = game.camera; game.world.update(p.pos); c.position.set(+x, y + +h, +z); hi = game.raw() }
      const i = hi ?? game.draw()
      return { img: game.renderer.domElement.toDataURL('image/jpeg', .9), y: +p.pos.y.toFixed(2), g: p.grounded, calls: i.calls, tris: i.triangles }
    }, a)
    await writeFile(`${dir}/${name}.jpg`, Buffer.from(info.img.split(',')[1], 'base64'))
    delete info.img
    console.log(name, JSON.stringify(info))
  }
  if (errors.length) console.log('ОШИБКИ', [...new Set(errors)].slice(0, 6))
  await close()
}
