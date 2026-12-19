// The Proving Ground (/valley): who takes a seat, who stands outside, and what the invented example shows.
"use strict";
const test = require('node:test');
const assert = require('node:assert');
const V = require('../web/valley-core.js');

const bet = (sessions, extra = {}) => ({id:'b', ask:'book a call', pass_need:2, pass_of:3, sessions, ...extra});
let n = 0;
const answer = (extra = {}) => ({id:'s' + (++n), via:'link', source:'real', relationship:'stranger', accepted:true,
  tester_label:'x', verbatim:'words', friction_points:[], ...extra});

test('only people who count take seats, in the order they arrived', () => {
  const friend = answer({relationship:'friend'}), member = answer({member:true}), out = answer({screened_out:true}),
    aside = answer({void_reason:'junk'});
  const a = answer(), b = answer({accepted:false}), c = answer(), late = answer();
  const l = V.layout(bet([friend, a, member, b, out, aside, c, late]));
  assert.deepEqual(l.seats.map(p => p.id), [a.id, b.id, c.id]);
  assert.deepEqual(l.outside.map(p => p.why), ['friend', 'member', 'screened', 'aside', 'later']);
  assert.deepEqual([l.yes, l.counted, V.stateOf(l)], [2, 3, 'met']);
});

test('empty seats stay empty, and notes and practice testers are never people in the valley', () => {
  const l = V.layout(bet([answer(), {id:'p', via:'simulated', source:'simulated'}, {id:'t', via:'typed', source:'real'}]));
  assert.deepEqual(l.seats.map(Boolean), [true, false, false]);
  assert.deepEqual([l.practice, l.notes, V.everyone(l).length], [1, 1, 1]);
});

test('a result is decided as soon as it cannot change', () => {
  assert.equal(V.stateOf(V.layout(bet([answer({accepted:false}), answer({accepted:false})]))), 'missed');
  assert.equal(V.stateOf(V.layout(bet([answer()]))), 'open');
  assert.equal(V.stateOf(V.layout(bet([], {pass_need:null, pass_of:null}))), 'none');
});

test('without a fixed ask, finishing the task is the yes', () => {
  const l = V.layout(bet([answer({accepted:null, task_completed:true})], {ask:''}));
  assert.equal(l.yes, 1);
});

test('someone already watched is not announced again', () => {
  const a = answer(), b = answer();
  assert.deepEqual(V.newcomers(V.layout(bet([a, b])), [a.id]).map(p => p.id), [b.id]);
});

test('the seats fit at every size a pass mark can have', () => {
  for(let of = 1; of <= 100; of++){
    const {cols, rows} = V.seatGrid(of);
    assert.ok(cols >= 1 && cols <= 10 && cols * rows >= of && rows <= 10, String(of));
  }
});

test('the example shows a friend who does not count and is undecided until the last person', () => {
  const states = V.EXAMPLE_ANSWERS.map((_, i) => V.stateOf(V.layout(V.example(i + 1))));
  assert.deepEqual(states.slice(0, -1), Array(states.length - 1).fill('open'));
  assert.equal(states.at(-1), 'met');
  const l = V.layout(V.example(V.EXAMPLE_ANSWERS.length));
  assert.deepEqual(l.outside.map(p => p.why), ['friend', 'screened']);
  assert.ok(V.EXAMPLE_ANSWERS.every(a => /invented/i.test(a.tester_label)), 'every example person says they are invented');
});
