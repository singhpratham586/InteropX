// Only public, credential-free endpoints. No URLs are proxied by the server.
// The single fixed Koios sample uses our cached endpoint because its public tier restricts CORS.
export const examples = {
  public_rest: {name:'Demo customers', url:'https://jsonplaceholder.typicode.com/users'},
  postgrest: {name:'Cardano network tip', url:'https://api.koios.rest/api/v1/tip'}
}
const reserved = new Set('arpa corp example home internal intranet invalid lan local localdomain localhost onion private test'.split(' '))
export function endpoint(value) {
  const match = /^https:\/\/([a-zA-Z0-9.-]+)(\/[a-zA-Z0-9._~/-]*)?$/.exec(value)
  const host = match?.[1].toLowerCase()
  const labels = host?.split('.')
  if (!host || host.length>253 || value.length>500 || labels.length<2 ||
      reserved.has(labels.at(-1)) || !/^[a-z]{2,63}$/.test(labels.at(-1)) ||
      labels.some(p=>!(/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(p))) ||
      match[2]?.split('/').some(p=>p==='.' || p==='..'))
    throw new Error('Enter a public HTTPS domain and path. Omit credentials, query strings, ports and fragments.')
  return 'https://'+host+(match[2]||'')
}

async function bounded(response) {
  const reader = response.body.getReader()
  const decode = new TextDecoder('utf-8',{fatal:true})
  let size=0, text=''
  try {
    while (true) {
      const {value,done} = await reader.read()
      if (done) return text+decode.decode()
      size += value.length
      if (size>524288) throw new Error('Choose a smaller source. The sample limit is 512 KiB.')
      text += decode.decode(value,{stream:true})
    }
  } finally { await reader.cancel().catch(()=>{}) }
}

function check(data, depth=0) {
  if (depth>8) throw new Error('The sample is too deeply nested.')
  if (data && typeof data==='object') {
    for (const [key,value] of Object.entries(data)) {
      if (/password|passwd|authorization|secret|token|api.?key|private.?key|credential|cookie|^dsn$|connection.?string|^bearer$|^key$/i.test(key))
        throw new Error('Remove credential fields from the source before connecting.')
      check(value,depth+1)
    }
  } else if (typeof data==='string' && /\b(?:postgres(?:ql)?:\/\/|bearer\s+|host=\S+\s+dbname=|sb_secret_)/i.test(data)) {
    throw new Error('Connection strings and access tokens cannot be imported.')
  }
}

export async function sample(source) {
  const url = endpoint(source.endpoint)
  const pg = source.kind==='postgrest'
  let target = url
  if (pg) target = url===examples.postgrest.url ? '/api/examples/network' : url+'?limit=100'
  const controller = new AbortController()
  const timer = setTimeout(()=>controller.abort(),12000)
  try {
    const response = await fetch(target,{
      signal:controller.signal, mode:'cors', credentials:'omit', redirect:'error',
      referrerPolicy:'no-referrer', cache:'no-store', headers:{Accept:'application/json'}
    })
    if (!response.ok) throw new Error('Source returned HTTP '+response.status+'. Check public read access.')
    if (!/\bjson\b/i.test(response.headers.get('content-type')||''))
      throw new Error('This URL must return JSON. Choose a public records endpoint.')
    const text = await bounded(response)
    const data = JSON.parse(text)
    const rows = Array.isArray(data) ? data : [data]
    if (!rows.length || rows.length>200 || rows.some(row=>!row || typeof row!=='object' || Array.isArray(row)))
      throw new Error('Choose a JSON object or an array of 1–200 public records.')
    check(rows)
    // Retain the original numeric tokens for duplicate-key and precision validation on the server.
    return text
  } catch(e) {
    if (controller.signal.aborted) throw new Error('The source took too long to respond. Try again.')
    if (e instanceof SyntaxError) throw new Error('This source returned invalid JSON.')
    if (e instanceof TypeError) throw new Error('Could not read this source. It must allow browser access (CORS) without sign-in or redirects.')
    throw e
  } finally { clearTimeout(timer) }
}
