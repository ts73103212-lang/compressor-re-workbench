// 取込・照合「配管の経路」: ユニット全体の写真の向きを 3D に合わせ、写真の上で配管・チューブ・ケーブルをなぞって経路を復元し、組立に反映する
import { S, h, btn, num, api, run, P, setP, part, tag, table, toast, pick, dialog, confirmD } from './ui.js';
import { Pic, dot, label } from './pic.js';

const UNIT = '@unit', KIND = { line: '配管', tubing: 'チューブ（導圧管）', cable: 'ケーブル' }, OD = { line: 'dn', tubing: 'od', cable: 'od' };
const AXN = [['', '自動'], ['x', 'X'], ['y', 'Y'], ['z', 'Z'], ['xy', '斜め（水平面内）'], ['yz', '斜め（YZ 面内）'], ['zx', '斜め（ZX 面内）'], ['xyz', '自由な向き']], JA = Object.fromEntries(AXN);
/* fid=写真、rid=経路、mode=今の操作（pair 対応点 / axis 縁 / trace なぞる / start・end 端の指定 / od 太さ）、view=表示、p3・p2=対応点の片方 */
let C = null, pic = null, fid = null, rid = null, mode = null, view = 'photo', p3 = null, p2 = null, tmp = [], ax = 0, showScene = true, center = false, scene = null, sk = '', live = false, meas = null, kind = 'line';
let mid = null, mkind = 'gauge'; // mid=取付位置（mounts）の番号
const MK = ['valve', 'bellows', 'gauge', 'thermo', 'relief', 'transmitter', 'jbox', 'solenoid', 'generic'], AIM = { valve: '弁箱の中心', bellows: '継手の中心', gauge: '取付座の付け根（管や機器の表面）', thermo: '取付座の付け根（管や機器の表面）', relief: '入口フランジの面', transmitter: 'スタンションの足元の中心', jbox: '背面の下端の中央', solenoid: '取付面の中央', generic: '底面の中央' };
const MM = [['', '自動'], ['line', '配管の途中'], ['port', 'フランジの口'], ['face', '部品の面'], ['free', '写真 2 枚の交点']], mount = () => S.p.mounts.find(m => m.id === mid), spot = (m, f) => draft[`mt${m.id}.${f.id}`] || m.pts[f.id], placed = m => m.applied && part(m.applied)?.type === m.type;
const photos = () => S.p.photos.filter(f => f.iid === UNIT), cur = () => photos().find(f => f.id === fid), route = () => S.p.routes.find(r => r.id === rid);

// ---------------- 保存（続けてクリックしても取りこぼさないよう、順番に送る） ----------------
let chain = Promise.resolve(), wait = 0; const draft = {};
function send(key, val, url, body) {
  draft[key] = val; wait++; pic?.draw();
  chain = chain.then(async () => { const p = await run(() => api(P(url), { body: body() })); if (--wait === 0) for (const k in draft) delete draft[k]; if (p?.id) setP(p, 'photo'); else C?.render(); });
  return chain;
}
const pairs = f => draft['pr' + f.id] || f.points, edges = f => draft['ln' + f.id] || f.lines || [], bows = f => draft['bw' + f.id] || f.bows || [], trace = (r, f) => draft[`tr${r.id}.${f.id}`] || r.pts[f.id] || [];
const setPairs = (f, L) => send('pr' + f.id, L, `/photo/${f.id}`, () => ({ points: L })), setEdges = (f, L) => send('ln' + f.id, L, `/photo/${f.id}`, () => ({ lines: L })), setBows = (f, L) => send('bw' + f.id, L, `/photo/${f.id}`, () => ({ bows: L })), setTrace = (r, f, L) => send(`tr${r.id}.${f.id}`, L, '/routes', () => ({ op: 'set', id: r.id, pts: { [f.id]: L } }));
async function post(u, b) { await chain; const p = await run(() => api(P(u), { body: b || {} })); if (p?.id) setP(p, 'photo'); return p; }
const setR = b => post('/routes', { op: 'set', id: rid, ...b });
async function solve() { await chain; const p = await run(() => api(P(`/routes/${rid}/solve`), { method: 'POST' })); if (p) { setP(p, 'photo'); meas = null; } return p; }

