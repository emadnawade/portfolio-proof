const test=require('node:test');
const assert=require('node:assert');
const fs=require('node:fs');
const path=require('node:path');
const I=require('../web/ideas-core.js');

const DAY='2026-11-26';
const withIdea=()=>{const box=I.empty();I.plant(box,'Rota tool for clinics',DAY);return[box,box.ideas[0].id]};

test('one question per day, the same all day, a new one tomorrow',()=>{
  assert.strictEqual(I.sparkFor(DAY),I.sparkFor(DAY));
  assert.notStrictEqual(I.sparkFor(DAY),I.sparkFor('2026-11-27'));
  assert.throws(()=>I.sparkFor('nonsense'),RangeError);
});

test('an idea round strips bullets and skips repeats',()=>{
  const box=I.empty();
  assert.strictEqual(I.plant(box,'- one\n2. two\n\n• ONE\n3D printing for dentists',DAY),3);
  assert.deepStrictEqual(box.ideas.map(i=>i.text),['one','two','3D printing for dentists']);
  assert.strictEqual(I.plant(box,'Two\nthree',DAY),1);
});

test('seeds are ready to pick only after a night',()=>{
  const [box]=withIdea();
  assert.strictEqual(I.ripe(box,DAY).length,0);
  assert.strictEqual(I.ripe(box,'2026-11-27').length,1);
});

test('you cannot ask people before writing the test, or move the pass mark after',()=>{
  const [box,id]=withIdea();
  assert.throws(()=>I.addTalk(box,id,{note:'liked it',yes:true},DAY),/Write the test first/);
  assert.throws(()=>I.setTest(box,id,{who:'managers',signal:'book a call',need:6,of:5}),/pass mark/);
  I.setTest(box,id,{who:'managers',signal:'book a call',need:3,of:5});
  I.addTalk(box,id,{note:'no time',yes:false},DAY);
  assert.throws(()=>I.setTest(box,id,{who:'managers',signal:'nod',need:1,of:5}),/new round/);
});

test('an idea grows only as it is tested, and keeping needs a pass',()=>{
  const [box,id]=withIdea(),idea=box.ideas[0];
  assert.strictEqual(I.stage(idea),'seed');
  I.setTest(box,id,{who:'managers',signal:'book a call',need:2,of:3});
  assert.strictEqual(I.stage(idea),'sprout');
  I.addTalk(box,id,{note:'booked',yes:true},DAY);
  assert.strictEqual(I.stage(idea),'sapling');
  assert.throws(()=>I.judge(box,id,'keep'),/not passed/);
  assert.strictEqual(I.addTalk(box,id,{note:'booked too',yes:true},DAY).ready,true);
  assert.throws(()=>I.addTalk(box,id,{note:'extra',yes:false},DAY),/already decided/);
  I.judge(box,id,'keep');
  assert.strictEqual(I.stage(idea),'tree');
});

test('a round that can no longer pass is decided early and can be redone or composted',()=>{
  const [box,id]=withIdea(),idea=box.ideas[0];
  I.setTest(box,id,{who:'managers',signal:'pay',need:3,of:3});
  const t=I.addTalk(box,id,{note:'not now',yes:false},DAY);
  assert.deepStrictEqual([t.ready,t.met],[true,false]);
  I.judge(box,id,'retest');
  assert.strictEqual(idea.rounds.length,1);
  assert.strictEqual(I.stage(idea),'sprout');
  I.judge(box,id,'compost');
  assert.strictEqual(I.stage(idea),'compost');
  assert.throws(()=>I.judge(box,id,'compost'),/already closed/);
});

test('a North Star needs the obstacle and the plan, not just the wish',()=>{
  const box=I.empty();
  assert.throws(()=>I.setStar(box,{wish:'10 clinics',outcome:'hire',obstacle:'',plan:''}),/all four/);
  I.setStar(box,{wish:'10 clinics',outcome:'hire',obstacle:'fear of pricing',plan:'send it anyway'});
  assert.strictEqual(box.star.wish,'10 clinics');
});

