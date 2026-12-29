const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')

;(async () => {
  const {unpack,similarities} = await import('../web/matcher.js')
  const file = ext => fs.readFileSync(path.join(__dirname,'../web/models/potion-v1.'+ext))
  const raw = file('bin')
  const data = unpack(JSON.parse(file('json')),raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.length))
  const fields = names => names.split(' ').map(name=>({name}))
  const scores = similarities(fields('vehicle salary customer_id'),fields('wage car customerId'),data)
  assert.ok(scores[0][1] >= 55 && scores[0][0]<40)
  assert.ok(scores[1][0] >= 55 && scores[1][1]<40)
  assert.equal(scores[2][2],100)
  assert.equal(similarities([{name:'salary',sensitive:true}],fields('salary'),data)[0][0],0)
  const {endpoint,sample,examples} = await import('../web/public-source.js')
  for (const url of ['http://sample.org','https://127.0.0.1','https://test.local','https://db.example.org?a=b',
      'https://token@sample.org','https://sample.org:8080','https://demo.org/a/../b','https://internal']) {
    assert.throws(()=>endpoint(url))
  }
  const source = {kind:'postgrest',endpoint:'https://data.example.org/orders'}
  let record
  global.fetch = async (url,opts)=>{
    assert.equal(opts.credentials,'omit')
    assert.equal(opts.redirect,'error')
    assert.equal(opts.referrerPolicy,'no-referrer')
    assert.equal(url,'https://data.example.org/orders?limit=100')
    return Response.json(record)
  }
  record=[{order:123}]
  assert.equal(await sample(source),JSON.stringify(record))
  for (const bad of [[{field:'x'.repeat(530000)}],[],[{password:'test'}],[{record:'postgres://example.org'}],Array(201).fill({a:1})]) {
    record=bad
    await assert.rejects(sample(source))
  }
  global.fetch=async url=>{ assert.equal(url,'/api/examples/network'); return Response.json([{epoch_no:2}]) }
  assert.equal(await sample({kind:'postgrest',endpoint:examples.postgrest.url}),'[{"epoch_no":2}]')
  console.log('Browser model and public source checks passed.')
})().catch(error=>{console.error(error);process.exitCode=1})
