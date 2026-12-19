const test=require('node:test'),assert=require('node:assert'),fs=require('node:fs'),path=require('node:path');
const {skipTown}=require('../web/plain.js');
const web=f=>fs.readFileSync(path.join(__dirname,'..','web',f),'utf8');

test('plain mode skips only the town, and only when it is on',()=>{
  assert.strictEqual(skipTown(true,'/',''),true);
  assert.strictEqual(skipTown(false,'/',''),false);
  assert.strictEqual(skipTown(true,'/today',''),false);
  assert.strictEqual(skipTown(true,'/','?town=1'),false);
  assert.strictEqual(skipTown(true,'/','?downtown=1'),true);
});
test('every work page and the town load the switch before anything is drawn',()=>{
  for(const page of ['today','square','programs','decide','ide','world','work']){
    const html=web(page+'.html'),at=html.indexOf('/static/plain.js');
    assert.ok(at>0&&at<html.indexOf('<body'),page);
  }
  for(const page of ['tester','proof','login'])assert.ok(!web(page+'.html').includes('plain.js'),page);
});
