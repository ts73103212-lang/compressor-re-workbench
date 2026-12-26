// 案件用の製作図と図: 圧力計・弁・溶接済み配管・台板、圧力計の目盛、塗膜の断面。値はすべて教育用の仮設定
import { svg, T, L, R, P, C, arrow, dimH, box, INK, SUB, TEAL, SHU, STEEL, DARK } from './fig.js';
// 注意: fig.js と互いに読み込み合うため、fig.js の部品は関数の中だけで使う
const E = (w = 1.5) => `stroke="${INK}" stroke-width="${w}"`, CL = (x1, y1, x2, y2) => L(x1, y1, x2, y2, SHU, .8, '14 3 3 3');
const notes = (x, y, l, dy = 18) => l.map((t, i) => (Array.isArray(t) ? T(x, y + i * dy, t[0], { s: 13, b: 1, f: t[1] ? '#a22a1c' : INK }) : T(x, y + i * dy, t, { s: 13 }))).join('');
const lead = (x, y, tx, ty, t, o = {}) => arrow(tx, ty, x, y, SUB, 1) + T(tx + (o.a === 'end' ? -3 : 3), ty + 4, t, { s: 12, b: 1, ...o });
const ball = (x, y, t, c) => C(x, y, 11, c || TEAL) + T(x, y + 4.5, t, { a: 'middle', s: 12, f: '#fff', b: 1 });
const tol = (x, y, sym, v, ref) => { const w = 30 + v.length * 8 + 8; return R(x, y, 26, 20, '#fff', E(1)) + R(x + 26, y, w - 26, 20, '#fff', E(1)) + `<g transform="translate(${x + 13} ${y + 10})" stroke="${INK}" stroke-width="1.5" fill="none">${sym === '平面度' ? '<path d="M-8 5L-3 -5H8L3 5Z"/>' : '<path d="M-6 6L0 -6M0 6L6 -6"/>'}</g>` + T(x + 26 + (w - 26) / 2, y + 15, v, { a: 'middle', s: 13, b: 1 }) + (ref ? R(x + w, y, 22, 20, '#fff', E(1)) + T(x + w + 11, y + 15, ref, { a: 'middle', s: 13, b: 1 }) : ''); };

function dGauge() {
  const x = 86, y = 82, S = 236; let t = '';
  for (let i = 0; i <= 16; i++) { const a = (-135 + 270 * i / 16) * Math.PI / 180, r = i % 4 ? 48 : 44; t += L(x + 53 * Math.sin(a), y - 53 * Math.cos(a), x + r * Math.sin(a), y - r * Math.cos(a), INK, i % 4 ? 1 : 1.8); }
  return svg(360, 372, box(360, 372, 'KQA-PGA-01', '圧力計')
    + R(x - 11, y + 60, 22, 18, '#dfe9ea', E()) + R(x - 14, y + 76, 28, 16, '#dfe9ea', E()) + R(x - 11, y + 92, 22, 24, '#fff', E()) + [0, 1, 2, 3].map(i => L(x - 11, y + 97 + i * 5, x + 11, y + 95 + i * 5, SUB, .8)).join('')
    + C(x, y, 64, '#eef4f4', INK, 1.8) + C(x, y, 57, '#fff', INK, 1.1) + t + T(x - 21, y + 47, '0', { a: 'middle', s: 12 }) + T(x + 21, y + 47, '1.6', { a: 'middle', s: 12 }) + T(x, y + 26, 'MPa', { a: 'middle', s: 12 }) + L(x + 7, y - 7, x - 34, y + 34, INK, 2.2) + C(x, y, 4, INK) + CL(x, y + 54, x, 206)
    + R(S, y - 64, 10, 128, '#eef4f4', E()) + P(`M${S + 10} ${y - 60}H${S + 34}Q${S + 42} ${y - 60} ${S + 42} ${y - 50}V${y + 50}Q${S + 42} ${y + 60} ${S + 34} ${y + 60}H${S + 10}Z`, '#eef4f4', INK, 1.5) + R(S + 42, y - 44, 5, 28, '#f1c3a8', E(1.2)) + R(S + 13, y + 60, 22, 18, '#dfe9ea', E()) + R(S + 10, y + 76, 28, 16, '#dfe9ea', E()) + R(S + 13, y + 92, 22, 24, '#fff', E())
    + lead(S + 48, y - 30, 294, y - 52, '吹出し口') + T(293, y - 32, 'ふさがない', { s: 12, f: '#a22a1c', b: 1 }) + lead(S + 40, y + 84, 296, y + 70, '二面幅 22', {}) + lead(S + 36, y + 106, 296, y + 108, 'G1/2B')
    + T(S - 14, y + 5, '正面', { a: 'end', s: 12, f: SUB }) + arrow(S - 40, y + 14, S - 6, y + 14, SUB, 1) + T(160, 24, '大きさ φ100', { s: 12, b: 1 }) + T(160, 42, '下出し', { s: 12, b: 1 })
    + notes(14, 228, [['範囲 0〜1.6 MPa（ゲージ圧）　1 目盛 0.02'], ['精度等級 1.6 級：許す誤差 ±0.026 MPa', 1], '使う圧力 最高 1.0 MPa', '接液部 SUS316（中の流体に触れる所）', '校正 0・0.4・0.8・1.2・1.6 MPa を上げ下げ両方', '校正の記録は、製造番号ごとに 1 枚'], 19)
    + T(14, 352, '接続 G1/2B 平行ねじ', { s: 13, b: 1 }), '圧力計の製作図', 'dwg');
}

