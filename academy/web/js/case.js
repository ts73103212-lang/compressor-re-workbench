// 案件（検査・監査）を遊ぶ画面と、終わった後の講評
import { html, raw, put, $, $$, on, api, run, ask, toast, src, sheet, closeSheet, rail, fanfare } from './ui.js';
import { face, scene, stamp, today } from './art.js';
import { ic, F, wanted, gain, fore, LV, KIND } from './bits.js';
import { viewer } from './view3d.js';
import { app, go } from './main.js';
import { begin } from './screens.js';
import { guide, stand } from './guide.js';
import { dictSheet } from './dict.js';

const KI = { doc: 'doc', meas: 'gauge', look: 'eye', mark: 'eye', scene: 'eye', talk: 'talk', ask: 'talk', cross: 'check', tool: 'gauge', event: 'talk' }, HOW = { open: '開いた聞き方', fact: '事実を聞く', closed: 'はい・いいえで聞く', lead: '答えを誘う聞き方', accuse: '決めつける聞き方' };
const says = (p, t, cue, mood) => html`<div class="say">${raw(face(p?.look, mood))}<div class="bubble"><b>${p?.name || '現場'}<small class="sub">　${p?.role || ''}</small></b><span>${t}</span>${cue ? html`<span class="cue">（${cue}）</span>` : ''}</div></div>`;