// ---------------- 写真への重ね描き ----------------
function over(g, T, q) {
  const f = cur(); if (!f) return; const line = (L, c, w, dash) => { if (L.length < 2) return; g.strokeStyle = c; g.lineWidth = w; g.setLineDash(dash || []); g.beginPath(); L.forEach((p, i) => i ? g.lineTo(...T(p)) : g.moveTo(...T(p))); g.stroke(); g.setLineDash([]); };
  if (showScene && scene && f.pose) { g.strokeStyle = 'rgba(0,214,255,.6)'; g.lineWidth = 1; g.beginPath(); for (let i = 0; i < scene.length; i += 4) { g.moveTo(scene[i] * q.z + q.x, scene[i + 1] * q.z + q.y); g.lineTo(scene[i + 2] * q.z + q.x, scene[i + 3] * q.z + q.y); } g.stroke(); }
  const pr = ['pair', 'axis', 'bow'].includes(mode) || !f.pose;
  if (pr) { bows(f).forEach((b, i) => { line(b, '#ffb020', 2); b.forEach(p => dot(g, T(p), '', '#b26a00')); label(g, T(b[0]), `直 ${i + 1}`, '#b26a00'); }); if (mode === 'bow') line(tmp, '#1f5fa8', 2); edges(f).forEach(e => { line([e.a, e.b], ['#ff5a4f', '#37c871', '#4c8dff'][e.k], 3); label(g, T(e.b), 'XYZ'[e.k], ['#c92a2a', '#2b8a3e', '#1c5fd0'][e.k]); }); pairs(f).forEach((c, i) => { const no = f.pose?.inl && f.pose.inl.length === pairs(f).length && !f.pose.inl[i]; dot(g, T(c.p2), String(i + 1) + (no ? ' 不使用' : ''), no ? '#8a8f96' : '#d9480f'); }); if (p2) dot(g, T(p2), '?', '#1f5fa8'); tmp.forEach(p => dot(g, T(p), '', '#1f5fa8')); return; }
  for (const r of S.p.routes) if (r.id !== rid) line(trace(r, f), 'rgba(255,255,255,.55)', 1.5, [4, 4]);
  for (const m of S.p.mounts) { const q = spot(m, f), on = m.id === mid; if (!q) continue; const v = on && m.res?.over?.[f.id]; if (v) { line([v.slice(0, 2), v.slice(2)], '#7CFC4F', 3); dot(g, T(v.slice(0, 2)), '', '#2b8a3e'); } dot(g, T(q), on ? m.name : '', on ? '#1565d8' : '#8a8f96'); }
  if (mode === 'mount') return;
  const r = route(); if (!r) return; const o = r.res?.over?.[f.id];
  if (o) { g.strokeStyle = '#7CFC4F'; g.lineWidth = 2; g.beginPath(); for (const e of o) { g.moveTo(...T(e.slice(0, 2))); g.lineTo(...T(e.slice(2))); } g.stroke(); }
  const L = trace(r, f); line(L, '#ffb020', o ? 1.5 : 2.5); if (mode === 'trace' && L.length && q.m && !q.d) line([L.at(-1), q.m], 'rgba(255,176,32,.7)', 1.5, [5, 4]);
  L.forEach((p, i) => dot(g, T(p), L.length > 1 && !i ? '始' : i === L.length - 1 && i ? `終 ${i + 1}` : String(i + 1), '#d9480f')); tmp.forEach(p => dot(g, T(p), '', '#1f5fa8'));
}
async function loadScene() {
  const f = cur(), k = f?.pose && showScene ? f.id + JSON.stringify([f.pose.rvec, f.pose.tvec, f.pose.f, S.p.parts.map(q => [q.key, q.matrix])]) : ''; if (k === sk) return; sk = k; scene = null; pic?.draw(); if (!k) return;
  try { const r = await api(P(`/photo/${f.id}/scene`), { bin: true }); if (sk === k) { scene = r.s; pic?.draw(); C?.render(); } } catch (e) { if (sk === k) toast(e.message, 'ng'); }
}