function dValve() {
  const row = (y, k, name, t) => L(1, y, 359, y, INK, 1) + ball(18, y + 17, k) + T(34, y + 22, name, { s: 13, b: 1 }) + t.map((q, i) => T(184, y + 42 + i * 18, [].concat(q)[0], { s: 12, b: Array.isArray(q), f: Array.isArray(q) ? '#a22a1c' : INK })).join('');
  const v1 = y => R(24, y + 48, 8, 48, '#dfe9ea', E(1.3)) + R(136, y + 48, 8, 48, '#dfe9ea', E(1.3)) + P(`M32 ${y + 58}H58V${y + 38}H110V${y + 58}H136V${y + 86}Q84 ${y + 98} 32 ${y + 86}Z`, '#eef4f4', INK, 1.4) + R(50, y + 31, 68, 7, '#dfe9ea', E(1.3)) + L(66, y + 58, 66, y + 88, TEAL, 4) + C(66, y + 54, 4, '#fff', INK, 1.4) + P(`M70 ${y + 52}L98 ${y + 46}`, 'none', TEAL, 1.6, 'stroke-dasharray="3 3"') + arrow(84, y + 76, 128, y + 76, SHU, 1.8) + dimH(24, 144, y + 113, '240 ±2', { from: y + 98 });
  const v2 = y => R(38, y + 56, 92, 26, '#eef4f4', E(1.4)) + R(66, y + 42, 36, 44, '#eef4f4', E(1.4)) + R(60, y + 35, 48, 8, '#dfe9ea', E(1.3)) + R(38, y + 61, 13, 16, '#fff', E(1.1)) + R(117, y + 61, 13, 16, '#fff', E(1.1)) + P(`M51 ${y + 61}H67L75 ${y + 67}M93 ${y + 67}L101 ${y + 77}H117M51 ${y + 77}H76M92 ${y + 61}H117`, 'none', INK, 1.2) + R(73, y + 51, 22, 15, TEAL) + arrow(84, y + 64, 84, y + 53, '#fff', 1.4) + arrow(106, y + 69, 156, y + 69, SHU, 1.8) + dimH(38, 130, y + 104, '127 ±2', { from: y + 84 });
  const v3 = y => [68, 100].map((x, i) => R(x - (i ? -4 : 12), y + 34, 8, 62, 'none', `stroke="${DARK}" stroke-width="1.2" stroke-dasharray="4 3"`)).join('') + R(68, y + 36, 32, 12, '#eef4f4', E(1.4)) + R(68, y + 82, 32, 12, '#eef4f4', E(1.4)) + L(78, y + 49, 78, y + 63, TEAL, 4) + L(78, y + 67, 78, y + 81, TEAL, 4) + C(82, y + 65, 3.6, '#fff', INK, 1.4) + P(`M86 ${y + 61}H106M86 ${y + 69}H106`, 'none', TEAL, 1.6, 'stroke-dasharray="3 3"') + arrow(112, y + 65, 152, y + 65, SHU, 1.8) + L(68, y + 98, 68, y + 117, SUB, .7) + L(100, y + 98, 100, y + 117, SUB, .7) + arrow(48, y + 112, 68, y + 112, INK, .9) + arrow(120, y + 112, 100, y + 112, INK, .9) + T(126, y + 117, '73 ±1', { s: 13 });
  return svg(360, 494, box(360, 494, 'KQA-CHK-01', '逆止弁 3 点') + T(14, 20, '左の図は断面。赤い矢印が流れの向き', { s: 12, f: SUB })
    + row(30, 'V1', 'スイング　80A・10K フランジ', ['弁箱 SCPH2（鋳鋼）', '弁座 13Cr', '流れは、横か上向き', ['下向きには付けない', 1]]) + v1(30)
    + row(156, 'V2', 'リフト　25A・クラス800', ['弁箱 A105（鍛鋼）', '差込み 内径 34.5 +0.5/0', '差込み 深さ 13 以上', ['横向きだけ。カバーは上', 1]]) + v2(156)
    + row(272, 'V3', 'ウエハー　100A・10K 用', ['弁箱 SCPH2、弁体 SCS14', 'ばね SUS316', '横は、軸を縦にする', '縦は、上向きの流れだけ']) + v3(272) + L(1, 396, 359, 396, INK, 1)
    + notes(14, 415, [['流れの矢印があること'], '水圧：弁箱 2.1・弁座 1.5 MPa（V1・V3）', 'V2 は成績書の値'], 18) + T(14, 469, '中は乾かし、', { s: 13 }) + T(14, 486, '端にふたをする', { s: 13 }), '逆止弁 3 点の製作図', 'dwg');
}

