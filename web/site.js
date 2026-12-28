import './sky.js'
import './cursor.js'
import './tour.js'
import './architecture.js'
import './demo.js'
const header = document.querySelector('.site-head')
const trigger = document.querySelector('.menu-trigger')
const navLinks = [...document.querySelectorAll('#nav a[href^="#"]')]
const menu = open => {
  header.classList.toggle('open', open)
  trigger.setAttribute('aria-expanded', String(open))
}
trigger.addEventListener('click', event => {
  const open = !header.classList.contains('open')
  menu(open)
  if (open && event.detail === 0) navLinks[0].focus()
})
document.addEventListener('click', e => { if (!trigger.contains(e.target)) menu(false) })
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && header.classList.contains('open')) {
    menu(false)
    trigger.focus()
  }
})
header.addEventListener('focusout', e => {
  if (e.relatedTarget && !header.contains(e.relatedTarget)) menu(false)
})
function navigation() {
  header.classList.toggle('solid', window.scrollY > 30)
  for (const link of navLinks) {
    const bounds = document.querySelector(link.hash)?.getBoundingClientRect()
    if (bounds && bounds.top <= 135 && bounds.bottom > 135) link.setAttribute('aria-current', 'location')
    else link.removeAttribute('aria-current')
  }
}
navigation()
addEventListener('scroll', navigation, {passive:true})
