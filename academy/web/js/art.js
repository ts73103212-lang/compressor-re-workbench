// 絵: キャンパスの夜景、人物、現場の道具、異常の絵柄、検印、記号。すべて SVG の文字列
import { esc } from './ui.js';
const INK = '#12303a', TEAL = '#0f6073', SHU = '#cf3b2b', LAMP = '#ffcf70', HAZ = '#f4c21f';
const R = (x, y, w, h, f, o = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${f}" ${o}/>`;
const P = (d, f = 'none', o = '') => `<path d="${d}" fill="${f}" ${o}/>`;
const C = (x, y, r, f, o = '') => `<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" ${o}/>`;
const E = (x, y, a, b, f, o = '') => `<ellipse cx="${x}" cy="${y}" rx="${a}" ry="${b}" fill="${f}" ${o}/>`;
const T = (x, y, t, s, f, o = '') => `<text x="${x}" y="${y}" font-size="${s}" fill="${f}" ${o}>${esc(t)}</text>`;
const mix = (a, b, t) => '#' + [1, 3, 5].map(i => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, '0')).join('');

// ---- キャンパス。★が増えるほど窓に灯がともり、夜が明けていく ----
const ROOF = {
  qc: w => R(w / 2 - 7, -22, 14, 22, 'B') + R(w / 2 - 1, -36, 2, 14, 'B') + C(w / 2, -11, 5, LAMP, 'opacity=".9"'),
  mat: w => P(`M0 0L${w / 2} -15L${w} 0Z`, 'B'),
  cast: w => R(8, -44, 10, 44, 'B') + R(23, -31, 8, 31, 'B') + P(`M13 -47q-7 -10 3 -17t-2 -15`, 'none', 'stroke="#fff" stroke-opacity=".28" stroke-width="6" stroke-linecap="round"'),
  weld: w => P([0, 1, 2].map(i => `M${i * w / 3} 0V-14L${(i + 1) * w / 3} 0Z`).join(''), 'B'),
  mach: w => P([0, 1, 2].map(i => `M${i * w / 3} 0L${(i + 1) * w / 3} -14V0Z`).join(''), 'B'),
  draw: w => R(0, -7, w, 7, 'B') + P(`M8 -7L${w - 8} -20V-7Z`, 'B'),
  meas: w => P(`M${w / 2 - 17} 0a17 17 0 0 1 34 0Z`, 'B') + P(`M${w / 2 + 2} -16L${w / 2 + 14} -27`, 'none', 'stroke="B" stroke-width="5"'),
  ndt: w => R(6, -11, w - 12, 11, 'B') + R(w - 20, -27, 5, 16, 'B') + C(w - 17.5, -29, 3, SHU),
  std: w => P(`M-3 0L${w / 2} -19L${w + 3} 0Z`, 'B') + R(-3, -2, w + 6, 4, 'B'),
  comp: w => R(4, -10, w - 8, 10, 'B') + `<circle cx="${w * .34}" cy="-18" r="9" fill="none" stroke="B" stroke-width="4"/>` + P(`M${w * .34} -18l5 -5`, 'none', 'stroke="B" stroke-width="3"') + R(w * .68, -34, 8, 24, 'B'),
  coat: w => P(`M0 0V-9H${w}V0Z`, 'B') + R(w * .2, -26, 11, 17, 'B') + R(w * .56, -32, 11, 23, 'B') + P(`M${w * .56 + 5.5} -36q-7 -8 3 -14`, 'none', 'stroke="#fff" stroke-opacity=".28" stroke-width="5" stroke-linecap="round"'),
  audit: w => R(4, -15, w - 8, 15, 'B') + P(`M${w / 2} -15V-34h15l-4 5 4 5h-15`, SHU, 'stroke="B" stroke-width="1.5"')
};
export function campus(lamps, total, max, link = true) {
  const t = Math.min(1, total / max), W = 390, H = 330, sky = [mix('#153a57', '#4f93b5', t), mix('#467b91', '#bfe0e2', t), mix('#eea77c', '#ffe3b0', t)], N = Math.ceil(lamps.length / 2) || 5, gap = N > 5 ? 6 : 9, x0 = 7, bw = (W - x0 * 2 - gap * (N - 1)) / N, ws = (bw - 6) / 3;
  const bld = (s, i, back) => {
    const f = back ? mix('#1f4b5e', '#4b7f90', t) : mix('#0e2f3d', '#285666', t), h = back ? 104 : 112, x = x0 + (i % N) * (bw + gap), y = back ? 163 : 312, off = mix(f, '#ffffff', .1); let b = `<g fill="${f}">${ROOF[s.id]?.(bw).replaceAll('"B"', `"${f}"`) || ''}</g>` + R(0, 0, bw, h, f);
    for (let k = 0; k < 5; k++) for (let c = 0; c < 3; c++) { const lit = c < s.floors[k]; b += R(5 + c * ws, 6 + (4 - k) * 15.4, ws - 4, 10, lit ? LAMP : off, lit ? 'class="lit"' : ''); if (lit) b += R(5 + c * ws, 6 + (4 - k) * 15.4, ws - 4, 4, '#fff1cd'); }
    if (link) b += R(2, 84, bw - 4, 17, back ? mix('#dbe9e9', '#ffffff', t) : '#f3f8f7', 'rx="2"') + T(bw / 2, 97, s.short, N > 5 ? 11.5 : 12, INK, 'text-anchor="middle" font-weight="700"');
    const g = `<g transform="translate(${x} ${y - h})">${b}</g>`;
    return link ? `<a href="#/subject/${s.id}" aria-label="${esc(s.hall)}（${esc(s.name)}）★${s.n}">${g}</a>` : g;
  };
  const sunY = 176 - t * 90;
  return `<svg class="campus" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMax slice" role="group" aria-label="キャンパス。${total} 個の★に灯がともっています" font-family="inherit"><defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sky[0]}"/><stop offset=".55" stop-color="${sky[1]}"/><stop offset=".78" stop-color="${sky[2]}"/></linearGradient><linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${mix('#d99a78', '#f6deb8', t)}"/><stop offset="1" stop-color="${mix('#2a5a6d', '#7db3bf', t)}"/></linearGradient></defs>`
    + R(-900, -400, 2190, 730, 'url(#sky)') + (t < .5 ? [[30, -30], [80, 12], [150, -52], [214, 6], [262, -28], [330, 18], [366, -44], [120, -84], [300, -76]].map(([x, y]) => C(x, y, 1.3, '#fff', `opacity="${.8 - t * 1.6}"`)).join('') : '') + C(300, sunY, 24, mix('#ffd9a8', '#fff3c4', t), `opacity="${.35 + t * .65}"`)
    + P('M-900 130L-300 150L-40 118Q40 84 96 108T196 86Q250 70 300 104T440 96L690 130L1290 150V200H-900Z', mix('#5a7f8c', '#a3c6c6', t), 'opacity=".75"') + R(-900, 150, 2190, 180, 'url(#sea)')
    + `<g fill="${mix('#2c5a6b', '#6d9ba6', t)}"><path d="M352 152V62h5V152zM330 62h56v4h-56zM336 66v24h2V66zM345 152l9-90 2 0 9 90h-3l-7-70-7 70z"/><path d="M6 152V96h26v56zM36 152v-42h20v42z"/><ellipse cx="19" cy="96" rx="13" ry="4"/><ellipse cx="46" cy="110" rx="10" ry="3"/></g>`
    + (link ? lamps.slice(0, N) : []).map((s, i) => bld(s, i, true)).join('') + R(-900, 163, 2190, 40, mix('#1b4354', '#3f7484', t)) + lamps.slice(N, N * 2).map((s, i) => bld(s, i, false)).join('') + R(-900, 312, 2190, 18, mix('#0a2430', '#1f4754', t))
    + [40, 118, 195, 272, 350].map(x => R(x - 1, 190, 2, 12, '#0a2430') + C(x, 189, 3, LAMP)).join('') + '</svg>';
}

