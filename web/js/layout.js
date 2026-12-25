// 配置検討: 3D で機器と配管を動かす → 引き直し → 検証 → 模擬運転 → 案の探索と比較 → 採用
import * as THREE from 'three';
import { S, h, fill, btn, num, run, api, P, setP, job, busy, table, stag, tag, toast, dialog, confirmD, STN } from './ui.js';
import { line } from './chart.js';
const CL = { ng: '#d2342a', warn: '#e39a1b', na: '#7d6bb0', ok: '#2e9e5b' }, RK = { ng: 3, warn: 2, na: 1, ok: 0 };
let D = null, pid = null, tab = 'move', C = null, cur = null, hist = [], sending = null, drag = null, off = null, opts = null, step = 10, grab = true, bend = false, showOk = false, seeTest = null, tests = null, assume = {}, sMove = null, reach = 300, turn = true;

const V = () => C?.V, vp = i => D?.view.parts.find(q => q.iid === i), nm = i => vp(i)?.name || S.p.parts.find(q => q.iid === i)?.name || i;
const mvOf = i => D.lay.mv[i] || [0, 0, 0, 0], mvb = i => D?.movable.find(m => m.iid === i), isMv = i => { const m = mvb(i); return !!m && (!m.extra || m.main || i === S.sel); }, isLine = i => !!D?.lines.includes(i);
const payload = () => structuredClone({ mv: D.lay.mv, sp: D.lay.sp, fx: D.lay.fx, cond: D.lay.cond || {} });
const sg = v => `${v > 0 ? '+' : ''}${num(v, 1)}`;
const paint = () => S.step === 'layout' && C?.render();

async function load() { const id = S.p.id; const r = await run(() => api(P('/layout'))); if (!r || S.p?.id !== id) return; if (pid !== id) { pid = id; hist = []; assume = {}; tests = null; sMove = null; cur = opts = null; seeTest = null; } D = r; await draw(); paint(); }
async function draw() {
  if (!V() || !D || S.step !== 'layout') return; const v = D.view;
  await V().unit({ parts: v.parts, V: v.V }); if (S.step !== 'layout') return; marks();
}
/* 3D の色と印。検証の結果が今の案の物である時だけ色を付ける */
function marks() {
  const w = V(); if (!w || !D) return; const c = D.check && !D.check.stale ? D.check : null, on = tab === 'check' && c, pt = [], ln = [], tint = {};
  if (on) { for (const [i, s] of Object.entries(c.tint)) tint[i] = CL[s]; let n = 0; for (const q of c.items) if (q.state !== 'ok') { n++; if (q.pos) pt.push({ p: q.pos, text: String(n), color: cur === q.id ? '#0b3d91' : CL[q.state] }); } }
  if (on && bend) { const m = Math.max(...c.shape.flatMap(q => q.u.map(u => Math.hypot(...u))), 1e-9), k = Math.min(60 / m, 2000); for (const q of c.shape) ln.push({ pts: q.P.map((a, j) => a.map((x, i) => x + q.u[j][i] * k)), color: '#7a2fd0', r: 9 }); bend = { k, m }; }
  if (tab === 'move') { for (const m of D.movable) if (m.iid !== S.sel && (!m.extra || m.main)) tint[m.iid] = '#6fa3dc'; for (const [i, t] of D.lay.sp) { const p = at(i, t); if (p) pt.push({ p, text: '支', color: '#17683a' }); } }
  w.overlay('lay', { tint, points: pt, lines: ln });
}
// 経路点（ユニット座標）。取付先のある追加部品は、部品座標で持っている
const pathOf = i => { const L = D.view.V[i]?.path, M = vp(i)?.matrix; return Array.isArray(L) ? L.map(q => [0, 1, 2].map(j => M[j] * q[0] + M[4 + j] * q[1] + M[8 + j] * q[2] + M[12 + j])) : null; };
function at(i, t) { const L = pathOf(i); if (!L) return null; const d = L.slice(1).map((q, k) => Math.hypot(...q.map((x, j) => x - L[k][j]))); let s = t * d.reduce((a, b) => a + b, 0); for (let k = 0; k < d.length; k++) { if (s <= d[k] || k === d.length - 1) return L[k].map((x, j) => x + (L[k + 1][j] - x) * Math.min(s / (d[k] || 1), 1)); s -= d[k]; } }

