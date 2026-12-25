import test from 'node:test'; import assert from 'node:assert/strict';
import { C, app, DAY } from './kit.js'; import { build, grade } from '../core/quiz.js';

const solve = (q, wrong) => { // 画面に出た問題を、教材と突き合わせて解く（試験用）
  const src = C.questions.find(x => x.s === q.s && x.lv === q.lv && (x.make ? (x.type || 'choice') === q.type && !!q.o : x.q === q.q && (!x.o || x.o.every(o => q.o.includes(o))))); return src; };
const right = (id, pub) => { const q = C.Q[id]; if ((q.type || 'choice') === 'choice') return pub.o.indexOf(q.o[q.a]); if (q.type === 'multi') return q.a.map(i => pub.o.indexOf(q.o[i])); if (q.type === 'order') return q.o.map(o => pub.o.indexOf(o)); };

test('学習: 途中で閉じても続きから始まり、終えると★が 1 つ灯る', async () => {
  const { join } = app(), u = await join('1001', '灘'), l = await u('lesson', { id: 'qc-1' }); assert.equal(l.step, 0); await u('lessonStep', { id: 'qc-1', step: 3 });
  const l2 = await u('lesson', { id: 'qc-1' }); assert.equal(l2.step, 3); assert.deepEqual(l2.drill, l.drill, '問題の並びも同じ'); assert.equal((await u('home')).resume[0].id, 'qc-1');
  const r = await u('lessonDone', { id: 'qc-1' }); assert.equal(r.gain.stars[0].s, 'qc'); assert.equal((await u('home')).total, 1); assert.equal((await u('home')).resume.length, 0);
});

test('逃走中の異常: 見逃した型が、翌日に別の問題へ化けて現れ、見抜くと 3 日後・7 日後、3 回で標本になる', async () => {
  const { join, clock, store } = app(), u = await join('1002', '須磨'), id = C.lessons[0].id, L = C.L[id], q0 = C.Q[L.drill[0]], l = await u('lesson', { id }), ok = right(q0.id, l.drill[0]);
  const bad = await u('lessonAnswer', { id, i: 0, a: (ok + 1) % l.drill[0].o.length, conf: 'hi' }); assert.equal(bad.ok, false); assert.equal(bad.lost.id, q0.trap); assert.equal((await u('home')).due, 0, '当日は出ない');
  const seen = [], uid = store.getUserByEmp('1002').id;
  for (const [n, gap] of [[1, 1], [2, 3], [3, 7]]) {
    clock.t += gap * DAY; assert.equal((await u('home')).due, 1, `${n} 回目の目撃情報`); const r = await u('quickStart'), run = store.getRun(r.run), k = run.data.items.findIndex(x => x.fug === q0.trap), it = run.data.items[k]; assert.ok(it, '目撃情報の問題が入る'); assert.ok(it.id !== q0.id && !seen.includes(it.id), '毎回ちがう問題'); seen.push(it.id);
    if (n === 1) assert.notEqual(C.Q[it.id].s, q0.s, '別の科目に化ける');
    let g; for (let i = 0; i < run.data.items.length; i++) { const v = await u('quickGet', { run: r.run }); if (v.k === 'note') { await u('quickAnswer', { run: r.run, i }); continue; } const x = run.data.items[i], G = grade(C.Q[x.id], x.seed, -1), pub = build(C.Q[x.id], x.seed).pub, a = pub.type === 'choice' ? G.right[0] : pub.type === 'read' ? G.right : pub.type === 'multi' ? G.right : right(x.id, pub); const o = await u('quickAnswer', { run: r.run, i, a, conf: 'lo' }); assert.ok(o.ok, x.id); if (i === k) g = o; }
    assert.equal(g.caught.id, q0.trap); assert.equal(g.caught.lv, n); assert.equal(g.caught.kept, n === 3); await u('quickGet', { run: r.run });
  }
  assert.equal(store.getProgress(uid).fug[q0.trap].st, 'kept'); assert.ok((await u('me')).deeds.find(d => d.name === '再会').at); void solve;
});

test('自分の言葉: 5 日後に読み返し、書き直しが残る', async () => {
  const { join, clock } = app(), u = await join('1003', '垂水'); await u('lesson', { id: 'qc-1' }); await u('lessonSay', { id: 'qc-1', t: '平均だけでは分からない' }); assert.equal((await u('home')).notes, 0); clock.t += 5 * DAY; assert.equal((await u('home')).notes, 1);
  const n = (await u('me')).notes[0], r = await u('noteRevise', { id: n.id, t: '最大と最小を規格と比べる。平均は悪い値を隠すから' }); assert.ok(r.hit.filter(Boolean).length >= r.bhit.filter(Boolean).length); assert.equal((await u('me')).notes[0].rev.length, 1);
});

test('試験: 途中の答えが残る。公式は週に 1 回。時間が過ぎたら自動で採点する', async () => {
  const { join, clock } = app(), u = await join('1004', '明石'), e = await u('examStart', { kind: 'level', lv: 1 }); assert.equal(e.qs.length, 10); assert.ok(!JSON.stringify(e).includes('"why"')); assert.ok(new Set(e.qs.map(q => q.s)).size >= 5);
  await u('examSave', { run: e.run, i: 2, a: 1 }); const g = await u('examGet', { run: e.run }); assert.equal(g.ans[2], 1); assert.equal((await u('examStart', { kind: 'level', lv: 2 })).run, e.run, '受験中の試験に戻す');
  const r = await u('examFinish', { run: e.run }); assert.equal(r.total, 10); assert.deepEqual(await u('examFinish', { run: e.run }), r, '二度出しても変わらない'); await assert.rejects(u('examStart', { kind: 'level', lv: 1 }), /受験済み/);
  const p = await u('examStart', { kind: 'level', lv: 1, official: false }); clock.t += 7 * 60e3; assert.equal((await u('examGet', { run: p.run })).done, true); clock.t += 7 * DAY; const w = await u('examStart', { kind: 'level', lv: 1 }); assert.notDeepEqual(w.qs, e.qs, '翌週は別の問題');
});

test('公式試験: 同じ週は全員が同じ問題・同じ並び', async () => { const { join } = app(), [a, b] = [await join('1005', '塩屋'), await join('1006', '舞子')], x = await a('examStart', { kind: 'level', lv: 2 }), y = await b('examStart', { kind: 'level', lv: 2 }); assert.deepEqual(x.qs, y.qs); });
