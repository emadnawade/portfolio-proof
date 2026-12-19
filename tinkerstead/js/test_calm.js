const test=require('node:test'),assert=require('node:assert');
const {PATTERNS,phaseAt,clock,seat}=require('../web/calm-core.js');

test('slow breathing is in for four, out for six, about six a minute',()=>{
  assert.equal(phaseAt('slow',0).name,'in');
  assert.equal(phaseAt('slow',0).left,4);
  assert.equal(phaseAt('slow',4).name,'out');
  assert.equal(phaseAt('slow',9.5).left,1);
  assert.equal(phaseAt('slow',10).name,'in');
  assert.equal(phaseAt('slow',10).breath,2);
});
test('the ring grows on the way in, shrinks on the way out and holds still on a hold',()=>{
  assert.ok(phaseAt('slow',0).scale<.05&&phaseAt('slow',3.9).scale>.95);
  assert.ok(phaseAt('slow',9.9).scale<.05);
  assert.equal(phaseAt('box',5).name,'hold');
  assert.equal(phaseAt('box',5).scale,1);
  assert.equal(phaseAt('box',13).name,'rest');
  assert.equal(phaseAt('box',13).scale,0);
});
test('sighing takes a second small breath before the long one out',()=>{
  assert.equal(phaseAt('sigh',3.5).word,'Sip a little more');
  assert.ok(phaseAt('sigh',2.99).scale>.8&&phaseAt('sigh',2.99).scale<.9);
  assert.ok(phaseAt('sigh',3.99).scale>.98);
  assert.equal(phaseAt('sigh',4).name,'out');
});
test('no guide means nothing to show, and the clock reads naturally',()=>{
  assert.equal(phaseAt('none',3),null);
  assert.equal(phaseAt('unknown',3),null);
  assert.equal(clock(1500),'25:00');
  assert.equal(clock(.2),'0:01');
  assert.ok(Object.values(PATTERNS).every(p=>p.label));
});
test('the seat is dry, free and beside the pond',()=>{
  const w=20,h=20,grid=new Uint8Array(w*h),solid=new Uint8Array(w*h);
  const pond={cx:10,cy:8,rx:3,ry:2};
  for(let y=6;y<=10;y++)for(let x=7;x<=13;x++)grid[y*w+x]=2;
  solid[11*w+10]=1;
  const s=seat({w,h,grid,solid,def:{pond}});
  assert.equal(s.dir,'up');
  assert.notEqual(grid[s.y*w+s.x],2);
  assert.equal(solid[s.y*w+s.x],0);
  assert.ok(s.y>pond.cy+pond.ry);
  assert.equal(seat({w,h,grid,solid,def:{}}),null);
});
