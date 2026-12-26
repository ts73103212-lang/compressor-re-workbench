// タブのある画面: ホーム・図書館・現場・試験場・順位・自分
import { html, raw, put, $, on, api, run, sheet, ask, toast, src, mmss, ago, date, chime } from './ui.js';
import { campus, glyph, stamp, today } from './art.js';
import { ic, F, floors, LV, KIND, caught, gain, fore, gradeB } from './bits.js';
import { app, go, redo, applySet, setBadge, leave } from './main.js';
import { guide, guideOn, stand, MODES } from './guide.js';
import { backupH, backupActs } from './share.js';

const until = ms => { const h = Math.max(0, (ms - Date.now()) / 36e5); return h > 48 ? `あと ${Math.floor(h / 24)} 日` : h > 1 ? `あと ${Math.floor(h)} 時間` : 'まもなく終了'; };
const head = (t, back, right) => html`<header class="head">${back !== undefined ? html`<a class="icb" href="#/${back}" aria-label="戻る">${ic('back')}</a>` : ''}<h1>${t}</h1>${right || ''}</header>`;

// ---- ホーム ----
export async function home(m, _, ok) {
  const h = await api('home'); if (!ok()) return; app.home = h; app.user = h.user; applySet(h.set); setBadge(h.due);
  const cards = [], R = { sim: r => `case/${r.run}`, exam: r => `exam/${r.run}`, quick: () => 'quick', lesson: r => `lesson/${r.id}` };
  for (const r of h.resume) cards.push({ s: r.k === 'exam' ? '試験の途中です' : '続きから', t: r.t, d: r.sub, go: R[r.k](r), k: r.k });
  const q = !h.resume.some(r => r.k === 'quick');
  if (h.due && q) cards.splice(h.resume[0]?.k === 'exam' ? 1 : 0, 0, { s: `再挑戦 ${h.due} 件`, t: '前に見逃した異常が、別の問題で出ています', d: '約 3 分', go: 'quick', call: 1, k: 'eye' });
  if (h.first && h.words.of) cards.push({ s: '最初の一歩・約 1 分', t: 'ことばの基礎 5 問', d: '4 つから選ぶだけ', go: 'word', k: 'word' });
  if (h.lesson && !h.resume.some(r => r.k === 'lesson')) cards.push({ s: '3 分で一つ学ぶ', t: h.lesson.t, d: h.lesson.s, go: `lesson/${h.lesson.id}`, k: 'lesson' });
  if (h.hidden === 'open' && !h.resume.length) cards.splice(1, 0, { s: '奥の門が開いています', t: '最上級の現場へ', d: '', go: 'site', k: 'gate' });
  if (h.caseFirst && !h.resume.some(r => r.k === 'sim')) cards.push({ s: `はじめての現場・約 ${h.caseFirst.est} 分`, t: h.caseFirst.t, d: '初級', go: 'site', k: 'sim' });
  if (q && !h.due && !h.first) cards.push({ s: '今日の 3 問', t: '学んだことを、別の話で確かめる', d: '約 3 分', go: 'quick', k: 'quick' });
  if (!cards.length) cards.push({ s: '次の現場へ', t: '検査・監査の案件を選ぶ', d: '', go: 'site', k: 'sim' });
  const I = { sim: 'site', exam: 'exam', quick: 'eye', lesson: 'book', eye: 'eye', word: 'word', gate: 'gate' }, [a, ...b] = cards;
  const f = h.forecast, voice = h.first ? '案内役のベル子です。まずは下の大きなボタンから、1 分だけどうぞ。' : h.due ? '前に見逃した異常です。今日は見つけられるはず。' : h.back >= 2 ? `${h.back} 日ぶりですね。続きは残してあります。` : h.hidden === 'open' ? '奥の門が開きました。現場をのぞいてみてください。' : f ? `次の再挑戦は${f.days === 1 ? '明日' : ` ${f.days} 日後`}です。${h.next ? `昇格まで、あと ★${h.next.n}。` : ''}` : h.next ? `あと ★${h.next.n} で「${h.next.name}」です。` : 'わからない言葉は、いつでも辞書で引けます。';
  put(m, html`<div class="home"><div class="sky">${raw(matchMedia('(min-width:900px)').matches ? campus(h.lamps, h.total, h.max).replace('xMidYMax slice', 'xMidYMax meet') : campus(h.lamps, h.total, h.max))}<div class="who"><div><h1>${h.user.name}さん</h1><p>${h.back >= 2 ? `${h.back} 日ぶりです。おかえりなさい` : h.rank}</p></div><p class="big num">★${h.total}<small> / ${h.max}</small></p></div></div>
    <section class="today" aria-label="今日の学び">${guide(1, 'bell', voice)}<button class="hero ${a.call ? 'call' : ''}" data-a="go" data-h="${a.go}"><span><small>${a.s}${a.d ? `・${a.d}` : ''}</small><b>${a.t}</b></span>${ic(I[a.k])}</button>
    ${b.slice(0, 2).map(x => html`<button class="item" data-a="go" data-h="${x.go}">${ic(I[x.k])}<span><small>${x.s}${x.d ? `・${x.d}` : ''}</small><b>${x.t}</b></span></button>`)}
    <div class="pairb"><a class="item" href="#/words">${ic('word')}<span><b>ことばの基礎</b><small class="num">${h.words.ok} / ${h.words.of} 語</small></span></a><a class="item" href="#/dict">${ic('search')}<span><b>コミさんに聞く</b><small>辞書・学んだ事</small></span></a></div>
    ${h.goal ? html`<a class="item goalb" href="#/site/${h.goal.t}">${ic('site')}<span><small>次の目標：${h.goal.lv === 4 ? '奥の門を開く' : `${h.goal.name}に出る`}</small><b>${h.goal.need[0].t}</b></span><span class="num pt">${h.goal.need[0].have} / ${h.goal.need[0].need}</span></a>` : ''}${guideOn(1) ? '' : f && !h.due ? fore(f) : h.next ? html`<p class="fore">あと ★${h.next.n} で「${h.next.name}」に昇格</p>` : ''}
    ${h.demo ? html`<div class="demo"><span>おためし用：日付や段階を進めて試せます${h.skew ? `（いま +${h.skew} 日）` : ''}</span><button class="btn small" data-a="skip">1 日進める</button><button class="btn small" data-a="open">${h.all ? '現場の条件を元に戻す' : '全部の現場を開く'}</button></div>` : ''}</section></div>`);
  on(m, { go: d => go(d.h), skip: () => run(async () => { await api('skip', { days: 1 }); toast('学習の日付を 1 日進めました'); redo(); }), open: () => run(async () => { const r = await api('demoOpen'); toast(r.all ? '全部の現場を開きました。最上級もあります' : '現場の条件を、元に戻しました'); redo(); }) });
}

