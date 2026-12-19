const test=require('node:test'),assert=require('node:assert');
const P=require('../web/paid-core.js');

const inv=(id,client,rupees,extra={})=>({id,client_id:'',client_name:client,number:'INV/2026-27/'+id,status:'issued',issued:'2026-11-01',due:'2026-11-15',
  payments:[],sums:{total:rupees*100,subtotal:rupees*100,balance:rupees*100},...extra});
const credit=(text,rupees,date='2026-11-10',ref='')=>({date,paise:Math.round(rupees*100),text,ref});

test('reads the five layouts, money in only',()=>{
  const layouts=[
    'Date,Narration,Value Dat,Debit Amount,Credit Amount,Chq/Ref Number,Closing Balance\n10/11/26,UPI-PRIYA SHARMA-priya@okaxis-612345678901-INV,10/11/26,,"1,500.00",0000612345678901,9000\n11/11/26,ATM,11/11/26,500.00,,,8500',
    'S No.,Value Date,Transaction Date,Cheque Number,Transaction Remarks,Withdrawal Amount (INR ),Deposit Amount (INR ),Balance (INR )\n1,10/11/2026,10/11/2026,,UPI/612345678901/pay/priya@okaxis,0.00,1500.00,9000\n2,11/11/2026,11/11/2026,,ATM,500.00,0.00,8500',
    'Account Name : x\n\nTxn Date\tValue Date\tDescription\tRef No./Cheque No.\tDebit\tCredit\tBalance\n10 Nov 2026\t10 Nov 2026\tBY TRANSFER-UPI/CR/612345678901/PRIYA\t\t\t1,500.00\t9,000.00',
    'Tran Date,CHQNO,PARTICULARS,DR,CR,BAL,SOL\n10-11-2026,,UPI/P2A/612345678901/PRIYA SHARMA,,1500.00,9000,1',
    'Sl. No.,Date,Description,Chq / Ref number,Amount,Dr / Cr,Balance,Dr / Cr\n1,10-11-2026,UPI/PRIYA SHARMA/612345678901,UPI-612345678901,"1,500.00",CR,"9,000.00",CR\n2,11-11-2026,ATM,,500.00,DR,"8,500.00",CR',
  ];
  for(const text of layouts){
    const got=P.readStatement(text);
    assert.equal(got.error,'');
    assert.deepEqual(got.credits.map(c=>[c.date,c.paise,c.ref]),[['2026-11-10',150000,'612345678901']]);
  }
});
test('says so when it cannot read a file',()=>{
  assert.match(P.readStatement('hello').error,/headings/);
  assert.match(P.readStatement('Date,Details,Amount\n10/11/2026,x,500').error,/money in from money out/);
});
test('invoice numbers do not match their longer neighbours',()=>{
  assert.ok(P.numberIn('INV-001','paid inv 001 thanks'));
  assert.ok(!P.numberIn('INV-001','INV-0012'));
});
test('amount alone is never ticked',()=>{
  const out=P.match([credit('UPI/someone new',5000)],[inv('1','Acme Studios',5000)]);
  assert.equal(out.rows[0].status,'check');
});
test('two clients, same amount: the name decides, no name asks',()=>{
  const both=[inv('1','Acme Studios',5000),inv('2','Bolt Foods',5000)];
  const out=P.match([credit('NEFT-BOLT FOODS PVT LTD',5000)],both);
  assert.deepEqual([out.rows[0].status,out.rows[0].choices[0].id],['sure','2']);
  assert.equal(P.match([credit('UPI/xyz',5000)],both).rows[0].status,'choose');
});
test('tax kept back is offered, not assumed',()=>{
  const out=P.match([credit('NEFT ACME STUDIOS',9000)],[inv('1','Acme Studios',10000)]);
  assert.deepEqual([out.rows[0].status,out.rows[0].choices[0].tds],['check',100000]);
});
test('a payer once confirmed is known next time',()=>{
  const first=credit('UPI/612345678901/rahul.k@okaxis',5000,'2026-11-03','612345678901');
  const paid=inv('1','Acme Studios',5000,{payments:[{date:first.date,amount:500000,note:P.noteFor(first)}]});
  paid.sums.balance=0;
  const out=P.match([first,credit('UPI/700000000001/rahul.k@okaxis',5000,'2026-12-03','700000000001')],[paid,inv('2','Acme Studios',5000)]);
  assert.equal(out.already,1);
  assert.deepEqual([out.rows.length,out.rows[0].status,out.rows[0].choices[0].id],[1,'sure','2']);
});
test('a payment typed in by hand is not ticked again',()=>{
  const paid=inv('1','Acme Studios',5000,{payments:[{date:'2026-11-12',amount:500000,note:'got it'}]});
  paid.sums.balance=0;
  const out=P.match([credit('ACME STUDIOS',5000,'2026-11-10')],[paid,inv('2','Acme Studios',5000)]);
  assert.equal(out.rows[0].status,'check');
});

