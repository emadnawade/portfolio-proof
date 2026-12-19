// Run: node --test tests/test_wellbeing.js
const test=require('node:test'),assert=require('node:assert/strict');
const W=require('../web/wellbeing-core.js');
const day='2026-11-26';
const task=(o={})=>({title:'t',status:'todo',priority:'med',assignee:'',due:'',...o});
const many=(n,o)=>Array.from({length:n},()=>task(o));
const ids=s=>s.map(x=>x.id);

test('an empty workspace has no signals and a clear sky',()=>{
  assert.deepEqual(W.workSignals({today:day}),[]);
  assert.equal(W.weather([],[]),'clear');
});

test('overdue, load and urgency are detected; done and fix tasks do not count',()=>{
  const tasks=[...many(10,{due:'2026-11-01',priority:'high'}),...many(20,{status:'done'})];
  const s=W.workSignals({tasks,today:day});
  assert.deepEqual(ids(s),['overdue','load','urgent','solo']);
  assert.equal(s[0].level,'high');
  const fixes=many(30,{title:W.FIX_MARK+'Rebalance'});
  assert.deepEqual(W.workSignals({tasks:fixes,today:day}),[]);
});

test('a task due today is not overdue',()=>{
  assert.ok(!ids(W.workSignals({tasks:many(6,{due:day}),today:day})).includes('overdue'));
});

test('lopsided and unowned work need at least two people',()=>{
  const tasks=[...many(5,{assignee:'Ana'}),task({assignee:'Bo'}),...many(4)];
  const team=[{name:'Ana'},{name:'Bo'}];
  assert.deepEqual(ids(W.workSignals({tasks,team,today:day})),['uneven','unowned']);
  assert.ok(!ids(W.workSignals({tasks,team:[team[0]],today:day})).some(i=>i==='uneven'||i==='unowned'));
});

test('lopsided signal never names the person',()=>{
  const s=W.workSignals({tasks:many(6,{assignee:'Ana'}),team:[{name:'Ana'},{name:'Bo'}],today:day});
  assert.ok(!JSON.stringify(s).includes('Ana'));
});

test('runway: none without burn, watch under 6 months, high under 3',()=>{
  const run=f=>W.workSignals({funding:f,today:day}).find(s=>s.id==='runway');
  assert.equal(run({cash:0,burn:0}),undefined);
  assert.equal(run({cash:60000,burn:10000}),undefined);
  assert.equal(run({cash:50000,burn:10000}).level,'watch');
  assert.equal(run({cash:20000,burn:10000}).level,'high');
});

test('founder check thresholds',()=>{
  assert.deepEqual(W.founderCheck(40,0,4),[]);
  assert.equal(W.founderCheck(55,0,4)[0].level,'high');
  assert.equal(W.founderCheck(50,0,4)[0].level,'watch');
  assert.deepEqual(W.founderCheck(48,2,2),[]);
  assert.deepEqual(W.founderCheck(40,5,1).map(f=>[f.key,f.level]),[['sleep','high'],['recovery','watch']]);
  for(const bad of [[-1,0,0],[200,0,0],[40,8,0],[40,0,15],[NaN,0,0],['40',0,0]])assert.throws(()=>W.founderCheck(...bad),RangeError);
});

test('register: 16 areas, unsure counts as present, serious hazards are never low',()=>{
  assert.equal(W.HAZARDS.length,16);
  const r=W.register({bullying:{present:'unsure',likelihood:1},job_demands:{present:'yes',likelihood:5},reward:{present:'no',likelihood:5},junk:{present:'yes'}});
  assert.deepEqual(r.map(x=>[x.id,x.band]),[['job_demands','high'],['bullying','high'],['reward','low']]);
});

test('sky: one watch is cloudy; a high or three signals is heavy',()=>{
  assert.equal(W.weather([{level:'watch'}],[]),'cloudy');
  assert.equal(W.weather([{level:'watch'}],[{level:'high'}]),'heavy');
  assert.equal(W.weather([{level:'watch'},{level:'watch'},{level:'watch'}]),'heavy');
});

test('activity is optional; under 150 minutes is a watch',()=>{
  assert.deepEqual(W.founderCheck(40,0,4),[]);
  assert.deepEqual(W.founderCheck(40,0,4,null),[]);
  assert.deepEqual(W.founderCheck(40,0,4,150),[]);
  assert.deepEqual(W.founderCheck(40,0,4,0).map(f=>[f.key,f.level]),[['movement','watch']]);
  for(const bad of [-1,20000,NaN,'90'])assert.throws(()=>W.founderCheck(40,0,4,bad),RangeError);
});

test('every evidence claim is graded, and non-design claims carry a source link',()=>{
  for(const e of W.EVIDENCE){
    assert.ok(W.GRADES[e.grade],e.feature);
    if(e.grade==='ours')assert.ok(!e.url,e.feature);
    else assert.ok(e.source&&e.url.startsWith('https://'),e.feature);
  }
  assert.ok(W.LIMITS.some(l=>l.includes('ADHD')));
});

test('close the day lists overdue high-priority work first, never done work',()=>{
  const tasks=[task({title:'low'}),task({title:'done',status:'done',priority:'high'}),task({title:'high',priority:'high'}),
    task({title:'late',due:'2026-11-01'}),task({title:'late-high',due:'2026-11-02',priority:'high'})];
  assert.deepEqual(W.unfinished(tasks,day).map(t=>t.title),['late-high','late','high']);
  assert.deepEqual(W.unfinished([],day),[]);
});
