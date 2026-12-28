// Run against a disposable demo server. See docs/workspace.md.
const assert = require('node:assert/strict')
const {chromium} = require('playwright')
const base = 'http://127.0.0.1:' + (process.env.PORT || 8765)
const pages = ['dashboard','connectors','discovery','mapping','transformations','adapters',
               'sandbox','deployments','monitoring','drift','repairs','audit','evaluations']

async function check(browser, width, height) {
  const p = await browser.newPage({viewport:{width,height},isMobile:true,hasTouch:true,reducedMotion:'reduce'})
  p.setDefaultTimeout(4500)
  const errors = []
  p.on('pageerror',e=>errors.push(e.message))
  const el = selector=>p.locator(selector)
  const click = selector=>el(selector).first().click()
  const ready = async()=>{
    await el('#content h1').waitFor()
    await el('body:not(.busy)').waitFor()
  }
  const shot = async name=>{
    if (process.env.IX_SHOTS) await p.screenshot({path:process.env.IX_SHOTS+'/workspace-'+width+'-'+name+'.png'})
  }
  const go = async path=>{
    await p.goto(base+'/app/'+path)
    await ready()
    const bounds = await p.evaluate(()=>[innerWidth,document.documentElement.scrollWidth])
    assert.deepEqual(bounds,[width,width],path+' exceeds viewport: '+bounds.join(' / '))
  }
  const action = async (selector,expected=true)=>{
    const response = p.waitForResponse(r=>r.url().startsWith(base+'/api/action'))
    await click(selector)
    const result = await response
    assert.equal(result.ok(),expected,(await result.text()).slice(0,125))
    await el('body:not(.busy)').waitFor()
  }
  try {
    await go('dashboard')
    await p.evaluate(()=>localStorage.setItem('ix.workspace','expired-workspace'))
    for (const path of pages) {
      await go(path)
      if (['dashboard','mapping','discovery','transformations'].includes(path)) await shot(path)
    }
    await action('[data-action=benchmark]')
    await el('text=Semantic + validation').waitFor()
    await click('#bar [data-action=menu]')
    await click('nav [href="/app/connectors"]')
    await click('[data-action=new]')
    await el('[name=name]').fill('New clients')
    await el('[name=kind]').selectOption('csv')
    await el('[name=data]').fill('customer_id,customer_name\n12,Ada')
    await action('#connect .primary')
    await el('text=New clients').waitFor()
    await shot('connectors')
    await action('tr:has-text("New clients") [data-action=testConnector]')
    await click('tr:has-text("New clients") [data-action=details]')
    await click('[data-action=toggleConnector]')
    await action('#confirm')
    await el('tr:has-text("New clients") .status.bad').waitFor()
    await click('tr:has-text("New clients") [data-action=details]')
    await action('[data-action=toggleConnector]')
    await el('tr:has-text("New clients") .status.good').waitFor()
    await click('[data-action=new]')
    await el('[name=name]').fill('Updates')
    await el('[name=kind]').selectOption('webhook')
    await action('#connect .primary')
    for (let attempt=0;attempt<2;attempt++) {
      await click('tr:has-text("Updates") [data-action=details]')
      await click('[data-action=webhook]')
      await el('[name=eventId]').fill('local-event-01')
      await action('#webhook .primary')
    }
    assert.match(await el('#feedback').innerText(),/duplicate/i)
    await p.keyboard.press('Control+k')
    await el('#query').fill('New clients')
    await p.keyboard.press('ArrowDown')
    await p.keyboard.press('Enter')
    assert.equal(await el('#schema0 option:checked').innerText(),'New clients')
    await click('[data-action=field]')
    await el('#modal pre').waitFor()
    await p.keyboard.press('Escape')
    await click('#bar [data-action=search]')
    await el('#query').fill('fullName')
    await p.keyboard.press('Enter')
    await el('#rule-edit').waitFor()
    await shot('edit')
    await el('[name=op]').selectOption('trim')
    await click('#rule-edit .primary')
    await action('[data-action=save]')
    await el('text=Mapping v2').first().waitFor()
    await click('[data-action=history]')
    await el('#versions table').waitFor()
    await p.keyboard.press('Escape')
    await click('#bar [data-action=menu]')
    await click('.team')
    await click('[data-action=create]')
    await el('[name=name]').fill('Finance team')
    await el('[name=industry]').selectOption('finance')
    await action('#new-workspace .primary')
    await el('#modal a[href="/app/mapping"]').last().click()
    await el('text=Payment ledger').first().waitFor()
    assert.deepEqual(errors,[])
    console.log(width+'px: 13 routes, benchmark, connectors, webhook deduplication, palette, edits and onboarding passed')
  } catch (e) {
    await shot('failed')
    console.error(errors,await el('#dialog-feedback,#feedback').allTextContents())
    throw e
  } finally { await p.close() }
}
;(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PW_BROWSER || undefined})
  try { await check(browser,390,844); await check(browser,820,1024) }
  finally {await browser.close()}
})().catch(e=>{ console.error(e); process.exitCode=1 })
