// モデル: 寸法の編集（出所・連動・規格）、材質、干渉、CAD 出力
import { A, addPanel, assyCard, pathRow, sync } from './assy.js';
import { S, unitOf, h, fill, btn, edit, part, spec, srcOf, src, num, run, api, P, job, download, tag, table, toast } from './ui.js';
let solo = false, mass = null, mkey = '';

export function dimRow(iid, q, o = {}) {
  const v = S.p.V[iid][q.key], m = srcOf(iid, q.key), lk = m.src === 'linked', un = (S.p.unlocked[iid] || []).includes(q.key), id = `${iid}.${q.key}`;
  const set = async e => { const x = e.target; if (String(x.value) === String(v)) return; x.classList.remove('err'); const n = x.value; if (n === '' || (q.kind !== 'choice' && !Number.isFinite(+n))) { x.classList.add('err'); toast(`${q.label}: 数値を入力してください`, 'ng'); return; } if (!await edit({ values: { [iid]: { [q.key]: n } }, src: 'manual' })) { const y = document.querySelector(`[data-k="${CSS.escape(id)}"]`); if (y) { y.value = v; y.classList.add('err'); setTimeout(() => y.classList.remove('err'), 2500); } } };
  const inp = q.kind === 'choice' ? h('select', { 'data-k': id, disabled: lk, onchange: set, 'aria-label': q.label }, q.choices.map(c => h('option', { selected: String(c) === String(v), value: String(c) }, String(c))))
    : h('input', { 'data-k': id, inputmode: 'decimal', value: String(+(+v).toFixed(Math.abs(v) < 1 ? 4 : 3)), disabled: lk, 'aria-label': q.label, onchange: set, onkeydown: e => { if (e.key === 'Enter') e.target.blur(); if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && !lk) { e.preventDefault(); const s = (e.shiftKey ? 10 : 1) * (q.kind === 'int' ? 1 : Math.abs(v) < 20 ? .5 : 1) * (e.key === 'ArrowUp' ? 1 : -1); e.target.value = +((+e.target.value || 0) + s).toFixed(3); } }, onfocus: e => e.target.select() });
  const rng = q.kind === 'choice' ? '' : `範囲 ${num(q.lo)}〜${num(q.hi)} ${q.unit}`;
  return h('div.dim', null, h('span.lb.tip', { title: [q.label, q.tip, rng].filter(Boolean).join('\n') }, q.label), inp, h('span.u', null, unitOf(q)),
    src(m.src, [m.sigma ? `±${num(2 * m.sigma)} ${q.unit}（95%）` : '', m.detail].filter(Boolean).join('\n')),
    lk && S.p.fixed?.[iid]?.[q.key] ? h('span.mut', { style: { whiteSpace: 'nowrap', fontSize: '10px' }, title: S.p.fixed[iid][q.key], 'aria-label': S.p.fixed[iid][q.key] }, '固定') : lk ? h('button.ib', { title: '他の部品と連動しています。クリックで連動を外して編集', 'aria-label': `${q.label} の連動を外す`, onclick: () => edit({ unlock: { [iid]: [q.key] } }) }, '🔗') : un ? h('button.ib', { title: '連動に戻す', 'aria-label': `${q.label} を連動に戻す`, onclick: () => edit({ lock: { [iid]: [q.key] } }) }, '🔓') : m.src !== 'assumed' && !o.noReset ? h('button.ib', { title: '初期値に戻す', 'aria-label': `${q.label} を初期値に戻す`, onclick: () => edit({ reset: { [iid]: [q.key] } }) }, '↺') : h('span'));
}
async function masses(ctx) { const k = S.p.parts.map(q => q.key + q.material).join(); if (k === mkey) return; mkey = k; try { mass = await api(P('/mass')); } catch { mkey = ''; return; } if (S.step === 'model') ctx.render(); }
async function show(ctx) { if (!ctx.V) return; if (A.add || A.move || A.paths.has(S.sel)) solo = false; ctx.colors(); if (solo) { const q = part(S.sel); await run(() => ctx.V.part(q, S.p.V[q.iid])); } else await ctx.unit(); }

