// 辞書（あいまい検索）と、ことばの基礎（入門の 4 択）
import { html, raw, md, put, $, on, api, run, sheet, src, date, chime } from './ui.js';
import { stamp, today } from './art.js';
import { ic, F, LV, KIND, gain, fore } from './bits.js';
import { guide, img, guideOn } from './guide.js';
import { qhtml, feedback, shell } from './learn.js';
import { go } from './main.js';

// ---- コミさんが答える。最上級の現場では本人がいないので、もらった手帳を引く ----
let ALONE = false;
const HI = t => [`おう、「${t}」か。`, `「${t}」やな。ええ質問や。`, `「${t}」か。現場でよう出てくるで。`, `「${t}」な。わしも最初は分からんかった。`], BYE = ['ひとことで言うたら、こういうことや。', '分からんまま進むより、聞くほうがずっとええ。', '次に現物を見る時、思い出してみ。', '人に説明できたら、本物やで。'];
const pickOf = (l, t) => l[[...t].reduce((n, c) => n + c.codePointAt(0), 0) % l.length];
const komiSay = (h, pose = 'smile') => (ALONE ? html`<div class="memo"><p class="sub">コミさんにもろた手帳より</p>${h}</div>` : html`<div class="ksay">${guideOn(1) ? html`<span class="gdp"><img src="${img('komi', pose)}" alt="" width="230" height="460"></span>` : ''}<div class="bubble"><b>コミさん</b>${h}</div></div>`);
// ---- 1 語の説明 ----
const termH = t => html`<header><p class="sub">${t.sn}</p><h2>${/[一-龠々A-Za-z0-9]/.test(t.t) ? html`<ruby>${t.t}<rt>${t.r || t.y}</rt></ruby>` : t.t}</h2>${t.al.length ? html`<p class="sub">ほかの呼び方：${t.al.filter(a => !/^[ぁ-ゖー]+$/.test(a)).join('、') || t.al.join('、')}</p>` : ''}</header>
  ${komiSay(html`${ALONE ? '' : html`<p>${pickOf(HI(t.t), t.t)}</p>`}<p class="lead"><b>${t.d}</b></p>${t.fig ? F(t.fig) : ''}<p>${md(t.m)}</p>${ALONE ? '' : html`<p>${pickOf(BYE, t.t + 'x')}</p>`}`)}<p>${src(t.src)}</p>
  ${t.lessons.length ? html`<section><h3>この言葉が出てくる学習</h3>${t.lessons.map(l => html`<button class="item plain" data-a="lesson" data-id="${l.id}"><span><b>${l.t}</b><small>${l.at ? `${date(l.at)}に学習` : 'まだ学んでいません・約 3 分'}</small></span>${ic('next')}</button>`)}</section>` : ''}
  ${t.cases.length ? html`<section><h3>使う現場</h3>${t.cases.map(c => html`<p class="sub"><span class="badge">${LV[c.lv]}${KIND[c.kind]}</span> ${c.t}</p>`)}</section>` : ''}
  ${t.rel.length ? html`<section><h3>関連する言葉</h3><div class="tags">${t.rel.map(r => html`<button class="chip" data-a="term" data-id="${r.id}">${r.t}</button>`)}</div></section>` : ''}`;
/** 1 語をその場で開く。学習や問題の途中でも、画面はそのまま */
export const openTerm = id => run(async () => { const t = await api('term', { id }); sheet(html`<article class="term">${termH(t)}</article><button class="btn" data-a="close">閉じる</button>`, { label: t.t, onAct: acts }); });
const acts = { term: d => openTerm(d.id), lesson: (d, b, e, close) => { close(); go(`lesson/${d.id}`); } };
const openSolved = id => run(async () => { const q = await api('solved', { id }), a = q.type === 'choice' ? q.right[0] : q.type === 'read' ? q.right : q.right; sheet(html`<p class="sub">${q.sn}・前に解いた問題</p>${qhtml(q, a, q)}${feedback(q, q, false)}<button class="btn" data-a="close">閉じる</button>`, { label: '前に解いた問題' }); });

