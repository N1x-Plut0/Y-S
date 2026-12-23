/** Срабатывает на касание: click не приходит, пока другой палец держит джойстик. */
export function press(el: HTMLElement, fn: () => void) {
  el.addEventListener('pointerdown', fn)
  el.addEventListener('click', e => { if (e.detail === 0) fn() }) // Enter или пробел с клавиатуры
}

/** Клавиатура, мышь и касания сводятся к одному состоянию. */
export class Input {
  move = { x: 0, y: 0 }
  look = { x: 0, y: 0 }
  run = false
  jump = false
  enabled = false
  readonly touch = matchMedia('(pointer: coarse)').matches
  private keys = new Set<string>()
  private stick = { id: -1, x: 0, y: 0 }
  private eye = { id: -1, x: 0, y: 0 }
  private runLock = false

  constructor(private el: HTMLElement, on: { camera(): void; menu(): void }) {
    document.documentElement.classList.toggle('touch', this.touch)
    addEventListener('keydown', e => {
      if (e.code === 'KeyM' && !e.repeat) on.menu()
      if (!this.enabled) return
      if (['Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.code)) e.preventDefault()
      if (e.repeat) return
      this.keys.add(e.code)
      if (e.code === 'Space') this.jump = true
      if (e.code === 'KeyV') on.camera()
    })
    addEventListener('keyup', e => this.keys.delete(e.code))
    addEventListener('blur', () => this.keys.clear())
    el.addEventListener('pointerdown', e => {
      if (!this.enabled) return
      if (e.pointerType === 'mouse') this.lock()
      const t = { id: e.pointerId, x: e.clientX, y: e.clientY }
      if (e.pointerType !== 'mouse' && e.clientX < innerWidth * .45 && this.stick.id < 0) this.stick = t
      else this.eye = t
      try { el.setPointerCapture(e.pointerId) } catch { /* указатель уже захвачен */ }
    })
    el.addEventListener('pointermove', e => {
      if (!this.enabled) return
      if (document.pointerLockElement === el) { this.look.x += e.movementX; this.look.y += e.movementY; return }
      if (e.pointerId === this.stick.id) this.setStick(e.clientX - this.stick.x, e.clientY - this.stick.y)
      else if (e.pointerId === this.eye.id) {
        const k = e.pointerType === 'mouse' ? 1 : 2.2
        this.look.x += (e.clientX - this.eye.x) * k; this.look.y += (e.clientY - this.eye.y) * k
        this.eye.x = e.clientX; this.eye.y = e.clientY
      }
    })
    const up = (e: PointerEvent) => {
      if (e.pointerId === this.stick.id) { this.stick.id = -1; this.setStick(0, 0) }
      if (e.pointerId === this.eye.id) this.eye.id = -1
    }
    el.addEventListener('pointerup', up)
    el.addEventListener('pointercancel', up)
    el.addEventListener('contextmenu', e => e.preventDefault())
    const run = document.getElementById('b-run')!
    press(run, () => run.classList.toggle('on', this.runLock = !this.runLock))
    press(document.getElementById('b-jump')!, () => { this.jump = true })
  }
  /** Захват мыши доступен не везде: без него взгляд поворачивается перетаскиванием. */
  lock() {
    if (this.touch || document.pointerLockElement) return
    try { (this.el.requestPointerLock() as unknown as Promise<void> | undefined)?.catch?.(() => {}) } catch { /* останется перетаскивание */ }
  }
  private setStick(dx: number, dy: number) {
    const r = 50, l = Math.max(1, Math.hypot(dx, dy) / r)
    this.move.x = dx / r / l; this.move.y = -dy / r / l
    const i = document.querySelector<HTMLElement>('#stick i')!
    i.style.transform = `translate(${this.move.x * 36}px,${-this.move.y * 36}px)`
  }
  /** Направление движения: x вправо, y вперёд. */
  read() {
    const k = (a: string, b: string) => +(this.keys.has(a) || this.keys.has(b))
    let x = this.move.x + k('KeyD', 'ArrowRight') - k('KeyA', 'ArrowLeft')
    let y = this.move.y + k('KeyW', 'ArrowUp') - k('KeyS', 'ArrowDown')
    const l = Math.hypot(x, y)
    if (l > 1) { x /= l; y /= l }
    this.run = this.runLock || this.keys.has('ShiftLeft') || this.keys.has('ShiftRight')
    return { x, y }
  }
  reset() { this.keys.clear(); this.look.x = this.look.y = 0; this.jump = false }
}
