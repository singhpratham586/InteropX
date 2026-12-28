// Trusted templates compose HTML. Escape every value that originates in a schema, record or API response.
export const esc = (value = '') => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]))
export const json = data => esc(JSON.stringify(data, null, 2))
export const pretty = s => String(s || '').replaceAll('_', ' ').replace(/^\w/, c => c.toUpperCase())
export const $ = (selector, root = document) => root.querySelector(selector)
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)]
export const time = t => t ? new Date(typeof t === 'number' && t < 1e12 ? t * 1000 : t).toLocaleString([], {
  month:'short', day:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit'
}) : '—'

const glyphs = {
  dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  connectors:'m9 14 6-6 M7 8 4 11a6 6 0 0 0 9 9l3-3 M8 7l3-3a6 6 0 0 1 9 9l-3 3',
  discovery:'M3 5a7 2.8 0 1 1 14 0a7 2.8 0 1 1-14 0v13q1 3 7 3 M17 5v4 M3 11Q4 14 9 14 M12 15a4 4 0 1 1 8 0a4 4 0 1 1-8 0 M19 18l3 3',
  mapping:'M3 4h5v5H3z M16 15h5v5h-5z M8 6.5q4 0 4 5.5t4 5.5 M16 6.5h5 M3 17.5h5',
  transformations:'M3 7h4q3 0 5 5t5 5h4l-3-3m3 3-3 3 M3 17h4q2 0 3-2 M14 9q1-2 3-2h4l-3-3m3 3-3 3',
  adapters:'m7 6-5 6 5 6 M17 6l5 6-5 6 M14 3l-4 18',
  sandbox:'M9 3h6 M10 3v6L3 19q-1 2 2 2h14q3 0 2-2L14 9V3 M7 14h10',
  deployments:'m3 12 9-5 9 5-9 5z M3 16l9 5 9-5 M3 8l9-5 9 5',
  monitoring:'M2 12h5l3-8 4 16 3-8h5',
  drift:'M6 17a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5 M6 7a2.5 2.5 0 1 0 0-5a2.5 2.5 0 1 0 0 5v10 M18 7a2.5 2.5 0 1 0 0-5a2.5 2.5 0 1 0 0 5q0 5-6 5t-6 5',
  repairs:'M21 7a6 6 0 0 1-8 7l-7 7a2.2 2.2 0 1 1-3-3l7-7a6 6 0 0 1 7-8l-4 4 4 4z',
  audit:'M6 3h9l4 4v14H5V3h1 M14 3v5h5 M9 12h6 M9 16h4',
  evaluations:'M4 20V9 M10 20V4 M16 20v-7 M22 20H2',
  search:'M3 10a7 7 0 1 0 14 0a7 7 0 1 0-14 0 M15 15l6 6',
  switch:'m7 9 5-5 5 5 M7 15l5 5 5-5',
  down:'m6 9 6 6 6-6', next:'m9 6 6 6-6 6', back:'m15 6-6 6 6 6',
  menu:'M3 5h18 M3 12h18 M3 19h18', close:'M5 5l14 14 M5 19 19 5',
  plus:'M4 12h16 M12 4v16', check:'M4 12l5 5L20 6',
  refresh:'M20 9a8 8 0 1 0-1 8 M20 4v5h-5',
  lock:'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3',
  office:'M5 21V4l13-2v19 M2 21h20 M9 8h1m3 0h1 M9 12h1m3 0h1 M9 16h1m3 0h1',
  clock:'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0 M12 7v5l3 2',
  database:'M4 6a8 3 0 1 1 16 0a8 3 0 1 1-16 0V18a8 3 0 1 0 16 0V6 M4 12a8 3 0 1 0 16 0',
  play:'M6 4l13 8-13 8z', pause:'M8 5v14 M16 5v14',
  sparkle:'M10 4q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9 M19 2v6 M16 5h6',
  warn:'M12 3 2 20h20z M12 9v5 M12 17v.2',
  download:'M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5',
  signout:'M10 4H4v16h6 M10 12h11l-5 5m5-5-5-5',
  save:'M3 3h14l4 4v14H3z M8 3v6h8V3 M8 21v-7h8v7',
  guide:'M2 5q5-3 10 0 5-3 10 0v15q-5-3-10 0-5-3-10 0z M12 5v15',
  edit:'m4 16 13-13 4 4-13 13-5 1z M14 6l4 4',
  copy:'M8 8h12v13H8z M4 16V3h12',
}
export const icon = (name, size = 18) =>
  `<svg aria-hidden="true" class="glyph" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="${glyphs[name] || glyphs.dashboard}"/></svg>`