// ---- 検索 ----
const row = w => html`<button class="item plain" data-a="term" data-id="${w.id}"><span><b>${w.t}</b><small>${w.d}</small></span>${ic('next')}</button>`;
const resultH = r => (r.cats ? html`${r.recent.length ? html`<section><h2>最近調べた言葉</h2><div class="tags">${r.recent.map(w => html`<button class="chip" data-a="term" data-id="${w.id}">${w.t}</button>`)}</div></section>` : komiSay(html`<p>${ALONE ? '困った時に引けるように、言葉を書き留めてあります。' : '何でも聞きや。うろ覚えでも、ひらがなでも、だいたい分かるで。'}</p>`, 'front')}
    <section><h2>分類から探す</h2><div class="tags">${r.cats.map(c => html`<a class="chip" href="#/dictlist/${c.id}">${c.name}<small>${c.n}</small></a>`)}</div></section>`
  : html`${r.terms.length ? html`<section class="col">${komiSay(r.exact ? html`<p>${ALONE ? html`<b>${r.terms[0].t}</b>` : pickOf(HI(r.terms[0].t), r.terms[0].t)}</p><p><b>${r.terms[0].d}</b></p><p>${md(r.terms[0].m)}</p><button class="btn small" data-a="term" data-id="${r.terms[0].id}">もっと詳しく</button>` : html`<p>${ALONE ? 'ぴったりの言葉は、載っていません。近い言葉です。' : 'ぴったりは出てけえへんな。このへんのことか？'}</p>`, r.exact ? 'smile' : 'front')}${r.terms.length > (r.exact ? 1 : 0) ? html`<div>${r.exact ? html`<h2>近い言葉</h2>` : ''}${r.terms.slice(r.exact ? 1 : 0).map(row)}</div>` : ''}</section>` : ''}
    ${r.lessons.length ? html`<section><h2>学習</h2>${r.lessons.map(l => html`<button class="item plain" data-a="lesson" data-id="${l.id}"><span><b>${l.t}</b><small>${l.at ? `${date(l.at)}に学習・${l.take}` : `${l.sn}・まだ学んでいません`}</small></span>${ic('next')}</button>`)}</section>` : ''}
    ${r.qs.length ? html`<section><h2>前に解いた問題</h2>${r.qs.map(q => html`<button class="item plain" data-a="solved" data-id="${q.id}"><span><b>${q.t}</b><small>${date(q.at)}・${q.ok ? '正解' : '不正解'}</small></span>${ic('next')}</button>`)}</section>` : ''}
    ${r.traps.length ? html`<section><h2>気をつけたい異常</h2>${r.traps.map(t => html`<div class="fact"><h3>${t.t}</h3><p>${t.tip}</p></div>`)}</section>` : ''}
    ${r.terms.length || r.lessons.length || r.qs.length || r.traps.length ? '' : komiSay(html`<p>${ALONE ? '載っていません。短く区切るか、ひらがなで引いてみてください。' : 'すまん、それはわしも聞いたことないわ。短う区切るか、ひらがなで聞いてくれるか。'}</p>`, 'stern')}`);
/** 検索の箱と結果。host に置く。q=最初の言葉 */
function finder(host, q, focus) {
  put(host, html`<label class="find">${ic('search')}<span class="sr">調べる言葉</span><input type="search" enterkeyhint="search" autocomplete="off" autocapitalize="off" placeholder="例 ようせつ、SS400、チューブシート" value="${q || ''}"></label><div class="res" aria-live="polite"></div>`);
  const i = $('input', host), r = $('.res', host); let n = 0, tm = 0;
  const look = async () => { const my = ++n; try { const x = await api('dict', { q: i.value }); if (my === n && r.isConnected) { put(r, resultH(x)); host.dispatchEvent(new CustomEvent('found', { detail: i.value })); } } catch (e) { if (my === n) put(r, html`<p>${e.message}</p>`); } };
  i.oninput = () => { clearTimeout(tm); tm = setTimeout(look, 140); }; i.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) { clearTimeout(tm); look(); i.blur(); } }; look(); if (focus) i.focus({ preventScroll: true });
}
export async function dict(m, [q = ''], ok) {
  if (!ok()) return; ALONE = false; put(m, html`<div class="page"><header class="head"><a class="icb" href="#/library" aria-label="戻る">${ic('back')}</a><h1>コミさんに聞く<small class="sub">　辞書</small></h1></header><div id="fd" class="col" style="gap:16px"></div></div>`);
  const h = $('#fd', m); h.addEventListener('found', e => { history.replaceState(null, '', e.detail ? `#/dict/${encodeURIComponent(e.detail)}` : '#/dict'); }); finder(h, q, !q && matchMedia('(min-width:900px)').matches);
  on(m, { term: d => openTerm(d.id), lesson: d => go(`lesson/${d.id}`), solved: d => openSolved(d.id) });
}
/** 学習や現場の途中で、画面を離れずに調べる */
export function dictSheet(alone) { ALONE = alone === true; const s = sheet(html`<h2>${ALONE ? 'コミさんの手帳' : 'コミさんに聞く'}</h2><div id="fs" class="col" style="gap:14px;min-height:46vh;align-content:start"></div>`, { label: '辞書', onAct: { term: d => openTerm(d.id), solved: d => openSolved(d.id), lesson: (d, b, e, c) => { c(); go(`lesson/${d.id}`); } } }); finder($('#fs', s.el), '', true); }
export async function dictList(m, [s], ok) {
  const d = await api('dictList', { s }); if (!ok()) return; put(m, html`<div class="page"><header class="head"><a class="icb" href="#/dict" aria-label="戻る">${ic('back')}</a><h1>${d.name}のことば</h1></header><p class="sub">${d.terms.length} 語・五十音順</p><div class="grid2 tight">${d.terms.map(row)}</div></div>`); on(m, { term: x => openTerm(x.id), lesson: x => go(`lesson/${x.id}`) });
}

