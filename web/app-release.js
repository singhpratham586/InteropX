import { recordJSON, $, esc, json, head, panel, table, button, link, time, status, empty, icon, option } from './app-ui.js'
import { inspect, download } from './app-build.js'

const suites = {normal:'Standard validation', missing:'Missing field', invalid:'Invalid type', malformed:'Malformed event', duplicate:'Duplicate record', timeout:'Source timeout', partial:'Partial failure', custom:'Custom batch'}
const selected = ({local,s,query}) => s.adapters.find(a=>a.id===(query.get('id')||local.sandboxId)) || s.adapters[0]
const none = ()=>empty('Generate an adapter first','Review the current mapping to create an immutable draft.',link('adapters','Review adapter','adapters','primary'),'adapters')
const idAttr = a => `data-id="${esc(a.id)}"`
const testLink = a => `<a class="btn small" href="/app/sandbox?id=${encodeURIComponent(a.id)}">${icon('sandbox',16)}Open sandbox</a>`
function actions(a,s,deploying = false) {
  const control = (action,label,glyph,css='primary')=>button(action,label,glyph,'small '+css,idAttr(a))
  const publish = deploying && s.user.account && a.tests?.passed
  if (a.spec.mappingVersion!==s.mappingVersion && !['active','superseded','rejected'].includes(a.status)) return status('Mapping changed','warn')+' '+link('adapters','New adapter','plus','small')
  const choices = {
    draft:testLink(a), validated:control('request','Request approval','audit'),
    pending:control('reject','Reject','close','danger')+control('approve','Approve','check'),
    approved:control('stage','Stage','deployments'), staged:control('activate','Activate','play'),
    active:control('suspend','Suspend','pause','')+control('run',s.user.hosted?'Simulate transfer':'Run transfer','play',publish?'':'primary')+
      (publish ? control('publish','Write to database','database') : '')+
      (publish && s.neon?.enabled ? control('publishNeon','Send to Neon','database','neon-action') : ''),
    rejected:link('adapters','New adapter','plus','small'), suspended:control('activate','Resume','play'),
    superseded:control('rollback','Roll back','refresh','')
  }
  return choices[a.status] || ''
}
function writeRows(ctx, adapter) {
  if (!ctx.s.user.account || adapter?.status!=='active' || !adapter.tests?.passed) return
  const {id,spec} = adapter
  const source = ctx.s.connectors.find(c=>c.id===spec.sourceId)
  const target = ctx.s.connectors.find(c=>c.id===spec.targetId)
  if (!source || !target || source.version!==spec.sourceVersion || target.version!==spec.targetVersion) {
    return ctx.feedback('The schema changed. Review this mapping and activate a new adapter before writing.',true)
  }
  const count = source.records.length
  ctx.confirm('Write to database?',`<div class="stack">
    <h3>${icon('database')} Private production table · <code>production_records</code></h3>
    <p>Account <b>${esc(ctx.s.user.name)}</b> · Workspace <b>${esc(ctx.s.workspace.name)}</b></p>
    <p>Adapter v${esc(adapter.version)} will transform <b>${count} input ${count===1?'row':'rows'}</b> from ${esc(source.name)} v${esc(spec.sourceVersion)}
      using the ${esc(target.name)} v${esc(spec.targetVersion)} schema.</p>
    <p>Insert only. InteropX skips identical rows. A conflicting ID stops the entire batch. The simulated target and external systems stay unchanged.</p>
    <details><summary>Review target schema</summary><pre>${json(target.fields)}</pre></details></div>`,
    'Write to database',()=>ctx.act('publish',{id,confirm:true,sourceVersion:spec.sourceVersion,targetVersion:spec.targetVersion},'deployments'))
}
function sendToNeon(ctx, adapter) {
  const {s} = ctx
  const neon = s.neon
  if (!s.user.account || !neon?.enabled || adapter?.status!=='active' || !adapter.tests?.passed) return
  const {id,spec,tests} = adapter
  const source = s.connectors.find(c=>c.id===spec.sourceId)
  const target = s.connectors.find(c=>c.id===spec.targetId)
  if (!source || !target || source.version!==spec.sourceVersion || target.version!==spec.targetVersion) {
    return ctx.feedback('The schema changed. Review the mapping and activate a new adapter before sending to Neon.',true)
  }
  // The latest sandbox run may have used a custom batch. Never present it as this source's output.
  const count = source.records.length
  if (!count || tests.cases?.length!==count || !tests.cases.every((c,i)=>
    c.passed && c.actual && JSON.stringify(c.input)===JSON.stringify(source.records[i]))) {
    return ctx.feedback('The latest test does not match this source. Run Standard validation on this adapter to refresh the preview.',true)
  }
  const sample = tests.cases.slice(0,3).map(c=>c.actual)
  ctx.confirm('Send to Neon?',`<div class="stack neon-review">
    <h3>${icon('database')} Neon project ${esc(neon.project)} · <code>${esc(neon.table)}</code></h3>
    <p>Adapter v${esc(adapter.version)} will send <b>${count} ${count===1?'row':'rows'}</b> from ${esc(source.name)} v${esc(spec.sourceVersion)}
      using the ${esc(target.name)} v${esc(spec.targetVersion)} schema.</p>
    <div><h3>Tested output · ${sample.length} of ${count} rows</h3><pre tabindex="0">${json(sample)}</pre>
      <details><summary>Review target schema</summary><pre>${json(target.fields)}</pre></details></div>
    <p>Insert only. Neon skips identical rows. If an ID conflicts, the entire batch is rejected.</p>
    <p class="warn">Only send non-sensitive sample records. The data leaves InteropX for a Neon project managed by the site operator. It remains there after you delete your account.</p>
    <label>Type SEND to confirm this external write
      <input id="neon-consent" autocomplete="off" spellcheck="false" autocapitalize="characters"></label>
    </div>`,'Send to Neon',async()=>{
      if (consent.value!=='SEND') return
      consent.value = ''
      submit.disabled = true
      ctx.feedback('Sending the tested records to Neon…')
      const result = await ctx.act('publishNeon',{id,confirm:true,sourceVersion:spec.sourceVersion,
        targetVersion:spec.targetVersion,destinationId:neon.destinationId},'deployments')
      if (result?.neon) $('.neon-receipts')?.scrollIntoView({block:'start'})
    })
  const consent = $('#neon-consent',ctx.modal)
  const submit = $('#confirm',ctx.modal)
  submit.disabled = true
  consent.oninput = ()=>{ submit.disabled = consent.value!=='SEND' }
}
function neonReceipts(s) {
  if (!s.user.account || !s.neon?.enabled) return ''
  const {project,table:destination,receipts=[]} = s.neon
  const latest = receipts[0]
  const intro = `<div class="pad stack">
    <p>External destination · Neon project ${esc(project)} · <code>${esc(destination)}</code></p>
    ${latest ? `<div class="ok" role="status">${icon('check',16)} Latest batch · ${esc(latest.inserted)} inserted · ${esc(latest.duplicates)} identical ${latest.duplicates===1?'row':'rows'} skipped</div>` :
      '<p>No external writes yet. Send only non-sensitive sample records to this operator-managed project.</p>'}</div>`
  const rows = receipts.slice(0,10).map(receipt=>{
    const adapter = s.adapters.find(a=>a.id===receipt.adapterId)
    return [esc(time(receipt.created)),adapter?'v'+esc(adapter.version):esc(receipt.adapterId),
      esc(receipt.inserted),esc(receipt.duplicates),`<code>${esc(receipt.batchId)}</code>`]
  })
  return panel('Neon receipts',intro + (rows.length ? table(['Sent','Adapter','Inserted','Skipped','Batch ID'],rows) : ''),
    button('retry','Refresh','refresh','small'),'neon-receipts')
}
function databaseRows(s) {
  if (!s.user.account) return ''
  const {records,total} = s.production
  const rows = records.map(row=>{
    const target = s.connectors.find(c=>c.id===row.targetId)
    const adapter = s.adapters.find(a=>a.id===row.adapterId)
    return `<details><summary>Row ${esc(row.id)} · ${esc(target?.name || row.targetId)} · ${adapter?'Adapter v'+esc(adapter.version):esc(row.adapterId)} · ${esc(time(row.created))}</summary>
      <pre>${json(row.record)}</pre></details>`
  }).join('')
  return panel('Database rows · '+total, `<div class="pad stack"><p>Your private <code>production_records</code> table.
    ${records.length ? `Showing the latest ${records.length} of ${esc(total)} rows. Expand a row to inspect its JSON.` :
      'Use Write to database on an active, tested adapter to insert records. Simulated transfers stay separate.'}</p>
    ${rows?`<div class="database-list">${rows}</div>`:''}</div>`, button('retry','Refresh','refresh','small'),'database-panel')
}
const decisions = {
  approve:['Approve adapter','Approval applies only to this immutable specification and its passed validation suite. Review the rules below before continuing.'],
  reject:['Reject adapter','This version will be closed. Any changes will need a new draft and validation.'],
  activate:['Activate adapter','Make this the active configuration. Only an explicit transfer will write records to the simulated target.'],
  suspend:['Suspend adapter','This will pause transfers until you reactivate the configuration.'],
  rollback:['Restore adapter','Restore this previously approved configuration. Records already written to the target will remain.']
}
export async function release(ctx,name,el) {
  const id = el.dataset.id
  const a = ctx.s.adapters.find(v=>v.id===id)
  if (name==='inspect') return inspect(ctx,id)
  if (name==='publish') return writeRows(ctx,a)
  if (name==='publishNeon') return sendToNeon(ctx,a)
  if (name==='export') return download(ctx,id)
  if (name==='case') {
    const c = selected(ctx).tests.cases[+el.dataset.index]
    return ctx.dialog(c.name,`<div class="stack">${status(c.passed?'passed':'failed')}<p class="bad">${esc(c.error)}</p>
      <h3>Input</h3><pre>${json(c.input)}</pre><div class="split"><div><h3>Expected</h3><pre>${json(c.expected)}</pre></div>
      <div><h3>Actual</h3><pre>${json(c.actual)}</pre></div></div></div>`,'wide')
  }
  if (name==='request' || name==='stage' || name==='run') return ctx.act(name,{id},name==='run'?'monitoring':'deployments')
  if (name in decisions) {
    const [title,description] = decisions[name]
    return ctx.confirm(`${title} v${a.version}?`,`<div class="stack"><p>${description}</p>
      <div>Mapping v${a.spec.mappingVersion} · ${a.spec.mappings.length} rules · ${time(a.created)}</div>
      ${name==='approve' ? table(['Source','Operation','Target'],a.spec.mappings.map(r=>[esc(r.source),esc(r.op),esc(r.target)])) : ''}</div>`,
      title,()=>ctx.act(name,{id},'deployments'))
  }
}
export const sandbox = {
  render(ctx) {
    const a = selected(ctx)
    const title = head('Test sandbox','Replay records in isolation. Only a standard validation run can qualify a draft.',link('deployments'))
    if (!a) return title + none()
    const source = ctx.s.connectors.find(c=>c.id===a.spec.sourceId)
    const scenario = ctx.local.scenario || 'normal'
    const t = a.tests
    return title + `<form id="suite" class="stack panel pad">
      <div class="row"><label>Adapter version<select id="adapter" name="id">${ctx.s.adapters.map(v=>option(v.id,`v${v.version} · ${v.status}`,a.id)).join('')}</select></label>
      <label>Scenario<select id="scenario" name="scenario">${Object.entries(suites).map(([k,v])=>option(k,v,scenario)).join('')}</select></label>
      <button class="btn primary" style="align-self:end;min-height:40px">${icon('play',16)}Run tests</button></div>
      <div id="custom" ${scenario==='custom'?'':'hidden'}><label>Input records · JSON array<textarea name="records" rows="7">${json(ctx.local.batch||source.records.slice(0,3))}</textarea></label></div>
      <div class="spread"><p>${esc(source.name)} · ${source.records.length} sample records · ${a.spec.mappings.length} rules</p>
      <div class="controls">${actions(a,ctx.s).replace(testLink(a),'')}</div></div></form>`
      + (t ? panel('Latest results',table(['Test','Outcome','Assertion','Time',''],t.cases.map((c,i)=>[
            esc(c.name),status(c.passed?'passed':'failed'),esc(c.error || 'Contract satisfied'),esc(c.ms)+' ms',
            button('case','Inspect','search','small',`data-index="${i}"`)
          ])),status(t.passed?'passed':'failed')+`<span class="muted">${t.cases.filter(c=>c.passed).length}/${t.cases.length} passed · ${t.coverage}% coverage</span>`)
      : panel('Latest results',empty('Ready to test','Run the standard suite to inspect input, expected and actual values.','','sandbox')))
  },
  mount(ctx) {
    if (!$('#adapter')) return
    $('#adapter').onchange = e=>{
      ctx.local.sandboxId=e.target.value
      delete ctx.local.batch
      ctx.go('sandbox')
    }
    $('#scenario').onchange=e=>{
      ctx.local.scenario=e.target.value
      $('#custom').hidden=e.target.value!=='custom'
    }
  },
  submit(ctx,form,{id,scenario,records}) {
    const params = {id,scenario}
    if (scenario==='custom') {
      ctx.local.batch = recordJSON(records)
      params.records = ctx.local.batch
      params.scenario = 'normal'
    }
    return ctx.act('test',params)
  },action:release
}
export const deployments = {
  render({s}) {
    const title = head('Deployments','Validate, approve and stage each version before activation.',link('adapters','New adapter','plus'))
    if (!s.adapters.length) return title + none() + databaseRows(s) + neonReceipts(s)
    const detail = table(['Version','Created','Mapping','Status','Actions'],s.adapters.map(a=>[
      button('inspect','Adapter v'+a.version,'adapters','small quiet',idAttr(a)),time(a.created),'v'+a.spec.mappingVersion,status(a.status),`<div class="controls">${actions(a,s,true)}</div>`
    ]))
    const past = s.audit.filter(e=>['request','approve','reject','stage','activate','rollback','suspend','publish','publishNeon'].includes(e.action))
    return title + panel('Release controls',detail,link('monitoring','Monitor','monitoring','small'),s.user.account?'account-releases':'')
      + databaseRows(s)
      + neonReceipts(s)
      + (past.length ? panel('Release history',table(['Time','Adapter','Action','Actor','Details'],past.slice(0,20).map(e=>[
        time(e.time),'v'+e.version,esc(e.action),esc(e.actor.slice(0,10)),esc(e.detail)
      ]))) : '')
  },action:release
}