function dPipe() {
  const X = v => 30 + v * .3, y = 118, b = 66;
  const main = R(X(0), y - 28, 6, 56, '#dfe9ea', E()) + R(X(0) + 6, y - 13, X(955) - X(0) - 6, 26, '#eef4f4', E()) + P(`M${X(955)} ${y - 13}L${X(982)} ${y - 18}V${y - 28}H${X(1000)}V${y + 28}H${X(982)}V${y + 18}L${X(955)} ${y + 13}Z`, '#dfe9ea', INK, 1.5) + R(X(420) - 5, b + 12, 10, y - 13 - b - 12, '#eef4f4', E(1.3)) + P(`M${X(420) - 7} ${b + 13}V${b}Q${X(420) - 7} ${b - 7} ${X(420)} ${b - 7}H${X(420) + 13}V${b + 7}H${X(420) + 7}V${b + 13}Z`, '#dfe9ea', INK, 1.4) + R(X(420) + 13, b - 5, X(690) - X(420) - 13, 10, '#eef4f4', E(1.3)) + R(X(690) - 1, b - 19, 5, 38, '#dfe9ea', E(1.4)) + CL(14, y, 346, y);
  const w = [[36, y + 13, 56, y + 25, 'W1', 58, y + 30], [30, y, 14, y - 30, 'W2', 14, y - 40], [X(955), y - 13, 328, y - 36, 'W3', 334, y - 44], [X(420) + 6, y - 14, 180, y - 24, 'W4', 190, y - 28], [X(420) - 7, b + 13, 132, b + 22, 'W5', 122, b + 26], [X(420) + 15, b - 7, 178, b - 22, 'W6', 180, b - 32], [X(690) - 3, b - 6, 222, b - 22, 'W7', 218, b - 32]].map(q => L(q[0], q[1], q[2], q[3], TEAL, 1.2) + C(q[0], q[1], 3, '#e8a25a', INK, .8) + ball(q[5], q[6], q[4])).join('');
  const h = 262, Y = h + 62, A = R(24, h, 54, Y - h, '#dfe9ea', E()) + R(45, Y, 118, 16, '#eef4f4', E()) + P(`M78 ${Y}H102L78 ${Y - 24}Z`, '#e8a25a', INK, 1) + P(`M45 ${Y}H30L45 ${Y + 15}Z`, '#e8a25a', INK, 1) + T(51, h + 30, 'フラ', { a: 'middle', s: 12 }) + T(51, h + 45, 'ンジ', { a: 'middle', s: 12 }) + T(134, Y + 13, '管', { a: 'middle', s: 12 }) + lead(88, Y - 9, 104, Y - 32, 'W1 脚長 8') + lead(39, Y + 6, 60, Y + 33, 'W2 脚長 5') + L(24, Y, 24, Y + 58, SUB, .8) + L(45, Y + 17, 45, Y + 58, SUB, .8) + arrow(8, Y + 52, 24, Y + 52, INK, 1) + arrow(62, Y + 52, 45, Y + 52, INK, 1) + T(66, Y + 57, '7 ±1', { b: 1, s: 13, f: '#a22a1c' });
  const B = P(`M264 ${Y - 40}H350V${Y + 17}H318V${Y}H264Z`, '#dfe9ea', INK, 1.5) + R(196, Y, 114, 16, '#eef4f4', E()) + P(`M264 ${Y}H241L264 ${Y - 22}Z`, '#e8a25a', INK, 1) + T(314, Y - 16, '継手', { a: 'middle', s: 12 }) + T(222, Y + 13, '管', { a: 'middle', s: 12 }) + lead(251, Y - 11, 246, Y - 38, '脚長 6', { a: 'end' }) + L(310, Y + 17, 310, Y + 40, SUB, .8) + L(318, Y + 18, 318, Y + 40, SUB, .8) + arrow(294, Y + 36, 310, Y + 36, INK, 1) + arrow(334, Y + 36, 318, Y + 36, INK, 1) + T(352, Y + 56, 'すき間 1.5〜2.0', { a: 'end', b: 1, s: 13, f: '#a22a1c' });
  return svg(360, 580, box(360, 580, 'KQA-PIP-01', '溶接済み配管') + main + w + dimH(X(0), X(420), 172, '420 ±3', { from: y + 30 }) + dimH(X(0), X(1000), 198, '1000 ±3', { from: y + 30 }) + L(X(700), b + 20, X(700), 176, SUB, .7) + dimH(X(420), X(700), 172, '280 ±3', { from: 140 }) + T(246, b - 8, '枝の高さ', { s: 12 }) + T(246, b + 9, '172 ±3', { s: 13, b: 1 })
    + L(1, 214, 359, 214, INK, 1) + L(180, 214, 180, 396, INK, 1) + L(1, 396, 359, 396, INK, 1) + T(10, 232, 'スリッポン（左の端）', { s: 13, b: 1 }) + T(190, 232, 'ソケット溶接 W5〜7', { s: 13, b: 1 }) + T(190, 249, 'すき間は溶接前に記録', { s: 12, f: SUB }) + T(10, 249, 'W2 は面から出ない', { s: 12, f: SUB }) + A + B
    + notes(14, 416, ['本管 80A Sch40・枝管 25A Sch80（STPG370）', 'フランジ・継手 A105　フランジは 10K', ['W3：余盛 3 以下、食違い 1.5 以下、RT'], ['すみ肉：PT　アンダカット 0.5 以下'], 'フランジ面の傾き 1 以下・穴は振り分け', '水圧試験 1.5 MPa × 10 分', '中を清掃し、端にふた'], 19) + T(14, 549, '座面は塗らない', { s: 13 }), '溶接済み配管の製作図', 'dwg');
}

