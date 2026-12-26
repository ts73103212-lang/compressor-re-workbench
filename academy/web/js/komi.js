// コミさんの絵（仮）。写真や絵ができたら、web/img/komi-<ポーズ>.webp を置いて READY に名前を足すと、そちらに替わる
// ポーズ: front ふつう / stern 渋い顔 / angry 怒る / smile ほめる / great 大喜び / back 後ろ姿
const INK = '#2a2f33', SKIN = '#e9b88f', SK2 = '#d79f75', GRAY = '#a9b0b3', WHITE = '#fbfbf9', SH = '#d8dcdc', BLUE = '#2f9fe0', NAVY = '#1c46b4';
export const READY = new Set([]);
const o = `stroke="${INK}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"`;
const p = (d, f = 'none', x = o) => `<path d="${d}" fill="${f}" ${x}/>`;
const line = (d, c = INK, w = 3) => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
function body(pose) {
  const arms = { angry: p('M58 262Q28 282 40 326L62 330Q58 300 78 288Z', WHITE) + p('M172 262Q206 246 206 206L184 202Q182 228 158 244Z', WHITE) + p('M184 202a13 13 0 0 1 24-6q3 9-4 14z', SKIN) + line('M196 194V170', SKIN, 11) + line('M190 194V172a6 6 0 0 1 12 0v22'),
    great: p('M62 258Q30 236 26 190L48 186Q54 220 80 240Z', WHITE) + p('M168 258Q200 236 204 190L182 186Q176 220 150 240Z', WHITE) + `<circle cx="36" cy="178" r="13" fill="${SKIN}" ${o}/><circle cx="194" cy="178" r="13" fill="${SKIN}" ${o}/>`,
    smile: p('M58 262Q34 290 40 330L62 330Q62 304 78 290Z', WHITE) + `<circle cx="51" cy="338" r="12" fill="${SKIN}" ${o}/>` + p('M172 262Q204 268 208 226L188 220Q182 240 160 244Z', WHITE) + p('M188 222a13 13 0 1 1 20 6z', SKIN) + line('M194 208V190', SKIN, 11) + line('M188 210V192a6 6 0 0 1 12 0v16'),
    back: p('M58 262Q34 290 44 338L64 336Q62 304 78 290Z', WHITE) + p('M172 262Q196 290 186 338L166 336Q168 304 152 290Z', WHITE) }[pose];
  const fold = p('M56 262Q34 292 52 312Q84 326 126 306L118 288Q92 298 76 290Z', WHITE) + p('M174 262Q196 292 178 312Q146 328 104 316L108 298Q136 304 154 290Z', WHITE) + `<circle cx="126" cy="296" r="11" fill="${SKIN}" ${o}/><circle cx="100" cy="307" r="11" fill="${SKIN}" ${o}/>`;
  return p('M66 336Q64 390 70 418H108L115 366L122 418H160Q166 390 164 336Z', NAVY) + p('M64 412H110V436Q88 446 60 436Q58 420 64 412ZM166 412H120V436Q142 446 170 436Q172 420 166 412Z', '#26292c')
    + p('M62 254Q84 236 115 236Q146 236 168 254Q176 300 168 346H62Q54 300 62 254Z', WHITE) + p('M64 292Q62 320 64 344H78Q70 316 74 292ZM166 292Q168 320 166 344H152Q160 316 156 292Z', NAVY, '') + (pose === 'back' ? line('M80 268Q115 276 150 268', SH) : line('M115 250V344', SH) + p('M92 238L115 262L138 238L130 232H100Z', '#eef1f1') + p('M78 276h24v8H78zM128 276h24v8h-24z', BLUE)) + (arms || fold);
}
function head(pose) {
  if (pose === 'back') return p('M44 128Q36 196 74 220Q115 236 156 220Q194 196 186 128Z', GRAY) + line('M74 178Q82 206 78 214M115 184V224M156 178Q148 206 152 214', '#8b9396') + hat(true);
  const up = pose === 'smile' || pose === 'great', a = pose === 'angry', s = pose === 'stern';
  const brow = a ? line('M66 136L100 152M164 136L130 152', GRAY, 11) : s ? line('M68 142L100 148M162 142L130 148', GRAY, 10) : up ? line('M68 142Q84 130 100 140M162 142Q146 130 130 140', GRAY, 10) : line('M68 144Q84 137 100 143M162 144Q146 137 130 143', GRAY, 10);
  const eye = up ? line('M72 164Q84 152 96 164M134 164Q146 152 158 164', INK, 4.5) : `<ellipse cx="84" cy="163" rx="6.5" ry="${a ? 6 : 8}" fill="${INK}"/><ellipse cx="146" cy="163" rx="6.5" ry="${a ? 6 : 8}" fill="${INK}"/><circle cx="86.500" cy="160" r="2" fill="#fff"/><circle cx="148.500" cy="160" r="2" fill="#fff"/>`;
  const mouth = a ? p('M94 202Q115 190 136 202Q138 222 115 222Q92 222 94 202Z', '#7c2b22') + p('M99 202Q115 194 131 202V207H99Z', '#fff', '') : pose === 'great' ? p('M90 200H140Q138 226 115 226Q92 226 90 200Z', '#7c2b22') + p('M94 201H136V207H94Z', '#fff', '') : up ? line('M96 204Q115 218 134 204', INK, 3.5) : s ? line('M100 210Q115 203 130 210', INK, 3.5) : line('M100 207H130', INK, 3.5);
  return p('M46 128Q22 142 40 178Q44 190 56 186ZM184 128Q208 142 190 178Q186 190 174 186Z', SKIN) + p('M46 122Q42 226 115 232Q188 226 184 122Z', SKIN) + p('M44 128Q38 158 50 176L58 140ZM186 128Q192 158 180 176L172 140Z', GRAY) + (up ? '<ellipse cx="66" cy="184" rx="11" ry="6" fill="#e58f6d" opacity=".55"/><ellipse cx="164" cy="184" rx="11" ry="6" fill="#e58f6d" opacity=".55"/>' : '') + line('M60 172l-8 5M61 179l-7 7M170 172l8 5M169 179l7 7', SK2, 2.4) + (a || s ? line('M111 140v10M119 140v10', SK2, 2.6) : '')
    + brow + eye + p('M108 166Q104 184 110 186H120Q126 184 122 166', SKIN, `stroke="${SK2}" stroke-width="3" stroke-linecap="round"`) + mouth + p('M115 188Q98 184 84 198Q100 206 115 197Q130 206 146 198Q132 184 115 188Z', GRAY) + hat(false)
    + (a ? line('M196 70l-14 12M206 90l-18 0M192 52l-8 14', '#cf3b2b', 6) : pose === 'great' ? '<g fill="#ffcf70" stroke="#b9821e" stroke-width="2"><path d="M20 80l5 12 12 5-12 5-5 12-5-12-12-5 12-5zM206 60l4 10 10 4-10 4-4 10-4-10-10-4 10-4z"/></g>' : '');
}
const hat = b => p('M36 126Q30 34 115 26Q200 34 194 126Z', WHITE) + p('M98 28Q115 18 132 28L134 66H96Z', '#f1f3f3') + p(b ? 'M38 104Q115 88 192 104L194 118Q115 102 36 118Z' : 'M37 106Q58 98 78 95L80 108Q58 111 36 119ZM193 106Q172 98 152 95L150 108Q172 111 194 119Z', BLUE, '') + p('M26 126Q115 104 204 126Q210 136 202 142Q115 118 28 142Q20 136 26 126Z', '#eef1f1');
export const komiSvg = pose => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 230 460" width="230" height="460">${body(pose)}${head(pose)}</svg>`;
