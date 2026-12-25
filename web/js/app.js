// 起動・開始画面・作業画面の枠
import { S, h, fill, api, run, on, emit, toast, btn, setP, dialog, confirmD, download, pick, P, reload, num, tag, part } from './ui.js';
import { View3D, MATG, matg } from './view3d.js';
import { A, catRank, startAdd, esc } from './assy.js';
import model from './model.js';
import perf from './perf.js';
import fem from './fem.js';
import layout from './layout.js';
import opt from './opt.js';
import draw from './draw.js';
import rev from './rev.js';
import report from './report.js';

const STEPS = [['rev', '取込・照合', rev], ['model', 'モデル', model], ['perf', '運転・風量', perf], ['fem', '強度', fem], ['layout', '配置検討', layout], ['opt', '最適化', opt], ['draw', '図面', draw], ['report', '版・報告書', report]];
const root = document.getElementById('root');
let V, el = {}, cur, dirty;

async function boot() {
  try { S.meta = await api('/meta'); } catch (e) { fill(root, h('div.home', null, h('div.in', null, h('h1', null, '起動できませんでした'), h('p', null, e.message), btn('再読み込み', () => location.reload())))); return; }
  window.addEventListener('hashchange', route);
  route();
}
function route() {
  const [pid, st, sel] = location.hash.slice(1).split('/');
  if (!pid) return home();
  if (S.p?.id === pid && el.main) { if (st && st !== S.step) go(st); return; }
  open(pid, st, sel);
}

// ---------------- 開始画面 ----------------
async function home() {
  cur?.leave?.(); V?.dispose(); S.p = null; el = {}; V = S.view = null; cur = null; document.title = '圧縮機ワークベンチ';
  const [L, sm] = await Promise.all([api('/projects'), api('/samples')]).catch(e => { toast(e.message, 'ng'); return [[], []]; });
  const mk = u => async () => {
    const nm = h('input', { value: `${u.name} ${new Date().toLocaleDateString('ja-JP')}`, required: true, maxLength: 80, style: { width: '100%' } });
    const r = await dialog('新しいプロジェクト', h('div.fld', null, 'プロジェクト名', nm), '作成', () => api('/projects', { body: { name: nm.value, unit: u.type } }));
    if (r?.id) location.hash = `${r.id}/model`;
  };
  fill(root, h('div.home', null, h('div.in', null,
    h('header', null, h('h1', null, '圧縮機ワークベンチ'), h('span.mut', null, '写真・図面・点群からの復元 → 性能と強度の計算 → 最適化 → 製作図')),
    L.length ? [h('h2', null, '続きから'), h('div.card', { style: { padding: 0, marginBottom: '22px' } }, h('table.t', null, h('tbody', null, L.slice(0, 30).map(p => h('tr', { style: { cursor: 'pointer' }, onclick: () => { location.hash = `${p.id}/model`; } },
      h('td', null, h('a', { href: `#${p.id}/model` }, p.name)), h('td.mut', null, p.unit_name), h('td', null, p.rev === '0' ? tag('', '作業中') : tag('ok', '版 ' + p.rev)), h('td.mut', null, '更新 ' + p.modified),
      h('td.r', null, btn('複製', async e => { e.stopPropagation(); if (await run(() => api(`/p/${p.id}/duplicate`, { method: 'POST' }), e.target)) home(); }, { cls: 'sm' }), ' ', btn('削除', async e => { e.stopPropagation(); if (await confirmD('プロジェクトの削除', `「${p.name}」を一覧から削除します。データは退避フォルダ（projects_trash）に残ります。`, '削除')) { await run(() => api(`/p/${p.id}`, { method: 'DELETE' })); home(); } }, { cls: 'sm dan' })))))))] : null,
    h('h2', null, '新しく始める'), h('div.grid3', null, S.meta.units.map(u => h('button.pick', { onclick: mk(u) }, h('b', null, u.name), h('span', null, `${u.desc}（${u.n} 部品）`)))),
    sm.length ? [h('h2', null, 'サンプルで試す'), h('p.mut.small', null, '写真・点群・旧図面は、3D モデルから作った合成データです。'), h('div.grid3', null, sm.map(s => h('button.pick', { onclick: async e => { const r = await run(() => api('/projects', { body: { sample: s.key } }), e.currentTarget); if (r) location.hash = `${r.id}/${s.key === 'screw' ? 'perf' : 'rev'}`; } }, h('b', null, s.name), h('span', null, s.desc))))] : null,
    h('div.row', null, btn('プロジェクトファイルを開く…', async () => { const [f] = await pick('.zip'); if (!f) return; const d = new FormData(); d.append('file', f); const r = await run(() => api('/projects/import', { form: d })); if (r) location.hash = `${r.id}/model`; }), h('a', { href: '/api/marker.pdf', target: '_blank' }, '撮影用スケール台紙（A4・PDF）を印刷'), h('span.sp'), h('span.mut.small', null, '版 ' + S.meta.version)))));
}