test('every research claim has a source link',()=>{
  for(const e of I.EVIDENCE)assert.ok(e.feature&&e.says&&e.source&&/^https:\/\//.test(e.url),e.feature);
});

/* WCAG 2.1 contrast: normal text needs at least 4.5:1 */
test('Clear Morning text colours are readable',()=>{
  const css=fs.readFileSync(path.join(__dirname,'..','web','world.css'),'utf8');
  const block=css.match(/body\[data-theme=morning\]\{([^}]*)\}/)[1];
  const v=Object.fromEntries([...block.matchAll(/--([\w-]+):([^;]+)/g)].map(m=>[m[1],m[2].trim()]));
  const rgb=c=>c.startsWith('#')?[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)):c.match(/[\d.]+/g).map(Number);
  const over=(c,bg)=>{const [r,g,b,a=1]=rgb(c);return[r,g,b].map((x,i)=>x*a+bg[i]*(1-a))};
  const lum=c=>c.map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4}).reduce((s,x,i)=>s+x*[.2126,.7152,.0722][i],0);
  const ratio=(a,b)=>{const [x,y]=[lum(a),lum(b)].sort((p,q)=>q-p);return(x+.05)/(y+.05)};
  for(const fg of ['ink','dim','good','bad','warn','accent'])for(const bg of ['panel','panel2'])
    assert.ok(ratio(rgb(v[fg]),rgb(v[bg]))>=4.5,`${fg} on ${bg}: ${ratio(rgb(v[fg]),rgb(v[bg])).toFixed(2)}`);
  assert.ok(ratio([255,255,255],rgb(v.accent))>=4.5,'white on accent');
  assert.ok(ratio(rgb(v['glass-ink']),over(v.glass,[255,255,255]))>=4.5,'HUD text on glass over white');
  /* every solid background that carries text: HUD tiles, the quest banner, buttons, step box, bloom card */
  const fill=sel=>{const m=css.match(new RegExp('body\\[data-theme=morning\\] '+sel+'[^{]*\\{[^}]*?background:(#[0-9a-f]{6})'));assert.ok(m,sel);return m[1]};
  const check=(bg,fg,where)=>{for(const c of fg)assert.ok(ratio(rgb(c),rgb(bg))>=4.5,`${c} on ${where} ${bg}: ${ratio(rgb(c),rgb(bg)).toFixed(2)}`)};
  check(v.glass,[v['glass-ink'],v.dim,v.accent],'HUD tile');
  check(fill('#next'),[v.ink,v.dim],'quest banner');
  check(fill('\\.btn\\.primary'),['#ffffff'],'main button');
  check(fill('\\.stepbox'),[v.ink,v.dim,v.accent],'step box');
  check(fill('#spark'),[v.ink],'bloom button');
  check(fill('#bloomcard'),[v.ink,v.accent],'bloom card');
  check(fill('\\.item'),[v.ink,v.dim],'list item');
});

test('Moon Base (dark mode) text colours are readable',()=>{
  const css=fs.readFileSync(path.join(__dirname,'..','web','world.css'),'utf8');
  const block=css.match(/body\[data-theme=moon\]\{(--panel[^}]*)\}/)[1];
  const v=Object.fromEntries([...block.matchAll(/--([\w-]+):([^;]+)/g)].map(m=>[m[1],m[2].trim()]));
  const lum=c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)/255).map(x=>x<=.03928?x/12.92:((x+.055)/1.055)**2.4).reduce((s,x,i)=>s+x*[.2126,.7152,.0722][i],0);
  const ratio=(a,b)=>{const [x,y]=[lum(a),lum(b)].sort((p,q)=>q-p);return(x+.05)/(y+.05)};
  for(const fg of ['ink','dim','good','bad','warn','accent'])for(const bg of ['panel','panel2'])
    assert.ok(ratio(v[fg],v[bg])>=4.5,`${fg} on ${bg}: ${ratio(v[fg],v[bg]).toFixed(2)}`);
  assert.ok(ratio('#170b06','#ff8f66')>=4.5,'main button');
});
