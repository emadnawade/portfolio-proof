const test=require('node:test'),assert=require('node:assert');
const {place,greeting,PER_DOOR}=require('../web/visitors-core.js');
const blds=[{kind:'clients',label:'Client Hall',door:{x:10,y:10}},{kind:'bank',label:'Funding Bank',door:{x:30,y:10}}];
const open=()=>true;
const hub={x:20,y:20};

test('each item waits at its own building, never on the same spot',()=>{
  const items=[{kind:'client',id:'a',title:'Follow up with Ravi'},{kind:'client',id:'b',title:'Follow up with Meena'},{kind:'money',id:'in_1',title:'Mehta owes ₹45,000'}];
  const {visitors,waiting}=place(items,blds,open,hub);
  assert.equal(waiting,3);
  assert.deepEqual(visitors.map(v=>v.home),['clients','clients','bank']);
  assert.equal(new Set(visitors.map(v=>v.x+','+v.y)).size,3);
  assert.ok(Math.abs(visitors[2].x-(30*16+8))<=5*16);
});
test('a building missing from this map sends them to the square, and blocked tiles are skipped',()=>{
  const {visitors}=place([{kind:'task',id:'t',title:'x'}],blds,(x,y)=>!(x===18&&y===23),hub);
  assert.equal(visitors[0].where,'the square');
  assert.notEqual(`${(visitors[0].x-8)/16},${(visitors[0].y-12)/16}`,'18,23');
});
test('a crowd is capped per door but still counted',()=>{
  const items=Array.from({length:9},(_,i)=>({kind:'client',id:String(i),title:'c'+i}));
  const {visitors,waiting}=place(items,blds,open,hub);
  assert.equal(visitors.length,PER_DOOR);assert.equal(waiting,9);
});
test('unknown kinds are ignored, and the same item always looks the same',()=>{
  const one=place([{kind:'weird',id:'1'},{kind:'task',id:'z',title:'x'}],blds,open,hub);
  const two=place([{kind:'task',id:'z',title:'x'}],blds,open,hub);
  assert.equal(one.waiting,1);assert.deepEqual(one.visitors[0].pal,two.visitors[0].pal);
});
test('Pip says who is first, and that nothing waiting is fine',()=>{
  assert.match(greeting([],0),/Nobody is waiting/);
  const {visitors,waiting}=place([{kind:'money',id:'in_1',title:'Mehta owes ₹45,000'},{kind:'client',id:'a',title:'Ravi'},{kind:'client',id:'b',title:'Meena'}],blds,open,hub);
  assert.match(greeting(visitors,waiting),/^3 waiting.*Mehta owes ₹45,000 \(Funding Bank\).*and 1 more/);
});
