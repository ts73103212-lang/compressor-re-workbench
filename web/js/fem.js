// 強度: 荷重条件 → 応力解析 → コンター。面を選んだ任意条件、固有値、危険速度
import { S, h, fill, btn, num, pct, run, api, P, job, part, spec, table, tag, stag, toast } from './ui.js';
import { cssMap } from './view3d.js';
import { line, COL } from './chart.js';
let tab = 'std', cs = null, csk = '', ci = 0, quality = 'normal', shown = null, data = null, D = { field: 'vm', map: 'std', bands: 0, max: null, dx: 1, anim: false, wire: false, cond: false, mode: 0 }, cust = {}, fixAll = true;
const Q = { coarse: '粗い（速い）', normal: '標準', fine: '細かい' }, KC = { fix: 0x1f5fa8, pressure: 0xf28019, force: 0xa633a0 }, KN = { fix: '固定', pressure: '圧力', force: '荷重' };
const files = new Map();
const items = i => (cust[S.p.id + i] ||= []);

async function loadCases(ctx) {
  const i = S.sel, q = part(i), k = i + q.key + JSON.stringify(S.p.op); if (q.aux) { cs = null; csk = ''; return; } if (k === csk) return; csk = k; cs = null; ctx.render();
  try { const r = await api(P('/cases/' + i)); if (csk === k) { cs = r; ci = Math.min(ci, Math.max(r.cases.length - 1, 0)); } } catch (e) { cs = { cases: [], formula: [], err: e.message }; }
  if (S.step === 'fem') ctx.render();
}
async function shape(ctx) { shown = null; data = null; ctx.legend(); ctx.hint(''); if (!ctx.V) return; const q = part(S.sel); ctx.V.xray = false; await run(() => ctx.V.part(q, S.p.V[q.iid])); custom(ctx); }
function custom(ctx) {
  const V = ctx.V; if (!V) return; const on = tab === 'cust' && !shown; V.pickFaces = on; V.groups = on ? items(S.sel).map(x => [new Set(x.faces), KC[x.kind]]) : null; V.onfaces = () => ctx.render(); if (!on) V.sel.clear(); V.paintSel();
  ctx.hint(on ? '面をクリックして選びます（もう一度クリックで解除）' : '');
}
export async function show(ctx, key) {
  const r = S.p.results[key]; if (!r || !ctx.V) return;
  const id = key + r.at; if (!files.has(id)) { const d = await run(() => api(P(`/file/${r.file}?t=${encodeURIComponent(r.at)}`), { bin: true })); if (!d) return; if (files.size > 5) files.delete(files.keys().next().value); files.set(id, d); }
  shown = key; data = files.get(id); D.max = null; D.mode = 0; D.field = r.kind === 'modal' ? 'mode' : (['mode'].includes(D.field) ? 'vm' : D.field); if (r.kind === 'modal') D.anim = true; else D.anim = false; paintFem(ctx); ctx.render();
}
const FN = { vm: ['相当応力（ミーゼス）', 'MPa'], u: ['変位', 'μm'], p1: ['最大主応力', 'MPa'], p3: ['最小主応力', 'MPa'] };
function paintFem(ctx) {
  const r = S.p.results[shown]; if (!r || !data) return; const V = ctx.V, modal = r.kind === 'modal', f = D.field; let lo = 0, hi;
  V.keepCam ??= null;
  const X = data.X; let a = 1e9, b = -1e9; for (let i = 0; i < X.length; i += 3) { a = Math.min(a, X[i], X[i + 1], X[i + 2]); b = Math.max(b, X[i], X[i + 1], X[i + 2]); }
  const L = b - a;
  if (modal) hi = 1; else if (f === 'u') hi = r.umax; else if (f === 'vm') hi = D.max ?? Math.max(r.p99 * 1.25, Math.min(r.vmax, r.allow)); else { let m = -1e9, n = 1e9; for (const x of data[f]) { m = Math.max(m, x); n = Math.min(n, x); } if (f === 'p1') hi = D.max ?? Math.min(m, Math.max(r.p99 * 1.25, 1)); else { hi = 0; lo = -(D.max ?? Math.min(-n, Math.max(r.p99 * 1.25, 1))); } }
  const auto = modal ? L * .05 : L * .04 / Math.max(r.umax, 1e-9);
  V.showFem(data, { id: S.sel, field: f, mode: D.mode, lo, hi, map: D.map, bands: D.bands, cond: D.cond, wire: D.wire, scale: modal ? auto : auto * D.dx, anim: D.anim });
  V.onprobe = q => { if (!q) return; const T = data.T, F = V.fem.F, i = [0, 1, 2].map(k => T[q.faceIndex * 3 + k]), P0 = V.fem.g.attributes.position.array, d = i.map(j => 1 / (Math.hypot(P0[j * 3] - q.point.x, P0[j * 3 + 1] - q.point.y, P0[j * 3 + 2] - q.point.z) + 1e-6)), s = d[0] + d[1] + d[2], v = i.reduce((a, j, k) => a + F[j] * d[k], 0) / s, y = i.reduce((a, j, k) => [0, 1, 2].map(m => a[m] + X[j * 3 + m] * d[k] / s), [0, 0, 0]); ctx.hint(`選んだ点: ${modal ? '振幅比 ' + num(v) : FN[f][0] + ' ' + num(f === 'u' ? v * 1000 : v, 1) + ' ' + FN[f][1]}　位置 (${y.map(x => num(x, 0)).join(', ')}) mm`); };
  const k = f === 'u' ? 1000 : 1, n = 6;
  ctx.legend(D.cond ? h('div.legend', null, h('b', null, '拘束と荷重'), [['#1f5fa8', '固定'], ['#f28019', '圧力'], ['#a633a0', '荷重']].map(([c, t]) => h('div', null, h('span', { style: { display: 'inline-block', width: '10px', height: '10px', background: c, marginRight: '6px' } }), t)))
    : h('div.legend', null, h('div', { style: { marginBottom: '5px' } }, h('b', null, modal ? `${D.mode + 1}次 ${num(r.freqs[D.mode], 1)} Hz` : FN[f][0]), h('div', null, modal ? '振幅比' : FN[f][1])), h('div.bar', null, h('i', { style: { background: cssMap(D.map, D.bands) } }), h('div', null, Array.from({ length: n }, (_, i) => h('span', null, num((hi - (hi - lo) * i / (n - 1)) * k, 1))))), !modal && f === 'vm' && r.vmax > hi * 1.001 && h('div.mut', null, `最大 ${num(r.vmax, 0)}（上限超は端の色）`), !modal && h('div.mut', null, D.dx ? `変形 ${num(auto * D.dx, 0)} 倍` : '変形なし')));
  if (!V.fem) return; ctx.hint(modal ? '' : '面をクリックするとその点の値が出ます');
}
function display(ctx, r) {
  const modal = r.kind === 'modal', re = k => e => { D[k] = e.target.type === 'checkbox' ? e.target.checked : isNaN(+e.target.value) || e.target.value === '' ? e.target.value : +e.target.value; paintFem(ctx); ctx.render(); };
  const sel = (k, L) => h('select', { 'data-k': 'd.' + k, onchange: re(k) }, L.map(([v, t]) => h('option', { value: v, selected: String(v) === String(D[k]) }, t)));
  return h('div.card', null, h('h3', null, '表示', h('span.sp'), btn('形状に戻す', () => { shape(ctx); ctx.render(); }, { cls: 'sm' })), h('div.row', null, !modal && sel('field', Object.entries(FN).map(([k, v]) => [k, v[0]])), sel('map', [['std', '標準の配色'], ['rainbow', '従来の虹色']]), sel('bands', [[0, 'なめらか'], [8, '8 段階'], [12, '12 段階']]), !modal && sel('dx', [[0, '変形なし'], [.4, '変形 小'], [1, '変形 中'], [2.5, '変形 大']]),
    !modal && D.field !== 'u' && h('label.row', null, '上限', h('input', { style: { width: '66px' }, placeholder: '自動', value: D.max ?? '', 'data-k': 'd.max', onchange: e => { D.max = +e.target.value > 0 ? +e.target.value : null; paintFem(ctx); } }), 'MPa')), h('div.row', { style: { marginTop: '6px' } }, [['anim', '動かす'], ['wire', 'メッシュ'], ['cond', '拘束・荷重面']].filter(x => !(modal && x[0] === 'cond')).map(([k, t]) => h('label.chk', null, h('input', { type: 'checkbox', checked: D[k], onchange: re(k) }), t))));
}
function result(ctx, key, r) {
  if (r.kind === 'modal') return h('div.card', null, h('h3', null, '固有振動数', r.stale && tag('warn', '設計変更前の結果')), h('p.small.mut', null, (r.free ? '拘束なし（自由）' : '拘束あり') + '。行を選ぶと振動の形を表示します。'), table(['次数', '>振動数 Hz', '回転との関係'], r.freqs.map((f, i) => { const n = r.near.filter(x => x.mode === i + 1); return h('tr', { cls: shown === key && D.mode === i ? 'hit' : '', style: { cursor: 'pointer' }, onclick: async () => { if (shown !== key) await show(ctx, key); D.mode = i; paintFem(ctx); ctx.render(); } }, h('td', null, i + 1), h('td.r', null, num(f, 1)), h('td', null, n.length ? tag('warn', `! 回転 ${n[0].order} 次に近い（±10%）`) : tag('ok', '✓ 離れている'))); })), r.warn.map(w => h('div.note.warn', null, w)));
  const K = (t, v, u, s) => h('div.kpi', null, h('span', null, t), h('b', null, v, h('small', null, u)), s);
  const msg = { ok: '一般部の応力は許容値以下、最大応力も降伏点以下です。', warn: '一般部の応力が許容値を超えています。肉厚か材質を見直してください。', ng: '最大応力が降伏点を超えています。形状・肉厚・材質を見直してください。' }[r.state];
  return h('div.card', null, h('h3', null, r.case, stag(r.state), r.stale && tag('warn', '設計変更前の結果'), h('span.sp'), shown !== key && btn('3D に表示', () => show(ctx, key), { cls: 'sm pri' })), h('div.kpis', null, K('一般部の応力', num(r.p99, 0), 'MPa', h('span', { title: r.criterion }, `許容 ${num(r.allow, 0)}（${pct(r.p99 / r.allow, 0)}）`)), K('最大応力', num(r.vmax, 0), 'MPa', `降伏点 ${num(r.sy, 0)}・安全率 ${num(r.sf)}`), K('最大変位', num(r.umax * 1000, 1), 'μm'), K('疲労安全率', num(r.fatigue), '', h('span', { title: '最大応力が 0 と最大の間で繰り返すとみなし、疲労限（無限回の繰返し）に対して求めた値です' }, '片振り・無限寿命'))), h('div.note', { cls: { ok: 'ok', warn: 'warn', ng: 'ng' }[r.state] }, msg), r.fatigue < 1.3 && r.state === 'ok' ? h('div.note.warn', null, `! 疲労安全率が ${num(r.fatigue)} です。起動停止や圧力変動の回数が多い部品では、回数を考えた寿命評価をしてください。`) : null, r.warn.map(w => h('div.note.warn', null, '! ' + w)),
    h('details', null, h('summary', null, '解析条件と信頼性'), table(['条件', '場所', '>値'], r.applied.map(a => [a.kind, a.name, typeof a.val === 'number' ? num(a.val) : Array.isArray(a.val) ? a.val.map(x => num(x, 0)).join(', ') : a.val])), h('p.small.mut', null, `${r.note}　材質 ${r.material}、節点 ${num(r.nodes, 0)}・要素 ${num(r.elems, 0)}（2 次四面体、約 ${num(r.h, 0)} mm）、力の釣合い誤差 ${pct(r.balance, 3)}、離散化誤差の指標 ${pct(r.zz, 0)}、${num(r.time, 0)} 秒。`), h('p.small.mut', null, `一般部の応力は体積の 99% が収まる値です。最大応力は拘束部の近く${r.nbad ? `と、形の悪い要素に接する ${r.nbad} 節点` : ''}を除いた値で、除かない最大は ${num(r.vmax_all, 0)} MPa です。`)));
}
function formulas() {
  if (!cs?.formula?.length) return null;
  return h('div.card', { 'data-formula': 1 }, h('h3', null, '公式による照合'), h('p.small.mut', null, '応力解析とは別に、材料力学や規格の式で桁を確かめるものです。'), table(['項目', '>計算値', '>基準', '判定'], cs.formula.map(f => [h('span', { title: f.formula }, f.name), `${num(f.val)} ${f.unit === '-' ? '' : f.unit}`, num(f.lim), stag(f.state)])), h('details', null, h('summary', null, '使った式と前提'), cs.formula.map(f => h('p.small', null, h('b', null, f.name), '　' + f.formula))));
}
function rotorCard(ctx) {
  if (S.p.rotor_na) return h('div.card', { 'data-nocalc': 1 }, h('h3', null, '危険速度 ', tag('na', '判定できない（対象外）')), h('p', null, S.p.rotor_na), h('p.small.mut', null, '問題がないという意味ではありません。製造者の計算書で確かめてください。'));
  const r = S.p.results.rotor, k = h('input', { style: { width: '90px' }, placeholder: '自動', 'aria-label': '軸受剛性' });
  return [h('div.card', null, h('h3', null, '危険速度'), h('div.row', null, '軸受剛性', k, 'N/m', btn('計算する', () => job(() => api(P('/rotor'), { body: k.value ? { k_brg: +k.value } : {} }), () => ctx.render()), { cls: 'pri' })), h('p.small.mut', null, '軸受剛性が空欄の場合は代表値で計算します。実際の軸受の値が分かれば入力してください。')),
    r && h('div.card', null, h('h3', null, '結果', stag(r.state), r.stale && tag('warn', '設計変更前の結果')), h('div.kpis', null, h('div.kpi', null, h('span', null, '運転回転数'), h('b', null, num(r.rpm, 0), h('small', null, 'rpm'))), h('div.kpi', null, h('span', null, '最も近い危険速度との差'), h('b', null, pct(r.sep, 0)), h('span', null, '目安 20% 以上'))), table(['次数', '>危険速度 rpm', '>運転回転数との比'], r.criticals.slice(0, 4).map((c, i) => [i + 1, num(c, 0), num(c / r.rpm)])),
      h('h4', { style: { margin: '10px 0 2px' } }, '回転数と固有振動数'), line({ x: '回転数 rpm', y: '固有振動数 Hz', y0: 0, y1: Math.max(...r.campbell.f[0].slice(0, 6), r.rpm / 60 * 2) * 1.1, series: Array.from({ length: Math.min(r.campbell.f[0].length, 6) }, (_, i) => ({ name: i % 2 ? '' : `${i / 2 + 1}次（後・前まわり）`, c: COL[i >> 1], pts: r.campbell.rpm.map((x, j) => [x, r.campbell.f[j][i]]) })).concat([{ name: '回転同期（1N）', c: '#1b2430', dash: '5 4', pts: r.campbell.rpm.map(x => [x, x / 60]) }]), refs: [{ x: r.rpm, name: '運転' }] }),
      h('h4', { style: { margin: '10px 0 2px' } }, '軸受剛性と危険速度'), line({ x: '軸受剛性 N/m（対数）', y: '危険速度 rpm', logx: true, y0: 0, series: r.cmap.n[0].slice(0, 3).map((_, i) => ({ name: `${i + 1}次`, c: COL[i], pts: r.cmap.k.map((x, j) => [x, r.cmap.n[j][i]]) })), refs: [{ y: r.rpm, name: '運転' }, { x: r.brgs[0][1], name: '設定値' }] }))];
}
export default {
  async enter(ctx) { ctx.V && (ctx.V.keepCam = null); loadCases(ctx); await shape(ctx); auto(ctx); },
  leave() { shown = null; data = null; },
  async select(ctx) { ctx.render(); loadCases(ctx); ctx.V && (ctx.V.keepCam = null); await shape(ctx); auto(ctx); },
  changed(ctx, why) { loadCases(ctx); if (why === 'edit') shape(ctx); },
  render(box, ctx) {
    const i = S.sel, q = part(i), K = Object.keys(S.p.results).filter(k => k.startsWith(`fem:${i}:`) || k.startsWith(`modal:${i}:`));
    const T = [['std', '標準条件'], ['cust', '面を選んで指定'], ['modal', '固有値'], ...(S.p.kind === 'recip' && !S.p.rotor_na ? [] : [['rotor', '危険速度']])];
    const tabs = h('div.tabs', null, T.map(([k, t]) => h('button', { cls: tab === k ? 'on' : '', onclick: () => { tab = k; if (shown) shape(ctx); else custom(ctx); ctx.render(); } }, t)));
    if (tab === 'rotor') { fill(box, tabs, rotorCard(ctx)); return; }
    const nc = spec(i).nocalc; if (nc) { fill(box, tabs, h('div.card', { 'data-nocalc': 1 }, h('h3', null, `${q.name} の強度 `, tag('na', '判定できない（対象外）')), h('p', null, nc), h('p.small.mut', null, '問題がないという意味ではありません。左の一覧から別の部品を選ぶと、解析できます。')), formulas()); return; }
    const go = b => async e => { const r = await job(() => run(() => api(P('/fem/' + i), { body: { quality, ...b } }), e.target).then(x => { if (!x) throw new Error('計算を始められませんでした'); return x; })); if (r && S.step === 'fem' && S.sel === i) show(ctx, `${b.modal ? 'modal' : 'fem'}:${i}:${b.custom ? 'c' : b.case || 0}`); };
    const mesh = h('label.row', null, 'メッシュ', h('select', { 'data-k': 'q', onchange: e => { quality = e.target.value; } }, Object.entries(Q).map(([k, t]) => h('option', { value: k, selected: k === quality }, t))));
    const run_ = [...S.jobs.values()].some(j => j.fn === 'fem' && j.label.startsWith(q.name));
    let c;
    if (tab === 'std') {
      const L = cs?.cases || [], w = L[ci];
      c = !cs ? h('p.empty', null, h('span.spin'), ' 荷重条件を求めています…') : cs.err ? h('div.note.ng', null, '運転条件から荷重を求められません: ' + cs.err) : !L.length ? h('div.note', null, 'この部品には標準の荷重条件がありません。「面を選んで指定」を使ってください。') : h('div.card', null, h('h3', null, `${q.name} の荷重条件`), L.map((x, j) => h('label', { style: { display: 'block', padding: '3px 0', cursor: 'pointer' } }, h('input', { type: 'radio', name: 'case', checked: j === ci, onchange: () => { ci = j; ctx.render(); } }), ' ', x.name, h('span.mut.small', null, '　' + x.note))),
        w && h('p.small.mut', null, `固定: ${w.fixed.join('、') || 'なし'}　圧力: ${w.pressure.map(x => `${x.name} ${num(x.p)} MPa`).join('、') || 'なし'}　荷重: ${w.force.map(x => `${x.name} ${num(Math.hypot(...x.F) / 1000, 1)} kN`).join('、') || 'なし'}${w.omega ? `　回転 ${num(w.omega * 30 / Math.PI, 0)} rpm` : ''}`), h('div.row', { style: { marginTop: '8px' } }, mesh, h('span.mut.small', null, '材質 ' + q.material), h('span.sp'), btn('解析する', go({ case: ci }), { cls: 'pri', disabled: run_ })), h('p.small.mut', null, '荷重は「運転・風量」の計算結果から自動で決まります。'));
    } else {
      const it = items(i), sel = ctx.V ? [...ctx.V.sel] : [], val = h('input', { style: { width: '80px' }, 'aria-label': '圧力' }), F = 'xyz'.split('').map(a => h('input', { style: { width: '64px' }, value: 0, 'aria-label': '荷重 ' + a })), add = (kind, value) => { if (!sel.length) return toast('先に 3D 上で面を選んでください', 'ng'); if (kind !== 'fix' && (kind === 'pressure' ? !Number.isFinite(value) || !value : !value.some(Boolean) || value.some(x => !Number.isFinite(x)))) return toast('値を入力してください', 'ng'); it.push({ kind, faces: sel, value }); ctx.V.sel.clear(); custom(ctx); ctx.render(); };
      const modal = tab === 'modal', n = h('select', null, [6, 8, 12].map(x => h('option', { value: x }, x + ' 個')));
      c = h('div.card', null, h('h3', null, modal ? '固有値解析' : '条件の指定'), modal ? [h('label.chk', null, h('input', { type: 'radio', name: 'mf', checked: fixAll, onchange: () => { fixAll = true; ctx.render(); } }), '拘束なし（打撃試験との比較用）'), h('br'), h('label.chk', null, h('input', { type: 'radio', name: 'mf', checked: !fixAll, onchange: () => { fixAll = false; ctx.render(); } }), '「面を選んで指定」で決めた固定面を使う'), h('div.row', { style: { marginTop: '8px' } }, mesh, '求める数', n, h('span.sp'), btn('解析する', e => { const fx = it.filter(x => x.kind === 'fix'); if (!fixAll && !fx.length) return toast('固定面がありません。「面を選んで指定」で面を選んでください', 'ng'); go({ modal: +n.value, custom: fixAll ? { items: [], free: true } : { items: fx } })(e); }, { cls: 'pri', disabled: run_ }))] :
        [h('p', null, sel.length ? `選択中: ${sel.length} 面` : shown ? h('span', null, '結果を表示中です。', btn('形状に戻して面を選ぶ', () => { shape(ctx).then(() => ctx.render()); }, { cls: 'sm' })) : '3D 上の面をクリックして選んでください。'), h('div', { style: { display: 'grid', gap: '6px', margin: '6px 0' } }, h('div.row', null, btn('固定にする', () => add('fix', 'xyz'))), h('div.row', null, '圧力', val, 'MPa', btn('かける', () => add('pressure', +val.value))), h('div.row', null, '荷重 X', F[0], 'Y', F[1], 'Z', F[2], 'N', btn('かける', () => add('force', F.map(x => +x.value))))),
          it.length ? table(['条件', '>面の数', '>値', ''], it.map((x, j) => [h('span', null, h('span', { style: { display: 'inline-block', width: '10px', height: '10px', marginRight: '6px', background: '#' + KC[x.kind].toString(16).padStart(6, '0') } }), KN[x.kind]), x.faces.length, x.kind === 'fix' ? '—' : x.kind === 'pressure' ? num(x.value) + ' MPa' : `(${x.value.join(', ')}) N`, btn('消す', () => { it.splice(j, 1); custom(ctx); ctx.render(); }, { cls: 'sm' })])) : h('p.small.mut', null, '条件はまだありません。固定を 1 つ以上指定してください。'), h('div.row', { style: { marginTop: '8px' } }, mesh, h('span.sp'), btn('解析する', go({ custom: { items: it } }), { cls: 'pri', disabled: run_ || !it.some(x => x.kind === 'fix') }))]);
    }
    const R = K.filter(k => tab === 'modal' ? k.startsWith('modal') : tab === 'cust' ? k === `fem:${i}:c` : k.startsWith('fem') && !k.endsWith(':c'));
    fill(box, tabs, c, shown && S.p.results[shown] && display(ctx, S.p.results[shown]), R.map(k => result(ctx, k, S.p.results[k])), tab === 'std' ? formulas() : null);
  },
};
function auto(ctx) { const i = S.sel, k = Object.keys(S.p.results).find(k => k.startsWith(tab === 'modal' ? `modal:${i}:` : `fem:${i}:`)); if (k && tab !== 'cust' && tab !== 'rotor' && S.step === 'fem' && !S.p.results[k].stale) show(ctx, k); }