function dBase() {
  const k = .13, X = v => 180 + v * k, Y = v => 104 - v * k, r = (x0, x1, y0, y1, f, w = 1.2) => R(X(x0), Y(y1), (x1 - x0) * k, (y1 - y0) * k, f, E(w)); let b = '';
  b += r(-1200, 1200, 350, 550, '#dfe9ea') + r(-1200, 1200, -550, -350, '#dfe9ea'); for (const x of [-1100, -120, 240, 1100]) b += r(x - 100, x + 100, -350, 350, '#eef4f4', 1); for (const s of [-1, 1]) b += r(340, 1000, s * 220 - 100, s * 220 + 100, '#eef4f4', 1);
  for (const s of [-1, 1]) for (const x of [-1130, 1130]) b += R(X(x) - 7, Y(s * 450) - 2, 14, 4, '#e0b03a', E(.8));
  const pad = (t, x, y, hy, w) => R(X(x) - w * k / 2 - 1, Y(y) - 13, w * k + 2, 26, '#fff', E(1.6)) + C(X(x), Y(hy) + (hy < 0 ? 3 : -3), 2.4, '#fff', INK, 1.1) + T(X(x), Y(y) + (hy < 0 ? 3 : 9), t, { a: 'middle', s: 12, b: 1, f: t[0] === 'C' ? TEAL : '#8a5a12' });
  b += [['C1', -900, -450, -500, 220], ['C2', -330, -450, -500, 220], ['C3', -900, 450, 500, 220], ['C4', -330, 450, 500, 220], ['M1', 450, -220, -270, 200], ['M2', 880, -220, -270, 200], ['M3', 450, 220, 270, 200], ['M4', 880, 220, 270, 200]].map(q => pad(...q)).join('');
  const z = 262, e = R(24, z, 312, 5, '#dfe9ea', E(1)) + R(24, z + 25, 312, 5, '#dfe9ea', E(1)) + R(24, z + 5, 312, 20, '#eef4f4', E(1)) + [-900, -330, 450, 880].map((x, i) => R(X(x) - 14, z - 7, 28, 7, '#fff', E(1.4)) + L(X(x) - 14, z - 7, X(x) + 14, z - 7, SHU, 2.4)).join('');
  return svg(360, 562, box(360, 562, 'KQA-BSE-01', '台板＆フレーム') + b + dimH(24, 336, 196, '2400 ±3', { from: 178 }) + T(180, 20, '圧縮機の座 C1〜C4　電動機の座 M1〜M4', { a: 'middle', s: 12, b: 1 }) + T(17, 82, '幅 1100 ±3', { a: 'middle', s: 12, r: -90 })
    + e + tol(24, 214, '平面度', '0.05') + L(70, 234, X(-900), z - 8, SUB, 1) + T(74, 249, '1 枚ごと', { s: 12 }) + tol(216, 214, '平行度', '0.20', 'A') + L(256, 234, X(450), z - 8, SUB, 1) + R(X(-330) - 8, 222, 16, 16, '#fff', E(1.2)) + T(X(-330), 235, 'A', { a: 'middle', s: 12, b: 1 }) + L(X(-330), 238, X(-330), z - 8, INK, 1.2) + T(24, 308, '赤い線が、機械で削る面（Ra 6.3）', { s: 12, f: '#a22a1c', b: 1 })
    + notes(14, 332, [['4 枚の段差 0.10 以下　座の厚さ 25 以上'], '穴 C：4-φ27　570 × 1000 ±0.5', '穴 M：4-φ22　430 × 540 ±0.5', 'アンカー穴 8-φ32　対角の差 3 以下', ['順番：溶接→焼なまし→座の加工→塗装', 1], ['加工の後は溶接しない（要る時は設計へ）', 1], '座の周り 脚長 9 全周・吊り耳の溶接は MT', '塗装 合計 250 µm 以上（75＋125＋50）', '座の面と接地端子は塗らない（防錆油）', '測る時は、水平に置いて締め付けない'], 19) + T(14, 537, '材質 SS400', { s: 13, b: 1 }) + T(14, 554, 'H形鋼 200×200', { s: 13 }), '台板の製作図', 'dwg');
}

