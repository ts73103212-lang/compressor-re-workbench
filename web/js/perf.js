// 運転・風量: 条件入力、判定、性能線図、p-V 線図、運転アニメーション
import { S, h, fill, btn, edit, num, pct, run, api, P, table, stag, tag } from './ui.js';
import { line, COL } from './chart.js';
let hx = null, hk = '', hErr = '', sw = null, sk = '', sErr = '', play = true, tab = 'main';
const F = [['ps', '吸込圧力', 'MPa(abs)'], ['pd', '吐出圧力', 'MPa(abs)'], ['ts', '吸込温度', '℃'], ['q_req', '要求風量', 'm³/min', '吸込状態に換算した値'], ['rpm', '回転数', 'rpm'], ['power_rated', '電動機定格', 'kW'], ['t_cool', '冷却後温度', '℃', '', ['turbo', 'recip']], ['r_load', '管路抵抗の割合', '0〜1', '昇圧のうち、流量の 2 乗で増える管路抵抗の割合。運転点（性能曲線との交点）に効く', ['turbo']], ['vi', '内部容積比', '-', '空欄なら吐出口の形状から計算', ['screw']], ['rod_allow', '許容ロッド荷重', 'kN', '空欄なら 60 kN', ['recip']]];
const opKey = () => JSON.stringify([S.p.op, S.p.parts.map(q => q.key)]);
async function sweep(ctx) { const k = opKey(); if (k === sk) return; sk = k; sErr = ''; try { const r = await api(P('/sweep'), { method: 'POST' }); if (k !== opKey()) return; sw = r; } catch (e) { sw = null; sErr = e.message; } if (S.step === 'perf') ctx.render(); }
// 追加した熱交換器の能力
async function coolers(ctx) { const X = S.p.parts.filter(q => ['utube', 'pfhx'].includes(q.type)), k = X.length ? JSON.stringify([S.p.id, S.p.op, S.p.parts.map(q => [q.key, q.matrix])]) : ''; if (k === hk) return; hk = k; hx = null; hErr = ''; if (!k) return; try { const r = await api(P('/hx')); if (k !== hk) return; hx = r.items; } catch (e) { if (k !== hk) return; hErr = e.message; } if (S.step === 'perf') ctx.render(); }
function coolerCards() {
  if (!hk) return null; if (hErr) return h('div.note.ng', null, '追加した熱交換器の能力を計算できません: ' + hErr); if (!hx) return h('p.empty', null, h('span.spin'), ' 追加した熱交換器の能力を計算しています…');
  return hx.map(c => { const r = c.r; return h('div.card', { 'data-hx': c.iid }, h('h3', null, `${c.name} の能力 `, r ? stag(c.state) : tag('na', '判定できない')), !r ? h('p', null, c.why + '。') : table(['項目', '>値'], [['ガスの温度', `${num(r.T1, 1)} → ${num(r.T2, 1)} ℃`], ['交換熱量', num(r.Q, 1) + ' kW'], [r.mode === 'auto' ? '必要な冷却水量（温度上昇 10 K）' : '冷却水量（入力値）', num(r.qw, 1) + ' m³/h'], ['冷却水の温度', `${num(r.tw1, 1)} → ${num(r.tw2, 1)} ℃`], ['圧力損失　ガス側', num(r.dp, 2) + ' kPa'], ['圧力損失　水側', num(r.dpw, 2) + ' kPa'], ['総括伝熱係数', num(r.U, 0) + ' W/m²K'], ['伝熱面積', num(r.A, 1) + ' m²'], ['有効度', num(r.eps, 2)]]), c.fix && h('div.note', { cls: c.state === 'warn' ? 'warn' : '' }, c.fix + '。'), r && h('p.small.mut', null, `計算の方法: ${c.method}。冷却水の入口温度と水量は「モデル」の寸法欄で決めます。`)); });
}
async function anim(ctx) { if (!ctx.V) return; ctx.V.xray = true; await ctx.unit(); ctx.tools(aniBtn(ctx)); if (play && S.step === 'perf') ctx.V.play(S.p); }
const aniBtn = ctx => { const b = btn(play ? '■ 動きを止める' : '▶ 動きを見る', () => { play = !play; play ? ctx.V.play(S.p) : ctx.V.still(); b.textContent = play ? '■ 動きを止める' : '▶ 動きを見る'; }); return b; };