// ---- 図書館 ----
export async function library(m, _, ok) {
  const l = await api('library'); if (!ok()) return;
  put(m, html`<div class="page">${head('図書館')}<a class="find as" href="#/dict">${ic('search')}<span>コミさんに聞く（言葉や、前に学んだこと）</span></a><a class="item" href="#/words">${ic('word')}<span><b>ことばの基礎</b><small>「アーク溶接とは？」を 4 択で。1 回 1 分の入門</small></span>${ic('next')}</a><p class="sub">学習は 1 回 3 分ほど。★が増えると、建物の窓に灯がともります。</p><div class="col grid2">${l.map(s => html`<a class="item" href="#/subject/${s.id}">${floors([0, 1, 2, 3, 4].map(i => i < s.n))}<span><b>${s.name}</b><small>学習 ${s.done} / ${s.of}・ことば ${s.words.ok} / ${s.words.of}</small></span>${ic('next')}</a>`)}</div></div>`);
}
export async function subject(m, [id], ok) {
  const s = await api('subject', { id }); if (!ok()) return; const n = s.stars.filter(x => x.ok).length, nx = s.lessons.find(l => !l.done);
  put(m, html`<div class="page">${head(s.name, 'library')}<div class="col"><p class="sub">${s.hall}</p>${floors(s.stars.map(x => x.ok), true)}</div>
    ${nx ? html`<button class="hero" data-a="go" data-h="lesson/${nx.id}"><span><small>次の学習・約 3 分</small><b>${nx.title}</b></span>${ic('book')}</button>` : ''}
    <div class="grid2"><section>${s.words.of ? html`<button class="item" style="margin-bottom:14px" data-a="go" data-h="word/${s.id}">${ic('word')}<span><b>ことばの基礎 5 問</b><small>4 択・約 1 分。正解した言葉 ${s.words.ok} / ${s.words.of}</small></span>${ic('next')}</button>` : ''}<h2>学習</h2>${s.lessons.map((l, i) => html`<a class="item plain" href="#/lesson/${l.id}"><b class="num">${i + 1}</b><span><b>${l.title}</b>${l.take ? html`<small>${l.take}</small>` : ''}</span>${l.done ? html`<span class="badge" style="flex:none">修了</span>` : ic('next')}</a>`)}
      <button class="item" style="margin-top:14px" data-a="cert">${ic('exam')}<span><b>科目試験 ${s.nq} 問・${s.min} 分</b><small>${s.cert == null ? '75% 以上で★。何度でも受けられます' : `最高 ${Math.round(s.cert * 100)}%。何度でも受けられます`}</small></span></button></section>
    <section><h2>★の条件</h2><ul class="crit">${s.stars.map(x => html`<li class="${x.ok ? 'ok' : ''}"><i></i><div><b>${x.t}</b><p class="sub">${x.d}</p>${x.cases?.length ? html`<p class="sub">${x.cases.map(c => html`<span class="badge">${LV[c.lv]}${KIND[c.kind]}</span> ${c.title}${c.best ? `（最高 ${c.best}）` : ''}<br>`)}</p>` : ''}</div><span class="num">${x.ok ? '★' : x.show ? x.show : x.need === .75 ? (x.pct ? `${Math.round(x.pct * 100)}%` : '') : x.need > 100 ? x.pct || '' : `${x.have} / ${x.need}`}</span></li>`)}</ul></section></div></div>`);
  on(m, { go: d => go(d.h), cert: () => run(async () => { if (!await ask(`${s.name}の科目試験を始めますか`, '始める', `${s.nq} 問・${s.min} 分。途中で閉じても、時間は進みます。`)) return; const r = await api('examStart', { kind: 'cert', s: id }); if (r.resumed) toast('受験中の試験が残っていたので、その続きを開きます'); go(`exam/${r.run}`); }) });
}

