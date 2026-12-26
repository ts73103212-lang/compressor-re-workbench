import test from 'node:test'; import assert from 'node:assert/strict';
import { app, casesOf, openAll } from './kit.js'; import { bestPlay, finish } from '../core/bot.js'; import { C } from './kit.js';

test('100 人: 順位は上位 10 人の苗字と点だけ。11 位以下・従業員番号・他人の記録は、どの機能からも出ない', async () => {
  const A = app(), N = 100, K = '一二三四五六七八九十'; const name = i => `灘${K[Math.floor(i / 10)]}${K[i % 10]}`, emp = i => String(700000 + i * 37), us = [];
  for (let i = 0; i < N; i++) us.push(await A.join(emp(i), name(i)));
  const runs = []; for (let i = 0; i < N; i++) { const e = await us[i]('examStart', { kind: 'level', lv: 1 }); for (let q = 0; q < 10; q++) { const p = e.qs[q]; await us[i]('examSave', { run: e.run, i: q, a: p.type === 'choice' ? (i + q) % p.o.length : p.type === 'read' ? '1' : [0] }); } A.clock.t += 1000; runs.push(await us[i]('examFinish', { run: e.run })); }
  const board = [...runs.keys()].sort((x, y) => runs[y].score - runs[x].score || runs[x].secs - runs[y].secs || x - y), top = board.slice(0, 10).map(name);
  assert.ok(new Set(board.slice(0, 14).map(i => runs[i].score)).size < 8, '同点を含む');
  for (const i of [0, 37, 99, board[0], board[10], board[99]]) {
    const r = await us[i]('ranking', { kind: 'exam', lv: 1 }); assert.equal(r.top.length, 10); assert.deepEqual(r.top.map(x => x.name), top); for (const x of r.top) assert.deepEqual(Object.keys(x).filter(k => k !== 'me').sort(), ['name', 'score']); assert.equal(r.me.score, runs[i].score); assert.deepEqual(Object.keys(r.me), ['score']); assert.ok(!('total' in r) && !/count|人数/.test(JSON.stringify(r)));
    const mine = new Set([name(i)]), pub = new Set(top);
    for (const [m, a] of [['home'], ['library'], ['subject', { id: 'qc' }], ['exams'], ['cases'], ['history'], ['me'], ['info'], ['licence'], ['ranking', { kind: 'exam', lv: 1 }], ['ranking', { kind: 'ins', lv: 2 }], ['ranking', { kind: 'aud', lv: 3, back: 1 }], ['examGet', { run: runs[i].run }]]) {
      const t = JSON.stringify(await us[i](m, a)); for (let j = 0; j < N; j++) { if (j === i) continue; assert.ok(!t.includes(emp(j)), `${m} に他人の従業員番号`); if (t.includes(name(j))) assert.ok(m === 'ranking' && pub.has(name(j)) && !mine.has(name(j)), `${m} に他人の名前`); }
    }
    await assert.rejects(us[i]('examGet', { run: runs[(i + 1) % N].run }), /見つかりません/);
  }
});
test('登録: 従業員番号と苗字が必須。入館パスワードが違うと入れない。二重登録もできない', async () => {
  const { svc, join } = app(), R = a => svc.call('register', { emp: '3001', name: '灘', pw: 'password-1', code: 'gate-0000', ...a }, { ip: 'x' }); await assert.rejects(R({ emp: '' }), /従業員番号/); await assert.rejects(R({ emp: 'abc' }), /従業員番号/); await assert.rejects(R({ name: '' }), /苗字/); await assert.rejects(R({ name: '灘 太郎' }), /苗字/); await assert.rejects(R({ name: '<b>' }), /苗字/); await assert.rejects(R({ code: 'x' }), /入館/); await assert.rejects(R({ pw: 'short' }), /8 文字/); await R({}); await assert.rejects(R({}), /登録済み/); void join;
  await assert.rejects(svc.call('login', { emp: '3001', name: '須磨', pw: 'password-1' }, { ip: 'x' }), /どれかが違います/); await assert.rejects(svc.call('login', { emp: '9999', name: '灘', pw: 'password-1' }, { ip: 'x' }), /どれかが違います/); assert.ok((await svc.call('login', { emp: '３００１', name: '灘', pw: 'password-1' }, { ip: 'x' })).token, '全角の数字でも入れる');
});
test('続けて間違えると、しばらく入れない。ほかの人は入れる', async () => {
  const { svc, join, clock } = app(); await join('3002', '灘'); await join('3003', '須磨'); const L = (emp, name, pw, ip = 'z') => svc.call('login', { emp, name, pw }, { ip }); for (let i = 0; i < 8; i++) await assert.rejects(L('3002', '灘', 'xxxxxxxx'), /どれか/); await assert.rejects(L('3002', '灘', 'password-1'), /10 分/); assert.ok((await L('3003', '須磨', 'password-1')).token); clock.t += 11 * 60e3; assert.ok((await L('3002', '灘', 'password-1')).token);
});
test('名簿がある時は、番号と苗字の組が名簿と合う人だけ登録できる', async () => { const { svc } = app({ roster: new Map([['3004', '灘']]) }), R = (emp, name) => svc.call('register', { emp, name, pw: 'password-1', code: 'gate-0000' }, { ip: 'y' }); await assert.rejects(R('3004', '須磨'), /名簿/); assert.ok((await R('3004', '灘')).token); });
test('ログインしていない・期限切れ・ログアウト後は、何も見られない', async () => { const { svc, join, clock } = app(), u = await join('3005', '灘'); for (const m of ['home', 'me', 'ranking', 'cases', 'history']) await assert.rejects(svc.call(m, {}, {}), /ログイン/); await assert.rejects(svc.call('constructor', {}, {}), /できない操作/); clock.t += 15 * 864e5; await assert.rejects(u('home'), /ログイン/); });
test('検査・監査: 公式戦の事情でも、正しく調べて判定すれば高得点になる', async () => {
  const { join, store } = app(), u = await join('3006', '灘'); await u('home'); openAll(store, '3006'); for (const c of casesOf(await u('cases')).filter(c => c.official)) { const r = await u('simStart', { id: c.id, official: true }), s = store.getRun(r.run).data.s, d = C.C[c.id]; const best = finish(d, bestPlay(d, s.w).s); assert.ok(best.total >= 850, `${c.id}: ${best.total}`); }
});