function charts(r) {
  const o = [], c = (t, n, e) => o.push(h('div.card', null, h('h3', null, t), e, n && h('p.small.mut', null, n)));
  const q0 = r.q;
  if (sErr) o.push(h('div.note.ng', null, '性能線図を計算できません: ' + sErr));
  if (sw) {
    const nm = f => `${Math.round(f * 100)}% 回転`, S1 = k => sw.lines.map((l, i) => ({ name: nm(l.speed), c: COL[i], pts: l.pts.map(p => [p.q, p[k]]).sort((a, b) => a[0] - b[0]) }));
    const vert = sw.type !== 'turbo';
    c('風量と吐出圧力', sw.type === 'turbo' ? '各回転数の左端がサージ推定点、右端がチョーク側です。' : 'スクリュ・レシプロは容積形のため、圧力が変わっても風量はほぼ一定です。', line({ x: '風量 m³/min', y: '吐出圧力 MPa(abs)', series: sw.lines.map((l, i) => ({ name: nm(l.speed), c: COL[i], pts: vert ? l.pts.map(p => [p.q, p.pd]) : l.pts.map(p => [p.q, p.pd]).sort((a, b) => a[0] - b[0]) })).concat(r.resist ? [{ name: '管路抵抗', c: '#7a8594', dash: '5 4', pts: r.resist.map(p => [p.q, p.pd]) }] : []), refs: [{ x: r.q_req, name: `要求 ${num(r.q_req)}` }], marks: [{ x: q0, y: r.pd ?? S.p.op.pd, name: '運転点' }] }));
    if (vert) c('吐出圧力と軸動力', '', line({ x: '吐出圧力 MPa(abs)', y: '軸動力 kW', series: sw.lines.map((l, i) => ({ name: nm(l.speed), c: COL[i], pts: l.pts.map(p => [p.pd, p.P]) })), refs: [{ y: S.p.op.power_rated, name: `電動機 ${num(S.p.op.power_rated)} kW` }], marks: [{ x: S.p.op.pd, y: r.P, name: '運転点' }] }));
    else { c('風量と軸動力', '', line({ x: '風量 m³/min', y: '軸動力 kW', series: S1('P'), marks: [{ x: q0, y: r.P, name: '運転点' }] })); c('風量と効率', '', line({ x: '風量 m³/min', y: '効率 %', series: sw.lines.map((l, i) => ({ name: nm(l.speed), c: COL[i], pts: l.pts.map(p => [p.q, p.eta * 100]).sort((a, b) => a[0] - b[0]) })), marks: [{ x: q0, y: r.eta * 100, name: '運転点' }] })); }
  }
  if (r.pv) c('歯溝の圧力変化', '横軸は歯溝容積です。右から左へ圧縮が進みます。', line({ x: '容積 cm³', y: '圧力 MPa(abs)', y0: 0, series: [{ name: '歯溝内圧力', pts: r.pv.V.map((v, i) => [v > 50 ? v : v, r.pv.p[i]]) }], refs: [{ y: S.p.op.pd, name: '吐出圧力' }, { y: S.p.op.ps, name: '吸込圧力' }] }));
  if (r.wave) {
    r.wave.forEach((w, i) => c(`${i + 1}段 p-V 線図`, '', line({ x: '容積 L', y: '圧力 MPa(abs)', y0: 0, series: [{ name: 'ヘッド側', pts: w.V.map((v, j) => [v, w.p_he[j]]) }, { name: 'クランク側', pts: w.V_ce.map((v, j) => [v, w.p_ce[j]]) }], refs: [{ y: r.stages[i].p2, name: '吐出' }, { y: r.stages[i].p1, name: '吸込' }] })));
    c('ロッド荷重', '正が引張、負が圧縮です。符号が入れ替わることを確認します。', line({ x: 'クランク角 °', y: '荷重 kN', x0: 0, x1: 360, series: r.wave.map((w, i) => ({ name: `${i + 1}段 合成`, pts: w.th.map((t, j) => [t, w.F[j]]) })), refs: [{ y: 0, name: '' }, { y: S.p.op.rod_allow || 60, name: '許容' }] }));
    c('クランク軸トルク', `変動比（最大/平均） ${num(r.torque_ratio)}`, line({ x: 'クランク角 °', y: 'トルク N·m', x0: 0, x1: 360, series: [{ name: 'トルク', pts: r.tq.th.map((t, j) => [t, r.tq.t[j]]) }], refs: [{ y: r.torque, name: '平均' }] }));
  }
  return h('div', null, o);
}
export default {
  enter(ctx) { sweep(ctx); coolers(ctx); anim(ctx); ctx.legend(h('div.legend', { style: { top: 'auto', bottom: '10px' } }, [['#2f7fe0', '吸込'], ['#e0a020', '圧縮中'], ['#e5532d', '吐出'], ['#12a386', '送出・冷却後']].map(([c, t]) => h('div', null, h('span', { style: { display: 'inline-block', width: '9px', height: '9px', borderRadius: '5px', background: c, marginRight: '6px' } }), t)))); ctx.hint('動きは流れの向きと運動を示すもので、速さは実時間ではありません'); },
  leave() { S.view && (S.view.xray = false); },
  changed(ctx, why) { if (why === 'edit') { sweep(ctx); coolers(ctx); anim(ctx); } },
  select(ctx) { ctx.V?.style(); },
  render(box, ctx) {
    const p = S.p, r = p.results.perf, op = p.op;
    const set = k => async e => { const v = e.target.type === 'checkbox' ? e.target.checked : e.target.value; if (!await edit({ op: { [k]: v } })) { e.target.classList.add('err'); } };
    const cond = h('div.card', null, h('h3', null, '運転条件'), h('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(215px,1fr))', gap: '6px 16px' } },
      h('label', { style: { display: 'grid', gridTemplateColumns: '1fr 1.5fr', gap: '6px', alignItems: 'center' } }, 'ガス', h('select', { 'data-k': 'op.gas', onchange: set('gas') }, Object.entries(S.meta.gases).map(([k, n]) => h('option', { value: k, selected: k === op.gas }, n)))),
      F.filter(f => !f[4] || f[4].includes(p.kind)).map(([k, n, u, t]) => h('label', { title: t || '', style: { display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 84px 62px', gap: '5px', alignItems: 'center' } }, n, h('input', { 'data-k': 'op.' + k, inputmode: 'decimal', value: op[k] ?? '', onchange: set(k), style: { textAlign: 'right' } }), h('span.small.mut', null, u === '-' ? '' : u))),
      p.kind === 'screw' && h('label.chk', null, h('input', { type: 'checkbox', checked: !!op.oil, onchange: set('oil') }), '油冷式')),
      h('details', { open: !!(op.cal_q || op.cal_p), style: { marginTop: '8px' } }, h('summary', null, '実測値で補正する'), h('div.note', null, '試運転や既設機の実測値を入れると、計算を実機に合わせる係数を求めます。同じ機種の別条件の推定に有効です。'), cal(r, op)));
    if (S.perfErr && (!r || r.stale)) { fill(box, h('div.note.ng', null, '計算できません: ' + S.perfErr), cond); return; }
    if (!r) { fill(box, h('p.empty', null, h('span.spin'), ' 計算しています…'), cond); return; }
    const ng = r.checks.filter(c => c.state === 'ng'), mg = r.margin * 100;
    const K = (t, v, u, s) => h('div.kpi', null, h('span', null, t), h('b', null, v, h('small', null, u)), s);
    const body = tab === 'main' ? [
      h('div.kpis', null, K('吐出風量（吸込状態）', num(r.q_at_pd ?? r.q), 'm³/min', tag(mg < 0 ? 'ng' : mg < 3 ? 'warn' : 'ok', `要求に対し ${mg >= 0 ? '+' : ''}${mg.toFixed(1)}%`)), K('標準状態', num(r.q_n, 0), 'Nm³/h'), K('軸動力', num(r.P, 1), 'kW'), K('比動力', num(r.sp, 3), 'kW/(m³/min)'), K('効率', pct(r.eta), '断熱'), K('吐出温度', num(r.T2, 1), '℃')),
      h('div.card', null, h('h3', null, '判定', ng.length ? tag('ng', `✕ ${ng.length} 件が基準外`) : tag('ok', '✓ すべて基準内')), table(['項目', '>計算値', '>基準', '判定'], r.checks.map(c => [h('span', { title: c.tip }, c.name), `${num(c.val)} ${c.unit === '-' ? '' : c.unit}`, c.lim, stag(c.state)])), h('p.small.mut', { style: { marginTop: '6px' } }, '項目名にカーソルを合わせると基準の考え方が出ます。')),
      h('div.card', null, h('h3', null, '配管・ノズル流速'), table(['場所', '呼び径', '>流速 m/s', '>目安', '判定'], r.velocities.map(v => [v.name, v.dn + 'A', num(v.v, 1), '≦ ' + v.lim, stag(v.state)]))),
      h('div.card', null, h('h3', null, '据付条件'), table(['項目', '>値'], [...(r.coolers || [r.cooler]).flatMap(c => { const t = r.coolers ? `（${c.stage}段の後）` : ''; return [[`冷却器の熱量${t}`, num(c.Q, 0) + ' kW'], [`冷却水量（温度差 10℃）${t}`, num(c.water, 1) + ' m³/h']]; }), ['機械室への放熱', num(r.vent.heat, 1) + ' kW'], [`必要換気量（室温上昇 ${num(r.vent.dt, 0)}℃）`, num(r.vent.q, 0) + ' m³/min'], ['軸トルク', num(r.torque, 0) + ' N·m']])),
      coolerCards(),
      r.stages && h('div.card', null, h('h3', null, '段ごとの結果'), stages(r)),
      r.assumed && h('div.card', { 'data-k': 'assumed' }, h('h3', null, '計算に使った寸法 ', tag('na', '仮定を含む')), table(['項目', ...r.assumed.map(a => `>${a['段']}段`)], Object.keys(r.assumed[0]).filter(k => k !== '段').map(k => [k, ...r.assumed.map(a => k === '回転数の比' ? num(a[k], 3) : num(a[k], 1) + ' mm')])), h('p.small.mut', null, '圧縮機本体は外形の型のため、外形に表れない寸法は「モデル」の「性能」の欄の比率と代表比率から決めています。銘板や図面で分かる値に直すと、計算が実機に近づきます。'))] : charts(r);
    fill(box, h('div.tabs', null, [['main', '結果'], ['ch', '線図']].map(([k, t]) => h('button', { cls: tab === k ? 'on' : '', onclick: () => { tab = k; ctx.render(); } }, t))), r.stale && !S.perfErr ? h('div.note.warn', null, h('span.spin'), ' 変更を反映しています…') : null, tab === 'main' && cond, body, h('p.small.mut', null, `形状と一般的な損失係数による推定です（物性: ${r.gas_src === 'CoolProp' ? '実在気体' : '理想気体'}）。絶対値の判断には実測値での補正が必要です。`));
  },
};
function cal(r, op) {
  const a = h('input', { inputmode: 'decimal', style: { width: '80px' }, 'aria-label': '実測風量' }), b = h('input', { inputmode: 'decimal', style: { width: '80px' }, 'aria-label': '実測軸動力' });
  return h('div.row', null, '実測風量', a, 'm³/min', '実測軸動力', b, 'kW', btn('係数を求めて適用', () => { if (!r) return; const o = {}; if (+a.value > 0) o.cal_q = +(a.value / (r.q / (op.cal_q || 1))).toFixed(4); if (+b.value > 0) o.cal_p = +(b.value / (r.P / (op.cal_p || 1))).toFixed(4); if (Object.keys(o).length) edit({ op: o, label: '実測値で補正' }); }, { cls: 'sm' }), (op.cal_q || op.cal_p) && [tag('ok', `風量 ×${num(op.cal_q || 1, 3)}　動力 ×${num(op.cal_p || 1, 3)}`), btn('補正をやめる', () => edit({ op: { cal_q: null, cal_p: null }, label: '補正を解除' }), { cls: 'sm' })]);
}
function stages(r) {
  const T = r.kind === 'turbo', R = T ? [['圧力比', s => num(s.pr)], ['吐出圧力 MPa', s => num(s.p2, 3)], ['吐出温度 ℃', s => num(s.T2 - 273.15, 1)], ['効率（ポリトロープ）', s => pct(s.eta_p)], ['羽根車周速 m/s', s => num(s.U2, 0)], ['入口相対マッハ数', s => num(s.M1rel)], ['減速比 W2/W1', s => num(s.W2W1)], ['比速度', s => num(s.Ns)]] : [['吸込→吐出 MPa', s => `${num(s.p1, 3)} → ${num(s.p2, 3)}`], ['圧力比', s => num(s.ratio)], ['体積効率', s => pct(s.ev)], ['動力 kW', s => num(s.P, 1)], ['吐出温度 ℃', s => num(s.T2, 1)], ['ロッド荷重 kN（引張/圧縮）', s => `${num(s.rod_max, 1)} / ${num(s.rod_min, 1)}`], ['荷重の反転', s => s.reversal ? 'あり' : 'なし']];
  return table(['項目', ...r.stages.map((_, i) => `>${i + 1}段`)], R.map(([n, f]) => [n, ...r.stages.map(f)]));
}