/* 案を変えて配管を引き直す。続けて操作した時は前の処理が終わってから送る */
async function plan(f, o = {}) {
  while (sending) await sending; if (!D) return false;
  const b = payload(), was = payload(); f(b); let ok = false;
  sending = (async () => { C?.hint('配管を引き直しています…'); const r = await run(() => api(P('/layout/plan'), { body: b })); if (r && S.p?.id === pid) { if (!o.back) { hist.push(was); if (hist.length > 60) hist.shift(); } D = { ...D, ...r }; for (const k of ['check', 'test']) if (D[k]) D[k].stale = true; opts = null; ok = true; for (const q of r.log.filter(q => !q.ok || q.drop)) toast(`${q.name}: ${q.why}`, 'ng'); } })();
  await sending; sending = null; if (S.step !== 'layout') return ok; V()?.overlay('drag', null); V()?.pose(null); await draw(); hint(); paint(); if (ok) recheck(); return ok;
}
let rt = 0; function recheck() { clearTimeout(rt); if (auto()) rt = setTimeout(() => S.step === 'layout' && !busy('layout_check') && check(), 700); }
const auto = () => localStorage.getItem('layauto') === '1';
const check = () => job(() => api(P('/layout/check'), { method: 'POST' }), async () => { await load(); if (D?.check?.stale && auto()) recheck(); }, '配置の検証');
const undo = async () => { const b = hist.pop(); if (b) await plan(q => { q.mv = b.mv; q.sp = b.sp; q.fx = b.fx; q.cond = b.cond; }, { back: true }); };
function hint() { C?.hint(tab !== 'move' ? '' : grab ? '青い機器は、つかんで動かせます（Shift を押しながらで上下）。配管と追加した付属品は、クリックで選んでからつかみます' : '「つかんで動かす」が切れています'); }

// ---------------- 3D でつかんで動かす ----------------
const UX = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(a => new THREE.Vector3(...a)), snap = x => Math.round(x / step) * step;
function segAt(i, p) { const L = pathOf(i); let b = null; L?.slice(1).forEach((q, k) => { const a = new THREE.Vector3(...L[k]), c = new THREE.Vector3(...q), d = new THREE.Line3(a, c).closestPointToPoint(p, true, new THREE.Vector3()).distanceTo(p); if (!b || d < b.d) b = { d, k, u: c.sub(a).normalize() }; }); return b; }
function down(e) {
  const w = V(); if (!grab || tab !== 'move' || e.button || !w || !D || sending || S.step !== 'layout' || w.mode !== 'unit') return; const q = w.cast(e), i = q?.object.userData.iid; if (!i) return;
  const o = q.point.clone(), cam = w.cam.getWorldDirection(new THREE.Vector3());
  if (isMv(i)) drag = { i, o, kind: 'mv', cam };
  else if (i === S.sel && isLine(i) && pathOf(i)) { const s = segAt(i, o), n = pathOf(i).length; if (!s) return; if (s.k === 0 || s.k === n - 2) { drag = { i, kind: 'end' }; } else drag = { i, o, kind: 'seg', k: s.k, u: s.u, cam }; }
  else return;
  drag.xy = [e.clientX, e.clientY]; drag.d = [0, 0, 0]; e.stopImmediatePropagation(); e.preventDefault(); addEventListener('pointermove', move); addEventListener('pointerup', up); addEventListener('pointercancel', up);
}
function onPlane(e, n, o) { const w = V(), b = w.r.domElement.getBoundingClientRect(), r = new THREE.Raycaster(); r.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), w.cam); return r.ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(n, o), new THREE.Vector3()); }
function move(e) {
  const g = drag, w = V(); if (!g || !w) return; if (!g.on && Math.hypot(e.clientX - g.xy[0], e.clientY - g.xy[1]) < 4) return; g.on = true; if (g.kind === 'end') return;
  if (g.kind === 'mv') {
    const up1 = e.shiftKey || Math.abs(g.cam.z) < .12; if (up1 !== g.up) { g.base = [...g.d]; g.from = null; g.up = up1; }
    const n = up1 ? new THREE.Vector3(g.cam.x, g.cam.y, 0).normalize() : UX[2]; if (n.lengthSq() < .5) return; const p = onPlane(e, n, g.o); if (!p) return; g.from ||= p; const d = p.clone().sub(g.from);
    g.d = up1 ? [e.shiftKey ? g.base[0] : snap(g.base[0] + d.x), e.shiftKey ? g.base[1] : snap(g.base[1] + d.y), snap(g.base[2] + d.z)] : [snap(g.base[0] + d.x), snap(g.base[1] + d.y), g.base[2]];
    if (g.d.some(x => Math.abs(x) > 6000)) return; const T = new THREE.Matrix4().makeTranslation(...g.d), m = {}; for (const i of [g.i, ...(D.movable.find(q => q.iid === g.i).with || [])]) { const x = w.items.get(i); if (x?.B) m[i] = T.clone().multiply(x.B).toArray(); } w.pose(m);
    C.hint(`${nm(g.i)}: X ${sg(g.d[0])}　Y ${sg(g.d[1])}　Z ${sg(g.d[2])} mm`);
  } else {
    const p = onPlane(e, g.cam, g.o); if (!p) return; const d = p.sub(g.o); d.addScaledVector(g.u, -d.dot(g.u)); const a = d.toArray(), k = a.map(Math.abs).indexOf(Math.max(...a.map(Math.abs))); g.d = [0, 0, 0]; g.d[k] = snap(a[k]);
    const L = pathOf(g.i).map(q => [...q]); for (const j of [g.k, g.k + 1]) L[j] = L[j].map((x, m) => x + g.d[m]); g.L = L; w.overlay('drag', { lines: [{ pts: L, color: '#d9480f', r: 14 }] }); C.hint(`${nm(g.i)}: ${'XYZ'[k]} ${sg(g.d[k])} mm`);
  }
}
async function up(e) {
  removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); const g = drag; drag = null; if (!g) return;
  if (!g.on) { hint(); return C.select(g.i); }
  if (g.kind === 'end') return toast('端の区間は機器の口に合わせているため動かせません。途中の区間をつかむか、別の経路を選んでください');
  if (e.type === 'pointercancel' || !g.d.some(x => x)) { V()?.pose(null); V()?.overlay('drag', null); return hint(); }
  if (g.kind === 'mv') { if (S.sel !== g.i) { S.sel = g.i; C.select(g.i); } await plan(b => { const m = [...(b.mv[g.i] || [0, 0, 0, 0])]; g.d.forEach((x, k) => { m[k] += x; }); b.mv[g.i] = m; }); } else await plan(b => { b.fx[g.i] = g.L.slice(1, -1); });
}

