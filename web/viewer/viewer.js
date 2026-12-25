// 閲覧版の画面。書き出し済みの data/ だけで動き、計算・保存・通信はしない
import { View3D, decodeMesh, decodeFem, cmap } from './view3d.js';
import { chart, bars } from './chart.js';
import { h, fill, num } from './dom.js';

const $ = i => document.getElementById(i), M = document.querySelector('main'), narrow = matchMedia('(max-width:640px)');
const pct = (x, d = 1) => x == null ? '—' : `${(x * 100).toFixed(d)}%`, kg = x => num(x, x >= 100 ? 0 : x >= 1 ? 1 : 2);
const btn = (t, f, o = {}) => h('button', { type: 'button', onclick: f, ...o }, t);
const seg = (L, cur, f, lab) => h('div.seg', { role: 'group', 'aria-label': lab }, L.map(([k, t]) => btn(t, () => f(k), { 'aria-pressed': String(k === cur) })));
function table(head, rows, cls = '') { // 見出しの先頭が > の列は右寄せ
  const H = head.map(t => String(t).replace(/^>/, '')), R = head.map(t => String(t)[0] === '>');
  return h('div.scroll', null, h('table' + cls, null, h('thead', null, h('tr', null, H.map((t, i) => h(R[i] ? 'th.r' : 'th', { scope: 'col' }, t)))), h('tbody', null, rows.map(r => h('tr', null, r.map((c, i) => h(R[i] ? 'td.r' : 'td', { 'data-l': H[i] }, Array.isArray(c) ? h('span', null, c) : c)))))));
}
const VIEWS = [['3d', '3Dモデル'], ['draw', '図面'], ['perf', '性能'], ['fem', '応力'], ['opt', '最適化'], ['lay', '配置の検証'], ['test', '模擬運転']];
const S = { ix: null, unit: null, view: '3d', m: null, sel: null, draw: 'unit', show: 'all', off: new Set(), clip: null, ex: 0, slide: null, edges: true, fi: 0, tk: null, field: 'vm', bend: 1, token: 0 };
let V = null, noGL = false;

/* ---- 読込み ---- */
const files = new Map();
function get(url, bytes, onp) { // JSON・SVG を 1 度だけ読む。進み具合は受け取ったバイト数で出す
  if (!files.has(url)) files.set(url, (async () => {
    const el = document.querySelector(`script[data-file="${url}"]`); if (el) { onp?.(1); return url.endsWith('.svg') ? el.textContent : JSON.parse(el.textContent); } // 1 ファイルにまとめた版
    const r = await fetch(url); if (!r.ok) throw new Error(`データを読み込めません（${r.status}）`);
    const rd = r.body.getReader(), L = []; let n = 0; for (;;) { const { done, value } = await rd.read(); if (done) break; L.push(value); n += value.length; onp?.(bytes ? Math.min(n / bytes, 1) : 0); }
    const t = await new Blob(L).text(); return url.endsWith('.svg') ? t : JSON.parse(t);
  })().catch(e => { files.delete(url); throw e; }));
  return files.get(url);
}
const U = f => `./data/${S.unit}/${f}`;
function busy(f, t, mini) { const e = $('load'); e.hidden = f == null; if (f == null) return; e.className = mini ? 'mini' : ''; e.querySelector('u').style.width = Math.round(f * 100) + '%'; e.lastElementChild.textContent = t || ''; e.firstElementChild.textContent = '読み込んでいます'; }
function fail(e) { console.warn(e); const b = $('load'); b.hidden = false; b.className = ''; b.firstElementChild.textContent = '表示できません'; b.lastElementChild.textContent = e.message; b.querySelector('u').style.width = 0; }
const pause = () => new Promise(r => setTimeout(r));