// ---------------- 表示と操作の切替え ----------------
export function enter(ctx) { C = ctx; live = true; mode = null; p3 = p2 = null; tmp = []; fix(); if (ctx.V) ctx.V.xray = false; ctx.legend(); stage(ctx); ctx.unit().then(() => live && sync()); loadScene(); ctx.render(); }
export function leave() { live = false; mode = null; if (pic?.el.parentNode) pic.el.parentNode.hidden = true; }
export function changed(ctx, why) { C = ctx; fix(); stage(ctx); if (why !== 'photo') ctx.unit(); loadScene(); sync(); }
function fix() { if (!mount()) mid = S.p.mounts[0]?.id || null; if (!cur()) { fid = photos()[0]?.id || null; mode = null; } if (!route()) { rid = S.p.routes[0]?.id || null; } }
export function stage(ctx) {
  const { V, el } = ctx, f = cur(), sp = f && (view === 'split' || ['pair', 'start', 'end'].includes(mode)), on = f && (sp || view === 'photo');
  if (f) { if (!pic) { pic = new Pic(); pic.over = over; if (location.search.includes('dev')) window.__P = pic; } if (pic.el.parentNode !== el.photo) el.photo.replaceChildren(pic.el); pic.mode = ['start', 'end'].includes(mode) ? null : mode; pic.onpt = click; pic.onrect = null; pic.grab = grab; pic.ondrag = drag; pic.load('/api' + P(`/file/${f.file}`)); pic.draw(); }
  el.photo.hidden = !on; el.photo.style.right = sp ? '50%' : '0'; const was = !!V?.sp; V?.split(!!sp); if (sp && !was && f.pose) V?.like({ ...f.pose, h: f.h });
  el.vt.style.display = on && !sp ? 'none' : ''; el.vt.style.left = sp ? '50%' : '';
}
function endBow() { const f = cur(), t = tmp; tmp = []; if (t.length > 2) setBows(f, [...bows(f), t]); pic?.draw(); say(); C.render(); }
function setMode(m) { if (mode === 'bow' && tmp.length > 2) endBow(); mode = mode === m ? null : m; p3 = p2 = null; tmp = []; stage(C); sync(); C.render(); }
/* 3D 側: クリックの受け取り、印、案内 */
function sync() {
  const V = C.V, f = cur(), r = route(); say(); if (!V) return;
  if (mode === 'pair') V.capture(q => { const p = center && q.c || q.s || q.p; p3 = p; join(); }, { edge: true });
  else if (mode === 'start' || mode === 'end') V.capture(q => setEnd(mode, q)); else V.capture(null);
  const o = { points: [], lines: [], arrows: [], ghosts: [] };
  if (mode === 'pair') { o.points = pairs(f).map((c, i) => ({ p: c.p3, text: i + 1 })); if (p3) o.points.push({ p: p3, text: '?', color: '#1565d8' }); }
  else if (r) { for (const [k, t] of [['start', '始'], ['end', '終']]) if (r[k]) o.points.push({ p: r[k].p, text: t }); const s = !done(r) && r.res; if (s) { const v = { ...vals(r), ...s.chg, path: s.path }; if (s.err || v.dn == null && v.od == null) o.lines.push({ pts: s.path }); else o.ghosts.push({ type: r.type, values: v, at: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1] }); o.lines.push({ pts: s.path }); } }
  const m = mount(); if (m?.res && !placed(m)) { o.ghosts.push({ type: m.type, values: m.res.vals, at: m.res.at }); o.points.push({ p: m.res.c, text: '取', color: '#1565d8' }); }
  V.overlay('route', o).catch(() => V.overlay('route', { ...o, ghosts: [] }));
}
function say() {
  const f = cur(), r = route(), n = f ? pairs(f).length : 0;
  C.hint(!f ? '' : { pair: p3 ? '写真（左）で、同じ場所をクリックしてください' : p2 ? '3D（右）で、同じ場所をクリックしてください' : `同じ角を、写真（左）と 3D（右）で 1 回ずつクリックします（${n} 組。6 組以上を推奨）`, axis: `${'XYZ'[ax]} 方向に平行な縁の、両端の 2 点を写真でクリックします（${tmp.length}/2）`, bow: `実物でまっすぐな縁（架台・盤・鋼材）に沿って、離れた 3 点以上を順にクリックします（${tmp.length} 点）。画面の端に近く、長い縁ほど効きます`, trace: r && `「${r.name}」の折れ点を、端から順にクリックします（${trace(r, f).length} 点）。ホイールで拡大すると正確に指せます。点はつかんで動かせます`, start: '3D（右）で、経路の始点になる口や面をクリックしてください', end: '3D（右）で、経路の終点になる口や面をクリックしてください', mount: mount() && `写真の上で「${mount().name}」の、${AIM[mount().type]}をクリックします`, od: `復元した管の、両側の縁を 1 点ずつクリックします（${tmp.length}/2）` }[mode] || (view === '3d' || !f.pose ? '' : route()?.res ? '緑: 復元した経路　水色: 今の 3D　橙: なぞった線' : showScene ? '水色: 今の 3D を重ねた線' : ''));
}
function grab(p, tol) {
  const f = cur(), r = route(), L = mode === 'trace' && r ? trace(r, f) : mode === 'pair' ? pairs(f).map(c => c.p2) : []; let b = null, d0 = tol; L.forEach((q, i) => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]); if (d < d0) { d0 = d; b = i; } }); return b;
}
function drag(i, p, end) {
  const f = cur(), r = route(); if (mode === 'trace') { const L = trace(r, f).map((q, j) => j === i ? p : q); if (end) setTrace(r, f, L); else { draft[`tr${r.id}.${f.id}`] = L; pic.draw(); } }
  else { const L = pairs(f).map((c, j) => j === i ? { ...c, p2: p } : c); if (end) setPairs(f, L); else { draft['pr' + f.id] = L; pic.draw(); } }
}
function join() { const f = cur(); if (p3 && p2) { const L = [...pairs(f), { p3, p2 }]; p3 = p2 = null; setPairs(f, L); } sync(); pic?.draw(); }
async function click(p) {
  const f = cur(), r = route(); if (!f || !mode) return; if (p[0] < 0 || p[1] < 0 || p[0] > f.w || p[1] > f.h) return;
  if (mode === 'pair') { p2 = p; join(); }
  else if (mode === 'trace' && r) { setTrace(r, f, [...trace(r, f), p]); say(); }
  else if (mode === 'axis') { tmp.push(p); if (tmp.length === 2) { const [a, b] = tmp; tmp = []; if (Math.hypot(a[0] - b[0], a[1] - b[1]) > 20) setEdges(f, [...edges(f), { k: ax, a, b }]); else toast('2 点が近すぎます。縁の両端をクリックしてください', 'ng'); } pic.draw(); say(); }
  else if (mode === 'mount' && mount()) { const m = mount(); await send(`mt${m.id}.${f.id}`, p, '/mounts', () => ({ op: 'set', id: m.id, pts: { [f.id]: p } })); await solveMount(); }
  else if (mode === 'bow') { tmp.push(p); pic.draw(); say(); C.render(); }
  else if (mode === 'od') { tmp.push(p); pic.draw(); say(); if (tmp.length === 2) { const [a, b] = tmp; tmp = []; meas = await run(() => api(P(`/routes/${rid}/od`), { body: { fid, a, b } })); C.render(); say(); pic.draw(); } }
}
async function setEnd(k, q) {
  const L = await run(() => api(P('/anchor'), { body: { iid: q.iid, p: q.p } })); if (!L) return; const o = L[0], b = o ? { p: o.p, n: o.n, dn: o.dn, cls: o.cls, fix: true, name: `${o.name}${o.dn ? `（${o.dn}A ${o.cls}）` : ''}の口の中心` } : { p: q.c || q.p, n: q.n, fix: false, name: `${part(q.iid).name} の面` };
  const r = route(), d = { [k]: b }; if (r.type === 'line' && !r.target && o?.dn && r.vals.dn == null) d.vals = { dn: o.dn }; if (await setR(d)) { mode = null; stage(C); sync(); C.render(); }
}
const vals = r => ({ ...S.meta.parts[r.type].params.reduce((a, q) => (a[q.key] = q.default, a), {}), ...(r.type === 'line' && !r.target ? { e1: '溶接', e2: '溶接' } : {}), ...(r.target ? S.p.V[r.target] : r.vals) });

