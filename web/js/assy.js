// 組立: 部品の追加・取り外し・配置、経路の編集
import { S, h, fill, btn, num, unitOf, run, api, P, setP, part, edit, src, tag, toast, pathLen } from './ui.js';

/* 画面に残す状態。add=追加の下書き、move=3D で配置し直している部品の iid、paths=経路の下書き（iid ごと） */
export const A = { add: null, move: null, paths: new Map(), center: false };
const KINDS = ['静機器', '配管', '計装', '補機', 'その他'], KADD = ['配管', '計装', '静機器', '補機', 'その他'];
export const catRank = c => KINDS.indexOf(c);                                   // 一覧の並び順（機種の本体部品が先頭）
const addRank = c => (KADD.indexOf(c) + 9) % 9;                                  // 追加の時の並び順（本体部品は最後）
const txt = x => String(+(+x).toFixed(2));
const post = b => run(() => api(P('/parts'), { body: b }));
const hasPath = t => S.meta.parts[t].params.find(q => q.kind === 'path');
const IDM = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
export const toUnit = (M, p) => [0, 1, 2].map(k => M[k] * p[0] + M[4 + k] * p[1] + M[8 + k] * p[2] + M[12 + k]);
export const toPart = (M, p) => { const d = [0, 1, 2].map(k => p[k] - M[12 + k]); return [0, 1, 2].map(k => M[4 * k] * d[0] + M[4 * k + 1] * d[1] + M[4 * k + 2] * d[2]); };

// ---------------- 位置と向き（どの部品にも使える） ----------------
// 配置の値 st = { p: 位置, z: 向き, rot: 向きを軸にした回転[度], on: 取付先 }
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], crs = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], nrm = a => { const l = Math.hypot(...a) || 1; return a.map(q => q / l); };
const zero = z => { const k = Math.abs(z[2]) < .9 ? [0, 0, 1] : [1, 0, 0], d = dot(k, z); return nrm(k.map((q, i) => q - d * z[i])); };   // 回転 0 の時の x 軸（サーバーの to_place と同じ決め方）
/* 配置の値 → [位置, z軸, x軸]（View3D.pose / overlay にそのまま渡せる） */
export function axesOf(st) { const z = nrm(st.z), x = zero(z), y = crs(z, x), a = (st.rot || 0) * Math.PI / 180; return [st.p, z, x.map((q, i) => q * Math.cos(a) + y[i] * Math.sin(a))]; }
/* 部品の今の配置 → 配置の値 */
export function placeOf(iid) { const q = part(iid), M = q.matrix, z = M.slice(8, 11), x = M.slice(0, 3), k = zero(z); return { p: M.slice(12, 15), z, rot: +(Math.atan2(dot(crs(z, k), x), dot(k, x)) * 180 / Math.PI).toFixed(3) + 0, on: q.place?.on || '' }; }

const DIR = [['上（+Z）', [0, 0, 1]], ['下（−Z）', [0, 0, -1]], ['+X', [1, 0, 0]], ['−X', [-1, 0, 0]], ['+Y', [0, 1, 0]], ['−Y', [0, -1, 0]]];
export function nIn(k, v, label, f, o = {}) {
  const go = e => { const x = e.target.value.trim(), n = +x; if (x === '' || !Number.isFinite(n)) { e.target.classList.add('err'); e.target.title = '数値を入力してください'; return; } e.target.classList.remove('err'); e.target.title = ''; f(n); };
  return h('input', { 'data-k': k, inputmode: 'decimal', value: txt(v), 'aria-label': label, disabled: o.off, [o.live ? 'oninput' : 'onchange']: go, onfocus: e => e.target.select(), onkeydown: e => { if (e.key === 'Enter') e.target.blur(); if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); e.target.value = txt((+e.target.value || 0) + (e.shiftKey ? 10 : 1) * (o.step || 1) * (e.key === 'ArrowUp' ? 1 : -1)); if (o.live) go(e); } } });
}
/* 取付先の選択欄 [見出し, 選択欄]。追加した部品は取付先に選べない */
export function parentForm(st, change, id = 'pl') {
  const G = {}; for (const q of S.p.parts) if (!q.extra) (G[q.category] ||= []).push(q);
  return [h('span', { title: '取付先を選ぶと、その部品が動いた時に一緒に動きます' }, '取付先'), h('select', { 'data-k': id + 'on', 'aria-label': '取付先', onchange: e => { st.on = e.target.value; change(); } }, h('option', { value: '' }, 'なし（ユニットに固定）'), Object.entries(G).sort((a, b) => catRank(a[0]) - catRank(b[0])).map(([g, L]) => h('optgroup', { label: g }, L.map(q => h('option', { value: q.iid, selected: q.iid === st.on }, q.name)))))];
}
/* 位置・向きの入力欄。st を書き換えて change() を呼ぶ。
   o = { id: 欄の識別名, live: 入力中も呼ぶ, parent: 取付先も選ぶ, redraw: 欄を作り直す } */
