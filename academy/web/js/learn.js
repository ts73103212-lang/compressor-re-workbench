// 学習・今日の 3 分・試験
import { html, raw, md, put, $, on, api, run, ask, toast, src, mmss, sheet } from './ui.js';
import { stamp, today } from './art.js';
import { ic, F, mark, wanted, caught, gain, fore, floors } from './bits.js';
import { viewer } from './view3d.js';
import { app, go } from './main.js';
import { revised } from './screens.js';

// ---- 1 問の表示。st.a=選んだ答え、g=採点結果 ----
export const answered = (q, a) => (q.type === 'read' ? String(a ?? '').trim() !== '' : q.type === 'order' ? a?.length === q.o.length : q.type === 'multi' ? a?.length > 0 : a != null);
export function qhtml(q, a, g) {
  const T = { multi: '当てはまるものを、すべて選ぶ', order: '正しい順に押す（もう一度押すと取り消し）', read: '目盛を読んで、数字を入れる' }[q.type], r = g && Array.isArray(g.right) ? g.right : [];
  const o = q.type === 'read' ? html`<label><span class="sr">読み取った値</span><input data-in inputmode="decimal" enterkeyhint="done" autocomplete="off" placeholder="${`例 ${q.step < .02 ? '12.34' : '12.35'}`}" value="${a ?? ''}" ${raw(g ? 'readonly' : '')}></label><p class="sub">単位 ${q.unit}。最小の刻みは ${q.step}</p>`
    : html`<div class="opts">${q.o.map((t, i) => { const on = q.type === 'choice' ? a === i : (a || []).includes(i), n = q.type === 'order' ? (g ? r.indexOf(i) : (a || []).indexOf(i)) : 0, cls = g ? (q.type === 'order' ? '' : r.includes(i) ? 'good' : on ? 'bad' : '') : ''; return html`<button class="opt ${q.type === 'multi' ? 'sq' : ''} ${q.type === 'order' ? 'ord' : ''} ${cls}" data-a="pick" data-i="${i}" aria-pressed="${!!on}" ${raw(g ? 'disabled' : '')}>${q.type === 'order' ? html`<span class="n ${n < 0 ? 'e' : ''}">${n < 0 ? '' : n + 1}</span>` : ''}<span>${t}${g && cls === 'good' ? html`<span class="sr">（正解）</span>` : ''}${g && on && q.type !== 'order' ? html` <small class="sub">あなたの答え</small>` : ''}</span></button>`; })}</div>`;
  return html`${q.scene ? html`<p class="scenebox">${md(q.scene)}</p>` : ''}${q.fig ? figOf(q.fig) : ''}${q.q ? html`<p class="q">${md(q.q)}</p>` : ''}${T ? html`<p class="sub">${T}</p>` : ''}${o}`;
}
const figOf = f => (f.k === 'model' ? html`<div class="v3d" data-model="${f.m}" style="height:260px"><p class="tip">なぞると回ります</p></div>` : F(f));
export function models(el) { const l = [...el.querySelectorAll('[data-model]')].filter(h => !h.dataset.up).map(h => { h.dataset.up = 1; return viewer(h, h.dataset.model).catch(() => put(h, html`<p class="load">3D を表示できない端末です</p>`)); }); return () => l.forEach(p => p.then(v => v?.dispose?.())); }
export const pick = (q, a, i) => { i = +i; if (q.type === 'choice') return i; const l = [...(a || [])], k = l.indexOf(i); if (k >= 0) l.splice(k, 1); else l.push(i); return l; };
export const feedback = (q, g, focus = true) => html`<section class="ans ${g.ok ? 'ok' : ''}" ${raw(focus ? 'id="fb" tabindex="-1"' : '')}><h3>${mark(g.ok)}${g.ok ? '正解' : q.type === 'read' ? `正しくは ${g.right} ${q.unit}` : q.type === 'order' ? '順番が違います' : '違います'}</h3>${g.ng ? html`<p>${md(g.ng)}</p>` : ''}<p>${md(g.why)}</p>${src(g.src)}</section>`;
const reveal = el => { const f = $('#fb', el); if (!f) return; f.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); f.focus({ preventScroll: true }); };
const shell = (m, p, onClose) => { m.className = 'flow'; put(m, html`<div class="top"><button class="icb" data-a="x" aria-label="中断して戻る">${ic('close')}</button><div class="bar" role="progressbar" aria-label="進み具合"><i style="width:${p * 100}%"></i></div><span class="num sub" id="cnt"></span></div><div class="body" tabindex="-1"><div class="in"></div></div><div class="foot"><div></div></div>`); return { body: $('.body', m), in: $('.in', m), foot: $('.foot>div', m), bar: x => { $('.bar i', m).style.width = x * 100 + '%'; }, cnt: t => { $('#cnt', m).textContent = t; } }; };
const twoBtn = dis => html`<p class="cap">${dis ? '答えを選ぶと、押せるようになります' : '自信のほどで答える'}</p><div class="row act"><button class="btn" data-a="lo" ${raw(dis ? 'disabled' : '')}>迷いあり</button><button class="btn main" data-a="hi" ${raw(dis ? 'disabled' : '')}>確信あり</button></div>`;

