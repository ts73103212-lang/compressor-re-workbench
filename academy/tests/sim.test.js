import test from 'node:test'; import assert from 'node:assert/strict';
import { C, app, casesOf, openAll } from './kit.js'; import { worlds, start, act, view, needs, gradeOf } from '../core/sim.js'; import { bestPlay, finish } from '../core/bot.js'; import { review } from '../core/komi.js';

const LEAK = ['ans', 'need', 'truth', 'world', 'decoy', 'is', 'when', 'why', 'fatal', 'half', 'trap', 'sc', 'bad', 'on', 'note_', 'weak', 'tactic', 'missed'];
const keys = (o, p = '', out = []) => { if (o && typeof o === 'object') for (const [k, v] of Object.entries(o)) { if (!Array.isArray(o)) out.push([k, p]); keys(v, `${p}.${k}`, out); } return out; };
for (const c of C.cases) test(`${c.id}: 画面に渡す内容から、正解・未発見の事実が漏れない`, () => {
  for (const w of worlds(c).slice(0, 12)) { const s = start(c, 'x', { world: w }); for (const d of c.docs) { try { act(c, s, { a: 'doc', id: d.id }); } catch { /* 時間切れや割込み */ } } if (s.ph === 'work' && !s.pend) act(c, s, { a: 'look' }); const v = view(c, s); for (const [k, p] of keys(v)) assert.ok(!LEAK.includes(k), `${c.id}${p}.${k}`); }
});
test('検査の外観: 見る前は、印の場所を画面に渡さない', () => { const c = C.cases.find(c => c.kind === 'ins'); assert.deepEqual(view(c, start(c, 'q')).marks, []); });
test('公式戦: 同じ週は全員が同じ事情。練習は行くたびに変わる', async () => {
  const { join, store } = app(), [a, b] = [await join('2001', '灘'), await join('2002', '須磨')]; await a('home'); await b('home'); for (const e of ['2001', '2002']) openAll(store, e); const of = casesOf(await a('cases')).filter(c => c.official); assert.equal(of.length, 7, '検査 初級〜最上級、監査 中級〜最上級'); assert.ok(!of.some(c => c.track === 'out' && c.lv === 2), '検査の中級の公式戦は、受入だけから選ぶ');
  const x = await a('simStart', { id: of[0].id, official: true }), y = await b('simStart', { id: of[0].id, official: true }); assert.deepEqual(store.getRun(x.run).data.s.w, store.getRun(y.run).data.s.w); assert.deepEqual(store.getRun(x.run).data.s.n, store.getRun(y.run).data.s.n);
  const W = new Set(); for (let i = 0; i < 24; i++) { const r = await a('simStart', { id: of[0].id, fresh: true }); W.add(JSON.stringify(store.getRun(r.run).data.s.w)); } assert.ok(W.size >= 4);
});
test('案件: 途中で閉じても続きから。他人の案件は開けない', async () => {
  const { join } = app(), a = await join('2003', '垂水'), b = await join('2004', '塩屋'), id = 'ins-rod', r = await a('simStart', { id }); const o = await a('simAct', { run: r.run, act: { a: 'doc', id: C.C[id].docs[0].id } }); const back = await a('simStart', { id }); assert.equal(back.run, r.run); assert.deepEqual(back.v, o.v); assert.equal((await a('home')).resume[0].run, r.run);
  for (const m of ['simGet', 'simAct', 'simQuit', 'examGet', 'examFinish', 'quickGet']) await assert.rejects(b(m, { run: r.run, act: { a: 'look' } }), /見つかりません/, m);
});
test('案件: 決まりを破る操作は断り、状態を変えない', async () => {
  const { join } = app(), a = await join('2005', '明石'), r = await a('simStart', { id: 'ins-rod' }), bad = [{ a: 'submit' }, { a: 'set', id: 'x', v: 0 }, { a: 'pin', ev: 'od-A' }, { a: 'mark', id: 'k1', g: 'x' }, { a: 'nope' }, { a: 'measure', pt: '__proto__', tool: 'mic' }, {}, { a: 'event', o: 0 }]; for (const x of bad) await assert.rejects(a('simAct', { run: r.run, act: x }), e => e.user === true, JSON.stringify(x)); assert.deepEqual((await a('simGet', { run: r.run })).v, r.v);
});
const J = (c, w) => finish(c, start(c, 'z', { world: w }));
test('評価: 何も控えずに出した判定は、全部当たっていても D。コミさんに叱られる', () => {
  for (const c of C.cases) for (const w of worlds(c).slice(0, 3)) { const r = J(c, w); assert.ok(r.items.every(i => i.ok), c.id); assert.ok(r.total <= 440 && r.grade === 'D', `${c.id}: ${r.total}`); const k = review(r, 'a'); assert.equal(k.pose, 'angry'); assert.equal(k.did.length, 0, 'できたことに数えない'); assert.ok(k.todo.length && k.end); }
});
test('評価: 判定の根拠がそろっても、見落としやすいリスクを捉えていなければ A 止まり。捉えると S', () => {
  for (const c of C.cases) { const w = worlds(c)[0], b = bestPlay(c, w).s, big = { ...c, budget: 1e6 }, r = finish(big, structuredClone(b)); assert.equal(r.grade, 'S', c.id); assert.equal(review(r, 'a').pose, 'great'); const s = structuredClone(b), rk = new Set((c.risk || []).flatMap(x => [].concat(x.ev))); const used = new Set(c.judge.flatMap(j => (needs(s, j) || []).flat())); if ([...rk].some(e => used.has(e))) continue; s.ev = s.ev.filter(e => !rk.has(e)); const q = finish(big, s); assert.ok(q.grade !== 'S' && q.total <= 899, `${c.id}: ${q.total}`); assert.ok(q.risk.some(x => !x.got)); }
});
test('評価: 点と D〜S の境目', () => { assert.deepEqual([0, 449, 450, 649, 650, 799, 800, 899, 900, 1000].map(gradeOf), ['D', 'D', 'C', 'C', 'B', 'B', 'A', 'A', 'S', 'S']); });
