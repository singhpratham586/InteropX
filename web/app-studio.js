import { recordJSON, $, $$, esc, icon, option, json, head, panel, table, button, link, time, status } from './app-ui.js'

const ops = {
  copy:'Direct', string:'To string', integer:'To integer', number:'To number', boolean:'To boolean',
  decimal:'Decimal', trim:'Trim', upper:'Uppercase', lower:'Lowercase', normalize:'Normalize',
  date:'Date', datetime:'UTC datetime', minorToMajor:'Minor to major', majorToMinor:'Major to minor',
  enum:'Enum map', default:'Default', condition:'Condition', split:'Split', merge:'Merge', array:'Array map'
}
const presets = {
  enum:{map:{x:'y'}},default:{value:'Unknown'},condition:{equals:true,then:'yes',else:'no'},
  split:{separator:' ',index:0},merge:{fields:['other'],separator:' '},array:{op:'trim'}
}
export function pair(s) {
  return [s.sourceId,s.targetId].map(id => s.connectors.find(c => c.id === id))
}
function draft({s,local}) {
  if (local.revision !== s.mappingVersion) {
    local.rules = structuredClone(s.mappings)
    local.revision = s.mappingVersion
    local.pick = null
  }
  return local.rules
}
const changed = ctx => JSON.stringify(draft(ctx)) !== JSON.stringify(ctx.s.mappings)
const byName = (c, name) => c.fields.find(f => f.name === name)