/** 1 問ずつ答えて、すぐ解説が出る形。send(a, conf) が採点結果を返す */
function ask1(m, ui, q, send, next, { badge = '', nextT = '次へ' } = {}) {
  let a, g = null, drop = () => {}; const draw = () => { drop(); put(ui.in, html`${badge}${qhtml(q, a, g)}${g ? html`${feedback(q, g)}${g.caught ? caught(g.caught) : ''}${g.lost ? html`${g.lost.hi ? html`<p class="sub">「確信あり」で外した異常は、いちばん見つけにくい相手です。</p>` : ''}${wanted(g.lost)}` : ''}` : ''}`); drop = models(ui.in); }, foot = () => put(ui.foot, g ? html`<button class="btn main" data-a="next">${nextT}</button>` : twoBtn(!answered(q, a)));
  const sub = conf => run(async () => { if (!answered(q, a)) return; g = await send(a, conf); draw(); foot(); reveal(ui.in); });
  draw(); foot(); ui.body.scrollTop = 0; m.oninput = e => { if (e.target.matches('[data-in]')) { const was = answered(q, a); a = e.target.value.normalize('NFKC'); if (was !== answered(q, a)) foot(); } };
  m.onkeydown = e => { if (e.key === 'Enter' && e.target.matches('[data-in]')) e.target.blur(); };
  return { pick: d => { if (g) return; const t = ui.body.scrollTop, i = d.i; a = pick(q, a, i); draw(); foot(); ui.body.scrollTop = t; $(`[data-i="${i}"]`, ui.in)?.focus({ preventScroll: true }); }, lo: () => sub('lo'), hi: () => sub('hi'), next: () => { drop(); next(g); }, drop: () => drop() };
}

