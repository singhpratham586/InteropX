// MinishLab potion-base-2M, WordPiece + mean pooling over quantized static embeddings.
// See /models/LICENSE.txt and tools/pack_matcher.py for attribution and export details.
const width = 64
const size = 29528
let pendingModel

export function unpack(tokens, bytes) {
  if (tokens.length !== size || bytes.byteLength !== size * (width + 4)) throw new Error('Invalid model files')
  const vocab = new Map(tokens.map((word,i)=>[word,i]))
  const scales = new Float32Array(bytes,0,size)
  const weights = new Int8Array(bytes,size*4)
  return {vocab,scales,weights}
}

async function readFile(ext) {
  const r = await fetch('/models/potion-v1.' + ext, {signal:AbortSignal.timeout(20000)})
  if (!r.ok) throw new Error('Model unavailable')
  return ext === 'json' ? r.json() : r.arrayBuffer()
}
function model() {
  if (!pendingModel) {
    pendingModel = Promise.all([readFile('json'),readFile('bin')])
      .then(([tokens,bytes])=>unpack(tokens,bytes))
      .catch(e=>{ pendingModel=undefined; throw e })
  }
  return pendingModel
}

function pieces(word, vocab) {
  if (word.length > 100) return []
  const result = []
  for (let start=0; start<word.length;) {
    let end=word.length, id
    while (end>start) {
      id = vocab.get((start ? '##' : '') + word.slice(start,end))
      if (id !== undefined) break
      end--
    }
    if (id === undefined) return []
    result.push(id)
    start=end
  }
  return result
}

function embed(name,{vocab,scales,weights}) {
  // Separate API identifiers before BERT-style lowercasing and accent removal.
  const words = name.slice(0,300).replace(/([A-Z]+)([A-Z][a-z])/g,'$1 $2')
    .replace(/([a-z0-9])([A-Z])/g,'$1 $2').normalize('NFD')
    .replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu) || []
  const vec = new Float32Array(width)
  for (const word of words) {
    for (const id of pieces(word,vocab)) {
      for (let d=0;d<width;d++) vec[d] += weights[id*width+d]*scales[id]
    }
  }
  const norm = Math.hypot(...vec)
  if (norm) for (let d=0;d<width;d++) vec[d] /= norm
  return vec
}

export function similarities(source, target, data) {
  const encode = field => field.sensitive ? new Float32Array(width) : embed(field.name,data)
  const left = source.map(encode)
  return target.map(encode).map(b=>left.map(a=>{
    let dot=0
    for (let d=0;d<width;d++) dot += a[d]*b[d]
    return Math.max(0,Math.min(100,Math.round(100*dot)))
  }))
}

export async function match(source, target) {
  if (!source.length || !target.length || Math.max(source.length,target.length)>200)
    throw new Error('Schema outside the on-device field limit')
  return similarities(source,target,await model())
}
