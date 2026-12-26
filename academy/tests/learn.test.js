import test from 'node:test'; import assert from 'node:assert/strict';
import { C, app, DAY, rightOf } from './kit.js'; import { build, grade } from '../core/quiz.js'; import { newProgress } from '../core/progress.js';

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

const A = (C, p, f) => { p.cases ??= {}; for (const c of C.cases.filter(f)) p.cases[c.id] = { n: 1, best: 800, grade: 'A' }; };
test('仕事の広がり: 受入 → 出張 → 監査。条件を満たすまで、最上級は名前も出ない', async () => {
  const { join, store } = app(), u = await join('1008', '長田'), uid = store.getUserByEmp('1008').id, top = C.cases.filter(c => c.lv === 4); assert.ok(top.length >= 1);
  const lv = async () => Object.fromEntries((await u('cases')).tracks.flatMap(t => t.levels.map(l => [`${t.id}${l.lv}`, l.open]))), set = f => { const p = store.getProgress(uid) || newProgress(); f(p); store.putProgress(uid, p); }, all = async () => JSON.stringify([await u('cases'), await u('home'), await u('subject', { id: 'audit' }), await u('dict', { q: top[0].title.slice(0, 6) }), await u('ranking', { kind: 'ins', lv: 4 })]);
  await u('home'); assert.deepEqual(await lv(), { in1: true, in2: true, out2: false, out3: false, out4: false, aud2: false, aud3: false, aud4: false }, '最初は受入検査だけ'); let t = await all(); for (const c of top) assert.ok(!t.includes(c.title), c.title); await assert.rejects(u('simStart', { id: top[0].id }), e => e.user); await assert.rejects(u('simStart', { id: C.cases.find(c => c.track === 'out' && c.lv === 2).id }), e => e.user);
  const inn = C.cases.filter(c => c.track === 'in'); set(p => A(C, p, c => inn.indexOf(c) >= 0 && inn.indexOf(c) < 3)); assert.equal((await lv()).out2, false, '3 つでは出張に行けない'); set(p => { p.cases[inn[3].id] = { n: 1, best: 799 }; }); assert.equal((await lv()).out2, false, 'B 評価は数えない'); set(p => { p.cases[inn[3].id] = { n: 2, best: 800 }; }); let g = await lv(); assert.equal(g.out2, true, 'A 評価 4 つで出張'); assert.equal(g.aud2, false, '監査は、勉強と試験も要る');
  set(p => { for (const l of C.lessons.filter(l => l.s === 'audit')) p.lessons[l.id] = { done: 1 }; p.certs.audit = { best: .7 }; }); assert.equal((await lv()).aud2, false); set(p => { p.certs.audit = { best: .75, last: .75 }; }); assert.equal((await lv()).aud2, true, '学習を終え、科目試験 75% で監査へ');
  for (const [k, n] of [['out', 'out'], ['aud', 'aud']]) { const m = l => C.cases.filter(c => (c.kind === 'aud' ? 'aud' : c.track) === k && c.lv === l), one = m(2)[0]; set(p => A(C, p, c => m(2).includes(c) && c !== one)); assert.equal((await lv())[n + 3], false, '中級が 1 つでも残ると、上級は開かない'); set(p => A(C, p, c => c === one)); assert.equal((await lv())[n + 3], true); assert.equal((await lv())[n + 4], false); set(p => A(C, p, c => m(3).includes(c))); assert.equal((await lv())[n + 4], true, '中級・上級のすべてで最上級'); }
  t = await all(); for (const c of top) assert.ok(t.includes(c.title), c.title); assert.ok((await u('simStart', { id: top[0].id })).run); assert.equal((await u('ranking', { kind: 'ins', lv: 4 })).lv, 4); assert.equal((await u('home')).goal, null);
});
test('SQA監査員認定証: 条件を満たした級だけ発行でき、期限があり、あとから再表示できる', async () => {
  const { join, store, clock, svc } = app(); let u = await join('1009', '兵庫'); const again = async () => { const { token } = await svc.call('login', { emp: '1009', name: '兵庫', pw: 'password-1' }, { ip: 'z' }); u = (m, a) => svc.call(m, a, { token, ip: 'z' }); }, uid = store.getUserByEmp('1009').id, set = f => { const p = store.getProgress(uid) || newProgress(); f(p); store.putProgress(uid, p); }; await u('home'); await assert.rejects(u('licenceIssue', { lv: 2, name: '兵庫 花子' }), e => e.user); await assert.rejects(u('licenceIssue', { lv: 4, name: '兵庫 花子', sample: true }), e => e.user, '見本はおためしの人だけ');
  set(p => { A(C, p, c => c.track === 'in' || (c.kind === 'aud' && c.lv === 2)); for (const l of C.lessons.filter(l => l.s === 'audit')) p.lessons[l.id] = { done: 1 }; p.certs.audit = { best: .8, last: .8, at: clock.t }; }); await assert.rejects(u('licenceIssue', { lv: 3, name: '兵庫 花子' }), e => e.user, '上級はまだ'); await assert.rejects(u('licenceIssue', { lv: 2, name: '' }), e => e.user, '名前が要る');
  const x = await u('licenceIssue', { lv: 2, name: '兵庫 花子' }); assert.equal(x.name, '兵庫 花子'); assert.equal(x.level, '中級'); assert.ok(x.scope.length >= 1 && x.no && x.until > x.at + 360 * DAY && x.until < x.at + 370 * DAY); assert.ok(!JSON.stringify(x).includes('1009'), '従業員番号は載せない'); await assert.rejects(u('licenceIssue', { lv: 2, name: '兵庫 花子' }), e => e.user, '切れるまで、二重に出さない');
  assert.deepEqual((await u('licence')).list.map(y => y.no), [x.no]); const have = async () => (await u('licence')).levels.find(l => l.lv === 2), play = () => u('lessonDone', { id: C.lessons[0].id });
  clock.t = x.until - 10 * DAY; await again(); await play(); const h = (await have()).have; assert.ok(h.until > clock.t + 360 * DAY, '遊ぶと自動で延びる'); assert.equal(h.at, x.at, '取得日は変わらない');
  clock.t = h.until + DAY; await again(); await play(); let e = await have(); assert.ok(e.have.expired && !e.can && e.renew, '1 年遊ばないと切れ、遊んでも戻らない'); set(p => { p.certs.audit = { ...p.certs.audit, last: .8, at: clock.t }; }); e = await have(); assert.equal(e.can, true, '試験に合格し直すと、また出せる'); const y = await u('licenceIssue', { lv: 2, name: '兵庫 花子' }); assert.ok(y.no !== x.no && y.until > clock.t); const v = await join('1010', '須磨'); assert.equal((await v('licence')).list.length, 0, '他人の認定証は見えない');
});

