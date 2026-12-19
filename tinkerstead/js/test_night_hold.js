// The loading placeholder stays unseen for 300ms, then shows.
"use strict";
const assert=require('assert');
const hold=require('../web/hold.js');

const classes=new Set();
const node={classList:{add:c=>classes.add(c),remove:c=>classes.delete(c)}};
let wait=null,reveal=null;
const returned=hold(node,(fn,ms)=>{reveal=fn;wait=ms});

assert.strictEqual(returned,node);
assert.strictEqual(wait,300);
assert.ok(classes.has('hold-wait'),'hidden while the load is still quick');
reveal();
assert.ok(!classes.has('hold-wait'),'shown once 300ms have passed');
console.log('hold: ok');
