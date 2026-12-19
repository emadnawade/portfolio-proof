// Make it easy, landmarks, meeting rooms and the vibe-coding start page: the rules that run in the browser.
"use strict";
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const E = require('../web/easy-core.js');
const L = require('../web/landmarks-core.js');
const R = require('../web/room-core.js');
const V = require('../web/vibe-core.js');
const C = require('../web/farm-core.js');
const web = f => fs.readFileSync(path.join(__dirname, '..', 'web', f), 'utf8');

test('private numbers are hidden the same way as on the server, and dates are kept', () => {
  for (const [given, expected, found] of require('./easy_cases.json')) assert.deepEqual(E.redact(given), {text: expected, found}, given);
});

test('the quick check only copies lines from the text, and finds the date it can be sure of', () => {
  const text = 'You must attach proof of address. A late fee of Rs. 500 applies after 31 March 2027. Do not use correction fluid. The weather is nice.';
  const g = E.quickGuide(text, 'Portal');
  assert.equal(g.source, 'quick');
  assert.deepEqual(g.steps.map(s => s.text), ['You must attach proof of address.']);
  for (const line of [...g.steps, ...g.watch]) assert.ok(text.includes(line.text), line.text);
  assert.ok(g.watch.some(w => /correction fluid/.test(w.text)) && g.watch.some(w => /late fee of Rs\. 500/.test(w.text)), 'Rs. 500 stays in one line');
  assert.equal(E.quickGuide(text, 'Portal', 'send the form').title, 'Send the form');
  assert.equal(E.quickGuide(text).title, 'You must attach proof of address.');
  assert.deepEqual(g.days, ['2027-03-31']);
  assert.match(g.plain, /Rs\. 500/);
  assert.equal(E.isoDay('03/04/2027'), '', 'a date that reads two ways is not guessed');
  assert.equal(E.isoDay('25/04/2027'), '2027-04-25');
  assert.equal(E.isoDay('31 February 2027'), '');
  assert.deepEqual(E.quickGuide('Nothing to do here at all today.').steps, []);
});

test('what a website sends in a link is cut to size, cleaned, and never a script address', () => {
  const send = o => E.fromHash('#easy=' + encodeURIComponent(JSON.stringify(o)));
  const got = send({t: 'x'.repeat(9000), n: 'A  name', u: 'javascript:alert(1)', s: {title: 'T', heads: ['mail a@b.com', 5], controls: new Array(500).fill('Save')}});
  assert.equal(got.text.length, 6000);
  assert.equal(got.url, '');
  assert.deepEqual(got.screen.heads, ['mail [email hidden]']);
  assert.equal(got.screen.controls.length, 90);
  for (const bad of ['#easy=%', '#easy=notjson', '#other', '', '#easy=' + encodeURIComponent('{}')]) assert.equal(E.fromHash(bad), null, bad);
  assert.equal(E.webAddress('https://a:b@example.com/'), '');
});