export function placeForm(st, change, o = {}) {
  const id = o.id || 'pl', ax = 'XYZ'.split(''), d = DIR.findIndex(q => dot(q[1], nrm(st.z)) > .99999), re = () => { change(); o.redraw?.(); };
  return h('div.pf', null, o.parent && parentForm(st, re, id),
    h('span', null, '位置 mm'), h('div.xyz', null, ax.map((a, i) => h('label', null, a, nIn(id + 'p' + i, st.p[i], `位置 ${a}`, v => { st.p = st.p.map((q, j) => j === i ? v : q); change(); }, { live: o.live })))),
    h('span', { title: '部品の基準軸（取付面の法線・管の軸など）を向ける方向' }, '向き'), h('div.row', null, h('select', { 'data-k': id + 'd', style: { flex: 1 }, onchange: e => { if (e.target.value !== '') { st.z = [...DIR[+e.target.value][1]]; re(); } } }, DIR.map((q, i) => h('option', { value: i, selected: i === d }, q[0])), h('option', { value: '', selected: d < 0, disabled: d >= 0 }, d < 0 ? `斜め（${nrm(st.z).map(q => q.toFixed(3)).join(', ')}）` : '斜め（3D の面で指定）'))),
    h('span', { title: '向きを軸にして回す角度' }, '回転 °'), h('div.row', null, h('div', { style: { width: '84px' } }, nIn(id + 'r', st.rot || 0, '回転', v => { st.rot = v; change(); }, { live: o.live, step: 5 })), btn('−90°', () => { st.rot = turn(st.rot - 90); re(); }, { cls: 'sm' }), btn('＋90°', () => { st.rot = turn(st.rot + 90); re(); }, { cls: 'sm' })));
}
const turn = a => ((a + 180) % 360 + 360) % 360 - 180;
/* 3D の面をクリックして st の位置と向き（法線）を受け取る。o = { skip: 選択の対象から外す iid, parent: 取付先も入れる } */
export function capturePlace(ctx, st, done, o = {}) {
  ctx.V?.capture(q => { st.p = (A.center && q.c || q.p).map(v => +v.toFixed(2)); st.z = q.n; if (o.parent) { const b = part(q.iid); st.on = b.extra ? b.place.on : b.iid; } done(q); }, { skip: o.skip });
}
const centerBox = ctx => h('label.chk', { title: 'フランジ面のように平らな面をクリックした時、クリックした点ではなく面の中心に合わせます' }, h('input', { type: 'checkbox', checked: A.center, onchange: e => { A.center = e.target.checked; ctx.render(); } }), '平らな面は中心に合わせる');