// ---------------- 作業画面 ----------------
async function open(pid, st, sel) {
  fill(root, h('p.boot', null, h('span.spin'), ' プロジェクトを開いています…'));
  const p = await run(() => api('/p/' + pid)); if (!p) { location.hash = ''; return home(); }
  V?.dispose(); V = null; S.p = p; S.hidden = new Set(); S.sel = null; A.add = A.move = null; A.paths.clear(); fq = ''; paint3 = 'real'; document.title = p.name;
  S.step = STEPS.some(s => s[0] === st) ? st : 'model';
  el.steps = h('nav.steps', { 'aria-label': '作業の段階' }, STEPS.map(([k, n], i) => h('button', { 'data-s': k, onclick: () => go(k) }, h('i', null, i + 1), n)));
  el.top = h('div.top'); el.tree = h('div.tree'); el.tl = null; el.view = h('div.view'); el.panel = h('div.panel'); el.full = h('div.full', { hidden: true }); el.stat = h('div.stat');
  el.grip = h('div.grip', { title: 'ドラッグで幅を変更' });
  el.main = h('div.main', null, el.tree, el.view, el.full, el.panel, el.grip);
  fill(root, h('div.app', null, el.top, el.steps, el.main, el.stat));
  const w = +localStorage.getItem('pw'); if (w > 300) el.main.style.setProperty('--pw', Math.min(w, innerWidth * .6) + 'px');
  el.grip.onpointerdown = e => { el.grip.setPointerCapture(e.pointerId); el.grip.onpointermove = q => { const x = Math.min(Math.max(innerWidth - q.clientX, 320), innerWidth * .65); el.main.style.setProperty('--pw', x + 'px'); localStorage.setItem('pw', x); }; };
  el.grip.onpointerup = () => { el.grip.onpointermove = null; };
  el.vload = h('div.vl', { hidden: true }); el.vt = h('div.vt'); el.vb = h('div.vb'); el.lg = h('div'); el.tip = h('div.tipb', { hidden: true }); el.photo = h('div', { hidden: true, style: { position: 'absolute', inset: 0, zIndex: 4 } });
  try { V = new View3D(el.view); } catch { V = null; el.view.append(h('p.empty', null, '3D を表示できません。ブラウザの設定で WebGL（ハードウェア アクセラレーション）を有効にしてください。')); }
  el.view.append(el.vload, el.vt, el.vb, el.lg, el.tip, el.photo);
  if (V) { V.idle = () => { el.vload.hidden = true; }; V.onhover = (i, x, y) => { const q = i && part(i); el.tip.hidden = !q; if (!q) return; el.tip.textContent = q.name; el.tip.style.left = Math.min(x + 14, el.view.clientWidth - el.tip.offsetWidth - 8) + 'px'; el.tip.style.top = y + 16 + 'px'; }; }
  S.view = V; if (location.search.includes('dev')) window.__V = V;
  select(sel && part(sel) ? sel : first(p), true);
  go(S.step);
  autoPerf();                                                            // 作ったばかりの案件は、開いただけでは性能が未計算
}
const first = p => (p.parts.find(q => q.iid === 'comp') || p.parts.find(q => q.iid === { recip: 'cyl1', turbo: 'imp1', screw: 'casing' }[p.kind]) || p.parts[0]).iid;
const ctx = { vis, colors, get V() { return V; }, get el() { return el; }, unit: showUnit, tools, select, go, render: () => paint(), legend: (...a) => fill(el.lg, ...a), hint: t => fill(el.vb, t || '') };