test('the bookmark is a working script that reads the page but never what was typed into it', () => {
  const mark = E.bookmarklet('https://tinkerstead.vercel.app');
  assert.ok(mark.startsWith('javascript:'));
  const code = decodeURIComponent(mark.slice(11));
  new Function(code);                       // it parses
  assert.match(code, /tinkerstead\.vercel\.app\/easy#easy=/);
  assert.match(code, /location\.origin\+location\.pathname/);
  assert.doesNotMatch(code, /location\.search|document\.cookie|localStorage|fetch\(/);
  const asked = [];
  const field = {getClientRects: () => [1], tagName: 'INPUT', value: 'typed secret', getAttribute: () => '', innerText: ''};
  const screen = E.screenOf({title: 'Pay', defaultView: {getComputedStyle: () => ({visibility: 'visible'})},
    querySelectorAll: sel => { asked.push(sel); return sel.includes('input[placeholder]') ? [field] : []; }});
  assert.ok(!JSON.stringify(screen).includes('typed secret'));
  assert.ok(!asked.join().match(/textarea(?!\[placeholder\])|input\[type=(text|password|email)\]/));
});

test('landmarks name the step they know and say they are not sure otherwise', () => {
  const nav = ['Home', 'Help', 'Sign out'];
  const login = {title: 'Sign in', heads: ['Sign in to the portal'], controls: [...nav, 'User name', 'Password', 'Continue']};
  const form = {title: 'File a return', heads: ['Return for the month', 'Outward supplies'], controls: [...nav, 'Add invoice', 'Save draft', 'Generate summary']};
  const pay = {title: 'Payment', heads: ['Create challan'], controls: [...nav, 'Net banking', 'Generate challan']};
  const steps = [login, form, pay];
  assert.equal(L.match(steps, {...form, controls: [...form.controls, 'New banner'], heads: form.heads}).step, 1);
  assert.equal(L.match(steps, pay).step, 2);
  assert.equal(L.match(steps, {title: 'Holiday photos', heads: ['Beach'], controls: ['Share', 'Like']}).step, -1);
  assert.equal(L.match(steps, {title: '', heads: [], controls: nav}).step, -1, 'only the menu is not a place');
  assert.equal(L.match([], login).step, -1);
  assert.equal(L.match([form, form], form).step, -1, 'two identical screens cannot be told apart');
});

test('the landmark test result belongs to the matcher that is shipped', () => {
  const crypto = require('node:crypto');
  const result = require('../research/landmarks/result.json');
  const now = crypto.createHash('sha256').update(fs.readFileSync(path.join(__dirname, '..', 'web', 'landmarks-core.js'))).digest('hex');
  assert.equal(result.matcherSha256, now, 'the matcher changed: its test result no longer applies, run a new one with new marks');
});

test('voting rugs lie where the vote is, and the record can be checked', async () => {
  const room = {ended: 0, motions: [], polls: [{id: 'q', open: true, q: '?', options: ['Yes', 'No', 'Later'], votes: {p: 1}}]};
  const zones = R.zonesFor(room);
  assert.equal(zones.length, 3);
  assert.equal(R.zoneAt(zones, zones[1].x + 5, 340).value, 1);
  assert.equal(R.zoneAt(zones, 320, 150), null);
  assert.equal(R.voteOf(room, 'p', zones[1]), 1);
  for (const z of zones) for (let n = 0; n < 16; n++) { const at = R.spotIn(z, n); assert.equal(R.zoneAt(zones, at.x, at.y)?.value, z.value, `${z.label} ${n}`); }
  assert.deepEqual(R.zonesFor({...room, motions: [{id: 'm', state: 'voting', votes: {}}]}).map(z => z.value), ['for', 'abstain', 'against']);
  assert.deepEqual(R.zonesFor({...room, ended: 1}), []);
  const sample = require('./tally_case.json');
  assert.equal(await R.tallyOf(sample.text), sample.tally);
  assert.equal(await R.tallyOf(sample.text.replace(/\n/g, '\r\n') + '\n'), sample.tally);
});

test('confetti and crops only follow what really happened', () => {
  const before = {decisions: [{id: 'd', sealed: false, agree: ['a'], text: 'x'}], motions: [], actions: [], ended: 0};
  const after = {...before, decisions: [{id: 'd', sealed: true, agree: ['a', 'b'], text: 'x'}]};
  assert.deepEqual(R.cheers(before, after), ['Everyone agreed: x']);
  assert.deepEqual(R.cheers(after, after), []);
  assert.deepEqual(R.cheers(null, after), [], 'arriving late is not news');
  assert.equal(R.garden(before)[0].stage, 'sprout');
  assert.equal(R.garden(after)[0].stage, 'ripe');
});

test('the first request asks for a plan and honest testing; skill files and commands are safe to copy', () => {
  const p = V.prompt({make: 'game', what: 'a snake game', must: 'score\nrestart'});
  for (const wanted of ['a snake game', '- score', 'short plan first', 'say so plainly', 'Ask before deleting']) assert.ok(p.includes(wanted), wanted);
  assert.throws(() => V.prompt({what: '  '}));
  const s = V.skill({name: 'Check It!', when: 'Before "done"', steps: 'Run it\n\nSay what failed'});
  assert.equal(s.id, 'check-it');
  assert.ok(s.file.startsWith('---\nname: check-it\ndescription: "Before \'done\'"\n---\n'));
  assert.equal(V.mcpCommand({type: 'http', name: 'notion', target: 'https://mcp.notion.com/mcp'}), 'claude mcp add --transport http notion https://mcp.notion.com/mcp');
  assert.equal(V.mcpCommand({type: 'stdio', name: 'air', target: 'npx -y airtable-mcp-server'}), 'claude mcp add --transport stdio air -- npx -y airtable-mcp-server');
  for (const bad of ['https://x.com/a;rm', 'https://x.com/$(a)', 'http://x.com', 'https://a:b@x.com', "https://x.com/'"]) assert.throws(() => V.mcpCommand({type: 'http', name: 'n', target: bad}), bad);
  for (const bad of ['npx a && del b', 'a | b', 'a > b', 'a `b`', '']) assert.throws(() => V.mcpCommand({type: 'stdio', name: 'n', target: bad}), bad);
});

test('farm jobs only look, alerts are for endings and permission, and the result frame stays on this computer', () => {
  for (const j of C.JOBS) assert.equal(C.ROLES[j.role].access, 'look', j.label);
  assert.match(C.alertFor({kind: 'ask'}, 'Builder').title, /permission/);
  assert.match(C.alertFor({kind: 'done', text: 'Finished with a problem.'}, 'Builder').title, /problem/);
  assert.match(C.alertFor({kind: 'done', text: 'Finished.'}, 'Builder').title, /finished/);
  assert.equal(C.alertFor({kind: 'read', text: 'Read a'}, 'Builder'), null);
  assert.equal(C.previewAddress('3000'), 'http://localhost:3000/');
  assert.equal(C.previewAddress('127.0.0.1:5173/app'), 'http://127.0.0.1:5173/app');
  for (const bad of ['https://example.com', 'localhost:4317/approve', 'http://localhost.evil.com', 'javascript:alert(1)', 'http://u:p@localhost:3', '']) assert.equal(C.previewAddress(bad), null, bad);
  assert.equal(C.previewAddress('http://127.0.0.1:8765/x', 'http://127.0.0.1:8765'), null, 'never this page itself');
  assert.deepEqual(C.pages(['a.js', 'sub/page.html', 'index.html', 'z.html']), ['index.html', 'z.html', 'sub/page.html']);
});

test('the new pages put everyone’s words on the page as text only, with no inline scripts', () => {
  for (const f of ['easy.js', 'easy-core.js', 'room.js', 'room-core.js', 'meet.js', 'vibe.js', 'vibe-core.js', 'landmarks-core.js'])
    assert.doesNotMatch(web(f), /innerHTML|insertAdjacentHTML|outerHTML|document\.write|\beval\(/, f);
  for (const f of ['easy.html', 'room.html', 'meet.html', 'vibe.html']) assert.doesNotMatch(web(f), /<script>|\son[a-z]+="/, f);
  for (const f of ['easy.html', 'room.html', 'meet.html', 'vibe.html'])
    for (const [, src] of web(f).matchAll(/(?:src|href)="\/static\/([^"]+)"/g)) assert.ok(fs.existsSync(path.join(__dirname, '..', 'web', src)), `${f}: ${src}`);
});