// ---- 学習 ----
export async function lesson(m, [id], ok) {
  const L = await api('lesson', { id }); if (!ok()) return; const N = 1 + L.cards.length + L.drill.length + 1, ui = shell(m); let step = Math.min(L.step, N - 1), H = {}, w = null, drop = () => {};
  const save = () => api('lessonStep', { id, step }).catch(() => {}), nx = () => { step++; save(); show(); }, base = { x: () => go(app.home?.first ? '' : `subject/${L.s.id}`) }, bind = a => { H = a; on(m, { ...base, ...a }); };
  function show() {
    drop(); drop = () => {}; ui.bar(step / N); ui.cnt(`${Math.min(step + 1, N)} / ${N}`); ui.body.scrollTop = 0; m.oninput = null;
    if (step === 0) {
      let a = null; const h = L.hook, q = { ...h, type: 'choice' }; const d = () => { put(ui.in, html`<p class="sub">${L.s.name}</p><h1>${L.title}</h1><p class="scenebox">${md(h.scene)}</p>${F(h.fig)}<p class="q">${md(h.q)}</p><div class="opts">${h.o.map((t, i) => html`<button class="opt ${a != null && i === h.a ? 'good' : a === i ? 'bad' : ''}" data-a="p" data-i="${i}" aria-pressed="${a === i}" ${raw(a != null ? 'disabled' : '')}><span>${t}</span></button>`)}</div>${a != null ? html`<section class="ans ${a === h.a ? 'ok' : ''}" id="fb" tabindex="-1"><h3>${a === h.a ? '見抜きました' : 'ここが今日の一つです'}</h3><p>${md(h.reveal)}</p></section>` : ''}`); put(ui.foot, a == null ? html`<p class="cap">まず予想を。外れても、成績には関係ありません</p>` : html`<button class="btn main" data-a="n">なぜそうなるかを見る</button>`); }; void q; d(); bind({ p: x => { a = +x.i; d(); reveal(ui.in); }, n: nx });
    } else if (step <= L.cards.length) {
      const c = L.cards[step - 1]; put(ui.in, html`<h2>${c.h}</h2><p class="lead">${md(c.t)}</p>${c.fig ? figOf(c.fig) : ''}${src(c.src)}`); put(ui.foot, html`<div class="row act"><button class="btn" data-a="b">前へ</button><button class="btn main" data-a="n">${step === L.cards.length ? '確かめる' : '次へ'}</button></div>`); drop = models(ui.in); bind({ b: () => { step--; show(); }, n: nx });
    } else if (step <= L.cards.length + L.drill.length) {
      const i = step - L.cards.length - 1; w = ask1(m, ui, L.drill[i], (a, conf) => api('lessonAnswer', { id, i, a, conf }), nx); drop = w.drop; bind(w);
    } else if (step === N - 1) {
      put(ui.in, html`<h2>自分の言葉で残す</h2><p class="q">${md(L.say.q)}</p><textarea id="say" maxlength="600" aria-label="自分の説明" placeholder="一文でかまいません。後輩に話すつもりで"></textarea><p class="sub">5 日後に、この説明を今の自分が読み返して直します。</p>`); put(ui.foot, html`<div class="row act"><button class="btn quiet" data-a="skip">書かずに終える</button><button class="btn main" data-a="say">残す</button></div>`);
      bind({ skip: done, say: () => run(async () => { const t = $('#say').value, r = await api('lessonSay', { id, t }), n = r.hit.filter(Boolean).length; put(ui.in, html`<h2>${n === r.pts.length ? '要点がそろっています' : n ? 'いい説明です。足すならここ' : '残しました。要点はここです'}</h2><p class="quote">${t}</p><ul class="pts">${r.pts.map((p, i) => html`<li class="${r.hit[i] ? 'on' : ''}">${p}</li>`)}</ul><p class="sub">印は、書いた言葉から機械的に付けています。言い方が違うだけのこともあります。</p><div class="scenebox"><b>説明の例</b><p>${r.model}</p></div>`); put(ui.foot, html`<button class="btn main" data-a="fin">終える</button>`); ui.body.scrollTop = 0; bind({ fin: done }); }) });
    }
  }
  const done = () => run(async () => {
    const r = await api('lessonDone', { id }); drop(); ui.bar(1); ui.cnt('');
    put(ui.in, html`<div style="display:flex;justify-content:center;padding-top:6px">${raw(stamp(L.s.short, '修了', today(), 'in'))}</div><p class="takeb">${r.take}</p>${gain(r.gain) || html`<div class="col"><p class="sub">${r.s.hall}</p>${floors(r.floors, true)}</div>`}${fore(r.forecast)}`);
    put(ui.foot, html`<div class="row act"><button class="btn" data-a="home">今日はここまで</button>${r.next ? html`<button class="btn main" data-a="nx">次の一つ</button>` : html`<button class="btn main" data-a="sb">科目を見る</button>`}</div>`); ui.body.scrollTop = 0; bind({ home: () => go(''), x: () => go(''), nx: () => go(`lesson/${r.next.id}`), sb: () => go(`subject/${L.s.id}`) });
  });
  show(); return () => drop();
}