// ---- 人物 ----
const SKIN = ['#f3cfae', '#eec19b', '#d9a179'], HAT = { white: ['#ffffff', '#d5e0e1'], blue: ['#3f7fb0', '#2f638c'], yellow: ['#f6c62f', '#d8a714'] };
export function face(look = {}, mood = 0) {
  const s = SKIN[look.tone || 0], sh = '#0002', hair = look.gray ? '#8f979a' : '#2b2f33', cloth = look.suit ? ['#33434b', '#26343b'] : look.cloth === 'olive' ? ['#6e7750', '#5a6241'] : ['#7f9aa5', '#6a848f']; let b = C(50, 50, 50, look.bg || '#dbe9e9');
  b += `<g clip-path="url(#fc)">` + P('M12 104Q14 76 38 73H62Q86 76 88 104Z', cloth[0]) + P('M50 74V104H88Q86 76 62 73Z', cloth[1]) + P('M39 72L50 86L61 72L56 66H44Z', look.suit ? '#fff' : '#e9efef') + (look.suit ? P('M47 82h6l3 20h-12z', SHU) : '') + R(43, 60, 14, 16, s) + P('M43 66q7 6 14 0v5q-7 5-14 0z', sh);
  if (look.hair === 'long') b += P('M26 44Q24 18 50 17Q76 18 74 44V66H66V40H34V66H26Z', hair);
  b += P('M31 40Q31 22 50 22Q69 22 69 40Q69 66 50 68Q31 66 31 40Z', s) + E(30.5, 44, 3.6, 5.5, s) + E(69.5, 44, 3.6, 5.5, s) + P('M58 24Q69 28 69 40Q69 66 50 68Q62 58 61 42Z', '#0000000f');
  const hat = HAT[look.hat]; if (!hat) { if (look.hair === 'back') b += P('M31 38Q28 16 51 16Q73 17 69 38Q66 27 56 26Q42 25 36 28Q32 31 31 38Z', hair); else if (look.hair === 'none') b += P('M31 40q-1-8 3-12-1 8 0 12zM69 40q1-8-3-12 1 8 0 12z', hair); else b += P('M30 42Q26 14 52 15Q74 16 70 42L67 33Q54 34 46 27Q42 34 33 34Z', hair); }
  else b += (look.hair === 'none' ? '' : P('M31 42v-10h4v8zM69 42v-10h-4v8z', hair)) + P('M27 33Q27 10 50 9Q73 10 73 33Z', hat[0]) + P('M52 9Q73 11 73 33H60Q62 18 52 9Z', hat[1]) + P('M22 33Q50 26 78 33L76 37Q50 31 24 37Z', hat[1]) + R(46, 9, 8, 21, hat[0], 'rx="3" opacity=".7"') + P('M44 22l6-3 6 3v4l-6 3-6-3z', TEAL);
  const br = look.brow === 'strong' ? 3 : 2, d = mood < 0 ? 3 : mood > 0 ? -1 : 0; b += `<g stroke="${hair}" stroke-width="${br}" stroke-linecap="round"><path d="M37 ${39 - d * .6}L45 ${39 + d}"/><path d="M55 ${39 + d}L63 ${39 - d * .6}"/></g>`;
  b += mood > 0 ? `<g stroke="${INK}" stroke-width="2" fill="none" stroke-linecap="round"><path d="M38 46q3-3.4 6 0M56 46q3-3.4 6 0"/></g>` : C(41, 45.5, mood < 0 ? 1.8 : 2.3, INK) + C(59, 45.5, mood < 0 ? 1.8 : 2.3, INK);
  b += P('M50 45v7h-3', 'none', 'stroke="#0003" stroke-width="1.6" stroke-linecap="round"') + (look.beard ? P('M37 53Q50 50 63 53Q62 67 50 68Q38 67 37 53Z', hair, 'opacity=".32"') : '') + (look.glasses ? `<g fill="#fff4" stroke="${INK}" stroke-width="1.6"><rect x="35" y="41" width="12" height="9" rx="3"/><rect x="53" y="41" width="12" height="9" rx="3"/><path d="M47 45h6"/></g>` : '');
  b += P(mood > 0 ? 'M44 57q6 5 12 0' : mood < 0 ? 'M44 60q6-4 12 0' : 'M45 58.5h10', 'none', `stroke="#8a3b2c" stroke-width="2" stroke-linecap="round"`) + '</g>';
  return `<svg class="face" viewBox="0 0 100 100" aria-hidden="true"><defs><clipPath id="fc"><circle cx="50" cy="50" r="50"/></clipPath></defs>${b}</svg>`;
}