// ---------------- 画面 ----------------
const cnt = c => ['ng', 'warn', 'na', 'ok'].filter(k => c[k]).map(k => tag(k, `${STN[k]} ${c[k]}`));
const xyz = (m) => [...'XYZ'].map((a, k) => m[k] ? `${a} ${sg(m[k])}` : '').filter(Boolean).join('　') + (m[3] ? `　${m[3]}° 回転` : '') || '標準の位置';
function head() {
  const n = Object.keys(D.lay.mv).length, s = D.lay.sp.length, r = Object.keys(D.lay.fx || {}).length, std = !n && !s && !r;
  return h('div.card', null, h('h3', null, '検討中の案', D.same ? tag('ok', std ? '標準の配置' : '採用済み') : tag('warn', 'まだ採用していません')),
    h('p.small.mut', null, std ? '機器も配管も標準の位置です。' : `機器の移動 ${n}、経路の指定 ${r}、支持の追加 ${s}。採用するまで、図面やほかの計算には影響しません。`),
    h('div.row', { style: { marginTop: '7px' } }, btn('ひとつ戻す', undo, { cls: 'sm', disabled: !hist.length }), btn('標準の配置へ', () => plan(b => { b.mv = {}; b.sp = []; b.fx = {}; }), { cls: 'sm', disabled: std }), btn('案を保存…', save, { cls: 'sm' }), h('span.sp'),
      btn('この案を採用', adopt, { cls: 'pri sm', disabled: D.same, title: '図面・全体図・配管計装図へ反映します。元に戻せます' })));
}
async function save() { const f = h('input', { value: `案 ${D.saved.length + 1}`, required: true, maxLength: 60, 'data-k': 'layname' }); const r = await dialog('案を保存', h('div.fld', null, '案の名前', f), '保存', () => api(P('/layout/save'), { body: { name: f.value } })); if (r?.saved) { D.saved = r.saved; toast('案を保存しました。「探す・比べる」で比較できます', 'ok'); paint(); } }
async function adopt(e) {
  const c = D.check && !D.check.stale ? D.check.count : null, t = e.currentTarget, m = !c ? 'この案はまだ検証していません。' : c.ng ? `検証で不適合が ${c.ng} 件あります。` : '';
  if (m && !await confirmD('案の採用', `${m}このまま採用しますか。採用した後も「元に戻す」で戻せます。`, '採用する')) return;
  const p = await run(() => api(P('/layout/adopt'), { method: 'POST' }), t); if (p) { hist = []; toast('採用しました。図面・全体図・配管計装図に反映されます', 'ok'); setP(p, 'edit'); }
}
function moveTab() {
  const F = (i, k) => h('input', { 'data-k': `lay.${i}.${k}`, inputmode: 'decimal', value: String(mvOf(i)[k]), 'aria-label': `${nm(i)} ${'XYZ'[k]} の移動量`, onfocus: e => e.target.select(), onkeydown: e => { if (e.key === 'Enter') e.target.blur(); }, onchange: e => { const v = e.target.value.trim(); if (v === '' || !Number.isFinite(+v)) { e.target.classList.add('err'); toast('移動量は数値で入力してください', 'ng'); return; } plan(b => { const m = [...(b.mv[i] || [0, 0, 0, 0])]; m[k] = +v; b.mv[i] = m; }).then(ok => ok || paint()); } });
  const mrow = m => h('div', { style: { padding: '6px 0', borderTop: '1px solid var(--line2)', background: S.sel === m.iid ? 'var(--sel)' : '' } }, h('div.row', null, h('button.btn.link', { onclick: () => C.select(m.iid) }, m.name), h('span.sp'), m.turn && btn('↻ 90°', () => plan(b => { const q = [...(b.mv[m.iid] || [0, 0, 0, 0])]; q[3] = (q[3] + 90) % 360; b.mv[m.iid] = q; }), { cls: 'sm', title: '上から見て 90° 回します', 'aria-label': `${m.name} を 90° 回す` }), m.turn && h('span.small.mut', null, `${mvOf(m.iid)[3]}°`), btn('戻す', () => plan(b => { delete b.mv[m.iid]; }), { cls: 'sm', disabled: !D.lay.mv[m.iid], 'aria-label': `${m.name} を元の位置へ戻す` })),
      m.on ? h('div.small.mut', null, `取付先「${nm(m.on)}」と一緒に動きます`) : null, h('div.xyz', { style: { marginTop: '4px' } }, [0, 1, 2].map(k => h('label', null, 'XYZ'[k], F(m.iid, k)))));
  const ex = D.movable.filter(m => m.extra), sub = ex.filter(m => !m.main);                  // 付属品（弁・計器など）は数が多くなるので、たたんでおく
  return [h('div.card', null, h('h3', null, '機器の位置', h('span.mut.small', null, '標準の位置からの移動量 mm')), D.movable.filter(m => !m.extra).map(mrow),
    h('label.row.small', { style: { marginTop: '6px' } }, '3D で動かす時の刻み', h('select', { onchange: e => { step = +e.target.value; } }, [1, 5, 10, 50, 100].map(x => h('option', { value: x, selected: x === step }, `${x} mm`)))),
    h('p.small.mut', null, '圧縮機本体と電動機は軸のつながりで位置が決まるため、動かせません。')),
    ex.length ? h('div.card', { 'data-added': 1 }, h('h3', null, '追加した機器の位置', h('span.mut.small', null, '今の設計の位置からの移動量 mm')), ex.filter(m => m.main).map(mrow), sub.length ? h('details', { open: sub.some(m => m.iid === S.sel) }, h('summary', null, `追加した付属品 ${sub.length} 点`), sub.map(mrow)) : null,
      h('p.small.mut', { style: { marginTop: '6px' } }, 'つながった弁やガスケットは一緒に動き、配管（自由経路）は端を合わせて引き直します。採用すると「モデル」の位置に書き込み、移動量は 0 に戻ります。')) : null, pipe(), logs()];
}
function pipe() {
  const i = isLine(S.sel) ? S.sel : null, sp = D.lay.sp.map((q, k) => [q, k]);
  const pos = h('input', { type: 'range', min: 5, max: 95, value: 50, 'aria-label': '支持の位置', style: { flex: 1 }, oninput: e => { t.textContent = e.target.value + '%'; const p = at(i, e.target.value / 100); if (p) V()?.overlay('drag', { points: [{ p, text: '支', color: '#d9480f' }] }); } }), t = h('span', { style: { width: '38px' } }, '50%');
  return h('div.card', null, h('h3', null, '配管の経路と支持'),
    h('select', { 'data-k': 'layline', style: { width: '100%' }, 'aria-label': '配管を選ぶ', onchange: e => e.target.value && C.select(e.target.value) }, h('option', { value: '' }, '配管を選んでください（3D のクリックでも選べます）'), D.lines.map(q => h('option', { value: q, selected: q === i }, nm(q)))),
    i && [h('div.row', { style: { marginTop: '8px' } }, btn('別の経路を探す', async e => { const r = await run(() => api(P('/layout/options/' + i)), e.currentTarget); if (r) { opts = { i, L: r }; if (!r.length) toast('ほかに通せる経路は見つかりませんでした'); paint(); } }, { cls: 'sm' }), D.lay.fx?.[i] && btn('自動の経路に戻す', () => plan(b => { delete b.fx[i]; }), { cls: 'sm' }), D.lay.fx?.[i] ? tag('manual', '経路を指定済み') : tag('', '自動の経路')),
      opts?.i === i && opts.L.length ? table(['候補', '>長さ m', '>曲がり', '>ほかとのすきま mm', ''], opts.L.map((o, k) => [`経路 ${k + 1}`, num(o.L / 1000, 2), o.bends, o.gap == null ? '—' : num(o.gap, 0), h('div.row', null, btn('見る', () => V()?.overlay('drag', { lines: [{ pts: [pathOf(i)[0], ...o.mid, pathOf(i).at(-1)], color: '#d9480f', r: 14 }] }), { cls: 'sm' }), btn('使う', () => plan(b => { b.fx[i] = o.mid; }), { cls: 'sm' }))])) : null,
      pathOf(i) && h('div.row', { style: { marginTop: '8px' } }, '支持を足す', pos, t, btn('追加', () => plan(b => { b.sp.push([i, pos.value / 100]); }), { cls: 'sm' }))],
    sp.length ? h('div', { style: { marginTop: '8px' } }, table(['追加した支持', '>位置', ''], sp.map(([q, k]) => [nm(q[0]), `${num(q[1] * 100, 0)}%`, btn('外す', () => plan(b => { b.sp.splice(k, 1); }), { cls: 'sm' })]))) : null);
}
const logs = () => D.log.length ? h('details.card', null, h('summary', null, `引き直した配管 ${D.log.length} 本`), table(['配管', '理由'], D.log.map(q => [q.name, q.why]))) : null;