// ---- 今日の 3 分 ----
export async function quick(m, _, ok) {
  let r = await api('quickStart'); if (!ok()) return; const ui = shell(m); let drop = () => {};
  const next = async () => { r = await api('quickGet', { run: r.run }); show(); };
  function show() {
    drop(); drop = () => {}; const x = { x: () => go('') };
    if (r.end) {
      ui.bar(1); ui.cnt(''); put(ui.in, html`<div style="display:flex;justify-content:center;padding-top:6px">${raw(stamp('今日の3分', `${r.ok} / ${r.n}`, today(), 'in'))}</div>${r.caught.length ? html`<p class="takeb">${r.caught.length === 1 ? `「${r.caught[0].name}」を見抜きました` : `異常を ${r.caught.length} 種、見抜きました`}</p>` : html`<h2 style="text-align:center">${r.ok === r.n ? 'すべて見抜きました' : '見逃しは、次に見抜くための手がかりです'}</h2>`}${r.lost.length ? html`<p>手配中：${r.lost.map(l => l.name).join('、')}</p>` : ''}${gain(r.gain)}${fore(r.forecast)}`);
      put(ui.foot, html`<div class="row act"><button class="btn" data-a="x">終える</button><button class="btn main" data-a="more">もう 3 問</button></div>`); on(m, { ...x, more: () => run(async () => { r = await api('quickStart'); show(); }) }); return;
    }
    ui.bar(r.i / r.n); ui.cnt(`${r.i + 1} / ${r.n}`); ui.body.scrollTop = 0;
    if (r.k === 'note') {
      const n = r.note; put(ui.in, html`<h2>${n.days} 日前のあなたの説明です</h2><p class="q">${n.q}</p><p class="quote">${(n.rev.at(-1) || n).t}</p><label><span>今の自分なら、こう直す</span><textarea id="rv" maxlength="600"></textarea></label>`); put(ui.foot, html`<div class="row act"><button class="btn quiet" data-a="skip">今日はしない</button><button class="btn main" data-a="rv">書き直す</button></div>`);
      const send = t => run(async () => { const o = await api('quickAnswer', { run: r.run, i: r.i, t }); if (o.skip) return next(); put(ui.in, revised(o)); $('[data-a=ok]', ui.in)?.remove(); put(ui.foot, html`<button class="btn main" data-a="nx">次へ</button>`); ui.body.scrollTop = 0; on(m, { ...x, nx: () => run(next) }); }); on(m, { ...x, skip: () => send(''), rv: () => { const t = $('#rv').value.trim(); if (t.length < 5) return toast('5 文字以上で書いてください'); send(t); } }); return;
    }
    const w = ask1(m, ui, r.q, (a, conf) => api('quickAnswer', { run: r.run, i: r.i, a, conf }), () => run(next), { badge: html`<p class="sub">${r.q.sn}</p>`, nextT: r.i + 1 >= r.n ? '結果を見る' : '次へ' }); drop = w.drop; on(m, { ...x, ...w });
  }
  show(); return () => drop();
}

