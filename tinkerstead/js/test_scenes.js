const test=require('node:test'),assert=require('node:assert');
const {PLACES,pickScene,newJob,jobStep}=require('../web/scenes.js');

test('the place fits the command',()=>{
  const cases=[['Write one small test for pricing.py',true,'lab'],['Fix the crash on checkout',true,'workshop'],
    ['Look for real bugs in this project',false,'workshop'],['Explain what this project does',false,'library'],
    ['Change the colours of the header',true,'studio'],['Add a referral feature',true,'farm'],['Rename the module',true,'office'],
    ['Rename the module',false,'library'],['',true,'office']];
  for(const [words,edit,place] of cases)assert.strictEqual(pickScene(words,edit),place,words);
  for(const key of Object.keys(PLACES))for(const spot of ['read','think','edit','run','say','done'])assert.ok(PLACES[key].spots[spot],key+' '+spot);
});

test('progress is only what the agent reported',()=>{
  let job=newJob();
  const events=[{kind:'you',text:'Fix it'},{kind:'read',text:'Read src/a.js'},{kind:'read',text:'Glob **/*'},{kind:'think',text:'ToolSearch'},
    {kind:'edit',text:'Edit src/a.js'},{kind:'edit',text:'Edit src/a.js'},{kind:'say',text:'Done.\nMore'}];
  for(const e of events)job=jobStep(job,e);
  assert.strictEqual(job.prompt,'Fix it');assert.strictEqual(job.steps,5);assert.strictEqual(job.edits,2);
  assert.deepStrictEqual(job.files,[{name:'src/a.js',how:'read'},{name:'src/a.js',how:'edit'}]);
  assert.deepStrictEqual(job.seen,['Reading','Changing','Reporting']);   // no "Running": nothing was run
  assert.strictEqual(job.current,'Reporting');assert.strictEqual(job.last,'Done.');assert.strictEqual(job.ended,false);
  job=jobStep(job,{kind:'error',text:'refused'});job=jobStep(job,{kind:'done',text:'Finished with a problem.'});
  assert.ok(job.ended&&job.problem);
  assert.strictEqual(jobStep(job,{kind:'you',text:'Again'}).steps,0);
});