// 圧力計の目盛。v: 圧力、max: 最大目盛、red: 赤い印、off: 針のずれ
const STEP = [[1, .02, .2, .1], [1.6, .02, .2, .1], [2.5, .05, .5, .25], [4, .05, .5, .25], [6, .1, 1, .5], [10, .2, 2, 1]];
function pg(f) {
  const max = f.max || 1.6, u = f.unit || 'MPa', e = 10 ** Math.floor(Math.log10(max) + 1e-9), s = STEP.find(q => q[0] >= max / e - 1e-6), d = s[1] * e, n = Math.round(max / d), M = Math.round(s[2] / s[1]), H = Math.round(s[3] / s[1]), cx = 120, cy = 120, num = x => Number(x.toFixed(6));
  const A = v => (-135 + 270 * v / max) * Math.PI / 180, at = (r, a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)], ln = (a, r1, r2, c, w) => L(...at(r1, a), ...at(r2, a), c, w); let b = C(cx, cy, 116, '#5e7076') + C(cx, cy, 109, '#f7f9f9');
  if (f.red != null) { const a = A(f.red); b += P(`M${at(108, a - .035)}L${at(108, a + .035)}L${at(88, a)}Z`, SHU); }
  for (let i = 0; i <= n; i++) { const a = A(i * d), big = i % M === 0; b += ln(a, 105, big ? 89 : i % H ? 97 : 92, INK, big ? 2.2 : i % H ? .9 : 1.5); if (big) { const [x, y] = at(73, a); b += T(x, y + 5, num(i * d), { a: 'middle', s: 14, b: 1 }); } }
  const a = A(Math.max(-.05 * max, Math.min(1.06 * max, (Number(f.v) || 0) + (f.off || 0)))), p = (r, w) => { const [x, y] = at(r, a); return `${x + w * Math.cos(a)} ${y + w * Math.sin(a)}`; };
  b += T(cx, cy + 50, u, { a: 'middle', s: 16, b: 1 }) + P(`M${p(-24, -4)}L${p(60, -2.6)}L${p(103, 0)}L${p(60, 2.6)}L${p(-24, 4)}Z`, INK) + C(cx, cy, 8, INK) + C(cx, cy, 3, '#f7f9f9');
  return svg(240, 262, b + T(cx, 255, `圧力計　1 目盛 ${num(d)} ${u}`, { a: 'middle', f: SUB }), `圧力計の目盛 0〜${max} ${u}`, 'small');
}