// ---------------- 操作欄 ----------------
export const bar = ctx => !cur() ? null : mode ? btn('操作をやめる', () => setMode(mode), { cls: 'sm' }) : h('div.grp', null, [['photo', '写真だけ'], ['split', '並べる'], ['3d', '3D だけ']].map(([k, t]) => btn(t, () => { view = k; stage(ctx); sync(); ctx.render(); }, { cls: 'sm' + (view === k ? ' on' : ''), 'aria-pressed': view === k })));
const step = (n, t, done, ...c) => h('div.card', null, h('h3', null, h('span.tag', { cls: done ? 'ok' : '' }, done ? '✓' : n), t), c);
const B = (t, m, o = {}) => btn(t, () => setMode(m), { ...o, cls: (o.cls || '') + (mode === m ? ' on' : ''), 'aria-pressed': mode === m });
async function add() {
  const L = await pick('image/*,.heic,.tif,.tiff', true); if (!L.length) return; const d = new FormData(); d.append('iid', UNIT); L.forEach(f => d.append('files', f)); toast(`${L.length} 枚を読み込んでいます…`);
  const p = await run(() => api(P('/photos'), { form: d })); if (p) { fid = p.photos.at(-L.length).id; view = 'photo'; setP(p, 'photo'); }
}
async function newRoute(b) { const p = await post('/routes', { op: 'add', ...b }); if (!p) return; rid = p.rid; meas = null; mode = null; if (cur()?.pose) mode = 'trace'; stage(C); sync(); C.render(); }