// ---- 現場（案件の一覧） ----
const PIC = { flange: '<ellipse cx="37" cy="38" rx="31" ry="19" fill="#93a5a8"/><ellipse cx="37" cy="33" rx="31" ry="19" fill="#bcc8ca"/><ellipse cx="37" cy="31" rx="20" ry="12" fill="#93a5a8"/><ellipse cx="37" cy="28" rx="20" ry="12" fill="#d3dcdd"/><ellipse cx="37" cy="28" rx="12" ry="7" fill="#33474e"/><g fill="#33474e"><ellipse cx="12" cy="33" rx="3" ry="2"/><ellipse cx="62" cy="33" rx="3" ry="2"/><ellipse cx="22" cy="46" rx="3" ry="2"/><ellipse cx="52" cy="46" rx="3" ry="2"/><ellipse cx="37" cy="49" rx="3" ry="2"/></g>', plate: '<path d="M4 44L58 14l12 7L16 52z" fill="#bcc8ca"/><path d="M4 44l12 8v5L4 49zM16 52L70 21v5L16 57z" fill="#7f9298"/><path d="M31 37l5 3M38 33l5 3" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>', unit: '<path d="M4 54h66v7H4z" fill="#5d737a"/><rect x="8" y="37" width="17" height="15" rx="4" fill="#4f7f93"/><path d="M25 42h6v6h-6z" fill="#e0b03a"/><rect x="31" y="34" width="22" height="20" fill="#93a5a8"/><path d="M34 34V17h7v17zM44 34V21h6v13z" fill="#bcc8ca"/><path d="M37 17V9h24v31M47 21v-5h8" fill="none" stroke="#7f9298" stroke-width="3"/><rect x="55" y="38" width="13" height="9" rx="4" fill="#9db3a6"/><path d="M28 9h5v6h-5z" fill="#c8573f"/>', rod: '<path d="M6 46L52 18l5 8L11 54z" fill="#aeb9bc"/><path d="M52 18l10-6 5 8-10 6z" fill="#7f9298"/><path d="M6 46l-3 6 5 5 3-3z" fill="#7f9298"/>', impeller: '<ellipse cx="37" cy="36" rx="31" ry="20" fill="#93a5a8"/><ellipse cx="37" cy="31" rx="31" ry="20" fill="#bcc8ca"/><g stroke="#5d737a" stroke-width="2.4" fill="none"><path d="M37 26Q22 14 12 22M37 26Q40 10 28 12M37 26Q56 12 60 22M37 26Q62 28 60 40M37 26Q44 46 34 50M37 26Q18 34 14 42"/></g><ellipse cx="37" cy="27" rx="9" ry="6" fill="#5d737a"/><ellipse cx="37" cy="26" rx="4.5" ry="3" fill="#1d2a2f"/>', vessel: '<path d="M17 54v8M57 54v8" stroke="#5d737a" stroke-width="5"/><rect x="24" y="8" width="26" height="50" rx="13" fill="#93a5a8"/><path d="M24 20h26M24 46h26" stroke="#5d737a" stroke-width="2"/><path d="M50 28h11v-4h4v14h-4v-4H50zM24 38H14v-3h-4v10h4v-3h10z" fill="#7f9298"/>',
  gauge: '<path d="M32 50h10v10H32z" fill="#7f9298"/><circle cx="37" cy="29" r="23" fill="#7f9298"/><circle cx="37" cy="29" r="19" fill="#fff"/><path d="M24 42a18 18 0 1 1 26 0" fill="none" stroke="#33474e" stroke-width="2" stroke-dasharray="1.500 4"/><path d="M37 29L48 19" stroke="#c5341f" stroke-width="2.6" stroke-linecap="round"/><circle cx="37" cy="29" r="3" fill="#33474e"/>',
  valve: '<path d="M4 24h9v24H4zM61 24h9v24h-9z" fill="#7f9298"/><path d="M13 29q24-14 48 0v14q-24 14-48 0z" fill="#93a5a8"/><path d="M26 14h22v10H26z" fill="#bcc8ca"/><path d="M24 11h26v5H24z" fill="#5d737a"/><path d="M27 36h18M39 30l7 6-7 6" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>',
  pipe: '<path d="M10 30h54v14H10z" fill="#bcc8ca"/><path d="M4 22h7v30H4zM63 22h7v30h-7z" fill="#7f9298"/><path d="M33 12h9v18h-9z" fill="#93a5a8"/><path d="M28 6h19v7H28z" fill="#7f9298"/><path d="M11 28v18M63 28v18M31 30h13" stroke="#c98f4a" stroke-width="3" stroke-dasharray="2 1.500"/>',
  base: '<path d="M4 40L52 24l18 10L22 54z" fill="#93a5a8"/><path d="M4 40l18 14v8L4 48zM22 54L70 34v8L22 62z" fill="#6f8790"/><path d="M14 38l9-3 6 4-9 3zM30 33l9-3 6 4-9 3zM46 28l6-2 6 4-6 2zM26 46l9-3 5 3-9 4zM43 40l9-3 5 3-9 3z" fill="#eef4f4"/>',
  gearbox: '<path d="M6 34h62v22H6z" fill="#93a5a8"/><path d="M2 54h70v7H2z" fill="#6f8790"/><path d="M4 28h66v7H4z" fill="#bcc8ca"/><path d="M12 35a13 13 0 0 0 26 0zM42 35a9 9 0 0 0 18 0z" fill="#33474e"/><path d="M12 28a13 13 0 0 1 26 0M42 28a9 9 0 0 1 18 0" fill="none" stroke="#7f9298" stroke-width="2" stroke-dasharray="3 3"/>',
  hx: '<rect x="14" y="22" width="48" height="24" fill="#93a5a8"/><path d="M8 18h6v32H8zM62 18h6v32h-6z" fill="#5d737a"/><path d="M24 12h8v10h-8zM46 46h8v9h-8z" fill="#7f9298"/><path d="M20 46h7v12h-7zM36 46h7v12h-7z" fill="#5d737a"/><g fill="#fff"><circle cx="11" cy="24" r="1.600"/><circle cx="11" cy="30" r="1.600"/><circle cx="11" cy="36" r="1.600"/><circle cx="11" cy="42" r="1.600"/></g>',
  motor: '<rect x="16" y="18" width="42" height="32" rx="5" fill="#4f7f93"/><path d="M20 24h34M20 30h34M20 36h34M20 42h34" stroke="#3a6375" stroke-width="2"/><path d="M58 30h12v8H58z" fill="#bcc8ca"/><path d="M8 21h8v26H8z" fill="#3a6375"/><path d="M28 9h16v9H28z" fill="#5d737a"/><path d="M18 50h10v7H18zM46 50h10v7H46z" fill="#5d737a"/>',
  screw: '<path d="M4 54h66v7H4z" fill="#5d737a"/><rect x="7" y="34" width="20" height="17" rx="4" fill="#4f7f93"/><path d="M27 39h6v7h-6z" fill="#e0b03a"/><path d="M33 31h24v22H33z" fill="#93a5a8"/><path d="M36 36l5 12M42 36l5 12M48 36l5 12" stroke="#eef4f4" stroke-width="2.600"/><path d="M48 31V14h14v20" fill="none" stroke="#7f9298" stroke-width="3.500"/><rect x="58" y="36" width="12" height="17" rx="3" fill="#b9b08f"/><path d="M64 36V26H50" fill="none" stroke="#b9862e" stroke-width="2.400"/>' };
