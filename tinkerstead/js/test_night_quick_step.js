const test=require('node:test'),assert=require('node:assert');
const {step}=require('../web/quick-core.js');

test('down starts at the first result and up starts at the last',()=>{
  assert.strictEqual(step(-1,5,1),0);
  assert.strictEqual(step(-1,5,-1),4);
});

test('the highlight moves one at a time and wraps round',()=>{
  assert.strictEqual(step(0,5,1),1);
  assert.strictEqual(step(4,5,1),0);
  assert.strictEqual(step(0,5,-1),4);
  assert.strictEqual(step(3,5,-1),2);
});

test('no results means nothing is highlighted',()=>{
  assert.strictEqual(step(-1,0,1),-1);
  assert.strictEqual(step(2,0,-1),-1);
});

test('a highlight past the end of a shorter list starts again',()=>{
  assert.strictEqual(step(6,3,1),0);
});
