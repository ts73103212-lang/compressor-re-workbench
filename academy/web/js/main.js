// 入口・経路・外枠
import { html, raw, put, $, on, api, run, setAuthLost, closeSheet, toast, setSound } from './ui.js';
import { icon, campus } from './art.js';
import * as S from './screens.js';
import * as L from './learn.js';
import * as K from './case.js';
import * as D from './dict.js';
import { share } from './share.js';
import { setGuide, stand } from './guide.js';
import { licence } from './licence.js';

export const app = { user: null, info: null, set: {} };
// テスト版（アーティファクト用）は、会社名と、番号・パスワードの欄を出さない
const BRAND = globalThis.KQA_TRIAL ? ['QUALITY ACADEMY', 'テスト版'] : ['KOBELCO', 'QUALITY ACADEMY'];
const TABS = [['', 'ホーム', 'home'], ['library', '図書館', 'book'], ['site', '現場', 'site'], ['exams', '試験場', 'exam'], ['me', '自分', 'me']];
const ROUTES = {
  '': [S.home, 0], library: [S.library, 1], subject: [S.subject, 1], site: [S.site, 2], exams: [S.exams, 3], rank: [S.rank, 3], me: [S.me, 4], zukan: [S.zukan, 4], share: [share, 4], dict: [D.dict, 1], dictlist: [D.dictList, 1], words: [D.words, 1], record: [S.record, 4], settings: [S.settings, 4], licence: [licence, 4],
  word: [D.word], lesson: [L.lesson], quick: [L.quick], exam: [L.exam], case: [K.play]
};
export const go = h => { if (location.hash === '#/' + h) route(); else location.hash = '#/' + h; };
export const redo = () => route();
export function applySet(set) { app.set = set; setSound(set?.snd ?? 1); setGuide(set?.guide ?? 2); document.documentElement.classList.toggle('big', set?.size === 'l'); document.body.dataset.hand = set?.hand || 'r'; }

let turn = 0, clean = null; const pos = {};
async function route() {
  const my = ++turn, main = $('#main'); closeSheet(); if (clean) { try { clean(); } catch { /* 片付けの失敗は無視 */ } clean = null; }
  if (!app.user) return gate();
  const [k = '', ...rest] = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent), r = ROUTES[k] || ROUTES[''], tab = r[1];
  nav(tab); main.onclick = null; main.oninput = null; main.onkeydown = null; main.className = '';
  const alive = () => my === turn;
  try {
    const c = await r[0](main, rest, alive); if (!alive()) { if (typeof c === 'function') c(); return; } clean = typeof c === 'function' ? c : null;
    if (tab !== undefined) { main.scrollTop = pos[location.hash] || 0; main.focus({ preventScroll: true }); }
  } catch (e) {
    if (!alive() || e.code === 401) return; if (!e.code) console.error(e);
    put(main, html`<div class="page"><h1>開けませんでした</h1><p>${e.message}</p><button class="btn main" data-a="re">もう一度読み込む</button><a class="btn" href="#/">ホームへ戻る</a></div>`); on(main, { re: route }); if (tab === undefined) nav(0);
  }
}
let badge = 0; export const setBadge = n => { badge = n; const e = $('nav.tabs'); if (e) nav(+e.dataset.t); };
function nav(tab) {
  let n = $('nav.tabs'); if (tab === undefined) { n?.remove(); delete document.body.dataset.nav; return; }
  document.body.dataset.nav = 1; if (!n) { n = document.createElement('nav'); n.className = 'tabs'; n.setAttribute('aria-label', '主なページ'); $('#app').append(n); } n.dataset.t = tab;
  put(n, html`<div class="brand">${BRAND[0]}<br>${BRAND[1]}</div>${TABS.map(([h, t, i], j) => html`<a href="#/${h}" ${raw(j === tab ? 'aria-current="page"' : '')}>${raw(icon(i))}<span>${t}</span>${j === 0 && badge ? html`<i aria-label="再挑戦 ${badge} 件">${badge}</i>` : ''}</a>`)}`);
}