/* ---- 機種と表示の切替。#機種-表示 で場所を覚える ---- */
function go(unit, view, o = {}) {
  view = VIEWS.some(v => v[0] === view) ? view : '3d'; const nu = unit !== S.unit; S.view = view; if (o.draw) S.draw = o.draw;
  const k = `#${unit}-${view}`; if (location.hash !== k) try { history.replaceState(null, '', k); } catch { location.hash = k; }
  nu ? loadUnit(unit) : render();
}
function fromHash() { const m = /^#(.+)-(3d|draw|perf|fem|opt|lay|test)$/.exec(location.hash), u = S.ix.units; return [u.some(x => x.slug === m?.[1]) ? m[1] : u[0].slug, m?.[2] || '3d']; }
async function loadUnit(slug) {
  const t = ++S.token; Object.assign(S, { unit: slug, m: null, calc: null, fi: 0, tk: null, fdk: null, dw: null, sel: null, draw: 'unit', show: 'all', clip: null, ex: 0, slide: null }); S.off.clear();
  for (const k of [...files.keys()]) if (/mesh-|draw-|fem/.test(k) && !k.includes(`/${slug}/`)) files.delete(k);
  V?.fem(false); V?.clear(); if (V) Object.assign(V, { show: 'all', clip: null, loaded: false, box: null }); units(); fill($('rows')); fill($('info')); busy(0, '');
  try {
    const m = await get(U('model.json')); if (t !== S.token) return; S.m = m; if (V) { V.off = S.off; const T = await import('three'); V.box = new T.Box3(new T.Vector3(...m.box[0]), new T.Vector3(...m.box[1])); V.fit('iso'); V.ground(); }
    render(); const all = m.mesh.reduce((a, x) => a + x.b, 0), by = {}; for (const p of m.parts) (by[p.k] ||= []).push(p); let done = 0, n = 0;
    if (V) for (const f of m.mesh) {
      const L = await get(U(f.f), f.b, q => t === S.token && S.view === '3d' && busy((done + q * f.b) / all, `${n} / ${m.parts.length} 部品`, n > 0)); if (t !== S.token) return; let c = performance.now();
      for (const r of L) { const g = await decodeMesh(r); if (t !== S.token) return; for (const p of by[r.k] || []) { V.add(p, g); n++; } if (performance.now() - c > 40) { if (S.view === '3d') busy((done + f.b) / all, `${n} / ${m.parts.length} 部品`, true); V.style(); await pause(); c = performance.now(); if (t !== S.token) return; } }
      done += f.b; files.delete(U(f.f));
    }
    if (V) { V.loaded = true; V.style(); if (!V.touched && S.view === '3d') V.fit('iso'); }
    S.ready = slug; if (S.view === '3d') { busy(null); bar(); }
  } catch (e) { if (t === S.token) fail(e); }
}

/* ---- 上段 ---- */
function units() {
  fill($('units'), S.ix.units.map(u => btn(u.name.replace(/ユニット$/, ''), () => go(u.slug, S.view), { 'aria-pressed': String(u.slug === S.unit) })));
  const s = $('unit'); if (!s.options.length) { for (const u of S.ix.units) s.append(h('option', { value: u.slug }, u.name)); s.onchange = () => go(s.value, S.view); } s.value = S.unit;
}
function tabs() { fill($('tabs'), VIEWS.map(([k, t]) => btn(t, () => go(S.unit, k), { 'aria-current': String(k === S.view) }))); }

/* ---- 部品一覧 ---- */
const part = i => S.m.parts.find(p => p.i === i);
function list() {
  const q = $('q').value.trim().toLowerCase(), G = new Map(), dr = S.view === 'draw', cur = dr ? S.draw : S.sel;
  for (const p of S.m.parts) { if (q && !`${p.n} ${p.tn} ${p.c} ${p.mat}`.toLowerCase().includes(q)) continue; if (!G.has(p.c)) G.set(p.c, []); G.get(p.c).push(p); }
  const open = new Map([...$('rows').querySelectorAll('details')].map(d => [d.dataset.c, d.open]));
  fill($('rows'), dr && h('div.sheets', null, [['unit', '全体図'], ['piping', '配管計装図']].map(([k, t]) => btn(t, () => pick(k), { 'aria-pressed': String(cur === k) }))),
    [...G].map(([c, L], n) => h('details', { 'data-c': c, open: !!q || (open.get(c) ?? n === 0) || L.some(p => p.i === cur) }, h('summary', null, c, h('span', null, `${L.length} 件`), !dr && h('label', { onclick: e => e.stopPropagation() }, h('input', { type: 'checkbox', checked: !S.off.has(c), 'aria-label': `${c} を表示`, onchange: e => { e.target.checked ? S.off.delete(c) : S.off.add(c); if (S.sel && S.off.has(part(S.sel)?.c)) select(null); V?.style(); list(); } }), '表示')),
      L.map(p => h('button.row' + (!dr && S.off.has(c) ? '.off' : ''), { type: 'button', 'aria-pressed': String(p.i === cur), 'data-i': p.i, onclick: () => pick(p.i) }, h('i', { style: { background: p.col } }), h('span', null, p.n), h('span', null, `${kg(p.kg)} kg`))))),
    !G.size && h('p.none', null, `「${$('q').value}」に合う部品はありません。`));
}
function pick(i) { if (S.view === 'draw') { S.draw = i; if (part(i)) S.sel = i; list(); showSheet(); } else select(i === S.sel ? null : i); }
function select(i, from3d) {
  S.sel = i; if (V) { V.sel = i; if (!i) V.show = S.show = 'all'; V.style(); if (S.show === 'solo') V.fit(); }
  if (i && S.off.has(part(i).c)) { S.off.delete(part(i).c); V?.style(); }
  list(); info(); bar(); if (i) { pane('info'); if (from3d) $('rows').querySelector(`[data-i="${CSS.escape(i)}"]`)?.scrollIntoView({ block: 'nearest' }); $('info').scrollTop = 0; }
}
$('q').addEventListener('input', () => S.m && list());

/* ---- 部品の情報 ---- */
const EST = new Set(['assumed', 'ai', 'photo', 'scan', 'standard']), MEA = new Set(['manual', 'drawing']);
const WHY = { assumed: '一般的な比率から置いた値。±20% を見込む', linked: '隣の部品の寸法から決まる値', standard: '規格・慣用値に合わせた値', photo: '写真の輪郭から推定した値', scan: '点群から推定した値', ai: 'AI の読取り', drawing: '図面の値', manual: '現物の実測値', optimized: '最適化で決めた値' };
const srcTag = s => h('span.src' + (EST.has(s) ? '.est' : MEA.has(s) ? '.mea' : ''), { title: WHY[s] }, S.ix.sources[s] || s);
function info() {
  const e = $('info'), m = S.m, p = S.sel && part(S.sel);
  if (!p) {
    const top = [...m.parts].sort((a, b) => b.kg - a.kg).slice(0, 5), cnt = {}; for (const q of m.parts) for (const d of q.dim) cnt[d[4]] = (cnt[d[4]] || 0) + 1;
    fill(e, h('div', null, h('h2', null, m.name), h('p.meta', null, m.desc)), h('dl', null, [['長さ×幅×高さ', m.size.map(x => num(x, 0)).join('×') + ' mm'], ['総質量（計算値）', `約 ${num(m.mass, 0)} kg`], ['部品数', `${m.parts.length} 点`]].map(([a, b]) => [h('dt', null, a), h('dd', null, b)])),
      h('p.mut', null, '3D か一覧で部品を選ぶと、寸法と出所が出ます。'),
      h('div', null, h('h3', null, '寸法の出所'), table(['出所', '意味', '>件数'], Object.entries(cnt).sort((a, b) => b[1] - a[1]).map(([k, n]) => [srcTag(k), WHY[k], num(n, 0)]))),
      h('div', null, h('h3', null, '重い部品'), table(['部品', '>質量 kg'], top.map(q => [q.n, kg(q.kg)])))); return;
  }
  const G = new Map(); for (const d of p.dim) { if (!G.has(d[3])) G.set(d[3], []); G.get(d[3]).push(d); } const tip = p.dim.filter(d => d[6]);
  fill(e, h('div', null, h('h2', null, p.n), h('p.meta', null, `${p.tn}・${p.mat}・${kg(p.kg)} kg`)), h('div.acts', null, btn('部品図を見る', () => go(S.unit, 'draw', { draw: p.i }), { class: 'go' }), V && btn('この部品だけ', () => solo(S.show === 'solo' ? 'all' : 'solo'), { 'aria-pressed': String(S.show === 'solo') }), btn('選択をやめる', () => select(null))),
    p.aux && h('p.mut', null, '補機は配置を確かめるための簡略形状です。'),
    [...G].map(([g, L]) => h('div', null, G.size > 1 && h('h3', null, g), table(['寸法', '>値', '>±（95%）', '出所'], L.map(d => [d[0], [num(d[1], 3), d[2] && h('small', null, ' ' + d[2])], d[5] ? num(d[5], d[5] >= 10 ? 0 : 2) : '—', srcTag(d[4])])))),
    p.note.length > 0 && h('div', null, h('h3', null, '図面の注記'), h('ul', { style: { margin: 0, paddingLeft: '1.2em' } }, p.note.map(t => h('li', null, t)))),
    tip.length > 0 && h('details', null, h('summary', null, '寸法の説明・根拠'), h('dl', { style: { gridTemplateColumns: 'minmax(0,1fr)', marginTop: '8px' } }, tip.map(d => [h('dt', null, d[0]), h('dd', { style: { textAlign: 'left' } }, d[6])]))));
}
function solo(k) { S.show = k; if (!V) return; V.show = k; V.style(); V.fit(V.touched ? null : V.dir); info(); bar(); }
function pane(k) { document.body.dataset.pane = k; sw(); }
function sw() { const k = document.body.dataset.pane, f = M.classList.contains('fold'); fill($('sw'), btn('部品一覧', () => { M.classList.remove('fold'); pane('list'); }, { 'aria-pressed': String(!f && k === 'list') }), btn(S.view === 'fem' ? '結果' : '寸法', () => { M.classList.remove('fold'); pane('info'); }, { 'aria-pressed': String(!f && k === 'info') }), btn(f ? '下の欄を開く' : 'たたむ', () => { M.classList.toggle('fold'); sw(); })); }

/* ---- 3D の操作 ---- */
const AX = { y: '前後', x: '左右', z: '上下' };
function bar() {
  const e = $('bar'); e.hidden = !V && S.view !== 'draw'; if (S.view === 'draw' || !V) return; const fem = S.view === 'fem', c = S.clip;
  const setClip = o => { S.clip = o; V.cut(o && { ...o }); bar(); };
  const rows = [h('div.tools', null, seg([['iso', '等角'], ['front', '正面'], ['top', '平面'], ['right', '右側面']], null, k => V.fit(k), '視点'), !fem && seg([['all', 'すべて'], ['ghost', '周りを薄く'], ['solo', '選択だけ']], S.show, k => { if (k !== 'all' && !S.sel) { note3d('先に部品を選んでください'); return; } solo(k); }, '表示する範囲'),
    h('div.seg', null, btn('断面', () => { S.slide = 'clip'; setClip(c ? null : { ax: 'y', f: .5, flip: false }); }, { 'aria-pressed': String(!!c) })), !fem && h('div.seg', null, btn('分解', () => { S.ex = S.ex ? 0 : .6; V.explode(S.ex); V.fit(V.touched ? null : V.dir); bar(); }, { 'aria-pressed': String(S.ex > 0) })), !fem && h('div.seg', null, btn('稜線', () => { S.edges = V.edges = !S.edges; V.style(); bar(); }, { 'aria-pressed': String(S.edges) })), h('div.seg', null, btn('全体', () => V.fit(), { title: '見えている部品を画面いっぱいに入れる' })))];
  if (c) rows.unshift(h('div.slide', null, seg(Object.entries(AX), c.ax, ax => setClip({ ...c, ax }), '切る方向'), btn('反対側', () => setClip({ ...c, flip: !c.flip }), { 'aria-pressed': String(c.flip) }), h('input', { id: 'clip', type: 'range', min: 0, max: 1000, value: c.f * 1000, 'aria-label': '断面の位置', oninput: ev => { c.f = ev.target.value / 1000; V.cut({ ...c }); $('clipv').textContent = num(V.clip.at, 0) + ' mm'; } }), h('span#clipv')));
  if (S.ex > 0 && !fem) rows.unshift(h('div.slide.two', null, '分解の幅', h('input', { id: 'explode', type: 'range', min: 5, max: 150, value: S.ex * 100, 'aria-label': '分解の幅', oninput: ev => { S.ex = ev.target.value / 100; V.explode(S.ex); }, onchange: () => V.fit(V.touched ? null : V.dir) }), h('span')));
  const sc = e.querySelector('.tools')?.scrollLeft || 0; fill(e, rows); e.querySelector('.tools').scrollLeft = sc; const cv = e.querySelector('.slide:not(.two) > span'); if (cv) { cv.id = 'clipv'; cv.textContent = num(V.clip?.at, 0) + ' mm'; }
}
let nt = 0; function note3d(t, x, y) { const e = $('tip'); clearTimeout(nt); e.hidden = !t; if (!t) return; e.textContent = t; const w = $('view3d').clientWidth; x ??= w / 2 - e.offsetWidth / 2; y ??= 60; e.style.left = Math.max(6, Math.min(x + 14, w - e.offsetWidth - 6)) + 'px'; e.style.top = Math.max(6, y - 40) + 'px'; nt = setTimeout(() => { e.hidden = true; }, 6000); }

/* ---- 図面 ---- */
const OKEL = new Set(['svg', 'g', 'path', 'polygon', 'polyline', 'rect', 'circle', 'ellipse', 'line', 'text', 'tspan']);
let Z = null;
function parse(t) { // 図形と文字だけを取り込む
  const d = new DOMParser().parseFromString(t, 'image/svg+xml'), s = d.documentElement; if (s.nodeName !== 'svg') throw new Error('図面を開けません');
  for (const e of [...s.querySelectorAll('*')]) { if (!OKEL.has(e.nodeName)) { e.remove(); continue; } for (const a of [...e.attributes]) if (/^on|href/i.test(a.name)) e.removeAttribute(a.name); }
  const [, , W, H] = s.getAttribute('viewBox').split(/[\s,]+/), r = s.querySelector('rect'); if (r?.getAttribute('width') === '100%') { r.setAttribute('width', W); r.setAttribute('height', H); } // 用紙の白地を紙の大きさに固定
  return document.importNode(s, true);
}
async function showSheet() {
  const b = $('sheet'), id = S.draw, t = ++S.stoken || (S.stoken = 1), un = S.unit, ok = () => t === S.stoken && S.view === 'draw' && un === S.unit;
  try {
    S.dw ||= await get(U('draw.json')).catch(() => ({ whole: {}, files: [] })); if (!ok()) return; const w = S.dw.whole[id]; let r = null, on = q => ok() && busy(q, '');
    if (w) r = { ...w, svg: await get(U(w.f), w.b, on), no: id === 'unit' ? '00' : '00P', n: id === 'unit' ? '全体図' : '配管計装図' };
    else { const f = S.dw.files.find(x => x.ids.includes(id)); if (f) r = { ...(await get(U(f.f), f.b, on)).find(x => x.i === id), n: part(id)?.n }; }
    if (!ok()) return; busy(null); const p = part(id);
    fill($('bar'), h('div#cap', null, h('b', null, r?.n || p?.n || ''), r && h('span', null, `図番 ${r.no}・尺度 ${r.scale}・${r.paper}`), p && V && btn('3D で見る', () => { S.sel = id; go(S.unit, '3d'); select(id, true); }), h('div.seg', null, btn('縮小', () => Z?.zoom(1 / 1.5)), btn('全体', () => Z?.home()), btn('拡大', () => Z?.zoom(1.5)))));
    if (!r) { Z = null; fill(b, h('p', null, 'この図面はまだ書き出されていません。本体の「図面」で作成できます。')); return; }
    const s = parse(r.svg); Z = pan(s); fill(b, s); Z.home();
  } catch (e) { if (ok()) fail(e); }
}
// 図面の拡大・移動。viewBox を動かすので、拡大しても線と文字はくっきり出る
function pan(s) {
  const [, , W, H] = s.getAttribute('viewBox').split(/[\s,]+/).map(Number), P = new Map(); s.removeAttribute('width'); s.removeAttribute('height'); s.setAttribute('preserveAspectRatio', 'xMidYMid meet'); s.setAttribute('role', 'img'); s.setAttribute('aria-label', '図面'); s.tabIndex = 0;
  let x = 0, y = 0, w = W, hh = H, q = 0; const B = () => $('sheet').getBoundingClientRect(), k = () => { const b = B(); return Math.max(w / b.width, hh / b.height); };
  const set = () => { if (!q) q = requestAnimationFrame(() => { q = 0; s.setAttribute('viewBox', `${x} ${y} ${w} ${hh}`); }); };
  const at = (cx, cy) => { const b = B(), z = k(); return [x + w / 2 + (cx - b.left - b.width / 2) * z, y + hh / 2 + (cy - b.top - b.height / 2) * z]; };
  const zoom = (f, cx, cy) => { const b = B(); cx ??= b.left + b.width / 2; cy ??= b.top + b.height / 2; f = Math.min(f, w / 6); f = Math.max(f, w / (W * 2)); const a = at(cx, cy); w /= f; hh /= f; const c = at(cx, cy); x += a[0] - c[0]; y += a[1] - c[1]; set(); };
  const home = () => { const b = B(), m = 1.02, z = Math.max(W / b.width, H / b.height) * m; w = b.width * z; hh = b.height * z; x = (W - w) / 2; y = (H - hh) / 2; set(); };
  s.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0016)), e.clientX, e.clientY); }, { passive: false });
  s.addEventListener('pointerdown', e => { s.setPointerCapture(e.pointerId); P.set(e.pointerId, [e.clientX, e.clientY]); });
  s.addEventListener('pointermove', e => {
    const o = P.get(e.pointerId); if (!o) return; const z = k(), c = () => { const v = [...P.values()]; return [v.reduce((a, p) => a + p[0], 0) / v.length, v.reduce((a, p) => a + p[1], 0) / v.length, v.length > 1 ? Math.hypot(v[0][0] - v[1][0], v[0][1] - v[1][1]) : 0]; };
    const a = c(); P.set(e.pointerId, [e.clientX, e.clientY]); const n = c(); x -= (n[0] - a[0]) * z; y -= (n[1] - a[1]) * z; if (a[2] && n[2]) zoom(n[2] / a[2], n[0], n[1]); set();
  });
  for (const t of ['pointerup', 'pointercancel']) s.addEventListener(t, e => P.delete(e.pointerId));
  s.addEventListener('dblclick', e => zoom(2, e.clientX, e.clientY));
  s.addEventListener('keydown', e => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (d) { x += d[0] * w * .1; y += d[1] * hh * .1; set(); e.preventDefault(); } else if (e.key === '+' || e.key === ';') zoom(1.3); else if (e.key === '-') zoom(1 / 1.3); else if (e.key === '0') home(); });
  return { zoom, home };
}

