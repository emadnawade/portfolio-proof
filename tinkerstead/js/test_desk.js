const test=require('node:test'),assert=require('node:assert');
const S=require('../web/shed-core.js'),D=require('../web/os-core.js');
const PAGE='<!doctype html><html><head><title>Tip splitter</title></head><body>hi</body></html>';

test('the page is found inside whatever the AI wrote around it',()=>{
  assert.equal(S.htmlFrom('Here you go:\n```html\n'+PAGE+'\n```\nEnjoy! Run `open file`.'),PAGE);
  assert.equal(S.htmlFrom('Sure.\n'+PAGE+'\nLet me know.'),PAGE);
  assert.equal(S.htmlFrom('```bash\nnpm i\n```\n```html\n<div>x</div>\n```'),'<div>x</div>');
  assert.equal(S.nameFrom(PAGE),'Tip splitter');
});
test('the request tells the AI where the tool will run',()=>{
  assert.match(S.prompt('a tip splitter for lunches'),/window\.tinker\.save[\s\S]*only the HTML/);
  assert.throws(()=>S.prompt('hi'),/little more/);
});
test('finding a building by any word it is known by',()=>{
  assert.equal(D.search(D.APPS,'invo')[0].name,'Money');
  assert.equal(D.search(D.APPS,'publish link')[0].name,'Shed');
  assert.equal(D.search(D.APPS,'zzz').length,0);
});
test('words and bullets are counted, not guessed',()=>{
  assert.deepEqual(D.count("Title\n- one two\n- don't stop"),{words:5,bullets:2});
});
test('the coding model goes to the builders',()=>{
  const m=['qwen2.5-coder:7b','qwen2.5:3b'];
  assert.deepEqual([D.modelFor('builders',m),D.modelFor('founders',m),D.modelFor('founders',['x-coder'])],['qwen2.5-coder:7b','qwen2.5:3b','x-coder']);
});
test('every village has example jobs with a gap to fill in',()=>{
  for(const v of ['founders','builders','scholars'])assert.ok(D.STARTERS[v].length===3&&D.STARTERS[v].every(([label,text])=>label&&/\[.+\]/.test(text)),v);
});
test('levels and the share card lines',()=>{
  assert.deepEqual([D.levelOf(0),D.levelOf(40),D.levelOf(160)],[1,2,3]);
  assert.deepEqual(D.wrap('one two three four five',9,2),['one two','three…']);
});
