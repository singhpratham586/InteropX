import { esc, json, head, panel, table, button, link, time, status, empty, icon } from './app-ui.js'
import { pair } from './app-studio.js'

const propose = ()=>button('proposeRepair','Propose repair','sparkle','primary')
function action(ctx,name,el) {
  if (name==='simulateDrift') {
    const [a] = pair(ctx.s)
    return ctx.confirm('Simulate a breaking change?',`<p>Rename <code>${esc(a.fields[0].name)}</code> in ${esc(a.name)} and create a new source snapshot. Existing integrations may fail until you review and release a repair.</p>`,
      'Simulate change',()=>ctx.act(name))
  }
  if (name==='proposeRepair') return ctx.act(name,{},'repairs')
  if (name==='applyRepair') return ctx.confirm('Accept proposed repair?',`<p>This saves a new mapping revision. Generate, test and approve a new adapter to update your deployment. Any unsaved mapping edits will be replaced.</p>`,'Save repair',()=>ctx.act(name,{},'adapters'))
  if (name==='regression') ctx.dialog('Regression result',`<pre>${json(ctx.s.repair.tests.cases[+el.dataset.index])}</pre>`,'wide')
  if (name==='benchmark') return ctx.act(name)
}
export const drift = {
  render({s}) {
    const [a] = pair(s)
    const simulate = a.simulated && !a.writable && !s.drift.length
    const events = s.audit.filter(e=>['drift','proposeRepair','applyRepair'].includes(e.action))
    return head('Schema drift','Compare the mapped source contract with the latest discovered snapshot.',
      link('discovery','Compare schemas','discovery')+(simulate?button('simulateDrift','Simulate drift','drift','primary'):''))
      + panel(a.name+' · v'+s.mappingHistory[0].sourceVersion+' to v'+a.version,
        s.drift.length ? table(['Field','Change','Severity','Details'],s.drift.map(d=>[
          `<code>${esc(d.field)}</code>`,esc(d.kind),status(d.severity),esc(d.detail)
        ])) : empty('No pending changes',simulate?'Simulate a field rename to see how existing mappings are affected.':'The mapping matches the current source snapshot.','','check'),
        s.drift.length ? s.repair ? link('repairs','Review proposal','repairs','primary') : propose() : '')
      + (s.drift.length ? panel('Impact at detection',table(['Affected adapter','State','Target field','Transformation'],
        s.drift.flatMap(d=>d.affected?.length ? d.affected.map(item=>['v'+item.version,status(item.status),esc(item.target),esc(item.op)]) : [['No matching adapter','—',esc(s.mappings.find(r=>r.source===d.field)?.target||'—'),'—']]))) : '')
      + (events.length ? panel('Change history',table(['Time','Action','Details'],events.slice(0,20).map(e=>[time(e.time),esc(e.action),esc(e.detail)]))) : '')
  },action
}
export const repairs = {
  render({s}) {
    const r = s.repair
    const title = head('Repairs','Inspect proposed changes and regression evidence before creating a new mapping.',link('drift'))
    if (!r) return title + panel('Repair queue',s.drift.length ? empty('Source contract changed',s.drift.map(d=>d.detail).join('. '),propose(),'warn')
      : empty('No repairs waiting','Compare the current source schema or simulate a contract change.',link('drift','Open schema drift','drift'),'check'))
    const before = target=>s.mappings.find(rule=>rule.target===target)?.source
    return title + `<div class="banner">${icon('repairs')}<div>${esc(r.detail)}</div>
      ${button('applyRepair','Accept repair','check','primary',r.tests.passed?'':'disabled')}</div>`
      + panel('Proposed field changes',table(['Current source','Proposed source','Target','Operation'],r.mappings.map(m=>[
        esc(before(m.target)||'—'),`<code class="${before(m.target)!==m.source?'ok':''}">${esc(m.source)}</code>`,esc(m.target),esc(m.op)
      ])))
      + panel('Regression suite',table(['Test','Result','Error','Time',''],r.tests.cases.map((c,i)=>[
        esc(c.name),status(c.passed?'passed':'failed'),esc(c.error||'—'),c.ms+' ms',button('regression','Inspect','search','small',`data-index="${i}"`)
      ])),status(r.tests.passed?'passed':'failed'))
  },action
}
export const evaluations = {
  render({s}) {
    const b = s.benchmark
    const title = head('Evaluation lab','Compare deterministic baselines against the local semantic mapping pipeline.',button('benchmark','Run benchmark','play','primary'))
    if (!b) return title+panel('Benchmark results',empty('No benchmark run yet','Measure the local pipeline against labelled synthetic schema pairs and drift cases. No paid model calls are made.','','evaluations'))
    const d=b.drift
    return title + panel('Mapping results',table(['Method','Accuracy','Coverage','Unsupported','Transformations','Mean time'],
      b.rows.map(r=>[esc(r.method),r.accuracy+'%',r.coverage+'%',r.unsupported+'%',r.transformation+'%',r.ms+' ms'])),
      `<span class="muted">${b.total} synthetic tasks</span>`)
      + `<div class="split">${panel('Schema drift',table(['Measure','Result'],[
        ['Detected',d.detected+' / '+d.total],['Correct classification',d.correct+' / '+d.total],['Critical changes detected',d.criticalDetected+' / '+d.critical]
      ]))}${panel('Execution checks',table(['Measure','Result'],[
        ['Replays passed',b.replay.passed+' / '+b.replay.total],['Duplicate blocked',b.replay.duplicateBlocked?'Yes':'No'],['Provider',esc(b.provider)],['Model usage',b.tokens+' tokens · $'+b.cost]
      ]))}</div>`
      + panel('Methodology','<div class="pad stack"><p>Each strategy sees the same synthetic tasks. Accuracy compares its proposal with the reference answer. Coverage counts assignable required targets with a proposal. Unsupported proposals and incorrect conversions are measured separately.</p><p>Timing reflects this local run. The semantic matcher uses rules and metadata. The results measure that implementation on synthetic data only.</p></div>')
  },action
}
