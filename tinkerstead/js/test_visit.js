// The walk-around stand-in: same shapes and XP rules as the server, and nothing beyond a taste.
"use strict";
const test = require('node:test');
const assert = require('node:assert');
const core = require('../web/visit-core.js');

const DAY = '2026-12-01';
const at = (today = DAY) => ({today, now:Date.parse(today + 'T10:00:00Z') / 1000});
const ask = (state, method, path, body, ctx = at()) => core.handle(state, method, path, body, ctx);
const done = (state, id, ctx) => ask(state, 'PATCH', '/ws/tasks/' + id, {status:'done'}, ctx);
const write = (state, title, ctx) => ask(state, 'POST', '/ws/tasks', {title, due:DAY}, ctx).data;
const xp = state => ask(state, 'GET', '/quest').data.xp;

test('a new visit has things waiting in town, every one marked as an example', () => {
  const state = core.fresh(DAY);
  const items = ask(state, 'GET', '/today?today=' + DAY).data.items;
  assert.equal(items.length, 3);
  assert.ok(items.every(i => /example/i.test(i.title)));
  assert.equal(core.steps(state).filter(s => s.done).length, 0);
});

test('writing a thing and finishing it pays once', () => {
  const state = core.fresh(DAY);
  const made = ask(state, 'POST', '/ws/tasks', {title:'  Send   the draft ', due:DAY});
  assert.equal(made.status, 201);
  assert.equal(made.data.title, 'Send the draft');
  done(state, made.data.id);
  ask(state, 'PATCH', '/ws/tasks/' + made.data.id, {status:'todo'});
  done(state, made.data.id);
  const quest = ask(state, 'GET', '/quest').data;
  assert.deepEqual([quest.xp, quest.deeds_today, quest.streak, quest.plain, quest.next], [10, 1, 1, true, null]);
  assert.deepEqual(core.steps(state).map(s => s.done), [true, true, false, false]);
});

test('a day pays at most 60 XP, and the next day pays again', () => {
  const state = core.fresh(DAY);
  for(let i = 0; i < 9; i++) done(state, write(state, 'thing ' + i).id);
  assert.equal(xp(state), 60);
  done(state, write(state, 'one more', at('2026-12-02')).id, at('2026-12-02'));
  assert.equal(xp(state), 70);
  assert.equal(ask(state, 'GET', '/quest', undefined, at('2026-12-02')).data.streak, 2);
});

test('levels follow the app’s curve', () => {
  assert.deepEqual([0, 39, 40, 159, 160, 360].map(core.level), [1, 1, 2, 2, 3, 4]);
});

test('choosing a kind swaps the examples and keeps what was written', () => {
  const state = core.fresh(DAY);
  write(state, 'my own thing');
  assert.equal(ask(state, 'PUT', '/kind', {kind:'shop'}).status, 200);
  const titles = state.tasks.map(t => t.title);
  assert.ok(titles.includes('my own thing'));
  assert.ok(titles.includes('Example: reorder tea and sugar'));
  assert.ok(!titles.some(t => t.includes('send the draft to Asha')));
  assert.equal(ask(state, 'PUT', '/kind', {kind:'wizard'}).status, 400);
  assert.equal(state.kind, 'shop');
});

test('anything that needs an account is refused and changes nothing', () => {
  const state = core.fresh(DAY), before = JSON.stringify(state);
  for(const path of ['/bets', '/bets/load-example', '/ai/chat', '/ai/quick', '/money/invoices', '/square/posts', '/agents/run', '/connect', '/locks'])
    assert.equal(ask(state, 'POST', path, {text:'x'}).status, 403, path);
  assert.equal(ask(state, 'GET', '/news?q=x').status, 403);
  assert.equal(ask(state, 'POST', '/ai/quick', {text:'x'}).data.detail, 'The AI needs an account.');
  for(const odd of ['constructor', '__proto__', 'toString', 'funding2']) assert.equal(ask(state, 'GET', '/ws/' + odd).status, 404, odd);
  assert.equal(JSON.stringify(state), before);
});

test('bad input is turned away as the server would', () => {
  const state = core.fresh(DAY);
  for(const body of [{title:'   '}, {title:'x', due:'tomorrow'}, {title:'x', status:'finished'}])
    assert.equal(ask(state, 'POST', '/ws/tasks', body).status, 400);
  assert.equal(ask(state, 'POST', '/ws/meetings', {title:'x', link:'http://example.com'}).status, 400);
  assert.equal(ask(state, 'PUT', '/lantern', {text:' '}).status, 400);
  assert.equal(ask(state, 'POST', '/ws/tasks', null).status, 400);
});

test('a visit holds a taste, not a workspace', () => {
  const state = core.fresh(DAY);
  for(let i = 0; i < 50; i++) assert.equal(ask(state, 'POST', '/ws/team', {name:'p' + i}).status, 201);
  assert.equal(ask(state, 'POST', '/ws/team', {name:'one too many'}).status, 400);
});

test('a follow-up note moves the person to a later day', () => {
  const state = core.fresh(DAY);
  const who = state.clients[0];
  const result = ask(state, 'POST', `/ws/clients/${who.id}/log`, {note:'spoke', next:'send price', next_date:'2026-12-08'});
  assert.equal(result.status, 200);
  assert.equal(result.data.next_action, 'send price');
  assert.ok(!ask(state, 'GET', '/today?today=' + DAY).data.items.some(i => i.id === who.id));
  assert.equal(xp(state), 10);
});

test('only the visitor’s own unfinished things are offered to an account', () => {
  const state = core.fresh(DAY);
  const mine = write(state, 'keep me'), finished = write(state, 'already done');
  done(state, finished.id);
  done(state, state.tasks.find(t => t.example).id);
  ask(state, 'PUT', '/lantern', {text:'next, call Ravi'});
  ask(state, 'PUT', '/kind', {kind:'maker'});
  assert.deepEqual(core.leftovers(state), {tasks:[{title:mine.title, due:DAY}], lantern:'next, call Ravi', kind:'maker'});
  assert.deepEqual(core.leftovers(null), {tasks:[], lantern:'', kind:''});
  assert.deepEqual(core.leftovers({v:99}), {tasks:[], lantern:'', kind:''});
});

test('parking an idea, a sprint and a rest work without a server', () => {
  const state = core.fresh(DAY);
  assert.equal(ask(state, 'POST', '/quest/park', {text:'a shiny thought'}).data.parked.length, 1);
  assert.equal(ask(state, 'POST', '/quest/sprint/start', {minutes:5}).data.active_sprint.minutes, 5);
  assert.match(ask(state, 'POST', '/quest/sprint/finish').data.events[0], /more to count it/);
  const later = {today:DAY, now:at().now + 400};
  assert.equal(ask(state, 'POST', '/quest/sprint/finish', undefined, later).data.sprints_done, 1);
  assert.deepEqual(ask(state, 'POST', '/quest/rest', {kind:'break'}).data.rested_today, ['break']);
  assert.equal(ask(state, 'POST', '/quest/rest', {kind:'nap'}).status, 400);
});