// ---- 現場の道具。原点は足元の中央、大きさは 60 前後 ----
const man = (c, h) => P('M-9 0V-22H9V0H3V-16H-3V0Z', '#34505b') + P('M-12 -22Q-12 -42 0 -42Q12 -42 12 -22Z', c) + C(0, -49, 7.5, '#eec19b') + P('M-9.5 -51Q-9 -61 0 -61Q9 -61 9.5 -51Z', h) + R(-11, -52, 22, 2.6, h);
const tagp = (x, y, c) => R(x, y, 9, 13, c, 'rx="1"') + C(x + 4.5, y + 3, 1.2, '#fff');
const PROP = {
  gaugebox: () => R(-26, -20, 52, 20, '#3d6f7d', 'rx="2"') + P('M-26 -20L-20 -36H32L26 -20Z', '#2c5561') + R(-20, -15, 40, 9, '#e9efef') + P('M-15 -8a6 6 0 0 1 12 0', 'none', 'stroke="#6b8086" stroke-width="3"') + R(-1, -13, 16, 4, '#8aa0a5') + R(8, -31, 15, 9, '#fff', `stroke="${TEAL}"`),
  shelf: (l) => `<g fill="#6b828a">${R(-40, -64, 4, 64, '#5b737b')}${R(36, -64, 4, 64, '#5b737b')}${[-60, -38, -16].map(y => R(-40, y + 10, 80, 4, '#7d949b')).join('')}</g>` + (l === 'rod' ? [-60, -38, -16].map(y => [-26, -6, 14].map(x => R(x - 8, y + 2, 20, 7, '#cfd9db', 'rx="3"')).join('')).join('') : [-60, -38, -16].map((y, i) => R(-34, y - 4, 20, 14, ['#c98f4a', '#d9a86a', '#b67d3b'][i]) + R(-8, y, 16, 10, '#8fb0b8') + R(14, y - 6, 18, 16, ['#d9a86a', '#b67d3b', '#c98f4a'][i])).join('')),
  rack: () => R(-42, -8, 84, 5, '#5b737b') + R(-38, -44, 4, 44, '#5b737b') + R(34, -44, 4, 44, '#5b737b') + [-38, -24].map(y => R(-40, y + 6, 80, 3, '#7d949b')).join('') + [[-30, -18], [-10, -18], [10, -18], [28, -18], [-20, -32], [2, -32], [22, -32]].map(([x, y]) => C(x, y + 3, 6.5, '#c5d0d2', 'stroke="#8fa1a6"') + C(x, y + 3, 3.2, '#e6eded')).join(''),
  crane: (l) => R(-60, -110, 120, 9, HAZ) + R(-14, -104, 28, 13, '#d8a714') + R(-1, -92, 2, 40, INK) + P('M-4 -54q4 8 8 0', 'none', `stroke="${INK}" stroke-width="3"`) + P('M0 -52L-26 -38M0 -52L26 -38', 'none', `stroke="${INK}" stroke-width="1.6"`) + R(-30, -38, 60, 15, '#9fb0b5', 'rx="3"') + (l === 'under' ? `<g transform="translate(4 34) scale(.95)">${man('#7f9aa5', '#3f7fb0')}</g>` + P('M-22 -20v20M22 -20v20', 'none', `stroke="${SHU}" stroke-width="1.6" stroke-dasharray="4 4"`) : `<g transform="translate(48 34) scale(.95)">${man('#6e7750', '#f6c62f')}</g>` + P('M-34 34H34', 'none', `stroke="${HAZ}" stroke-width="5" stroke-dasharray="9 6"`)),
  worker: () => man('#7f9aa5', '#3f7fb0'), manager: () => man('#33434b', '#ffffff'),
  machine: () => R(-44, -52, 88, 52, '#5f8c98', 'rx="3"') + R(-44, -52, 88, 10, '#4d7682', 'rx="3"') + R(-34, -38, 44, 22, '#cfe0e2') + C(-22, -27, 9, '#8aa0a5') + C(-22, -27, 3, INK) + R(-12, -30, 20, 6, '#e9efef') + R(18, -38, 18, 22, '#28444f', 'rx="2"') + R(21, -34, 12, 6, '#8fd0bd') + C(24, -21, 2, SHU) + C(30, -21, 2, HAZ),
  lathe: () => R(-46, -14, 92, 14, '#4d7682') + R(-46, -42, 30, 28, '#5f8c98', 'rx="2"') + R(-16, -32, 5, 14, '#8aa0a5') + R(-11, -28, 44, 6, '#e0e8e9') + P('M32 -34h12v20H28z', '#5f8c98') + R(0, -20, 12, 7, '#c98f4a'),
  oven: () => R(-30, -60, 60, 60, '#8a9a9f', 'rx="3"') + R(-24, -44, 48, 36, '#2f444c', 'rx="2"') + R(-20, -40, 40, 28, '#e08a4c') + [-34, -26, -18].map(y => R(-20, y, 40, 2, '#2f444c')).join('') + R(-24, -56, 26, 8, '#1f3238') + T(-22, -49.5, '120', 7, '#ffcf70') + C(18, -52, 3, SHU),
  weldbooth: () => R(-46, -62, 4, 62, '#5b737b') + R(42, -62, 4, 62, '#5b737b') + R(-46, -62, 92, 5, '#5b737b') + R(-42, -57, 28, 57, '#b5523f', 'opacity=".85"') + R(-6, -16, 42, 5, '#7d949b') + R(-2, -11, 4, 11, '#5b737b') + R(30, -11, 4, 11, '#5b737b') + P('M14 -18l-3 -9 7 4 1 -9 4 8 7 -5 -4 8 8 2 -8 3z', '#fff1a8') + C(17, -19, 3, '#fff'),
  desk: () => R(-40, -30, 80, 5, '#b98a55') + R(-36, -25, 5, 25, '#8f6a40') + R(31, -25, 5, 25, '#8f6a40') + R(-26, -36, 22, 6, '#fff', 'stroke="#c5d0d2"') + R(-24, -39, 22, 3, '#e9efef') + R(8, -44, 14, 14, '#3f7fb0'),
  pc: () => R(-26, -46, 52, 32, '#28444f', 'rx="3"') + R(-22, -42, 44, 24, '#cfe6ea') + P('M-17 -24l9 -9 8 5 13 -11', 'none', `stroke="${TEAL}" stroke-width="2.4"`) + R(-4, -14, 8, 8, '#5b737b') + R(-16, -6, 32, 4, '#5b737b') + R(-40, 0, 80, 4, '#b98a55'),
  board: () => R(-36, -58, 72, 46, '#fff', 'stroke="#7d949b" stroke-width="3" rx="2"') + R(-28, -50, 24, 3, INK) + [0, 1, 2].map(i => R(-28, -42 + i * 8, 40, 2.4, '#8fa1a6')).join('') + R(12, -50, 16, 14, '#ffe08a') + P('M-28 -18l12 -5 10 3 14 -8', 'none', `stroke="${SHU}" stroke-width="2"`),
  tag: () => P('M-12 0V-34L0 -44L12 -34V0Z', '#fff', `stroke="${SHU}" stroke-width="3"`) + C(0, -34, 3, INK) + R(-7, -26, 14, 3, SHU) + R(-7, -19, 14, 2, '#8fa1a6') + R(-7, -13, 10, 2, '#8fa1a6'),
  bin: () => P('M-26 -28H26L21 0H-21Z', SHU) + R(-29, -33, 58, 7, '#a92e20', 'rx="2"') + R(-12, -20, 24, 11, '#fff') + T(0, -11.5, '不適合', 7.6, SHU, 'text-anchor="middle" font-weight="700"'),
  door: () => R(-20, -64, 40, 64, '#6a8f9a', 'stroke="#4d7682" stroke-width="3"') + R(-12, -54, 24, 20, '#cfe6ea') + C(12, -28, 2.6, HAZ),
  drum: () => R(-16, -42, 32, 42, '#3f7fb0', 'rx="2"') + E(0, -42, 16, 4.6, '#66a0cb') + R(-16, -30, 32, 2.4, '#2f638c') + R(-16, -14, 32, 2.4, '#2f638c'),
  plate: () => [0, 1, 2, 3].map(i => P(`M-34 ${-i * 6}L-22 ${-12 - i * 6}H38L26 ${-i * 6}Z`, i % 2 ? '#c5d0d2' : '#9fb0b5')).join('') + R(6, -26, 14, 7, '#fff'),
  barrel: () => R(-34, -30, 68, 24, '#9fb0b5', 'rx="12"') + R(-22, -6, 6, 6, '#5b737b') + R(16, -6, 6, 6, '#5b737b') + R(-2, -30, 3, 24, '#7d949b'),
  xray: () => R(-32, -12, 64, 6, '#5b737b') + R(-28, -26, 24, 14, '#d8a714', 'rx="2"') + R(-4, -22, 22, 6, '#b7c6ca') + P('M18 -26l16 -8v22l-16 -8z', '#f4c21f66') + C(-16, -19, 4, '#fff') + P('M-16 -19l-3 -3h6zM-16 -19l3 3h-6z', INK) + R(-26, -6, 4, 6, '#5b737b') + R(22, -6, 4, 6, '#5b737b'),
  ptkit: () => [['#cf3b2b', -20], ['#e9efef', -4], ['#3f7fb0', 12]].map(([c, x]) => R(x - 6, -30, 13, 30, c, 'rx="2" stroke="#0002"') + R(x - 3, -36, 7, 6, '#8fa1a6')).join('') + T(-19.5, -12, '染', 8, '#fff', 'text-anchor="middle"') + T(-3.5, -12, '現', 8, INK, 'text-anchor="middle"') + T(12.5, -12, '洗', 8, '#fff', 'text-anchor="middle"'),
  clock: () => C(0, -20, 17, '#fff', `stroke="${INK}" stroke-width="3"`) + P('M0 -31V-20L8 -15', 'none', `stroke="${INK}" stroke-width="2.6" stroke-linecap="round"`),
  extinguisher: () => R(-8, -32, 16, 32, SHU, 'rx="5"') + R(-3, -39, 6, 7, INK) + P('M3 -36q14 0 12 18', 'none', `stroke="${INK}" stroke-width="2.6"`) + R(-5, -22, 10, 10, '#fff'),
  cabinet: () => R(-24, -60, 48, 60, '#8fa9b1', 'rx="2"') + [0, 1, 2].map(i => R(-20, -56 + i * 18, 40, 15, '#a9c0c7') + R(-5, -50 + i * 18, 10, 3, '#5b737b')).join('') + R(-18, -72, 9, 12, '#3f7fb0') + R(-8, -72, 9, 12, '#cf3b2b') + R(2, -70, 9, 10, '#0f6073'),
  paper: () => `<g transform="rotate(-6)">${R(-18, -44, 34, 44, '#fff', 'stroke="#b7c6ca"')}${R(-12, -37, 18, 3, INK)}${[0, 1, 2, 3].map(i => R(-12, -29 + i * 6, 22, 2, '#a9bbbf')).join('')}</g>` + C(10, -8, 7, 'none', `stroke="${SHU}" stroke-width="2"`),
  vessel: () => P('M-20 -60Q-20 -76 0 -76Q20 -76 20 -60V-18Q20 -4 0 -4Q-20 -4 -20 -18Z', '#9fb0b5') + P('M4 -76Q20 -74 20 -60V-18Q20 -5 4 -4Q12 -14 12 -40T4 -76Z', '#82969c') + R(-30, -52, 10, 7, '#7d949b') + R(-33, -55, 4, 13, '#7d949b') + C(2, -34, 8, '#6b828a', 'stroke="#c5d0d2" stroke-width="2"') + P('M-14 -8l-4 8M14 -8l4 8', 'none', 'stroke="#5b737b" stroke-width="4"'),
  impeller: () => E(0, -8, 32, 9, '#7d949b') + Array.from({ length: 9 }, (_, i) => { const a = i / 9 * 6.283; return P(`M${8 * Math.cos(a)} ${-24 + 2 * Math.sin(a)}Q${22 * Math.cos(a + .3)} ${-20 + 6 * Math.sin(a + .3)} ${30 * Math.cos(a + .7)} ${-10 + 8 * Math.sin(a + .7)}`, 'none', 'stroke="#dfe8e9" stroke-width="3.4"'); }).join('') + E(0, -26, 9, 3, '#eef2f2') + P('M-9 -26V-14H9V-26', '#b7c6ca') + E(0, -26, 4, 1.4, INK),
  motor: () => R(-30, -38, 50, 32, '#4f7f93', 'rx="5"') + [-32, -25, -18, -11].map(y => R(-28, y, 46, 2, '#3a6375')).join('') + R(20, -26, 14, 6, '#c5d0d2') + R(-38, -36, 8, 28, '#3a6375') + R(-14, -48, 18, 10, '#5b737b') + R(-26, -6, 10, 6, '#5b737b') + R(8, -6, 10, 6, '#5b737b'),
  pump: () => R(-36, -26, 32, 22, '#4f7f93', 'rx="4"') + R(-4, -18, 8, 5, HAZ) + C(18, -18, 15, '#8fa9b0') + C(18, -18, 5, '#5b737b') + R(12, -44, 12, 13, '#8fa9b0') + R(8, -48, 20, 5, '#5b737b') + R(-40, -4, 80, 4, '#5b737b'),
  gauge: () => R(-5, -12, 10, 12, '#8aa0a5') + C(0, -32, 21, '#7d949b') + C(0, -32, 17, '#fff') + P('M-11 -21a16 16 0 1 1 22 0', 'none', `stroke="${INK}" stroke-width="2" stroke-dasharray="1.5 3.6"`) + P('M0 -32L9 -41', 'none', `stroke="${SHU}" stroke-width="2.6" stroke-linecap="round"`) + C(0, -32, 2.6, INK),
  valve: () => R(-38, -34, 8, 28, '#7d949b') + R(30, -34, 8, 28, '#7d949b') + P('M-30 -29q30-13 60 0v18q-30 13-60 0z', '#9fb0b5') + R(-12, -46, 24, 11, '#c5d0d2') + R(-15, -49, 30, 5, '#5b737b') + P('M-14 -20h26M6 -26l7 6-7 6', 'none', 'stroke="#fff" stroke-width="3"'),
  pipe: () => R(-42, -24, 84, 14, '#c5d0d2') + R(-46, -32, 7, 30, '#7d949b') + R(39, -32, 7, 30, '#7d949b') + R(-6, -44, 11, 20, '#aebcc0') + R(-12, -49, 23, 6, '#7d949b') + R(-26, -10, 5, 10, '#8f6a40') + R(20, -10, 5, 10, '#8f6a40'),
  hx: () => R(-30, -36, 60, 26, '#9db3a6') + R(-38, -40, 8, 34, '#5b737b') + R(30, -40, 8, 34, '#5b737b') + R(-20, -48, 9, 12, '#7d949b') + R(11, -10, 9, 6, '#7d949b') + R(-22, -10, 8, 10, '#5b737b') + R(14, -10, 8, 10, '#5b737b') + [-34, -28, -22, -16].map(y => C(-34, y, 1.6, '#fff')).join(''),
  gearbox: () => R(-38, -26, 76, 22, '#9fb0b5') + R(-42, -5, 84, 5, '#7d949b') + R(-40, -32, 80, 7, '#c5d0d2') + P('M-26 -25a13 13 0 0 0 26 0zM8 -25a8 8 0 0 0 16 0z', INK),
  baseframe: () => P('M-44 -10L10 -26L44 -14L-10 4Z', '#8fa9b0') + P('M-44 -10L-10 4V11L-44 -3ZM-10 4L44 -14V-7L-10 11Z', '#5b737b') + P('M-30 -11l10-3 7 3-10 3zM-4 -18l10-3 7 3-10 3zM2 -1l10-3 7 3-10 3zM22 -13l9-3 7 3-9 3z', '#eef2f2'),
  screwcomp: () => R(-44, -6, 88, 6, '#5b737b') + R(-40, -28, 24, 20, '#4f7f93', 'rx="4"') + R(-16, -22, 7, 8, HAZ) + R(-9, -32, 30, 26, '#9fb0b5') + [0, 7, 14].map(x => P(`M${x - 5} -27l6 16`, 'none', 'stroke="#eef2f2" stroke-width="3"')).join('') + R(25, -30, 15, 24, '#b9b08f', 'rx="3"') + P('M12 -32V-48H30V-30', 'none', 'stroke="#7d949b" stroke-width="4"'),
  blast: () => R(-40, -60, 80, 60, '#8a9a9f', 'rx="2"') + R(-32, -50, 64, 50, '#3c4f57') + P('M-24 -6L4 -34', 'none', 'stroke="#c98f4a" stroke-width="5" stroke-linecap="round"') + [[10, -40], [16, -34], [14, -44], [22, -40], [20, -30], [26, -36]].map(([x, y]) => C(x, y, 1.8, '#e9efef')).join('') + T(0, -53, 'ブラスト', 7, '#fff', 'text-anchor="middle"'),
  spray: () => R(-40, -60, 80, 60, '#cfdadb', 'rx="2"') + [-50, -40, -30].map(y => R(-34, y, 68, 3, '#9fb0b5')).join('') + R(-26, -20, 16, 20, '#3f7fb0', 'rx="2"') + R(-6, -16, 14, 16, '#cf3b2b', 'rx="2"') + P('M16 -26h12v6H16zM20 -20h5v10h-5z', '#5b737b') + P('M15 -23l-16-7v14z', '#8fb0b866'),
  tank: () => R(-24, -54, 48, 50, '#a9b9bb', 'rx="8"') + R(-24, -38, 48, 3, '#7d949b') + R(-24, -18, 48, 3, '#7d949b') + R(-18, -5, 6, 5, '#5b737b') + R(12, -5, 6, 5, '#5b737b') + R(-5, -62, 10, 8, '#7d949b'),
  oilunit: () => R(-42, -6, 84, 6, '#5b737b') + R(-38, -30, 36, 24, '#b9b08f', 'rx="2"') + R(-30, -38, 16, 9, '#4f7f93', 'rx="2"') + R(6, -36, 11, 30, '#7d8f67', 'rx="4"') + R(22, -36, 11, 30, '#7d8f67', 'rx="4"') + P('M-2 -18H6M17 -40H28V-36M12 -36V-44H36', 'none', 'stroke="#b9862e" stroke-width="3"') + C(-10, -20, 4, '#ffcf70', 'stroke="#fff" stroke-width="1.5"'),
  bucket: () => R(-14, -34, 28, 34, '#eef4f4', 'rx="3" stroke="#9fb0b5" stroke-width="2"') + R(-12, -22, 24, 20, '#d9a441', 'rx="2" opacity=".85"') + R(-9, -40, 18, 7, '#5b737b', 'rx="1"') + R(-8, -17, 16, 9, '#fff'),
  flangeset: () => [[-18, 0], [6, -4], [22, 2]].map(([x, y]) => E(x, y - 12, 17, 9, '#7d949b') + E(x, y - 16, 17, 9, '#c5d0d2') + E(x, y - 16, 7, 3.6, INK)).join(''),
  rod: () => R(-40, -14, 80, 10, '#dfe8e9', 'rx="2" stroke="#8fa1a6"') + R(-48, -12, 9, 6, '#b7c6ca') + R(39, -12, 9, 6, '#b7c6ca') + R(-24, -4, 6, 4, '#8f6a40') + R(18, -4, 6, 4, '#8f6a40')
};
const BG = {
  shop: '<path d="M0 0H360V190H0Z" fill="#d7e3e3"/><path d="M0 0H360V30H0Z" fill="#c3d3d4"/><g fill="#eef5f5"><path d="M20 48h56v46H20zM92 48h56v46H92zM212 48h56v46h-56zM284 48h56v46h-56z"/></g><path d="M0 190H360V300H0Z" fill="#b8c7c5"/><path d="M0 214H360" stroke="#f4c21f" stroke-width="5"/>',
  room: '<path d="M0 0H360V196H0Z" fill="#e6efee"/><path d="M0 196H360V300H0Z" fill="#cbd8d4"/><path d="M0 196H360" stroke="#a9bdbb" stroke-width="4"/><path d="M226 34h104v78H226z" fill="#bfdde2"/><path d="M278 34v78M226 73h104" stroke="#fff" stroke-width="4"/>',
  yard: '<path d="M0 0H360V150H0Z" fill="#bcdbe2"/><path d="M0 150H360V300H0Z" fill="#c9c5b4"/><path d="M0 96H92V150H0zM120 78H230V150H120zM262 104H360V150H262z" fill="#8fabb1"/><path d="M0 230H360" stroke="#fff" stroke-width="4" stroke-dasharray="26 18"/>',
  office: '<path d="M0 0H360V200H0Z" fill="#eee9dd"/><path d="M0 200H360V300H0Z" fill="#cdbfa3"/><path d="M24 32h110v76H24z" fill="#c4dfe3"/><path d="M79 32v76M24 70h110" stroke="#fff" stroke-width="4"/>',
  store: '<path d="M0 0H360V186H0Z" fill="#cfdadb"/><path d="M0 0H360V24H0Z" fill="#a9bcc0"/><g stroke="#b8c8ca" stroke-width="3"><path d="M60 24V186M120 24V186M180 24V186M240 24V186M300 24V186"/></g><path d="M0 186H360V300H0Z" fill="#b3bfba"/>'
};
export function scene(z) {
  const it = [...z.items].sort((a, b) => a.y - b.y);
  return `<svg class="scene" viewBox="0 0 360 300" role="group" aria-label="${esc(z.name)}" font-family="inherit">${BG[z.bg] || BG.shop}${it.map(i => { const k = (i.s || 1) * 1.05, x = 24 + i.x * 3.12, y = Math.min(288, 66 + i.y * 2.35); return `<g class="hot ${i.done ? 'done' : ''}" data-a="item" data-id="${esc(i.id)}" role="button" tabindex="0" aria-label="${esc(i.name)}${i.done ? '（確認済み）' : ''}" transform="translate(${x} ${y})"><g transform="scale(${k})"><ellipse cx="0" cy="1" rx="34" ry="5" fill="#0002"/>${(PROP[i.p] || PROP.paper)(i.look)}</g><rect x="-42" y="${-74 * k}" width="84" height="${84 * k}" fill="transparent"/>${i.done ? `<g transform="translate(${24 * k} ${-50 * k})"><circle r="10" fill="${TEAL}"/><path d="M-4.5 0l3 3.4 6-6.6" stroke="#fff" stroke-width="2.4" fill="none"/></g>` : ''}</g>`; }).join('')}</svg>`;
}

