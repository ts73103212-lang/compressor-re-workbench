// 案内役のベル子と、指導役のコミさん。出方は設定で変えられる（0 なし / 1 ひかえめ / 2 ふつう / 3 いつも一緒）
import { html } from './ui.js';
export const WHO = { bell: 'ベル子', komi: 'コミさん' };
export const MODES = [['1', 'ひかえめ', 'ホームと、終わった時だけ声をかけます'], ['2', 'ふつう', '加えて、間違えた時に声をかけます'], ['3', 'いつも一緒', '問題の間も、進み具合の上を一緒に歩きます'], ['0', '出さない', '絵を出しません。コミさんの講評と辞書は、文字だけになります']];
let level = 2; export const setGuide = n => { level = n ?? 2; }; export const guideOn = n => level >= n;
// komi: front ふつう / stern 横目（C 評価）/ angry 怒る / smile ほめる / great 大喜び / back 立ち去る。絵は web/img/<名前>-<表情>.webp
const POSE = { bell: ['front', 'turn', 'side', 'back'], komi: ['front', 'stern', 'angry', 'smile', 'great', 'back'] }, WIDE = { bell: 230, komi: 264 };
export function img(who, pose) {
  const p = POSE[who]?.includes(pose) ? pose : 'front'; return globalThis.KQA_IMG?.[`${who}-${p}`] || `/img/${who}-${p}.webp`;
}
/** 顔と吹き出し。min=この設定以上で出す */
export const guide = (min, who, t, pose = 'front') => (level < min || !t ? '' : html`<div class="gd ${who}"><span class="gdp"><img src="${img(who, pose)}" alt="" width="${WIDE[who]}" height="460"></span><p><b>${WHO[who]}</b><span>${t}</span></p></div>`);
/** 全身の立ち絵 */
export const stand = (min, who, pose = 'front', cls = '') => (level < min ? '' : html`<img class="stand ${cls}" src="${img(who, pose)}" alt="" width="${WIDE[who]}" height="460">`);
