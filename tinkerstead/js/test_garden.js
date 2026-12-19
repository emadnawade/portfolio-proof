// Run: node --test tests/test_garden.js
const test=require('node:test'),assert=require('node:assert/strict');
const G=require('../web/garden-core.js');
const day='2026-11-26';

test('three different things make one full bloom, once',()=>{
  const g=G.empty();
  assert.deepEqual(G.add(g,day,'work','Sprint').opened,['do']);
  assert.deepEqual(G.add(g,day,'rest','Break').opened,['rest']);
  const r=G.add(g,day,'close','Plan');
  assert.deepEqual([r.opened,r.bloomed,r.planted],[['close'],true,2]);   // the close flower and the bloom
  assert.equal(G.add(g,day,'close','Plan').bloomed,false);
  assert.deepEqual(G.flowers(g).map(f=>f.type),['work','rest','close','bloom']);
});

test('work past the daily number grows nothing more',()=>{
  const g=G.empty();
  const planted=Array.from({length:12},()=>G.add(g,day,'work','x').planted);
  assert.equal(planted.reduce((a,b)=>a+b,0),G.WORK_FLOWERS_PER_DAY);
  assert.equal(G.stats(g).flowers,G.WORK_FLOWERS_PER_DAY);
  assert.equal(G.add(g,'2026-11-27','work','x').planted,1);
});

test('a day off blooms on its own, and old flowers never go away',()=>{
  const g=G.empty();
  G.add(g,'2026-11-01','work','x');
  const r=G.add(g,'2026-11-20','off','Day off');
  assert.deepEqual([r.opened,r.bloomed],[['do','rest','close'],true]);
  assert.deepEqual(G.flowers(g).map(f=>f.type),['work','blossom']);
  assert.deepEqual(G.stats(g),{flowers:2,blooms:1,days:2});
  assert.throws(()=>G.add(g,day,'jackpot'),RangeError);
});

test('quest changes become garden events; first load counts nothing',()=>{
  const q=(o={})=>({sprints_done:0,rested_today:[],quests:[{done:0}],...o});
  assert.deepEqual(G.diffQuest(null,q({sprints_done:9,rested_today:['break']})),[]);
  assert.deepEqual(G.diffQuest(q(),q({sprints_done:1,quests:[{done:1}]})).map(e=>e.kind),['work','work']);
  assert.deepEqual(G.diffQuest(q({rested_today:['break']}),q({rested_today:['break','ontime','dayoff']})).map(e=>e.kind),['close','off']);
  assert.deepEqual(G.diffQuest(q({sprints_done:2,quests:[{done:4}]}),q({sprints_done:2})),[]);   // a quest reset
});

test('the sky follows the clock: light by day, warm at sunset, dark at night',()=>{
  assert.deepEqual(G.skyAt(12),{night:0,warm:0});
  assert.ok(G.skyAt(18.25).warm===1&&G.skyAt(18.25).night>0&&G.skyAt(18.25).night<.65);
  assert.equal(G.skyAt(23).night,.65);
  assert.equal(G.skyAt(2).night,.65);
  for(let h=0;h<24;h+=.25){const s=G.skyAt(h);assert.ok(s.night>=0&&s.night<=.65&&s.warm>=0&&s.warm<=1,String(h))}
});
