// The pointer is exact. Only the orbit interpolates between samples.
const root = document.documentElement
const fine = matchMedia('(hover: hover) and (pointer: fine)')
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const motionKey = 'ix-motion'
let paused = false
try { paused = localStorage.getItem(motionKey) === 'off' } catch {}
const button = document.querySelector('#motion')
const orbit = document.createElement('div')
const point = document.createElement('div')
orbit.className = 'ix-orbit'
point.className = 'ix-point'
orbit.setAttribute('aria-hidden', 'true')
point.setAttribute('aria-hidden', 'true')
orbit.innerHTML = '<span></span>'
document.body.append(orbit, point)
let px = 0, py = 0, x = 0, y = 0, frame, visible = false
let magnet, pressed, enabled
const place = (el, x, y) => el.style.transform = 'translate3d(' + x + 'px,' + y + 'px,0)'
function follow() {
  x += (px-x) * .28
  y += (py-y) * .28
  place(orbit, x, y)
  if (Math.abs(x-px) + Math.abs(y-py) > .16) frame = requestAnimationFrame(follow)
  else frame = null
}
function release() {
  if (magnet) magnet.style.removeProperty('translate')
  magnet = null
}
function hide() {
  visible = false
  root.classList.remove('ix-tracking')
  release()
  cancelAnimationFrame(frame)
  frame = null
}
function sync() {
  const motion = !paused && !reduced.matches
  enabled = motion && fine.matches && !matchMedia('(forced-colors: active)').matches
  root.classList.toggle('still', !motion)
  if (!enabled) hide()
  if (button) {
    button.setAttribute('aria-pressed', String(motion))
    button.lastElementChild.textContent = motion ? 'Motion on' : 'Motion off'
    button.disabled = reduced.matches
    button.title = reduced.matches ? 'Reduced motion is enabled on your device' : 'Toggle animations and orbital pointer'
  }
  dispatchEvent(new Event('ix-motion'))
}
button?.addEventListener('click', () => {
  paused = !paused
  try { localStorage.setItem(motionKey, paused ? 'off' : 'on') } catch {}
  sync()
})
fine.addEventListener('change', sync)
reduced.addEventListener('change', sync)
sync()
function track(e) {
  if (!enabled || e.pointerType === 'touch' || !(e.target instanceof Element) ||
      e.target.closest('input,textarea,select,[contenteditable],dialog,iframe,pre,:disabled') ||
      (e.target.closest('code') && !e.target.closest('[data-node]'))) return hide()
  px = e.clientX
  py = e.clientY
  if (!visible) {
    x = px
    y = py
    visible = true
    root.classList.add('ix-tracking')
  }
  place(point, px, py)
  if (!frame) follow()
  const node = e.target.closest('[data-node],[draggable=true]')
  const hot = e.target.closest('a,button,[role=button],label,summary')
  orbit.dataset.state = pressed ? (node || pressed === 'link' ? 'link' : 'select') : node ? 'node' : hot ? 'hot' : ''
  const pull = e.target.closest('[data-magnetic]')
  if (pull !== magnet) release()
  if (pull) {
    magnet = pull
    const r = magnet.getBoundingClientRect()
    magnet.style.translate = (.08 * (px-r.left-r.width/2))+'px '+(.14 * (py-r.top-r.height/2))+'px'
  }
}
document.addEventListener('pointermove', track, {passive:true})
document.addEventListener('pointerover', track, {passive:true})
document.addEventListener('pointerdown', e => {
  if (!visible || e.button !== 0) return
  pressed = orbit.dataset.state === 'node' ? 'link' : 'select'
  track(e)
  const wave = document.createElement('span')
  wave.className = 'ix-ripple'
  wave.setAttribute('aria-hidden', 'true')
  wave.style.left = px + 'px'
  wave.style.top = py + 'px'
  document.body.append(wave)
  wave.animate([{scale:'0.25',opacity:1},{scale:'1.6',opacity:0}],
    {duration:480,easing:'ease-out',fill:'both'}).finished.then(() => wave.remove())
}, {passive:true})
document.addEventListener('pointerup', e => { pressed = null; track(e) }, {passive:true})
document.addEventListener('pointercancel', () => { pressed = null; hide() })
document.addEventListener('pointerleave', hide)
document.addEventListener('dragstart', hide)
window.addEventListener('blur', () => { pressed = null; hide() })
document.addEventListener('keydown', e => { if (e.key === 'Tab') hide() })
