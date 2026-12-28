const assert = require('node:assert/strict')
;(async () => {
  const {recordJSON} = await import('../web/app-ui.js')
  assert.equal(recordJSON('{"id":9007199254740991}').id, Number.MAX_SAFE_INTEGER)
  assert.deepEqual(recordJSON('[0.5, -100, 1.125e-6]'),[.5,-100,.000001125])
  for (const raw of ['9007199254740993','1e800','1e-800','1.1234567890123456']) {
    assert.throws(() => recordJSON('{"amount":'+raw+'}'),/Quote large/)
    assert.equal(recordJSON(JSON.stringify({amount:raw})).amount, raw)
  }
  assert.equal(recordJSON(JSON.stringify('a "99999999999999999" value')), 'a "99999999999999999" value')
  console.log('JSON editor precision checks passed.')
})().catch(error => { console.error(error); process.exitCode=1 })
