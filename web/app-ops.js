import { $, esc, json, head, panel, table, button, link, time, status, empty, icon, option, pretty } from './app-ui.js'
import { pair } from './app-studio.js'
import { release } from './app-release.js'

function runControl(s) {
  const a = s.adapters.find(v=>v.status==='active')
  return a ? button('run',s.user.hosted?'Simulate transfer':'Run transfer','play','primary',`data-id="${esc(a.id)}"`) : ''
}
const next = s=> {
  if (s.drift.length) return link('drift','Review changes','drift','primary')
  const a = s.adapters[0]
  if (!a || a.spec.mappingVersion!==s.mappingVersion || a.status==='rejected') return link('mapping','Review mappings','mapping','primary')
  if (a.status==='draft') return link('sandbox','Test adapter','sandbox','primary')
  return a.status==='active'?runControl(s):link('deployments','Review deployment','deployments','primary')
}
function summary(s,monitor=false) {
  const events = s.executions
  const sum = key=>events.reduce((n,e)=>n+Number(e[key]||0),0)
  const average = events.length ? (sum('latency')/events.length).toFixed(2)+' ms' : '—'
  const reliability = sum('success')+sum('failed') ? (100*sum('success')/(sum('success')+sum('failed'))).toFixed(1)+'%':'—'
  const items = monitor ? [
    ['Successful records',sum('success'),'check'],['Failed records',sum('failed'),'warn'],
    ['Duplicates blocked',sum('duplicates'),'copy'],['Mean latency',average,'clock']
  ] : [
    ['Active integrations',s.adapters.filter(a=>a.status==='active').length,'deployments','deployments'],
    ['Connected systems',s.connectors.filter(c=>c.status==='connected').length,'connectors','connectors'],
    [s.user.account?'Simulated records':'Records transferred',sum('success'),'monitoring','monitoring'],
    ['Failed syncs',events.filter(e=>['failed','partial'].includes(e.status)).length,'warn','monitoring']
  ]
  return `<div class="metrics">${items.map(([label,value,glyph,path])=>
    `<${path?'a href="/app/'+path+'"':'div'} class="metric panel"><div class="spread">${label}${icon(glyph,17)}</div><strong>${value}</strong></${path?'a':'div'}>`).join('')}</div>
    <div class="signals">${monitor ? '' : `<a href="/app/deployments">${icon('audit',15)} ${s.adapters.filter(a=>a.status==='pending').length} pending approvals</a>
    <a href="/app/drift">${icon('drift',15)} ${s.drift.length} schema changes</a><span>${icon('clock',15)} Mean latency <b>${average}</b></span>`}
    <span title="Written records divided by written and failed records">${icon('monitoring',15)} Reliability <b>${reliability}</b></span>
    <span class="right">Latest ${events.length} runs</span></div>`
}
function plot(events) {
  const entries = events.slice(0,30).reverse()
  const max = Math.max(1,...entries.map(e=>e.success+e.failed+e.duplicates))
  return `<div class="pad stack"><div class="plot">${entries.map(e=>
    `<button data-action="event" data-id="${esc(e.id)}" class="bar" title="${esc(time(e.time))} · ${esc(e.detail)}" aria-label="${esc(e.detail)}">
      <i style="height:${100*e.duplicates/max}%"></i><i style="height:${100*e.failed/max}%"></i><i style="height:${100*e.success/max}%"></i></button>`).join('')}</div>
    <div class="spread"><div class="row">${status('Written','good')}${status('Failed','bad')}${status('Duplicate','warn')}</div><small>${entries.length} runs · peak ${max} records</small></div></div>`
}
function flow(s) {
  const connectors = pair(s)
  const line = `<svg viewBox="0 0 220 100" fill="none" preserveAspectRatio="none" aria-hidden="true">${[-36,-19,0,19,36].map((n,i)=>
    `<path d="M0 ${50+n} C115 ${50+n} 95 50 220 50"/><path class="packet" d="M0 ${50+n} C115 ${50+n} 95 50 220 50" style="animation-delay:-${i*0.47}s"/>`).join('')}</svg>`
  const end = (c,kind) => `<div class="endpoint">${icon(kind,21)}<b class="truncate">${esc(c.name)}</b><small>${c.fields.length} fields · v${c.version}</small></div>`
  return `<a class="flow" href="/app/mapping">${end(connectors[0],'connectors')}${line}<span><img src="/assets/mark.svg" width="38" height="38" alt="InteropX"></span>${line}${end(connectors[1],'database')}</a>
    <div class="spread flow-note"><span>${s.mappings.length} connections · ${s.mappings.filter(r=>r.op!=='copy').length} transformations</span>${link('mapping','Mapping studio','mapping','small')}</div>`
}
const executionsTable = items => items.length ? table(['Executed','Adapter','Status','Written','Failed','Duplicates','Latency',''],items.map(e=>[
  time(e.time),'v'+e.version,status(e.status),e.success,e.failed,e.duplicates,e.latency+' ms',button('event','Details','search','small',`data-id="${esc(e.id)}"`)
])) : empty('No matching transfers','Run an active adapter or adjust your filters.',link('deployments'),'monitoring')
function action(ctx,name,el) {
  if (name==='event') {
    const e = ctx.s.executions.find(x=>x.id===el.dataset.id)
    ctx.dialog('Transfer details',`<div class="stack"><div class="spread">${status(e.status)}${time(e.time)}</div>
      <p>${esc(e.detail)}</p><h3>Correlation ID</h3><code>${esc(e.id)}</code><pre>${json(e)}</pre></div>`)
  } else if (name==='auditEvent') {
    const record=ctx.s.audit.find(a=>String(a.id)===el.dataset.id)
    ctx.dialog('Audit event',`<pre>${json(record)}</pre>`)
  } else if (name==='more' || name==='previous') {
    ctx.local[ctx.page+'Page'] += name==='more'?1:-1
    refreshResults(ctx)
  } else return release(ctx,name,el)
}
export const dashboard = {
  render({s}) {
    const health = s.connectors.map(c=>`<a class="spread system-row" href="/app/discovery?id=${encodeURIComponent(c.id)}">
      <div class="row">${icon(c.kind==='postgres'?'database':'connectors',16)}<span class="truncate">${esc(c.name)}</span></div>${status(c.status)}</a>`).join('')
    return head('Command centre','Integration activity and system health in '+s.workspace.name+'.',button('guide','Setup guide','guide')+next(s))
      + summary(s)
      + `<div class="dashboard-grid">${panel('Current mapping',flow(s),status('v'+s.mappingVersion,'') )}
        ${panel('System health',`<div class="systems">${health}</div>`,link('connectors','Manage','','small quiet'))}</div>`
      + (s.executions.length ? panel('Transfer volume',plot(s.executions),link('monitoring','Monitoring','monitoring','small')) + panel('Recent transfers',executionsTable(s.executions.slice(0,5)))
        : panel('Workspace activity',auditTable(s.audit.slice(0,5)),link('audit','Audit log','audit','small')))
  },action
}
function auditTable(records) {
  return table(['Time','Action','Description','Version',''],records.map(e=>[time(e.time),esc(pretty(e.action)),esc(e.detail),e.version?'v'+e.version:'—',
    button('auditEvent','Details','search','small',`data-id="${esc(e.id)}"`)]))
}
function timeline(ctx) {
  const {s,local,page,query} = ctx
  const audit = page==='audit'
  const data = audit?s.audit:s.executions
  const states = [...new Set(data.map(e=>audit?e.action:e.status))]
  const title = audit ? head('Audit log','Track workspace decisions, actors and version references.',button('retry','Refresh','refresh'))
    : head('Monitoring',s.user.hosted?'Simulated transfer results. Refresh to load the latest runs.':'Live transfer results from the execution log. Updates every five seconds.',button('retry','Refresh','refresh')+runControl(s))
  if (query.has('q')) local[page+'Search']=query.get('q')
  return title + (audit ? '' : summary(s,true) + (data.length?panel('Transfer volume',plot(data)):''))
    + panel(audit?'Workspace events':'Execution log','<div id="timeline"></div>',
      `<input type="search" id="filter" value="${esc(local[page+'Search'])}" placeholder="Search events…" aria-label="Search events">
      <select id="filter-type" aria-label="Filter events">${option('','All '+(audit?'actions':'statuses'))}${states.map(v=>option(v,pretty(v),local[page+'Filter'])).join('')}</select>`)
}
function refreshResults({s,page,local}) {
  const audit = page==='audit', data = audit?s.audit:s.executions
  const q = $('#filter').value.trim().toLowerCase(), kind = $('#filter-type').value
  const found = data.filter(e=>(!kind || (audit ? e.action:e.status)===kind) && JSON.stringify(e).toLowerCase().includes(q))
  const index = local[page+'Page'] = Math.max(0,Math.min(Math.ceil(found.length/20)-1,local[page+'Page'] || 0))
  const chunk = found.slice(20*index,20*index+20)
  $('#timeline').innerHTML = (audit ? chunk.length ? auditTable(chunk) : empty('No matching events','Try another search.') : executionsTable(chunk))
    + (found.length>20 ? `<div class="spread pad">${button('previous','Previous',null,'small',index?'':'disabled')} Page ${index+1} of ${Math.ceil(found.length/20)} ${button('more','Next',null,'small',20*(index+1)>=found.length?'disabled':'')}</div>` : '')
}
function mount(ctx) {
  if (ctx.query.has('q')) history.replaceState({},'',location.pathname)
  const update = ()=>{
    ctx.local[ctx.page+'Search']=$('#filter').value
    ctx.local[ctx.page+'Filter']=$('#filter-type').value
    ctx.local[ctx.page+'Page']=0
    refreshResults(ctx)
  }
  $('#filter').oninput = update
  $('#filter-type').onchange = update
  refreshResults(ctx)
}
export const monitoring = {render:timeline,mount,action}
export const audit = monitoring
