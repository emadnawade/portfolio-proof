const test=require('node:test'),assert=require('node:assert');
const {openTests,currentTest}=require('../web/which-test.js');
const bets=[{id:'new',status:'open'},{id:'done',status:'outcome_logged'},{id:'old',status:'sessions_collected'},{id:'logged',status:'open',outcome:{}}];

test('the newest open test is the current one, for every screen',()=>{
  assert.deepStrictEqual(openTests(bets).map(b=>b.id),['new','old']);
  assert.strictEqual(currentTest(bets).id,'new');
});
test('an older open test can be asked for by name, a finished or unknown one falls back',()=>{
  assert.strictEqual(currentTest(bets,'old').id,'old');
  assert.strictEqual(currentTest(bets,'done').id,'new');
  assert.strictEqual(currentTest(bets,'nonsense').id,'new');
  assert.strictEqual(currentTest([],'x'),null);
});
