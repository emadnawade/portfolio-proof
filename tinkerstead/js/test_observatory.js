// node --test tests/test_observatory.js
const test = require('node:test');
const assert = require('node:assert');
const C = require('../web/observatory-core.js');

const receipt = (station, target, extra = {}, at = 1796000000) => ({body:JSON.stringify({v:1, s:station, t:target, lo:2, hi:4, at,
  base:{persist:[3, 1, 5]}, ...extra}), sig:'x'});

test('a damaged or foreign store opens empty instead of breaking the page', () => {
  for(const bad of [null, '', 'nonsense', '{"v":2}', '{"v":1,"receipts":5}']) assert.deepEqual(C.open(bad).receipts, []);
  assert.equal(C.open(JSON.stringify({v:1, receipts:[{body:'{', sig:''}, receipt('kp', '2026-12-02')]})).receipts.length, 1);
});

test('one forecast per round is found again, and waiting ones are asked about oldest first', () => {
  const state = C.fresh();
  C.add(state, receipt('kp', '2026-12-02'), 'quiet sun'.repeat(40));
  C.add(state, receipt('ice', '2026-12-13'), '');
  assert.ok(C.mine(state, 'kp', '2026-12-02'));
  assert.equal(C.mine(state, 'kp', '2026-12-03'), null);
  assert.equal(state.receipts[1].why.length, 200);
  assert.equal(C.waiting(state)[0], state.receipts[0]);
  state.receipts[1].result = {status:'scored'};
  assert.deepEqual(C.waiting(state), [state.receipts[0]]);
});

test('the record counts what held and what beat the simple guesses, and claims no skill early', () => {
  const state = C.fresh();
  for(let i = 0; i < 4; i++){
    C.add(state, receipt('kp', `2026-12-0${i + 2}`, {}, 1796000000 + i * 86400), '');
    state.receipts[0].result = i < 3 ? {status:'scored', held:i < 2, baselines:{persist:{you_beat:i === 0}}} : {status:'waiting'};
  }
  const s = C.summary(state);
  assert.deepEqual([s.locked, s.scored, s.held, s.days, s.enough], [4, 3, 2, 4, false]);
  assert.deepEqual(s.against.persist, {beat:1, of:3});
});

test('the spreadsheet keeps a written reason from running as a formula', () => {
  const state = C.fresh();
  C.add(state, receipt('kp', '2026-12-02'), '=HYPERLINK("x")');
  C.add(state, receipt('ice', '2026-12-13', {lo:-1}), 'a, "quoted"\nline');
  const text = C.csv(state);
  assert.ok(text.includes(`"'=HYPERLINK(""x"")"`));
  assert.ok(text.includes('"a, ""quoted""\nline"'));
  assert.ok(text.includes(',-1,'), 'a negative number stays a number');
  assert.equal(text.split('\r\n')[0].split(',')[0], 'station');
});

test('the chart stays inside its box, even when nothing changed', () => {
  for(const history of [[['a', 1], ['b', 5], ['c', 3]], [['a', 2], ['b', 2]], [['a', 7]]]){
    for(const point of C.chart(history, 300, 80).line.split(' ')){
      const [x, y] = point.split(',').map(Number);
      assert.ok(x >= 0 && x <= 300 && y >= 0 && y <= 80, point);
    }
  }
});
