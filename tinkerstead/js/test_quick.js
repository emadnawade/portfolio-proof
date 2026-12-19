const test=require('node:test'),assert=require('node:assert');
const {parse}=require('../web/quick-core.js');
const now=new Date(2026,10,28,10,0);   // Saturday 28 November 2026
const clients=[{id:'cl_1',name:'Priya'},{id:'cl_2',name:'City Clinic'}];
const p=line=>parse(line,now,clients);

test('a call with a day and time is a meeting',()=>{
  assert.deepStrictEqual(p('call Priya tomorrow 3pm'),{kind:'meeting',title:'call Priya',date:'2026-11-29',said:true,time:'15:00',who:'Priya',clientId:'cl_1'});
  const demo=p('Demo with Asha Rao on friday at 11:30');
  assert.strictEqual(demo.kind,'meeting');assert.strictEqual(demo.who,'Asha Rao');assert.strictEqual(demo.date,'2026-12-04');assert.strictEqual(demo.time,'11:30');
  assert.strictEqual(demo.title,'Demo with Asha Rao');
  assert.strictEqual(p('meeting with Sam at 3').time,'15:00');
});
test('chasing a known person is a follow-up, other lines are tasks',()=>{
  const f=p('email City Clinic the quote in 3 days');
  assert.strictEqual(f.kind,'followup');assert.strictEqual(f.clientId,'cl_2');assert.strictEqual(f.date,'2026-12-01');
  assert.strictEqual(f.title,'email City Clinic the quote');
  assert.strictEqual(p('email the landlord').kind,'task');
  assert.strictEqual(p('fix the call button').kind,'task');          // "call" alone, no person or time
  assert.strictEqual(p('call the bank').kind,'task');
});
test('dates: words, month names, next occurrences and nonsense',()=>{
  assert.strictEqual(p('ship it today').date,'2026-11-28');
  assert.strictEqual(p('ship it next week').date,'2026-12-05');
  assert.strictEqual(p('pay rent on 5 dec').date,'2026-12-05');
  assert.strictEqual(p('taxes Jan 15th').date,'2027-01-15');
  assert.strictEqual(p('review saturday').date,'2026-12-05');       // the coming Saturday, not today
  assert.strictEqual(p('party 31 feb').said,false);
  assert.strictEqual(p('just a thing').date,'2026-11-28');assert.strictEqual(p('just a thing').said,false);
  assert.strictEqual(p('grow 20% at 5 %').time,'');
  assert.strictEqual(p('buy 3 monitors').time,'');
});
test('a known name inside another word does not count',()=>{
  assert.strictEqual(parse('email Priyanka',now,clients).clientId,'');
  assert.strictEqual(parse('',now,clients).title,'');
});