export function go(k) {
  const q = STEPS.find(s => s[0] === k) || STEPS[1];
  cur?.leave?.(); S.step = q[0]; cur = q[2]; history.replaceState(null, '', `#${S.p.id}/${q[0]}/${S.sel || ''}`);
  [...el.steps.children].forEach(b => { b.classList.toggle('on', b.dataset.s === q[0]); b.dataset.s === q[0] ? b.setAttribute('aria-current', 'step') : b.removeAttribute('aria-current'); });
  const f = !!cur.full; el.view.hidden = el.panel.hidden = el.grip.hidden = f; el.full.hidden = !f; el.main.classList.toggle('nov', f); el.photo.hidden = true;
  fill(el.lg); fill(el.vb); if (V) { V.onpoint = V.onfaces = V.onprobe = null; V.pickFaces = false; V.groups = null; V.colorBy = null; V.bare(); V.still(); } el.tip.hidden = true;
  tools(); top(); tree(); stat(); paint(); cur.enter?.(ctx);
  if (!f) V?.size();
}
function paint() {
  if (!cur) return; const box = cur.full ? el.full : el.panel, y = box.scrollTop, a = document.activeElement?.dataset?.k;
  cur.render(box, ctx); box.scrollTop = y;
  if (a) box.querySelector(`[data-k="${CSS.escape(a)}"]`)?.focus({ preventScroll: true });
}
async function showUnit() {
  if (!V) return;
  await V.unit(S.p, (n, t) => { el.vload.hidden = n < 0 || n >= t; fill(el.vload, h('div.card', null, h('span.spin'), ` 形状を作っています ${n} / ${t}`)); if (n < 0 && t) toast(`${t} 個の部品の形状を作れませんでした`, 'ng'); });
}
function select(i, quiet) { if (i !== S.sel) { A.move = null; reveal(i); } S.sel = i; if (S.p && i) history.replaceState(null, '', `#${S.p.id}/${S.step}/${i}`); if (quiet) return; tree(); V?.style(); cur?.select ? cur.select(ctx) : paint(); }

