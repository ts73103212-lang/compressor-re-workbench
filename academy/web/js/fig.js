// 技術の図: 測定器の目盛、管理図、溶接の断面、製作図など。すべて SVG の文字列を返す
import { esc } from './ui.js';
import { DWG_S } from './fig-small.js';
import { DWG_B } from './fig-big.js';
const INK = '#12303a', SUB = '#5b7680', TEAL = '#0f6073', PALE = '#dbe9e9', SHU = '#cf3b2b', LAMP = '#ffcf70', STEEL = '#b9c7ca', DARK = '#7d9298';
const svg = (w, h, b, alt, cls = '') => `<svg class="fig ${cls}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(alt)}" font-family="inherit">${b}</svg>`;
const T = (x, y, t, o = {}) => `<text x="${x}" y="${y}" font-size="${o.s || 13}" fill="${o.f || INK}" text-anchor="${o.a || 'start'}" ${o.b ? 'font-weight="700"' : ''} ${o.r ? `transform="rotate(${o.r} ${x} ${y})"` : ''}>${esc(t)}</text>`;
const L = (x1, y1, x2, y2, c = INK, w = 1, d) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-width="${w}" ${d ? `stroke-dasharray="${d}"` : ''}/>`;
const R = (x, y, w, h, f, o = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${f}" ${o}/>`;
const P = (d, f = 'none', s = 'none', w = 1, o = '') => `<path d="${d}" fill="${f}" stroke="${s}" stroke-width="${w}" ${o}/>`;
const C = (x, y, r, f = 'none', s = 'none', w = 1) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" stroke="${s}" stroke-width="${w}"/>`;
const arrow = (x1, y1, x2, y2, c = INK, w = 1.4) => { const a = Math.atan2(y2 - y1, x2 - x1), h = 7; return L(x1, y1, x2, y2, c, w) + P(`M${x2} ${y2}L${x2 - h * Math.cos(a - .4)} ${y2 - h * Math.sin(a - .4)}L${x2 - h * Math.cos(a + .4)} ${y2 - h * Math.sin(a + .4)}Z`, c); };
const wrap = (t, n) => { const o = []; let s = ''; for (const c of String(t)) { s += c; if (s.length >= n) { o.push(s); s = ''; } } if (s) o.push(s); return o; };

// ---- 測定器 ----
function mic(f) {
  const v = f.v, base0 = Math.floor(v / 25) * 25, s = v - base0, k = 13, x0 = 40, from = Math.max(0, Math.floor(s) - 11), X = m => x0 + (m - from) * k, e = X(s), mid = 95, dv = ((s % .5) * 100 + 1e-6), gap = 11; let b = '';
  b += R(0, 58, e + 2, 74, '#e9eeee') + R(0, 58, e + 2, 10, '#ffffff') + R(0, 122, e + 2, 10, '#b9c7ca') + L(0, mid, e, mid, INK, 1.6);
  for (let m = from; m <= s + .001; m++) { b += L(X(m), mid, X(m), mid - (m % 5 ? 14 : 20), INK, 1.4); if (m % 5 === 0) b += T(X(m), mid - 24, m, { a: 'middle', s: 14, b: 1 }); if (m + .5 <= s + .001) b += L(X(m + .5), mid, X(m + .5), mid + 13, INK, 1.4); }
  b += P(`M${e} 40L${e + 34} 26H360V164H${e + 34}L${e} 150Z`, '#c9d4d6') + P(`M${e} 40L${e + 34} 26H360V40H${e + 34}L${e} 52Z`, '#eef2f2') + P(`M${e + 34} 26V164`, 'none', DARK, 1);
  for (let i = -5; i <= 55; i++) { const y = mid + (dv - i) * gap; if (y < 45 || y > 145) continue; const n = ((i % 50) + 50) % 50; b += L(e, y, e + (n % 5 ? 14 : 24), y, INK, 1.3); if (n % 5 === 0) b += T(e + 38, y + 5, n, { s: 14, b: 1 }); }
  return svg(360, 190, b + T(8, 180, `外側マイクロメータ　測定範囲 ${base0}〜${base0 + 25} mm`, { f: SUB }) + T(352, 180, '目量 0.01', { a: 'end', f: SUB }), '外側マイクロメータの目盛');
}
function caliper(f) {
  const v = f.v, k = 8, a = Math.floor(v) - 1, X = m => 14 + (m - a) * k; let b = R(0, 22, 360, 56, '#e9eeee') + R(0, 22, 360, 6, '#fff');
  for (let m = a; m <= a + 43; m++) { if (m < 0) continue; const h = m % 10 === 0 ? 26 : m % 5 === 0 ? 20 : 13; b += L(X(m), 78, X(m), 78 - h, INK, 1); if (m % 10 === 0) b += T(X(m), 47, m, { a: 'middle', s: 14, b: 1 }); }
  b += R(X(v) - 8, 78, 39 * k + 18, 48, '#cbd6d8') + L(0, 78, 360, 78, DARK, .8);
  for (let i = 0; i <= 20; i++) { const x = X(v) + i * 1.95 * k; b += L(x, 78, x, 78 + (i % 2 ? 11 : 18), INK, 1); if (i % 2 === 0) b += T(x, 112, i / 2, { a: 'middle', s: 13, b: 1 }); }
  return svg(360, 158, b + T(8, 148, 'ノギス　本尺の 1 目盛 1 mm', { f: SUB }) + T(352, 148, '最小読取 0.05', { a: 'end', f: SUB }), 'ノギスの目盛', 'wide');
}
function dial(f) {
  const v = f.v, cx = 120, cy = 120; let b = C(cx, cy, 112, '#5e7076') + C(cx, cy, 104, '#f7f9f9') + C(cx, cy, 104, 'none', '#fff', 2);
  for (let i = 0; i < 100; i++) { const a = i * 3.6 * Math.PI / 180, r1 = 98, r2 = i % 10 === 0 ? 82 : i % 5 === 0 ? 87 : 91; b += L(cx + r1 * Math.sin(a), cy - r1 * Math.cos(a), cx + r2 * Math.sin(a), cy - r2 * Math.cos(a), INK, i % 10 ? 1 : 2); if (i % 10 === 0) b += T(cx + 70 * Math.sin(a), cy - 70 * Math.cos(a) + 5, i, { a: 'middle', s: 14, b: 1 }); }
  const a = (v % 1) * 2 * Math.PI, sx = cx, sy = cy + 36, sa = v * Math.PI / 5; b += C(sx, sy, 17, '#eef2f2', DARK) + L(sx, sy, sx + 13 * Math.sin(sa), sy - 13 * Math.cos(sa), INK, 2) + T(sx + 21, sy + 5, 'mm', { s: 11, f: SUB });
  b += L(cx - 20 * Math.sin(a), cy + 20 * Math.cos(a), cx + 90 * Math.sin(a), cy - 90 * Math.cos(a), SHU, 3) + C(cx, cy, 6, INK);
  return svg(240, 262, b + T(cx, 254, 'ダイヤルゲージ　1 目盛 0.01 mm', { a: 'middle', f: SUB }), 'ダイヤルゲージの目盛', 'small');
}

