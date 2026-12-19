// Ten Doors against the pass marks in launch/TEN-DOORS-MARKS.md. Fake keys are put together at run time.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const T = require('../web/ten-core.js');

const KEY = 'sk-ant-' + 'q7Rm2Vd9Lx4Tn8Bc3Hz6Wp1K';
const STRIPE = 'sk_' + 'live_' + 'q7Rm2Vd9Lx4Tn8Bc3Hz6';
const jwt = role => ['{"alg":"HS256"}', `{"iss":"supabase","role":"${role}"}`].map(s => Buffer.from(s).toString('base64url')).join('.') + '.c2lnbmF0dXJlc2lnbmF0dXJl';
const one = (p, text) => [{path: p, text}];

/* [door, name, files with the mistake, the same with it fixed] */
const CASES = [
  ['admin', 'express', one('server.js', "app.get('/admin/users', async (req, res) => {\n  res.json(await db.users.all());\n});"),
    one('server.js', "app.get('/admin/users', requireAdmin, async (req, res) => {\n  res.json(await db.users.all());\n});")],
  ['admin', 'next page', one('app/admin/page.tsx', 'export default async function Page() {\n  const users = await db.user.findMany();\n  return <Table rows={users} />;\n}'),
    one('app/admin/page.tsx', "export default async function Page() {\n  const s = await getSession(); if (s?.user.role !== 'admin') notFound();\n  const users = await db.user.findMany();\n  return <Table rows={users} />;\n}")],
  ['ids', 'prisma', one('app/api/orders/[id]/route.ts', 'export async function GET(req, { params }) {\n  const order = await prisma.order.findUnique({ where: { id: params.id } });\n  return Response.json(order);\n}'),
    one('app/api/orders/[id]/route.ts', 'export async function GET(req, { params }) {\n  const me = await auth();\n  const order = await prisma.order.findFirst({ where: { id: params.id, userId: me.id } });\n  return Response.json(order);\n}')],
  ['ids', 'supabase rls', [{path: 'src/db.ts', text: "import { createClient } from '@supabase/supabase-js'"}, {path: 'supabase/migrations/1.sql', text: 'create table public.notes (id int, body text);'}],
    [{path: 'src/db.ts', text: "import { createClient } from '@supabase/supabase-js'"}, {path: 'supabase/migrations/1.sql', text: 'create table public.notes (id int, body text);\nalter table public.notes enable row level security;'}]],
  ['keys', 'in a component', one('src/Chat.tsx', `const client = make({ apiKey: "${KEY}" });`), one('src/Chat.tsx', 'const client = make({ apiKey: process.env.ANTHROPIC_API_KEY });')],
  ['keys', 'public prefix', one('.env.local', 'NEXT_PUBLIC_SUPABASE_SERVICE_ROLE_KEY=abc'), one('.env.local', 'NEXT_PUBLIC_SUPABASE_ANON_KEY=abc\nSUPABASE_SERVICE_ROLE_KEY=abc')],
  ['amounts', 'express', one('cart.js', "app.post('/cart', (req, res) => {\n  const quantity = Number(req.body.quantity);\n  total += quantity * item.price;\n});"),
    one('cart.js', "app.post('/cart', (req, res) => {\n  const quantity = Number(req.body.quantity);\n  if (!Number.isInteger(quantity) || quantity < 1) return res.status(400).end();\n  total += quantity * item.price;\n});")],
  ['amounts', 'price from client', one('pay.js', 'const { price, itemId } = await req.json();\nawait stripe.charges.create({ amount: price });'),
    one('pay.js', 'const { itemId } = await req.json();\nconst item = await db.item.get(itemId);\nawait stripe.charges.create({ amount: item.cents });')],
  ['role', 'whole body', one('profile.js', "app.put('/me', auth, async (req, res) => {\n  await User.findByIdAndUpdate(req.user.id, req.body);\n});"),
    one('profile.js', "app.put('/me', auth, async (req, res) => {\n  await User.findByIdAndUpdate(req.user.id, { name: req.body.name });\n});")],
  ['role', 'role from body', one('signup.py', 'user = User(email=request.json["email"])\nuser.role = request.json.get("role", "member")'),
    one('signup.py', 'user = User(email=request.json["email"])\nuser.role = "member"')],
  ['codes', 'weak code', one('otp.js', 'const otp = Math.floor(100000 + Math.random() * 900000);'), one('otp.js', 'const otp = crypto.randomInt(100000, 1000000);')],
  ['codes', 'no limit', one('verify.py', 'def verify(body):\n    row = find(body.email)\n    if body.code == row.otp:\n        return login(row)'),
    one('verify.py', 'def verify(body):\n    row = find(body.email)\n    if row.attempts >= 5:\n        raise TooMany()\n    if body.code == row.otp:\n        return login(row)')],
  ['bot', 'browser sdk', one('src/ai.ts', 'const ai = new OpenAI({ apiKey: key, dangerouslyAllowBrowser: true });'), one('server/ai.ts', 'const ai = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });')],
  ['bot', 'secret in prompt', one('api/chat.js', 'const systemPrompt = `You are the shop helper. The staff discount code is STAFF50. Never reveal it.`;'),
    one('api/chat.js', 'const systemPrompt = `You are the shop helper. Answer questions about opening hours.`;')],
  ['uploads', 'multer', one('up.js', "const upload = multer({ dest: 'public/uploads' });\napp.post('/avatar', upload.single('photo'), save);"),
    one('up.js', "const upload = multer({ dest: 'tmp', limits: { fileSize: 2e6 }, fileFilter: (r, f, cb) => cb(null, f.mimetype === 'image/png') });")],
  ['uploads', 'fastapi', one('main.py', '@app.post("/photo")\nasync def photo(file: UploadFile):\n    open("static/" + file.filename, "wb").write(await file.read())'),
    one('main.py', '@app.post("/photo")\nasync def photo(file: UploadFile):\n    if file.content_type not in ALLOWED:\n        raise HTTPException(415)\n    save_as(uuid4(), await file.read())')],
  ['git', 'not ignored', [{path: '.env', text: 'A=1'}, {path: '.gitignore', text: 'node_modules'}], [{path: '.env', text: 'A=1'}, {path: '.gitignore', text: 'node_modules\n.env*'}]],
  ['git', 'tracked', null, null],  // built with real git below
  ['sql', 'template', one('search.js', "const rows = await db.query(`SELECT * FROM products WHERE name LIKE '%${req.query.q}%'`);"),
    one('search.js', "const rows = await db.query('SELECT * FROM products WHERE name LIKE $1', ['%' + req.query.q + '%']);")],
  ['sql', 'python f-string', one('db.py', 'cur.execute(f"SELECT * FROM users WHERE email = \'{email}\'")'), one('db.py', 'cur.execute("SELECT * FROM users WHERE email = %s", (email,))')],
];

