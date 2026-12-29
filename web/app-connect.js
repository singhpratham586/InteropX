import { recordJSON, $, esc, json, head, panel, table, button, link, time, status, empty, icon, option } from './app-ui.js'
import { examples } from './public-source.js'

const kinds = {json:'JSON document',csv:'CSV file',xlsx:'Excel workbook',openapi:'OpenAPI JSON',webhook:'Webhook',rest:'REST API',postgres:'PostgreSQL',crm:'Simulated CRM',erp:'Simulated ERP'}
const publicKinds = {public_rest:'Public REST API',postgrest:'PostgreSQL via PostgREST'}
const kindLabel = kind=>publicKinds[kind] || kinds[kind] || kind
const choose = (s,id)=>s.connectors.find(c=>c.id===id)
const idAttr = c=>`data-id="${esc(c.id)}"`
const schemaLink = c=>`<a class="btn small" href="/app/discovery?id=${encodeURIComponent(c.id)}">Schema</a>`
function listing(items) {
  return table(['System','Type','Access','Status','Schema','Actions'],items.map(c=>[
    `<div class="row">${icon(['postgres','postgrest'].includes(c.kind)?'database':'connectors',16)}<b>${esc(c.name)}</b></div>`,
    esc(kindLabel(c.kind)),c.writable?'Simulated write':'Read only',status(c.status),`v${c.version} · ${c.fields.length} fields`,
    `<div class="controls">${button('testConnector','Test','monitoring','small',idAttr(c))}${schemaLink(c)}${button('details','Manage',null,'small',idAttr(c))}</div>`
  ]))
}
function form(ctx,initial='json') {
  const types = Object.entries(kinds).filter(([k])=>!ctx.s.user.hosted || !['rest','postgres'].includes(k))
  if (ctx.s.user.hosted) types.unshift(...Object.entries(publicKinds))
  ctx.dialog('Add connector',`<form id="connect" class="stack">
    <label>System name<input name="name" required maxlength="64" placeholder="Customer export" autofocus></label>
    <label>Connector type<select name="kind">${types.map(([k,label])=>option(k,label,initial)).join('')}</select></label>
    <div id="instructions" class="stack"></div>
    <p>Sources are read only. Use sample data and omit credentials and personal information.</p>
    <button class="btn primary">Connect and discover</button></form>`)
  const kind = $('[name=kind]')
  const field = $('#connect [name=name]')
  const update = ()=>{
    const k = kind.value
    if (Object.values(examples).some(e=>e.name===field.value)) field.value=''
    const external = ['rest','postgres'].includes(k)
    const disabled = external && ctx.s.user.demo
    $('#connect button.primary').disabled = disabled
    if (examples[k]) {
      const example=examples[k]
      if (!field.value) field.value=example.name
      const hint = k==='postgrest'
        ? 'Try live block data from Koios or enter a public PostgREST table URL. Custom reads request up to 100 rows.'
        : 'Try 10 fictional customers from JSONPlaceholder or enter a public JSON URL with up to 200 records.'
      $('#instructions').innerHTML = `<label>Public HTTPS endpoint<input type="url" name="endpoint" required autocomplete="off" spellcheck="false" maxlength="500" value="${esc(example.url)}"></label>
        <small>${hint}</small><p>Custom URLs must allow browser access without sign-in. The URL and sample go to InteropX for processing and are saved ${ctx.s.user.account?'in your account':'in this browser'}.</p>`
    } else if (disabled) {
      $('#instructions').innerHTML = '<p class="warn">External reads require a password-protected administrator session and a server-side connection allowlist. Try a file or simulated source in demo mode.</p>'
    } else if (external) {
      $('#instructions').innerHTML = k==='rest'?'<label>Allowlisted HTTPS endpoint<input type="url" name="data" required placeholder="https://api.example.com/customers"></label><small>Use an approved public host. Leave out query strings and credentials.</small>':
        '<label>Server connection key<input name="data" required placeholder="ORDERS"></label><small>Enter the key for an existing server-side PostgreSQL configuration.</small>'
    } else if (k==='crm' || k==='erp') {
      $('#instructions').innerHTML='<p>Creates an isolated source with simulated retail records.</p>'
    } else {
      const ext = k==='csv'?'.csv':k==='xlsx'?'.xlsx':'.json'
      $('#instructions').innerHTML = (k==='webhook'?'':`<label>Choose ${ext} file<input type="file" name="upload" accept="${ext}" ${k==='xlsx'?'required':''}></label>`)
        + (k==='xlsx'?'':`<label>${k==='webhook'?'Initial event (optional)':'Or paste '+kinds[k]}<textarea name="data" rows="6" spellcheck="false" placeholder="${k==='csv'?'id,name&#10;1,Ava':k==='openapi'?'OpenAPI specification':'{&quot;id&quot;: 1}'}"></textarea></label>`)
    }
  }
  kind.onchange=update
  update()
}
function details(ctx,c) {
  const history=ctx.s.audit.filter(e=>e.detail.includes(c.id) || e.detail.endsWith(' '+c.name))
  const offline=c.status==='offline'
  ctx.dialog(c.name,`<div class="stack">
    <div class="spread">${status(c.status)}<small>${esc(kindLabel(c.kind))} · ${c.simulated?'Simulation':'Read only'}</small></div>
    ${c.endpoint?`<small style="overflow-wrap:anywhere">${esc(c.endpoint)}</small><p>Test checks access. Discover schema refreshes the sample and checks for changes.</p>`:''}
    <div class="controls">${button('toggleConnector',offline?'Reconnect':'Take offline',offline?'refresh':'pause','',idAttr(c))}
      ${button('discover','Discover schema','discovery','',idAttr(c))}${schemaLink(c)}
      ${c.kind==='webhook'?button('webhook','Send event','play','primary',idAttr(c)):''}</div>
    ${c.writable?`<h3>Delivered records (${c.delivered?.length||0})</h3><pre>${json(c.delivered||[])}</pre>`:''}
    <details><summary>Sample data · ${c.records.length} records</summary><pre>${json(c.records.slice(0,10))}</pre></details>
    <h3>Recent activity</h3>${history.length?table(['Time','Action','Version'],history.slice(0,10).map(e=>[time(e.time),esc(e.action),e.version?'v'+e.version:'—'])):'<p>No recorded connector events.</p>'}
    </div>`,'wide')
}
function action(ctx,name,el) {
  if (name==='new') return form(ctx)
  if (name==='liveSource') return form(ctx,'public_rest')
  const id = el.dataset.id, c = choose(ctx.s,id)
  if (name==='details') return details(ctx,c)
  if (name==='webhook') return ctx.dialog('Send webhook event',`<form id="webhook" class="stack">
    <input type="hidden" name="id" value="${esc(id)}">
    <label>Event ID<input required name="eventId" maxlength="100"></label>
    <label>Record · JSON object<textarea required name="record" rows="7">${json(c.records.at(-1)||{})}</textarea></label>
    <p>Repeated event IDs are suppressed within this connector.</p><button class="btn primary">Send event</button></form>`)
  if (name==='field') return ctx.dialog('Field metadata',`<pre>${json(c.history[el.dataset.snapshot].fields[el.dataset.field])}</pre>`)
  if (name==='toggleConnector' && c.status==='connected') return ctx.confirm('Take connector offline?',
    `<p>Transfers using ${esc(c.name)} may fail until it is reconnected. This only changes the connector status inside this workspace.</p>`,
    'Take offline',()=>ctx.act(name,{id}))
  if (['testConnector','discover','toggleConnector'].includes(name)) return ctx.act(name,{id})
}
async function submit(ctx,form,data) {
  if (form.getAttribute('id')==='webhook') return ctx.act('webhook',{...data,record:recordJSON(data.record)})
  const {upload,name,kind}=data
  if (examples[kind]) return ctx.act('connector',{kind,name,endpoint:data.endpoint.trim()})
  let value=data.data || ''
  if (upload?.name) {
    if (kind==='xlsx') {
      const content = new Uint8Array(await upload.arrayBuffer())
      const pieces=[]
      for(let offset=0;offset<content.length;offset+=8192) pieces.push(String.fromCharCode(...content.subarray(offset,offset+8192)))
      value=btoa(pieces.join(''))
    } else value=await upload.text()
  }
  return ctx.act('connector',{kind,name,data:value})
}
export const connectors = {
  render({s}) {
    const imports=s.connectors.filter(c=>!c.simulated)
    const samples=s.connectors.filter(c=>c.simulated)
    return head('Connectors','Manage read access, discover contracts and inspect simulated deliveries.',
      (s.user.hosted?button('liveSource','Try a live source','connectors'):'') + button('new','Add connector','plus','primary'))
      + panel('Simulated systems',listing(samples),`<span class="muted">${samples.length} systems</span>`)
      + panel('Imported and external sources',imports.length?listing(imports):empty('No additional sources','Connect a document, spreadsheet, webhook or configured data source.',button('new','Add connector','plus'),'connectors'))
  },action,submit
}
function schemaPanel(ctx,side,defaultId) {
  const {s,local}=ctx
  const c = choose(s,local['schema'+side]) || choose(s,defaultId)
  const index = Math.max(0,c.history.findIndex(h=>h.version===local['snapshot'+side]))
  const snap = c.history[index]
  const rows = snap.fields.map((f,i)=>[
    `<button class="mono" data-action="field" ${idAttr(c)} data-field="${i}" data-snapshot="${index}" title="Inspect metadata">${esc(f.name)}${f.primary?' '+icon('lock',13):''}</button>`,
    esc(f.type),f.required?'Yes':'No',`<span title="${esc(JSON.stringify(f.sample))}">${esc(String(f.sample ?? '—').slice(0,30))}</span>`
  ])
  return `<section class="panel"><div class="pad stack">
    <div class="row"><label>System<select id="schema${side}">${s.connectors.map(v=>option(v.id,v.name,c.id)).join('')}</select></label>
    <label>Snapshot<select id="snapshot${side}">${c.history.map(h=>option(h.version,'v'+h.version,h.version===snap.version?h.version:'')).join('')}</select></label></div>
    <div class="spread"><small>${time(snap.created)}</small>${button('discover','Discover','refresh','small',idAttr(c))}</div>
    </div>${table(['Field','Type','Required','Sample'],rows)}</section>`
}
export const discovery = {
  render(ctx) {
    if (ctx.query.has('id')) {
      ctx.local.schema0=ctx.query.get('id')
      delete ctx.local.snapshot0
    }
    return head('Schema discovery','Compare systems or two versions of one contract. Select a field to inspect its metadata.',link('mapping'))
      + `<div class="split">${schemaPanel(ctx,0,ctx.s.sourceId)}${schemaPanel(ctx,1,ctx.s.targetId)}</div>`
  },
  mount(ctx) {
    if (ctx.query.has('id')) history.replaceState({},'',location.pathname)
    for (let i=0;i<2;i++) {
      $('#schema'+i).onchange=e=>{
        ctx.local['schema'+i]=e.target.value
        delete ctx.local['snapshot'+i]
        ctx.paint()
      }
      $('#snapshot'+i).onchange=e=>{ctx.local['snapshot'+i]=+e.target.value;ctx.paint()}
    }
  },action
}
