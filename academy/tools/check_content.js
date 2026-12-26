// 教材の点検: 書き間違い、答えの抜け、満点が取れない案件を見つける。使い方: node tools/check_content.js [案件id]
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { loadContent } from '../server/load.js';
import { build } from '../core/quiz.js';
import { worlds, start, view, answer, needs, index, act } from '../core/sim.js';
import { bestPlay, finish, shortPlay } from '../core/bot.js';

import { loadModel, raycast } from './model.js';

const C = await loadContent(), bad = [], warn = [], only = process.argv[2];
const err = (id, m) => bad.push(`${id}: ${m}`);
const FIG = ['mic', 'caliper', 'dial', 'control', 'hist', 'weld', 'frame', 'bars', 'flow', 'table', 'ndt', 'cast', 'grain', 'ss', 'temp', 'label', 'model', 'pg', 'coat', 'vib', 'trend', 'tube', 'patch'], CAT = [...C.subjects.map(s => s.id), 'prod', 'safe'];
const uniq = (n, a) => { const s = new Set(); for (const x of a) { if (s.has(x.id)) err(x.id, `${n}の id が重複`); s.add(x.id); } };
uniq('科目', C.subjects); uniq('型', C.traps); uniq('学習', C.lessons); uniq('問題', C.questions); uniq('案件', C.cases); uniq('用語', C.terms);
const text = (id, x, path = '') => { if (typeof x === 'string') { if (/<[a-z/]/i.test(x)) err(id, `HTML は使えない（${path}）`); if (/undefined|NaN/.test(x)) err(id, `文字の欠け（${path}）`); } else if (x && typeof x === 'object') for (const [k, v] of Object.entries(x)) text(id, v, `${path}.${k}`); };
const fig = (id, f) => { if (f && !FIG.includes(f.k)) err(id, `図 ${f.k} はない`); };