// ---------------- 経路の入力（追加・編集で共用） ----------------
const newPath = (P, o = {}) => ({ pts: P.map(p => p.map(txt)), sel: null, raw: null, orth: true, off: 0, pick: null, ...o });
const DIA = { line: v => v.dn * 1.1, tubing: v => v.od, cable: v => v.od };
/* 入力の誤りを、直し方と一緒に返す。{P: 数値の点列 または null, err: [[行, 文]]} */
export function checkPath(type, v, pts) {
  const err = [], P = pts.map((r, i) => r.map((x, k) => { const n = String(x).trim() === '' ? NaN : +x; if (!Number.isFinite(n)) err.push([i, `点 ${i + 1} の ${'XYZ'[k]} が数値ではありません`]); else if (Math.abs(n) > 30000) err.push([i, `点 ${i + 1} の ${'XYZ'[k]} は ±30000 mm 以内で入力してください`]); return n; }));
  if (pts.length < 2) err.push([-1, pts.length ? '終点がありません。もう 1 点以上入力してください' : '点がありません。2 点以上入力するか、「3D で点を追加」を使ってください']);
  if (err.length) return { P: null, err };
  const D = (a, b) => a.map((q, i) => b[i] - q), r = type === 'line' ? { ロ: 1.5, シ: 1, 曲: 3 }[String(v.el)[0]] * v.dn : 0;
  for (let i = 1; i < P.length; i++) if (Math.hypot(...D(P[i - 1], P[i])) < .5) err.push([i, `点 ${i} と点 ${i + 1} が同じ位置です。どちらかを消してください`]);
  if (err.length) return { P: null, err };
  const Q = [0]; for (let i = 1; i < P.length - 1; i++) if (dot(nrm(D(P[Q.at(-1)], P[i])), nrm(D(P[i], P[i + 1]))) < Math.cos(Math.PI / 180)) Q.push(i); if (P.length > 1) Q.push(P.length - 1);
  const T = Q.map((k, j) => { if (!j || j === Q.length - 1) return 0; const t = Math.acos(Math.max(-1, Math.min(1, dot(nrm(D(P[Q[j - 1]], P[k])), nrm(D(P[k], P[Q[j + 1]])))))); if (t > Math.PI * 150 / 180) err.push([k, `点 ${k + 1} で折り返しています。間に点を足して、ゆるやかに曲げてください`]); return r * Math.tan(t / 2); });
  if (!err.length) for (let j = 1; j < Q.length; j++) { const L = Math.hypot(...D(P[Q[j - 1]], P[Q[j]])), w = T[j - 1] + T[j]; if (L < w - 1e-6) err.push([Q[j], `点 ${Q[j - 1] + 1} と点 ${Q[j] + 1} の間（${num(L, 0)} mm）が短く、エルボが入りません。${num(Math.ceil(w), 0)} mm 以上必要です（あと ${num(Math.ceil(w - L), 0)} mm）`]); }
  return { P: err.length ? null : P, err };
}
const parseRaw = s => s.split(/[\n;]/).map(r => r.trim()).filter(Boolean).map(r => { const q = r.split(/[\s,、，\t]+/).filter(x => x !== ''); while (q.length < 3) q.push(''); return q.slice(0, 3); });
/* 直前の点から直角に曲げて結ぶための中間点。前の区間の向きを優先する */
function elbow(P, b) {
  const a = P.at(-1); if (!a) return [b]; const d = b.map((q, i) => q - a[i]), l = P.length > 1 ? a.map((q, i) => q - P.at(-2)[i]) : null, k = l ? l.map(Math.abs).indexOf(Math.max(...l.map(Math.abs))) : -1, w = i => i !== k ? 0 : l[k] * d[k] > 0 ? 1 : -1;   // 逆戻りになる向きは最後に回す
  const o = [0, 1, 2].filter(i => Math.abs(d[i]) > 5).sort((i, j) => w(j) - w(i) || Math.abs(d[j]) - Math.abs(d[i])), out = []; let c = [...a]; for (const i of o) { c = [...c]; c[i] = b[i]; out.push(c); } return out;
}
function pathBox(ctx, d, type, vals, change) {
  const re = () => { change(); ctx.render(); }, box = h('div'), note = h('div', { id: 'pterr', role: 'status' });
  const say = () => { const c = checkPath(type, vals(), d.pts), E = d.server && !c.err.length ? [[-1, d.server]] : c.err; fill(note, E.length ? h('div.note.ng', null, E.slice(0, 4).map(q => h('div', null, q[1])), E.length > 4 ? h('div', null, `ほか ${E.length - 4} 件`) : null) : h('div.small.mut', null, `✓ ${d.pts.length} 点・延長 ${num(pathLen(c.P), 0)} mm`)); [...box.querySelectorAll('tr[data-i]')].forEach(t => t.classList.toggle('bad', c.err.some(q => q[0] === +t.dataset.i))); [...box.querySelectorAll('td[data-l]')].forEach(t => { const i = +t.dataset.l, a = d.pts[i], b = d.pts[i + 1]; const L = b && Math.hypot(...a.map((q, k) => b[k] - q)); t.textContent = Number.isFinite(L) ? num(L, 0) : ''; }); };
  d.say = say;
  if (d.raw != null) add(h('textarea', { 'data-k': 'praw', rows: Math.min(Math.max(d.pts.length + 2, 5), 14), style: { width: '100%', fontFamily: 'ui-monospace,Consolas,monospace' }, 'aria-label': '経路点。1 行に x, y, z', placeholder: '0, 0, 500\n600, 0, 500\n600, 0, 1200', value: d.raw, oninput: e => { d.raw = e.target.value; d.pts = parseRaw(d.raw); say(); change(); } }), h('p.small.mut', null, '1 行に 1 点、「x, y, z」の順に入力します。表計算ソフトから貼り付けられます。'));
  else add(h('div.scrollx', { style: { maxHeight: '330px', overflowY: 'auto' } }, h('table.t.pth', null, h('thead', null, h('tr', null, ['点', 'X', 'Y', 'Z', '次まで', ''].map(t => h('th', { title: t === '次まで' ? '次の点までの距離 mm' : null }, t)))), h('tbody', null, d.pts.map((r, i) => h('tr', { 'data-i': i, cls: d.sel === i ? 'hit' : '', onclick: e => { if (e.target.tagName === 'BUTTON') return; if (d.sel !== i) { d.sel = i; [...e.currentTarget.parentNode.children].forEach((t, j) => t.classList.toggle('hit', j === i)); change(); } } },
    h('td', null, i + 1), r.map((x, k) => h('td', null, h('input', { 'data-k': `pt${i}.${k}`, inputmode: 'decimal', value: x, 'aria-label': `点 ${i + 1} ${'XYZ'[k]}`, onfocus: e => { e.target.select(); if (d.sel !== i) { d.sel = i; [...e.target.closest('tbody').children].forEach((t, j) => t.classList.toggle('hit', j === i)); change(); } },
      oninput: e => { d.pts[i][k] = e.target.value; say(); change(); }, onpaste: e => { const L = parseRaw(e.clipboardData.getData('text')); if (L.length > 1 || (L[0] && L[0][1] !== '')) { e.preventDefault(); d.pts.splice(i, L.length, ...L); re(); } },
      onkeydown: e => { if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); e.target.value = d.pts[i][k] = txt((+e.target.value || 0) + (e.shiftKey ? 10 : 1) * (e.key === 'ArrowUp' ? 1 : -1)); say(); change(); } else if (e.key === 'Enter') { e.preventDefault(); box.querySelector(`[data-k="pt${i + 1}.${k}"]`)?.focus(); } } }))),
    h('td.r.mut', { 'data-l': i }), h('td', { style: { whiteSpace: 'nowrap' } }, h('button.ib', { title: 'この点の後ろに点を足す', 'aria-label': `点 ${i + 1} の後ろに追加`, onclick: () => { const a = d.pts[i], b = d.pts[i + 1], z = d.pts[i - 1]; d.pts.splice(i + 1, 0, b ? a.map((q, j) => txt((+q + +b[j]) / 2)) : z ? a.map((q, j) => txt(2 * q - z[j])) : [...a]); d.sel = i + 1; re(); } }, '＋'), h('button.ib', { title: 'この点を消す', 'aria-label': `点 ${i + 1} を消す`, onclick: () => { d.pts.splice(i, 1); d.sel = null; re(); } }, '✕'))))))));
  function add(...c) { box.append(...c); }
  const pk = (k, t, tip, off) => btn(t, () => { d.pick = d.pick === k ? null : k; ctx.render(); }, { cls: 'sm' + (d.pick === k ? ' on' : ''), title: tip, disabled: off, 'aria-pressed': d.pick === k });
  queueMicrotask(say);
  return h('div', null, box, h('div.row', { style: { margin: '7px 0' } }, pk('add', '📍 3D で点を追加', '3D の面をクリックした所に点を足します。行を選んでいる時はその後ろに入ります'), pk('move', '3D で選んだ点を動かす', '表で行を選んでから、3D の面をクリックします'), d.raw == null && btn('＋ 行', () => { const a = d.pts.at(-1); d.pts.push(a ? [...a] : ['0', '0', '0']); d.sel = d.pts.length - 1; re(); }, { cls: 'sm', title: '最後に点を足す' }), btn(d.raw == null ? '文字で入力' : '表で入力', () => { d.raw = d.raw == null ? d.pts.map(r => r.join(', ')).join('\n') : null; ctx.render(); }, { cls: 'sm' })),
    d.pick && h('div.note', null, d.pick === 'add' ? '3D の面を順にクリックしてください。終わったら Esc、または同じボタンをもう一度押します。' : '表で動かす点の行を選び、新しい位置を 3D でクリックしてください。', h('div.row', { style: { marginTop: '5px' } }, h('label.row', { title: '面からこの距離だけ離した所に点を置きます（管の半径＋すきま）' }, '面から離す', h('span.off', null, nIn('poff', d.off, '面から離す距離', v => { d.off = v; }, { live: true })), 'mm'), d.pick === 'add' && h('label.chk', { title: '直前の点から X・Y・Z の向きに沿って曲げ、間の点も自動で入れます' }, h('input', { type: 'checkbox', checked: d.orth, onchange: e => { d.orth = e.target.checked; } }), '直角に曲げて結ぶ'), centerBox(ctx))),
    note);
}
function pathHit(d, q) {
  const b = (A.center && q.c || q.p).map((v, i) => +(v + q.n[i] * d.off).toFixed(1)); if (d.raw != null) d.raw = null;
  if (d.pick === 'move') { if (d.sel != null) d.pts[d.sel] = b.map(txt); return; }
  const at = d.sel == null ? d.pts.length : d.sel + 1, end = at === d.pts.length, L = d.orth && end ? elbow(d.pts.map(r => r.map(Number)), b) : [b]; d.pts.splice(at, 0, ...L.map(r => r.map(txt))); d.sel = at + L.length - 1;
}