const picOf = m => html`<svg viewBox="0 0 74 66" aria-hidden="true">${raw(PIC[m] || PIC.rod)}</svg>`;
let TR = null;
export async function site(m, [t], ok) {
  const d = await api('cases'); if (!ok()) return; if (t) TR = t; const cur = d.tracks.find(x => x.id === TR) || d.tracks[0], all = d.tracks.flatMap(x => x.levels.flatMap(l => l.cases)), of = all.filter(c => c.official);
  const NOTE = { in: '検査場に届いた物を、合格にしてよいか決める', out: '相手の工場へ行き、限られた時間で見極める', aud: '会社のやり方そのものが、守られているかを確かめる' }, LN = { 1: 'コミさんに何度でも聞けます', 2: 'コミさんに聞くと 1 回 5 分', 3: 'コミさんに聞けるのは 3 回まで', 4: 'コミさんはいません' };
  const card = c => html`<button class="case" data-a="open" data-id="${c.id}">${picOf(c.model)}<span><small>${c.product}</small><b>${c.title}</b><small>${c.open ? html`<span class="badge go">続きあり</span>` : c.best ? html`最高 <b class="num" style="display:inline">${c.best}</b> 点` : `約 ${c.est} 分`}</small></span>${gradeB(c.grade)}</button>`;
  const needs = l => html`<ul class="needs">${l.need.map(n => html`<li class="${n.ok ? 'ok' : ''}"><span>${n.go && !n.ok ? html`<a href="#/${n.go}">${n.t}</a>` : n.t}</span><b class="num">${n.ok ? '済' : n.need > 1 ? `${n.have} / ${n.need}` : 'まだ'}</b></li>`)}</ul>`;
  const lock = l => (l.lv === 4 ? html`<section class="gateb">${ic('gate')}<div><b>奥に、閉じた門があります</b>${needs(l)}</div></section>` : html`<section class="lockb"><div class="sil">${l.hint.map(h => html`<figure>${picOf(h.model)}<figcaption>${h.product}</figcaption></figure>`)}</div><p><b>開く条件</b></p>${needs(l)}</section>`);
  put(m, html`<div class="page">${head('現場', undefined, html`<a class="btn small" href="#/rank/ins/1">順位</a>`)}
    <div class="path" role="group" aria-label="仕事の種類">${d.tracks.map((x, i) => html`${i ? html`<i aria-hidden="true"></i>` : ''}<button data-a="tr" data-t="${x.id}" aria-pressed="${x === cur}" class="${x.open ? '' : 'lock'}"><small>${x.open ? `Ａ以上 ${x.levels.reduce((n, l) => n + l.a, 0)} / ${x.levels.filter(l => l.open || l.lv < 4).reduce((n, l) => n + l.n, 0)}` : 'これから'}</small><b>${x.name}</b></button>`)}</div>
    <p class="sub">${NOTE[cur.id]}。行くたびに事情が変わります。</p>
    ${cur.levels.map(l => html`<section class="lvs ${l.lv === 4 && l.open ? 'top' : ''}"><h2>${LV[l.lv]}<small>${l.open ? `${LN[l.lv]}・Ａ以上 ${l.a} / ${l.n}` : ''}</small></h2>${l.open ? html`<div class="grid2 cases">${l.cases.map(card)}</div>` : lock(l)}</section>`)}
    <section><h2>評価の見方</h2><ul class="grades">${[['S', '見落としやすいリスクまで捉えた'], ['A', '判断も根拠もそろっている'], ['B', '大筋は合っている。詰めが要る'], ['C', '根拠と知識が足りない'], ['D', '何も控えずに判定した、または不良を通した']].map(([g, x]) => html`<li>${gradeB(g)}<span>${x}</span></li>`)}</ul></section>
    ${of.length ? html`<section><h2>今週の公式戦</h2><p class="sub">全員が同じ条件で、記録は最初の 1 回だけ。${until(d.end)}</p>${of.map(c => html`<button class="item plain" data-a="off" data-id="${c.id}"><span class="badge of" style="flex:none">${LV[c.lv]}${KIND[c.kind]}</span><span><b>${c.title}</b></span><b class="pt num">${c.official.st === 'done' ? c.official.score : c.official.st === 'open' ? '続きから' : '挑戦'}</b></button>`)}</section>` : ''}</div>`);
  const by = id => all.find(c => c.id === id);
  on(m, {
    tr: x => { TR = x.t; history.replaceState(null, '', `#/site/${x.t}`); redo(); },
    open: x => { const c = by(x.id); sheet(html`<p><span class="badge">${cur.name}・${LV[c.lv]}</span> <span class="sub">${c.vendor}・${c.place}</span></p><h2>${c.title}</h2><p>${c.sub}</p><p class="sub">遊ぶ時間は約 ${c.est} 分。途中でやめても、続きから再開できます。成績は ${c.learn.join('・')} の★に効きます。${c.best ? `これまで ${c.n} 回、最高 ${c.best} 点（${c.grade}）。` : ''}</p>
      <div class="col">${c.open ? html`<button class="btn main" data-a="cont">続きから</button><button class="btn" data-a="fresh">最初からやり直す</button>` : html`<button class="btn main" data-a="start">${c.n ? 'もう一度、別の事情で始める' : '現場へ行く'}</button>`}${c.official && c.official.st !== 'done' ? html`<button class="btn" data-a="off">${c.official.st === 'open' ? '公式戦の続き' : '公式戦に挑む（記録は 1 回だけ）'}</button>` : ''}</div>`, { label: c.title, onAct: { cont: () => begin(c, {}), start: () => begin(c, {}), fresh: () => begin(c, { fresh: true }), off: () => official(c) } }); },
    off: x => { const c = by(x.id); if (c.official.st === 'done') go(`case/${c.official.run}`); else official(c); }
  });
}
export const begin = (c, a) => run(async () => { const r = await api('simStart', { id: c.id, ...a }); go(`case/${r.run}`); });
const official = async c => { if (c.official.st === 'open' || await ask('公式戦に挑みますか', '挑む', '今週の全員と同じ条件です。記録になるのは、この 1 回だけです。途中でやめても、週の終わりまで続きから再開できます。')) begin(c, { official: true }); };

