import { recordJSON, $, esc, json, head, panel, table, button, link, time, status, empty, icon, option } from './app-ui.js'
import { pair, draft, changed, ops, mapping, edit } from './app-studio.js'

function banner(ctx) {
  return changed(ctx) ? `<div class="banner">${icon('warn')}<div>Unsaved changes<p>Save and validate before generating a new adapter.</p></div>${button('save','Save mapping','save')}</div>` : ''
}
function rulesTable(rules,ctx) {
  const fields = pair(ctx.s)[1].fields
  return table(['Source','Transformation','Target','Confidence',''],rules.map(r=>[
    `<code>${esc(r.source)}</code>`,esc(ops[r.op]),`<code>${esc(r.target)}</code>`,
    r.confidence==null?'Edited':status(r.confidence+'%',r.confidence>=80?'good':'warn'),
    fields.some(f=>f.name===r.target)?button('change','Edit','edit','small quiet',`data-index="${fields.findIndex(f=>f.name===r.target)}"`):status('missing','warn')
  ]))
}
async function preview(ctx) {
  const output = $('#output')
  output.textContent = 'Validating…'
  output.classList.remove('bad')
  try {
    const {preview} = await ctx.act('preview',{mappings:draft(ctx),record:recordJSON($('#input').value)})
    output.textContent = JSON.stringify(preview,null,2)
  } catch (e) {
    output.textContent = e.message
    output.classList.add('bad')
  }
}
function action(ctx,name,el) {
  if (name==='preview') return preview(ctx)
  if (name==='change') return edit(ctx,+el.dataset.index)
  if (name==='generate') {
    if (changed(ctx)) return ctx.feedback('Save your mapping before generating an adapter.',true)
    const [a,b] = pair(ctx.s)
    return ctx.confirm('Generate adapter?',`<div class="stack">
      <p>Confirm you reviewed all ${ctx.s.mappings.length} rules in mapping v${ctx.s.mappingVersion}. This creates an immutable draft for sandbox testing.</p>
      <h3>${esc(a.name)} v${a.version} · ${esc(b.name)} v${b.version}</h3>
      <p>Manual trigger, two retries and target key deduplication. Activation requires a passed test suite and human approval.</p></div>`,'Generate adapter',()=>{
        delete ctx.local.sandboxId
        ctx.local.scenario = 'normal'
        return ctx.act('generate',{mappingVersion:ctx.s.mappingVersion,reviewed:true},'sandbox')
      })
  }
  if (name==='inspect') return inspect(ctx,el.dataset.id)
  if (name==='export') return download(ctx,el.dataset.id)
  return mapping.action(ctx,name,el)
}
export const transformations = {
  render(ctx) {
    const [a,b] = pair(ctx.s)
    return head('Transformations','Test a single record against your draft without writing to the target.',link('mapping')+link('adapters','Review adapter','adapters','primary')) + banner(ctx)
      + `<div class="split">${panel('Input · '+a.name,`<div class="pad"><textarea id="input" rows="12" class="full" spellcheck="false" aria-label="Input JSON">${json(a.records[0]||{})}</textarea></div>`,
          `<select id="sample" aria-label="Sample record">${a.records.slice(0,50).map((_,i)=>option(i,'Row '+(i+1))).join('')}</select>`)}
        ${panel('Output · '+b.name,'<div class="pad"><pre id="output" aria-live="polite">Preview your current record.</pre></div>',button('preview','Run preview','play','primary'))}</div>`
      + panel('Transformation rules',rulesTable(draft(ctx),ctx))
  },
  mount(ctx) {
    $('#sample').onchange = e=>{
      $('#input').value = JSON.stringify(pair(ctx.s)[0].records[e.target.value],null,2)
      preview(ctx)
    }
    $('#input').oninput = ()=>{ $('#output').textContent = 'Input changed. Run preview to refresh.' }
    queueMicrotask(()=>preview(ctx))
  }, action,submit:mapping.submit
}
export function inspect(ctx,id) {
  const a = ctx.s.adapters.find(v=>v.id===id)
  ctx.dialog('Adapter v'+a.version,`<div class="stack"><div class="spread">${status(a.status)}${button('export','Export JSON','download','',`data-id="${esc(a.id)}"`)}</div><pre>${json(a.spec)}</pre></div>`,'wide')
}
export function download(ctx,id) {
  const a = ctx.s.adapters.find(v=>v.id===id)
  const url = URL.createObjectURL(new Blob([JSON.stringify(a.spec,null,2)],{type:'application/json'}))
  const el = document.createElement('a')
  el.href = url
  el.download = `interopx-adapter-v${a.version}.json`
  el.click()
  setTimeout(()=>URL.revokeObjectURL(url),10000)
}
export const adapters = {
  render(ctx) {
    const {s} = ctx
    const [a,b] = pair(s)
    const versions = s.adapters.length ? table(['Version','Mapping','Created','Status',''],s.adapters.map(v=>[
      'Adapter v'+v.version, 'v'+v.spec.mappingVersion, time(v.created),status(v.status),
      `<div class="controls">${button('inspect','Specification','adapters','small',`data-id="${esc(v.id)}"`)}${button('export','Export','download','small',`data-id="${esc(v.id)}"`)}
      <a class="btn small" href="/app/sandbox?id=${encodeURIComponent(v.id)}">Test</a></div>`
    ])) : empty('No adapters yet','Review your field mappings, then generate an adapter for sandbox testing.','','adapters')
    return head('Adapters','Create versioned integration specifications from reviewed mappings.',
      link('mapping')+button('generate','Review & generate','adapters','primary',changed(ctx)?'disabled':''))
      + banner(ctx)
      + panel(`${a.name} / ${b.name}`,rulesTable(draft(ctx),ctx),`<span class="muted">Mapping v${s.mappingVersion}</span>`)
      + panel('Adapter versions',versions)
  },action,submit:mapping.submit
}
