const test=require('node:test'),assert=require('node:assert');
const S=require('../web/seats-core.js');
const today=Date.UTC(2026,11,7),opts={today,days:60};
const flagged=r=>r.seats.filter(s=>s.why).map(s=>s.who);

test('the documented Copilot columns: activity counts, signing in does not',()=>{
  const r=S.read('report_time,login,last_authenticated_at,last_activity_at,last_surface_used\n'+
    '2026-12-07T00:00:00Z,asha,2026-12-06T10:00:00Z,2026-12-01T09:00:00Z,vscode\n'+
    '2026-12-07T00:00:00Z,ravi,2026-12-06T10:00:00Z,nil,\n',opts);
  assert.deepEqual(flagged(r),['ravi']);
});
test('a date that could be either way round is read the kinder way',()=>{
  assert.equal(S.when('03/11/2026',today),Date.UTC(2026,10,3));
  assert.equal(S.when('11/03/2026',today),Date.UTC(2026,10,3));
  assert.equal(S.when('25/11/2026',today),Date.UTC(2026,10,25));
});
test('new, switched-off and unreadable ones are left alone; shared accounts are not counted',()=>{
  const r=S.read('Email,Created,Status,Last active\n'+
    'new@x.co,2026-12-01,Active,Never\noff@x.co,2025-01-01,Suspended,Never\nodd@x.co,2025-01-01,Active,a while back\n'+
    'ci-bot@x.co,2025-01-01,Active,Never\nold@x.co,2025-01-01,Active,2026-01-02\n',opts);
  assert.deepEqual(flagged(r),['ci-bot@x.co','old@x.co']);
  assert.equal(r.off,1);
  assert.deepEqual(S.money(r.seats,10),{total:4,idle:1,check:1,monthly:10,yearly:120});
});
test('people not on the staff list are flagged even if active',()=>{
  const r=S.read('Email,Last active\nleft@x.co,2026-12-06\nhere@x.co,2026-12-06\n',{...opts,staff:S.staffFrom('Here <HERE@x.co>')});
  assert.deepEqual(flagged(r),['left@x.co']);
});
test('says so when there is nothing to judge by',()=>{
  assert.match(S.read('Email,Name\na@x.co,A\n',opts).error,/last active/);
  assert.match(S.read('hello',opts).error,/headings/);
});
test('the download cannot run as a spreadsheet formula',()=>{
  assert.match(S.toCsv([{name:'T',seats:[{who:'=HYPERLINK(1)',last:'',why:'no activity recorded'}]}]),/"'=HYPERLINK/);
});

/* ---- the marks in launch/IDLE-SEATS-MARKS.md ---- */
test('500 generated exports: nobody active or new is flagged, 95% of idle are',()=>{
  let seed=11;const rnd=n=>(seed=(seed*48271)%2147483647)%n;
  const iso=ms=>new Date(ms).toISOString().slice(0,10),mon='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
  const parts=ms=>{const d=new Date(ms);return [d.getUTCDate(),d.getUTCMonth(),d.getUTCFullYear()]};
  const two=n=>String(n).padStart(2,'0');
  const layouts=[
    ['report_time,login,last_authenticated_at,last_activity_at,last_surface_used',(p,f)=>['x','u'+p.n,f(today-864e5),p.last?f(p.last):'nil','vscode'],ms=>iso(ms)+'T09:00:00Z',false],
    ['First Name [Required],Last Name [Required],Email Address [Required],Status [READ ONLY],Last Sign In [READ ONLY]',(p,f)=>['A','B',p.mail,'Active',p.last?f(p.last):'Never logged in'],ms=>iso(ms).replace(/-/g,'/')+' 10:00:00',false],
    ['Name,Email,Account created (UTC),Last active (UTC)',(p,f)=>['A',p.mail,f(p.added),p.last?f(p.last):''],ms=>{const [d,m,y]=parts(ms);return `${mon[m]} ${d}, ${y}`},true],
    ['User Principal Name,Display Name,Created Date,Exchange Last Activity Date,Teams Last Activity Date',(p,f)=>{const both=p.last?[f(p.last-30*864e5),f(p.last)].sort(()=>rnd(3)-1):['',''];return [p.mail,'A',f(p.added),...both]},ms=>{const [d,m,y]=parts(ms);return `${two(d)}/${two(m+1)}/${y}`},true],
    ['Email,Role,Date added,Last login',(p,f)=>[p.mail,'member',f(p.added),p.last?f(p.last):'-'],ms=>{const [d,m,y]=parts(ms);return `${two(m+1)}/${two(d)}/${y}`},true],
  ];
  let idle=0,caught=0,wrong=0,serial=0;
  for(let run=0;run<500;run++){
    const [head,row,fmt,hasAdded]=layouts[run%5],truth=new Map(),lines=[head];
    for(let i=3+rnd(40);i>0;i--){
      const kind=rnd(10),n=++serial;
      const p={n,mail:`person${n}@corp.example`,added:today-(200+rnd(400))*864e5,last:null};
      if(kind<5)p.last=today-rnd(60)*864e5;                 // active
      else if(kind<8)p.last=today-(61+rnd(130))*864e5;      // idle
      else if(kind===9&&hasAdded)p.added=today-rnd(50)*864e5;  // new, nothing yet
      const busy=p.last!==null&&p.last>=today-60*864e5,fresh=hasAdded&&p.added>today-60*864e5;
      truth.set(run%5===0?'u'+n:p.mail,!busy&&!fresh);
      lines.push(row(p,fmt).map(x=>`"${x}"`).join(','));
    }
    const r=S.read(lines.join('\n'),opts);
    assert.equal(r.error,'');
    assert.equal(r.seats.length,truth.size);
    for(const s of r.seats){
      if(truth.get(s.who))idle++;
      if(s.why){truth.get(s.who)?caught++:wrong++}
    }
  }
  console.log(JSON.stringify({seats:serial,idle,wrong,caught_percent:+(100*caught/idle).toFixed(1)}));
  assert.equal(wrong,0);
  assert.ok(caught/idle>=0.95);
});