export function panel(ctx) {
  const L = photos(), f = cur(), up = btn('写真を追加…', add, { cls: L.length ? '' : 'pri' });
  if (!L.length) return h('div.card', null, h('h3', null, 'ユニット全体の写真から配管の経路を求める'), h('p', null, '写真の上で配管・チューブ・ケーブルをなぞると、折れ点の位置を計算して 3D の部品にします。'), h('ul', { style: { margin: '8px 0', paddingLeft: '20px' } }, h('li', null, '架台の角や機器の角が 6 か所以上写るように、ユニット全体を撮る'), h('li', null, '向きを 30〜60° 変えて 2 枚以上撮る（1 枚でも、配管が縦・横・奥行きに平行なら求められます）'), h('li', null, 'ズームは使わない。トリミング（切り抜き）した写真は使えません'), h('li', null, 'レンズのゆがみ（画面の端でまっすぐな物が曲がって写る）は、対応点が 7 組以上あれば自動で調べて補正します。同じカメラで撮った写真は、まとめて調べます')), up);
  return [photoCard(L, f, up), f && poseCard(ctx, f), f && routeCard(ctx, f), route() && f && calcCard(ctx, f), f && mountCard(ctx, f)];
}
/* 弁・計器の取付位置: 写真で 1 点指すたびに計算し直す */
async function solveMount() { const p = await post(`/mounts/${mid}/solve`); if (p) { sync(); C.render(); } }
async function setM(b) { if (await post('/mounts', { op: 'set', id: mid, ...b }) && Object.keys(mount().pts).length) await solveMount(); }
function mountCard(ctx, f) {
  const L = S.p.mounts, m = mount(), s = m?.res, dn = m && placed(m), nm = t => S.meta.parts[t].name, sel = (k, lb, v, O, fn, o = {}) => h('select', { 'data-k': k, 'aria-label': lb, onchange: e => fn(e.target.value), ...o }, O.map(([a, t]) => h('option', { value: a, selected: a === v }, t)));
  return h('div.card', { 'data-card': 'mount' }, h('h3', null, h('span.tag', { cls: dn ? 'ok' : '' }, dn ? '✓' : '＋'), '弁・計器の取付位置'), h('p.small.mut', null, '写真の上で 1 点指すと、既にある配管・口・機器の面の上の位置を求めて、部品として置きます。'), !f.pose && h('p.mut', null, '先に、この写真の向きを合わせてください。'),
    L.length ? h('div.row', { style: { margin: '7px 0' } }, sel('mtsel', '取付位置', mid, L.map(q => [q.id, q.name + (placed(q) ? '（反映済み）' : '')]), v => { mid = v; mode = null; stage(C); sync(); pic?.draw(); C.render(); }, { style: { flex: 1 } }), btn('消す', async () => { mode = null; await post('/mounts', { op: 'del', id: mid }); }, { cls: 'sm dan', title: '指した点と計算結果を消します。反映済みの部品は残ります' })) : null,
    h('div.row', null, sel('mtkind', '取り付ける部品の種類', mkind, MK.map(t => [t, nm(t)]), v => { mkind = v; }), btn('＋ 取付位置を作る', async () => { const p = await post('/mounts', { op: 'add', type: mkind }); if (!p) return; mid = p.mid; mode = cur()?.pose ? 'mount' : null; stage(C); sync(); C.render(); }, { cls: 'sm' })),
    m && f.pose && !dn && [h('div.row', { style: { marginTop: '9px' } }, B(spot(m, f) ? '指し直す' : 'この写真で指す', 'mount', { cls: spot(m, f) ? 'sm' : 'sm pri' }), h('span.small.mut', null, `指す所: ${AIM[m.type]}。指した写真 ${Object.keys(m.pts).length} 枚`)),
      h('div.pf', { style: { marginTop: '6px' } }, h('span', null, '取付け方'), sel('mtmode', '取付け方', m.mode || '', MM, v => setM({ mode: v || null })), h('span', null, ['valve', 'bellows'].includes(m.type) ? '弁棒などの向き' : '取付けの向き'), sel('mtdir', '取付けの向き', m.dir || '', [['', '自動'], ...(s?.dirs || []).map(d => [d, d.toUpperCase()])], v => setM({ dir: v || null })), S.meta.parts[m.type].params.some(q => q.key === 'dn') ? [h('span', null, '呼び径'), h('span.small', null, s ? `${s.vals.dn}A ${s.vals.cls || ''}（取付先に合わせた値。「モデル」で変えられます）` : '取付先に合わせます')] : null),
      s && [h('p', { style: { margin: '8px 0 4px' } }, `${s.how}。位置の幅 `, h('b', null, `±${num(s.s95, 0)} mm`), h('span.mut.small', null, '（95%。指した位置・写真の向き・配管の経路の誤差から計算）')), h('p.small.mut', null, `ユニット座標 ${s.c.map(x => num(x, 0)).join(', ')} mm`), s.warn.map(w => h('div.note.warn', null, w)), s.note.map(w => h('div.note', null, w)),
        s.tail && h('label.chk', null, h('input', { type: 'checkbox', checked: m.cut, onchange: e => setM({ cut: e.target.checked }) }), '面間の分だけ配管を切る（先の側は新しい配管になります）'),
        h('div.row', { style: { marginTop: '9px' } }, h('span.small.mut', null, '反映した後も「元に戻す」で取り消せます'), h('span.sp'), btn('この位置に置く', async e => { const p = await run(() => api(P(`/mounts/${mid}/apply`), { method: 'POST' }), e.currentTarget); if (p) { S.sel = p.iid; mode = null; view = 'split'; setP(p, 'edit'); toast(`「${part(p.iid).name}」を置きました。重なりは「モデル」の「干渉を調べる」で確かめてください`, 'ok'); } }, { cls: 'pri' }))]],
    dn && h('div.row', { style: { marginTop: '9px' } }, tag('ok', '✓ 反映済み'), h('span.small.mut', null, `位置の幅 ±${num(s?.s95, 0)} mm`), h('span.sp'), btn('モデルで見る', () => { S.sel = m.applied; C.go('model'); }, { cls: 'sm' })));
}
function photoCard(L, f, up) {
  return h('div.card', null, h('h3', null, 'ユニット全体の写真', h('span.sp'), up), h('div.thumbs', null, L.map(x => h('button.th', { cls: x.id === fid ? 'on' : '', title: x.name, 'data-ph': x.id, onclick: () => { fid = x.id; p3 = p2 = null; tmp = []; if (view === '3d') view = 'photo'; stage(C); if (C.V?.sp && x.pose) C.V.like({ ...x.pose, h: x.h }); loadScene(); sync(); C.render(); } }, h('img', { src: '/api' + P('/file/' + x.file), alt: x.name, loading: 'lazy' }), x.pose ? tag('ok', '向き合わせ済') : tag('warn', '未合わせ')))),
    f && h('div.row.small', null, h('span.mut', null, `${f.w}×${f.h}　焦点距離 ${f.f_known ? num(f.f / Math.hypot(f.w, f.h) * 43.27, 0) + ' mm（35mm 換算）' : '不明（向きと一緒に推定します）'}`), !f.f_known && btn('入力…', async () => { const x = h('input', { inputmode: 'decimal', required: true, placeholder: '例: 26' }); const r = await dialog('焦点距離', [h('div.fld', null, '35mm 換算 mm', x), h('p.small.mut', null, 'スマートフォンの標準カメラは 24〜28 mm 程度です。')], '決定', () => api(P('/photo/' + fid), { body: { f35: +x.value } })); if (r?.id) setP(r, 'photo'); }, { cls: 'sm' }), h('span.sp'), btn('写真を削除', async () => { if (await confirmD('写真の削除', `「${f.name}」と、この写真でなぞった点を削除します。反映済みの部品は残ります。`, '削除')) { await chain; const p = await run(() => api(P('/photo/' + fid), { method: 'DELETE' })); if (p) { fid = null; setP(p, 'photo'); } } }, { cls: 'sm dan' })));
}
function poseCard(ctx, f) {
  const o = f.pose, L = pairs(f), E = edges(f), W = bows(f), open = !o || ['pair', 'axis', 'bow'].includes(mode), need = L.length >= 4 || (L.length >= 2 && E.length >= 3);
  const body = [h('div.row', null, B('対応点を取る', 'pair', { cls: L.length ? '' : 'pri' }), B('軸に平行な縁をなぞる', 'axis', { title: '対応点が 2〜3 組しか取れない時の補助です' }), mode === 'axis' && h('select', { 'data-k': 'rtax', 'aria-label': '縁の方向', onchange: e => { ax = +e.target.value; tmp = []; say(); } }, ['X', 'Y', 'Z（上下）'].map((t, i) => h('option', { value: i, selected: ax === i }, t + ' 方向'))), mode === 'pair' && h('label.chk', { title: '3D の平らな面をクリックした時、面の中心の点にします（フランジ面など）' }, h('input', { type: 'checkbox', checked: center, onchange: e => { center = e.target.checked; } }), '平らな面は中心')),
    h('div.row', { style: { marginTop: '6px' } }, B('まっすぐな縁をなぞる', 'bow', { cls: 'sm', title: 'レンズのゆがみを調べるための補助です。向きには使いません' }), mode === 'bow' && btn('この縁はここまで', endBow, { cls: 'sm pri', disabled: tmp.length < 3 }), h('label.chk', { title: '既に補正済みの写真や、対応点の 3D の寸法が怪しい時は外してください' }, h('input', { type: 'checkbox', checked: f.lens !== 'off', onchange: e => post('/photo/' + fid, { lens: e.target.checked ? 'auto' : 'off' }) }), 'レンズのゆがみを補正する')),
    L.length || E.length || W.length ? table(['対応点', '3D の位置 mm', '>ずれ', ''], [...L.map((c, i) => [`${i + 1}`, c.p3.map(x => num(x, 0)).join(', '), o?.err?.length === L.length ? (o.inl[i] ? `${num(o.err[i], 1)} 画素` : tag('ng', `✕ 不使用 ${num(o.err[i], 0)} 画素`)) : '—', btn('消す', () => setPairs(f, pairs(f).filter((_, j) => j !== i)), { cls: 'sm', 'aria-label': `対応点 ${i + 1} を消す` })]), ...E.map((e, i) => [`縁 ${'XYZ'[e.k]}`, '', o?.lerr?.length === E.length ? `${num(o.lerr[i], 1)} 画素` : '—', btn('消す', () => setEdges(f, edges(f).filter((_, j) => j !== i)), { cls: 'sm' })]), ...W.map((e, i) => [`直 ${i + 1}`, `${e.length} 点（ゆがみ用）`, '', btn('消す', () => setBows(f, bows(f).filter((_, j) => j !== i)), { cls: 'sm', 'aria-label': `まっすぐな縁 ${i + 1} を消す` })])], { max: '210px' }) : null,
    h('div.row', { style: { marginTop: '7px' } }, h('span.small.mut', null, `対応点 ${L.length} 組${E.length ? `・縁 ${E.length} 本` : ''}${need ? '' : '（4 組以上必要、6 組以上を推奨）'}`), h('span.sp'), btn(o ? 'もう一度合わせる' : '向きを合わせる', async () => { const p = await post('/photo/' + fid, { solve: true }); if (p) { mode = null; showScene = true; stage(C); loadScene(); sync(); C.render(); const q = cur().pose; toast(`向きを合わせました（ずれ ${num(q.rms, 1)} 画素）。水色の線が写真と重なるか確かめてください${p.reposed?.length ? `。ゆがみが分かったので、同じカメラの写真 ${p.reposed.length} 枚も合わせ直しました` : ''}`, 'ok'); } }, { cls: 'pri', disabled: !need }))];
  return step(1, '写真と 3D の向きを合わせる', !!o, o && [h('div.row', null, h('span', null, `${o.how}、ずれ ${num(o.rms, 1)} 画素`), h('span.sp'), h('label.chk', null, h('input', { type: 'checkbox', checked: showScene, onchange: e => { showScene = e.target.checked; loadScene(); pic?.draw(); say(); } }), '今の 3D を重ねる'), showScene && !scene && h('span.spin')), lensLine(o), o.warn.map(w => h('div.note.warn', null, w))], open ? body : h('details', null, h('summary', null, '対応点を直す'), body));
}
/* レンズのゆがみの扱い（部品の写真の画面でも使う） */
export function lensLine(o) {
  const z = o.lens; if (!z) return null; if (z.state === 'off') return h('p.small.mut', null, 'レンズのゆがみ: 補正しない設定です');
  return h('p.small', { style: { marginTop: '5px' } }, 'レンズのゆがみ: ', o.k ? [tag('ok', '✓ 補正した'), ` 画面の隅で ${num(Math.abs(z.px), 0)} ± ${num(z.spx, 0)} 画素（${num(100 * Math.abs(z.k1), 1)}%、${z.k1 > 0 ? 'たる形' : '糸巻き形'}）`, z.state === 'shared' ? `。同じカメラの写真 ${z.n} 枚から` : ''] : [tag(z.state === 'few' ? 'warn' : '', z.state === 'few' ? '! 推定していない' : '補正なし'), ' ', h('span.mut', null, z.why)]);
}
function routeCard(ctx, f) {
  const R = S.p.routes, r = route(), s = part(S.sel), can = s && KIND[s.type] && !R.some(q => q.target === s.iid);
  return step(2, '経路をなぞる', !!r && Object.values(r.pts).some(l => l.length > 1), !f.pose && h('p.mut', null, '先に、この写真の向きを合わせてください。'), R.length ? h('div.row', { style: { marginBottom: '7px' } }, h('select', { 'data-k': 'rtsel', 'aria-label': '経路', style: { flex: 1 }, onchange: e => { rid = e.target.value; meas = null; mode = null; stage(C); sync(); C.render(); } }, R.map(q => h('option', { value: q.id, selected: q.id === rid }, `${q.name}（${q.target ? 'ある部品を直す' : '新しい部品'}${done(q) ? '・反映済み' : ''}）`))), btn('消す', async () => { if (await confirmD('経路の削除', `「${r.name}」でなぞった点と計算結果を消します。反映済みの部品は残ります。`, '消す')) { mode = null; await post('/routes', { op: 'del', id: rid }); } }, { cls: 'sm dan' })) : null,
    h('div.row', null, h('select', { 'data-k': 'rtkind', 'aria-label': '新しい経路の種類', onchange: e => { kind = e.target.value; } }, Object.entries(KIND).map(([k, t]) => h('option', { value: k, selected: k === kind }, t))), btn('＋ 新しく作る', () => newRoute({ type: kind }), { cls: 'sm' + (R.length || can ? '' : ' pri') }), can && btn(`「${s.name}」を写真に合わせて直す`, () => newRoute({ target: s.iid }), { cls: 'sm pri' })), !can && !R.length && h('p.small.mut', { style: { marginTop: '6px' } }, '既に 3D にある配管を実物に合わせて直す時は、左の一覧か 3D でその配管を選んでください。'),
    r && f.pose && traceBox(r, f));
}
const done = r => { const q = r.applied && part(r.applied), a = q && S.p.V[q.iid].path, b = r.res?.path; if (!a || !b || a.length !== b.length) return false; const M = q.matrix; return a.every((p, i) => [0, 1, 2].every(k => Math.abs(M[k] * p[0] + M[4 + k] * p[1] + M[8 + k] * p[2] + M[12 + k] - b[i][k]) < .5)); };
function traceBox(r, f) {
  const n = trace(r, f).length, C2 = S.meta.parts[r.type].params.find(q => q.key === OD[r.type]), v = vals(r), other = photos().filter(q => q.pose && q.id !== fid);
  const end = (k, t) => [h('span', null, t), h('div.row', null, r[k] ? h('span.small', { style: { flex: 1 } }, r[k].name, h('span.mut', null, ` ${r[k].p.map(x => num(x, 0)).join(', ')}`)) : h('span.small.mut', { style: { flex: 1 } }, '指定なし'), B(r[k] ? '3D で変える' : '3D で指定', k, { cls: 'sm', title: 'ノズルやフランジの近くをクリックすると、口の中心に合わせます' }), r[k] && btn('外す', () => setR({ [k]: null }), { cls: 'sm', 'aria-label': `${t}の指定を外す` }))];
  return h('div', { style: { marginTop: '9px' } }, h('div.row', null, B(n ? '続けてなぞる' : 'この写真でなぞる', 'trace', { cls: n ? '' : 'pri' }), btn('1 点戻す', () => setTrace(r, f, trace(r, f).slice(0, -1)), { cls: 'sm', disabled: !n }), btn('この写真の点を消す', () => setTrace(r, f, []), { cls: 'sm', disabled: !n }), h('span.small.mut', null, `この写真 ${n} 点${other.length ? '、ほかの写真 ' + other.map(q => trace(r, q).length).join('・') + ' 点' : ''}`)),
    h('p.small.mut', { style: { margin: '6px 0' } }, '曲がりは、前後の管の中心線を延ばして交わる所を指します。どの写真でも、同じ折れ点を 1 つも飛ばさずに指してください。'),
    h('div.pf', null, r.target ? [h('span', null, '太さ'), h('span.small', null, `${r.type === 'line' ? v.dn + 'A' : 'φ' + v.od}（「モデル」で変えられます）`)] : [h('span', null, r.type === 'line' ? '呼び径' : '外径 mm'), C2.kind === 'choice' ? h('select', { 'data-k': 'rtod', 'aria-label': '太さ', onchange: e => setR({ vals: { [C2.key]: C2.choices[e.target.selectedIndex] } }) }, C2.choices.map(c => h('option', { selected: c === v[C2.key] }, r.type === 'line' ? `${c}A` : c))) : h('input', { 'data-k': 'rtod', inputmode: 'decimal', style: { width: '80px' }, value: v[C2.key], onchange: e => setR({ vals: { [C2.key]: e.target.value } }) })], end('start', '始点'), end('end', '終点')));
}
function calcCard(ctx, f) {
  const r = route(), s = r.res, n = photos().filter(q => q.pose && trace(r, q).length > 1).length, okd = done(r), W = s && Math.max(...s.s95);
  const seg = s && table(['区間', '向き', '>長さ mm', ''], s.seg.map((q, i) => [`${i + 1}→${i + 2}`, h('select', { 'data-k': 'sg' + i, 'aria-label': `区間 ${i + 1} の向き`, onchange: async e => { const a = s.seg.map((x, j) => r.axes?.[j] || null); a[i] = e.target.value || null; if (await setR({ axes: a })) solve(); } }, AXN.filter(([k]) => s.n > 1 || k !== 'xyz').map(([k, t]) => h('option', { value: k, selected: (r.axes?.[i] || '') === k }, k ? t : `自動: ${JA[q.a]}`))), num(q.len, 0), q.why ? h('span', { title: q.why }, tag('warn', '! 確認')) : '']));
  return step(3, '計算して組立に反映する', okd, h('div.row', null, h('span.small.mut', null, n ? `写真 ${n} 枚を使用` : 'まだなぞっていません'), h('span.sp'), btn(s ? '計算し直す' : '経路を計算する', e => run(solve, e.currentTarget), { cls: s ? '' : 'pri', disabled: !n })), n === 1 && !(r.start && r.end) && h('div.note', null, '写真 1 枚で求めるには、始点の指定が必要です。終点も指定するか、別の向きの写真でもなぞると、向きの取り違えが大きく減ります。'),
    s && [h('p', { style: { margin: '8px 0 4px' } }, `延長 ${num(s.len, 0)} mm、折れ点の位置の幅 `, h('b', null, `±${num(W, 0)} mm`), h('span.mut.small', null, `（95%。クリックと向きの誤差から計算）　写真とのずれ ${num(s.rms, 1)} 画素`)), s.gap != null && h('p.small', null, `${okd ? '直す前' : '今'}の 3D の経路との差: 最大 ${num(s.gap, 0)} mm　`, okd ? null : s.gap <= W ? tag('ok', '✓ 誤差の範囲') : tag('warn', '! 実物と違う可能性')), s.close && h('p.small.mut', null, `終点を使わずに解いた時の、終点のずれ ${num(s.close.d, 0)} mm（見込み ±${num(s.close.exp, 0)} mm）`),
      s.warn.map(w => h('div.note.warn', null, w)), s.note.map(w => h('div.note', null, w)), s.err && h('div.note.ng', null, `このままでは部品になりません。${s.err}`), seg, s.seg.filter(q => q.why).map((q, i) => h('p.small.mut', null, `区間 ${s.seg.indexOf(q) + 1}: ${q.why}`)),
      odBox(r), h('div.row', { style: { marginTop: '9px' } }, okd ? tag('ok', '✓ 反映済み') : h('span.small.mut', null, '反映した後も「元に戻す」で取り消せます'), h('span.sp'), okd && btn('モデルで見る', () => { S.sel = r.applied; C.go('model'); }, { cls: 'sm' }), !okd && btn(r.target ? 'この経路に直す' : '部品として追加する', async e => { const p = await run(() => api(P(`/routes/${rid}/apply`), { method: 'POST' }), e.currentTarget); if (p) { S.sel = p.iid; view = 'split'; setP(p, 'edit'); toast(r.target ? '経路を直しました。つながる部品との重なりは「モデル」の「干渉を調べる」で確かめてください' : `「${part(p.iid).name}」を追加しました`, 'ok'); } }, { cls: 'pri', disabled: !!s.err }))]);
}
function odBox(r) {
  const k = OD[r.type], set = v => setR({ vals: { [k]: v } }).then(p => p && solve());
  return h('details', { open: !!meas || mode === 'od', style: { marginTop: '8px' } }, h('summary', null, '太さを写真で確かめる'), h('div.row', { style: { margin: '6px 0' } }, B('管の両縁をクリックする', 'od', { cls: 'sm' }), h('span.small.mut', null, '写真の上で、同じ所の両側の縁を 1 点ずつ指します')),
    meas && [h('p', null, `外径 ${num(meas.od, 0)} ± ${num(meas.s, 0)} mm（区間 ${meas.seg + 1}）`), table(['候補', '>外径 mm', '>確からしさ', ''], meas.cand.map(c => [r.type === 'line' ? `${c.v}A` : `φ${c.v}`, num(c.od, 1), `${Math.round(c.p * 100)}%`, r.target ? '' : vals(r)[k] === c.v ? tag('ok', '使用中') : btn('使う', () => set(c.v), { cls: 'sm' })])), h('p.small.mut', null, '保温材や塗装のある管は、太く出ます。候補が僅差の時は現物で確かめてください。')]);
}
addEventListener('keydown', e => { if (e.key === 'Escape' && live && mode && !document.querySelector('dialog[open]')) { e.preventDefault(); setMode(mode); } });