export async function play(m, [id], ok) {
  let R = await api('simGet', { run: id }); if (!ok()) return; if (R.res) return debrief(m, { ...R.res, fresh: false });
  let v = R.v, tab = v.docs.some(d => d.open) ? 'doc' : 'brief', doc = null, sc = v.scenes[0]?.id, who = v.talk[0]?.who, pt = v.points[0]?.id, tool = null, sel = [], fact = null, three = null, three_ = '', light = 0, JI = 0, done = false, wide = matchMedia('(min-width:900px)');
  const S = {}, pinned = e => v.ev.some(x => x.id === e), P = k => v.cast[k];
  m.className = 'sim';
  put(m, html`<header class="top"></header><div class="mid"><section class="stage" tabindex="-1"><div class="in"></div></section><aside class="side" aria-label="手帳"></aside></div><div class="dock" role="group" aria-label="現場の道具"></div>`);
  const E = { top: $('.top', m), in: $('.stage .in', m), stage: $('.stage', m), side: $('.side', m), dock: $('.dock', m) };
  const pinB = ev => (ev ? html`<button class="pinb" data-a="pin" data-ev="${ev}" aria-pressed="${pinned(ev)}">${ic('pin')}${pinned(ev) ? '控えた' : '手帳に控える'}</button>` : '');

  // ---- サーバーへ行動を送る ----
  async function act(a, show = true) {
    const r = await api('simAct', { run: id, act: a }); if (r.res) { done = true; if (r.out?.re) { await event_(r.out); } drop3(); if (ok()) debrief(m, r.res); return null; }
    const was = v.ph; v = r.v; if (!ok()) return null; if (r.out.timeup) toast('持ち時間を使い切りました。ここまでの事実で判定します'); if (was !== v.ph) { JI = 0; drop3(); E.stage.scrollTop = 0; } if (show) draw(); return r.out;
  }
  const doing = f => run(f), after = () => { if (v.event && !done) setTimeout(eventSheet, 220); else if (v.reading) readSheet(); };
  const drop3 = () => { three?.dispose(); three = null; three_ = ''; };

  // ---- 目の前の相手 ----
  function eventSheet() {
    const e = v.event; if (!e) return; const p = P(e.who);
    const s = sheet(html`<div class="speech"><p class="sub">${e.close ? '判定の後のやりとり' : e.danger ? '危険な状況です' : '声をかけられました'}</p><div class="p">${raw(face(p?.look, e.danger ? 0 : -1))}<div><b>${p?.name || '現場'}</b><p class="sub">${p?.role || ''}</p></div></div><p class="line">${e.t}</p></div><div class="col">${e.opts.map(o => html`<button class="btn" style="text-align:start;justify-content:flex-start;font-weight:400" data-a="o" data-i="${o.i}">${o.t}</button>`)}</div>`, { lock: true, cls: e.danger ? 'danger' : '', label: `${p?.name || '現場'}とのやりとり`, onAct: { o: (d, b, x, close) => doing(async () => { const o = await act({ a: 'event', o: +d.i }); if (!o) { close(); return; } close(); setTimeout(() => event_(o).then(after), 200); }) } }); void s;
  }
  const event_ = o => new Promise(res => { document.body.classList.remove('busy'); const p = P(o.who); sheet(html`<div class="speech"><div class="p">${raw(face(p?.look, 0))}<b>${p?.name || '現場'}</b></div><p class="line">${o.re}</p>${o.ev ? html`<p class="sub">${ic('pin')} 手帳に控えました</p>` : ''}</div><button class="btn main" data-a="k">続ける</button>`, { lock: true, label: '返事', onAct: { k: (d, b, e, c) => { c(); res(); } } }); });
  function readSheet() {
    const r = v.reading; if (!r) return; sheet(html`<h2>${r.pt}</h2><p class="sub">${r.name}の目盛を読んでください</p>${F({ ...r.fig, k: r.k, v: r.v, big: true })}<label><span>読み取った値（${r.unit}）</span><input id="rd" inputmode="decimal" enterkeyhint="done" autocomplete="off"></label><button class="btn main" data-a="k">この値を記録する</button>`, { lock: true, label: '目盛の読み取り', onAct: { k: (d, b, e, c) => doing(async () => { const o = await act({ a: 'reading', v: $('#rd').value }); if (!o) return; c(); measured(o, r.pt); }) } });
  }
  const info = (h, ev, x = '') => sheet(html`${h}<div class="row act"><button class="btn ${ev && !pinned(ev) ? '' : 'main'}" data-a="k">閉じる</button>${ev && !pinned(ev) ? html`<button class="btn main" data-a="pin" data-ev="${ev}">${ic('pin')}手帳に控える</button>` : ''}</div>${ev && pinned(ev) ? html`<p class="sub">${ic('pin')} 手帳に控えてあります</p>` : ''}${x}`, { onAct: { pin: (d, b, e, c) => doing(async () => { await pin(d.ev); c(); after(); }), k: (d, b, e, c) => { c(); after(); } } });
  const measured = (o, name) => { info(html`<p class="sub">${name || o.pt}${o.tool ? `・${o.tool}` : ''}</p><p class="score" style="display:block"><span class="t num">${o.value}</span></p>${o.mis ? html`<p>${o.mis}</p>` : ''}`, o.ev); };
  const pin = ev => act({ a: pinned(ev) ? 'unpin' : 'pin', ev });

  // ---- 外枠 ----
  function draw() {
    const left = v.budget - v.t, low = left <= v.budget * .2; put(E.top, html`<button class="icb" data-a="x" aria-label="中断して戻る">${ic('close')}</button><h1>${v.title}</h1><button class="icb" data-a="dict" aria-label="辞書で調べる">${ic('search')}</button><p class="clock ${low ? 'low' : ''}">残り<br><b class="num">${left}</b> 分</p><div class="tl ${low ? 'low' : ''}"><i style="width:${left / v.budget * 100}%"></i></div>`);
    const J = v.ph === 'judge'; E.side.hidden = J; if (!J) put(E.side, noteH(true)); const keep = E.stage.scrollTop;
    if (J) { E.dock.style.display = 'none'; put(E.in, judgeH()); }
    else {
      E.dock.style.display = ''; const T = [['doc', '書類', 'doc'], v.scenes.length && ['scene', '現場', 'site'], v.hasMarks && ['three', '製品', 'cube'], v.points.length && ['meas', '測る', 'gauge'], v.talk.length && ['talk', '聞く', 'talk'], ['note', '手帳', 'note']].filter(Boolean);
      put(E.dock, html`${T.map(([k, t, i]) => html`<button class="${k === 'note' ? 'mob' : ''}" data-a="tab" data-k="${k}" aria-pressed="${tab === k || (tab === 'brief' && k === 'doc')}">${ic(i)}${t}${k === 'note' && v.ev.length ? html`<i class="num">${v.ev.length}</i>` : ''}</button>`)}`);
      if (tab === 'three') { threeH(); } else { drop3(); if (tab === 'meas') measH(); else put(E.in, tab === 'brief' ? briefH() : tab === 'doc' ? docH() : tab === 'scene' ? sceneH() : tab === 'talk' ? talkH() : noteH(false)); }
    }
    E.stage.scrollTop = keep; if (!J && tab !== 'three') rail(E.in, id + tab);
  }
  const briefH = () => html`<p><span class="badge">${LV[v.lv]}${KIND[v.kind]}</span>${v.official ? html` <span class="badge of">今週の公式戦</span>` : ''} <span class="sub">${v.vendor}</span></p><h2>${v.sub}</h2>${v.brief.map(t => html`<p>${t}</p>`)}<div class="evs">${Object.values(v.cast).map(p => html`<div class="say">${raw(face(p.look))}<p><b>${p.name}</b><small class="sub">　${p.role}</small>${p.note ? html`<br><span class="sub">${p.note}</span>` : ''}</p></div>`)}</div>${v.kind === 'aud' ? html`<p class="scenebox">監査中は、事実を確かめ続けます。正式な指摘は、全体を評価してから。ただし、<strong>人の危険と法令違反は、その場で止めます</strong>。</p>` : ''}${v.lv < 4 ? guide(1, 'komi', v.lv === 1 ? 'わしがコミや。合格と言う前に、三つ考えるんやで。何を確かめるか、何を証拠に控えるか、それで合格と言えるか。迷ったら何べんでも聞きや。' : v.lv === 2 ? '困ったら、手帳から声かけてくれ。1 回 5 分もらうで。控えのない合格は、わしは認めへんからな。' : 'ここは手強いで。わしに聞けるんは 3 回までや。先に、何を見て何を捨てるか決めとき。') : html`<div class="alone">${stand(1, 'komi', 'back')}<p>ここから先は、コミさんはいません。集めた事実だけが頼りです。</p></div>`}<p class="sub">書類や現場で見つけた事実は、行を押すと手帳に控えられます。最後の判定では、控えた事実を根拠として示します。</p><button class="btn main" data-a="tab" data-k="doc">調査を始める</button>`;
  function docH() {
    const d = v.docs.find(x => x.id === doc); if (!d?.open) return html`<h2>書類</h2><p class="sub">読むと、その分だけ時間が進みます。</p>${v.docs.map(x => html`<button class="item" data-a="doc" data-id="${x.id}">${ic('doc')}<span><b>${x.t}</b><small>${x.open ? '読んだ書類' : `${x.cost} 分`}</small></span>${ic('next')}</button>`)}<button class="link" data-a="tab" data-k="brief">依頼の内容と、登場する人</button>`;
    const L = v.docs, k = L.indexOf(d), nd = [...L.slice(k + 1), ...L.slice(0, k)].find(x => !x.open) || L[k + 1];
    return html`<div class="chips"><button class="chip" data-a="doc" data-id="">一覧</button>${v.docs.map(x => html`<button class="chip" data-a="doc" data-id="${x.id}" aria-pressed="${x.id === doc}">${x.t.replace(/\s*KQA-[\w-]+/, '')}${x.open ? '' : html` <small>${x.cost}分</small>`}</button>`)}</div>
      <article class="paper"><header><h2>${d.t}</h2><p class="sub">${d.head}</p></header>${d.fig ? F(d.fig) : ''}${d.rows.map(r => (r.ev ? html`<button class="r" data-a="pin" data-ev="${r.ev}" aria-pressed="${r.pin}" aria-label="${r.k}：${r.v}。${r.pin ? '手帳に控えた' : '手帳に控える'}"><span class="k">${r.k}</span><span>${r.v}</span><span class="p">${ic('pin')}</span></button>` : html`<div class="r"><span class="k">${r.k}</span><span>${r.v}</span><span></span></div>`))}${d.foot ? html`<footer>${d.foot}</footer>` : ''}</article><p>${src(d.src)}</p>${nd ? html`<button class="item" data-a="doc" data-id="${nd.id}">${ic('doc')}<span><small>次の書類</small><b>${nd.t}</b></span><small style="flex:none">${nd.open ? '読んだ' : `${nd.cost} 分`}</small></button>` : ''}`;
  }
  function sceneH() {
    const z = v.scenes.find(x => x.id === sc) || v.scenes[0], it = fact && z.items.find(i => i.id === fact && i.done); return html`${v.scenes.length > 1 ? html`<div class="chips">${v.scenes.map(x => html`<button class="chip" data-a="sc" data-id="${x.id}" aria-pressed="${x.id === z.id}">${x.name}</button>`)}</div>` : html`<h2>${z.name}</h2>`}${raw(scene(z))}
      ${it ? html`<section class="fact" id="fact"><h3>${it.name}</h3><p>${it.done.t}</p>${pinB(it.done.ev)}</section>` : html`<p class="sub">気になる所を押して、近くで見ます。</p>`}${z.items.filter(i => i.done && i.id !== fact).map(i => html`<section class="fact"><h3>${i.name}</h3><p>${i.done.t}</p>${pinB(i.done.ev)}</section>`)}`;
  }
  function talkH() {
    const W = [...new Set(v.talk.map(t => t.who))]; if (!W.includes(who)) who = W[0]; const p = P(who);
    return html`<div class="cast">${W.map(w => html`<button data-a="who" data-id="${w}" aria-pressed="${w === who}">${raw(face(P(w).look))}<b>${P(w).name}</b><small>${P(w).role}</small></button>`)}</div>${p.note ? html`<p class="sub">${p.note}</p>` : ''}${v.talk.filter(t => t.who === who).map(t => html`<section class="topic"><h3>${t.t}</h3>${t.ask.map(q => html`<button class="askb ${q.re ? 'did' : ''}" data-a="ask" data-id="${t.id}" data-q="${q.id}"><span>${q.t}</span><small>${q.re ? '聞いた。もう一度見る' : `${q.how ? HOW[q.how] + '・' : ''}${q.cost} 分`}</small></button>`)}</section>`)}`;
  }
  const specOf = p => v.meas.filter(x => x.pt === p.id);
  function measH() {
    const p = v.points.find(x => x.id === pt) || v.points[0]; pt = p.id; const T = v.tools.find(t => t.id === tool), at = v.points.filter(x => x.at), box = v.model && at.length;
    if (!(box && three_ === 'meas')) { drop3(); put(E.in, html`${box ? html`<div class="v3d" style="height:min(34vh,300px)"><p class="tip">札を押して、測る場所を選ぶ</p></div>` : ''}<div id="ms" class="col" style="gap:12px"></div>`); if (box) { three_ = 'meas'; viewer($('.v3d', E.in), v.model, { pins: at.map(x => ({ id: x.id, name: x.name, label: x.id.length < 4 ? x.id : x.name.slice(0, 2), at: x.at })), onPin: i => { pt = i; draw(); } }).then(x => { if (three_ !== 'meas' || !x) { x?.dispose(); return; } three = x; x.pick(pt); }).catch(() => $('.v3d', E.in)?.remove()); } }
    three?.pick?.(pt);
    put($('#ms', E.in), html`<div class="chips">${v.points.map(x => html`<button class="chip" data-a="pt" data-id="${x.id}" aria-pressed="${x.id === pt}">${x.name}${specOf(x).length ? html` <small>済</small>` : ''}</button>`)}</div>${p.spec ? html`<p class="sub">要求：${p.spec}</p>` : ''}${specOf(p).map(x => html`<div class="fact"><h3 class="num">${x.r} ${x.unit}</h3><p class="sub">${p.name}の${p.what || '寸法'}・${x.tn}</p>${pinB(x.ev)}</div>`)}
      <h3>測定器</h3>${v.tools.map(t => html`<button class="item" data-a="tool" data-id="${t.id}" aria-pressed="${t.id === tool}" ${raw(t.id === tool ? 'style="border-color:var(--teal);background:var(--pale)"' : '')}>${ic('gauge')}<span><b>${t.name}</b><small>${t.note || ''}${t.checked ? '・点検済み' : ''}</small></span></button>`)}
      ${T ? html`<div class="row act">${T.check ? html`<button class="btn" data-a="chk">${T.checked ? '点検の結果' : '使う前に点検する'}</button>` : ''}<button class="btn main" data-a="go">${p.name.replace(/（.*/, '')}を測る（${T.cost} 分）</button></div>` : html`<p class="sub">測定器を選ぶと、点検と測定ができます。</p>`}`);
  }
  function threeH() {
    if (!v.looked) { drop3(); put(E.in, html`<h2>現品の外観を見る</h2><p>3D の現品を、回して、近づいて、光の向きを変えて調べます。浅いきずは、光を斜めに当てないと見えません。</p><button class="btn main" data-a="look">外観を見る（${v.lookCost} 分）</button>`); return; }
    if (three_ !== 'look') {
      drop3(); three_ = 'look'; put(E.in, html`<div class="v3d"><p class="tip">なぞって回す・2 本指で近づく・怪しい所を押す</p><div class="z"><button data-a="zi" aria-label="近づく">＋</button><button data-a="zo" aria-label="離れる">−</button><button data-a="zr" aria-label="全体に戻す">↺</button></div></div><label class="torch"><b>${ic('light')}光の向き</b><input type="range" min="-100" max="100" value="${light * 100}" data-light aria-label="光の向き。中央が正面、端が斜め"><span class="t"><span>斜め</span><span>正面</span><span>斜め</span></span></label><div id="mk" class="col"></div>`);
      const host = $('.v3d', E.in); viewer(host, v.model, { marks: v.marks, onMark, onPart: t => { const p = $('.tip', host); if (p) p.textContent = t; } }).then(x => { if (three_ !== 'look' || !x) { x?.dispose(); return; } three = x; x.setLight(light); if (app.info?.demo) window.__v = x; }).catch(e => { console.error(e); if (!host.isConnected) return; three_ = 'flat'; put(host, html`<div class="in" style="padding:14px;overflow:auto;height:100%"><p>この端末では 3D を表示できません。気になる所を、名前で選んでください。</p>${v.marks.map((k, i) => html`<button class="btn small" data-a="flat" data-id="${k.id}">気になる所 ${i + 1}${k.done ? '（確認済み）' : ''}</button>`)}</div>`); });
    }
    const d = v.marks.filter(x => x.done); put($('#mk', E.in), d.length ? d.map(k => html`<section class="fact"><h3>見立て：${k.done.g}</h3><p>${k.done.t}</p>${pinB(k.done.ev)}</section>`) : html`<p class="sub">怪しい所を見つけたら、押して見立てます。</p>`);
    $('#mk', E.in).insertAdjacentHTML('beforeend', String(v.clean ? html`<p class="sub">「気になる所は見つからなかった」と、手帳に控えてあります。</p>` : html`<button class="btn" data-a="clean">${ic('pin')}${d.length ? 'ほかに気になる所はない、と控える' : '気になる所は見つからない、と控える'}</button>`));
  }
  function onMark(i) {
    const k = v.marks.find(x => x.id === i); if (!k) return; if (k.done) { info(html`<h2>見立て：${k.done.g}</h2><p>${k.done.t}</p>`, k.done.ev); return; }
    sheet(html`<h2>これは何でしょう</h2><p class="sub">見た目と、光を当てた時の影から見立てます（2 分）</p><div class="opts">${k.opts.map(o => html`<button class="opt" data-a="g" data-g="${o}"><span>${o}</span></button>`)}</div>`, { label: '見立て', onAct: { g: (d, b, e, c) => doing(async () => { const o = await act({ a: 'mark', id: i, g: d.g }); if (!o) return; three?.setMarks(v.marks); c(); info(html`<h2>見立て：${o.g}</h2><p>${o.t}</p>`, o.ev); }) } });
  }
  function noteH(side) {
    const X = v.cross.filter(c => c.r !== '-'), T = i => v.ev.find(e => e.id === i)?.t; return html`<h2>手帳</h2>${v.ev.length ? html`<p class="sub">2 つ選ぶと、照合できます。${v.canCross != null ? (v.canCross ? `照合する意味のある組が、あと ${v.canCross} 組あります。` : '') : ''}</p><div class="evs">${v.ev.map(e => html`<button class="ev ${e.k === 'cross' ? 'cross' : ''}" data-a="sel" data-ev="${e.id}" aria-pressed="${sel.includes(e.id)}">${ic(KI[e.k] || 'note')}<span>${e.t}</span></button>`)}</div>` : html`<p>まだ何も控えていません。書類の行や、現場で見た事実を押すと、ここに集まります。</p>`}
      ${sel.length ? html`<div class="row act"><button class="btn" data-a="del">${sel.length === 1 ? '手帳から消す' : '選び直す'}</button><button class="btn main" data-a="cross" ${raw(sel.length < 2 ? 'disabled' : '')}>照合する（2 分）</button></div>` : ''}
      ${X.length ? html`<details><summary class="sub" style="min-height:44px;display:flex;align-items:center">照合した組（${X.length}）</summary><ul class="ul">${X.map(c => html`<li><b>${c.r === 'x' ? '食い違い' : '一致'}</b><small>${T(c.x)}<br>${T(c.y)}</small></li>`)}</ul></details>` : ''}
      <div class="col" style="margin-top:6px">${v.hint >= 0 ? html`<button class="btn quiet" data-a="hint" ${raw(v.hintLeft === 0 ? 'disabled' : '')}>コミさんに聞く${v.hint ? `（${v.hint} 分${v.hintLeft != null ? `・あと ${v.hintLeft} 回` : ''}）` : ''}</button>` : ''}<button class="btn main" data-a="judge">調査を終えて、判定へ</button></div>`;
  }

  // ---- 判定 ----
  function judgeH() {
    const N = v.judge.length, left = v.judge.filter(j => j.a == null).length; if (JI >= N) return html`<h2>提出前の確認</h2><p class="sub">${v.kind === 'aud' ? '提出すると、正式なフィードバックになります。' : '提出すると、判定が確定します。'}</p>${v.judge.map((j, i) => html`<button class="item" data-a="ji" data-i="${i}"><span><b>${j.t}</b><small>${j.a == null ? '未判定' : j.o[j.a]}・根拠 ${j.e.length} 件</small></span>${ic('pen')}</button>`)}<button class="btn main" data-a="submit" ${raw(left ? 'disabled' : '')}>${left ? `あと ${left} 項目` : v.kind === 'aud' ? '評価結果を伝える' : '判定を提出する'}</button><button class="btn" data-a="ji" data-i="${N - 1}">前へ</button>`;
    const j = v.judge[JI], r = v.reqs[j.req]; return html`<div class="meter" role="img" aria-label="${JI + 1} / ${N} 項目">${v.judge.map((x, i) => html`<i class="${i === JI ? 'now' : x.a != null ? 'on' : ''}"></i>`)}</div><p class="sub">判定 ${JI + 1} / ${N}・${j.t}</p><h2>${j.q}</h2>${r ? html`<div class="scenebox"><b>要求</b><p>${r.t}</p>${src(r.src)}</div>` : ''}<div class="opts">${j.o.map((o, i) => html`<button class="opt" data-a="ans" data-i="${i}" aria-pressed="${j.a === i}"><span>${o}</span></button>`)}</div>
      <h3>根拠にする事実 <small class="sub">3 つまで（${j.e.length} 件）</small></h3>${v.ev.length ? html`<div class="evs">${v.ev.map(e => html`<button class="ev" data-a="use" data-ev="${e.id}" aria-pressed="${j.e.includes(e.id)}">${ic(KI[e.k] || 'note')}<span>${e.t}</span></button>`)}</div>` : html`<p class="sub">控えた事実がありません。</p>`}
      <div class="row act" style="position:sticky;bottom:0;background:#fff;padding:10px 0">${JI ? html`<button class="btn" data-a="ji" data-i="${JI - 1}">前へ</button>` : v.up ? '' : html`<button class="btn" data-a="back">現場へ戻る</button>`}<button class="btn main" data-a="ji" data-i="${JI + 1}">${JI + 1 < N ? '次の項目' : '確認へ'}</button></div>`;
  }

  on(m, {
    dict: () => dictSheet(v.lv === 4),
    x: async () => { if (await ask('いったん離れますか', '離れる', 'ここまでの調査は保存されています。いつでも続きから再開できます。')) go('site'); },
    tab: d => { S[tab] = E.stage.scrollTop; tab = d.k; if (tab === 'note' && wide.matches) tab = 'doc'; draw(); E.stage.scrollTop = S[tab] || 0; }, doc: d => doing(async () => { doc = d.id || null; tab = 'doc'; if (doc && !v.docs.find(x => x.id === doc).open) await act({ a: 'doc', id: doc }); else draw(); E.stage.scrollTop = 0; after(); }),
    pin: d => doing(async () => { await pin(d.ev); after(); }), sc: d => { sc = d.id; fact = null; draw(); },
    item: d => doing(async () => { const z = v.scenes.find(x => x.id === sc) || v.scenes[0], i = z.items.find(x => x.id === d.id); fact = d.id; if (!i.done) { if (!await act({ a: 'scene', sc: z.id, id: d.id })) return; } else draw(); $('#fact', E.in)?.scrollIntoView({ block: 'nearest' }); after(); }),
    who: d => { who = d.id; draw(); }, ask: d => doing(async () => { const t = v.talk.find(x => x.id === d.id), q = t.ask.find(x => x.id === d.q); let r = q.re, w = t.who; if (!r) { r = await act({ a: 'ask', id: d.id, q: d.q }); if (!r) return; } info(html`<p class="sub">あなた：${q.t}</p>${says(P(w), r.t, r.cue)}`, r.ev); }),
    pt: d => { pt = d.id; draw(); }, tool: d => { tool = d.id; draw(); }, chk: () => doing(async () => { const t = v.tools.find(x => x.id === tool), o = await act({ a: 'tool', id: tool }); if (!o) return; info(html`<h2>${t.name}</h2>${o.label ? F({ k: 'label', id: o.label.id, due: o.label.due, state: o.label.state }, 'small') : ''}<p>${o.t}</p>`, o.ev); }),
    go: () => doing(async () => { const p = v.points.find(x => x.id === pt), o = await act({ a: 'measure', pt, tool }); if (!o) return; if (o.na) info(html`<h2>測れませんでした</h2><p>${o.na}</p>`); else if (o.read) readSheet(); else measured(o, p.name); }),
    look: () => doing(async () => { await act({ a: 'look' }); after(); }), clean: () => doing(async () => { await act({ a: 'clean' }); after(); toast('手帳に控えました'); }), zi: () => three?.zoom(.7), zo: () => three?.zoom(1.4), zr: () => three?.reset(), flat: d => onMark(d.id),
    sel: d => { sel = sel.includes(d.ev) ? sel.filter(x => x !== d.ev) : [...sel, d.ev].slice(-2); draw(); }, del: () => doing(async () => { if (sel.length === 1) { const e = sel[0]; sel = []; await act({ a: 'unpin', ev: e }); after(); } else { sel = []; draw(); } }),
    cross: () => doing(async () => { const [a, b] = sel, T = i => v.ev.find(e => e.id === i).t, ta = T(a), tb = T(b), o = await act({ a: 'cross', x: a, y: b }); if (!o) return; sel = []; draw(); info(html`<h2>${{ x: '食い違っています', o: '一致しています', '-': '関係は見つかりません' }[o.r]}</h2><ul class="ul"><li>${ta}</li><li>${tb}</li></ul><p>${o.t}</p>${o.ev ? html`<p class="sub">${ic('pin')} この結果を手帳に控えました</p>` : ''}`); }),
    hint: () => doing(async () => { const o = await act({ a: 'hint' }); if (o) info(html`<div class="kaih">${stand(1, 'komi', 'front')}<div class="bubble"><b>コミさん<small class="sub">　指導役</small></b><span class="lead">${o.t}</span></div></div>`); }),
    judge: () => doing(async () => { if (!await ask('調査を終えて、判定に進みますか', '判定へ', '提出する前なら、現場へ戻れます。')) return; const o = await act({ a: 'judge' }); if (o) after(); }), back: () => doing(async () => { await act({ a: 'back' }); after(); }),
    ji: d => { JI = +d.i; draw(); E.stage.scrollTop = 0; }, ans: d => doing(async () => { const j = v.judge[JI]; await act({ a: 'set', id: j.id, v: +d.i, e: j.e }); after(); }),
    use: d => doing(async () => { const j = v.judge[JI], l = j.e.includes(d.ev) ? j.e.filter(x => x !== d.ev) : [...j.e, d.ev]; if (l.length > 3) return toast('根拠は 3 つまでです。1 つ外してから選んでください'); await act({ a: 'set', id: j.id, v: j.a, e: l }); after(); }),
    submit: () => doing(async () => { const no = v.judge.filter(j => !j.e.length).length; if (no && v.lv < 4 && await ask(no === v.judge.length ? '根拠が一つもないで。ほんまに出すんか' : `根拠のない判定が ${no} つあるで`, '戻って根拠を示す', 'コミさんが止めています。根拠のない判定は、当たっていても高い評価になりません。', 'このまま出す')) return; const o = await act({ a: 'submit' }); if (o) after(); })
  });
  m.oninput = e => { if (e.target.matches('[data-light]')) { light = e.target.value / 100; three?.setLight(light); } };
  draw(); after(); const rs = () => { if (wide.matches && tab === 'note') tab = 'doc'; draw(); }; wide.addEventListener('change', rs);
  return () => { done = true; drop3(); wide.removeEventListener('change', rs); };
}