// ---------------- 3D の仮表示とクリックの受け取り ----------------
let ot;
/* 今の状態に合わせて、クリックの受け取り・仮表示・案内を整える */
export function sync(ctx) {
  const V = ctx.V; if (!V) return; const d = A.add, i = S.sel, pd = d ? d.path : A.paths.get(i), re = () => ctx.render();
  let tip = '';
  if (pd?.pick) { V.capture(q => { pathHit(pd, q); pd.server = null; re(); }, { skip: d ? null : i }); tip = pd.pick === 'add' ? '面をクリックして経路の点を足します（Esc で終わる）' : '表で選んだ点（青い印）を、クリックした面へ動かします（Esc で終わる）'; }
  else if (d?.type && d.pick) { capturePlace(ctx, d.st, re, { parent: true }); tip = '取り付ける面をクリックしてください。何度でもやり直せます（Esc で終わる）'; }
  else if (!d && A.move && A.move === i) { const st = placeOf(i); capturePlace(ctx, st, () => place(st), { parent: true, skip: i }); tip = `「${part(i).name}」を取り付ける面をクリックしてください（Esc で終わる）`; }
  else V.capture(null);
  ctx.hint(tip); show(ctx);
}
function show(ctx) {
  clearTimeout(ot); ot = setTimeout(async () => {
    const V = ctx.V, d = A.add, pd = d ? d.path : A.paths.get(S.sel); if (!V) return; if ((!d?.type && !pd) || S.step !== 'model') { V.overlay('edit', null); return; }
    const type = d ? d.type : part(S.sel).type, vals = d ? { ...S.meta.parts[type].params.reduce((a, q) => (a[q.key] = q.default, a), {}), ...d.vals } : S.p.V[S.sel], o = { points: [], lines: [], arrows: [] };
    if (pd) {
      const c = checkPath(type, vals, pd.pts), P = pd.pts.map(r => r.map(Number)).filter(r => r.every(Number.isFinite)); o.points = P.map((p, i) => ({ p, text: i + 1, color: i === pd.sel ? '#1565d8' : '#d9480f' })); o.lines = [{ pts: P }];
      if (c.P) { const M = d ? IDM : part(S.sel).matrix, L = c.P.map(p => toPart(M, p)); try { pd.server = null; await V.overlay('edit', { ...o, ghosts: [{ type, values: { ...vals, path: L }, at: M }] }); pd.say?.(); return; } catch (e) { pd.server = e.message; pd.say?.(); } }
    } else { const at = axesOf(d.st); o.arrows = [{ p: at[0], d: at[1] }]; try { d.err = ''; await V.overlay('edit', { ...o, ghosts: [{ type, values: vals, at }] }); fill(document.getElementById('adderr') || h('i')); return; } catch (e) { d.err = e.message; fill(document.getElementById('adderr') || h('i'), h('div.note.ng', null, e.message)); } }
    V.overlay('edit', o);
  }, 160);
}
async function place(st) { const i = S.sel, p = await post({ op: 'place', iid: i, place: st }); if (p) setP(p, 'edit'); }
/* 途中の操作をやめる（Esc）。やめる物があれば true */
export function esc(ctx) { const pd = A.add ? A.add.path : A.paths.get(S.sel); if (pd?.pick) pd.pick = null; else if (A.add?.pick) A.add.pick = false; else if (A.move) A.move = null; else if (A.add) A.add = null; else return false; ctx.render(); return true; }