test('a stray word in a note is not remembered as a name',()=>{
  const old=inv('1','Acme Studios',900,{payments:[{date:'2026-11-02',amount:90000,note:'Bank: from consulting · ref 612345678901'}]});
  old.sums.balance=0;
  assert.equal(P.match([credit('NEFT consulting someone else',5000)],[old,inv('2','Acme Studios',5000)]).rows[0].status,'check');
});

/* ---- the marks in launch/WHO-PAID-MARKS.md ---- */
test('500 generated statements: no wrong tick, 90% found, nothing offered twice',()=>{
  let seed=7;const rnd=n=>(seed=(seed*48271)%2147483647)%n,one=a=>a[rnd(a.length)];
  const FIRST=['Priya','Rahul','Anita','Vikram','Meera','Arjun','Sana','Karan'],LAST=['Sharma','Iyer','Khan','Patil','Reddy','Bose','Nair','Joshi'];
  const BRAND=['Acme','Bolt','Cedar','Delta','Ember','Falcon','Garnet','Harbor'],KIND=['Studios','Foods','Labs','Textiles','Clinic','Motors'];
  const dmy=d=>d.split('-').reverse().join('/');
  const layouts=[
    ['Date,Narration,Debit Amount,Credit Amount,Chq/Ref Number',c=>[dmy(c.date),c.text,c.out?c.amt:'',c.out?'':c.amt,c.ref]],
    ['Value Date,Transaction Date,Transaction Remarks,Withdrawal Amount (INR ),Deposit Amount (INR )',c=>[dmy(c.date),dmy(c.date),c.text,c.out?c.amt:'0.00',c.out?'0.00':c.amt]],
    ['Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance',c=>[dmy(c.date),dmy(c.date),c.text,c.ref,c.out?c.amt:'',c.out?'':c.amt,'1.00']],
    ['Tran Date,CHQNO,PARTICULARS,DR,CR,BAL',c=>[dmy(c.date),'',c.text,c.out?c.amt:'',c.out?'':c.amt,'1.00']],
    ['Date,Description,Chq / Ref number,Amount,Dr / Cr,Balance,Dr / Cr',c=>[dmy(c.date),c.text,c.ref,c.amt,c.out?'DR':'CR','1.00','CR']],
  ];
  let genuine=0,found=0,wrong=0,twice=0,ticked=0,serial=100000000000;
  for(let run=0;run<500;run++){
    const [head,row]=layouts[run%5],brands=[...BRAND].sort(()=>rnd(3)-1);
    const amounts=[1500,5000,5000,12000,25000,7350];
    const invoices=Array.from({length:3+rnd(5)},(_,i)=>inv(String(run*10+i+1),brands[i]+' '+one(KIND),one(amounts)));
    const truth=new Map(),moves=[];
    const add=(text,paise,out=false)=>{const ref=String(++serial);const c={date:'2026-11-'+String(2+rnd(26)).padStart(2,'0'),amt:(paise/100).toFixed(2),ref,out,text:`UPI/${ref}/${text}`};moves.push(c);return ref};
    for(const i of invoices){
      if(rnd(4)===0)continue;   // still unpaid
      const cut=rnd(5)===0?i.sums.subtotal*one([1,2,10])/100:0;
      const how=rnd(10),stranger=one(FIRST)+' '+one(LAST);
      const text=how<4?i.client_name.toUpperCase():how<5?`${stranger}/${i.number}`:how<6?`${i.client_name.slice(0,-2)}`:stranger.toUpperCase();
      truth.set(add(text,i.sums.balance-cut),i);genuine++;
    }
    for(let n=rnd(4);n>0;n--)add(one(FIRST)+' '+one(LAST),one(amounts)*100);   // unrelated, same amounts as invoices
    for(let n=rnd(4);n>0;n--)add('REFUND '+one(FIRST),(100+rnd(30000))*100);
    for(let n=rnd(3);n>0;n--)add(one(invoices).client_name,one(amounts)*100,true);   // money going out
    const text=[head,...moves.map(m=>row(m).map(x=>`"${x}"`).join(','))].join('\n');
    const read=P.readStatement(text);
    const credits=read.credits.map(c=>({...c,ref:c.ref}));
    const out=P.match(credits,invoices);
    for(const r of out.rows){
      const right=truth.get(r.credit.ref);
      if(right&&r.choices.some(c=>c.client===right.client_name))found++;
      if(r.status!=='sure')continue;
      ticked++;
      if(!right||r.choices[0].client!==right.client_name)wrong++;
    }
    // record what is truly paid, then load the same file again
    for(const [ref,i] of truth){
      const c=credits.find(x=>x.ref===ref);
      i.payments.push({date:c.date,amount:c.paise,note:P.noteFor(c)});i.sums.balance=0;
    }
    twice+=P.match(credits,invoices).rows.filter(r=>truth.has(r.credit.ref)).length;
  }
  console.log(JSON.stringify({genuine,ticked,wrong,found_percent:+(100*found/genuine).toFixed(1),offered_twice:twice}));
  assert.equal(wrong,0);
  assert.ok(found/genuine>=0.9);
  assert.equal(twice,0);
});
