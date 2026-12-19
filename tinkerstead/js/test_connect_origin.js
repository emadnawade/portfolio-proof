/* The command shown on the connect pages: names this address only when the connector would not know it. */
"use strict";
const assert=require('assert'),fs=require('fs'),path=require('path');
const script=fs.readFileSync(path.join(__dirname,'..','web','connect-origin.js'),'utf8');

function shown(origin){
  const codes=['python fv_connect.py "C:\\project"','python fv_connect.py --full "C:\\project"','claude mcp add x'].map(t=>({textContent:t}));
  new Function('location','document',script)({origin},{querySelectorAll:()=>codes});
  return codes.map(c=>c.textContent);
}

const own=shown('https://own.example');
assert.strictEqual(own[0],'python fv_connect.py --origin https://own.example "C:\\project"');
assert.strictEqual(own[1],'python fv_connect.py --origin https://own.example --full "C:\\project"');
assert.strictEqual(own[2],'claude mcp add x');
for(const origin of ['https://tinkerstead.vercel.app','http://127.0.0.1:8000','https://a;rm.example','https://a&b.example','null'])
  assert.strictEqual(shown(origin)[0],'python fv_connect.py "C:\\project"',origin);
console.log('connect-origin: all passed');