// ---------------- 部品の追加 ----------------
/* from を指定すると、その部品と同じ種類・寸法で始める */
export function startAdd(ctx, from) {
  const q = from && part(from), M = q?.matrix; A.move = null; A.add = { q: '', type: null, name: '', vals: {}, st: { p: [0, 0, 0], z: [0, 0, 1], rot: 0, on: '' }, path: null, pick: false, err: '' };
  if (q) { choose(q.type); A.add.name = q.name.slice(0, 54) + ' の複製'; A.add.from = q.name; const V = S.p.V[from]; for (const x of S.meta.parts[q.type].params) if (x.kind !== 'path') A.add.vals[x.key] = V[x.key]; if (A.add.path) A.add.path = newPath(V.path.map(p => toUnit(M, p)), { off: A.add.path.off }); else { A.add.st = { ...placeOf(from), on: q.extra ? q.place.on : '' }; A.add.st.p = A.add.st.p.map((v, i) => +(v + (i === 2 ? 0 : 100)).toFixed(1)); } }
  ctx.render();
}
function choose(t) {
  const d = A.add, C = S.meta.parts[t]; d.type = t; d.vals = {}; d.err = ''; d.dop = false; const n = S.p.parts.filter(q => q.type === t).length; if (!d.name || d.auto) { d.name = `${C.name} ${n + 1}`; d.auto = true; }
  const v = C.params.reduce((a, q) => (a[q.key] = q.default, a), {}); d.path = hasPath(t) ? newPath([], { pick: 'add', off: Math.round((DIA[t]?.(v) || 20) / 2 + (t === 'line' ? 20 : 3)) }) : null; d.pick = !d.path; if (['gasket', 'boltset', 'valve', 'relief', 'bellows', 'filter', 'tee'].includes(t)) A.center = true; else A.center = false;
  if (!d.path && !d.st.p.some(Boolean)) d.st.p = [0, 0, Math.round(S.p.parts.find(q => q.iid === 'base') ? topOf('base') : 0)];
}
const topOf = i => { const v = S.view?.items.get(i); return v ? S.view.wbox(v).max.z : 0; };
export function addPanel(box, ctx) {
  const d = A.add, re = () => ctx.render(), stop = () => { A.add = null; re(); };
  if (!d.type) {
    const lst = h('div.kinds'), draw = () => { const w = d.q.trim().toLowerCase(), G = {}; for (const [t, C] of Object.entries(S.meta.parts)) if (!w || (C.name + C.category + t).toLowerCase().includes(w)) (G[C.category] ||= []).push([t, C]); const K = Object.entries(G).sort((a, b) => addRank(a[0]) - addRank(b[0]));
      fill(lst, K.length ? K.map(([g, L]) => [h('h4', null, g), h('div.kg', null, L.map(([t, C]) => h('button', { type: 'button', 'data-t': t, onclick: () => { choose(t); re(); } }, h('i', { style: { background: C.color } }), C.name)))]) : h('p.empty', null, `「${d.q}」に合う種類はありません`)); };
    draw(); fill(box, h('div.card', null, h('h3', null, '部品を追加', h('span.sp'), btn('やめる', stop, { cls: 'sm' })), h('p.small.mut', { style: { marginBottom: '7px' } }, '追加する部品の種類を選んでください。型にない機器は「汎用機器（外形）」で大きさだけを置けます。'), h('input', { type: 'search', 'data-k': 'kq', placeholder: '種類を絞り込む（例: 弁、ガス、ケーブル）', value: d.q, style: { width: '100%' }, oninput: e => { d.q = e.target.value; draw(); } }), lst)); return;
  }
  const C = S.meta.parts[d.type], V = C.params.reduce((a, q) => (a[q.key] = d.vals[q.key] ?? q.default, a), {}), vals = () => C.params.reduce((a, q) => (a[q.key] = d.vals[q.key] ?? q.default, a), {}), L = C.params.filter(q => q.kind !== 'path');
  const dims = h('div.dims', null, L.map(q => h('div.dim.nw', null, h('span.lb.tip', { title: [q.label, q.tip, q.kind === 'choice' ? '' : `範囲 ${num(q.lo)}〜${num(q.hi)} ${q.unit}`].filter(Boolean).join('\n') }, q.label), q.kind === 'choice' ? h('select', { 'data-k': 'nv' + q.key, 'aria-label': q.label, onchange: e => { d.vals[q.key] = q.choices[e.target.selectedIndex]; d.path?.say?.(); show(ctx); } }, q.choices.map(c => h('option', { selected: String(c) === String(V[q.key]) }, String(c)))) : nIn('nv' + q.key, V[q.key], q.label, v => { d.vals[q.key] = v; d.path?.say?.(); show(ctx); }, { live: true }), h('span.u', null, unitOf(q)))));
  const ok = async e => {
    const b = { op: 'add', type: d.type, name: d.name, values: { ...d.vals } }; if (d.from) Object.assign(b, { src: 'assumed', detail: `${d.from} から複製` });
    if (d.path) { const c = checkPath(d.type, vals(), d.path.pts); if (!c.P) { d.path.say?.(); toast(c.err[0][1], 'ng'); return; } b.values.path = c.P; b.place = { p: [0, 0, 0], z: [0, 0, 1], on: d.st.on }; } else b.place = d.st;
    const p = await run(() => api(P('/parts'), { body: b }), e.currentTarget); if (!p) return; A.add = null; S.sel = p.iid; setP(p, 'edit'); toast(`「${part(p.iid).name}」を追加しました`, 'ok');
  };
  fill(box, h('div.card', null, h('h3', null, '部品を追加', h('span.sp'), btn('やめる', stop, { cls: 'sm' })),
    h('div.pf', null, h('span', null, '種類'), h('div.row', null, h('span.sw', { style: { background: C.color } }), h('b', null, C.name), h('span.sp'), btn('変える', () => { d.type = null; d.path = null; d.pick = false; d.from = null; re(); }, { cls: 'sm' })), h('span', null, '名前'), h('input', { 'data-k': 'nname', maxLength: 60, value: d.name, oninput: e => { d.name = e.target.value; d.auto = false; } })),
    L.length ? h('details', { open: !d.path || d.dop, style: { margin: '9px 0 2px' }, ontoggle: e => { d.dop = e.target.open; } }, h('summary', null, `寸法（${L.length} 項目。あとからでも変えられます）`), dims) : null,
    d.path ? [h('h4', null, '経路', h('span.small.mut', null, '　管・線の中心を通る点。ユニット座標 mm')), pathBox(ctx, d.path, d.type, vals, () => show(ctx)), h('div.pf', { style: { marginTop: '8px' } }, parentForm(d.st, () => {}, 'np'))]
      : [h('h4', null, '取付位置'), h('div.row', { style: { margin: '0 0 7px' } }, btn('📍 3D の面をクリックして決める', () => { d.pick = !d.pick; re(); }, { cls: 'sm' + (d.pick ? ' on' : ''), 'aria-pressed': d.pick }), centerBox(ctx)), placeForm(d.st, () => show(ctx), { id: 'np', live: true, parent: true, redraw: re })],
    h('div', { id: 'adderr' }, d.err && h('div.note.ng', null, d.err)),
    h('div.row', { style: { marginTop: '11px' } }, h('span.small.mut', null, 'オレンジ色は仮の表示です'), h('span.sp'), btn('この内容で追加', ok, { cls: 'pri' }))));
}

