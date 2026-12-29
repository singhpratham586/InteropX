import '/cursor.js'
import { $, $$, esc, icon, groups, tabs, button, onlyIcon, option, empty, link } from './app-ui.js'

import { mapping } from './app-studio.js'
import { transformations, adapters } from './app-build.js'
import { sandbox, deployments } from './app-release.js'
import { dashboard, monitoring, audit } from './app-ops.js'
import { drift, repairs, evaluations } from './app-drift.js'
import { connectors, discovery } from './app-connect.js'
const views = { connectors, discovery, drift, repairs, evaluations, dashboard, monitoring, audit, sandbox, deployments, transformations, adapters, mapping,}
const modal = $('#modal')
const hosted = !!document.querySelector('meta[name="ix-hosted"][content="true"]')
const demoKey = 'ix.demo.v1'
const sessions = hosted && typeof BroadcastChannel === 'function' ? new BroadcastChannel('ix.session') : null
if (sessions) sessions.onmessage = () => location.reload()
if (hosted) window.addEventListener('pageshow', e => { if (e.persisted) location.reload() })
let tabSnapshot = '', tabOnly = false
let workspace = ''
try { workspace = localStorage.getItem('ix.workspace') || '' } catch {}
let state, pending = false, sequence = 0, timer
const route = () => location.pathname.split('/')[2] || 'dashboard'
const address = path => path + (workspace ? '?workspace=' + encodeURIComponent(workspace) : '')