// 塗膜・めっきの断面。layers: 下から順に [名前, 厚さ µm]
function coat(f) {
  const l = (f.layers || [['下塗り', 75], ['中塗り', 125], ['上塗り', 50]]).map(q => [String(q[0]), Number(q[1]) || 0]), sum = l.reduce((a, q) => a + q[1], 0) || 1, col = l.length === 1 ? ['#a9b9bf'] : ['#b9785c', '#a9c4c8', '#4f8797', '#c9b27a'], bad = f.bad || 'none', x0 = 14, x1 = 214, cx = 114, base = 196;
  const hs = l.map(q => Math.max(32, q[1] / sum * 118)), top = base - hs.reduce((a, h) => a + h, 0), zig = y => { let d = ''; for (let x = x0, i = 0; x <= x1; x += 10, i++) d += `${i ? 'L' : 'M'}${x} ${y + (i % 2 ? -3 : 3)}`; return d; };
  // ふくれの時は、膜の上の線を中央で持ち上げる
  const up = bad === 'blister' ? 26 : bad === 'under' ? 9 : 0, line = (y, k) => (up && k ? `M${x0} ${y}H${cx - 52}C${cx - 26} ${y} ${cx - 30} ${y - up} ${cx} ${y - up}S${cx + 26} ${y} ${cx + 52} ${y}H${x1}` : `M${x0} ${y}H${x1}`);
  let y = base, b = R(x0, base - 3, x1 - x0, 42, STEEL); for (let x = x0; x < x1 - 4; x += 14) b += L(x, base + 39, Math.min(x1, x + 16), base + 39 - Math.min(16, x1 - x) * 1.6, '#9aaaae', 1);
  l.forEach((q, i) => { const h = hs[i]; b += P(`${line(y - h, 1)}V${y}${line(y, i > 0).replace(/^M(\S+) (\S+)H/, 'H')}`, 'none'); const lo = i ? up : 0; b += P(`${line(y - h, 1)}V${y}` + (lo ? `H${cx + 52}C${cx + 26} ${y} ${cx + 30} ${y - lo} ${cx} ${y - lo}S${cx - 26} ${y} ${cx - 52} ${y}H${x0}Z` : `H${x0}Z`), col[i % 4], INK, 1); const m = y - h / 2, t = `${q[1]} µm`; b += L(x1, y - h, x1 + 14, y - h, SUB, .8) + (q[0].length > 5 ? T(x1 + 18, m - 2, q[0], { s: Math.min(13, Math.max(12, Math.floor(124 / q[0].length))), b: 1 }) + T(x1 + 18, m + 13, t, { s: 13 }) : T(x1 + 18, m + 5, q[0], { s: 13, b: 1 }) + T(352, m + 5, t, { a: 'end', s: 13 })); y -= h; });
  b += P(`${zig(base)}V${base + 6}H${x0}Z`, STEEL) + P(zig(base), 'none', INK, 1.4);
  if (bad === 'pinhole') b += P(`M${cx - 4} ${top - 1}L${cx - 2} ${base}H${cx + 2}L${cx + 4} ${top - 1}Z`, '#fff', SHU, 1.6) + P(`M${cx - 9} ${base + 1}q9 11 18 0Z`, '#9a4a16');
  if (bad === 'under') b += P(`M${cx - 48} ${base + 2}C${cx - 24} ${base - 2} ${cx - 26} ${base - 13} ${cx} ${base - 13}S${cx + 24} ${base - 2} ${cx + 48} ${base + 2}Q${cx} ${base + 18} ${cx - 48} ${base + 2}Z`, '#9a4a16', SHU, 1.4) + [-26, -8, 10, 27].map((d, i) => C(cx + d, base + 2 - i % 2 * 5, 2.6, '#d08a4a')).join('');
  if (bad === 'blister') b += P(`M${cx - 48} ${base}C${cx - 25} ${base} ${cx - 28} ${base - up} ${cx} ${base - up}S${cx + 25} ${base} ${cx + 48} ${base}Z`, '#eaf4f6', SHU, 1.6);
  const t = { pinhole: ['針のような穴が、素地まで届いている', 'ピンホール'], under: ['膜の下で、さびが広がっている', '膜の下のさび'], blister: ['膜が素地から浮いている', 'ふくれ'] }[bad];
  if (t) b += arrow(cx, 30, cx, top - up - 4, SHU, 1.6) + T(x0, 22, t[0], { b: 1, f: '#a22a1c', s: 14 });
  else b += T(x0, 22, `${l.length > 1 ? `${l.length} つの層が` : '膜が'}、素地にすき間なく付いている`, { s: 13, b: 1 });
  const nm = f.base || '鋼（素地）', by = base + 58; return svg(360, by + 10, b + T(x1 + 18, base + 24, nm, { s: 13, b: 1, f: SUB }) + T(x0, by, `合計 ${l.reduce((a, q) => a + q[1], 0)} µm`, { s: 14, b: 1 }) + T(352, by, '1 µm = 0.001 mm', { a: 'end', s: 12, f: SUB }), `塗膜の断面 ${l.map(q => q.join(' ') + 'µm').join('、')}${t ? ' ' + t[1] : ''}`);
}

export const DWG_S = { 'dwg-gauge': dGauge, 'dwg-valve': dValve, 'dwg-pipe': dPipe, 'dwg-base': dBase, pg, coat };