// ---------------- 選択中の部品の操作 ----------------
export function assyCard(ctx, q) {
  const i = q.iid, go = async (b, msg, e) => { const p = await run(() => api(P('/parts'), { body: b }), e?.currentTarget); if (p) { if (msg) toast(msg, 'ok', { t: '元に戻す', f: async () => { const r = await run(() => api(P('/undo'), { method: 'POST' })); if (r) setP(r, 'edit'); } }); return p; } };
  const rm = async e => { const p = await go({ op: 'remove', iid: i }, `「${q.name}」を外しました`, e); if (p) { A.paths.delete(i); A.move = null; setP(p, 'edit'); } };
  if (!q.extra && !q.std) return h('div.row', { style: { marginTop: '9px' } }, h('span.small.mut', null, '機種の本体部品です。位置はほかの寸法と連動して決まります。'), h('span.sp'), btn('同じ物を追加…', () => startAdd(ctx, i), { cls: 'sm' }));
  if (q.std) return [h('h4', null, '組立'), h('p.small.mut', null, '標準で付く部品です。位置は機器に連動して決まります。位置を自由に変えたい時は「動かせる部品にする」を押してください。'), h('div.row', { style: { marginTop: '6px' } }, btn('動かせる部品にする', async e => { const p = await go({ op: 'free', iid: i }, `「${q.name}」を動かせる部品にしました`, e); if (p) { S.sel = p.iid; setP(p, 'edit'); } }, { cls: 'sm', title: '同じ形・同じ位置の追加部品に置き換えます。機器との連動はなくなります' }), btn('同じ物を追加…', () => startAdd(ctx, i), { cls: 'sm' }), h('span.sp'), btn('外す', rm, { cls: 'sm dan', title: '左の一覧の「外した部品」から戻せます' }))];
  const st = placeOf(i), path = hasPath(q.type);
  const ps = q.place?.src; // 位置の根拠（写真から置いた部品だけにある。動かすと消える）
  return [h('h4', null, '組立（追加した部品）'), ps && h('p.small', { style: { margin: '0 0 6px' } }, '位置の根拠 ', src(ps.src), ' ', h('span.mut', null, ps.detail)), h('div.pf', { style: { marginBottom: '6px' } }, h('span', null, '名前'), h('input', { 'data-k': 'rname', maxLength: 60, value: q.name, onchange: async e => { const p = await post({ op: 'rename', iid: i, name: e.target.value }); if (p) setP(p, 'edit'); else e.target.value = q.name; }, onkeydown: e => { if (e.key === 'Enter') e.target.blur(); } })),
    !path && h('div.row', { style: { margin: '0 0 7px' } }, btn('📍 3D の面をクリックして動かす', () => { A.move = A.move === i ? null : i; ctx.render(); }, { cls: 'sm' + (A.move === i ? ' on' : ''), 'aria-pressed': A.move === i }), centerBox(ctx)),
    path ? h('div.pf', null, parentForm(st, () => place(st), 'mv')) : placeForm(st, () => place(st), { parent: true, id: 'mv' }),
    h('div.row', { style: { marginTop: '8px' } }, btn('同じ物を追加…', () => startAdd(ctx, i), { cls: 'sm' }), h('span.sp'), btn('外す', rm, { cls: 'sm dan', title: '「元に戻す」で取り戻せます' }))];
}

