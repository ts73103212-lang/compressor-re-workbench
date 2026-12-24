// モデル: 寸法の編集（出所・連動・規格）、材質、干渉、CAD 出力
import { S, h, fill, btn, edit, part, spec, srcOf, src, num, run, api, P, job, download, tag, table, toast } from './ui.js';
let solo = false, mass = null, mkey = '';

export function dimRow(iid, q, o = {}) {
  const v = S.p.V[iid][q.key], m = srcOf(iid, q.key), lk = m.src === 'linked', un = (S.p.unlocked[iid] || []).includes(q.key), id = `${iid}.${q.key}`;
  const set = async e => { const x = e.target; if (String(x.value) === String(v)) return; x.classList.remove('err'); const n = x.value; if (n === '' || (q.kind !== 'choice' && !Number.isFinite(+n))) { x.classList.add('err'); toast(`${q.label}: 数値を入力してください`, 'ng'); return; } if (!await edit({ values: { [iid]: { [q.key]: n } }, src: 'manual' })) { const y = document.querySelector(`[data-k="${CSS.escape(id)}"]`); if (y) { y.value = v; y.classList.add('err'); setTimeout(() => y.classList.remove('err'), 2500); } } };
  const inp = q.kind === 'choice' ? h('select', { 'data-k': id, disabled: lk, onchange: set, 'aria-label': q.label }, q.choices.map(c => h('option', { selected: String(c) === String(v), value: String(c) }, String(c))))
    : h('input', { 'data-k': id, inputmode: 'decimal', value: String(+(+v).toFixed(3)), disabled: lk, 'aria-label': q.label, onchange: set, onkeydown: e => { if (e.key === 'Enter') e.target.blur(); if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && !lk) { e.preventDefault(); const s = (e.shiftKey ? 10 : 1) * (q.kind === 'int' ? 1 : Math.abs(v) < 20 ? .5 : 1) * (e.key === 'ArrowUp' ? 1 : -1); e.target.value = +((+e.target.value || 0) + s).toFixed(3); } }, onfocus: e => e.target.select() });
  const rng = q.kind === 'choice' ? '' : `範囲 ${num(q.lo)}〜${num(q.hi)} ${q.unit}`;
  return h('div.dim', null, h('span.lb.tip', { title: [q.label, q.tip, rng].filter(Boolean).join('\n') }, q.label), inp, h('span.u', null, q.unit === '-' ? '' : q.unit),
    src(m.src, [m.sigma ? `±${num(2 * m.sigma)} ${q.unit}（95%）` : '', m.detail].filter(Boolean).join('\n')),
    lk ? h('button.ib', { title: '他の部品と連動しています。クリックで連動を外して編集', 'aria-label': `${q.label} の連動を外す`, onclick: () => edit({ unlock: { [iid]: [q.key] } }) }, '🔗') : un ? h('button.ib', { title: '連動に戻す', 'aria-label': `${q.label} を連動に戻す`, onclick: () => edit({ lock: { [iid]: [q.key] } }) }, '🔓') : m.src !== 'assumed' && !o.noReset ? h('button.ib', { title: '初期値に戻す', 'aria-label': `${q.label} を初期値に戻す`, onclick: () => edit({ reset: { [iid]: [q.key] } }) }, '↺') : h('span'));
}
async function masses(ctx) { const k = S.p.parts.map(q => q.key + q.material).join(); if (k === mkey) return; mkey = k; try { mass = await api(P('/mass')); } catch { mkey = ''; return; } if (S.step === 'model') ctx.render(); }
async function show(ctx) { if (!ctx.V) return; if (solo) { const q = part(S.sel); await run(() => ctx.V.part(q, S.p.V[q.iid])); } else await ctx.unit(); }

export default {
  enter(ctx) { show(ctx); masses(ctx); },
  changed(ctx) { show(ctx); masses(ctx); },
  select(ctx) { if (solo) show(ctx); ctx.render(); },
  render(box, ctx) {
    const iid = S.sel, q = part(iid), sp = spec(iid), G = {}; for (const x of sp.params) (G[x.group] ||= []).push(x);
    const cnt = {}; for (const x of sp.params) { const s = srcOf(iid, x.key).src; cnt[s] = (cnt[s] || 0) + 1; }
    const it = S.p.results.itf, tot = mass && Object.values(mass).reduce((a, b) => a + b, 0);
    fill(box,
      h('div.card', null, h('h3', null, q.name, h('span.sp'), btn(solo ? 'ユニット全体を表示' : 'この部品だけ表示', () => { solo = !solo; show(ctx); ctx.render(); }, { cls: 'sm' + (solo ? ' on' : '') })),
        h('div.row', { style: { marginBottom: '8px' } }, q.aux ? h('span.mut.small', null, '補機は配置確認用の簡略形状です') : h('label.row', null, '材質', h('select', { 'data-k': 'mat', onchange: e => edit({ materials: { [iid]: e.target.value } }) }, Object.entries(S.meta.materials).map(([k, m]) => h('option', { value: k, selected: k === q.material }, `${k}（${m.use}）`)))), h('span.sp'), mass && h('span.mut', null, `質量 ${num(mass[iid], 1)} kg`)),
        cnt.assumed && !q.aux ? h('div.note', null, `${cnt.assumed} 個の寸法が「仮定」です。実測するか、`, h('button.btn.link', { onclick: () => ctx.go('rev') }, '写真・図面・点群から決める'), 'と確度が上がります。') : null,
        Object.entries(G).map(([g, L]) => [Object.keys(G).length > 1 && h('h4', { style: { margin: '9px 0 4px', fontSize: '12.5px', color: 'var(--ink2)' } }, g), h('div.dims', null, L.map(x => dimRow(iid, x)))]),
        h('p.small.mut', { style: { marginTop: '8px' } }, '項目名にカーソルを合わせると説明と範囲が出ます。↑↓ キーで増減、Enter で確定。')),
      h('div.card', null, h('h3', null, 'ユニット全体'), h('div.row', null, h('span', null, tot ? `総質量 約 ${num(tot, 0)} kg` : '質量を計算しています…'), h('span.sp'), btn('干渉を調べる', () => job(() => api(P('/interference'), { method: 'POST' })), { cls: 'sm' })),
        it && h('div', { style: { marginTop: '8px' } }, it.stale && h('div.note.warn', null, '設計変更前の結果です。調べ直してください。'), it.items.length ? table(['部品', '相手', '>重なり cm³'], it.items.map(x => [x.an, x.bn, num(x.vol, 1)])) : h('div.note.ok', null, `✓ 干渉はありません（${it.pairs} 組を確認、1 cm³ 未満は除外）`))),
      h('div.card', null, h('h3', null, 'CAD データ'), h('div.row', null, btn('この部品 STEP', e => download(P(`/cad/${iid}.step`))), btn('この部品 STL', () => download(P(`/cad/${iid}.stl`))), btn('全体 STEP', () => job(() => api(P('/pack'), { body: { kind: 'step' } }), r => download(P(`/file/${r.file}?dl=${encodeURIComponent(r.name)}`), r.name))))));
  },
};