// ---- 試験場 ----
export async function exams(m, _, ok) {
  const d = await api('exams'); if (!ok()) return;
  put(m, html`<div class="page">${head('試験場', undefined, html`<a class="btn small" href="#/rank/exam/1">順位</a>`)}
    ${d.open ? html`<button class="hero call" data-a="cont" data-run="${d.open}"><span><small>試験の途中です。時間が進んでいます</small><b>続きへ戻る</b></span>${ic('exam')}</button>` : ''}
    <div class="grid2"><section><h2>今週の公式試験</h2><p class="sub">全員が同じ問題、同じ時間。記録は最初の 1 回だけ。${until(d.end)}</p>${d.levels.map(l => html`<div class="item plain"><span><b>${l.name}</b><small>${l.lv ? `${d.subjects.length} 科目から` : '用語の 4 択'} ${l.n} 問・${l.min} 分${l.best ? `・最高 ${l.best}` : ''}</small></span>${l.st === 'done' ? html`<button class="btn small" data-a="res" data-run="${l.run}">${l.score} 点</button>` : html`<button class="btn small main" data-a="off" data-lv="${l.lv}">受ける</button>`}<button class="btn small quiet" data-a="prac" data-lv="${l.lv}">練習</button></div>`)}</section>
    <section><h2>科目試験</h2><p class="sub">${d.cert.n} 問・${d.cert.min} 分。75% 以上で★が 1 つ。何度でも受けられます。</p>${d.subjects.map(s => html`<button class="item plain" data-a="cert" data-s="${s.id}" data-n="${s.name}"><span><b>${s.name}</b></span><span class="num" style="flex:none">${s.best == null ? 'まだ' : html`${s.best >= .75 ? '★ ' : ''}最高 ${Math.round(s.best * 100)}%`}</span></button>`)}</section></div></div>`);
  const st = (t, sub, a) => run(async () => { if (d.open) { toast('先に、途中の試験を終えてください'); return; } if (!await ask(t, '始める', sub)) return; const r = await api('examStart', a); go(`exam/${r.run}`); });
  on(m, { cont: x => go(`exam/${x.run}`), res: x => go(`exam/${x.run}`), off: x => { const l = d.levels.find(k => k.lv === +x.lv); st(`${l.name}の公式試験を始めますか`, `${l.n} 問・${l.min} 分。記録になるのは、この 1 回だけです。始めると、閉じても時間は止まりません。`, { kind: 'level', lv: l.lv }); }, prac: x => { const l = d.levels.find(k => k.lv === +x.lv); st(`${l.name}の練習試験を始めますか`, `${l.n} 問・${l.min} 分。順位には入りません。`, { kind: 'level', lv: l.lv, official: false }); }, cert: x => st(`${x.n}の科目試験を始めますか`, `${d.cert.n} 問・${d.cert.min} 分。閉じても時間は止まりません。`, { kind: 'cert', s: x.s }) });
}

