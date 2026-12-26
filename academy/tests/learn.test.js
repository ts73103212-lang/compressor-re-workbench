import test from 'node:test'; import assert from 'node:assert/strict';
import { C, app, DAY, rightOf } from './kit.js'; import { build, grade } from '../core/quiz.js';

const right = (id, pub) => { const q = C.Q[id]; if ((q.type || 'choice') === 'choice') return pub.o.indexOf(q.o[q.a]); if (q.type === 'multi') return q.a.map(i => pub.o.indexOf(q.o[i])); if (q.type === 'order') return q.o.map(o => pub.o.indexOf(o)); };

test('学習: 途中で閉じても続きから始まり、終えると★が 1 つ灯る', async () => {
  const { join } = app(), u = await join('1001', '灘'), l = await u('lesson', { id: 'qc-1' }); assert.equal(l.step, 0); await u('lessonStep', { id: 'qc-1', step: 3 });
  const l2 = await u('lesson', { id: 'qc-1' }); assert.equal(l2.step, 3); assert.deepEqual(l2.drill, l.drill, '問題の並びも同じ'); assert.equal((await u('home')).resume[0].id, 'qc-1');
  const r = await u('lessonDone', { id: 'qc-1' }); assert.equal(r.gain.stars[0].s, 'qc'); assert.equal((await u('home')).total, 1); assert.equal((await u('home')).resume.length, 0);
});

test('異常図鑑: 見逃した型が、翌日に別の問題で再挑戦になり、見抜くと 3 日後・7 日後、3 回で図鑑に登録', async () => {
  const { join, clock, store } = app(), u = await join('1002', '須磨'), id = C.lessons[0].id, L = C.L[id], q0 = C.Q[L.drill[0]], l = await u('lesson', { id }), ok = right(q0.id, l.drill[0]);
  const bad = await u('lessonAnswer', { id, i: 0, a: (ok + 1) % l.drill[0].o.length, conf: 'hi' }); assert.equal(bad.ok, false); assert.equal(bad.lost.id, q0.trap); assert.equal((await u('home')).due, 0, '当日は出ない');
  const seen = [], uid = store.getUserByEmp('1002').id;
  for (const [n, gap] of [[1, 1], [2, 3], [3, 7]]) {
    clock.t += gap * DAY; assert.equal((await u('home')).due, 1, `${n} 回目の再挑戦`); const r = await u('quickStart'), run = store.getRun(r.run), k = run.data.items.findIndex(x => x.fug === q0.trap), it = run.data.items[k]; assert.ok(it, '再挑戦の問題が入る'); assert.ok(it.id !== q0.id && !seen.includes(it.id), '毎回ちがう問題'); seen.push(it.id);
    if (n === 1) assert.notEqual(C.Q[it.id].s, q0.s, '別の科目で出る');
    let g; for (let i = 0; i < run.data.items.length; i++) { const v = await u('quickGet', { run: r.run }); void v; const x = run.data.items[i], G = grade(C.Q[x.id], x.seed, -1), pub = build(C.Q[x.id], x.seed).pub, a = pub.type === 'choice' ? G.right[0] : pub.type === 'read' ? G.right : pub.type === 'multi' ? G.right : right(x.id, pub); const o = await u('quickAnswer', { run: r.run, i, a, conf: 'lo' }); assert.ok(o.ok, x.id); if (i === k) g = o; }
    assert.equal(g.caught.id, q0.trap); assert.equal(g.caught.lv, n); assert.equal(g.caught.kept, n === 3); await u('quickGet', { run: r.run });
  }
  assert.equal(store.getProgress(uid).fug[q0.trap].st, 'kept'); assert.ok((await u('me')).deeds.find(d => d.name === '再会').at);
});

test('ことばの基礎: 5 問ずつ、間違えた語が次の回の最初に出る。10 語で最初の★がつく', async () => {
  const { join, store } = app(), u = await join('1003', '垂水'), s = C.words.length && C.words.find(q => C.words.filter(x => x.s === q.s).length >= 15 && C.subjects.some(s => s.id === q.s)).s, uid = store.getUserByEmp('1003').id;
  const play = async bad => { const r = await u('wordStart', { s }), it = store.getRun(r.run).data.items; assert.equal(r.qs.length, 5); assert.ok(!JSON.stringify(r).includes('why')); let last; for (const [i, x] of it.entries()) { const right = rightOf(x.id, x.seed); last = await u('wordAnswer', { run: r.run, i, a: bad === i ? (right + 1) % 4 : right }); assert.equal(last.ok, bad !== i); assert.ok(last.why && last.term); } assert.equal(last.end, true); await assert.rejects(u('wordAnswer', { run: r.run, i: 5, a: 0 })); return { it, last }; };
  const a = await play(2), b = await play(-1); assert.ok(b.it.some(x => x.id === a.it[2].id), '間違えた語がまた出る'); assert.equal(b.last.all.ok, 9 + (b.it.length - 5) || 9); const c = await play(-1); assert.ok([...(b.last.gain?.stars || []), ...(c.last.gain?.stars || [])].some(x => x.s === s && x.to === 1), '10 語で★1'); assert.equal((await u('home')).resume.length, 0, '途中のことばは「続き」に出さない'); void uid;
});