export const tabs = {
  dashboard: 'Command centre', connectors: 'Connectors', discovery: 'Schema discovery',
  mapping: 'Mapping studio', transformations: 'Transformations', adapters: 'Adapters',
  sandbox: 'Test sandbox', deployments: 'Deployments', monitoring: 'Monitoring',
  drift: 'Schema drift', repairs: 'Repairs', audit: 'Audit log', evaluations: 'Evaluation lab',
}
export const groups = [
  ['Overview', ['dashboard', 'connectors', 'discovery']],
  ['Build', ['mapping', 'transformations', 'adapters', 'sandbox']],
  ['Operate', ['deployments', 'monitoring', 'drift', 'repairs']],
  ['Governance', ['audit', 'evaluations']]
]
export const link = (route, title = tabs[route], glyph = route, css = '') =>
  `<a class="btn ${css}" href="/app/${route}">${glyph ? icon(glyph, 16) : ''}${esc(title)}</a>`
export const button = (action, title, glyph, css = '', attrs = '') =>
  `<button class="btn ${css}" type="button" data-action="${action}" ${attrs}>${glyph ? icon(glyph, 16) : ''}${esc(title)}</button>`
export const onlyIcon = (action, title, glyph, attrs = '') =>
  button(action, '', glyph, 'quiet square', `aria-label="${esc(title)}" title="${esc(title)}" ${attrs}`)
export const status = (text = '', tone) => {
  const state = String(text).toLowerCase()
  const kind = tone ?? (/inactive|invalid|break|reject|error|fail|unavailable|offline|incompat|dead/.test(state) ? 'bad'
    : /pending|suspend|partial|staged|review|retry|warn|drift/.test(state) ? 'warn'
    : /active|ready|approv|success|passed|validated|online|healthy|connected|resolved|complete|ok/.test(state) ? 'good' : '')
  return `<span class="status ${kind}">${esc(pretty(state))}</span>`
}
export const option = (value, label, selected) =>
  `<option value="${esc(value)}" ${String(value) === String(selected) ? 'selected' : ''}>${esc(label)}</option>`
export const head = (title, description, actions = '') =>
  `<header class="pagehead"><div><h1>${esc(title)}</h1><p>${esc(description)}</p></div><div class="controls">${actions}</div></header>`
export const panel = (title, body, controls = '', css = '') =>
  `<section class="panel ${css}"><header><h2>${esc(title)}</h2><div class="controls">${controls}</div></header>${body}</section>`
export const empty = (title, detail, actions = '', glyph = 'database') =>
  `<div class="empty">${icon(glyph, 30)}<h3>${esc(title)}</h3><p>${esc(detail)}</p>${actions}</div>`
export const table = (headings, rows) =>
  `<div class="table-wrap ${headings.length>=5?'responsive-table':''}"><table><thead><tr>${headings.map(h => `<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map((c,i) => `<td data-label="${esc(headings[i])}">${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`

// Check the original lexical form before JSON.parse rounds a user-entered number.
export function recordJSON(text) {
  const literals = /"(?:[^"\\]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[Ee][-+]?\d+)?/g
  for (const [token] of text.matchAll(literals)) {
    if (token.startsWith('"')) continue
    const number = Number(token)
    const significant = token.split(/[Ee]/)[0].replace(/\D/g,'').replace(/^0+|0+$/g,'')
    if (!Number.isFinite(number) || (Number.isInteger(number) && !Number.isSafeInteger(number)) ||
        (number === 0 && significant) || (/[.Ee]/.test(token) && significant.length > 15)) {
      throw new Error('Quote large identifiers and high-precision decimal values as JSON strings.')
    }
  }
  return JSON.parse(text)
}