async function send(path, data) {
  const response = await fetch(path, data ? {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
  } : { cache: 'no-store' })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw Object.assign(new Error(body.error || `Request failed (${response.status})`),
    {code:response.status, reset:hosted && response.status === 409 && body.reset === true})
  return body
}
function readSnapshot() {
  if (!tabOnly) {
    try { return localStorage.getItem(demoKey) || '' } catch { tabOnly = true }
  }
  return tabSnapshot
}
function clearSnapshot() {
  workspace = tabSnapshot = ''
  clearLocal()
  try {
    localStorage.removeItem(demoKey)
    localStorage.removeItem('ix.workspace')
  } catch { tabOnly = true }
}
function demoNotice() {
  return (tabOnly ? 'Guest demo · Reloading resets this session.' : 'Guest demo · Saved in this browser for up to 24 hours.') +
    ' Use public or synthetic samples only.'
}
async function hostedRequest(path, data) {
  const action = path.split('?')[0] === '/api/action'
  if (state?.user.account) {
    const body = await send(path, path === '/api/logout' ? {} : {accountRevision:state.accountRevision, data:data || {}})
    if (path === '/api/logout' || body.user?.account || (action && data.action === 'preview' && 'preview' in body)) return body
    throw Object.assign(new Error('Your session expired. Sign in again.'), {code:401})
  }
  let response
  try {
    response = await send(path, {snapshot:readSnapshot(), data:data || {}})
  } catch (e) {
    if (!e.reset) throw e
    clearSnapshot()
    if (path === '/api/logout') return {}
    if (path.split('?')[0] !== '/api/state') throw e
    response = await send('/api/state', {snapshot:'', data:{}})
  }
  if (response.user?.account) {
    if (action) throw new Error('Your session changed in another tab. Reload this page before continuing.')
    return response
  }
  if (path === '/api/logout') {
    clearSnapshot()
    return {}
  }
  const {snapshot, ...result} = response
  if (typeof snapshot !== 'string' || !snapshot) throw new Error('The demo could not save this workspace. Try again.')
  tabSnapshot = snapshot
  if (!tabOnly) {
    try { localStorage.setItem(demoKey, snapshot) } catch {
      tabOnly = true
      try { localStorage.removeItem(demoKey) } catch {}
      const note = $('.hosted-note span')
      if (note) note.textContent = demoNotice()
    }
  }
  return result
}
function request(path, data) {
  if (!hosted) return send(path, data)
  // Keep the snapshot read, mutation and write together across tabs.
  return navigator.locks?.request
    ? navigator.locks.request(demoKey, () => hostedRequest(path, data))
    : hostedRequest(path, data)
}
function feedback(message, error = false) {
  const target = modal.open ? $('#dialog-feedback') : $('#feedback')
  clearTimeout(timer)
  target.className = error ? 'error' : ''
  target.textContent = message
  if (!modal.open) timer = setTimeout(() => { target.textContent = '' }, error ? 7500 : 3400)
}
function dialog(title, body, css = '') {
  $('#feedback').textContent = ''
  modal.className = css
  modal.innerHTML = `<header><h2 id="dialog-title">${esc(title)}</h2>${onlyIcon('close','Close','close')}</header>
    <div class="dialog-body">${body}</div><div id="dialog-feedback" role="alert"></div>`
  modal.showModal()
  const focus = $('[autofocus]', modal)
  if (focus) focus.focus()
  $('.dialog-body', modal).scrollTop = 0
}
function confirm(title, body, label, callback) {
  dialog(title, `${body}<div class="controls bottom">${button('close','Cancel')}<button id="confirm" class="btn primary">${esc(label)}</button></div>`)
  $('#confirm').onclick = () => guard(callback)
}
function busy(flag) {
  pending = flag
  document.body.classList.toggle('busy', flag)
  document.body.setAttribute('aria-busy', String(flag))
}
async function guard(fn) {
  try { await fn() } catch (e) {
    if (e.code === 401) return signIn()
    if (hosted && state?.user.account && e.code === 409) {
      return dialog('Reload workspace', `<p>${esc(e.message)}</p>
        <div class="controls bottom">${button('close','Cancel')}${button('reload','Reload workspace','refresh','primary')}</div>`)
    }
    feedback(e.message, true)
  }
}
function credentials(register = false) {
  if (!hosted || state?.user.account) return
  const title = register ? 'Create account' : 'Sign in'
  dialog(title, `<form class="stack" id="hosted-auth" method="post" data-mode="${register ? 'register' : 'login'}">
    <p>Your saved workspace is separate from the guest demo. Guest changes stay in this browser.</p>
    ${register ? '<p>Save your username and password in a password manager. There is no email recovery. Use public or fictional data only.</p>' : ''}
    <label>Username<input name="username" autocomplete="username" autocapitalize="none" spellcheck="false"
      required autofocus minlength="3" maxlength="32" pattern="[a-z0-9_\\-]{3,32}" aria-describedby="username-guide">
      <small id="username-guide">3–32 characters. Use lowercase letters, numbers, underscores or hyphens.</small></label>
    <label>Password<input name="password" type="password" autocomplete="${register ? 'new-password' : 'current-password'}"
      required minlength="12" maxlength="128" aria-describedby="password-guide">
      <small id="password-guide">12–128 characters.</small></label>
    <button class="btn primary">${title}</button>
    ${register ? button('signin','Sign in instead',null,'quiet') : button('register','Create account',null,'quiet')}</form>`)
}
async function authenticate(form, data) {
  busy(true)
  const submit = $('button:not([type=button])', form)
  submit.disabled = true
  feedback(form.dataset.mode === 'register' ? 'Creating your account…' : 'Signing in…')
  try {
    const result = await send('/api/' + form.dataset.mode, data)
    if (!result.user?.account || !result.accountRevision) throw new Error('Unable to open the saved workspace. Try again.')
    modal.close()
    form.reset()
    clearLocal()
    state = result
    remember()
    history.replaceState({}, '', '/app/dashboard')
    shell()
    sessions?.postMessage('changed')
    feedback('Signed in to your saved workspace.')
  } catch (e) {
    feedback(e.message, true)
    form.elements.password.select()
  } finally {
    submit.disabled = false
    busy(false)
  }
}
function signIn() {
  state = null
  modal.close()
  if (hosted) {
    clearLocal()
    workspace = ''
    $('#shell').innerHTML = `<div class="opening">${empty('Session expired','Sign in again to access your saved workspace.',
      button('signin','Sign in','lock','primary') + button('reload','Return to demo'),'lock')}</div>`
    return
  }
  $('#shell').innerHTML = `<div class="opening"><form id="login" class="stack panel pad">
    <img width="38" height="38" src="/assets/mark.svg" alt="InteropX"><h1>Sign in to InteropX</h1>
    <label>Username<input name="username" required autocomplete="username" value="admin"></label>
    <label>Password<input name="password" required type="password" autocomplete="current-password"></label>
    <button class="btn primary">Sign in</button><a href="/">Return to home</a></form></div>`
  $('[name=password]').focus()
}
function remember() {
  workspace = state.workspace.id
  if (hosted && state.user.account) return
  try { localStorage.setItem('ix.workspace', workspace) } catch {}
}
async function load(id = workspace) {
  if (pending) return
  const seq = ++sequence
  busy(true)
  try {
    const result = await request('/api/state' + (id ? '?workspace=' + encodeURIComponent(id) : ''))
    if (hosted && state?.user.name !== result.user.name) clearLocal()
    state = result
    remember()
    shell()
  } catch (e) {
    if (seq !== sequence) return
    if (e.code === 401) return signIn()
    if (e.code === 403 && id) { busy(false); return load('') }
    $('#shell').innerHTML = `<div class="opening">${empty('Workspace unavailable',e.message,button('retry','Try again','refresh'),'warn')}</div>`
  } finally { busy(false) }
}
// State-changing requests always include a workspace ID. Discard older in-flight telemetry responses.
async function act(action, params = {}, next, message) {
  if (pending) return
  ++sequence
  busy(true)
  try {
    let fallback = false
    if (hosted && action === 'recommend') {
      const fields = id => state.connectors.find(c=>c.id===id).fields
      feedback('Comparing field names with on-device AI…')
      try {
        const {match} = await import('./matcher.js')
        params = {...params, semantic:await match(fields(params.sourceId),fields(params.targetId))}
      } catch {
        fallback = true
      }
    }
    if (hosted && ['connector','testConnector','discover'].includes(action)) {
      const source = action==='connector' ? params : state.connectors.find(c=>c.id===params.id)
      if (source?.kind==='public_rest' || source?.kind==='postgrest') {
        if (source.status==='offline') throw new Error('Reconnect this system first.')
        feedback('Reading a fresh public sample…')
        const {sample} = await import('./public-source.js')
        const data = await sample(source)
        params = action==='connector'
          ? {name:source.name, kind:source.kind, endpoint:source.endpoint, data}
          : {id:source.id, data}
      }
    }
    const result = await request(address('/api/action'), { action, ...params })
    if (action === 'preview') return result
    modal.close()
    state = result
    remember()
    if (action === 'workspace') {
      clearLocal()
      history.pushState({},'', '/app/dashboard')
      shell()
      guide()
    } else if (next) go(next)
    else paint()
    const text = fallback ? 'On-device AI was unavailable. Review the rule-based proposal.' : result.message || message
    if (text) feedback(text)
    return result
  } catch (e) {
    if (hosted && state?.user.account) {
      if (e.code === 401) return signIn()
      throw e
    }
    if (!e.reset) throw e
    modal.close()
    state = null
    busy(false)
    await load('')
    feedback('Your demo session expired. The action was not applied. Review the new workspace before trying again.', true)
  } finally { busy(false) }
}
function brand() {
  return `<a class="ix-wordmark" href="/"><img src="/assets/mark.svg" width="29" height="29" alt="">InteropX</a>`
}
function accountBanner(user) {
  if (!hosted) return ''
  if (user.account) return `<div class="hosted-note saved">
    ${icon('lock',16)}<span>Saved workspace · Signed in as <b>${esc(user.name)}</b></span>
    <div class="controls">${button('rows','Database rows','database','small')}${button('logout','Sign out','signout','small quiet')}</div></div>`
  return `<div class="hosted-note">${icon('clock',16)}<span>${demoNotice()}</span>
    <div class="controls">${button('signin','Sign in',null,'small')}${button('register','Create account',null,'small primary')}</div></div>`
}
function shell() {
  const { workspace:w, user } = state
  const initials = user.name.split(' ').map(n => n[0]).slice(0,2).join('')
  $('#shell').innerHTML = `<div id="layout">
    <button class="veil" aria-label="Close navigation" data-action="menu"></button>
    <aside>
      ${brand()}
      <button class="team" data-action="teams"><span class="team-icon">${icon('office',17)}</span><b>${esc(w.name)}</b>${icon('switch',15)}</button>
      <nav aria-label="Workspace">${groups.map(([section, keys]) => `<h3>${section}</h3>${keys.map(k =>
        `<a href="/app/${k}">${icon(k,17)}${tabs[k]}<span data-count="${k}"></span></a>`).join('')}`).join('')}</nav>
      <div class="sidebar-footer"><button data-action="guide">${icon('guide',17)}Setup guide</button>
      <button data-action="account" class="profile"><span class="avatar">${esc(initials)}</span><span>${esc(user.name)}<small>${esc(user.role)}</small></span>${icon('switch',14)}</button></div>
    </aside>
    <main><div id="bar">
      <button class="mobile btn square quiet" data-action="menu" aria-label="Toggle navigation">${icon('menu')}</button>
      <button class="crumb-team" data-action="teams">${esc(w.name)}</button><span class="slash">/</span><b id="crumb"></b>
      <button class="search" data-action="search" aria-label="Search workspace">${icon('search',16)}<span>Search</span><kbd>${navigator.platform.includes('Mac') ? '⌘' : 'Ctrl'} K</kbd></button>
      <button class="environment" data-action="account" aria-label="Session details">${icon(user.account?'lock':'sandbox',15)}<span>${user.account?'Account':'Simulation'}</span></button>
    </div>
    ${accountBanner(user)}
    <div id="content" tabindex="-1"></div></main></div>`
  paint()
}
const local = {}
function clearLocal() { for (const key in local) delete local[key] }
function go(path, query = '') {
  if (pending && !state) return
  modal.close()
  history.pushState({}, '', '/app/' + path + query)
  paint()
  $('#content')?.focus({preventScroll:true})
  window.scrollTo(0,0)
}
function context() {
  return {s:state, page:route(), local, act, load, paint, go, feedback, guard, dialog, confirm, modal,
    query:new URLSearchParams(location.search)}
}
function paint() {
  if (!state) return
  const page = route()
  const title = tabs[page] || 'Page unavailable'
  document.title = title + ' · InteropX'
  $('#layout').classList.remove('show-nav')
  $('#crumb').textContent = title
  for (const a of $$('nav a')) {
    if (a.pathname === '/app/' + page) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  }
  $('[data-count=deployments]').textContent = state.adapters.filter(a=>a.status === 'pending').length || ''
  $('[data-count=drift]').textContent = state.drift.length || ''
  const feature = views[page]
  $('#content').innerHTML = feature ? feature.render(context()) : empty('Page unavailable','Return to your workspace.',link('dashboard'))
  feature?.mount?.(context())
}
function teams() {
  dialog('Switch workspace', `<div class="choices">${state.workspaces.map(w =>
    `<button data-action="switch" data-id="${esc(w.id)}">${icon('office')}${esc(w.name)}${w.id === workspace ? icon('check') : ''}</button>`).join('')}</div>
    ${state.user.role === 'Administrator' ? button('create','New workspace','plus','full') : ''}`)
}
function guide() {
  const {connectors,mappings,adapters,executions} = state
  const a = adapters[0]
  const steps = [
    ['Register connectors','connectors', connectors.length >= 2],
    ['Discover schemas','discovery',connectors.filter(c=>c.fields.length).length >= 2],
    ['Review field matches','mapping',mappings.length > 0],
    ['Preview transformations','transformations',!!a],
    ['Generate an adapter','adapters',!!a],
    ['Run sandbox tests','sandbox',a?.tests?.passed],
    ['Request and approve','deployments',['approved','staged','active'].includes(a?.status)],
    ['Stage and activate','deployments',a?.status === 'active'],
    ['Run and inspect transfers','monitoring',executions.some(e=>e.version===a?.version)]
  ]
  dialog('Workspace setup', `<p>${esc(state.workspace.name)} has sample systems you can use immediately. Start by reviewing the proposed mappings.</p>
    <div class="choices">${steps.map(([label,path,done]) => `<a href="/app/${path}">${icon(path)}${label}${done ? '<span class="ok">Available</span>' : icon('next')}</a>`).join('')}</div>
    ${link('mapping','Open mapping studio','mapping','primary full')}`)
}
function palette() {
  const entries = [
    ...Object.entries(tabs).map(([k,v])=>[k,v,'Page','']),
    ...state.connectors.map(c=>['discovery',c.name,'Connector','?id='+encodeURIComponent(c.id)]),
    ...state.mappings.map(r=>['mapping',r.source+' / '+r.target,'Field','?target='+encodeURIComponent(r.target)]),
    ...state.executions.map(e=>['monitoring',e.id,'Execution','?q='+encodeURIComponent(e.id)]),
  ]
  dialog('Search workspace',`<input type="search" aria-label="Search" id="query" placeholder="Pages, connectors, mapped fields, execution IDs…" autofocus><div class="choices" id="results"></div>`)
  const input = $('#query')
  const search = () => {
    const q = input.value.trim().toLowerCase()
    $('#results').innerHTML = entries.filter(entry=>entry.slice(0,3).join(' ').toLowerCase().includes(q)).slice(0,30)
      .map(([k,label,kind,query]) => `<a href="/app/${k}${esc(query)}">${icon(k)}${esc(label)}<small>${kind}</small></a>`).join('') || '<p>No matches</p>'
  }
  input.oninput = search
  input.onkeydown = e => {
    if (e.key === 'Enter') { e.preventDefault(); $('#results a')?.click() }
    if (e.key === 'ArrowDown') { e.preventDefault(); $('#results a')?.focus() }
  }
  search()
}
const actions = {
  rows:()=>{
    if (!state?.user.account) return
    if (route() !== 'deployments') go('deployments')
    const table = $('.database-panel')
    table.tabIndex = -1
    table.focus({preventScroll:true})
    table.scrollIntoView({block:'start'})
  },
  signin:()=>credentials(), register:()=>credentials(true), reload:()=>location.reload(),
  retry:()=>load(), close:()=>modal.close(), guide, teams, search:palette,
  menu:() => $('#layout').classList.toggle('show-nav'),
  switch:el=>{ modal.close(); clearLocal(); return load(el.dataset.id) },
  create:()=>dialog('Create workspace', `<form id="new-workspace" class="stack">
    <label>Workspace name<input name="name" required maxlength="60" autofocus></label>
    <label>Sample systems<select name="industry">${option('retail','Retail enterprise')}${option('finance','Financial services')}</select></label>
    <p>Creates an isolated workspace with its own connectors, proposed mapping and deployment history.</p>
    <button class="btn primary">Create workspace</button></form>`),
  account:()=>dialog('Session details', `<div class="stack"><h3>${esc(state.user.name)} · ${esc(state.user.role)}</h3>
    ${state.user.account ? `<p>${esc(state.workspace.name)} is saved to your account. Simulated transfers stay in the workspace. Choose Write to database to insert rows into your private account table.</p>
      ${state.neon?.enabled ? `<p>Send to Neon copies tested rows to the operator-managed project ${esc(state.neon.project)} in <code>${esc(state.neon.table)}</code>. Use only non-sensitive samples. Those rows remain after account deletion.</p>` : ''}
      ${link('deployments','Open deployments')}${button('removeAccount','Delete account',null,'danger')}` : `
    <p>${esc(state.workspace.name)} uses a simulated destination. A transfer only writes to this ${hosted ? 'temporary' : 'local'} workspace.</p>
    ${hosted ? `<p>${demoNotice()} Signing out clears your saved demo.</p>` : state.user.demo ? '<p>This demo is tied to your session cookie. Signing out will end access to these workspaces.</p>' : ''}
    `}
    ${button('logout','Sign out','signout')}</div>`),
  removeAccount:()=>{
    if (!state?.user.account) return
    dialog('Delete your account?', `<form id="delete-account" method="post" class="stack">
      <p>This permanently deletes <b>${esc(state.user.name)}</b>, every saved workspace, and all private database rows in this account. This cannot be undone.</p>
      ${state.neon ? '<p class="warn">Any rows already sent to the operator-managed Neon project will remain there after account deletion.</p>' : ''}
      <label>Current password<input name="password" type="password" autocomplete="current-password" required maxlength="128"></label>
      <div class="controls bottom">${button('close','Cancel')}<button class="btn danger">Permanently delete account</button></div></form>`)
  },
  logout:()=>confirm('End session?',state.user.demo ? '<p>You will lose access to this demo session.</p>' : '<p>You can sign in again on this device.</p>','Sign out',async()=>{
    await request('/api/logout',{})
    if (!state.user.account) {
      try { localStorage.removeItem('ix.workspace') } catch {}
    }
    sessions?.postMessage('changed')
    location.assign('/')
  })
}
document.addEventListener('click', e=>{
  const trigger = e.target.closest('[data-action]')
  const a = e.target.closest('a[href^="/app/"]')
  if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey && e.button === 0) {
    e.preventDefault()
    if (!pending) go(a.pathname.split('/')[2], a.search)
  } else if (trigger) {
    const name = trigger.dataset.action
    if (pending && name !== 'close') return
    guard(() => actions[name] ? actions[name](trigger) : views[route()]?.action?.(context(), name, trigger))
  }
})
document.addEventListener('submit', e=>{
  e.preventDefault()
  if (pending) return
  const form = e.target
  if (!form.reportValidity()) return
  const data = Object.fromEntries(new FormData(form))
  guard(async () => {
    if (hosted && form.id === 'hosted-auth') return authenticate(form,data)
    if (hosted && form.id === 'delete-account' && state?.user.account) {
      busy(true)
      try {
        await send('/api/delete-account', {password:data.password,confirm:true})
        form.reset()
        sessions?.postMessage('changed')
        location.replace('/')
      } catch (e) { feedback(e.message,true) }
      finally { busy(false) }
      return
    }
    if (form.id === 'login') {
      await request('/api/login',data)
      return load('')
    }
    if (form.id === 'new-workspace') return act('workspace',data)
    return views[route()]?.submit?.(context(), form, data)
  })
})
document.addEventListener('keydown', e=>{
  if (!state) return
  if (e.key === 'Escape') $('#layout')?.classList.remove('show-nav')
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k' && !pending) { e.preventDefault(); palette() }
  if (e.target.matches('#results a') && ['ArrowUp','ArrowDown'].includes(e.key)) {
    e.preventDefault()
    if (e.key === 'ArrowUp') (e.target.previousElementSibling || $('#query')).focus()
    else e.target.nextElementSibling?.focus()
  }
})
modal.addEventListener('click',e=>{ if(e.target === modal && !pending) modal.close() })
modal.addEventListener('close',()=>{ if (!modal.open) $('#hosted-auth, #delete-account')?.remove() })
window.addEventListener('popstate',()=>{ modal.close(); paint() })
if (/^\/app\/?$/.test(location.pathname)) history.replaceState({}, '', '/app/dashboard')
load()

// Poll read-heavy views only. A later user action always wins over an earlier response.
if (!hosted) setInterval(async()=>{
  if (!state || pending || document.hidden || modal.open || !['dashboard','monitoring','audit','drift'].includes(route())) return
  if (document.activeElement?.matches('input,select,textarea')) return
  const seq=++sequence, page=route()
  try {
    const result = await request(address('/api/state'))
    if (seq!==sequence || page!==route() || modal.open || document.activeElement?.matches('input,select,textarea')) return
    if (result.audit[0]?.id !== state.audit[0]?.id || result.executions[0]?.id !== state.executions[0]?.id) {
      state=result
      paint()
    }
  } catch (e) {
    if (seq!==sequence) return
    if (e.code===401) signIn()
    else feedback('Live updates paused. Retrying in five seconds.',true)
  }
},5000)