/* ---- 計算結果 ---- */
const calc = async () => S.calc ||= await get(U('calc.json')).catch(() => ({ perf: { none: '計算結果は書き出されていません' }, opt: { none: '計算結果は書き出されていません' }, fem: { none: '計算結果は書き出されていません' } }));
const none = (t, w) => [h('h2', null, t), h('p', null, h('b', null, '未計算　'), w)];
const st = s => h('span.st.' + s, null, { ok: '✓ 適合', warn: '! 注意', ng: '✕ 不適合' }[s] || s);
const big = L => h('div.big', null, L.filter(Boolean).map(([t, v, u, s]) => h('div', null, h('span', null, t), h('b', null, v, h('small', null, u)), s && h('span', null, s))));
const OP = [['gas', 'ガス', ''], ['ps', '吸込圧力', 'MPa(abs)'], ['pd', '吐出圧力', 'MPa(abs)'], ['ts', '吸込温度', '℃'], ['q_req', '要求風量', 'm³/min'], ['rpm', '回転数', 'rpm'], ['power_rated', '電動機定格', 'kW'], ['t_cool', '中間冷却後温度', '℃']];
function perf(c) {
  const r = c.perf, o = c.op; if (r.none) return none('性能', r.none); const sw = c.sweep, tb = sw?.type === 'turbo', L = (sw?.lines || []).filter(l => l.pts.length), q0 = r.q, pd = r.pd ?? o.pd;
  const ser = (x, y, k = 1) => L.map((l, i) => ({ name: `${Math.round(l.speed * 100)}%`, c: `var(--s${Math.min(i, 3) + 1})`, main: Math.abs(l.speed - 1) < 1e-6, pts: l.pts.map(p => [p[x], p[y] * k]).sort((a, b) => a[0] - b[0]) }));
  const fig = (t, n, d) => h('div', null, h('h3', null, t), chart(d), n && h('p.mut', null, n)), dot = (x, y) => [{ x, y, name: '運転点' }];
  const F = !L.length ? [] : tb ? [fig('風量と吐出圧力', '線の左端がサージ（流れの逆流）の推定点、右端がチョーク（流量の上限）側。% は回転数の割合。', { x: '風量 m³/min', y: '吐出圧力 MPa(abs)', series: ser('q', 'pd'), marks: dot(q0, pd), refs: [{ x: r.q_req, name: `要求 ${num(r.q_req)}` }] }), fig('風量と軸動力', '', { x: '風量 m³/min', y: '軸動力 kW', series: ser('q', 'P'), marks: dot(q0, r.P), refs: [{ y: o.power_rated, name: `電動機 ${num(o.power_rated)} kW` }] }), fig('風量と効率', '', { x: '風量 m³/min', y: '効率 %', series: ser('q', 'eta', 100), marks: dot(q0, r.eta * 100) })]
    : [fig('吐出圧力と風量', '容積形なので、圧力が変わっても風量はほぼ一定。% は回転数の割合。', { x: '吐出圧力 MPa(abs)', y: '風量 m³/min', y0: 0, series: ser('pd', 'q'), marks: dot(o.pd, q0), refs: [{ y: r.q_req, name: `要求 ${num(r.q_req)}` }] }), fig('吐出圧力と軸動力', '', { x: '吐出圧力 MPa(abs)', y: '軸動力 kW', series: ser('pd', 'P'), marks: dot(o.pd, r.P), refs: [{ y: o.power_rated, name: `電動機 ${num(o.power_rated)} kW` }] })];
  const ng = (r.checks || []).filter(x => x.state === 'ng').length, wn = (r.checks || []).filter(x => x.state === 'warn').length, mg = r.margin == null ? null : r.margin * 100;
  return [h('h2', null, `${num(r.q_at_pd || r.q)} m³/min を ${num(r.P, 1)} kW で送る${ng ? `。判定 ${ng} 件が基準外` : wn ? `。判定 ${wn} 件が注意` : '。判定はすべて基準内'}`),
    big([['吐出風量（吸込状態）', num(r.q_at_pd || r.q), 'm³/min', mg == null ? '' : `要求 ${num(r.q_req)} に対し ${mg >= 0 ? '+' : ''}${mg.toFixed(1)}%`], ['軸動力', num(r.P, 1), 'kW', o.power_rated && `電動機 ${num(o.power_rated)} kW`], ['比動力', num(r.sp, 3), 'kW/(m³/min)'], ['効率', pct(r.eta), '', '断熱'], ['吐出温度', num(r.T2, 1), '℃']]),
    h('div.two', null, F),
    h('div.two', null, h('div', null, h('h3', null, '判定'), table(['項目', '>計算値', '>基準', '判定'], (r.checks || []).map(x => [x.name, `${num(x.val)} ${x.unit === '-' ? '' : x.unit}`, x.lim, st(x.state)]), '.stack')),
      h('div', null, h('h3', null, '運転条件'), table(['項目', '>値'], OP.filter(([k]) => o[k] != null).map(([k, n, u]) => [n, k === 'gas' ? c.gas || o.gas : `${num(o[k], 4)} ${u}`])), r.velocities?.length > 0 && [h('h3', { style: { marginTop: '22px' } }, '配管・ノズル流速'), table(['場所', '呼び径', '>流速 m/s', '判定'], r.velocities.map(v => [v.name, v.dn + 'A', `${num(v.v, 1)}（≦${v.lim}）`, st(v.state)]))])),
    h('p.mut', null, `形状と一般的な損失係数による推定です（物性: ${r.gas_src === 'CoolProp' ? '実在気体' : '理想気体'}）。絶対値の判断には、本体で実測値による補正が必要です。`)];
}
function opt(c) {
  const r = c.opt; if (r.none) return none('最適化', r.none); const [a, b] = [r.base, r.best].map(x => ({ ...x, q: x.q_at_pd || x.q })), d = (k, n = 1) => { const v = (b[k] / a[k] - 1) * 100; return `${v > 0 ? '+' : ''}${v.toFixed(n)}%`; };
  const Q = [['風量 m³/min', 'q', 2], ['軸動力 kW', 'P', 1], ['比動力 kW/(m³/min)', 'sp', 3], ['効率', 'eta'], ['吐出温度 ℃', 'T2', 1]], f = (k, x, n) => k === 'eta' ? pct(x) : num(x, n);
  const sens = (r.sens || []).map(s => ({ name: `${s.part} ${s.label}`, v: Math.abs((s.hi?.obj ?? 0) - (s.lo?.obj ?? 0)), one: !s.hi || !s.lo })).filter(s => !s.one).sort((x, y) => y.v - x.v).slice(0, 8);
  return [h('h2', null, `比動力を ${num(a.sp, 3)} から ${num(b.sp, 3)} へ（${d('sp')}）。${r.feasible ? '制約はすべて満たす' : '満たせない制約がある'}`),
    big([['比動力', num(b.sp, 3), 'kW/(m³/min)', `現在 ${num(a.sp, 3)}（${d('sp')}）`], ['軸動力', num(b.P, 1), 'kW', `現在 ${num(a.P, 1)}（${d('P')}）`], ['風量', num(b.q), 'm³/min', `現在 ${num(a.q)}（${d('q')}）`], ['評価した案', num(r.n_eval, 0), '案']]),
    h('div.two', null, h('div', null, h('h3', null, '提案'), h('ul.prop', null, r.proposals.map(p => h('li', null, h('b', null, p.rank), h('span', null, p.text))))),
      h('div', null, h('h3', null, '寸法の変更'), table(['変更箇所', '>現在', '>提案', '>変化'], r.changes.map(x => [`${x.part ? x.part + ' ' : ''}${x.label}${x.at ? `（探索範囲の${x.at}）` : ''}`, num(x.old), [h('b', null, num(x.new)), x.unit !== '-' && h('small', null, ' ' + x.unit)], x.old ? `${((x.new / x.old - 1) * 100).toFixed(1)}%` : '—']), '.stack'))),
    h('div.two', null, sens.length > 0 && h('div', null, h('h3', null, '寸法ごとの効き'), bars(sens.map(s => ({ name: s.name, v: s.v, text: num(s.v, 3) }))), h('p.mut', { style: { marginTop: '10px' } }, `寸法を ±3% 動かした時の「${r.obj_label}」の差。長いほど寸法管理が重要。`)),
      h('div', null, h('h3', null, '現在と提案の比較'), table(['項目', '>現在', '>提案', '>変化'], Q.map(([t, k, n]) => [t, f(k, a[k], n), h('b', null, f(k, b[k], n)), a[k] ? d(k) : '—'])))),
    h('p.mut', null, '提案はモデルに反映していません。採用する時は本体で反映し、強度・干渉・図面を確かめ直してください。')];
}
const SL = [['ng', '不適合'], ['warn', '注意'], ['na', '判定できない'], ['ok', '適合']], sta = s => s === 'na' ? h('span.st.na', null, '― 判定できない') : st(s), nmOf = i => part(i)?.n || '', vu = (x, u) => x == null ? '—' : typeof x === 'number' ? `${num(x)} ${u === '-' ? '' : u || ''}` : x;
const items = (L, w) => table([...(w ? ['部品'] : []), '項目', '>計算値', '>基準', '判定', '理由と対策'], L.map(q => [...(w ? [nmOf(q.iid)] : []), q.name, vu(q.val, q.unit), vu(q.lim, q.unit), sta(q.state), [q.why, q.fix && q.state !== 'ok' && h('div.mut', null, '対策: ' + q.fix)]]), '.stack');
function lay(c) { // 配置の検証。適合以外を先に、適合は分類ごとに畳む
  if (c.none) return none('配置の検証', c.none); const n = c.count, G = c.groups, by = s => c.items.filter(q => q.state === s);
  return [h('h2', null, n.ng ? `不適合 ${n.ng} 件、注意 ${n.warn} 件` : n.warn ? `不適合なし、注意 ${n.warn} 件` : '不適合・注意なし'), big(SL.map(([s, t]) => [t, num(n[s], 0), '件'])),
    SL.slice(0, 3).map(([s, t]) => by(s).length > 0 && h('div', null, h('h3', null, `${t}（${by(s).length} 件）`), items(by(s), true))),
    h('h3', null, `適合（${n.ok} 件）`), G.map(g => { const L = by('ok').filter(q => q.group === g); return L.length > 0 && h('details', null, h('summary', null, `${g} ${L.length} 件`), items(L, true)); }),
    h('p.mut', null, '書き出した時の配置を、本体の「配置検討」の検証で判定した結果です。概算なので、詳細設計では配管応力・脈動の専用解析で確かめてください。')];
}
function test(c) { // 模擬運転。試験を選んで見る
  if (c.none) return none('模擬運転', c.none); const T = c.tests, t = T.find(q => q.key === S.tk) || T.find(q => q.state === 'ng') || T[0], q = t.series, line = (n, y, i) => ({ name: n, c: `var(--s${Math.min(i, 3) + 1})`, main: i === 0, pts: q.t.map((x, k) => [x, y[k]]).filter(p => p[1] != null) }), w = SL.map(([s, x]) => [T.filter(a => a.state === s).length, x]).filter(a => a[0]);
  return [h('h2', null, `模擬運転 ${T.length} 試験のうち、${w.map(([k, x]) => `${x} ${k}`).join('、')}`), h('div.seg', { role: 'group', 'aria-label': '試験' }, T.map(a => btn(a.name, () => { S.tk = a.key; fill($('page'), test(c)); }, { 'aria-pressed': String(a === t) }))),
    h('p', null, h('b', null, t.name), '　', sta(t.state)), q && h('div.two', null, h('div', null, h('h3', null, '圧力'), chart({ x: '時間 s', y: '圧力 MPa(abs)', series: q.p.map((p, i) => line(p.name.replace(/（.*$/, ''), p.y, i)), marks: [] }), h('p.mut', null, '線: ' + q.p.map(p => p.name).join('、'))), h('div', null, h('h3', null, '軸動力'), chart({ x: '時間 s', y: '軸動力 kW', series: [line('軸動力', q.P, 0)], marks: [] }))),
    h('h3', null, '判定'), items(t.items), h('h3', null, '仮定した条件'), table(['条件', '>値'], c.assume.map(a => [a.name, `${num(a.val)} ${a.unit}`])), h('p.mut', null, '弁の動く時間などは一般的な値を仮定した概算です。条件を変えた計算は本体の「配置検討」で行えます。')];
}
async function fem() {
  const c = await calc(); if (S.view !== 'fem') return; const e = $('info'), L = c.fems?.length ? c.fems : [c.fem], f = L[S.fi] || L[0], t = S.token; $('legend').hidden = true;
  if (f.none || !f.s) { V?.fem(false); if (V) V.root.visible = false; V?.draw(); fill(e, none('応力', f.none)); $('bar').hidden = true; busy(null); return; }
  const s = f.s, F = S.field, hi = F === 'u' ? s.umax : Math.max(s.p99 * 1.25, Math.min(s.vmax, s.allow));
  fill(e, L.length > 1 && h('label.fsel', null, '部品 ', h('select', { id: 'fempart', 'aria-label': '応力を見る部品', onchange: x => { S.fi = +x.target.value; fem(); } }, L.map((q, i) => h('option', { value: i, selected: q === f }, q.name)))), h('div', null, h('h2', null, `${f.name}の応力`), h('p.meta', null, s.case)),
    h('div.big', { style: { gridTemplateColumns: '1fr 1fr' } }, [['一般部の応力', num(s.p99, 0), 'MPa', `許容 ${num(s.allow, 0)} MPa`], ['最大応力', num(s.vmax, 0), 'MPa', `降伏点 ${num(s.sy, 0)} MPa`], ['最大変位', num(s.umax * 1000, 1), 'μm'], ['判定', st(s.state), '']].map(([a, v, u, w]) => h('div', null, h('span', null, a), h('b', null, v, u && h('small', null, u)), w && h('span', null, w)))),
    V && h('div', null, h('h3', null, '表示'), h('div.acts', null, seg([['vm', '相当応力'], ['u', '変位']], F, k => { S.field = k; fem(); }, '色分け'), seg([[0, '変形なし'], [1, '変形を強調']], S.bend, k => { S.bend = k; fem(); }, '変形'))), V && h('p.mut', null, '3D の面を押すと、その点の値が出ます。'),
    s.fatigue < 1.3 && s.state === 'ok' && h('p.warnbox', null, `! 疲労安全率が ${num(s.fatigue)} です（最大応力が 0 と最大の間を無限回くり返すとみなした値）。起動停止や圧力変動の回数が多い部品では、回数を考えた寿命評価が必要です。`),
    (s.warn || []).map(w => h('p.warnbox', null, '! ' + w)),
    h('div', null, h('h3', null, '拘束と荷重'), table(['条件', '場所', '>値'], s.applied.map(a => [a.kind, a.name, a.val]))),
    s.note && h('p.mut', null, s.note + '。'),
    h('p.mut', null, `材質 ${s.material}。節点 ${num(s.nodes, 0)}・要素 ${num(s.elems, 0)}（2 次四面体、約 ${num(s.h, 0)} mm${f.coarse ? '。粗いメッシュなので、本体の標準の細かさとは値が違うことがあります' : ''}）。力の釣合い誤差 ${pct(s.balance, 3)}、離散化誤差の指標 ${pct(s.zz, 0)}。一般部の応力は体積の大部分が収まる値、最大応力は拘束部の近くなどを除いた値で、除かない最大は ${num(s.vmax_all, 0)} MPa です。${L.length > 1 ? `大きさを抑えるため、代表の ${L.length} 部品だけを載せています` : '代表の 1 部品だけを載せています'}。`));
  if (!V) { busy(null); return; }
  try {
    const key = S.unit + f.f; S.fd = S.fdk === key ? S.fd : null; if (!S.fd) { const r = await get(U(f.f), f.b, q => S.view === 'fem' && busy(q, '')); const d = await decodeFem(r); if (t !== S.token || f !== (L[S.fi] || L[0])) return; S.fd = d; S.fdk = key; files.delete(U(f.f)); } if (S.view !== 'fem') return; busy(null);
    V.fem(true, S.fd); const b = V.femMesh.geometry.boundingBox, l = Math.max(b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z), k = S.bend ? l * .035 / Math.max(s.umax, 1e-9) : 0; V.paint(F, hi, k); S.femHi = hi;
    const m = F === 'u' ? 1000 : 1, g = Array.from({ length: 16 }, (_, i) => `rgb(${cmap(i / 15).map(x => Math.round(x * 255))})`);
    $('legend').hidden = false; fill($('legend'), h('b', null, F === 'u' ? '変位 μm' : '相当応力 MPa'), h('div.cb', null, h('i', { style: { background: `linear-gradient(to top,${g})` } }), h('div', null, [1, .75, .5, .25, 0].map(x => h('span', null, num(hi * m * x, hi * m < 10 ? 1 : 0))))), h('span.mut', null, k ? `変形 ${num(k, 0)} 倍` : '変形なし')); bar();
  } catch (x) { fail(x); }
}