function focus(q) {
  cur = q.id; const w = V(); if (w) { if (q.pos) { const p = new THREE.Vector3(...q.pos), d = w.cam.position.clone().sub(w.ctl.target).normalize(); w.ctl.target.copy(p); w.cam.position.copy(p).addScaledVector(d, Math.max(w.R * 1.5, 900)); w.ctl.update(); } else if (q.iid) w.fit(null, q.iid); }
  if (q.iid) S.sel = q.iid; w?.style(); marks(); paint();
}
const item = (q, n) => h('div', { 'data-item': q.id, style: { borderTop: '1px solid var(--line2)', padding: '7px 4px', background: cur === q.id ? 'var(--sel)' : '' } }, h('div.row', null, n && h('span.tag', null, n), stag(q.state), h('button.btn.link', { style: { textAlign: 'left', whiteSpace: 'normal', fontWeight: 600 }, title: '3D でこの場所へ寄ります', onclick: () => focus(q) }, q.name)), h('div.small', null, q.why), q.fix ? h('div.note', null, h('b', null, 'どうするか: '), q.fix, q.act?.sp ? [' ', btn('ここに支持を足す', () => plan(b => { b.sp.push(q.act.sp); }), { cls: 'sm' })] : q.act?.mv ? [' ', btn('この分だけ動かす', () => plan(b => { const m = [...(b.mv[q.act.mv[0]] || [0, 0, 0, 0])]; q.act.mv.slice(1).forEach((x, k) => { m[k] += x; }); b.mv[q.act.mv[0]] = m; }), { cls: 'sm' })] : null) : null);
// 検証の条件。初めの値のままなら、何も加えない
function condBox() {
  const cv = D.lay.cond || {}, set = (k, v) => plan(b => { if (v === '') delete b.cond[k]; else b.cond[k] = +v; }).then(ok => ok || paint()), on = k => +(cv[k] ?? D.cond.find(q => q.key === k).val) === 1;
  const chk = (k, t) => h('label.chk', null, h('input', { type: 'checkbox', 'data-k': 'cd.' + k, checked: on(k), onchange: e => set(k, e.target.checked ? 1 : '') }), t);
  const fld = q => h('label.dim.nw', null, h('span', null, q.name), h('input', { 'data-k': 'cd.' + q.key, inputmode: 'decimal', placeholder: String(q.val), value: cv[q.key] ?? '', onchange: e => { const v = e.target.value.trim(); if (v !== '' && !Number.isFinite(+v)) { e.target.classList.add('err'); toast('数値を入力してください', 'ng'); return; } set(q.key, v); } }), h('span.u', null, q.unit));
  const F = L => h('div.dims', null, D.cond.filter(q => L.includes(q.key)).map(fld));
  return h('details.card', { open: Object.keys(cv).length > 0, 'data-cond': 1 }, h('summary', null, '検証の条件（重さ・支持）'), h('p.small.mut', null, '初めは保温を入れず、支持は U ボルトで上下とも止まるとして計算します。空欄は薄い字の値（仮定値）を使います。'),
    chk('ins', '保温の重さを入れる'), on('ins') ? F(['t', 'rho', 'clad', 'tmin']) : null, F(['lvl']), chk('sup', '支持は載せるだけ（浮き上がりと摩擦を考える）'), on('sup') ? F(['mu']) : null);
}
function checkTab() {
  const c = D.check, b = busy('layout_check'), run1 = h('div.row', null, btn(b ? '検証しています…' : 'この案を検証', check, { cls: 'pri', disabled: b }), h('label.chk.small', null, h('input', { type: 'checkbox', checked: auto(), onchange: e => { localStorage.setItem('layauto', e.target.checked ? '1' : '0'); if (e.target.checked) recheck(); } }), '動かすたびに自動で検証'));
  const intro = h('p.small.mut', null, '配管のつながり、重なり、保守の空間、支持の間隔、応力、ノズルにかかる力、振動、脈動、圧力損失、重心を調べます。');
  if (!c) return [h('div.card', null, h('h3', null, '検証'), run1, intro), condBox()];
  let n = 0; const no = {}; for (const q of c.items) if (q.state !== 'ok') no[q.id] = ++n; const G = c.groups.map(g => [g, c.items.filter(q => q.group === g)]).filter(g => g[1].length), pf = c.perf, sum = L => ['ng', 'warn', 'na', 'ok'].find(s => L.some(q => q.state === s));
  return [h('div.card', null, h('h3', null, '検証', cnt(c.count)), c.stale && h('div.note.warn', null, '案か設計を変える前の結果です。検証し直してください。'), run1,
    h('div.kpis', { style: { margin: '10px 0 4px' } }, [['配管の延長', num(c.length, 2), 'm'], ['圧力損失で減る風量', num(-pf.dm * 100, 1), '%'], ['軸動力', num(pf.P, 1), 'kW'], c.cog && [c.cog.run ? '質量（空）' : '総質量', num(c.cog.m, 0), 'kg'], c.cog?.run && ['質量（運転時）', num(c.cog.run.m, 0), 'kg']].filter(Boolean).map(([t, v, u]) => h('div.kpi', null, h('span', null, t), h('b', null, v, h('small', null, u))))),
    h('label.chk.small', null, h('input', { type: 'checkbox', checked: !!bend, onchange: e => { bend = e.target.checked; marks(); paint(); } }), '運転中の配管の変形を誇張して表示'), bend?.k ? h('span.small.mut', null, `（最大 ${num(bend.m, 2)} mm を ${num(bend.k, 0)} 倍）`) : null),
  condBox(), G.map(([g, L]) => { const bad = L.filter(q => q.state !== 'ok').sort((a, b) => RK[b.state] - RK[a.state]), ok = L.filter(q => q.state === 'ok'); return h('div.card', null, h('h3', null, g, stag(sum(L))), bad.map(q => item(q, no[q.id])), ok.length ? h('details', { open: showOk }, h('summary', { onclick: () => { showOk = !showOk; } }, `適合 ${ok.length} 件の内訳`), ok.map(q => item(q))) : null); }),
  c.cog?.items?.length ? h('details.card', null, h('summary', null, '内容物と保温の質量'), table(['部品', '種類', '>質量 kg', '備考'], c.cog.items.slice(0, 16).map(q => [nm(q.iid), q.what, num(q.m, 1), q.note || '']))) : null,
  pf.drops?.length ? h('details.card', null, h('summary', null, '圧力損失の内訳'), table(['区間', '>段', '>損失 kPa'], pf.legs.map(q => [q.leg, q.stage, num(q.dp, 2)])), table(['部品', '区間', '>流速 m/s', '>損失 kPa'], [...pf.drops].sort((a, b) => b.dp - a.dp).slice(0, 14).map(q => [nm(q.iid) + (q.part ? `（口 ${q.part}）` : ''), q.leg, num(q.v, 1), num(q.dp, 2)]))) : null,
  h('p.small.mut', null, '「判定できない」は、計算に必要な情報が無い項目です。問題がないという意味ではありません。')];
}
function testTab() {
  const T = D.test, b = busy('layout_test'), K = tests ||= Object.keys(D.tests), info = T?.info;
  const start = () => { const a = {}; for (const [k, v] of Object.entries(assume)) if (v !== '') a[k] = v; return job(() => api(P('/layout/test'), { body: { tests: K, assume: a } }), load, '模擬運転'); };
  const ch = q => { const s = q.series, c = (t, y, L, refs) => L?.length && h('div.card', null, h('h3', null, t), line({ x: '時間 s', y, height: 230, series: L.map(l => ({ name: l.name, pts: s.t.map((x, i) => [x, l.y[i]]) })), refs })); return s && h('div', null, c('圧力', 'MPa(abs)', s.p), c('回転数', 'rpm', [{ name: '回転数', y: s.w }]), c('軸動力', 'kW', [{ name: '軸動力', y: s.P }]), c('温度', '℃', s.T), c('流量', 'kg/s', s.m), c('サージまでの余裕', '%', s.mg, [{ y: 0, name: 'サージ限界' }])); };
  const q = T?.tests.find(q => q.key === seeTest) || T?.tests.find(q => q.state === 'ng') || T?.tests[0];
  return [h('div.card', null, h('h3', null, '模擬運転'), h('p.small.mut', null, '今の案の容器と配管の容積、長さ、圧力損失、回転体の慣性を使って、時間の経過を計算します。'), h('div.row', { style: { margin: '7px 0' } }, Object.entries(D.tests).map(([k, n]) => h('label.chk', null, h('input', { type: 'checkbox', checked: K.includes(k), 'data-k': 'test.' + k, onchange: e => { tests = Object.keys(D.tests).filter(x => x === k ? e.target.checked : K.includes(x)); paint(); } }), n))),
    h('details', { open: Object.keys(assume).length > 0 }, h('summary', null, '試験の条件（仮定値）'), h('p.small.mut', null, '実機の値が分かる物は書き換えてください。空欄は初期値で計算します。'), h('div.dims', null, D.assume.filter(a => S.p.kind === 'turbo' || a.key !== 't_bov').map(a => h('label.dim.nw', null, h('span', null, a.name), h('input', { 'data-k': 'as.' + a.key, inputmode: 'decimal', placeholder: String(a.val), value: assume[a.key] ?? '', onchange: e => { const v = e.target.value.trim(); if (v !== '' && !Number.isFinite(+v)) { e.target.classList.add('err'); toast('数値を入力してください', 'ng'); return; } if (v === '') delete assume[a.key]; else assume[a.key] = +v; } }), h('span.u', null, a.unit))))),
    h('div.row', { style: { marginTop: '8px' } }, btn(b ? '計算しています…' : '選んだ試験を行う', start, { cls: 'pri', disabled: b || !K.length })), T?.stale && h('div.note.warn', null, '案か設計を変える前の結果です。計算し直してください。')),
  T && h('div.tabs', null, T.tests.map(t => h('button', { cls: t === q ? 'on' : '', 'data-t': t.key, onclick: () => { seeTest = t.key; paint(); } }, t.name, ' ', stag(t.state)))),
  q && [h('div.card', null, h('h3', null, q.name, stag(q.state)), q.items.map(x => h('div', { style: { borderTop: '1px solid var(--line2)', padding: '6px 2px' } }, h('div.row', null, stag(x.state), h('b', null, x.name)), h('div.small', null, x.why), x.fix && h('div.note', null, h('b', null, 'どうするか: '), x.fix)))), ch(q)],
  info && h('details.card', null, h('summary', null, '計算に使った値'), table(['区間', '>容積 L', '>運転圧力 MPa(abs)', '>安全弁の設定 MPa(abs)'], info.vol.map(v => [v.name, num(v.V * 1000, 1), num(v.p, 3), v.psv ? num(v.set, 3) : 'なし'])), h('p.small', null, `回転体の慣性 ${num(info.J, 2)} kg·m²　圧力損失 吸込 ${num(info.dp.suc, 2)} kPa、吐出 ${num(info.dp.out, 2)} kPa`), table(['試験の条件', '>値'], info.assume.map(a => [a.name, `${num(a.val)} ${a.unit}`])))];
}
function cmp(L, act) {
  const f = (v, d, k = 1) => v == null ? '—' : num(v * k, d);
  return L.map(q => { const b = q.brief; return h('div', { 'data-plan': q.name, style: { borderTop: '1px solid var(--line2)', padding: '8px 2px' } }, h('div.row', null, h('b', null, q.name), b ? cnt(b.count) : tag('', '未検証'), h('span.sp'), act(q)), h('div.small', null, q.sub),
    b && h('div.small', null, `配管 ${f(b.length, 2)} m　ノズルの力は目安の ${f(b.nozzle, 0, 100)}%　最低の固有振動数 ${f(b.freq, 1)} Hz　風量の減り ${f(-b.dm, 1, 100)}%`),
    b?.worst?.length ? h('div.small', { style: { color: 'var(--ng)' } }, '不適合: ' + b.worst.join('、')) : null,
    q.tests?.length ? h('details.small', null, h('summary', null, '模擬運転: ' + ['ng', 'warn', 'na', 'ok'].map(k => [k, q.tests.filter(t => t.state === k).length]).filter(x => x[1]).map(([k, n]) => `${STN[k]} ${n}`).join('、')), h('div.row', null, q.tests.map(t => h('span', null, t.name, ' ', stag(t.state))))) : null); });
}
const use = (lay, m) => plan(b => { b.mv = lay.mv; b.sp = lay.sp; b.fx = lay.fx || {}; b.cond = lay.cond || {}; }).then(ok => ok && toast(m, 'ok'));
function searchTab() {
  const b = busy('layout_search'), R = D.search; const can = D.movable.filter(m => !m.extra || m.main); sMove ||= can.filter(m => !m.extra).map(m => m.iid);
  return [h('div.card', null, h('h3', null, '良い配置を探す'), h('p.small.mut', null, '機器を少しずつ動かした案を数十個作り、同じ検証にかけて比べます。今の案が出発点です。1〜3 分かかります。'), h('div.row', { style: { margin: '7px 0' } }, '動かしてよい機器', can.map(m => h('label.chk', null, h('input', { type: 'checkbox', checked: sMove.includes(m.iid), onchange: e => { sMove = sMove.filter(i => i !== m.iid).concat(e.target.checked ? [m.iid] : []); paint(); } }), m.name + (m.iid === 'panel' ? '（重なった時だけ）' : '')))),
    h('div.row', null, '動かす範囲 ±', h('input', { 'data-k': 'layreach', inputmode: 'decimal', value: reach, style: { width: '70px', textAlign: 'right' }, onchange: e => { reach = +e.target.value || 300; } }), 'mm', h('label.chk', null, h('input', { type: 'checkbox', checked: turn, onchange: e => { turn = e.target.checked; } }), '回転も試す'), h('span.sp'), btn(b ? '探しています…' : '探す', () => job(() => api(P('/layout/search'), { body: { move: sMove, reach, turn } }), load, '配置案の探索'), { cls: 'pri', disabled: b || !sMove.length }))),
  R && h('div.card', null, h('h3', null, `見つかった案（${R.tried} 回調べた中の上位）`), R.stale && h('div.note.warn', null, '設計を変える前の結果です。探し直してください。'), cmp(R.items.map((q, i) => ({ ...q, name: q.now ? '探し始めの案' : `候補 ${i + 1}`, sub: q.what.join('、') || '動かしていません' })), q => btn('3D で見る', () => use(q.lay, 'この案を検討中の案にしました'), { cls: 'sm' })), h('p.small.mut', null, '重なりは概算で判定しています。採用する前に「検証」で確かめてください。上の案ほど、不適合と注意が少なく配管が短い案です。')),
  h('div.card', null, h('h3', null, '保存した案'), D.saved.length ? cmp(D.saved.map(q => ({ ...q, sub: q.at })), q => h('div.row', { style: { flexWrap: 'nowrap' } }, btn('開く', async () => { const s = await run(() => api(P('/layout/save/' + q.id))); if (s) use(s.lay, `「${q.name}」を開きました`); }, { cls: 'sm' }), btn('消す', async () => { if (await confirmD('案を消す', `「${q.name}」を消します。`, '消す')) { const r = await run(() => api(P('/layout/save/' + q.id), { method: 'DELETE' })); if (r) { D.saved = r.saved; paint(); } } }, { cls: 'sm dan' }))) : h('p.small.mut', null, '「案を保存」で残した案を、ここで並べて比べられます。検証と模擬運転をしてから保存すると、結果も一緒に残ります。'))];
}
const TAB = [['move', '動かす', moveTab], ['check', '検証', checkTab], ['test', '模擬運転', testTab], ['search', '探す・比べる', searchTab]];
export default {
  enter(ctx) {
    C = ctx; if (pid !== S.p.id) D = null; hint(); ctx.tools(btn('つかんで動かす', e => { grab = !grab; e.currentTarget.classList.toggle('on', grab); hint(); }, { cls: grab ? 'on' : '', title: '切ると、機器の上でドラッグしても視点が回ります' })); load();
    const d = ctx.V?.r.domElement; if (d) { d.addEventListener('pointerdown', down, true); const cu = e => { if (!e.buttons && grab && tab === 'move' && !drag) { const i = D && ctx.V.mode === 'unit' && ctx.V.cast(e)?.object.userData.iid; d.style.cursor = i && (isMv(i) || (i === S.sel && isLine(i))) ? 'grab' : ''; } }; d.addEventListener('pointermove', cu); off = () => { d.removeEventListener('pointerdown', down, true); d.removeEventListener('pointermove', cu); d.style.cursor = ''; }; }
  },
  leave() { off?.(); off = null; drag = null; clearTimeout(rt); if (S.sel && !S.p.parts.some(q => q.iid === S.sel)) S.sel = S.p.parts[0].iid; },
  changed(ctx, why) { if (why !== 'job') load(); },
  select(ctx) { V()?.overlay('drag', null); marks(); ctx.render(); },
  render(box, ctx) {
    C = ctx; if (!D || pid !== S.p.id) return fill(box, h('p.empty', null, h('span.spin'), ' 配置を読み込んでいます…'));
    fill(box, head(), h('div.tabs', null, TAB.map(([k, t]) => h('button', { cls: tab === k ? 'on' : '', 'data-tab': k, onclick: () => { tab = k; V()?.overlay('drag', null); hint(); marks(); paint(); } }, t))), TAB.find(t => t[0] === tab)[2]());
  },
};
