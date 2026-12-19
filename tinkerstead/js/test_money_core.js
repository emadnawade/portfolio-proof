const test=require('node:test');
const assert=require('node:assert');
const {rupees,parse,contacts}=require('../web/money-core.js');

test('rupees use Indian grouping and show paise only when there are some',()=>{
  assert.equal(rupees(123456750),'₹12,34,567.50');
  assert.equal(rupees(100000),'₹1,000');
});

test('quoted commas, quotes and new lines stay inside their cell',()=>{
  assert.deepEqual(parse('a,b\r\n"x, y","say ""hi""\nagain"\r\n\r\n'),[['a','b'],['x, y','say "hi"\nagain']]);
});

test('a plain sheet, Google Contacts and LinkedIn are all understood',()=>{
  assert.deepEqual(contacts('﻿Name,Company,Email,Phone\nRavi,R Labs,r@example.com,98\n').people,
    [{name:'Ravi',company:'R Labs',email:'r@example.com',phone:'98',notes:''}]);
  const google=contacts('First Name,Middle Name,Last Name,Organization Name,E-mail 1 - Value,Phone 1 - Value\nAsha,,Rao,Studio,a@example.com ::: b@example.com,+91 98\n');
  assert.deepEqual(google.people,[{name:'Asha Rao',company:'Studio',email:'a@example.com',phone:'+91 98',notes:''}]);
  const linkedin=contacts('Notes:\n"When exporting, some email addresses are missing."\n\nFirst Name,Last Name,URL,Email Address,Company,Position\nMeena,K,u,,M Co,CEO\n');
  assert.equal(linkedin.people[0].name,'Meena K');
  assert.equal(linkedin.people[0].company,'M Co');
});

test('a file without a name column says so',()=>{
  const got=contacts('x,y\n1,2\n');
  assert.equal(got.people.length,0);
  assert.match(got.error,/Name/);
});
