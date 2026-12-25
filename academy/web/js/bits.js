// 複数の画面で使う部品
import { html, raw, src, date } from './ui.js';
import { glyph, stamp, icon, today } from './art.js';
import { fig } from './fig.js';

export const ic = (k, f) => raw(icon(k, f));
export const F = (f, cls = '') => (f ? raw(fig(f).replace('class="fig', `class="${cls} fig`)) : '');
export const floors = (l, big, neu = 0) => html`<span class="floors ${big ? 'big' : ''}" role="img" aria-label="★${l.filter(x => x === true || x === 3).length} / 5">${l.map((x, i) => html`<i class="${x === true || x === 3 ? 'on' : ''} ${neu && i >= l.filter(y => y === true || y === 3).length - neu && (x === true || x === 3) ? 'new' : ''}"></i>`)}</span>`;
export const mark = ok => raw(ok ? '<svg class="mk" viewBox="0 0 26 26" role="img" aria-label="正解"><circle cx="13" cy="13" r="9.5" fill="none" stroke="#c5341f" stroke-width="4"/></svg>' : '<svg class="mk" viewBox="0 0 26 26" role="img" aria-label="不正解"><path d="M5 5l16 16M21 5L5 21" stroke="#54666c" stroke-width="4" stroke-linecap="round"/></svg>');
export const LV = [, '初級', '中級', '上級'], KIND = { ins: '検査', aud: '監査', exam: '試験' };

/** 見逃した異常の手配書 */
export const wanted = (t, when = '明日、別の製品に化けて戻ってきます。') => html`<article class="wanted"><p class="cap">${t.again ? '再び逃走中' : '手配書'}</p>${raw(glyph(t.g))}<h3>${t.name}</h3><p>${t.real}</p><p class="then"><b>見分け方</b>${t.tip}</p>${when && html`<p class="sub">${when}</p>`}</article>`;
/** 日を置いて見抜いた時 */
export const caught = t => html`<article class="wanted got"><p class="cap">目撃情報の異常を、見抜きました</p>${raw(glyph(t.g))}<h3>${t.name}</h3>${raw(stamp('確保', t.kept ? '標本入り' : `${t.lv} 回目`, today(), 'in'))}
  <div class="then"><b>${t.days} 日前のあなた</b><span>「${t.from?.label}${(t.from?.label || '').length >= 60 ? '…' : ''}」で${t.from?.said ? `「${t.from.said}」を選んで` : ''}見逃しました。</span></div>
  <p>同じ正体が、別の話に化けていました。<br><strong>${t.real}</strong></p><p class="sub">${t.kept ? '3 回続けて見抜いたので、標本室に収めました。' : `次は ${t.next} 日後に、また別の姿で現れます。`}</p></article>`;
export const gain = g => (!g || !(g.stars?.length || g.titles?.length || g.rank) ? '' : html`<section class="gain">${(g.stars || []).map(s => html`<div><p>${s.hall}に灯がともりました</p>${floors([0, 1, 2, 3, 4].map(i => i < s.to), true, s.to - s.from)}<p><b>${s.name} ★${s.to}</b></p></div>`)}${(g.titles || []).map(t => html`<div><p>称号を得ました</p><h2>${t.name}</h2><p>${t.d}</p></div>`)}${g.rank ? html`<div><p>昇格しました</p><h2>${g.rank}</h2></div>` : ''}</section>`);
export const fore = f => (f ? html`<p class="fore">次の目撃情報は ${f.days === 1 ? '明日' : `${f.days} 日後`}${f.n > 1 ? `、${f.n} 件` : ''}</p>` : '');
export const srcs = src, day = date;