function tools(extra) {
  if (!V) return;
  const cl = h('input', { type: 'range', min: 0, max: 1, step: .01, value: V.cf ?? .5, 'aria-label': '断面の位置', style: { width: '120px', display: V.clip ? '' : 'none' }, oninput: e => { V.cf = +e.target.value; V.setClip(V.clip, V.cf); } });
  const tg = (t, k, f, tip) => { const b = btn(t, () => { f(); b.classList.toggle('on', !!k()); }, { title: tip }); b.classList.toggle('on', !!k()); return b; };
  fill(el.vt, h('div.grp', null, [['立体', 'iso'], ['正面', 'front'], ['平面', 'top'], ['右側面', 'right']].map(([t, d]) => btn(t, () => V.fit(d)))), btn('全体表示', () => V.fit()),
    h('div.grp', null, [['断面なし', null], ['X', 'x'], ['Y', 'y'], ['Z', 'z']].map(([t, a]) => { const b = btn(t, () => { V.setClip(a, V.cf ?? .5); [...b.parentNode.children].forEach(q => q.classList.remove('on')); b.classList.add('on'); cl.style.display = a ? '' : 'none'; }, { title: a ? `${a.toUpperCase()} 軸に垂直な面で切る` : '断面表示をやめる' }); if (V.clip === a) b.classList.add('on'); return b; })), cl,
    tg('輪郭線', () => V.edges, () => { V.edges = !V.edges; V.style(); }, '部品の角の線を表示'), !['fem', 'rev'].includes(S.step) && tg('外側を透かす', () => V.xray, () => { V.xray = !V.xray; V.style(); }, 'ケーシング・胴・容器を透かして、中のロータや管束を表示'),
    S.step === 'model' && h('select', { title: '3D の色分け', 'aria-label': '3D の色分け', onchange: e => { paint3 = e.target.value; colors(); } }, Object.entries(PAINT).map(([k, q]) => h('option', { value: k, selected: k === paint3 }, q[0]))), btn('画像保存', async () => { const { save } = await import('./ui.js'); save(await V.png(), `${S.p.name}_3D.png`); }), extra);
}
// 3D の色分け。[名称, 部品 → 分類番号, 分類の一覧 [名称, 色]]
let paint3 = 'real';
const CATC = [['機種の本体', '#3b6ea5'], ['静機器', '#4f9a86'], ['配管', '#d08a3a'], ['計装', '#8b5fb8'], ['補機', '#8792a0'], ['その他', '#b8566c']];
const PAINT = {
  real: ['色: 実物に近い色'],
  cat: ['色: 区分', q => catRank(q.category) + 1, CATC],
  mat: ['色: 材質', q => MATG.indexOf(matg(q.material)), MATG],
  src: ['色: 寸法の根拠', q => { if (q.aux || q.acc) return 3; let a = 0, n = 0; for (const x of S.meta.parts[q.type].params) { if ((S.p.linked[q.iid] || []).includes(x.key)) continue; n++; if (((S.p.meta[q.iid] || {})[x.key]?.src || 'assumed') === 'assumed') a++; } return !a ? 0 : a < n ? 1 : 2; }, [['実測・図面などで確定', '#2e9e5b'], ['一部が仮定', '#e3a92f'], ['すべて仮定', '#cf5a44'], ['補機・付属品（対象外）', '#b3bcc6']]],
};
function colors() {
  if (!V) return; const q = S.step === 'model' && PAINT[paint3]; V.colorBy = q?.[1] ? i => { const p = part(i); return p && q[2][q[1](p)]?.[1]; } : null; V.style(); if (S.step !== 'model') return;
  if (!q?.[1]) { fill(el.lg); return; } const n = {}; for (const p of S.p.parts) { const k = q[1](p); n[k] = (n[k] || 0) + 1; }
  fill(el.lg, h('div.legend.lgc', null, q[2].map((c, i) => n[i] ? h('div', null, h('i', { style: { background: c[1] } }), c[0], h('span.mut', null, ` ${n[i]}`)) : null)));
}
function top() {
  const p = S.p, i = p.hist;
  const ud = d => async e => { const r = await run(() => api(P(`/${d}do`), { method: 'POST' }), e?.currentTarget); if (r) { toast(r.message); setP(r, 'edit'); } };
  el.undo = ud('un'); el.redo = ud('re');
  fill(el.top, btn('≡ 一覧', () => { location.hash = ''; }), h('button.nm', { title: 'クリックで名前・図番などを変更', onclick: info }, p.name), h('span.rv', null, `${p.unit_name}　${p.rev === '0' ? '作業中' : '版 ' + p.rev}`), h('span.sp'),
    btn('↶ 元に戻す', el.undo, { disabled: !i.undo, title: i.undo ? `元に戻す: ${i.undo}（Ctrl+Z）` : '' }), btn('↷ やり直す', el.redo, { disabled: !i.redo, title: i.redo ? `やり直す: ${i.redo}（Ctrl+Y）` : '' }), btn('ファイルに保存', () => download(P('/export')), { title: '写真・図面・計算結果を含めて 1 つのファイルに保存' }));
}
async function info() {
  const p = S.p, f = { name: h('input', { value: p.name, required: true }) }; for (const k of ['no', 'customer', 'drawn', 'checked', 'approved']) f[k] = h('input', { value: p.info[k] || '' });
  const r = await dialog('プロジェクト情報', h('div', { style: { display: 'grid', gap: '8px', minWidth: '420px' } }, [['name', 'プロジェクト名'], ['no', '図番（先頭部分）'], ['customer', '客先'], ['drawn', '作成者'], ['checked', '確認者'], ['approved', '承認者']].map(([k, t]) => h('label.fld', null, t, f[k])), h('p.small.mut', null, '図面の表題欄と報告書に入ります。承認者が空の図面には「参考図」と表示します。')), '保存', () => api(P('/info'), { body: { name: f.name.value, info: Object.fromEntries(['no', 'customer', 'drawn', 'checked', 'approved'].map(k => [k, f[k].value])) } }));
  if (r?.id) setP(r, 'info');
}
// 部品一覧。開閉の状態は「区分」または「区分/種類」ごとに覚える
const OP = new Map(); let fq = '';
const gkeys = q => [q.category, `${q.category}/${q.type}`];
function reveal(i) { const q = S.p && part(i); if (q) for (const k of gkeys(q)) OP.set(k, true); if (el.tl) requestAnimationFrame(() => el.tl.querySelector('.pt.on')?.scrollIntoView({ block: 'nearest' })); }
function vis(L, on) { L.forEach(q => on ? S.hidden.delete(q.iid) : S.hidden.add(q.iid)); tree(); V?.style(); }
function tree() {
  const p = S.p; if (!el.tl) {
    const f = h('input', { type: 'search', placeholder: '部品名で絞り込む', 'aria-label': '部品名で絞り込む', value: fq, oninput: e => { fq = e.target.value; tree(); }, onkeydown: e => { if (e.key === 'Escape' && fq) { e.stopPropagation(); fq = f.value = ''; tree(); } if (e.key === 'ArrowDown') { e.preventDefault(); el.tl.querySelector('[tabindex="0"]')?.focus(); } } });
    el.th = h('div.thd', null, f, btn('＋ 部品を追加', () => { if (S.step !== 'model') go('model'); startAdd(ctx); }, { cls: 'sm', title: '弁・計器・配管・ケーブルなどを足します' })); el.tl = h('div.tl', { onkeydown: e => { if (!['ArrowDown', 'ArrowUp'].includes(e.key)) return; const R = [...el.tl.querySelectorAll('[tabindex="0"],.gh')], n = R[R.indexOf(e.target) + (e.key === 'ArrowDown' ? 1 : -1)]; if (n) { e.preventDefault(); n.focus(); } } }); fill(el.tree, el.th, el.tl);
  }
  const w = fq.trim().toLowerCase(), G = {}, y = el.tl.scrollTop; for (const q of p.parts) if (!w || `${q.name} ${q.category} ${S.meta.parts[q.type].name}`.toLowerCase().includes(w)) (G[q.category] ||= []).push(q);
  const bad = i => Object.entries(p.results).filter(([k]) => k.startsWith('fem:' + i + ':')).map(([, r]) => r.stale ? 'warn' : r.state);
  const row = (q, nm) => {
    const b = bad(q.iid), s = b.includes('ng') ? 'ng' : b.includes('warn') ? 'warn' : b.length ? 'ok' : null, n = p.photos.filter(f => f.iid === q.iid).length, off = S.hidden.has(q.iid);
    return h('div.pt', { cls: (S.sel === q.iid ? 'on ' : '') + (off ? 'off' : ''), role: 'button', tabindex: 0, 'data-i': q.iid, onclick: () => select(q.iid), onkeydown: e => { if (e.key === 'Enter' && e.target === e.currentTarget) select(q.iid); } }, h('span.c', { style: { background: q.color } }), h('span.n', { title: q.name }, nm || q.name), q.extra && h('span.ex', { title: '追加した部品' }, '追加'), n ? h('span.small.mut', { title: `写真 ${n} 枚` }, '📷' + n) : null, s && h('span', { title: '応力解析: ' + { ok: '適合', warn: '注意または設計変更後の再解析が必要', ng: '不適合' }[s], style: { color: `var(--${s})` } }, { ok: '✓', warn: '!', ng: '✕' }[s]), h('button.eye', { title: '表示／非表示', 'aria-label': `${q.name} の表示切替`, onclick: e => { e.stopPropagation(); vis([q], off); } }, off ? '○' : '●'));
  };
  const grp = (k, t, L, body, sub, def) => {
    const o = !!w || (OP.has(k) ? OP.get(k) : def), n = L.filter(q => S.hidden.has(q.iid)).length;
    return h('div.g' + (sub ? '.sub' : ''), null, h('div.ghd', null, h('button.gh', { 'aria-expanded': o, onclick: () => { OP.set(k, !o); tree(); } }, h('i', null, o ? '▾' : '▸'), h('span.n', null, t), h('span.mut', null, L.length)), h('button.eye', { title: `${t} をまとめて表示／非表示`, 'aria-label': `${t} の表示切替`, onclick: () => vis(L, n === L.length) }, n === L.length ? '○' : n ? '◐' : '●')), o ? body() : null);
  };
  const cats = Object.entries(G).sort((a, b) => catRank(a[0]) - catRank(b[0]));
  fill(el.tl, cats.map(([g, L]) => grp(g, g, L, () => {
    const T = {}; for (const q of L) (T[q.type] ||= []).push(q);
    return Object.entries(T).map(([t, M]) => { if (w || M.length < 4 || Object.keys(T).length < 2) return M.map(q => row(q)); const m = M.map(q => q.name.match(/^(.+?)（(.+)）$/)), same = m.every(q => q && q[1] === m[0][1]); return grp(`${g}/${t}`, S.meta.parts[t].name, M, () => M.map((q, i) => row(q, same && m[i][2])), true, false); });
  }, false, !L.every(q => q.acc))), !cats.length && h('p.empty', null, `「${fq}」に合う部品はありません`),
    p.removed.length && !w ? h('div.g.rm', null, h('div.ghd', null, h('span.n', null, `外した部品（${p.removed.length}）`)), p.removed.map(q => h('div.pt', null, h('span.n', { title: q.name }, q.name), btn('戻す', async e => { const r = await run(() => api(P('/parts'), { body: { op: 'restore', iid: q.iid } }), e.currentTarget); if (r) { reveal2(r, q.iid); toast(`「${q.name}」を戻しました`, 'ok'); } }, { cls: 'sm', 'aria-label': `${q.name} を戻す` })))) : null,
    S.hidden.size ? btn(`隠した ${S.hidden.size} 個を表示`, () => { S.hidden.clear(); tree(); V?.style(); }, { cls: 'sm', style: 'margin:8px 6px' }) : null); el.tl.scrollTop = y;
}
function reveal2(p, i) { S.sel = i; S.p = p; reveal(i); setP(p, 'edit'); }
function stat() {
  const J = [...S.jobs.values()], r = S.p.results.perf;
  fill(el.stat, J.length ? J.map(j => h('div.job', null, h('span.spin'), h('b', null, j.label), h('div.pb', null, h('i', { style: { width: (j.frac * 100).toFixed(0) + '%' } })), h('span.mut', null, `${j.msg}　${Math.round(j.sec || 0)} 秒`), btn('中止', () => run(() => api('/jobs/' + j.id, { method: 'DELETE' })), { cls: 'sm' }))) : h('span.mut', null, '待機中'), h('span.sp'),
    r && h('span', null, `風量 ${num(r.q_at_pd ?? r.q)} m³/min（余裕 ${(r.margin * 100).toFixed(1)}%）　軸動力 ${num(r.P, 1)} kW`), r?.stale && tag('warn', '再計算待ち'));
}
// 設計が変わったら性能を計算し直す（少し待ってまとめる）
let lastSel, pt; function autoPerf() { clearTimeout(pt); const id = S.p.id; pt = setTimeout(async () => { if (S.p?.id !== id || !(S.p.results.perf?.stale ?? true)) return; try { const r = await api(P('/perf'), { method: 'POST' }); if (S.p?.id === id) { S.p.results.perf = { ...r, stale: false }; S.perfErr = null; stat(); emit('perf'); } } catch (e) { if (S.p?.id === id) { S.perfErr = e.message; emit('perf'); } } }, 350); }
on('p', why => { if (!el.main) return; if (!part(S.sel)) { S.sel = first(S.p); A.move = null; } for (const i of [...S.hidden]) if (!part(i)) S.hidden.delete(i); if (!S.p.parts.some(q => q.iid === lastSel)) lastSel = null; if (S.sel !== lastSel) reveal(lastSel = S.sel); if (V) V.colorBy && colors(); if (why === 'job' && el.panel.contains(document.activeElement) && ['INPUT', 'SELECT'].includes(document.activeElement.tagName) && cur !== rev) { top(); tree(); stat(); } else { top(); tree(); stat(); paint(); } cur?.changed?.(ctx, why); autoPerf(); });
on('perf', () => { if (cur === perf) paint(); });
on('jobs', () => { if (S.p && el.stat) stat(); });
on('jobend', () => { if (S.p && el.main) paint(); });
on('pick', i => { if (i) select(i); });
addEventListener('keydown', e => {
  if (!S.p || document.querySelector('dialog[open]')) return; if (e.key === 'Escape' && S.step === 'model' && esc(ctx)) { e.preventDefault(); return; } const t = e.target.tagName, tx = t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT';
  if ((e.ctrlKey || e.metaKey) && !tx && e.key.toLowerCase() === 'z' && !e.shiftKey) { e.preventDefault(); if (S.p.hist.undo) el.undo(); }
  else if ((e.ctrlKey || e.metaKey) && !tx && (e.key.toLowerCase() === 'y' || (e.shiftKey && e.key.toLowerCase() === 'z'))) { e.preventDefault(); if (S.p.hist.redo) el.redo(); }
  else if (!tx && !e.ctrlKey && !e.altKey && !e.metaKey) {
    if (e.key >= '1' && e.key <= '8') go(STEPS[+e.key - 1][0]);
    else if (e.key === 'f' && V && !cur.full) V.fit(null, S.sel); else if (e.key === 'h' && V && !cur.full) vis([part(S.sel)], S.hidden.has(S.sel));
  }
});
addEventListener('beforeunload', e => { if (S.jobs.size) e.preventDefault(); });
boot();
