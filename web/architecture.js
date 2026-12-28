import { icon, tabs } from './app-ui.js'
const stations = [
  ['Source', 'connectors','connectors','Read a sample', 'The CRM calls a customer by a numeric ID. A read-only connector brings a sample into the workspace.', 'customer_id: 1042'],
  ['Discovery','discovery','discovery','Inspect the contract', 'Compare the required fields and types in both systems. InteropX saves the schemas so you can trace later changes.', 'integer → string'],
  ['AI mapping','sparkle','mapping','Match the right fields', 'The local matcher proposes clientId based on meaning and type. Review the suggestion and correct it before generating an adapter.', 'customer_id → clientId'],
  ['Transform','transformations','transformations','Apply a rule', 'An allowlisted conversion turns the integer into text. A repeat run with the same input and rule produces the same output.', 'to_string(1042) → "1042"'],
  ['Sandbox','sandbox','sandbox','Replay the sample', 'Validate the resulting text against the target contract. Try a missing ID or duplicate record without writing to the destination.', 'clientId: "1042"'],
  ['Deployment','deployments','deployments','Approve a version', 'An authorized reviewer approves a specific tested version. A changed mapping needs fresh validation and approval before release.', 'Validated → Approved → Staged'],
  ['Target','database','monitoring','Verify the transfer', 'An active adapter writes the record to the simulated database. Subsequent deliveries of the same key are counted as duplicates.', 'clientId: "1042"']
]
const stages = document.querySelector('#stages')
const pipeline = document.querySelector('.pipeline')
const plane = document.querySelector('.plane')
const details = document.querySelector('#step-detail')
const next = document.querySelector('#stage-link')
const nodes = stations.map(([label,glyph],i) => {
  const el = document.createElement('button')
  el.dataset.node = ''
  el.innerHTML = '<span>'+icon(glyph,26)+'</span>'+label
  el.addEventListener('click', () => selectStage(i))
  el.addEventListener('keydown', e => {
    const dir = {ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[e.key]
    if (!dir) return
    e.preventDefault()
    const k = (i+nodes.length+dir)%nodes.length
    selectStage(k)
    nodes[k].focus()
  })
  stages.append(el)
  return el
})
function selectStage(i) {
  const [,,route,title,text,example] = stations[i]
  nodes.forEach((node,j) => {
    node.setAttribute('aria-pressed',String(i===j))
    node.classList.toggle('past',j<i)
  })
  details.innerHTML = '<h3>'+title+'</h3><p>'+text+'</p><code>'+example+'</code>'
  next.href = '/app/'+route
  next.textContent = 'Open '+tabs[route].toLowerCase()
}
selectStage(2)
pipeline.addEventListener('pointermove', e => {
  if (e.pointerType==='touch' || document.documentElement.classList.contains('still')) return
  const box = pipeline.getBoundingClientRect()
  const dx = (e.clientX-box.left)/box.width-.5
  const dy = (e.clientY-box.top)/box.height-.5
  plane.style.transform = 'rotateX('+(-dy*18)+'deg) rotateY('+dx*10+'deg)'
},{passive:true})
function flatten() { plane.style.transform = '' }
pipeline.addEventListener('pointerleave',flatten)
addEventListener('ix-motion',flatten)
