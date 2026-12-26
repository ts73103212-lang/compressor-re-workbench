import test from 'node:test'; import assert from 'node:assert/strict';
import { C, app, DAY } from './kit.js'; import { key } from '../core/search.js'; import { encode, decodeAll } from '../core/code.js';

const has = (r, t) => r.terms.some(w => w.t === t), first = r => r.terms[0]?.t;
test('辞書: かな・カナ・全角・長音・打ち間違い・別名のどれでも見つかる', async () => {
  const { join } = app(), u = await join('3001', '灘'), q = t => u('dict', { q: t });
  for (const [t, w] of [['のぎす', 'ノギス'], ['ノギース', 'ノギス'], ['ＳＳ４００', 'SS400'], ['ss 400', 'SS400'], ['ようせつあーく', 'アーク溶接'], ['アーク熔接', 'アーク溶接'], ['マイクロメーター', 'マイクロメータ'], ['まいくろ', 'マイクロメータ'], ['チューブシート', '管板'], ['かんばん', '管板'], ['tube sheet', '管板'], ['せんばん', '旋盤'], ['カラーチェック', 'PT'], ['しんとうたんしょう', 'PT'], ['ようせつぼー', '溶接棒'], ['ピストンロット', 'ピストンロッド'], ['ねつこうかんき', '熱交換器'], ['ＩＳＯ9001', 'ISO 9001'], ['ミルシート', 'ミルシート']]) { const r = await q(t); const hit = r.terms.slice(0, 4).map(x => x.t); assert.ok(hit.some(x => x === w || x.startsWith(w) || x.includes(w)), `「${t}」→ ${hit.join('、')}（ほしいのは ${w}）`); }
  const e = await q(''); assert.ok(e.cats.length >= 10); assert.equal((await q('ぺらぺらぽんぽん')).terms.length, 0); void has; void first;
});
test('辞書: どの用語も、見出しで引くと 3 番目までに出る', async () => { const { join } = app(), u = await join('3002', '須磨'), ng = []; for (const w of C.terms) for (const t of [w.t, w.y]) { const r = await u('dict', { q: t }); if (!r.terms.slice(0, 3).some(x => x.id === w.id)) ng.push(`${t} → ${r.terms.slice(0, 3).map(x => x.t)}`); } assert.deepEqual(ng, []); });
test('辞書: 解いた問題だけが検索に出て、答えと解説を見返せる', async () => {
  const { join, store } = app(), u = await join('3003', '垂水'), l = await u('lesson', { id: 'weld-1' }), id = C.L['weld-1'].drill[0], word = C.Q[id].q.slice(0, 14); assert.equal((await u('dict', { q: word })).qs.length, 0); await assert.rejects(u('solved', { id }), /まだ解いていない/);
  await u('lessonAnswer', { id: 'weld-1', i: 0, a: 0, conf: 'lo' }); const r = await u('dict', { q: word }); assert.ok(r.qs.some(x => x.id === id), JSON.stringify(r.qs)); assert.ok((await u('solved', { id })).why); void l; void store;
  const L = C.L['weld-1']; await u('lessonDone', { id: L.id }); const d = await u('dict', { q: L.title }); assert.equal(d.lessons[0].id, L.id); assert.ok(d.lessons[0].at, '学んだ日が出る');
});
test('用語の画面: 関連する言葉・学習が引ける。調べた語は「最近」に残る', async () => { const { join } = app(), u = await join('3004', '明石'), w = C.terms.find(x => x.rel?.length && x.l), t = await u('term', { id: w.id }); assert.ok(t.rel.length && t.lessons.length); assert.equal((await u('dict')).recent[0].id, w.id); assert.equal(key('ＴＩＧ・溶接　'), 'tig溶接'); });

test('成績コード: 送って取り込むと順位に並び、従業員番号は入らない。書き換えると読めない', async () => {
  const A = app({ offline: true }), B = app({ offline: true }), a = await A.join('700123', '灘'), b = await B.join('700456', '須磨'); assert.equal((await a('codeMine')).code, null);
  for (const [u, n] of [[a, 7], [b, 3]]) { const e = await u('examStart', { kind: 'level', lv: 0 }); for (let i = 0; i < n; i++) await u('examSave', { run: e.run, i, a: 0 }); await u('examFinish', { run: e.run }); }
  const m = await a('codeMine'); assert.match(m.code, /^KQA[A-Za-z0-9]+\.$/); assert.ok(!JSON.stringify(decodeAll(m.code)).includes('700123')); const r = await b('codeAdd', { t: `今週の成績です。\n${m.code}\nよろしく` }); assert.deepEqual(r.names, ['灘']);
  const k = await b('ranking', { kind: 'exam', lv: 0 }); assert.equal(k.top.length, 2); assert.ok(k.top.some(x => x.name === '灘' && !x.me)); assert.deepEqual(Object.keys(k.top.find(x => !x.me)).sort(), ['name', 'score']);
  await b('codeAdd', { t: m.code }); assert.equal((await b('ranking', { kind: 'exam', lv: 0 })).top.length, 2, '二度入れても増えない'); await assert.rejects(b('codeAdd', { t: m.code.replace(/.(?=\.$)/, c => (c === 'x' ? 'y' : 'x')) }), /途中で切れている/); await assert.rejects(b('codeAdd', { t: 'こんにちは' }), /見つかりません/); assert.equal((await b('codeAdd', { t: (await b('codeMine')).code })).mine, 1);
  const w = await b('codeMine'); assert.equal((await b('codeDrop', { id: w.people[0].id })).people.length, 0); assert.equal((await b('ranking', { kind: 'exam', lv: 0 })).top.length, 1); B.clock.t += 60 * DAY; const { token } = await B.svc.call('login', { emp: '700456', name: '須磨', pw: 'password-1' }, { ip: 'z' }); assert.equal((await B.svc.call('codeAdd', { t: m.code }, { token })).old, 1, '古い週は飛ばす');
});
test('成績コード: 取り込んだ人が多くても、見せるのは上位 10 人まで', async () => { const { join } = app({ offline: true }), u = await join('700789', '垂水'); let t = ''; for (let i = 0; i < 30; i++) t += encode({ week: '2026-W49', name: '同僚' + 'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほ'[i], who: 1000 + i, list: [{ kind: 'ins', lv: 1, score: 500 + i * 10, tie: 40 }] }) + ' '; const r = await u('codeAdd', { t }); assert.equal(r.names.length, 30); const k = await u('ranking', { kind: 'ins', lv: 1 }); assert.equal(k.top.length, 10); assert.equal(k.top[0].score, 790); });