test('隠しステージ: 上級の製品をすべて B 評価以上にするまで、名前も出ない', async () => {
  const { join, store } = app(), u = await join('1008', '長田'), uid = store.getUserByEmp('1008').id, top = C.cases.filter(c => c.lv === 4); assert.ok(top.length >= 1); const all = async () => JSON.stringify([await u('cases'), await u('home'), await u('subject', { id: 'audit' }), await u('dict', { q: top[0].title.slice(0, 6) }), await u('ranking', { kind: 'ins', lv: 4 })]);
  let t = await all(); for (const c of top) assert.ok(!t.includes(c.title), c.title); await assert.rejects(u('simStart', { id: top[0].id }), /案件がありません/); await assert.rejects(u('simStart', { id: top[0].id, official: true }), /案件がありません/);
  const pairs = [...new Set(C.cases.filter(c => c.lv === 3).map(c => c.pair))], p = store.getProgress(uid) || {}; p.cases = {}; for (const [i, x] of pairs.entries()) { p.cases[C.cases.find(c => c.lv === 3 && c.pair === x).id] = { n: 1, best: 700 }; store.putProgress(uid, { ...store.getProgress(uid), cases: p.cases }); if (i + 1 < pairs.length) { const d = await u('cases'); assert.deepEqual(d.hidden, { have: i + 1, need: pairs.length }); } }
  t = await all(); for (const c of top) assert.ok(t.includes(c.title), c.title); assert.ok((await u('simStart', { id: top[0].id })).run); assert.equal((await u('ranking', { kind: 'ins', lv: 4 })).lv, 4);
});

test('試験: 途中の答えが残る。公式は週に 1 回。時間が過ぎたら自動で採点する', async () => {
  const { join, clock } = app(), u = await join('1004', '明石'), e = await u('examStart', { kind: 'level', lv: 1 }); assert.equal(e.qs.length, 10); assert.ok(!JSON.stringify(e).includes('"why"')); assert.ok(new Set(e.qs.map(q => q.s)).size >= 5);
  await u('examSave', { run: e.run, i: 2, a: 1 }); const g = await u('examGet', { run: e.run }); assert.equal(g.ans[2], 1); assert.equal((await u('examStart', { kind: 'level', lv: 2 })).run, e.run, '受験中の試験に戻す');
  const r = await u('examFinish', { run: e.run }); assert.equal(r.total, 10); assert.deepEqual(await u('examFinish', { run: e.run }), r, '二度出しても変わらない'); await assert.rejects(u('examStart', { kind: 'level', lv: 1 }), /受験済み/);
  const p = await u('examStart', { kind: 'level', lv: 1, official: false }); clock.t += 7 * 60e3; assert.equal((await u('examGet', { run: p.run })).done, true); clock.t += 7 * DAY; const w = await u('examStart', { kind: 'level', lv: 1 }); assert.notDeepEqual(w.qs, e.qs, '翌週は別の問題');
});

test('公式試験: 同じ週は全員が同じ問題・同じ並び', async () => { const { join } = app(), [a, b] = [await join('1005', '塩屋'), await join('1006', '舞子')], x = await a('examStart', { kind: 'level', lv: 2 }), y = await b('examStart', { kind: 'level', lv: 2 }); assert.deepEqual(x.qs, y.qs); });

test('全 150 問: どの問題を間違えても・合っても、記録が作れる', async () => {
  const { join, store, svc } = app(), u = await join('1007', '兵庫'), uid = store.getUserByEmp('1007').id; void svc;
  for (const q of C.questions) for (const ok of [false, true]) {
    const r = await u('quickStart'), run = store.getRun(r.run); run.data = { i: 0, log: [], items: [{ k: 'q', id: q.id, seed: 's' }] }; store.putRun(run); const v = await u('quickGet', { run: r.run }), G = grade(q, 's', v.q.type === 'choice' ? -1 : []);
    const o = await u('quickAnswer', { run: r.run, i: 0, conf: 'hi', a: ok ? (v.q.type === 'choice' ? G.right[0] : v.q.type === 'order' ? build(q, 's').key.perm.map((_, i) => i).sort((a, b) => build(q, 's').key.perm[a] - build(q, 's').key.perm[b]) : G.right) : v.q.type === 'choice' ? (G.right[0] + 1) % v.q.o.length : v.q.type === 'read' ? '0' : [] });
    assert.equal(o.ok, ok, q.id); if (!ok) { assert.equal(o.lost.id, q.trap); assert.ok(store.getProgress(uid).fug[q.trap].from.label.length > 4, q.id); } await u('quickGet', { run: r.run });
  }
});