// ---------------- 経路の寸法欄 ----------------
export function pathRow(ctx, iid, q, m) {
  const v = S.p.V[iid][q.key], M = part(iid).matrix, U = v.map(p => toUnit(M, p)), d = A.paths.get(iid), lk = m.src === 'linked', un = (S.p.unlocked[iid] || []).includes(q.key), type = part(iid).type, vals = () => S.p.V[iid];
  const begin = () => { A.move = null; A.paths.set(iid, newPath(U, { off: Math.round((DIA[type]?.(vals()) || 20) / 2 + (type === 'line' ? 20 : 3)) })); ctx.render(); };
  if (!d || lk) return h('div', null, h('div.scrollx', { style: { maxHeight: '220px', overflowY: 'auto' } }, h('table.t', null, h('thead', null, h('tr', null, ['点', '>X', '>Y', '>Z', '>次の点まで'].map(t => h('th', { cls: t[0] === '>' ? 'r' : '' }, t.replace('>', ''))))), h('tbody', null, U.map((p, i) => h('tr', null, h('td', null, i + 1), p.map(x => h('td.r', null, num(x, 1))), h('td.r.mut', null, U[i + 1] ? num(Math.hypot(...p.map((x, k) => U[i + 1][k] - x)), 0) : '')))))),
    h('div.row', { style: { marginTop: '7px' } }, h('span.small.mut', null, `${U.length} 点・延長 ${num(pathLen(U), 0)} mm`), h('span.sp'), lk ? btn('🔗 連動を外して編集', async () => { if (await edit({ unlock: { [iid]: [q.key] } })) begin(); }, { cls: 'sm', title: '今は機器の位置から自動で決まっています。外すと自由に編集できます' }) : [btn('経路を編集', begin, { cls: 'sm' }), un && btn('🔓 連動に戻す', async () => { A.paths.delete(iid); if (await edit({ lock: { [iid]: [q.key] } })) toast('機器に連動する経路に戻しました', 'ok'); }, { cls: 'sm', title: '機器の位置から自動で決まる経路に戻します' })]));
  const ok = async e => {
    const c = checkPath(type, vals(), d.pts); if (!c.P) { d.say?.(); toast(c.err[0][1], 'ng'); return; } const b = e.currentTarget; b.disabled = true;
    if (await edit({ values: { [iid]: { [q.key]: c.P.map(p => toPart(M, p)) } }, src: 'manual' })) { A.paths.delete(iid); ctx.render(); toast('経路を反映しました', 'ok'); } else b.disabled = false;
  };
  return h('div', null, h('p.small.mut', { style: { marginBottom: '5px' } }, '管・線の中心を通る点（ユニット座標 mm）。↑↓ キーで 1 mm、Shift と一緒に押すと 10 mm 動きます。'), pathBox(ctx, d, type, vals, () => show(ctx)), h('div.row', { style: { marginTop: '9px' } }, h('span.small.mut', null, 'オレンジ色は仮の表示です'), h('span.sp'), btn('やめる', () => { A.paths.delete(iid); ctx.render(); }), btn('経路を反映', ok, { cls: 'pri' })));
}