// ---- 順位 ----
export async function rank(m, [kind = 'exam', lv = '1', back = ''], ok) {
  const r = await api('ranking', { kind, lv: +lv, back: !!back }); if (!ok()) return; const u = (k, l, b) => `rank/${k}/${l}${b ? '/last' : ''}`, seg = (l, cur, f, lab) => html`<div class="seg" role="group" aria-label="${lab}">${l.map(([v, t]) => html`<button data-a="to" data-h="${f(v)}" aria-pressed="${String(v) === String(cur)}">${t}</button>`)}</div>`;
  const rows = [...r.top, ...(r.offline && r.title ? r.aim.map(x => ({ ...x, aim: 1 })) : [])].sort((x, y) => y.score - x.score || !!x.aim - !!y.aim); let no = 0;
  put(m, html`<div class="page">${head('順位', kind === 'exam' ? 'exams' : 'site')}${seg([['exam', '試験'], ['ins', '検査'], ['aud', '監査']], kind, v => u(v, lv, back), '種類')}${seg(r.lvs.map(l => [l.lv, l.name]), r.lv, v => u(kind, v, back), '級')}${seg([['', '今週'], ['1', '先週']], back ? '1' : '', v => u(kind, lv, v), '週')}
    ${r.title ? html`<p class="sub">${r.title}。同じ条件の、最初の 1 回の成績です。同点は、かかった時間が短い順です。</p>` : ''}
    ${r.top.length || r.offline ? html`<ol class="rank">${rows.map(x => (x.aim ? html`<li class="aim"><span class="n"></span><span>${x.name}</span><span class="pt num">${x.score}</span></li>` : html`<li class="${x.me ? 'me' : ''}"><span class="n num">${++no}</span><b>${x.name}${x.me ? html` <span class="badge go">あなた</span>` : ''}</b><span class="pt num">${x.score}</span></li>`))}</ol>` : html`<p>まだ記録がありません。最初の 1 人になれます。</p>`}
    ${r.offline ? html`<a class="item" href="#/share">${ic('share')}<span><b>成績を見せ合う</b><small>コードを送り合うと、この表に並びます。通信はしません</small></span>${ic('next')}</a>` : ''}
    <p class="regname"><span>あなたの点<small class="sub">（自分だけに表示）</small></span><b class="num">${r.me ? `${r.me.score} 点` : 'まだ'}</b></p>${r.mine.length > 1 ? html`<section><h2>自分の歩み</h2><ul class="parts" style="margin-top:8px">${r.mine.map(x => html`<li><span class="num">${x.week.replace(/^\d+-W0?/, '第 ')} 週</span><span class="bar"><i style="width:${x.score / 10}%"></i></span><span class="n num">${x.score}</span></li>`)}</ul></section>` : ''}<p class="sub">${r.offline ? '「目安」は、このアプリの中だけの架空の基準です。並ぶのは上位 10 人まで。成績コードに入るのは苗字と点とかかった時間だけです。' : '公開するのは、上位 10 人の苗字と点だけです。11 位以下の順位と点、従業員番号は、ほかの人には表示しません。'}</p></div>`);
  on(m, { to: d => { history.replaceState(null, '', '#/' + d.h); redo(); } });
}