// ---- 入口 ----
function gate(mode) {
  const main = $('#main'); $('nav.tabs')?.remove(); delete document.body.dataset.nav; let emp = '', name = ''; try { emp = localStorage.getItem('kqa-emp') || ''; name = localStorage.getItem('kqa-name') || ''; } catch { /* 保存できない端末 */ }
  mode ||= emp ? 'login' : 'login'; const reg = mode === 'reg', dark = (app.info?.subjects || []).map((s, i) => ({ ...s, n: 0, floors: [i % 4 === 1 ? 2 : 0, i % 3 === 0 ? 1 : 0, 0, 0, 0] }));
  put(main, html`<div class="gate"><div class="pic">${raw(campus(dark, 3, 60, false))}<div class="ttl"><h1>${BRAND[0]}<br>${BRAND[1]}</h1><p>気づきを、根拠にする 3 分。</p></div><div class="duo">${stand(0, 'bell')}${stand(0, 'komi', 'smile')}</div></div>
    ${globalThis.KQA_TRIAL ? html`<form novalidate><p>操作を確かめるためのテスト版です。番号やパスワードは要りません。</p><p class="err" role="alert"></p><button type="button" class="btn main" data-a="demo">はじめる</button><p class="sub">人物・会社・製品・数値は、すべて架空です。${globalThis.KQA_NOSAVE ? 'この開き方では、閉じると記録が消えます。' : '記録は、このブラウザの中だけに残ります。'}</p></form>` : html`<form novalidate><div class="seg" role="group" aria-label="入り方"><button type="button" data-a="login" aria-pressed="${!reg}">ログイン</button><button type="button" data-a="reg" aria-pressed="${reg}">はじめて登録</button></div>
    <div class="two"><label><span>従業員番号</span><input name="emp" inputmode="numeric" autocomplete="username" maxlength="12" value="${emp}" placeholder="例 123456"></label><label><span>苗字</span><input name="name" autocomplete="family-name" maxlength="12" value="${name}" placeholder="例 灘"></label></div>
    ${reg ? html`<p class="regname"><span>登録名</span><b id="rn">—</b></p><label><span>入館パスワード <small>社内の案内にあります</small></span><input name="code" type="password" autocomplete="off"></label><label><span>自分のパスワード <small>8 文字以上で、新しく決める</small></span><input name="pw" type="password" autocomplete="new-password"></label>` : html`<label><span>パスワード</span><input name="pw" type="password" autocomplete="current-password"></label>`}
    <p class="err" role="alert"></p><button class="btn main">${reg ? '登録して入る' : '入る'}</button>
    ${app.info?.demo && !reg ? html`<button type="button" class="btn quiet" data-a="demo">登録せずに、おためしで入る</button>` : ''}
    ${app.info?.offline ? html`<p class="sub">${reg && app.info.entryHint ? html`入館パスワードは <b>${app.info.entryHint}</b>（仮）。` : ''}${globalThis.KQA_NOSAVE ? html`<b>この開き方では、閉じると記録が消えます。</b>PC のブラウザで開くと、記録が残ります。` : '記録は、この端末の中だけに残ります。'}通信はしません。ふだん使うパスワードは入れないでください。</p>` : ''}
    <p class="sub">神戸製鋼所の社員専用です。${app.info?.offline ? '' : '成績や弱点は、本人だけに表示します。順位で公開するのは、上位 10 人の苗字と点だけです。'}</p></form>`}</div>`);
  const f = $('form', main), rn = () => { const e = $('#rn', main); if (e) e.textContent = f.emp.value.trim() || f.name.value.trim() ? `${f.emp.value.trim()} ${f.elements.name.value.trim()}` : '—'; };
  if (globalThis.KQA_TRIAL) main.oninput = null; else main.oninput = () => { if (reg) { const e = $('#rn', main); e.textContent = `${f.emp.value.trim()} ${f.elements.name.value.trim()}`.trim() || '—'; } $('.err', main).textContent = ''; }; if (!globalThis.KQA_TRIAL) rn();
  const enter = (m, a) => run(async () => {
    try { const r = await api(m, a); app.user = r.user; try { localStorage.setItem('kqa-emp', r.user.emp); localStorage.setItem('kqa-name', r.user.name); } catch { /* 保存できない端末 */ } if (location.hash.length > 2 && !/^#\/(subject|site|exams|library|me|dict|words)/.test(location.hash)) history.replaceState(null, '', '#/'); await boot(); }
    catch (e) { const el = $('.err', main); if (el) { el.textContent = e.message; el.scrollIntoView({ block: 'nearest' }); } else throw e; }
  });
  f.onsubmit = e => { e.preventDefault(); const v = Object.fromEntries(new FormData(f)); if (!v.emp || !v.name || !v.pw || (reg && !v.code)) { $('.err', main).textContent = 'まだ入力していない欄があります'; return; } enter(reg ? 'register' : 'login', v); };
  on(f, { login: () => gate('login'), reg: () => gate('reg'), demo: () => enter('login', { emp: '900001', name: '灘', pw: 'academy-demo' }) });
}
setAuthLost(() => { if (app.user) { app.user = null; toast('ログインの期限が切れました。もう一度入ってください'); } gate(); });
export async function leave() { await api('logout'); app.user = null; try { localStorage.removeItem('kqa-emp'); localStorage.removeItem('kqa-name'); } catch { /* 保存できない端末 */ } history.replaceState(null, '', '#/'); gate(); }

async function boot() {
  app.info ||= await api('info');
  try { const h = await api('home'); app.user = h.user; applySet(h.set); app.home = h; setBadge(h.due); } catch (e) { if (e.code !== 401) throw e; app.user = null; }
  route();
}
addEventListener('scroll', e => { if (e.target.id === 'main') pos[location.hash] = e.target.scrollTop; }, true);
addEventListener('hashchange', route);
addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('[role=button][data-a]')) { e.preventDefault(); e.target.dispatchEvent(new MouseEvent('click', { bubbles: true })); } });
boot().catch(e => { put($('#main'), html`<div class="page"><h1>つながりませんでした</h1><p>${e.message}</p><button class="btn main" id="re">もう一度つなぐ</button></div>`); $('#re').onclick = () => location.reload(); });