// ---- ことばの基礎 ----
export async function words(m, _, ok) {
  const d = await api('words'); if (!ok()) return;
  put(m, html`<div class="page"><header class="head"><a class="icb" href="#/library" aria-label="戻る">${ic('back')}</a><h1>ことばの基礎</h1></header><p class="sub">「◯◯とは？」を 4 つから選ぶだけ。1 回 5 問、約 1 分です。${`正解した言葉 ${d.ok} / ${d.of}`}</p>
    <button class="hero" data-a="go" data-h="word"><span><small>5 問・約 1 分</small><b>おまかせで始める</b></span>${ic('word')}</button>
    <section><h2>分類を選ぶ</h2><div class="grid2 tight">${d.cats.map(c => html`<button class="item" data-a="go" data-h="word/${c.id}"><span><b>${c.name}</b><span class="pbar" role="img" aria-label="${c.of} 語のうち ${c.ok} 語"><i style="width:${c.ok / c.of * 100}%"></i></span></span><small class="num" style="flex:none">${c.ok} / ${c.of}</small></button>`)}</div></section>
    <a class="item" href="#/dict">${ic('search')}<span><b>コミさんに聞く</b><small>出てくる言葉は、すべてコミさんが答えてくれます</small></span>${ic('next')}</a></div>`);
  on(m, { go: x => go(x.h) });
}
export async function word(m, [s = ''], ok) {
  let r = await api('wordStart', { s }); if (!ok()) return; const ui = shell(m), out = () => go(s ? `subject/${s}` : ''); let i = 0, a = null, g = null;
  const base = { x: () => go('words'), dict: dictSheet };
  function show() {
    const q = r.qs[i]; ui.bar((i + (g ? 1 : 0)) / r.qs.length); ui.cnt(`${i + 1} / ${r.qs.length}`);
    put(ui.in, html`<p class="sub">${q.sn}${q.done && !g ? '・前に正解した言葉' : ''}</p>${qhtml(q, a, g)}${g ? feedback(q, g) : ''}`); put(ui.foot, g ? html`<div class="row act"><button class="btn quiet" data-a="more">コミさんに聞く</button><button class="btn main" data-a="next">${g.end ? '結果を見る' : '次へ'}</button></div>` : html`<p class="cap">押すと、すぐに答えが出ます</p>`);
    on(m, { ...base, pick: x => { if (g) return; a = +x.i; run(async () => { g = await api('wordAnswer', { run: r.run, i, a }); chime(g.ok); show(); ui.react(g.ok); const f = $('#fb', ui.in); f?.scrollIntoView({ block: 'nearest' }); f?.focus({ preventScroll: true }); }); }, more: () => openTerm(g.term), next: () => { if (g.end) return end(); i++; a = g = null; show(); ui.body.scrollTop = 0; } });
  }
  function end() {
    const e = g; ui.bar(1); ui.cnt(''); put(ui.in, html`<div class="mid">${raw(stamp('ことばの基礎', `${e.hit} / ${e.n}`, today(), 'in'))}</div><h2 style="text-align:center">${e.hit === e.n ? '全問正解です' : e.hit ? '間違えた言葉は、次の回の最初に出ます' : 'ここからです。同じ言葉がもう一度出ます'}</h2>
      <div class="col"><p class="sub" style="text-align:center">${r.s ? `${r.name}で正解した言葉` : '正解した言葉'}　<b class="num">${e.all.ok} / ${e.all.of}</b></p><span class="pbar big" role="img" aria-label="${e.all.of} 語のうち ${e.all.ok} 語"><i style="width:${e.all.ok / e.all.of * 100}%"></i></span></div>${gain(e.gain)}${guide(1, 'bell', e.hit === e.n ? '次は 3 分の学習で、使い方まで見てみませんか。' : '言葉がわかると、図面も話も追いやすくなります。')}`);
    put(ui.foot, html`<div class="row act"><button class="btn" data-a="x">終える</button><button class="btn main" data-a="again">もう 5 問</button></div>`); ui.body.scrollTop = 0;
    on(m, { ...base, x: out, again: () => run(async () => { r = await api('wordStart', { s }); i = 0; a = g = null; show(); ui.body.scrollTop = 0; }) });
  }
  show(); void fore;
}