// ---- 試験 ----
export async function exam(m, [id], ok) {
  let d = await api('examGet', { run: id }); if (!ok()) return; if (d.done) return result(m, d.res);
  const ui = shell(m), skew = d.now - Date.now(), A = d.ans; let i = Math.max(0, d.qs.findIndex((q, k) => !answered(q, A[k]))), drop = () => {}, st = 0, dead = false; const left = () => Math.max(0, (d.end - Date.now() - skew) / 1000), save = k => api('examSave', { run: id, i: k, a: A[k] }).then(r => { if (r.done) fin(true); }).catch(e => toast(`保存できませんでした：${e.message}`));
  const draw = () => { drop(); const q = d.qs[i]; put(ui.in, html`<p class="sub">${d.title}</p>${qhtml(q, A[i])}`); drop = models(ui.in); ui.bar(d.qs.filter((q, k) => answered(q, A[k])).length / d.total); put(ui.foot, html`<div class="row act"><button class="btn" data-a="list" style="flex:.7">${i + 1} / ${d.total}</button>${i + 1 < d.total ? html`<button class="btn main" data-a="n">${answered(q, A[i]) ? '次へ' : '後で答える'}</button>` : html`<button class="btn main" data-a="fin">提出へ</button>`}</div>`); };
  const flush = () => { if (st) { clearTimeout(st.t); const k = st.i; st = 0; return save(k); } }, to = k => { flush(); i = k; draw(); ui.body.scrollTop = 0; };
  async function fin(forced) { if (dead) return; await flush(); const n = d.qs.filter((q, k) => !answered(q, A[k])).length; if (!forced && !await ask('提出しますか', '提出する', n ? `まだ答えていない問題が ${n} 問あります。` : '提出すると、答えは変えられません。')) return; await run(async () => { const r = await api('examFinish', { run: id }); dead = true; clearInterval(tm); if (forced) toast('時間になったので、提出しました'); if (ok()) result(m, r); }); }
  const tick = () => { const s = left(); ui.cnt(mmss(s)); $('#cnt', m).style.color = s < 60 ? '#c5341f' : ''; if (s <= 0 && !dead) fin(true); }, tm = setInterval(tick, 500);
  m.oninput = e => { if (e.target.matches('[data-in]')) { A[i] = e.target.value.normalize('NFKC'); if (st) clearTimeout(st.t); const k = i; st = { i: k, t: setTimeout(() => { st = 0; save(k); }, 700) }; const b = $('[data-a=n]', ui.foot); if (b) b.textContent = A[i].trim() ? '次へ' : '後で答える'; } };
  draw(); tick();
  on(m, { x: async () => { await flush(); if (await ask('いったん閉じますか', '閉じる', '答えは保存されています。ただし、試験の時間は止まりません。')) go('exams'); }, pick: x => { A[i] = pick(d.qs[i], A[i], x.i); save(i); const t = ui.body.scrollTop; draw(); ui.body.scrollTop = t; $(`[data-i="${x.i}"]`, ui.in)?.focus({ preventScroll: true }); }, n: () => to(i + 1), fin: () => fin(false),
    list: () => sheet(html`<h2>問題を選ぶ</h2><div class="shelf" style="grid-template-columns:repeat(5,1fr)">${d.qs.map((q, k) => html`<button class="btn small ${k === i ? 'main' : answered(q, A[k]) ? 'quiet' : ''}" style="width:100%" data-a="to" data-k="${k}" aria-label="${k + 1} 問目${answered(q, A[k]) ? '（回答済み）' : '（未回答）'}">${k + 1}</button>`)}</div><p class="sub">色が付いている番号は、回答済みです。</p><button class="btn" data-a="fin">提出へ</button>`, { label: '問題の一覧', onAct: { to: (x, b, e, c) => { c(); to(+x.k); }, fin: (x, b, e, c) => { c(); setTimeout(() => fin(false), 200); } } }) });
  return () => { dead = true; clearInterval(tm); drop(); if (st) { clearTimeout(st.t); api('examSave', { run: id, i: st.i, a: A[st.i] }).catch(() => {}); } };
}
function result(m, r) {
  const ui = shell(m), ng = r.items.filter(x => !x.ok); ui.bar(1);
  put(ui.in, html`<div class="score">${raw(stamp(r.kind === 'cert' ? '科目試験' : r.official ? '公式試験' : '練習', r.kind === 'cert' ? (r.pass ? '合格' : '再挑戦') : `${r.score}`, today(), 'in'))}<div><p class="sub">${r.title}</p><p class="t num">${r.ok}<small> / ${r.total} 問正解</small></p><p class="sub num">かかった時間 ${mmss(r.secs)}</p></div></div>${r.kind === 'cert' && !r.pass ? html`<p>75% 以上で★がつきます。次は別の問題も出ます。</p>` : ''}${gain(r.gain)}
    ${r.lost.length ? html`<section class="col"><h2>手配された異常</h2><p class="sub">明日から、別の話に化けて現れます。</p><div class="lostrow">${r.lost.map(l => wanted(l, ''))}</div></section>` : ''}
    <section class="col"><h2>${ng.length ? '答え合わせ' : '全問正解です'}</h2>${[...ng, ...r.items.filter(x => x.ok)].map(q => html`<details class="jd" ${raw(q === ng[0] ? 'open' : '')}><summary>${mark(q.ok)}<span>${q.q}</span>${ic('next')}</summary><div class="bd">${qhtml({ ...q, q: '' }, q.a, q)}${feedback(q, q, false)}</div></details>`)}</section>`); const drop = models(ui.in);
  put(ui.foot, html`<div class="row act"><button class="btn" data-a="x">試験場へ</button>${r.official ? html`<button class="btn main" data-a="rk">順位を見る</button>` : html`<button class="btn main" data-a="home">ホームへ</button>`}</div>`); ui.body.scrollTop = 0;
  on(m, { x: () => go('exams'), home: () => go(''), rk: () => go(`rank/exam/${r.key}`) }); return drop;
}