// ---- 品質管理 ----
function control(f) {
  const d = f.data, hi = Math.max(f.ucl, ...d), lo = Math.min(f.lcl, ...d), p = (hi - lo) * .12, Y = v => 20 + (hi + p - v) / (hi - lo + 2 * p) * 140, X = i => 24 + i * (270 / Math.max(1, d.length - 1)); let b = R(16, 14, 286, 152, '#f5f9f9');
  for (const [v, t, c] of [[f.ucl, '上方管理限界', SHU], [f.cl, '中心線', TEAL], [f.lcl, '下方管理限界', SHU]]) b += L(16, Y(v), 302, Y(v), c, 1.3, v === f.cl ? '' : '6 4') + T(306, Y(v) + 4, t.replace('管理限界', ''), { s: 12, f: c });
  b += P('M' + d.map((v, i) => `${X(i)} ${Y(v)}`).join('L'), 'none', INK, 1.8); d.forEach((v, i) => { const o = v > f.ucl || v < f.lcl; b += o ? C(X(i), Y(v), 7, '#fff', SHU, 2.5) + C(X(i), Y(v), 3, SHU) : C(X(i), Y(v), 3.6, INK); });
  return svg(360, 190, b + T(16, 184, '時間の順 →', { f: SUB, s: 12 }), '管理図');
}
function hist(f) {
  const m = Math.max(...f.bins), w = 300 / f.bins.length; let b = ''; f.bins.forEach((n, i) => { const x0 = i / f.bins.length, x1 = (i + 1) / f.bins.length, out = (f.lsl != null && x0 < f.lsl - .001) || (f.usl != null && x1 > f.usl + .001), h = n / m * 120; b += R(30 + i * w + 1, 150 - h, w - 2, h, out ? SHU : '#5f9aa6'); });
  for (const [v, t] of [[f.lsl, '下限規格'], [f.usl, '上限規格']]) if (v != null) b += L(30 + v * 300, 18, 30 + v * 300, 154, INK, 2) + T(Math.min(334, Math.max(26, 30 + v * 300)), 13, t, { a: 'middle', s: 12, b: 1 });
  return svg(360, 172, b + L(30, 150, 330, 150, INK, 1.4) + T(180, 168, '測定値', { a: 'middle', f: SUB, s: 12 }), 'ヒストグラム');
}
function bars(f) {
  const m = Math.max(...f.rows.map(r => Math.abs(r[1])), f.mark || 0) || 1; let b = ''; f.rows.forEach((r, i) => { const y = 12 + i * 44, w = Math.max(3, Math.abs(r[1]) / m * 330); b += T(12, y + 10, r[0], { s: 13 }) + T(348, y + 10, r[2] ?? r[1], { a: 'end', s: 14, b: 1 }) + R(12, y + 17, 336, 12, '#e6eeee', 'rx="2"') + R(12, y + 17, w, 12, i === f.hot ? SHU : TEAL, 'rx="2"'); });
  if (f.mark) { const x = 12 + f.mark / m * 330; b += L(x, 24, x, 8 + f.rows.length * 44, SHU, 1.6, '4 3'); }
  return svg(360, 14 + f.rows.length * 44, b, f.rows.map(r => `${r[0]} ${r[2] ?? r[1]}`).join('、'));
}
function flow(f) {
  let y = 6, b = ''; f.steps.forEach((s, i) => { const l = wrap(s, 21), h = 18 + l.length * 18, hot = f.hot === i; b += R(44, y, 308, h, hot ? '#fff1ef' : '#eef5f5', `rx="4" stroke="${hot ? SHU : '#c3d6d8'}" stroke-width="${hot ? 2 : 1}"`) + C(22, y + h / 2, 13, hot ? SHU : TEAL) + T(22, y + h / 2 + 5, i + 1, { a: 'middle', s: 14, f: '#fff', b: 1 }); l.forEach((t, k) => { b += T(56, y + 22 + k * 18, t, { s: 14, b: hot }); }); if (i < f.steps.length - 1) b += L(22, y + h / 2 + 14, 22, y + h + 18, '#9db8bc', 2); y += h + 9; });
  return svg(360, y, b, f.steps.join('、次に '));
}
const table = f => `<table class="figt"><thead><tr>${f.head.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${f.rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;

// ---- 溶接・検査・材料 ----
const DEF = { crack: '割れ', lof: '融合不良', ip: '溶込み不良', slag: 'スラグ巻込み', porosity: 'ブローホール', undercut: 'アンダカット', overlap: 'オーバラップ' };
function weld(f) {
  const d = f.d || [], fil = f.t === 'fillet'; let b = '', M = {};
  if (fil) { b += R(20, 130, 320, 34, STEEL) + R(150, 20, 36, 110, STEEL) + P('M186 76Q196 116 240 130H186Z', '#e8a25a') + P('M186 66Q204 122 252 130', 'none', '#e6c39b', 5); M = { crack: [P('M196 118L204 122L202 127L210 129', 'none', SHU, 2.6), 206, 122], lof: [P('M187 82V112', 'none', SHU, 3.4), 187, 96], ip: [P('M184 124L190 134L196 131', 'none', SHU, 4), 188, 130], slag: [P('M202 112l12 4-4 6-11-3z', SHU), 208, 117], porosity: [C(206, 118, 4, '#fff', SHU, 2) + C(217, 124, 3, '#fff', SHU, 2), 211, 121], undercut: [P('M186 66q-8 7 0 14', SHU), 183, 73], overlap: [P('M238 126q14-3 18 4z', SHU), 248, 127] }; }
  else { b += P('M10 70H140L166 130H10Z', STEEL) + P('M350 70H220L194 130H350Z', STEEL) + P('M140 70L166 130H194L220 70Z', '#e8a25a') + P('M132 71Q180 46 228 71Z', '#f0b777') + P('M164 129Q180 141 196 129Z', '#f0b777') + P('M150 92Q180 106 210 92M157 110Q180 121 203 110', 'none', '#c67f38', 1.2) + P('M126 70L154 134M234 70L206 134', 'none', '#8aa0a5', 1.2, 'stroke-dasharray="3 4"'); M = { crack: [P('M182 58L178 72L184 84L179 98', 'none', SHU, 2.6), 181, 78], lof: [P('M146 83L156 107', 'none', SHU, 3.6), 151, 95], ip: [P('M172 126L180 132L188 126', 'none', SHU, 4.5), 180, 128], slag: [P('M192 94l16-4-3 8-14 3z', SHU), 200, 95], porosity: [C(196, 82, 4.5, '#fff', SHU, 2) + C(207, 78, 3.4, '#fff', SHU, 2) + C(200, 72, 3, '#fff', SHU, 2), 201, 77], undercut: [P('M124 70q8 11 15 0z', '#fff', SHU, 2), 131, 74], overlap: [P('M228 71q14-9 22 0z', SHU), 240, 68] }; }
  const up = [], dn = []; d.forEach((k, i) => (i % 2 ? dn : up).push(k)); const lab = (l, y, ty) => l.forEach((k, i) => { const m = M[k]; if (!m) return; const x = 360 * (i + 1) / (l.length + 1); b += m[0] + L(m[1], m[2], x, y, SHU, 1) + T(x, ty, DEF[k], { a: 'middle', b: 1, f: '#a22a1c', s: 14 }); }); lab(up, 24, 18); lab(dn, 172, 188);
  return svg(360, 196, b + (d.length ? '' : T(180, 188, fil ? 'すみ肉溶接の断面' : '突合せ溶接の断面', { a: 'middle', f: SUB })), '溶接の断面 ' + d.map(k => DEF[k]).join('、'));
}
function ndt(f) {
  const m = f.m, d = f.d || 'surface'; let b = R(30, 70, 300, 80, STEEL); const cr = d === 'surface' ? P('M180 70l-3 14 5 10-3 12', 'none', INK, 3) : d === 'planar' ? L(140, 112, 226, 108, INK, 3) : C(180, 112, 9, '#fff', INK, 2.5);
  const t = { PT: '赤い液がしみ込み、現像剤の上ににじみ出る', MT: '磁力線がきずで漏れ、磁粉が集まる', UT: '超音波がきずで跳ね返り、早く戻る', RT: '薄い所ほど、フィルムが黒く写る' }[m];
  if (m === 'PT') b += R(110, 62, 140, 8, '#fff', `stroke="${DARK}"`) + cr + (d === 'surface' ? P('M168 62q12-10 26 0z', SHU) + P('M180 70l-3 14 5 10-3 12', 'none', SHU, 2) : T(180, 52, '表面に出ていないので写らない', { a: 'middle', f: SHU, b: 1 }));
  if (m === 'MT') { for (const y of [88, 104, 120, 136]) b += P(d === 'surface' && y < 110 ? `M34 ${y}H150Q180 ${y + (y < 100 ? -34 : 16)} 210 ${y}H326` : `M34 ${y}H326`, 'none', TEAL, 1.4); b += cr + (d === 'surface' ? [168, 174, 180, 186, 192].map(x => C(x, 65, 3, INK)).join('') : T(180, 52, '表面から深いきずは、見つけにくい', { a: 'middle', f: SHU, b: 1 })); }
  if (m === 'UT') { b += R(150, 48, 60, 22, TEAL, 'rx="3"') + cr; const y = d === 'surface' ? 150 : 106; b += arrow(172, 72, 172, y - 2, SHU, 2) + arrow(188, y - 2, 188, 73, SHU, 2) + (d === 'surface' ? '' : arrow(240, 72, 240, 148, SUB) + arrow(252, 148, 252, 73, SUB)); }
  if (m === 'RT') { b += C(180, 18, 7, SHU); for (const x of [60, 120, 180, 240, 300]) b += L(180, 26, x, 152, '#e2a49c', 1.2, '4 3'); b += cr + R(30, 156, 300, 9, '#2b3b40') + (d === 'planar' ? T(180, 184, '線と直角の面状のきずは、写りにくい', { a: 'middle', f: SHU, b: 1 }) : R(168, 156, 24, 9, '#000')); }
  return svg(360, 206, b + T(180, 201, d === 'planar' && m === 'RT' ? '' : t, { a: 'middle', f: SUB }), t);
}
function cast(f) {
  const r = f.riser; let b = R(30, 40, 300, 140, '#d9b98a', 'rx="3"') + P('M80 80H280V150H80Z', '#b7c6ca') + R(150, r ? 20 : 78, 60, r ? 62 : 4, r ? '#b7c6ca' : '#d9b98a') + P(r ? 'M166 24Q180 58 194 24Z' : 'M162 96l14-7 12 9 10-4-6 14 9 8-16 2-8 8-6-12-12-2 7-8z', '#fff', SHU, 2);
  return svg(360, 200, b + T(r ? 222 : 180, r ? 36 : 142, r ? '引け巣は、押湯の中へ' : '引け巣が、製品の厚い所に残る', { a: r ? 'start' : 'middle', b: 1, f: '#a22a1c' }) + T(180, 144, r ? '製品は健全' : '', { a: 'middle' }) + T(36, 194, '砂型', { f: SUB, s: 12 }) + T(324, 194, r ? '押湯あり：最後に固まる所を製品の外に作る' : '押湯なし：厚い所が最後に固まる', { a: 'end', f: SUB, s: 12 }), '鋳物の引け巣');
}
function grain() {
  let b = P('M20 50H70V90H110V130H20Z', STEEL) + P('M200 50H250V90H290V130H200Z', STEEL); for (let i = 0; i < 7; i++) b += L(20, 56 + i * 11, i < 4 ? 70 : 110, 56 + i * 11, INK, 1); for (let i = 0; i < 7; i++) { const x = 206 + i * 7; b += P(`M${x} 50V${86 - i * 2}Q${x} ${128 - i * 5} ${x + 20} ${128 - i * 5}H290`, 'none', INK, 1); }
  return svg(360, 172, b + T(65, 30, '棒から削り出し', { a: 'middle', b: 1 }) + T(245, 30, '鍛造', { a: 'middle', b: 1 }) + T(65, 156, '流れが角で切れる', { a: 'middle', f: SHU }) + T(245, 156, '流れが形に沿う', { a: 'middle', f: TEAL }), '鍛流線の比較');
}
function ss() {
  return svg(360, 214, L(40, 180, 340, 180) + L(40, 20, 40, 180) + P('M40 180L92 74Q98 66 108 70Q190 22 246 40Q290 54 306 84', 'none', TEAL, 3) + C(93, 72, 5, SHU) + C(222, 36, 5, SHU) + C(306, 84, 5, INK) + T(104, 92, '降伏点（耐力）', { b: 1 }) + T(214, 26, '引張強さ', { b: 1, a: 'middle' }) + T(300, 104, '破断', { a: 'end' }) + T(70, 150, '弾性', { f: SUB, s: 12 }) + T(180, 150, '塑性（元に戻らない）', { f: SUB, s: 12 }) + T(340, 198, '伸び →', { a: 'end', f: SUB }) + T(34, 16, '力', { f: SUB, a: 'middle' }), '応力ひずみ線図');
}
function temp(f) {
  const p = f.part ?? 32, g = f.gauge ?? 20, k = Math.max(-24, Math.min(40, (p - 20) * 2)); const th = (x, t, n) => R(x - 7, 20, 14, 90, '#fff', `rx="7" stroke="${INK}"`) + C(x, 114, 13, t > 26 ? SHU : TEAL) + R(x - 3.5, 106 - Math.min(78, t * 1.9), 7, Math.min(78, t * 1.9) + 6, t > 26 ? SHU : TEAL) + T(x, 144, `${t}℃`, { a: 'middle', b: 1, s: 15 }) + T(x, 161, n, { a: 'middle', f: SUB });
  return svg(360, 170, th(42, p, '部品') + R(92, 34, 180 + k, 34, p > 26 ? '#e9a48f' : '#a9ccd2', 'rx="2"') + L(272, 26, 272, 128, INK, 1.4, '4 3') + R(92, 88, 180, 26, STEEL, 'rx="2"') + T(182, 56, '今の長さ', { a: 'middle' }) + T(182, 106, '20℃での長さ', { a: 'middle' }) + (k > 0 ? T(180, 134, '伸びた分だけ、大きく測れる', { a: 'middle', f: '#a22a1c', b: 1 }) : '') + th(334, g, '測定器'), `部品 ${p}℃ 測定器 ${g}℃`);
}
function label(f) {
  const o = f.state === 'over'; return svg(300, 150, R(6, 6, 288, 138, '#fff', `rx="6" stroke="${o ? SHU : TEAL}" stroke-width="5"`) + R(6, 6, 288, 36, o ? SHU : TEAL, 'rx="6"') + T(150, 31, '校正済', { a: 'middle', f: '#fff', b: 1, s: 18 }) + T(24, 72, '管理番号', { f: SUB }) + T(276, 72, f.id, { a: 'end', b: 1, s: 17 }) + L(24, 84, 276, 84, STEEL) + T(24, 114, '有効期限', { f: SUB }) + T(276, 116, f.due, { a: 'end', b: 1, s: 22, f: o ? SHU : INK }), `校正ラベル ${f.id} 期限 ${f.due}`, 'small');
}
const GT = { 位置度: '<circle r="9" fill="none"/><path d="M-13 0H13M0 -13V13"/>', 直角度: '<path d="M-11 10H11M0 10V-11"/>', 振れ: '<path d="M-9 10L9 -10M9 -10l-8 3M9 -10l-2 8"/>', 同軸度: '<circle r="10" fill="none"/><circle r="5" fill="none"/>', 平面度: '<path d="M-12 7L-5 -7H12L5 7Z" fill="none"/>', 平行度: '<path d="M-8 10L0 -10M0 10L8 -10"/>', 真円度: '<circle r="9" fill="none"/>', 円筒度: '<circle r="6" fill="none"/><path d="M-12 10L-4 -10M4 10L12 -10"/>' };
function frame(f) {
  const cells = [null, f.tol + (f.mm ? '' : ''), ...(f.ref || [])], ws = [52, f.mm ? 104 : 84, ...(f.ref || []).map(() => 44)], W = ws.reduce((a, b) => a + b), x0 = (360 - W) / 2; let x = x0, b = ''; cells.forEach((c, i) => { b += R(x, 34, ws[i], 48, '#fff', `stroke="${INK}" stroke-width="2"`); if (!i) b += `<g transform="translate(${x + 26} 58)" stroke="${INK}" stroke-width="2.2" fill="none">${GT[f.sym] || ''}</g>`; else b += T(x + ws[i] / 2 - (i === 1 && f.mm ? 14 : 0), 65, c, { a: 'middle', s: 20, b: 1 }) + (i === 1 && f.mm ? C(x + ws[i] - 21, 58, 12, '#fff', INK, 1.8) + T(x + ws[i] - 21, 64, 'M', { a: 'middle', s: 15, b: 1 }) : ''); x += ws[i]; });
  return svg(360, 116, b + T(x0 + 26, 104, f.sym, { a: 'middle', f: TEAL, b: 1 }) + T(x0 + 52 + ws[1] / 2, 104, '許す幅', { a: 'middle', f: SUB }) + (f.ref?.length ? T(x0 + 52 + ws[1] + f.ref.length * 22, 104, '基準（順番に）', { a: 'middle', f: SUB }) : ''), `幾何公差 ${f.sym} ${f.tol} 基準 ${(f.ref || []).join('、')}`);
}

// ---- 案件用: 製作図・記録 ----
const dimH = (x1, x2, y, t, o = {}) => L(x1, o.from ?? y - 24, x1, y + 4, SUB, .7) + L(x2, o.from ?? y - 24, x2, y + 4, SUB, .7) + arrow((x1 + x2) / 2, y, x1, y, INK, .9) + arrow((x1 + x2) / 2, y, x2, y, INK, .9) + `<rect x="${(x1 + x2) / 2 - t.length * 4.2 - 3}" y="${y - 8}" width="${t.length * 8.4 + 6}" height="16" fill="#fff"/>` + T((x1 + x2) / 2, y + 5, t, { a: 'middle', s: 13 });
const box = (w, h, no, name) => R(1, 1, w - 2, h - 2, '#fff', `stroke="${INK}" stroke-width="1.4"`) + R(w - 172, h - 40, 171, 39, '#fff', `stroke="${INK}"`) + T(w - 164, h - 23, name, { s: 13, b: 1 }) + T(w - 164, h - 8, no, { s: 12, f: SUB }) + T(w - 8, h - 8, '教育用', { s: 12, f: SHU, a: 'end', b: 1 });
const DWG = {
  'dwg-rod': () => svg(360, 230, box(360, 230, 'KQA-ROD-01', 'ピストンロッド') + L(18, 92, 342, 92, SHU, .8, '14 3 3 3') + R(30, 76, 44, 32, '#eef4f4', `stroke="${INK}" stroke-width="1.6"`) + R(74, 70, 210, 44, '#eef4f4', `stroke="${INK}" stroke-width="1.6"`) + R(284, 78, 46, 28, '#eef4f4', `stroke="${INK}" stroke-width="1.6"`) + [[104, 'A'], [179, 'B'], [254, 'C']].map(([x, t]) => L(x, 60, x, 124, TEAL, 1.4, '4 3') + C(x, 49, 10, TEAL) + T(x, 54, t, { a: 'middle', f: '#fff', b: 1 })).join('') + T(179, 28, 'φ70 −0.030/−0.060（3か所）', { a: 'middle', b: 1, s: 14 }) + dimH(30, 330, 152, '1010 ±0.5', { from: 118 }) + R(18, 170, 28, 22, '#fff', `stroke="${INK}"`) + `<g transform="translate(32 181) scale(.7)" stroke="${INK}" stroke-width="2.4" fill="none">${GT.振れ}</g>` + R(46, 170, 46, 22, '#fff', `stroke="${INK}"`) + T(69, 186, '0.05', { a: 'middle' }) + R(92, 170, 40, 22, '#fff', `stroke="${INK}"`) + T(112, 186, 'D-E', { a: 'middle' }) + T(18, 214, '摺動部 Ra 0.4', { s: 12 }), 'ピストンロッドの製作図', 'dwg'),
  'dwg-impeller': () => svg(360, 270, box(360, 270, 'KQA-IMP-02', 'インペラ') + L(180, 18, 180, 204, SHU, .8, '14 3 3 3') + P('M60 168H300V178H200V194H160V178H60Z', '#dfe9ea', INK, 1.6) + P('M60 168Q138 160 146 70H214Q222 160 300 168', '#eef4f4', INK, 1.6) + P('M60 154Q104 146 118 74H146Q138 160 60 168ZM300 154Q256 146 242 74H214Q222 160 300 168Z', '#c9dcde', INK, 1.4) + R(166, 70, 28, 124, '#fff', `stroke="${INK}" stroke-width="1.4"`) + dimH(60, 300, 216, 'φ360', { from: 182 }) + arrow(230, 42, 194, 82, INK, 1) + T(234, 42, 'φ52 H7', { b: 1 }) + arrow(66, 118, 108, 130, INK, 1) + T(14, 112, '羽根 17枚', { s: 13 }) + T(14, 34, '寸法は20℃での値', { s: 13, b: 1, f: '#a22a1c' }), 'インペラの製作図', 'dwg'),
  'dwg-vessel': () => svg(360, 340, box(360, 340, 'KQA-VES-07', '圧力容器') + L(170, 14, 170, 300, SHU, .8, '14 3 3 3') + P('M110 82Q110 44 170 44Q230 44 230 82V232Q230 268 170 268Q110 268 110 232Z', '#eef4f4', INK, 1.8) + L(110, 82, 230, 82, TEAL, 2.4) + L(110, 232, 230, 232, TEAL, 2.4) + L(136, 82, 136, 232, TEAL, 2.4) + R(74, 116, 36, 14, '#fff', `stroke="${INK}" stroke-width="1.5"`) + R(68, 110, 7, 26, '#fff', `stroke="${INK}" stroke-width="1.5"`) + R(160, 24, 20, 20, '#fff', `stroke="${INK}" stroke-width="1.5"`) + R(152, 17, 36, 7, '#fff', `stroke="${INK}" stroke-width="1.5"`) + R(230, 196, 30, 10, '#fff', `stroke="${INK}" stroke-width="1.5"`) + R(259, 190, 6, 22, '#fff', `stroke="${INK}" stroke-width="1.5"`) + C(184, 156, 21, '#fff', INK, 1.6) + P('M118 254L108 302M222 254L232 302', 'none', INK, 4) + T(40, 106, 'N1', { b: 1 }) + T(196, 26, 'N2', { b: 1 }) + T(272, 206, 'N3', { b: 1 }) + T(184, 161, '点検口', { a: 'middle', s: 12 }) + T(240, 78, '周 C1', { f: TEAL, b: 1 }) + T(240, 240, '周 C2', { f: TEAL, b: 1 }) + T(142, 104, '長手 L1', { f: TEAL, b: 1 }) + T(10, 24, '胴内径 700', { s: 13 }) + T(10, 42, '板厚 12', { s: 13 }) + T(10, 322, '溶接後熱処理：要', { s: 13, b: 1, f: '#a22a1c' }), '圧力容器の製作図', 'dwg'),
  'dwg-flange': () => { const cx = 104, cy = 112, h = Array.from({ length: 8 }, (_, i) => { const a = (i + .5) * Math.PI / 4; return C(cx + 74 * Math.cos(a), cy + 74 * Math.sin(a), 6.6, '#fff', INK, 1.3); }).join('');
    return svg(360, 290, box(360, 290, 'KQA-FLG-01', '穴あきフランジ') + C(cx, cy, 88, '#eef4f4', INK, 1.6) + C(cx, cy, 74, 'none', SHU, .8) + C(cx, cy, 61, 'none', INK, 1.1) + C(cx, cy, 42, '#fff', INK, 1.6) + h + L(cx - 98, cy, cx + 98, cy, SHU, .8, '14 3 3 3') + L(cx, cy - 98, cx, cy + 98, SHU, .8, '14 3 3 3')
      + P('M238 24H268V54H284V98H238Z', '#dfe9ea', INK, 1.5) + P('M238 126H284V170H268V200H238Z', '#dfe9ea', INK, 1.5) + L(238, 98, 238, 126, INK, 1) + L(284, 98, 284, 126, INK, 1) + R(238, 32, 30, 8, '#fff', `stroke="${INK}"`) + R(238, 184, 30, 8, '#fff', `stroke="${INK}"`) + L(228, 112, 296, 112, SHU, .8, '14 3 3 3')
      + T(300, 78, 'φ175', { b: 1, s: 13 }) + T(300, 94, '0/−0.040', { s: 12 }) + T(300, 116, 'φ120', { b: 1, s: 13 }) + T(300, 132, '+0.035/0', { s: 12 }) + dimH(238, 268, 218, '28', { from: 204 }) + T(14, 222, '穴 8-φ19 +0.5/0', { b: 1, s: 13 }) + T(14, 240, 'PCD 210 ±0.5', { b: 1, s: 13 }) + T(14, 258, '外径 φ250 ±1', { s: 13 }) + T(14, 276, '厚さ 28 ±0.3', { s: 13 }), '穴あきフランジの製作図', 'dwg'); },
  'dwg-plate': () => svg(360, 190, box(360, 190, 'KQA-PLT-01', '取付ベース用 長板') + R(24, 44, 312, 40, '#eef4f4', `stroke="${INK}" stroke-width="1.6"`) + L(14, 64, 346, 64, SHU, .8, '14 3 3 3') + dimH(24, 336, 108, '1200 ±3', { from: 88 }) + T(24, 32, '幅 150 ±1.5', { b: 1, s: 13 }) + T(150, 32, '厚さ 12 ±0.5', { b: 1, s: 13 }) + T(14, 144, '材質 SS400', { b: 1, s: 14, f: '#a22a1c' }) + T(14, 164, '反り 3 以下（全長で）', { s: 13 }) + T(14, 182, '1 枚ごとに材料番号', { s: 13 }), '長板の製作図', 'dwg'),
  'dwg-unit': () => { const bx = (x, y, w, h, t, f = '#eef4f4') => R(x, y, w, h, f, `rx="4" stroke="${INK}" stroke-width="1.6"`) + t.split('|').map((q, i, l) => T(x + w / 2, y + h / 2 + 5 + (i - (l.length - 1) / 2) * 15, q, { a: 'middle', s: 12, b: 1 })).join(''), pipe = (d, c = INK) => P(d, 'none', c, 2.2), psv = (x, y, t) => P(`M${x - 8} ${y - 18}L${x + 8} ${y - 18}L${x} ${y - 6}Z`, '#fff', SHU, 1.8) + L(x, y - 6, x, y, SHU, 1.8) + T(x, y - 24, t, { a: 'middle', s: 12, b: 1, f: '#a22a1c' }), ci = (x, y, t) => C(x, y, 13, '#fff', INK, 1.3) + T(x, y + 4, t, { a: 'middle', s: 11 }), vl = (x, y, t) => P(`M${x - 9} ${y - 7}L${x + 9} ${y + 7}V${y - 7}L${x - 9} ${y + 7}Z`, '#fff', INK, 1.4) + T(x, y + 22, t, { a: 'middle', s: 11 });
    return svg(360, 330, box(360, 330, 'KQA-UNT-01', '圧縮機ユニット 系統図') + pipe('M64 70H112') + bx(8, 56, 56, 28, 'フィルタ') + vl(82, 70, '入口弁') + bx(112, 48, 60, 44, '1段|φ300') + pipe('M172 70H262') + psv(202, 70, 'PSV-1') + ci(236, 48, 'PI-2') + L(236, 61, 236, 70, INK) + bx(262, 50, 84, 40, '中間冷却器', '#e3eee6') + pipe('M304 90V122H172') + ci(238, 142, 'TE-2') + L(238, 129, 238, 122, INK) + bx(112, 100, 60, 44, '2段|φ176') + pipe('M112 122H40V196H66') + ci(40, 158, 'TE-3') + bx(66, 176, 84, 40, '後部冷却器', '#e3eee6') + pipe('M150 196H350') + psv(186, 196, 'PSV-2') + vl(244, 196, '逆止弁') + ci(300, 172, 'PI-3') + L(300, 185, 300, 196, INK) + arrow(320, 196, 350, 196, INK, 2.2) + ci(100, 26, 'PI-1') + L(100, 39, 100, 70, INK)
      + T(12, 244, '吐出圧力 0.70 MPa・中間 0.18 MPa', { s: 13, b: 1 }) + T(12, 262, 'PSV-1 設定 0.26 MPa／PSV-2 設定 0.78 MPa', { s: 12 }) + T(12, 280, '主電動機 75 kW・590 min⁻¹', { s: 12 }) + T(12, 300, '圧力はゲージ圧', { s: 12, f: SUB }), '圧縮機ユニットの系統図', 'dwg'); }
};
function pwht(f) {
  const h = Number(f.hold) || 600, hr = Number(f.hours) || 2, w = 60 + Math.min(4, hr) * 26; const y = 150 - h / 700 * 110; let b = R(36, 24, 306, 128, '#f5f9f9'); for (let i = 0; i <= 6; i++) b += L(36, 150 - i * 100 / 700 * 110, 342, 150 - i * 100 / 700 * 110, '#d9e5e6', 1) + (i % 2 ? '' : T(32, 154 - i * 100 / 700 * 110, i * 100, { a: 'end', s: 11, f: SUB }));
  b += P(`M40 146L110 ${y}h${w}L330 140`, 'none', SHU, 2.4) + T(110 + w / 2, y - 8, `${h}℃ × ${hr}時間`, { a: 'middle', b: 1 });
  return svg(360, 190, b + T(36, 16, `温度記録　${f.no || ''}`, { b: 1 }) + T(342, 16, f.date || '', { a: 'end' }) + T(342, 170, '時間 →', { a: 'end', f: SUB, s: 12 }) + T(36, 186, f.note || '', { f: SUB, s: 12 }), '溶接後熱処理の温度記録', 'dwg');
}
function film(f) {
  const D = { lof: P('M120 80L176 78', 'none', '#0a0f11', 3), porosity: [[130, 82], [141, 77], [150, 84], [223, 80]].map(([x, y]) => C(x, y, 3.4, '#10181b')).join(''), crack: P('M176 66l5 12-6 9 7 10', 'none', '#0a0f11', 1.8), slag: P('M204 74l22-3 3 7-24 5z', '#1a2529') };
  return svg(360, 160, R(0, 0, 360, 160, '#222e32') + R(0, 58, 360, 44, '#8a999d') + P('M0 58q12 5 24 0t24 0 24 0 24 0 24 0 24 0 24 0 24 0 24 0 24 0 24 0 24 0 24 0 24 0 24 0V102q-12-5-24 0t-24 0-24 0-24 0-24 0-24 0-24 0-24 0-24 0-24 0-24 0-24 0-24 0-24 0-24 0Z', '#9dabae') + (D[f.d] || '') + T(14, 30, f.id || '', { f: '#e8f0f1', b: 1, s: 17 }) + T(346, 30, f.date || '', { f: '#e8f0f1', a: 'end' }) + [0, 1, 2, 3, 4].map(i => L(270 + i * 12, 112, 270 + i * 12, 146, '#aab7ba', 3 - i * .55)).join('') + T(14, 146, f.note || '', { f: '#b9c7ca', s: 12 }), `放射線フィルム ${f.id || ''}`, 'dwg');
}
const K = { ...DWG_S, ...DWG_B, mic, caliper, dial, control, hist, bars, flow, table, weld, ndt, cast, grain, ss, temp, label, frame, pwht, film, ...DWG };
export const fig = f => (f && K[f.k] ? K[f.k](f) : '');
export { svg, T, L, R, P, C, arrow, dimH, box, INK, SUB, TEAL, PALE, SHU, STEEL, DARK };