// ---- 異常の絵柄（判断のつまずきの型） ----
const G = {
  datum: 'M8 38H40M14 38V16H30V38M34 10L40 22H28Z', ruler: 'M6 30H42V40H6ZM12 30v5M18 30v7M24 30v5M30 30v7M36 30v5M24 8v14M18 17l6 6 6-6', clock: 'M24 8a16 16 0 1 0 .01 0M24 14v11l8 5M8 8l6 5', thermo: 'M20 10a4 4 0 0 1 8 0v18a8 8 0 1 1-8 0zM24 18v16M34 12h6M34 20h4',
  wave: 'M4 26q5-22 10 0t10 0 10 0 10-2M4 38H44M4 12h4M12 12h4M20 12h4M28 12h4M36 12h4', target: 'M24 8a16 16 0 1 0 .01 0M24 18a6 6 0 1 0 .01 0M24 2v8M24 38v8M2 24h8M38 24h8', tag: 'M8 22L22 8H40V26L26 40ZM33 15a2 2 0 1 0 .01 0M18 24l8 8M22 20l8 8', sheets: 'M16 6H38V32H16ZM10 14V42H30V36M22 14h10M22 20h10',
  crack: 'M26 4L18 16L28 22L16 32L24 44M28 22l8 4M18 16l-8 2', wall: 'M6 10H42V40H6ZM6 20H42M6 30H42M18 10V20M30 10V20M12 20V30M24 20V30M36 20V30M18 30V40M30 30V40', hourglass: 'M12 6H36M12 42H36M14 6q0 12 10 18q10-6 10-18M14 42q0-12 10-18q10 6 10 18M20 38h8', hand: 'M14 26V14a3 3 0 0 1 6 0V8a3 3 0 0 1 6 0v4a3 3 0 0 1 6 0v6a3 3 0 0 1 6 0v12q0 14-13 14T10 32l-4-8q3-3 8 2z',
  speech: 'M6 8H42V32H24L14 42V32H6ZM14 17h20M14 24h12', patch: 'M6 30L30 6L42 18L18 42ZM18 18L30 30M22 24h.01M26 20h.01M26 28h.01', limits: 'M4 10H44M4 38H44M4 18h5M13 18h5M22 18h5M31 18h5M40 18h4M4 30h5M13 30h5M22 30h5M31 30h5M40 30h4M8 26L16 22L24 27L32 20L40 24', tray: 'M4 30H44L38 40H10ZM12 30a12 12 0 0 1 24 0M24 18v-5M21 13h6',
  cloud: 'M14 34a8 8 0 0 1 0-16a11 11 0 0 1 21-2a9 9 0 0 1 0 18ZM18 42h.01M12 46h.01M22 25q0-4 3-4t3 3-3 4M25 31h.01', hook: 'M28 4v22a9 9 0 1 1-18 0l5 4M28 4h6M22 4h6', warn: 'M24 6L44 40H4ZM24 18v11M24 34h.01', symbol: 'M24 12a12 12 0 1 0 .01 0M36 8L12 40M40 34h4M42 32v4',
  flame: 'M24 4q12 12 12 24a12 12 0 0 1-24 0q0-7 6-12q0 6 4 8q4-8 2-20z', press: 'M10 6H38V14H10ZM20 14V24M28 14V24M12 24H36V30H12ZM6 42H42M16 36H32V42', gear: 'M24 16a8 8 0 1 0 .01 0M24 4v6M24 38v6M4 24h6M38 24h6M10 10l4 4M34 34l4 4M10 38l4-4M34 14l4-4', coat: 'M8 6H34V16H8ZM34 11h7v11H22v6M18 28h8v14h-8zM10 20v4M16 20v8', vib: 'M4 24h6l4-14 6 28 6-34 6 32 4-12h8', clean: 'M24 5q12 15 12 24a12 12 0 0 1-24 0q0-9 12-24zM18 30h.01M26 26h.01M24 35h.01M30 32h.01', effect: 'M8 40V8M8 40H42M13 16L22 28L29 24L38 34M38 34v-7M38 34h-7',
  copy: 'M8 8H28V34H8ZM20 14H40V40H20ZM12 16h6M12 22h6M25 22h10M25 28h10', truck: 'M4 14H28V34H4ZM28 20H38L44 27V34H28M13 34a4 4 0 1 0 .01 0M36 34a4 4 0 1 0 .01 0'
};
export const glyph = (g, c = INK, w = 2.6) => `<svg class="glyph" viewBox="0 0 48 48" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${G[g] || G.cloud}"/></svg>`;