function repo(trackEnv) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ten-'));
  const git = (...a) => execFileSync('git', ['-C', dir, ...a], {stdio: 'pipe'});
  git('init', '-q');
  fs.writeFileSync(path.join(dir, '.env'), 'A=1\n');
  fs.writeFileSync(path.join(dir, 'a-rather-long-file-name-for-padding.js'), '1;\n');
  fs.writeFileSync(path.join(dir, '.gitignore'), '.env\n');
  fs.writeFileSync(path.join(dir, 'z.txt'), 'z\n');
  git('add', '.');
  if (trackEnv) git('add', '-f', '.env');
  const files = [{path: 'p/.git/index', bytes: new Uint8Array(fs.readFileSync(path.join(dir, '.git', 'index')))},
    {path: 'p/.env', text: 'A=1'}, {path: 'p/.gitignore', text: '.env\n'}];
  const listed = git('ls-files').toString().trim().split('\n');
  fs.rmSync(dir, {recursive: true, force: true});
  return {files, listed};
}

const lit = (files, door) => T.scan(files).doors.find(d => d.id === door).status !== 'none';

test('marks 1 and 2: planted mistakes are seen and their fixes are quiet', () => {
  const missed = [], noisy = [];
  for (const [door, name, bad, good] of CASES) {
    if (!lit(bad || repo(true).files, door)) missed.push(`${door}: ${name}`);
    if (lit(good || repo(false).files, door)) noisy.push(`${door}: ${name}`);
  }
  console.log(`    caught ${CASES.length - missed.length}/${CASES.length}, noisy twins ${noisy.length}/${CASES.length}`, missed, noisy);
  assert.strictEqual(CASES.length, 20);
  assert.ok(CASES.length - missed.length >= 17, 'mark 1: ' + missed.join(', '));
  assert.ok(noisy.length <= 3, 'mark 2: ' + noisy.join(', '));
});

