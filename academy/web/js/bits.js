// 複数の画面で使う部品
import { html, raw, src, date } from './ui.js';
import { glyph, stamp, icon, today } from './art.js';
import { fig } from './fig.js';

export const ic = (k, f) => raw(icon(k, f));
export const F = (f, cls = '') => (f ? raw(fig(f).replace('class="fig', `class="${cls} fig`)) : '');
export const floors = (l, big, neu = 0) => html`<span class="floors ${big ? 'big' : ''}" role="img" aria-label="★${l.filter(x => x === true || x === 3).length} / 5">${l.map((x, i) => html`<i class="${x === true || x === 3 ? 'on' : ''} ${neu && i >= l.filter(y => y === true || y === 3).length - neu && (x === true || x === 3) ? 'new' : ''}"></i>`)}</span>`;
export const mark = ok => raw(ok ? '<svg class="mk" viewBox="0 0 26 26" role="img" aria-label="正解"><circle cx="13" cy="13" r="9.5" fill="none" stroke="#c5341f" stroke-width="4"/></svg>' : '<svg class="mk" viewBox="0 0 26 26" role="img" aria-label="不正解"><path d="M5 5l16 16M21 5L5 21" stroke="#54666c" stroke-width="4" stroke-linecap="round"/></svg>');
export const LV = ['入門', '初級', '中級', '上級', '最上級'], KIND = { ins: '検査', aud: '監査', exam: '試験' };

/** 見逃した異常の札。tip=見分け方を札に書くか（案内役が話す時は書かない） */
export const wanted = (t, when = '明日、別の問題で再挑戦できます。', tip = true) => html`<article class="wanted"><p class="cap">${t.again ? 'また見逃した異常' : '見逃した異常'}</p>${raw(glyph(t.g))}<h3>${t.real}</h3><p class="sub">通称「${t.name}」</p>${tip ? html`<p class="then"><b>見分け方</b>${t.tip}</p>` : ''}${when && html`<p class="sub">${when}</p>`}</article>`;
/** 日を置いて見抜いた時 */
export const caught = t => html`<article class="wanted got"><p class="cap">前に見逃した異常を、見抜きました</p>${raw(glyph(t.g))}<h3>${t.real}</h3>${raw(stamp('発見', t.kept ? '図鑑入り' : `${t.lv} / 3`, today(), 'in'))}
  <div class="then"><b>${t.days} 日前のあなた</b><span>「${t.from?.label}」で${t.from?.said ? `「${t.from.said}」を選んで` : ''}見逃しました。</span></div>
  <p>話は違っても、異常の中身は同じでした。</p><p class="sub">${t.kept ? '3 回続けて見抜いたので、異常図鑑に登録しました。' : `あと ${3 - t.lv} 回見抜くと、異常図鑑に登録です。次は ${t.next} 日後に、別の問題で出ます。`}</p></article>`;
export const gain = g => (!g || !(g.stars?.length || g.titles?.length || g.rank || g.opens?.length) ? '' : html`${(g.opens || []).map(o => html`<section class="opengate"><p>${o.lv === 4 ? '奥の門が開きました' : '任される仕事が広がりました'}</p><h2>${o.name}</h2><ul>${o.cases.map(c => html`<li>${c.title}</li>`)}</ul><a class="btn" href="#/site/${o.track}">現場を見る</a></section>`)}${!(g.stars?.length || g.titles?.length || g.rank) ? '' : html`<section class="gain">${(g.stars || []).map(s => html`<div><p>${s.hall}に灯がともりました</p>${floors([0, 1, 2, 3, 4].map(i => i < s.to), true, s.to - s.from)}<p><b>${s.name} ★${s.to}</b></p></div>`)}${(g.titles || []).map(t => html`<div><p>称号を得ました</p><h2>${t.name}</h2><p>${t.d}</p></div>`)}${g.rank ? html`<div><p>昇格しました</p><h2>${g.rank}</h2></div>` : ''}</section>`}`);
export const fore = f => (f ? html`<p class="fore">次の再挑戦は ${f.days === 1 ? '明日' : `${f.days} 日後`}${f.n > 1 ? `、${f.n} 件` : ''}</p>` : '');
export const srcs = src, day = date;

/** 評価の札 D・C・B・A・S */
export const gradeB = g => (g ? html`<span class="gr ${g}" role="img" aria-label="評価 ${g}">${g}</span>` : html`<span class="gr no" role="img" aria-label="まだ">－</span>`);
