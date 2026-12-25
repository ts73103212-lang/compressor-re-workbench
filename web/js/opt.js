// 最適化: 性能（ユニット）と軽量化（部品）
import { S, h, fill, btn, num, pct, api, P, job, part, spec, srcOf, table, tag, edit, toast } from './ui.js';
import { line, bars, COL } from './chart.js';
let tab = 'perf', off = new Set(), obj = 'sp', kf = {}, rng = {}, sf = 1, umax = '', ci = 0, cs = [], ck = '', skip = new Set();
async function cases(ctx) { const i = S.sel, k = i + part(i).key; if (part(i).aux || k === ck) return; ck = k; try { cs = (await api(P('/cases/' + i))).cases; ci = 0; } catch { cs = []; } if (S.step === 'opt') ctx.render(); }
const opL = { rpm: '回転数', vi: '内部容積比' };
const imp = (a, b, inv) => { const d = (b - a) / Math.abs(a) * 100; return tag(Math.abs(d) < .05 ? '' : (d < 0) === !inv ? 'ok' : 'warn', `${d > 0 ? '+' : ''}${d.toFixed(1)}%`); };
const props = L => L.map(p => h('div', { style: { display: 'flex', gap: '8px', padding: '4px 0', alignItems: 'baseline' } }, h('span.tag', { cls: p.rank === '結論' ? 'ok' : p.rank === '注意' ? 'warn' : '' }, p.rank), h('span', null, p.text)));
async function apply(ch, iid) {
  const v = {}, op = {}; for (const c of ch) if (!skip.has((c.iid || iid) + c.key)) (c.iid === 'op' ? op : (v[c.iid || iid] ||= {}))[c.key] = c.new;
  if (!Object.keys(v).length && !Object.keys(op).length) return toast('反映する項目を選んでください', 'ng');
  if (await edit({ values: v, ...(Object.keys(op).length ? { op } : {}), src: 'optimized', label: '最適化の提案を反映' })) toast('反映しました。「元に戻す」で取り消せます。強度と干渉を確認してください', 'ok');
}
function changes(ch, iid, stale) {
  return [table(['', '変更箇所', '>現在', '>提案', ''], ch.map(c => { const k = (c.iid || iid) + c.key; return [h('input', { type: 'checkbox', checked: !skip.has(k), 'aria-label': c.label, onchange: e => { e.target.checked ? skip.delete(k) : skip.add(k); } }), `${c.part ? c.part + ' ' : ''}${c.label}`, num(c.old), h('b', null, num(c.new), h('small.mut', null, ' ' + (c.unit === '-' ? '' : c.unit))), c.at ? tag('warn', c.at, '探索範囲の端です。範囲を広げると更に改善する可能性があります') : imp(c.old, c.new) && h('span.small.mut', null, `${((c.new - c.old) / Math.abs(c.old || 1) * 100).toFixed(1)}%`)]; })),
    h('div.row', { style: { marginTop: '8px' } }, h('span.sp'), btn('チェックした項目をモデルに反映', () => apply(ch, iid), { cls: 'pri', disabled: !!stale || !ch.length }))];
}
function perf(ctx) {
  const V = S.meta.perf_vars[S.p.unit] || S.meta.perf_vars[S.p.kind], r = S.p.results.opt, id = x => `${x[0]}.${x[1]}`, nm = x => x[0] === 'op' ? opL[x[1]] || x[1] : `${part(x[0]).name} ${spec(x[0]).params.find(q => q.key === x[1])?.label || x[1]}`;
  const cur = x => x[0] === 'op' ? S.p.op[x[1]] ?? S.p.results.perf?.[x[1]] : S.p.V[x[0]][x[1]];
  const o = [h('div.card', null, h('h3', null, '性能の最適化'), h('p', null, '要求風量と「運転・風量」の判定基準を守りながら、次を良くする寸法を探します。'), h('div.row', { style: { margin: '7px 0' } }, '目的', h('select', { 'data-k': 'obj', onchange: e => { obj = e.target.value; } }, Object.entries(S.meta.obj).map(([k, t]) => h('option', { value: k, selected: k === obj }, t + (k === 'eta' ? ' を高く' : ' を低く'))))), h('details', { open: true }, h('summary', null, `変えてよい寸法（${V.length - off.size}/${V.length}）`), table(['', '寸法', '>現在', '>探索範囲'], V.map(x => [h('input', { type: 'checkbox', checked: !off.has(id(x)), 'aria-label': nm(x), onchange: e => { e.target.checked ? off.delete(id(x)) : off.add(id(x)); ctx.render(); } }), nm(x), num(cur(x)), cur(x) ? `${num(cur(x) * x[2], 1)} 〜 ${num(cur(x) * x[3], 1)}` : '—']))), h('div.row', { style: { marginTop: '8px' } }, h('span.small.mut', null, '1〜2 分かかります'), h('span.sp'), btn('最適化を始める', () => job(() => api(P('/opt/perf'), { body: { keys: V.map(id).filter(k => !off.has(k)), objective: obj } }), () => { skip.clear(); }), { cls: 'pri', disabled: off.size === V.length || [...S.jobs.values()].some(j => j.fn === 'opt_perf') })))];
  if (!r) return o;
  const [a, b] = [r.base, r.best].map(x => ({ ...x, q: x.q_at_pd || x.q })), Q = [['風量', 'q', 'm³/min', 1], ['軸動力', 'P', 'kW'], ['比動力', 'sp', 'kW/(m³/min)'], ['効率', 'eta', '', 1], ['吐出温度', 'T2', '℃']];
  o.push(h('div.card', null, h('h3', null, '提案', r.feasible ? tag('ok', '✓ すべての制約を満たす') : tag('warn', '! 満たせない制約あり'), r.stale && tag('warn', '設計変更前の結果')), props(r.proposals), h('div', { style: { height: '8px' } }), table(['', '>現在', '>提案', '>変化'], Q.map(([t, k, u, inv]) => [`${t} ${u}`, k === 'eta' ? pct(a[k]) : num(a[k]), h('b', null, k === 'eta' ? pct(b[k]) : num(b[k])), imp(a[k], b[k], inv)])), h('h4', { style: { margin: '12px 0 4px' } }, '変更内容'), changes(r.changes, null, r.stale)));
  if (r.sens?.length) { const L = r.sens.map(s => ({ name: `${s.part} ${s.label}`, d: Math.max(Math.abs((s.hi?.obj ?? 0) - (s.lo?.obj ?? 0)), 0), lo: s.lo, hi: s.hi })).sort((x, y) => y.d - x.d); o.push(h('div.card', null, h('h3', null, '寸法ごとの効き'), h('p.small.mut', null, '提案の寸法を小さく・大きくした時の目的値の差です。長いほど寸法管理が重要です。'), bars(L.map(x => ({ name: x.name, v: x.d, text: num(x.d, 3) }))))); }
  if (r.history?.length > 1) o.push(h('details.card', null, h('summary', null, `探索の経過（評価 ${num(r.n_eval, 0)} 回）`), line({ x: '世代', y: r.obj_label, series: [{ name: '最良値', pts: r.history.map((v, i) => [i + 1, Array.isArray(v) ? v[1] : typeof v === 'object' ? v.obj ?? v.best : v]) }] })));
  return o;
}
function strength(ctx) {
  const i = S.sel, q = part(i); const nc = spec(i).nocalc; if (nc) return h('div.card', null, h('h3', null, `${q.name} の軽量化 `, tag('na', '判定できない（対象外）')), h('p', null, nc));
  cases(ctx); const L = spec(i).params.filter(x => x.kind === 'float' && srcOf(i, x.key).src !== 'linked'), K = kf[i] ||= new Set(L.filter(x => /^(t|tb|ts|th|tw|ft|tt|tr)$/.test(x.key)).slice(0, 2).map(x => x.key)), R = rng[i] ||= {}, r = S.p.results['optf:' + i];
  const lim = (x, j) => R[x.key]?.[j] ?? +Math.min(Math.max(S.p.V[i][x.key] * (j ? 1.4 : .6), x.lo), x.hi).toFixed(1);
  const o = [h('div.card', null, h('h3', null, `${q.name} の軽量化`), h('p', null, '応力解析を繰り返し、強度を満たす最も軽い寸法を探します。変える寸法を 1〜4 個選んでください。'), h('div', { style: { maxHeight: '260px', overflow: 'auto', margin: '7px 0' } }, table(['', '寸法', '>現在', '下限', '上限'], L.map(x => [h('input', { type: 'checkbox', checked: K.has(x.key), 'aria-label': x.label, onchange: e => { if (e.target.checked && K.size >= 4) { e.target.checked = false; return toast('選べるのは 4 個までです', 'ng'); } e.target.checked ? K.add(x.key) : K.delete(x.key); ctx.render(); } }), x.label, num(S.p.V[i][x.key]), ...[0, 1].map(j => K.has(x.key) ? h('input', { style: { width: '66px' }, value: lim(x, j), 'aria-label': `${x.label} ${j ? '上限' : '下限'}`, onchange: e => { const a = [lim(x, 0), lim(x, 1)]; a[j] = +e.target.value; R[x.key] = a; } }) : '')]))),
    h('div.row', null, cs.length > 1 && h('select', { onchange: e => { ci = +e.target.value; } }, cs.map((c, j) => h('option', { value: j, selected: j === ci }, c.name))), h('label.row', { title: '許容応力をさらにこの値で割ります' }, '余裕係数', h('input', { style: { width: '54px' }, value: sf, onchange: e => { sf = +e.target.value || 1; } })), h('label.row', null, '変位の上限', h('input', { style: { width: '60px' }, value: umax, placeholder: 'なし', onchange: e => { umax = e.target.value; } }), 'μm')),
    h('div.row', { style: { marginTop: '8px' } }, h('span.small.mut', null, `応力解析 約 ${4 + 4 * K.size + 4} 回（数分）`), h('span.sp'), btn('最適化を始める', () => job(() => api(P('/opt/strength/' + i), { body: { keys: [...K], ranges: Object.fromEntries(L.filter(x => K.has(x.key)).map(x => [x.key, [lim(x, 0), lim(x, 1)]])), case: ci, sf, umax: umax ? umax / 1000 : null } }), () => skip.clear()), { cls: 'pri', disabled: !K.size || !cs.length })))];
  if (!r) return o;
  o.push(h('div.card', null, h('h3', null, '提案', r.stale && tag('warn', '設計変更前の結果')), props(r.proposals), h('div', { style: { height: '8px' } }), changes(r.changes, i, r.stale)), h('div.card', null, h('h3', null, '計算した案'), table([...r.changes.map(c => '>' + c.label), '>質量 kg', '>一般部 MPa', '>最大 MPa', '判定'], [...r.rows].sort((a, b) => a.mass - b.mass).map(x => h('tr', { cls: x.best ? 'hit' : '' }, r.changes.map(c => h('td.r', null, num(x.x[c.key], 1))), h('td.r', null, num(x.mass, 1)), h('td.r', null, num(x.s, 0)), h('td.r', null, num(x.smax, 0)), h('td', null, x.best ? tag('ok', '提案') : x.base ? tag('', '現在') : x.ok ? '○' : '×')))), h('p.small.mut', null, `許容: 一般部 ${num(r.allow, 0)} MPa。粗いメッシュでの比較のため、反映後に「強度」で標準以上のメッシュで確認してください。`)));
  if (r.sens?.length) o.push(h('div.card', null, h('h3', null, '寸法と一般部応力'), r.sens.map(s => line({ height: 190, x: s.label + ' mm', y: '応力 MPa', series: [{ name: '応力（近似式）', pts: s.x.map((x, j) => [x, s.s[j]]) }], refs: [{ y: r.allow, name: '許容' }] }))));
  return o;
}
export default {
  async enter(ctx) { if (tab === 'perf') ctx.unit(); else ctx.V?.part(part(S.sel), S.p.V[S.sel]); },
  changed(ctx) { this.enter(ctx); }, select(ctx) { this.enter(ctx); ctx.render(); },
  render(box, ctx) { fill(box, h('div.tabs', null, [['perf', '性能（ユニット）'], ['str', '軽量化（部品）']].map(([k, t]) => h('button', { cls: tab === k ? 'on' : '', onclick: () => { tab = k; this.enter(ctx); ctx.render(); } }, t))), tab === 'perf' ? perf(ctx) : strength(ctx)); },
};