export default {
  enter(ctx) { show(ctx).then(() => sync(ctx)); masses(ctx); },
  leave() { A.move = null; },
  changed(ctx) { show(ctx); masses(ctx); },
  select(ctx) { if (solo) show(ctx); ctx.render(); },
  render(box, ctx) {
    if (solo && (A.add || A.move || A.paths.has(S.sel))) show(ctx);                                   // 位置を決める時は全体を表示する
    sync(ctx); if (A.add) return addPanel(box, ctx);
    const iid = S.sel, q = part(iid), sp = spec(iid), G = {}, ph = sp.params.find(x => x.kind === 'path'); for (const x of sp.params) if (x !== ph) (G[x.group] ||= []).push(x);
    const cnt = {}; for (const x of sp.params) { const s = srcOf(iid, x.key).src; cnt[s] = (cnt[s] || 0) + 1; }
    const it = S.p.results.itf, tot = mass && Object.values(mass).reduce((a, b) => a + b, 0), hid = S.hidden.has(iid);
    fill(box,
      h('div.card', null, h('h3', null, h('span.sw', { style: { background: q.color } }), q.name, q.std ? tag('', '標準付属品') : q.extra ? tag('manual', '追加した部品') : null),
        h('div.row', { style: { marginBottom: '9px' } }, btn(solo ? 'ユニット全体を表示' : 'この部品だけ表示', () => { solo = !solo; show(ctx); ctx.render(); }, { cls: 'sm' + (solo ? ' on' : '') }), !solo && btn('ここへ寄る', () => ctx.V?.fit(null, iid), { cls: 'sm', title: '3D をこの部品に寄せます（F キー）' }), !solo && btn(hid ? '表示する' : '隠す', () => { ctx.vis([q], hid); ctx.render(); }, { cls: 'sm', title: '3D での表示を切り替えます（H キー）' }), h('span.sp'), mass?.[iid] != null && h('span.mut', null, `質量 ${num(mass[iid], 1)} kg`)),
        h('div.row', { style: { marginBottom: '8px' } }, q.aux ? h('span.mut.small', null, '補機は配置確認用の簡略形状です') : h('label.row', { style: { flex: 1, flexWrap: 'nowrap' } }, '材質', h('select', { 'data-k': 'mat', style: { flex: 1 }, onchange: e => edit({ materials: { [iid]: e.target.value } }) }, Object.entries(S.meta.materials).map(([k, m]) => h('option', { value: k, selected: k === q.material }, `${k}（${m.use}）`))))),
        cnt.assumed && !q.aux && !q.acc ? h('div.note', null, `${cnt.assumed} 個の寸法が「仮定」です。実測するか、`, h('button.btn.link', { onclick: () => ctx.go('rev') }, '写真・図面・点群から決める'), 'と確度が上がります。') : null,
        Object.entries(G).map(([g, L]) => [Object.keys(G).length > 1 && h('h4', null, g), h('div.dims', null, L.map(x => dimRow(iid, x)))]),
        ph && [h('h4', null, '経路 ', src(srcOf(iid, ph.key).src, srcOf(iid, ph.key).detail)), pathRow(ctx, iid, ph, srcOf(iid, ph.key))],
        h('p.small.mut', { style: { marginTop: '8px' } }, '項目名にカーソルを合わせると説明と範囲が出ます。↑↓ キーで増減、Enter で確定。'), assyCard(ctx, q)),
      h('div.card', null, h('h3', null, 'ユニット全体'), h('div.row', null, h('span', null, tot ? `総質量 約 ${num(tot, 0)} kg（${S.p.parts.length} 部品）` : '質量を計算しています…'), h('span.sp'), btn('干渉を調べる', () => job(() => api(P('/interference'), { method: 'POST' })), { cls: 'sm', title: '部品どうしが重なっていないか、全部品の組を調べます' })),
        it && h('div', { style: { marginTop: '8px' } }, it.stale && h('div.note.warn', null, '設計変更前の結果です。調べ直してください。'), it.items.length ? table(['部品', '相手', '>重なり cm³'], it.items.map(x => [x.an, x.bn, num(x.vol, 1)])) : h('div.note.ok', null, `✓ 干渉はありません（${it.pairs} 組を確認、1 cm³ 未満は除外）`))),
      h('div.card', null, h('h3', null, 'CAD データ'), h('div.row', null, btn('この部品 STEP', e => download(P(`/cad/${iid}.step`))), btn('この部品 STL', () => download(P(`/cad/${iid}.stl`))), btn('全体 STEP', () => job(() => api(P('/pack'), { body: { kind: 'step' } }), r => download(P(`/file/${r.file}?dl=${encodeURIComponent(r.name)}`), r.name))))));
  },
};
