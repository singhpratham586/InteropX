// Thin orbital arcs are projected from tilted planes around the event horizon.
const canvas = document.querySelector('#stars')
const ctx = canvas.getContext('2d', {alpha:true})
const hero = canvas.closest('section')
const img = hero.querySelector('img')
const tau = Math.PI * 2
let W, H, a, b, dx, dy, stars, last = 0, t = 0, running, raf, inView = true
let mx = 0, my = 0, tx = 0, ty = 0
function dimensions() {
  const box = canvas.getBoundingClientRect(), image = img.getBoundingClientRect()
  const scale = Math.min(1.65, devicePixelRatio || 1)
  W = box.width
  H = box.height
  canvas.width = Math.round(W*scale)
  canvas.height = Math.round(H*scale)
  ctx.setTransform(scale,0,0,scale,0,0)
  a = image.width
  b = image.height
  dx = image.left - box.left
  dy = image.top - box.top
  let seed = 181
  const rand = () => (seed = seed*16807 % 2147483647) / 2147483647
  stars = Array.from({length:Math.min(1300,Math.ceil(W*H/1420))}, () => ({
    x: rand()*W, y: rand()*H*.89, z:rand(), phase:rand()*tau
  }))
  draw()
}
function glow(x,y,r,color) {
  const light = ctx.createRadialGradient(x,y,0,x,y,r)
  light.addColorStop(0,color)
  light.addColorStop(1,'#ff241100')
  ctx.fillStyle = light
  ctx.fillRect(x-r,y-r,r*2,r*2)
}
function star(x,y,r,lum,red) {
  ctx.globalAlpha = lum
  ctx.fillStyle = red ? '#ff8b79' : '#fff9f9'
  ctx.fillRect(x-r/2,y-r/2,r,r)
  if (r<1.85) return
  ctx.globalAlpha = lum*.67
  ctx.fillRect(x-3*r,y-.32,6*r,.64)
  ctx.fillRect(x-.32,y-4*r,.64,8*r)
  glow(x,y,r*6,red ? '#ff5b469e' : '#fff5ee62')
}
function draw() {
  ctx.clearRect(0,0,W,H)
  const influenceX = (mx+.5)*W
  const influenceY = (my+.5)*H
  if (running && Math.abs(tx)+Math.abs(ty)>.01)
    glow(influenceX,influenceY,Math.min(390,W*.29),'#e1211514')
  for (const s of stars) {
    const x = s.x+mx*s.z*26+Math.sin(t*.22+s.phase)*s.z*5
    const y = s.y+my*s.z*22+Math.cos(t*.21+s.phase)*s.z*4
    if (Math.abs(x-W/2) < a*.103 && y>dy+b*.655) continue
    const edge = Math.min(1, .18+Math.abs(x-W/2)/W*2)
    const proximity = Math.max(0,1-((x-influenceX)**2+(y-influenceY)**2)/16000)
    const lum = Math.min(.97, (.45+.28*Math.sin(s.phase+t*(.4+s.z))) * edge + .45*proximity)
    const r = .48 + 1.25*s.z**3 + (s.z>.992 ? .68:0)
    star(x,y,r,lum,s.phase>4.45)
  }
  ctx.globalCompositeOperation = 'lighter'
  // Far-side particles disappear behind the black silhouette.
  for(let i=0;i<162;i++) {
    const radius = .16+.225*((i*89)%167)/167
    const phase = i*2.39996+t*.094/radius
    const u = Math.cos(phase)*radius
    const depth = Math.sin(phase)*radius
    if (depth < 0 && Math.abs(u)<.101) continue
    const x = dx+a*(.5+u)
    const y = dy+b*(.793-u*.057+depth*(.059+my*.012)+.006*Math.cos(4*i))
    if (i%16===0) {
      const light = .6 + .27*Math.sin(phase*2)
      star(x,y,2.3,light,true)
      glow(x,y,16,'#ff5b39a8')
    } else star(x,y,.8+(i%7)/7,.66,true)
  }
  ctx.globalAlpha = .54+.27*Math.sin(2*t)
  glow(dx+.684*a,dy+.785*b,a*.044,'#ff784d8f')
  ctx.globalCompositeOperation = 'source-over'
  ctx.globalAlpha = 1
}
function tick(now) {
  const elapsed = now-last
  if (elapsed > 1000/42) {
    last = now
    t += Math.min(.05,elapsed/1000)
    mx += .054*(tx-mx)
    my += .054*(ty-my)
    draw()
  }
  raf = requestAnimationFrame(tick)
}
function update() {
  cancelAnimationFrame(raf)
  running = !document.hidden && inView && !document.documentElement.classList.contains('still')
  if (running) raf = requestAnimationFrame(tick)
  else { mx=my=tx=ty=0; draw() }
}
hero.addEventListener('pointermove', e => {
  if (!running || e.pointerType==='touch') return
  tx = e.clientX/W-.5
  ty = (e.clientY+scrollY)/H-.5
}, {passive:true})
hero.addEventListener('pointerleave', () => { tx=ty=0 })
dimensions()
new ResizeObserver(dimensions).observe(hero)
new IntersectionObserver(([entry]) => { inView=entry.isIntersecting; update() }).observe(hero)
addEventListener('ix-motion',update)
document.addEventListener('visibilitychange',update)
update()
