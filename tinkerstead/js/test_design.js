// House rules for motion and buttons, so a later change cannot quietly drop them.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const web = path.join(__dirname, '..', 'web');
const read = f => fs.readFileSync(path.join(web, f), 'utf8');
const sheets = fs.readdirSync(web).filter(f => f.endsWith('.css'));

test('no "transition: all" and nothing grows from nothing', () => {
  for (const f of sheets) {
    assert.doesNotMatch(read(f), /transition\s*:\s*all\b/, f);
    assert.doesNotMatch(read(f), /scale\(0\)/, f);
  }
});

test('every page with a button has a stylesheet that answers the press', () => {
  const missing = fs.readdirSync(web).filter(f => f.endsWith('.html')).filter(f => {
    const html = read(f);
    if (!html.includes('<button')) return false;
    return ![...html.matchAll(/href="\/static\/([\w-]+\.css)/g)].some(m => read(m[1]).includes('translate:1px 1px'));
  });
  assert.deepStrictEqual(missing, []);
});

test('the doorway zoom is skipped with reduced motion', () => {
  const fn = read('world.js').split('function transition(fn,door)')[1].split('function enterBuilding')[0];
  assert.ok(fn.indexOf('RM') < fn.indexOf('if(door)'), 'reduced motion returns before any zoom');
  assert.match(fn, /transform \.2\d+s/);
});