function node(f,i,side,rules,pick) {
  const mapped = rules.some(r => r[side] === f.name)
  const glyph = ({integer:'#',number:'#',boolean:'01',date:'D',datetime:'D',object:'{}',array:'[]'})[f.type] || 'T'
  const title = `${f.name} • ${f.type} • ${f.required ? 'Required' : 'Optional'}\n${f.sample ?? 'No example'}`
  return `<button data-node data-index="${i}" data-action="${side}" class="field ${mapped?'mapped':''} ${side==='source'&&pick===i?'picked':''}" draggable="${side==='source'}" title="${esc(title)}">
    <span class="datatype">${glyph}</span><code class="truncate">${esc(f.name)}</code><small>${esc(f.type)}</small></button>`
}
function diagram(ctx) {
  const [source,target] = pair(ctx.s)
  const rules = draft(ctx)
  const labels = (connector, side) => `<div class="schema-col ${side}">
    <header><span class="tile">${icon(side==='source'?'connectors':'database',19)}</span>
      <div class="truncate"><small>${side.toUpperCase()} • V${connector.version}</small><h2 class="truncate">${esc(connector.name)}</h2></div>
      <span class="right">${connector.fields.length} fields</span></header>
    ${connector.fields.map((f,i)=>node(f,i,side,rules,ctx.local.pick)).join('')}</div>`
  const row = 54
  const wires = rules.map(rule=>{
    const a = source.fields.findIndex(f=>f.name===rule.source)
    const b = target.fields.findIndex(f=>f.name===rule.target)
    if (a<0 || b<0) return ''
    const y = row*(a-b)
    const color = rule.confidence != null && rule.confidence < 80 ? 'caution' : rule.op==='copy' ? 'direct' : ''
    return `<div class="wire ${color}" data-from="${a}" data-to="${b}" style="top:${b*row+21}px">
      <svg aria-hidden="true" viewBox="0 -1 100 2" preserveAspectRatio="none"><path vector-effect="non-scaling-stroke" d="M0 ${y} C22 ${y},20 0,50 0 H100"/></svg>
      <button data-node class="operation" data-action="edit" data-index="${b}" aria-label="Edit ${esc(rule.source)} to ${esc(rule.target)}">
        ${esc(ops[rule.op])}<small>${rule.confidence == null ? 'Edited' : esc(rule.confidence)+'%'}</small>
      </button></div>`
  }).join('')
  return `<div class="diagram-scroll"><div class="diagram">${labels(source,'source')}<div class="wires"><small>TRANSFORMATION</small>${wires}</div>${labels(target,'target')}</div></div>`
}
function render(ctx) {
  const {s,local} = ctx
  const [source,target] = pair(s), rules = draft(ctx)
  const mapped = target.fields.filter(f=>rules.some(r=>r.target===f.name && byName(source,r.source)))
  const missing = target.fields.filter(f=>f.required && !mapped.includes(f))
  const dirty = changed(ctx)
  const supported = rules.filter(rule=>rule.reason?.startsWith('AI similarity ')).length
  return head('Mapping studio','Connect a source field to a target, or select a transformation to edit it.',
    button('history','History','clock') + button('save','Save mapping','save',dirty?'primary':'') + link('adapters','Review adapter','adapters',dirty?'':'primary'))
    + (missing.length ? `<div class="banner">${icon('warn')}<div>Required fields need a connection<p>${esc(missing.map(f=>f.name).join(', '))}</p></div>${s.drift.length ? link('repairs') : ''}</div>` : '')
    + `<section class="panel map-board">
      <header><div class="row">${icon('mapping')}<h2>Mapping v${s.mappingVersion}</h2>${dirty?status('Unsaved','warn'):status(s.mappingHistory[0].reviewed?'Reviewed':'Proposed','')}</div>
      <div class="controls">${button('connections','Change systems','switch','quiet small')}${button('suggest',s.user.hosted?'Suggest with AI':'Suggest mappings','sparkle','small')}</div></header>
      ${s.user.hosted && supported ? `<div class="model-detail">${icon('sparkle',16)}<span>On-device AI supported ${supported} of ${rules.length} connections. Select a transformation to see why.</span></div>` : ''}
      ${diagram(ctx)}
      <footer class="spread"><div class="row">${status(`${mapped.length} of ${target.fields.length} mapped`,missing.length?'warn':'good')}<span class="muted">·</span>
      <span class="muted">${rules.filter(r=>r.op!=='copy').length} transformations</span></div>
      ${local.pick != null ? button('unpick','Select a target or cancel','close','small') : link('transformations','Preview output','play','small')}</footer>
    </section>`
}
function edit(ctx,index,sourceIndex) {
  const [source,target] = pair(ctx.s)
  const field = target.fields[index]
  const current = draft(ctx).find(r=>r.target===field.name)
  const name = source.fields[sourceIndex]?.name || current?.source
  const input = byName(source,name)
  const same = current && name === current.source
  const op = same ? current.op : input?.type === field.type ? 'copy' : ops[field.type] ? field.type : 'copy'
  ctx.dialog('Edit field connection', `<form class="stack" id="rule-edit">
    <label>Source field<select name="source" required>${source.fields.map(f=>option(f.name,f.name+' · '+f.type,name)).join('')}</select></label>
    <label>Target field<input name="target" value="${esc(field.name)}" readonly></label>
    <label>Transformation<select name="op">${Object.entries(ops).map(([id,label])=>option(id,label,op)).join('')}</select></label>
    <label>Parameters · JSON<textarea rows="3" name="params">${json(same?current.params || {}:presets[op] || {})}</textarea>
    <small>Date operations accept format and timezone. Leave empty parameters as {} to use defaults.</small></label>
    ${same ? `<p>${esc(current.reason || 'Manual connection')}${current.confidence == null?'':' · '+esc(current.confidence)+'% confidence'}</p>` : ''}
    <div class="spread">${current ? button('unlink','Remove','close','danger',`data-index="${index}"`) : '<span></span>'}
      <button class="btn primary">Apply change</button></div></form>`)
  $('[name=op]').onchange = e => {
    const selected = e.target.value
    $('[name=params]').value = JSON.stringify(same && selected===op ? current.params || {} : presets[selected] || {},null,2)
  }
}
function history(ctx) {
  const {s} = ctx
  ctx.dialog('Mapping history', `<div class="stack">
    <label>Compare with the current mapping<select id="compare">${s.mappingHistory.map(h=>option(h.version,`v${h.version} · ${time(h.created)}`,s.mappingHistory[1]?.version)).join('')}</select></label>
    <div id="versions"></div></div>`,'wide')
  const compare = () => {
    const older = s.mappingHistory.find(h=>String(h.version)===$('#compare').value)
    const targets = new Set([...older.mappings,...s.mappings].map(r=>r.target))
    const view = (items,k) => {
      const rule = items.find(r=>r.target===k)
      return rule ? `${esc(rule.source)} · ${esc(rule.op)}<small> ${Object.keys(rule.params||{}).length?esc(JSON.stringify(rule.params)):''}</small>` : '—'
    }
    $('#versions').innerHTML = table(['Target','v'+older.version,'v'+s.mappingVersion],[...targets].map(k=>[esc(k),view(older.mappings,k),view(s.mappings,k)]))
  }
  $('#compare').onchange = compare
  compare()
}
function mount(ctx) {
  const draw = (a,b) => {
    for (const wire of $$('.wire')) wire.classList.toggle('highlight',wire.dataset.from===a || wire.dataset.to===b)
  }
  for (const el of $$('.field')) {
    const i = el.dataset.index
    el.onpointerenter = () => el.dataset.action==='source'?draw(i):draw(null,i)
    el.onpointerleave = () => draw()
    if (el.draggable) {
      el.ondragstart = e=>{ e.dataTransfer.setData('text/plain', i); ctx.local.drag = i; el.classList.add('picked') }
      el.ondragend = ()=>{ ctx.local.drag = null; el.classList.toggle('picked',ctx.local.pick===Number(i)) }
    } else {
      el.ondragover = e=>{ if (ctx.local.drag != null) { e.preventDefault(); el.classList.add('picked') } }
      el.ondragleave = ()=>el.classList.remove('picked')
      el.ondrop = e=>{
        e.preventDefault()
        el.classList.remove('picked')
        if (ctx.local.drag != null) edit(ctx,i,ctx.local.drag)
        ctx.local.drag = null
      }
    }
  }
  const to = ctx.query.get('target')
  if (to) {
    const i = pair(ctx.s)[1].fields.findIndex(f=>f.name===to)
    window.history.replaceState({},'',location.pathname)
    if (i>=0) edit(ctx,i)
  }
}
function action(ctx,name,el) {
  const {s,local,act,dialog,confirm} = ctx
  const index = Number(el.dataset.index)
  if (name==='history') return history(ctx)
  if (name==='source' || name==='unpick') {
    local.pick = name==='unpick' || local.pick===index ? null : index
    for (const [i,field] of $$('.source .field').entries()) field.classList.toggle('picked',i===local.pick)
    if (local.pick===null) ctx.paint()
    else $('.map-board footer').lastElementChild.outerHTML = button('unpick','Select a target or cancel','close','small')
  }
  if (name==='edit' || name==='target') return edit(ctx,index,name==='target'?local.pick:null)
  if (name==='unlink') {
    local.rules = draft(ctx).filter(r=>r.target!==pair(s)[1].fields[index].name)
    ctx.modal.close()
    ctx.paint()
  }
  if (name==='save') return act('saveMapping',{mappings:draft(ctx)},undefined,'Mapping validated and saved.')
  const aboutAI = s.user.hosted ? '<p>On-device AI compares field names. InteropX combines those scores with mapping rules. The first run downloads a 2.3 MB model. If unavailable, rules still work.</p>' : ''
  if (name==='suggest') return confirm('Generate a fresh proposal?', aboutAI + '<p>This will replace the current draft. Saved mapping versions stay in history.</p>', 'Suggest mappings',()=>act('recommend',{sourceId:s.sourceId,targetId:s.targetId},'mapping'))
  if (name==='connections') dialog('Choose systems', `<form class="stack" id="pair">
    <label>Source<select name="sourceId">${s.connectors.map(c=>option(c.id,c.name,s.sourceId)).join('')}</select></label>
    <label>Simulated target<select name="targetId">${s.connectors.filter(c=>c.writable).map(c=>option(c.id,c.name,s.targetId)).join('')}</select></label>
    ${aboutAI}<p>A new mapping proposal replaces any unsaved edits. Earlier versions stay in history.</p>
    <button class="btn primary">Suggest mappings</button></form>`)
}
function submit(ctx, form, data) {
  if (form.id==='pair') return ctx.act('recommend',data,'mapping')
  if (form.id==='rule-edit') {
    const params = recordJSON(data.params || '{}')
    if (!params || Array.isArray(params) || typeof params !== 'object') throw new Error('Provide a JSON object for parameters.')
    const rules = draft(ctx)
    const index = rules.findIndex(r=>r.target===data.target)
    rules[index < 0 ? rules.length : index] = {...data,params,reason:'Manual edit'}
    ctx.local.pick = null
    ctx.modal.close()
    ctx.paint()
    ctx.feedback('Draft updated. Save mapping to validate these changes.')
  }
}
export const mapping = {render,mount,action,submit}
export { draft, changed, ops, edit }