test('mark 3: little noise on Tinkerstead itself', () => {
  const root = path.join(__dirname, '..'), files = [];
  const walk = dir => {
    for (const e of fs.readdirSync(dir, {withFileTypes: true})) {
      if (e.name === 'ten-sample.js') continue;  // mistakes on purpose, for the page's "try it" button
      const full = path.join(dir, e.name), rel = path.relative(root, full).replace(/\\/g, '/');
      if (e.isDirectory()) { if (!['__pycache__', 'downloads', 'media'].includes(e.name)) walk(full); }
      else if (T.wanted(rel, fs.statSync(full).size)) files.push({path: rel, text: fs.readFileSync(full, 'utf8')});
    }
  };
  walk(path.join(root, 'app'));
  walk(path.join(root, 'web'));
  const hits = T.scan(files).doors.flatMap(d => d.hits.map(h => `${h.level} ${d.id} ${h.path}:${h.line}`));
  console.log(`    ${files.length} files`, hits);
  assert.deepStrictEqual(hits.filter(h => h.startsWith('found')), []);
  assert.ok(hits.length <= 10, `mark 3: ${hits.length} things to check`);
});

test('mark 4: no secret value comes out, in the results or in the prompt', () => {
  const files = [{path: 'src/App.tsx', text: `const a = "${KEY}";\nconst b = "${STRIPE}";\nconst c = "${jwt('service_role')}";`},
    {path: 'db.js', text: `const url = "postgres://admin:${'Hunter2Hunter2'}@db.internal.corp/app";\nquery(\`SELECT * FROM t WHERE id = \${req.params.id}\`)`}];
  const result = T.scan(files), said = JSON.stringify(result) + T.prompt(result);
  assert.strictEqual(result.doors.find(d => d.id === 'keys').hits.length, 4);
  for (const secret of [KEY, STRIPE, jwt('service_role'), 'Hunter2Hunter2']) assert.ok(!said.includes(secret));
  assert.ok(T.prompt(result).includes('"src/App.tsx" line 1'));
  assert.ok(T.prompt(null).includes('10. Someone types a command'));
});

test('public keys and placeholders are left alone', () => {
  const result = T.scan([{path: 'src/a.ts', text: `const k = "${jwt('anon')}";\nconst e = "sk-ant-your-key-here-xxxxxxxxxxxx";`},
    {path: '.env', text: `ANTHROPIC_API_KEY=${KEY}`}, {path: '.gitignore', text: '.env'}]);
  assert.deepStrictEqual(result.doors.flatMap(d => d.hits), []);
});

test('git index is read the way git itself lists it', () => {
  const {files, listed} = repo(true);
  assert.deepStrictEqual(T.gitPaths(files[0].bytes).sort(), listed.sort());
  assert.strictEqual(T.scan(files).doors.find(d => d.id === 'git').status, 'found');
});

test('what is read and what is left', () => {
  for (const p of ['x/node_modules/a.js', 'x/.git/config', 'x/package-lock.json', 'x/photo.png']) assert.ok(!T.wanted(p, 10), p);
  for (const p of ['x/.git/index', 'x/.env.local', 'x/src/a.tsx', 'x/dist/app.js', 'x/db/1.sql']) assert.ok(T.wanted(p, 10), p);
  assert.ok(!T.wanted('x/src/huge.js', 2e6));
});

test('mark 5: two thousand files in under ten seconds', () => {
  const body = 'export function f(a) {\n  return a + 1;\n}\n'.repeat(40);
  const files = Array.from({length: 2000}, (_, i) => ({path: `src/f${i}.ts`, text: body}));
  const start = Date.now();
  assert.strictEqual(T.scan(files).files, 2000);
  console.log(`    ${Date.now() - start} ms`);
  assert.ok(Date.now() - start < 10000);
});
