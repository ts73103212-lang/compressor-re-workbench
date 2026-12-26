// 案内役の 2 人。ミナ=案内、カイ=先輩検査員。出方は設定で変えられる（0 なし / 1 案内だけ / 2 案内とヒント / 3 いつも一緒）
import { html } from './ui.js';
export const WHO = { mina: 'ミナ', kai: 'カイ' };
export const MODES = [['1', 'ひかえめ', 'ホームと、終わった時だけ声をかけます'], ['2', 'ふつう', '加えて、間違えた時と現場でヒントを出します'], ['3', 'いつも一緒', '問題の間も、進み具合の上を一緒に歩きます'], ['0', '出さない', '絵も声かけも出しません']];
let level = 2; export const setGuide = n => { level = n ?? 2; }; export const guideOn = n => level >= n;
export const img = (who, pose) => globalThis.KQA_IMG?.[`${who}-${pose}`] || `/img/${who}-${pose}.webp`;
/** 顔と吹き出し。min=この設定以上で出す */
export const guide = (min, who, t, pose = 'front') => (level < min || !t ? '' : html`<div class="gd"><span class="gdp"><img src="${img(who, pose)}" alt="" width="230" height="460"></span><p><b>${WHO[who]}</b><span>${t}</span></p></div>`);
/** 全身の立ち絵 */
export const stand = (min, who, pose = 'front', cls = '') => (level < min ? '' : html`<img class="stand ${cls}" src="${img(who, pose)}" alt="" width="230" height="460">`);