/* ---- 描き直し ---- */
async function render() {
  document.body.dataset.view = S.view; units(); tabs(); sw(); if (!S.m) return; const v = S.view, pg = !['3d', 'draw', 'fem'].includes(v), t = S.token;
  $('page').hidden = !pg; $('sheet').hidden = v !== 'draw'; $('view3d').hidden = v === 'draw'; $('legend').hidden = true; note3d(null);
  if (v === '3d') { if (!V) { if (noGL) go(S.unit, 'draw'); return; } V.fem(false); V.sel = S.sel; V.style(); busy(S.ready === S.unit ? null : 0, '', V.items.size > 0); list(); info(); bar(); V.size(); }
  else if (v === 'draw') { if (S.sel && S.draw === 'unit' && !S.seen) S.draw = 'unit'; list(); showSheet(); }
  else if (v === 'fem') fem();
  else if (v === 'lay' || v === 'test') { busy(null); const c = await get(U('lay.json')).catch(() => ({ check: { none: '検証結果は書き出されていません' }, test: { none: '模擬運転の結果は書き出されていません' } })); if (t !== S.token || S.view !== v) return; fill($('page'), v === 'lay' ? lay(c.check) : test(c.test)); $('page').scrollTop = 0; }
  else { busy(null); const c = await calc(); if (t !== S.token || S.view !== v) return; fill($('page'), v === 'perf' ? perf(c) : opt(c)); $('page').scrollTop = 0; }
}
async function boot(old) {
  try {
    S.ix = await get('./data/index.json'); if (!S.ix.units.length) throw new Error('機種のデータがありません');
    try { V = new View3D($('view3d')); V.onpick = i => select(i, true); V.onhover = (i, x, y) => i ? note3d(part(i)?.n, x, y) : note3d(null); V.onprobe = (v, x, y) => note3d(v == null ? null : S.field === 'u' ? `${num(v * 1000, 1)} μm` : `${num(v, 1)} MPa`, x, y); V.onlost = () => fail(new Error('3D の表示が止まりました。ページを開き直してください')); self.__viewer = { S, V }; }
    catch (e) { console.warn(e); noGL = true; V = null; }
    document.body.dataset.pane = 'list'; const [u, v] = old?.unit && S.ix.units.some(x => x.slug === old.unit) ? [old.unit, old.view] : fromHash(); if (old?.q) $('q').value = old.q;
    go(u, V || v !== '3d' ? v : 'draw'); addEventListener('hashchange', () => { const [a, b] = fromHash(); if (a !== S.unit || b !== S.view) go(a, b); });
  } catch (e) { fail(e); }
}
// 新しい版に差し替わった時、見ていた機種・表示・絞り込みを戻す
const hot = self.claude?.hot; hot?.snapshot?.(() => ({ unit: S.unit, view: S.view, q: $('q').value }));
hot?.ready ? hot.ready(boot) : boot(hot?.data);