if (!only) {
  for (const q of C.questions) {
    if (!C.S[q.s]) err(q.id, `科目 ${q.s} がない`); if (!C.T[q.trap]) err(q.id, `trap ${q.trap} がない`); if (![1, 2, 3].includes(q.lv)) err(q.id, 'lv は 1〜3'); if (!q.src) err(q.id, 'src（出典の区別）がない');
    if (q.src && !/^(仮|実|一般)/.test(q.src)) err(q.id, 'src は 仮／実／一般 で始める');
    for (let i = 0; i < 60; i++) {
      const { pub, key, b } = build(q, 'check' + i); text(q.id, { q: pub.q, o: pub.o, why: b.why, ng: b.ng, scene: pub.scene }); fig(q.id, pub.fig);
      if (!b.why) err(q.id, 'why がない');
      if (pub.type === 'read') { if (!(key.v >= q.range[0] - .05 && key.v <= q.range[1] + .05)) err(q.id, '読みが範囲外'); continue; }
      if (new Set(pub.o).size !== pub.o.length) { err(q.id, '同じ選択肢がある'); break; }
      if (pub.type === 'choice' && !(b.a >= 0 && b.a < b.o.length)) { err(q.id, '答えの番号が範囲外'); break; }
      if (pub.type === 'multi' && !(Array.isArray(b.a) && b.a.length && b.a.every(x => x < b.o.length))) { err(q.id, '答えの番号が範囲外'); break; }
      if (!q.make) break;
    }
  }
  for (const l of C.lessons) {
    if (!C.S[l.s]) err(l.id, `科目 ${l.s} がない`); for (const d of l.drill) if (!C.Q[d]) err(l.id, `問題 ${d} がない`); if (!(l.hook?.a < l.hook?.o.length)) err(l.id, 'hook の答えがない'); if (!l.say?.pts?.length) err(l.id, 'say.pts がない'); if (!l.take) err(l.id, 'take がない');
    text(l.id, l); for (const c of l.cards) { fig(l.id, c.fig); if (!c.src) err(l.id, `カード「${c.h}」に src がない`); }
    const hit = l.say.pts.filter(p => p.w.some(w => l.say.model.includes(w))).length; if (hit < l.say.pts.length) err(l.id, `模範の説明が要点を ${hit}/${l.say.pts.length} しか満たさない`);
  }
  const names = new Map(), len = t => [...t].length;
  for (const w of C.terms) {
    text(w.id, w); fig(w.id, w.fig); if (!CAT.includes(w.s)) err(w.id, `分類 ${w.s} がない`); if (!w.t || !w.d || !w.m) err(w.id, 't・d・m のどれかがない'); if (!/^[ぁ-ゖー・]+$/.test(w.y || '')) err(w.id, `y（よみ）はひらがなで書く: ${w.y}`);
    if (!/^(仮|実|一般)/.test(w.src || '')) err(w.id, 'src は 仮／実／一般 で始める'); if (names.has(w.t)) err(w.id, `用語「${w.t}」が ${names.get(w.t)} と重複`); names.set(w.t, w.id); if (len(w.d || '') > 50) err(w.id, `d が長い（${len(w.d)} 字。50 字まで）`); if (len(w.m || '') > 220) err(w.id, `m が長い（${len(w.m)} 字）`);
    for (const r of w.rel || []) if (!C.W[r]) err(w.id, `rel ${r} がない`); if (w.l && !C.L[w.l]) err(w.id, `学習 ${w.l} がない`);
    if (w.x) { if (w.x.length !== 3) err(w.id, 'x は 3 つ'); const o = [w.d, ...w.x], n = o.map(len); if (new Set(o).size !== o.length) err(w.id, '同じ選択肢がある'); if (n[0] === Math.max(...n) && n[0] > 1.35 * [...n].sort((a, b) => b - a)[1]) err(w.id, `正解だけ長い（${n.join('/')}）`); if (o.some(t => t.includes(w.t) && w.t.length > 1)) err(w.id, '選択肢に用語そのものが入っている'); }
  }
  if (C.terms.length) for (const s of CAT) { const n = C.terms.filter(w => w.s === s && w.x).length; if (n < 20) warn.push(`${s}: 入門の 4 択が ${n} 問（20 問以上がほしい）`); }
  for (const t of C.traps) { const n = C.questions.filter(q => q.trap === t.id).length; if (n < 3) err(t.id, `この型の問題が ${n} 問しかない（3 問以上）`); }
  for (const s of C.subjects) { const n = C.questions.filter(q => q.s === s.id).length; if (n < 10) err(s.id, `問題が ${n} 問しかない（10 問以上）`); if (!C.lessons.some(l => l.s === s.id)) err(s.id, '学習がない'); if (!C.cases.some(c => c.learn.includes(s.id))) err(s.id, '関係する案件がない'); }
}
// 案件は 1 件ずつ別のプログラムで、4 件まで同時に調べる（全部で 1〜2 分）
if (!only) {
  const L = C.cases.map(c => c.id).reverse(), work = async () => { for (let id; (id = L.pop());) await new Promise(ok => execFile(process.execPath, [fileURLToPath(import.meta.url), id], { maxBuffer: 1 << 24 }, (e, o, x) => { for (const l of o.split('\n')) if (/^注意 /.test(l)) warn.push(l.slice(3)); else if (l && l !== '問題なし') console.log(l); if (e) bad.push(...(x.split('\n').filter(l => l.startsWith('  ')).map(l => l.trim()).concat(/直す所/.test(x) ? [] : [`${id}: ${x.slice(0, 300)}`]))); ok(); })); };
  await Promise.all([work(), work(), work(), work()]);
}
for (const c of only ? C.cases.filter(c => c.id === only) : []) {
  try {
    index(c); text(c.id, c); if (![1, 2, 3, 4].includes(c.lv)) err(c.id, 'lv は 1〜4'); if (c.lv < 4 && !c.hints?.length) err(c.id, 'hints（コミさんのひとこと）がない。最上級だけは要らない'); if (c.lv === 4 && c.hints?.length) err(c.id, '最上級に hints は付けない（コミさんはいない）');
    if (c.kind === 'ins' && !['in', 'out'].includes(c.track)) err(c.id, "track は 'in'（受入）か 'out'（出張）"); if (c.kind === 'aud' && c.track) err(c.id, '監査に track は書かない'); if (!(c.track === 'in' ? [1, 2] : [2, 3, 4]).includes(c.lv)) err(c.id, `級が仕事の区分に合わない（${c.track || '監査'} の lv${c.lv}）`);
    if (!c.risk?.length) err(c.id, 'risk（見落としやすいリスク）がない'); for (const r of c.risk || []) { if (!r.t || !r.tip) err(c.id, 'risk に t・tip が要る'); for (const e of [].concat(r.ev)) if (!index(c).src[e]) err(c.id, `risk の証拠 ${e} の出どころがない`); }
    for (const j of c.judge) if (!j.komi?.ok || !j.komi?.ng) err(c.id, `判定 ${j.id} に komi（ok・ng）がない`);
    if (/神戸製鋼|コベルコ|KOBELCO/i.test(JSON.stringify(c))) err(c.id, '実在の会社名が入っている'); if (/先輩/.test(JSON.stringify([c.brief, c.sub]))) err(c.id, '「先輩」は「コミさん」に直す');
    for (const x of c.learn) if (!C.S[x]) err(c.id, `科目 ${x} がない`);
    for (const j of c.judge) { if (!C.T[j.trap]) err(c.id, `判定 ${j.id} の trap ${j.trap} がない`); if (!C.S[j.s]) err(c.id, `判定 ${j.id} の科目がない`); if (j.req && !c.reqs[j.req]) err(c.id, `判定 ${j.id} の要求 ${j.req} がない`); }
    for (const e of c.events || []) { if (!c.cast[e.who]) err(c.id, `出来事 ${e.id} の人物がいない`); if (e.trap && !C.T[e.trap]) err(c.id, `出来事 ${e.id} の trap がない`); if (e.danger && !e.on) err(c.id, `出来事 ${e.id}: danger には on（起きる条件）が要る`); if (Math.max(...e.opts.map(o => o.sc ?? 1)) < 2) err(c.id, `出来事 ${e.id} に最善の選択肢（sc:2）がない`); }
    for (const r of Object.values(c.reqs)) if (!/^(仮|実|一般)/.test(r.src || '')) err(c.id, `要求の src は 仮／実／一般 で始める`);
    if (c.marks?.length) {
      const m = loadModel(c.model), P = c.marks.map(k => ({ k, h: raycast(m, k.ray)[0] }));
      for (const { k, h } of P) { if (!h) err(c.id, `印 ${k.id} の ray が製品に当たらない`); if (!k.opts.includes(k.is)) err(c.id, `印 ${k.id} の opts に正解「${k.is}」がない`); }
      for (const a of P) for (const b of P) if (a.k.id < b.k.id && a.h && b.h && !(a.k.when && b.k.when && Object.keys(a.k.when).some(q => b.k.when[q] && ![].concat(a.k.when[q]).some(v => [].concat(b.k.when[q]).includes(v)))) && Math.hypot(...a.h.p.map((x, i) => x - b.h.p[i])) < (a.k.size + b.k.size) / 2) err(c.id, `印 ${a.k.id} と ${b.k.id} が重なっている`);
    }
    const W = worlds(c), keys = Object.keys(c.world), used = JSON.stringify([c.judge.map(j => j.ans), c.events?.map(e => [e.on, e.when, e.opts]), c.judge.map(j => j.need), c.risk]);
    for (const k of keys) if (!used.includes(`"${k}"`)) warn.push(`${c.id}: world.${k} は判定や出来事に影響しない`);
    const pick = W.length > 40 ? W.filter((_, i) => i % Math.ceil(W.length / 40) === 0) : W, T = [], F = [], lows = [];
    for (const w of W) { const s = start(c, 'x', { world: w }); for (const j of c.judge) { const a = answer(s, j); if (!a) err(c.id, `${JSON.stringify(w)} で判定 ${j.id} の答えがない`); else if (!j.o[a.a]) err(c.id, `判定 ${j.id} の答えの番号が範囲外`); } if (JSON.stringify(view(c, s)).match(/undefined|？(?=[ 　／）（])/)) err(c.id, `${JSON.stringify(w)} の表示に欠け`); }
    const seen = new Set();
    for (const prior of ['none', 'caught', 'missed']) for (const w of prior === 'none' ? W : pick.slice(0, 6)) {
      const { s, acts, t } = bestPlay(c, w, { prior }), miss = []; F.push(t);
      for (const j of c.judge) { const z = needs(s, j); if (z && !z.some(e => e.every(x => s.ev.includes(x)))) miss.push(`${j.id}（${z.map(e => e.filter(x => !s.ev.includes(x)).join('+')).join(' か ')} が手に入らない）`); if (z) for (const e of z) { if (e.length > 3) err(c.id, `判定 ${j.id}: 1 組は 3 件まで`); for (const x of e) if (!index(c).src[x]) err(c.id, `判定 ${j.id}: 証拠 ${x} の出どころがない`); } }
      if (miss.length) { const m = miss.join('、'); if (!seen.has(m)) { seen.add(m); err(c.id, `${JSON.stringify(w)} で ${m}`); } continue; }
      const r = finish({ ...c, budget: 1e6 }, s); if (JSON.stringify(r).includes('？"') === false && r.total < 950) lows.push([r.total, JSON.stringify(w), JSON.stringify(r.parts)]);
      if (!r.risk.length) err(c.id, `${JSON.stringify(w)} で成り立つ risk がない`); for (const q of r.risk) if (!q.got) err(c.id, `${JSON.stringify(w)} で risk「${q.t.slice(0, 20)}」の証拠が手に入らない`);
      if (/\{\{|undefined/.test(JSON.stringify(r))) err(c.id, `${JSON.stringify(w)} の講評に欠け`);
      if (prior === 'none' && pick.includes(w)) { const q = shortPlay(c, w, acts, {}); if (!q) err(c.id, `${JSON.stringify(w)} で短い手順が作れない`); else { T.push(q.t); if (!q.fit) err(c.id, `${JSON.stringify(w)} は最短でも ${q.t} 分かかり、持ち時間 ${c.budget} 分に入らない`); } }
    }
    if (lows.length) err(c.id, `全部やっても 950 点に届かない組が ${lows.length}: ${lows[0].join(' ')}`);
    const ans = c.judge.map(j => new Set(W.map(w => answer(start(c, 'x', { world: w }), j).a)).size); c.judge.forEach((j, i) => { if (ans[i] < 2) warn.push(`${c.id}: 判定 ${j.id} の答えがいつも同じ`); });
    console.log(`${c.id.padEnd(13)} 世界 ${String(W.length).padStart(3)} 通り  最短手順 ${Math.min(...T)}〜${Math.max(...T)} 分、全部やると ${Math.min(...F)}〜${Math.max(...F)} 分 / 持ち時間 ${c.budget} 分`);
  } catch (e) { err(c.id, e.stack.split('\n').slice(0, 3).join(' | ')); }
}
if (!only) console.log(`用語 ${C.terms.length}  科目 ${C.subjects.length}  学習 ${C.lessons.length}  問題 ${C.questions.length}  型 ${C.traps.length}  案件 ${C.cases.length}`);
for (const w of warn) console.log('注意 ' + w);
if (bad.length) { console.error(`\n直す所 ${bad.length} 件`); for (const b of bad.slice(0, 40)) console.error('  ' + b); process.exit(1); }
console.log('問題なし');