// ---- 自分 ----
const TACT = { deadline: ['納期の圧', '「今日出ないと工程が止まる」'], authority: ['権威の引用', '「本社の部長も了解済み」'], precedent: ['先例', '「前回はこれで通った」'], fog: ['あいまい語', '「適切に管理しています」'], divert: ['話題そらし', '別の話に引き込む'], pity: ['情に訴える', '「担当が責められてしまう」'], split: ['分断', '「前の方は分かってくれた」'], flatter: ['持ち上げ', '「さすが、よくご存じで」'], flood: ['書類の山', '大量の書類で時間を奪う'], small: ['小さく見せる', '「ほんの少しのことです」'], trade: ['交換条件', '「これを飲めば、次は優先する」'] };
export async function me(m, _, ok) {
  const d = await api('me'); if (!ok()) return; const loose = d.fug.filter(f => f.st === 'loose'), kept = d.fug.filter(f => f.st === 'kept'), pc = k => d.conf[k][0] ? Math.round(d.conf[k][1] / d.conf[k][0] * 100) : null, hi = pc('hi'), lo = pc('lo');
  put(m, html`<div class="page">${head('自分', undefined, html`<a class="icb" href="#/settings" aria-label="設定">${ic('gear')}</a>`)}
    <section class="col"><p class="sub">${d.user.emp} ${d.user.name}</p><h2>${d.rank}<span class="num">　★${d.total}</span></h2>${d.next ? html`<p class="sub">あと ★${d.next.n} で「${d.next.name}」。学んだ日は ${d.days} 日、学習 ${d.lessons} / ${d.ofLessons}</p>` : ''}</section>
    <div class="grid2"><div class="col">
    <a class="item" href="#/zukan">${raw(glyph('warn'))}<span><b>異常図鑑</b><small>登録 ${kept.length} / ${d.fug.length} 種・再挑戦待ち ${loose.length} 種</small></span>${ic('next')}</a>
    <a class="item" href="#/words">${ic('word')}<span><b>ことばの基礎</b><small>正解した言葉 ${d.words.ok} / ${d.words.of}</small></span>${ic('next')}</a>
    ${d.offline ? html`<a class="item" href="#/share">${ic('share')}<span><b>成績を見せ合う</b><small>コードを送り合って、順位を出す</small></span>${ic('next')}</a>` : ''}
    <a class="item" href="#/licence">${ic('exam')}<span><b>SQA監査員認定証</b><small>${d.lic ? `${d.lic} 枚持っています。PDF で保存できます` : '監査の現場で条件を満たすと、発行できます'}</small></span>${ic('next')}</a>
    <a class="item" href="#/record">${ic('time')}<span><b>これまでの成績</b><small>試験・検査・監査の結果と講評</small></span>${ic('next')}</a></div>
    <section><h2>確信と正解</h2>${hi == null && lo == null ? html`<p class="sub">「確信あり」「迷いあり」で答えると、自分の見立てがどれだけ当たるかが分かります。</p>` : html`<ul class="parts" style="margin-top:8px">${[['確信あり', 'hi', hi], ['迷いあり', 'lo', lo]].map(([t, k, v]) => html`<li><span>${t}</span><span class="bar"><i style="width:${v || 0}%"></i></span><span class="n num">${v == null ? '—' : `${v}%`}<small class="sub"> ${d.conf[k][0]}答</small></span></li>`)}</ul><p class="sub">${hi != null && d.conf.hi[0] >= 10 ? (hi >= 90 ? '確信がある時は、よく当たっています。' : hi < 75 ? '確信がある時の外れが多めです。根拠を 1 つ口に出してから選んでみてください。' : '確信と実力が、だいたい合っています。') : '確信ありの答えが 10 を超えると、傾向が出ます。'}</p>`}</section></div>
    <section><h2>称号</h2><ul class="col grid2">${d.deeds.map(t => html`<li class="item plain" style="${t.at ? '' : 'color:var(--sub)'}">${t.at ? raw(stamp('達成', '称号', date(t.at).replace('月', '.').replace('日', '')).replace('class="stamp ', 'style="width:46px;height:46px" class="stamp ')) : html`<span style="flex:none;width:46px;height:46px;border:2px dashed #a9bdc1;border-radius:50%"></span>`}<span><b>${t.name}</b><small>${t.d}</small></span></li>`)}</ul></section>
    <section><h2>見破った手口</h2><p class="sub">交渉で使われた手口に、証拠で返すと集まります。${Object.keys(d.tactics).length} / ${Object.keys(TACT).length}</p><ul class="shelf" style="margin-top:8px">${Object.entries(TACT).map(([k, [t, e]]) => html`<li class="spec ${d.tactics[k] ? 'kept' : 'none'}"><b>${d.tactics[k] ? t : '？'}</b>${d.tactics[k] ? html`<span>${e}</span>` : ''}</li>`)}</ul></section>
    <p class="sub">この画面は、あなただけに表示しています。</p></div>`);
}
export async function zukan(m, _, ok) {
  const d = await api('me'); if (!ok()) return; const by = Object.fromEntries(d.fug.map(f => [f.id, f])), loose = d.fug.filter(f => f.st === 'loose').sort((a, b) => a.due - b.due);
  put(m, html`<div class="page">${head('異常図鑑', 'me')}<p>問題や現場で見逃した異常は、日を置いて、別の問題で再挑戦になります。3 回続けて見抜くと、図鑑に登録されます。</p>
    ${loose.length ? html`<section class="col"><h2>再挑戦待ち</h2><div class="lostrow">${loose.map(f => html`<article class="wanted"><p class="cap">${f.now ? '再挑戦できます' : f.due <= 1 ? '明日、再挑戦' : `${f.due} 日後に再挑戦`}</p>${raw(glyph(f.g))}<h3>${f.real}</h3><p class="sub">通称「${f.name}」</p><p class="then"><b>見分け方</b>${f.tip}</p><span class="dots" role="img" aria-label="${f.lv} 回見抜いた">${[0, 1, 2].map(i => html`<i class="${i < f.lv ? 'on' : ''}"></i>`)}</span></article>`)}</div>${loose.some(f => f.now) ? html`<a class="btn main" href="#/quick">再挑戦する</a>` : ''}</section>` : html`<p class="sub">いま再挑戦待ちの異常はありません。</p>`}
    <section><h2>図鑑</h2><ul class="shelf" style="margin-top:8px">${d.fug.map(f => html`<li>${f.name ? html`<button class="spec ${f.st}" style="width:100%" data-a="see" data-id="${f.id}">${raw(glyph(f.g))}<b>${f.real}</b>${f.st === 'kept' ? '登録済み' : html`<span class="dots">${[0, 1, 2].map(i => html`<i class="${i < f.lv ? 'on' : ''}"></i>`)}</span>`}</button>` : html`<span class="spec none">${raw(glyph(f.g))}<span>まだ</span></span>`}</li>`)}</ul></section></div>`);
  on(m, { see: x => { const f = by[x.id]; sheet(html`<article class="wanted ${f.st === 'kept' ? 'got' : ''}"><p class="cap">${f.st === 'kept' ? '図鑑に登録済み' : `あと ${3 - f.lv} 回で登録`}</p>${raw(glyph(f.g))}<h3>${f.real}</h3><p class="sub">通称「${f.name}」</p><p class="then"><b>見分け方</b>${f.tip}</p><p class="then"><b>${ago(f.days)}の見逃し</b>${f.from?.label}${f.from?.said ? html`<br>選んだ答え：${f.from.said}` : ''}</p></article>`, { label: f.real }); } });
}
export async function record(m, _, ok) {
  const l = await api('history'); if (!ok()) return;
  put(m, html`<div class="page">${head('これまでの成績', 'me')}${l.length ? l.map(r => html`<a class="item plain" href="#/${r.k === 'sim' ? 'case' : 'exam'}/${r.run}"><span><b>${r.t}</b><small>${date(r.at)}${r.official ? '・公式' : ''}</small></span><b class="pt num">${r.score}${r.grade ? `（${r.grade}）` : ''}</b></a>`) : html`<p>まだ成績がありません。</p>`}<p class="sub">新しい順に 20 件まで。この画面は、あなただけに表示しています。</p></div>`);
}
export async function settings(m, _, ok) {
  const s = app.set; if (!ok()) return; const seg = (k, l) => html`<div class="seg">${l.map(([v, t]) => html`<button data-a="set" data-k="${k}" data-v="${v}" aria-pressed="${String(s[k]) === v}">${t}</button>`)}</div>`;
  put(m, html`<div class="page">${head('設定', 'me')}<section class="col"><h2>持つ手</h2>${seg('hand', [['l', '左手'], ['r', '右手']])}<p class="sub">並んだ 2 つのボタンの左右が入れ替わります。</p></section><section class="col"><h2>文字の大きさ</h2>${seg('size', [['m', '標準'], ['l', '大きい']])}</section>
    <section class="col"><h2>〇×の音</h2>${seg('snd', [['1', '鳴らす'], ['0', '鳴らさない']])}</section>
    <section class="col wide"><h2>案内役の出方</h2><div class="opts modes">${MODES.map(([v, t, d]) => html`<button class="opt" data-a="set" data-k="guide" data-v="${v}" aria-pressed="${String(s.guide) === v}"><span><b>${t}</b><small class="sub">${d}</small></span></button>`)}</div><div class="duo">${stand(1, 'bell')}${stand(1, 'komi')}</div></section>
    ${globalThis.KQA_TRIAL ? '' : html`<section class="col"><h2>パスワードの変更</h2><label><span>今のパスワード</span><input id="p0" type="password" autocomplete="current-password"></label><label><span>新しいパスワード <small>8 文字以上</small></span><input id="p1" type="password" autocomplete="new-password"></label><button class="btn" data-a="pw">変更する</button><p class="sub">変更すると、ほかの端末ではログインし直しになります。</p></section>`}
    ${backupH()}
    <section class="col"><h2>この教材について</h2><p>${src('仮')} 図面・要領書・合否の数値・会社・人物は、すべて架空です。</p><p>${src('実')} JIS などの規格や法令を、要点だけ紹介しています。</p><p>${src('一般')} 工学の一般的な知識です。</p><p class="sub">実際の仕事では、必ず最新の図面・規格の原本・社内基準に従ってください。</p></section>
    <button class="btn" data-a="out">ログアウト</button></div>`);
  on(m, { set: d => run(async () => { applySet(await api('settings', { [d.k]: d.v })); if (d.k === 'snd' && d.v === '1') chime(true); const y = m.scrollTop; await settings(m, _, ok); m.scrollTop = y; }), ...backupActs(), pw: () => run(async () => { await api('password', { old: $('#p0').value, pw: $('#p1').value }); $('#p0').value = $('#p1').value = ''; toast('パスワードを変更しました'); }), out: () => run(leave) });
}
export { mmss, caught, today, F };