// ---- 講評 ----
const TA = { deadline: '納期の圧', authority: '権威の引用', precedent: '先例', fog: 'あいまい語', divert: '話題そらし', pity: '情に訴える', split: '分断', flatter: '持ち上げ', flood: '書類の山', small: '小さく見せる', trade: '交換条件' };
const ST = { none: 'まだ見ていない', seen: '見たのに控えなかった', unused: '控えたのに使わなかった', weak: '根拠として弱い' }, KD = { good: ['判断も根拠も十分', 1], weak: ['判断は正しい。根拠が弱い', 1], half: ['惜しい判断', 0], over: ['言いすぎた指摘', 0], miss: ['見誤り', 0] };
export function debrief(m, r) {
  closeSheet(); m.oninput = null; m.className = 'flow'; let three = null, host3 = null; const A = r.kind === 'aud', order = ['miss', 'over', 'half', 'weak', 'good'], items = [...r.items].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind)), pm = { judge: ['判断', 400], proof: ['根拠', 300], conduct: ['対応', 200], plan: ['段取り', 100] };
  const mk = k => raw(KD[k][1] ? `<svg class="mk" viewBox="0 0 26 26" role="img" aria-label="${KD[k][0]}">${k === 'good' ? '<circle cx="13" cy="13" r="11" fill="none" stroke="#c5341f" stroke-width="2.6"/><circle cx="13" cy="13" r="5.6" fill="none" stroke="#c5341f" stroke-width="2.6"/>' : '<circle cx="13" cy="13" r="9.5" fill="none" stroke="#c5341f" stroke-width="3" stroke-dasharray="7 3"/>'}</svg>` : k === 'half' ? '<svg class="mk" viewBox="0 0 26 26" role="img" aria-label="惜しい"><path d="M13 4l10 18H3z" fill="none" stroke="#54666c" stroke-width="3" stroke-linejoin="round"/></svg>' : '<svg class="mk" viewBox="0 0 26 26" role="img" aria-label="見誤り"><path d="M5 5l16 16M21 5L5 21" stroke="#54666c" stroke-width="4" stroke-linecap="round"/></svg>');
  const K = r.komi, top = r.grade === 'S';
  put(m, html`<div class="top"><button class="icb" data-a="x" aria-label="現場の一覧へ">${ic('close')}</button><h1 style="font-size:1rem;flex:1">講評　${r.title}</h1></div><div class="body" tabindex="-1"><div class="in" style="max-width:860px">
    <div class="score">${raw(stamp(r.official ? '公式戦' : A ? '監査' : '検査', `評価 ${r.grade}`, today(), 'in'))}<div><p class="t num">${r.total}<small> / 1000</small></p>${r.cap ? html`<p class="sub">上限 ${r.cap.max} 点：${r.cap.t}</p>` : ''}${r.prev != null ? html`<p class="sub num">初回 ${r.prev} 点 → 最高 ${r.best} 点（${r.nth} 回目）</p>` : ''}</div></div>
    ${K ? html`<section class="komi ${r.grade}">${stand(1, 'komi', K.pose)}<div><p class="who">${r.lv === 4 ? '会社に戻ると、コミさんが待っていました' : 'コミさんの講評'}</p><p class="big">${K.line}</p></div>
      ${K.did.length ? html`<div class="ls ok"><h3>できとったこと</h3><ul>${K.did.map(x => html`<li>${x}</li>`)}</ul></div>` : ''}${K.todo.length ? html`<div class="ls ng"><h3>${top ? 'もう一歩いくなら' : 'できてへんこと'}</h3><ul>${K.todo.map(x => html`<li>${x}</li>`)}</ul></div>` : ''}<p class="end">${K.end}</p></section>` : ''}
    ${r.caps.length ? html`<div class="capn"><b>絶対に見逃せない判断がありました</b>${r.caps.map(c => html`<p>${c}</p>`)}</div>` : ''}
    <ul class="parts">${Object.entries(pm).map(([k, [t, x]]) => html`<li><span>${t}</span><span class="bar"><i style="width:${r.parts[k] / x * 100}%"></i></span><span class="n num">${r.parts[k]}<small class="sub"> / ${x}</small></span></li>`)}</ul>
    ${gain(r.gain)}<section class="col"><h2>起きていたこと</h2><p class="lead">${r.truth}</p></section>
    <section class="col"><h2>判断を分けた証拠</h2><div class="col jds">${items.map((x, i) => html`<details class="jd" ${raw(x.kind !== 'good' && i < 3 ? 'open' : '')}><summary>${mk(x.kind)}<span><b>${x.t}</b><br><small class="sub">${x.kind === 'over' && !A ? '厳しすぎた判定' : KD[x.kind][0]}</small></span>${ic('next')}</summary><div class="bd">
      <div class="vs"><div><small>あなた</small>${x.me}</div><div class="${x.ok ? '' : 'r'}"><small>この場合の正解</small>${x.right}</div></div>${x.was ? html`<p class="sub">提出の時は「${x.was}」でしたが、やりとりの中で変えました。</p>` : ''}<p>${x.why}</p>
      ${x.used.length ? html`<div><h4>あなたが示した根拠</h4><ul class="ul">${x.used.map(u => html`<li>${u.t}${u.weak ? html` <span class="tag weak">弱い</span><small>${u.weak}</small>` : u.ok ? '' : html` <span class="tag weak">この判断とは関係が薄い</span>`}</li>`)}</ul></div>` : ''}
      ${x.gap.length ? html`<div><h4>足りなかった証拠</h4><ul class="ul">${x.gap.map(g => html`<li>${g.t} <span class="tag ${g.st}">${ST[g.st]}</span><small>${g.where}</small></li>`)}</ul></div>` : ''}
      ${x.req && /不|差し|指摘|保留|隔離|是正|止|要求|追加/.test(x.right) ? html`<div><h4>報告書に書くなら</h4><div class="report"><b>要求</b>　${x.req.t}<br><b>事実</b>　${x.key.join('。') || '（控えた事実）'}<br><b>判断</b>　${x.right}</div>${src(x.req.src)}</div>` : ''}</div></details>`)}</div></section>
    ${r.unseen.length ? html`<section class="col"><h2>見つけなかった、外観の異常</h2><div class="v3d" id="un"><button class="btn small" style="margin:14px" data-a="un">3D で場所を見る</button></div>${r.unseen.map(u => html`<button class="ev" data-a="at" data-id="${u.id}">${ic('eye')}<span><b>${u.is}</b>　${u.t}${u.rake ? html`<br><small class="sub">光を斜めに当てると見えるきずでした</small>` : ''}</span></button>`)}</section>` : ''}
    ${r.events.length || r.bad.length ? html`<section class="col"><h2>やりとりを振り返る</h2>${r.events.map(e => html`<div class="fact"><p class="sub">${e.who}${e.tactic ? html` <span class="badge">手口：${TA[e.tactic]}</span>` : ''}${e.danger ? html` <span class="tag none">重大な危険・法令</span>` : ''}</p><p>${e.t}</p><p><b>${{ 2: 'よい対応', 1: '通る対応', 0: 'まずい対応' }[e.sc]}</b>　${e.me}</p>${e.note ? html`<p class="sub">${e.note}</p>` : ''}${e.best ? html`<p><b>もっとよい返し</b>　${e.best}</p>${e.bestNote ? html`<p class="sub">${e.bestNote}</p>` : ''}` : ''}</div>`)}${r.bad.map(b => html`<div class="fact"><p><b>聞き方</b>　${b.t}</p><p class="sub">${b.why}</p></div>`)}</section>` : ''}
    ${r.plan.length ? html`<section class="col"><h2>段取り</h2><ul class="ul">${r.plan.map(p => html`<li>${p.t}<small>−${p.v} 点</small></li>`)}</ul></section>` : ''}
    ${r.lost.length ? html`<section class="col"><h2>見逃した異常</h2><p class="sub">明日から、別の問題で再挑戦になります。</p><div class="lostrow">${r.lost.map(l => wanted(l, ''))}</div></section>` : ''}
    ${r.mirror ? html`<section class="scenebox"><b>${A ? '検査員の側から見ると' : '監査員の側から見ると'}</b><p>${r.mirror}</p></section>` : ''}
    ${r.goal && !(r.gain?.opens || []).length ? html`<a class="item goalb" href="#/site/${r.goal.t}">${ic('site')}<span><small>次の目標：${r.goal.lv === 4 ? '奥の門を開く' : `${r.goal.name}に出る`}</small><b>${r.goal.need[0].t}</b></span><span class="num pt">${r.goal.need[0].have} / ${r.goal.need[0].need}</span></a>` : ''}
    ${r.twin && !r.twin.done ? html`<button class="hero" data-a="twin"><span><small>同じ製品を、${KIND[r.twin.kind]}の目で</small><b>${r.twin.title}</b></span>${ic(r.twin.kind === 'ins' ? 'eye' : 'talk')}</button>` : ''}
    <details><summary class="sub" style="min-height:44px;display:flex;align-items:center">行動の記録（${r.time} / ${r.budget} 分）</summary><ul class="ul">${r.log.map(l => html`<li><span class="num sub">${l.t} 分</span>　${l.x}</li>`)}</ul></details>
    </div></div><div class="foot"><div class="row act"><button class="btn" data-a="x">現場へ</button>${r.official ? html`<button class="btn main" data-a="rk">順位を見る</button>` : html`<button class="btn main" data-a="again">別の事情で再挑戦</button>`}</div></div>`);
  if (top && r.fresh !== false) sShow(r);
  const open3 = async () => { if (three) return three; const h = $('#un', m); h.replaceChildren(); return (three = await viewer(h, r.model, { marks: r.unseen.map(u => ({ ...u, show: 1, done: 1 })) })); };
  on(m, { x: () => go('site'), rk: () => go(`rank/${r.kind}/${r.lv}`), again: () => begin({ id: r.id }, { fresh: true }), twin: () => begin({ id: r.twin.id }, {}), un: () => run(async () => { const t = await open3(); t.focus(r.unseen[0].id); }), at: d => run(async () => { const t = await open3(); $('#un', m).scrollIntoView({ block: 'nearest' }); t.focus(d.id); }) });
  void host3; void $$; void fore; return () => three?.dispose();
}
/** S 評価の演出。最上級の S は、さらに特別な場面にする */
const shown = new Set();
function sShow(r) {
  if (shown.has(r.run)) return; shown.add(r.run); const big = r.lv === 4, still = matchMedia('(prefers-reduced-motion:reduce)').matches, w = document.createElement('div'); w.className = `sshow ${big ? 'big' : ''}`; w.setAttribute('role', 'dialog'); w.setAttribute('aria-modal', 'true'); w.setAttribute('aria-label', 'S 評価');
  put(w, html`<div class="rays"></div>${still ? '' : Array.from({ length: big ? 46 : 24 }, (_, i) => html`<i style="left:${(i * 37) % 100}%;animation-delay:${(i * 73 % 100) / 60}s;--d:${3 + i % 4}s;background:${['#ffcf70', '#fff', '#c5341f', '#2f9fe0'][i % 4]}"></i>`)}
    <div class="card"><p class="s">S</p>${stand(0, 'komi', 'great')}<p class="cap">${big ? '最上級・S 評価' : 'S 評価'}</p><h2>${r.title}</h2><p class="line">${r.komi.line}</p><button class="btn main" data-a="k">${big ? 'ありがとうございます' : '講評を見る'}</button></div>`);
  document.body.append(w); requestAnimationFrame(() => w.classList.add('on')); fanfare(big); const end = () => { w.classList.remove('on'); setTimeout(() => w.remove(), 260); }; on(w, { k: end }); w.onkeydown = e => { if (e.key === 'Escape') end(); if (e.key === 'Tab') e.preventDefault(); }; $('button', w).focus({ preventScroll: true }); addEventListener('hashchange', () => w.remove(), { once: true });
}
