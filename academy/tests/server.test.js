import test from 'node:test'; import assert from 'node:assert/strict'; import { mkdtempSync, rmSync, statSync } from 'node:fs'; import { tmpdir } from 'node:os'; import { join } from 'node:path';
import { C } from './kit.js'; import { createApp } from '../server/app.js'; import { openDb } from '../server/db.js';

const dir = mkdtempSync(join(tmpdir(), 'kqa-')), file = join(dir, 'a.db'); let srv, store, U;
const up = async () => { store = openDb(file); srv = createApp({ content: C, store, config: { entryCode: 'gate-0000' } }).server; await new Promise(r => srv.listen(0, '127.0.0.1', r)); U = `http://127.0.0.1:${srv.address().port}`; };
const down = async () => { srv.closeAllConnections(); await new Promise(r => srv.close(r)); store.close(); };
const post = (m, a = {}, h = {}) => fetch(`${U}/api/${m}`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Kqa': '1', ...h }, body: JSON.stringify(a) });
const user = async (emp, name) => { const r = await post('register', { emp, name, pw: 'password-1', code: 'gate-0000' }); assert.equal(r.status, 200, await r.clone().text()); const ck = r.headers.get('set-cookie'); const c = ck.split(';')[0]; const f = async (m, a) => { const r = await post(m, a, { Cookie: c }), j = await r.json(); if (!r.ok) throw Object.assign(new Error(j.error), { status: r.status }); return j; }; return Object.assign(f, { ck, c }); };
test.before(up); test.after(async () => { await down(); rmSync(dir, { recursive: true, force: true }); });

test('通信の守り: Cookie・見出し・他サイトからの要求・未ログイン・ファイルの外', async () => {
  const u = await user('5001', '灘'); assert.match(u.ck, /HttpOnly/); assert.match(u.ck, /SameSite=Strict/); assert.equal((await post('home')).status, 401); assert.equal((await fetch(`${U}/api/home`, { method: 'GET', headers: { Cookie: u.c } })).status, 405);
  assert.equal((await fetch(`${U}/api/home`, { method: 'POST', headers: { Cookie: u.c, 'Content-Type': 'text/plain' }, body: '{}' })).status, 405, '専用の見出しがない要求は断る'); assert.equal((await post('home', { x: 'a'.repeat(70000) }, { Cookie: u.c })).status, 413);
  for (const p of ['/../package.json', '/%2e%2e/package.json', '/content/questions/qc.js', '/data/academy.db', '/core/sim.js', '/server/app.js']) assert.equal((await fetch(U + p)).status, 404, p);
  const r = await fetch(U); assert.match(r.headers.get('content-security-policy'), /default-src 'self'/); assert.equal(r.headers.get('x-content-type-options'), 'nosniff'); const js = await (await fetch(`${U}/js/learn.js`)).text(); assert.ok(!js.includes(C.questions[0].why), '教材の答えは画面のファイルに入っていない');
});
test('100 人が同時に登録・受験しても、記録が欠けず、順位は 10 人だけ。止めて動かし直しても残る', async () => {
  const us = await Promise.all(Array.from({ length: 100 }, (_, i) => user(String(610000 + i), '灘' + String.fromCharCode(0x4e00 + i)))), t0 = performance.now(), lat = [];
  const res = await Promise.all(us.map(async (u, i) => { const T = async (...a) => { const t = performance.now(), r = await u(...a); lat.push(performance.now() - t); return r; }; const e = await T('examStart', { kind: 'level', lv: 1 }); for (let q = 0; q < 10; q++) await T('examSave', { run: e.run, i: q, a: e.qs[q].type === 'choice' ? (i * 7 + q) % e.qs[q].o.length : [0] }); return T('examFinish', { run: e.run }); }));
  lat.sort((a, b) => a - b); console.log(`# 要求 ${lat.length} 件 / ${Math.round(performance.now() - t0)} ms、中央 ${lat[lat.length >> 1].toFixed(0)} ms、95% ${lat[Math.floor(lat.length * .95)].toFixed(0)} ms`);
  const rk = await us[42]('ranking', { kind: 'exam', lv: 1 }), best = res.map(r => r.score).sort((a, b) => b - a).slice(0, 10); assert.equal(rk.top.length, 10); assert.deepEqual(rk.top.map(x => x.score), best); assert.equal(store.db.prepare('SELECT count(*) n FROM scores').get().n, 100);
  const s = await us[42]('simStart', { id: 'ins-rod' }), o = await us[42]('simAct', { run: s.run, act: { a: 'doc', id: 'dwg' } }); await down(); await up();
  const g = await us[42]('simGet', { run: s.run }); assert.deepEqual(g.v, o.v, '再起動の後も、続きから'); assert.deepEqual(await us[7]('ranking', { kind: 'exam', lv: 1 }).then(r => r.top.map(x => x.score)), best); assert.equal((await us[42]('home')).resume[0].run, s.run); assert.equal(statSync(dir).mode & 0o077, 0);
});
test('同時に公式戦を始めても、記録は 1 つだけ。パスワード変更でほかの端末は切れる', async () => {
  const u = await user('5002', '須磨'), l = await Promise.allSettled(Array.from({ length: 6 }, () => u('examStart', { kind: 'level', lv: 2 }))), ok = l.filter(x => x.status === 'fulfilled'); assert.equal(new Set(ok.map(x => x.value.run)).size, 1);
  const r = await post('login', { emp: '5002', name: '須磨', pw: 'password-1' }), c2 = r.headers.get('set-cookie').split(';')[0]; await u('password', { old: 'password-1', pw: 'password-2' }); assert.equal((await post('home', {}, { Cookie: c2 })).status, 401); assert.ok(await u('home')); await u('logout'); await assert.rejects(u('home'), /ログイン/);
});
test('保存先に、パスワード・ログインの証・アクセス履歴を平文で残さない', () => { const t = JSON.stringify(store.db.prepare('SELECT * FROM users').all()) + JSON.stringify(store.db.prepare('SELECT * FROM sessions').all()); assert.ok(!t.includes('password-1')); const cols = ['users', 'sessions', 'progress', 'runs', 'scores'].map(x => store.db.prepare(`PRAGMA table_info(${x})`).all().map(c => c.name).join()); assert.deepEqual(cols, ['id,emp,name,salt,hash,at', 'id,uid,exp', 'uid,data', 'id,uid,kind,key,st,at,upd,data', 'uid,board,score,tie,at'], '接続元や最終アクセスの欄を持たない'); });
