import { esc, icon } from './app-ui.js'
const fields = [
  { source:'customer_id', target:'clientId', row:1, type:'integer', out:'string',
    initial:'1042', op:'Integer to string', info:'The database stores IDs as text. A whole number becomes a quoted string.',
    convert(value) {
      if (!/^(0|[1-9][0-9]*)$/.test(value)) throw Error('Enter a non-negative whole number without leading zeros.')
      return value
    } },
  { source:'customer_name', target:'fullName', row:0, type:'string', out:'string',
    initial:'Asha    Patel', op:'Normalize spacing', info:'Trim spaces at both ends and replace each run of spaces with a single space.',
    convert(value) {
      if (!value.trim()) throw Error('Customer name is required.')
      return value.trim().replace(/\s+/g,' ')
    } },
  { source:'phone_number', target:'contactNumber', row:3, type:'string', out:'string',
    initial:'+1 (212) 555-0142', op:'Normalize phone number', info:'Keep the country prefix and digits. Remove spaces, parentheses and hyphens.',
    convert(value) {
      const result = value.replace(/[ ()-]/g,'')
      if(!/^\+?[0-9]{7,15}$/.test(result)) throw Error('Enter 7 to 15 digits, with an optional country prefix.')
      return result
    } },
  { source:'created_at_utc', target:'registrationDate', row:2, type:'datetime', out:'date',
    initial:'2026-03-27T09:30:00Z', op:'Convert timestamp to date', info:'Use the UTC calendar date. The destination only needs a day, month and year.',
    convert(value) {
      const date = new Date(value)
      if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value) || !Number.isFinite(+date) ||
          date.toISOString().replace('.000','')!==value) throw Error('Use a valid UTC timestamp such as 2026-03-27T09:30:00Z.')
      return value.slice(0,10)
    } }
]
const $ = selector => document.querySelector('#demo '+selector)
const input = $('#test-value')
const feedback = $('#demo-state')
const button = (f,i,dest) => '<button data-node data-field="'+i+'"><span>'+
  (dest?f.target:f.source)+'</span><small>'+(dest?f.out:f.type)+'</small><code></code></button>'
$('.sources').innerHTML = fields.map((f,i) => button(f,i,false)).join('')
$('.targets').innerHTML = fields.map((f,i) => ({row:f.row,html:button(f,i,true)}))
  .sort((a,b) => a.row-b.row).map(x=>x.html).join('')
const wires = $('.wires')
wires.innerHTML = fields.map((f,i) => {
  const y = i*82+35, z = f.row*82+35
  const d = 'M0 '+y+' C94 '+y+' 106 '+z+' 200 '+z
  return '<g data-field="'+i+'" data-node><path d="'+d+'"/><path class="packet" d="'+d+'"/><path class="hit" d="'+d+'"/></g>'
}).join('')
let values, active, results, verdict = ''
function convert(f,i) {
  try { return {output:f.convert(values[i])} }
  catch(e) { return {error:e.message} }
}
function render() {
  results = fields.map(convert)
  for (const el of document.querySelectorAll('#demo [data-field]')) {
    const i = Number(el.dataset.field)
    el.classList.toggle('broken',!!results[i].error)
    el.classList.toggle('chosen',active===i)
    if (el.tagName !== 'BUTTON') continue
    el.setAttribute('aria-pressed',String(active===i))
    const text = el.closest('.sources') ? values[i] : results[i].error ? 'Invalid' : JSON.stringify(results[i].output)
    el.querySelector('code').textContent = text || 'Empty'
    el.title = text
  }
  const f = fields[active]
  const failure = results[active].error
  $('#test-label').textContent = f.source+' · '+f.type
  input.setAttribute('aria-invalid',String(!!failure))
  $('#rule-description').innerHTML = '<strong>'+icon(failure?'warn':'transformations',18)+esc(f.op)+'</strong><p>'+esc(failure || f.info)+'</p>'
  const errors = results.filter(r=>r.error).length
  feedback.classList.toggle('problem',!!errors)
  feedback.textContent = verdict || (errors ? errors+' invalid field'+(errors===1?'':'s') : '4 fields mapped')
}
function select(i) {
  active = i
  input.value = values[i]
  render()
}
$('#reset-demo').onclick = () => {
  verdict=''
  values = fields.map(f=>f.initial)
  select(0)
}
$('#bad-demo').onclick = () => {
  verdict=''
  values[3]='2026-02-30T09:30:00Z'
  select(3)
}
$('#run-demo').onclick = () => {
  const failure = results.findIndex(r=>r.error)
  verdict = failure===-1 ? 'Test passed · 4 of 4 fields valid' : 'Test failed · '+results.filter(r=>!r.error).length+' of 4 valid'
  if (failure!==-1) select(failure)
  else render()
  if (!document.documentElement.classList.contains('still')) {
    wires.animate([{opacity:.1},{opacity:1}],{duration:480})
    feedback.animate([{transform:'translateY(4px)',opacity:.25},{transform:'none',opacity:1}],{duration:300})
  }
}
$('.relations').addEventListener('click',e=>{
  const el = e.target.closest('[data-field]')
  if (el) select(Number(el.dataset.field))
})
input.oninput = () => { values[active]=input.value; verdict=''; render() }
input.onkeydown = e => { if (e.key==='Enter') $('#run-demo').click() }
$('#reset-demo').click()