// ---- 検印（データ印の形） ----
export function stamp(top, mid, bot, cls = '') { return `<svg class="stamp ${cls}" viewBox="0 0 120 120" role="img" aria-label="${esc(top)} ${esc(mid)} ${esc(bot)}" font-family="inherit"><g fill="none" stroke="${SHU}"><circle cx="60" cy="60" r="55" stroke-width="5"/><path d="M8 44H112M8 76H112" stroke-width="3.4"/></g><g fill="${SHU}" text-anchor="middle" font-weight="700"><text x="60" y="36" font-size="${top.length > 4 ? 15 : 19}">${esc(top)}</text><text x="60" y="${mid.length > 6 ? 66 : 69}" font-size="${mid.length > 6 ? 18 : 25}">${esc(mid)}</text><text x="60" y="98" font-size="${bot.length > 4 ? 14 : 18}">${esc(bot)}</text></g></svg>`; }
export const today = ms => { const d = new Date(ms ?? Date.now()); return `${String(d.getFullYear()).slice(2)}.${d.getMonth() + 1}.${d.getDate()}`; };

// ---- 記号 ----
const I = {
  search: 'M10.5 4a6.5 6.5 0 1 0 .01 0M15.4 15.4L21 21', word: 'M4 4h16v16H4zM8 9h8M12 9v8M9 13h6', gate: 'M4 21V8q8-8 16 0v13M12 4v17M4 12h16M2 21h20', share: 'M12 15V3M8 7l4-4 4 4M5 12v8h14v-8',
  home: 'M4 11L12 4l8 7M6 10v10h12V10M10 20v-6h4v6', book: 'M4 5q5-2 8 1 3-3 8-1v14q-5-2-8 1-3-3-8-1zM12 6v14', site: 'M4 15a8 8 0 0 1 16 0M2 15h20v3H2zM10 7V4h4v3', exam: 'M6 5h12v16H6zM9 3h6v4H9zM9 12l2 2 4-4M9 18h6', me: 'M12 4a4 4 0 1 0 .01 0M4 21q0-8 8-8t8 8', doc: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6', cube: 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9', eye: 'M2 12q10-14 20 0-10 14-20 0zM12 9a3 3 0 1 0 .01 0',
  gauge: 'M4 16a8 8 0 1 1 16 0M12 16l4-6M4 20h16', talk: 'M4 5h16v11h-9l-5 4v-4H4z', note: 'M6 3h12v18H6zM3 7h5M3 12h5M3 17h5M11 8h4M11 12h4', back: 'M15 5l-7 7 7 7', next: 'M9 5l7 7-7 7', close: 'M5 5l14 14M19 5L5 19', pin: 'M9 3h6l-1 7 4 4H6l4-4zM12 14v7', check: 'M5 12l5 5L19 7', star: 'M12 3l2.8 5.8 6.2.9-4.5 4.4 1.1 6.3-5.6-3-5.6 3 1.1-6.3L3 9.7l6.2-.9z', light: 'M12 3v3M5 6l2 2M19 6l-2 2M8 13a4 4 0 1 1 8 0q0 2-2 4h-4q-2-2-2-4zM10 20h4', time: 'M12 4a8 8 0 1 0 .01 0M12 8v5l3 2', pen: 'M4 20l1-5L16 4l4 4L9 19zM14 6l4 4', gear: 'M12 9a3 3 0 1 0 .01 0M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2 2M16.4 16.4l2 2M5.6 18.4l2-2M16.4 7.6l2-2'
};
export const icon = (k, f) => `<svg class="ic" viewBox="0 0 24 24" fill="${f || 'none'}" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${I[k] || ''}"/></svg>`;