test('試験: 途中の答えが残る。公式は週に 1 回。時間が過ぎたら自動で採点する', async () => {
  const { join, clock } = app(), u = await join('1004', '明石'), e = await u('examStart', { kind: 'level', lv: 1 }); assert.equal(e.qs.length, 10); assert.ok(!JSON.stringify(e).includes('"why"')); assert.ok(new Set(e.qs.map(q => q.s)).size >= 5);
  await u('examSave', { run: e.run, i: 2, a: 1 }); const g = await u('examGet', { run: e.run }); assert.equal(g.ans[2], 1); assert.equal((await u('examStart', { kind: 'level', lv: 2 })).run, e.run, '受験中の試験に戻す');
  const r = await u('examFinish', { run: e.run }); assert.equal(r.total, 10); assert.deepEqual(await u('examFinish', { run: e.run }), r, '二度出しても変わらない'); await assert.rejects(u('examStart', { kind: 'level', lv: 1 }), /受験済み/);
  const p = await u('examStart', { kind: 'level', lv: 1, official: false }); clock.t += 7 * 60e3; assert.equal((await u('examGet', { run: p.run })).done, true); clock.t += 7 * DAY; const w = await u('examStart', { kind: 'level', lv: 1 }); assert.notDeepEqual(w.qs, e.qs, '翌週は別の問題');
});

test('公式試験: 同じ週は全員が同じ問題・同じ並び', async () => { const { join } = app(), [a, b] = [await join('1005', '塩屋'), await join('1006', '舞子')], x = await a('examStart', { kind: 'level', lv: 2 }), y = await b('examStart', { kind: 'level', lv: 2 }); assert.deepEqual(x.qs, y.qs); });

test('全部の問題: どの問題を間違えても・合っても、記録が作れる', async () => {
  const { join, store, svc } = app(), u = await join('1007', '兵庫'), uid = store.getUserByEmp('1007').id; void svc;
  for (const q of C.questions) for (const ok of [false, true]) {
    const r = await u('quickStart'), run = store.getRun(r.run); run.data = { i: 0, log: [], items: [{ k: 'q', id: q.id, seed: 's' }] }; store.putRun(run); const v = await u('quickGet', { run: r.run }), G = grade(q, 's', v.q.type === 'choice' ? -1 : []);
    const o = await u('quickAnswer', { run: r.run, i: 0, conf: 'hi', a: ok ? (v.q.type === 'choice' ? G.right[0] : v.q.type === 'order' ? build(q, 's').key.perm.map((_, i) => i).sort((a, b) => build(q, 's').key.perm[a] - build(q, 's').key.perm[b]) : G.right) : v.q.type === 'choice' ? (G.right[0] + 1) % v.q.o.length : v.q.type === 'read' ? '0' : [] });
    assert.equal(o.ok, ok, q.id); if (!ok) { assert.equal(o.lost.id, q.trap); assert.ok(store.getProgress(uid).fug[q.trap].from.label.length > 4, q.id); } await u('quickGet', { run: r.run });
  }
});
