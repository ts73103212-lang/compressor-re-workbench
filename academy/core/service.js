// アプリの機能（ログイン・学習・辞書・試験・案件・順位）。保存先と時計は外から渡す。サーバーと個人版で共用
import { rng } from './rng.js';
import { weekKey, weekEnd, daysBetween, dayKey, morning, DAY } from './time.js';
import { build, grade } from './quiz.js';
import { start, act, view, result } from './sim.js';
import { newProgress, stars, allStars, rankOf, nextRank, DEEDS, award, dueTraps, forecast, record, escape, quickSet, wordSet, wordsOk, gates, allowed, opened, goal, trackOf, TRACK, A_OK, touch, CERT_OK } from './progress.js';
import { review } from './komi.js';
import { licences, issue, keep, CERT_DEF } from './cert.js';
import { makeIndex, key } from './search.js';
import { encode, decodeAll } from './code.js';
import { DEMO_USERS } from './demo.js';

export class UserError extends Error { constructor(m, code = 400) { super(m); this.user = true; this.code = code; } }
const no = (m, c) => { throw new UserError(m, c); };
const EXAM = { 0: { n: 10, min: 3, mix: { 0: 10 } }, 1: { n: 10, min: 6, mix: { 1: 7, 2: 3 } }, 2: { n: 10, min: 7, mix: { 1: 2, 2: 6, 3: 2 } }, 3: { n: 10, min: 8, mix: { 2: 4, 3: 6 } } };
const CERT = { n: 8, min: 8 };
// 後日「あの時の問題」と思い出せる長さの見出し
const brief = q => { const t = x => String(x || '').replace(/\*\*/g, ''), s = t(q.scene), n = t(q.q); return n.length >= 24 || !s ? (n.length > 70 ? n.slice(0, 69) + '…' : n) : `${s.length > 46 ? s.slice(0, 45) + '…' : s} ${n}`; };
export const LEVEL = ['入門', '初級', '中級', '上級', '最上級'];
/** 1 人でも比べられる、点の目安（架空の基準） */
const AIM = [{ name: '目安：頼れる人', score: 900 }, { name: '目安：一人前', score: 800 }, { name: '目安：見習い', score: 650 }];

export function createService({ content: C, store, now = Date.now, id, hash, sha, config = {} }) {
  const cfg = { demo: false, offline: false, entryCode: '', entryHash: '', entryHint: '', empPattern: '^[0-9]{4,8}$', rankDaily: false, sessionDays: 14, roster: null, ...config };
  const fails = new Map();
  const empOf = e => String(e ?? '').normalize('NFKC').trim(), nameOf = n => String(n ?? '').normalize('NFKC').trim();
  const block = k => { const f = fails.get(k); if (f && f.n >= 8 && now() - f.at < 10 * 60e3) no('続けて間違えたため、10 分ほど待ってからもう一度お試しください', 429); };
  const miss = k => { const f = fails.get(k); fails.set(k, { n: f && now() - f.at < 10 * 60e3 ? f.n + 1 : 1, at: now() }); if (fails.size > 5000) fails.clear(); };
  const load = u => { const n = newProgress(), p = store.getProgress(u.id) || {}; return { ...n, ...p, set: { ...n.set, ...p.set } }; }, isDemo = u => cfg.demo && DEMO_USERS.some(x => x[0] === u.emp), save = (u, p) => { if (p.days.at(-1) === dayKey(T(p))) keep(p, T(p)); store.putProgress(u.id, p); };
  const T = p => now() + (cfg.demo ? p.skew || 0 : 0);                    // 学習の時計。体験用の「日付を進める」はここだけに効く

  async function session(u) { const token = id(32); store.putSession(await sha(token), u.id, now() + cfg.sessionDays * DAY); return { token, user: { emp: u.emp, name: u.name } }; }
  function check(emp, name) {
    if (!new RegExp(cfg.empPattern).test(emp)) no('従業員番号は、数字だけで入れてください（4〜8 桁）');
    if (!/^[\p{sc=Han}\p{sc=Hiragana}\p{sc=Katakana}ーA-Za-z々ヶ'-]{1,12}$/u.test(name)) no('苗字は、空白を入れずに 12 文字までで入れてください');
  }
  const snap = p => ({ st: allStars(C, p), op: opened(C, p) }), openName = k => { const [t, l] = k.split('-'); return { track: t, lv: +l, name: `${TRACK[t]}（${LEVEL[l]}）`, cases: C.cases.filter(c => trackOf(c) === t && c.lv === +l).map(c => ({ id: c.id, title: c.title })) }; };
  const gain = (p, { st: b, op }, t) => { const a = allStars(C, p), got = award(C, p, t), n = Object.values(a).reduce((x, y) => x + y, 0), m = Object.values(b).reduce((x, y) => x + y, 0); return { stars: C.subjects.filter(s => a[s.id] > b[s.id]).map(s => ({ s: s.id, name: s.name, hall: s.hall, from: b[s.id], to: a[s.id] })), titles: got, rank: rankOf(n) !== rankOf(m) ? rankOf(n) : undefined, opens: opened(C, p).filter(k => !op.includes(k)).map(openName) }; };
  const mine = (u, rid) => { const r = store.getRun(rid); if (!r || r.uid !== u.id) no('記録が見つかりません', 404); return r; };
  const newRun = (u, kind, key, data) => { const r = { id: id(12), uid: u.id, kind, key, st: 'open', at: now(), data }; store.putRun(r); return r; };
  let find_ = null; const find = (...a) => (find_ ??= makeIndex(C))(...a), seen4 = (p, c) => c.lv < 4 || allowed(C, p, c);
  const officialCase = (kind, lv, w) => { const l = C.cases.filter(c => c.kind === kind && c.lv === lv && !(c.track === 'out' && lv === 2)); return l.length ? l[rng('case|' + kind + lv + w).int(0, l.length - 1)] : null; };

  // ---- 試験 ----
  function examSet(kind, x, seed) {
    const r = rng('exam|' + kind + x + seed), out = [], per = {};
    const take = (n, f, cap) => { for (const q of r.shuffle((kind === 'level' && +x === 0 ? C.words : C.questions).filter(f))) { if (n <= 0) break; if (out.includes(q) || (per[q.s] || 0) >= cap) continue; out.push(q); per[q.s] = (per[q.s] || 0) + 1; n--; } return n; };
    if (kind === 'cert') take(CERT.n, q => q.s === x, 99);
    else for (const [lv, n] of Object.entries(EXAM[x].mix)) { const rest = take(n, q => q.lv === +lv, 2); if (rest) take(rest, q => q.lv === +lv, 99); }
    return out.map(q => ({ id: q.id, seed: `${seed}|${q.id}` }));
  }
  const examView = r => ({ run: r.id, kind: r.data.kind, title: r.data.title, end: r.data.end, now: now(), total: r.data.qs.length, ans: r.data.ans, qs: r.data.qs.map(x => { const { id: _, ...pub } = build(C.Q[x.id], x.seed).pub; return pub; }) });
  function examClose(u, r) {
    if (r.st === 'done') return r.data.res;
    const d = r.data, p = load(u), t = T(p), b = snap(p), items = [], lost = [];
    d.qs.forEach((x, i) => {
      const q = C.Q[x.id], a = d.ans[i], g = grade(q, x.seed, a ?? (q.type === 'read' ? '' : -1)), pub = build(q, x.seed).pub, said = a == null ? '未回答' : pub.o && !Array.isArray(a) ? pub.o[a] : undefined;
      const f = record(C, p, q, g.ok, null, t, { said, text: brief(pub) }); if (f.lost) lost.push(f.lost); items.push({ ...pub, a: a ?? null, ...g });
    });
    const ok = items.filter(i => i.ok).length, secs = Math.min(Math.round((now() - r.at) / 1000), Math.round((d.end - r.at) / 1000)), score = Math.round(1000 * ok / items.length);
    if (d.kind === 'cert') { const c = (p.certs[d.key] ??= { best: 0 }); c.best = Math.max(c.best, ok / items.length); c.last = ok / items.length; c.at = t; }
    else { const e = (p.exams[d.key] ??= { best: 0 }); e.best = Math.max(e.best, score); }
    if (d.official) store.addScore({ uid: u.id, board: r.key, score, tie: secs, at: now() });
    const g = gain(p, b, t); save(u, p);
    const uniq = [...new Map(lost.map(l => [l.id, l])).values()];
    r.st = 'done'; r.data.res = { run: r.id, kind: d.kind, key: d.key, title: d.title, official: !!d.official, ok, total: items.length, score, secs, pass: d.kind === 'cert' ? ok / items.length >= CERT_OK : undefined, items, lost: uniq, gain: g };
    store.putRun(r); return r.data.res;
  }
  const expire = (u, r) => { if (r.kind === 'exam' && r.st === 'open' && now() > r.data.end + 15e3) { examClose(u, r); return true; } return false; };

  // ---- 案件 ----
  function simClose(u, r) {
    const c = C.C[r.data.s.c], s = r.data.s, res = result(c, s), p = load(u), t = T(p), b = snap(p); touch(p, t);
    const k = (p.cases[c.id] ??= { n: 0, best: 0 }); k.n++; k.first ??= res.total; k.last = res.total; k.grade = res.total >= k.best ? res.grade : k.grade; k.best = Math.max(k.best, res.total); k.at = t; if (res.grade === 'S' && res.risk.length) k.ahead = 1;
    const ng = res.items.some(i => i.right && /不|隔離|保留|差し戻/.test(i.right)); k.outcome = res.items.some(i => i.fatal && i.id === c.judge.at(-1).id) ? 'missed' : ng ? 'caught' : 'none';
    for (const x of c.learn) p.since[x] ??= t;
    const lost = res.traps.map(x => { const again = !!p.fug[x.trap]; escape(p, x.trap, t, { k: 'case', id: c.id, s: x.s, label: `${c.title}：${x.label}`, said: x.said }); const q = C.T[x.trap]; return { id: q.id, name: q.name, real: q.real, tip: q.tip, g: q.g, again }; });
    for (const e of res.events) if (e.tactic && e.sc === 2) p.tactics[e.tactic] ??= t;
    if (res.events.some(e => e.danger && e.sc === 2)) p.f_stop = 1; if (c.kind === 'aud' && res.total >= 800 && !res.items.some(i => i.over)) p.f_fair = 1;
    if (c.marks?.some(m => m.rake && s.marks[m.id]?.ok)) p.f_rake = 1; if (c.lv >= 2 && res.parts.proof >= 300) p.f_proof = 1;
    if (r.data.official) store.addScore({ uid: u.id, board: r.key, score: res.total, tie: res.time, at: now() });
    const g = gain(p, b, t); save(u, p); const twin = C.cases.find(x => x.pair === c.pair && x.kind !== c.kind);
    r.st = 'done'; r.data.res = { ...res, run: r.id, id: c.id, lv: c.lv, sub: c.sub, model: c.model, lost, gain: g, track: trackOf(c), komi: review(res, r.id), goal: goal(C, p), best: k.best, nth: k.n, prev: k.n > 1 ? k.first : null, twin: twin && seen4(p, twin) && { id: twin.id, kind: twin.kind, title: twin.title, done: !!p.cases[twin.id] } }; store.putRun(r);
    return r.data.res;
  }

  const pubQ = x => { const { id: _, ...q } = build(C.Q[x.id], x.seed).pub; return q; };

  // ---- 公開する機能。a=入力、x={ u: 利用者, ip } ----
  const open = {
    info: () => ({ demo: cfg.demo, offline: cfg.offline, entryHint: cfg.entryHint, subjects: C.subjects }),
    async register(a, x) {
      const emp = empOf(a.emp), name = nameOf(a.name), pw = String(a.pw ?? ''); block('r' + x.ip); check(emp, name);
      const code = String(a.code ?? '').normalize('NFKC').trim(); if (cfg.entryHash ? await sha('entry|' + code) !== cfg.entryHash : !cfg.entryCode || code !== cfg.entryCode) { miss('r' + x.ip); no('入館パスワードが違います。社内の案内を確認してください', 403); }
      if (cfg.roster && cfg.roster.get(emp) !== name) { miss('r' + x.ip); no('従業員番号と苗字の組が、名簿にありません。管理者に確認してください', 403); }
      if (pw.length < 8) no('自分のパスワードは 8 文字以上にしてください'); if (pw === code || pw === emp) no('入館パスワードや従業員番号とは違うパスワードにしてください');
      if (store.getUserByEmp(emp)) no('この従業員番号は登録済みです。「ログイン」から入ってください', 409);
      const salt = id(16), h = await hash(pw, salt); if (store.getUserByEmp(emp)) no('この従業員番号は登録済みです', 409);
      return session(store.addUser({ emp, name, salt, hash: h, at: now() }));
    },
    async login(a, x) {
      const emp = empOf(a.emp), name = nameOf(a.name), key = 'l' + emp + '|' + x.ip, all = 'i' + x.ip; block(key); if ((fails.get(all)?.n || 0) >= 60) block(all);
      const u = store.getUserByEmp(emp), h = await hash(String(a.pw ?? ''), u?.salt || 'none');
      if (!u || u.name !== name || u.hash !== h) { miss(key); miss(all); no('従業員番号・苗字・パスワードのどれかが違います', 401); }
      fails.delete(key); return session(u);
    }
  };
  const api = {
    logout: async (a, { sid }) => { store.delSession(sid); return {}; },
    home(a, { u }) {
      const p = load(u), t = T(p), st = allStars(C, p), n = Object.values(st).reduce((x, y) => x + y, 0), runs = store.openRuns(u.id).filter(r => !expire(u, r));
      const nextL = C.lessons.filter(l => !p.lessons[l.id]?.done).sort((x, y) => x.n - y.n || (st[x.s] - st[y.s]))[0], w = weekKey(now()), due = dueTraps(p, t).length, op = opened(C, p), new4 = C.cases.some(c => c.lv === 4 && op.includes(`${trackOf(c)}-4`) && !p.cases[c.id]);
      const resume = runs.filter(r => r.kind !== 'word').map(r => r.kind === 'sim' ? { k: 'sim', run: r.id, t: C.C[r.data.s.c].title, sub: `残り ${Math.max(0, C.C[r.data.s.c].budget - r.data.s.t)} 分${r.data.official ? '・公式戦' : ''}`, at: r.upd } : r.kind === 'exam' ? { k: 'exam', run: r.id, t: r.data.title, sub: '時間が進んでいます', at: Infinity, end: r.data.end } : { k: 'quick', run: r.id, t: '今日の3分', sub: `${r.data.i + 1} / ${r.data.items.length} 問目`, at: r.upd });
      if (p.cur && C.L[p.cur.id]) resume.push({ k: 'lesson', id: p.cur.id, t: C.L[p.cur.id].title, sub: '学習の途中', at: p.cur.at });
      return { user: { emp: u.emp, name: u.name }, demo: isDemo(u), skew: Math.round((p.skew || 0) / DAY), set: p.set, total: n, max: C.subjects.length * 5, rank: rankOf(n), next: nextRank(n) && { n: nextRank(n)[0] - n, name: nextRank(n)[1] }, lamps: C.subjects.map(s => ({ ...s, floors: stars(C, p, s.id).map(f => f.ok ? 3 : Math.floor(f.have / f.need * 3)), n: st[s.id] })),
        resume: resume.sort((x, y) => y.at - x.at).slice(0, 3), due, forecast: forecast(p, t), words: { ok: wordsOk(C, p), of: C.words.length }, hidden: new4 ? 'open' : '', goal: goal(C, p), all: !!p.all, caseFirst: !Object.values(p.cases).some(k => k.n) && C.cases.find(c => c.kind === 'ins') ? { id: C.cases.find(c => c.kind === 'ins').id, t: C.cases.find(c => c.kind === 'ins').title, est: C.cases.find(c => c.kind === 'ins').est } : null, lesson: nextL && { id: nextL.id, t: nextL.title, s: C.S[nextL.s].name }, first: !Object.keys(p.lessons).length && !Object.keys(p.q).length, days: p.days.length, week: { key: w, end: weekEnd(now()) }, back: p.days.length > 1 ? daysBetween(Date.parse(p.days.at(-1)), t) : 0 };
    },
    library(a, { u }) { const p = load(u); return C.subjects.map(s => ({ ...s, words: { ok: wordsOk(C, p, s.id), of: C.words.filter(q => q.s === s.id).length }, n: stars(C, p, s.id).filter(x => x.ok).length, done: C.lessons.filter(l => l.s === s.id && p.lessons[l.id]?.done).length, of: C.lessons.filter(l => l.s === s.id).length })); },
    subject(a, { u }) { const s = C.S[a.id] || no('科目がありません', 404), p = load(u); return { ...s, words: { ok: wordsOk(C, p, s.id), of: C.words.filter(q => q.s === s.id).length }, stars: stars(C, p, s.id).map(x => ({ ...x, cases: x.cases?.filter(i => seen4(p, C.C[i])).map(i => ({ id: i, title: C.C[i].title, lv: C.C[i].lv, kind: C.C[i].kind, best: p.cases[i]?.best || 0 })) })), lessons: C.lessons.filter(l => l.s === s.id).map(l => ({ id: l.id, title: l.title, take: p.lessons[l.id]?.done ? l.take : undefined, done: !!p.lessons[l.id]?.done })), cert: p.certs[s.id]?.best ?? null, nq: CERT.n, min: CERT.min }; },
    lesson(a, { u }) {
      const l = C.L[a.id] || no('学習がありません', 404), p = load(u), sd = id(6), step = p.cur?.id === l.id ? p.cur.step : 0;
      if (step === 0) { p.cur = { id: l.id, step: 0, at: T(p), seed: sd }; save(u, p); } const seed = p.cur.seed || sd;
      return { id: l.id, s: C.S[l.s], title: l.title, step, hook: l.hook, cards: l.cards, take: l.take, drill: l.drill.map(d => pubQ({ id: d, seed: seed + d })), done: !!p.lessons[l.id]?.done };
    },
    lessonStep(a, { u }) { const p = load(u); if (p.cur?.id === a.id) { p.cur.step = Math.max(0, Math.min(99, a.step | 0)); p.cur.at = T(p); save(u, p); } return {}; },
    lessonAnswer(a, { u }) {
      const l = C.L[a.id] || no('学習がありません', 404), p = load(u), q = C.Q[l.drill[a.i]] || no('問題がありません'), seed = (p.cur?.id === l.id ? p.cur.seed : '') + q.id, t = T(p), g = grade(q, seed, a.a), pub = build(q, seed).pub;
      const f = record(C, p, q, g.ok, a.conf === 'hi' ? 'hi' : 'lo', t, { said: pub.o?.[a.a], text: brief(pub) }); save(u, p); return { ...g, ...f };
    },
    lessonDone(a, { u }) {
      const l = C.L[a.id] || no('学習がありません', 404), p = load(u), t = T(p), b = snap(p); touch(p, t); const first = !p.lessons[l.id]?.done; p.lessons[l.id] = { done: p.lessons[l.id]?.done || t, last: t }; p.since[l.s] ??= t; if (p.cur?.id === l.id) p.cur = null;
      const g = gain(p, b, t); save(u, p); const nx = C.lessons.find(x => x.s === l.s && !p.lessons[x.id]?.done); return { first, take: l.take, pts: l.say.pts.map(x => x.t), s: C.S[l.s], n: stars(C, p, l.s).filter(x => x.ok).length, floors: stars(C, p, l.s).map(f => f.ok ? 3 : Math.floor(f.have / f.need * 3)), gain: g, next: nx && { id: nx.id, title: nx.title }, forecast: forecast(p, t) };
    },
    // 今日の 3 分
    quickStart(a, { u }) {
      const op = store.openRuns(u.id).find(r => r.kind === 'quick'), p = load(u); const r = op || newRun(u, 'quick', '', { i: 0, items: quickSet(C, p, T(p), id(6)), log: [] }); return api.quickGet({ run: r.id }, { u });
    },
    quickGet(a, { u }) {
      const r = mine(u, a.run), d = r.data, x = d.items[d.i], p = load(u); if (!x) { r.st = 'done'; store.putRun(r); const n = d.log.length; return { run: r.id, end: true, n, ok: d.log.filter(l => l.ok).length, caught: d.log.filter(l => l.caught).map(l => l.caught), lost: d.log.filter(l => l.lost).map(l => l.lost), gain: d.gain, forecast: forecast(p, T(p)) }; }
      return { run: r.id, i: d.i, n: d.items.length, again: !!x.fug, q: { ...pubQ(x), sn: C.S[C.Q[x.id].s].name } };
    },
    quickAnswer(a, { u }) {
      const r = mine(u, a.run), d = r.data, x = d.items[d.i]; if (r.st !== 'open' || !x || a.i !== d.i) no('この問題は回答済みです', 409); const p = load(u), t = T(p), b = snap(p); let out;
      { const q = C.Q[x.id], g = grade(q, x.seed, a.a), pub = build(q, x.seed).pub, f = record(C, p, q, g.ok, a.conf === 'hi' ? 'hi' : 'lo', t, { fug: x.fug, said: pub.o?.[a.a], text: brief(pub) }), gn = gain(p, b, t); save(u, p); d.log.push({ ok: g.ok, ...f }); if (gn.stars.length || gn.titles.length || gn.rank || gn.opens.length) d.gain = { opens: [...(d.gain?.opens || []), ...gn.opens], stars: [...(d.gain?.stars || []), ...gn.stars], titles: [...(d.gain?.titles || []), ...gn.titles], rank: gn.rank || d.gain?.rank }; out = { ...g, ...f }; }
      d.i++; store.putRun(r); return { ...out, last: d.i >= d.items.length };
    },
    // 試験
    exams(a, { u }) {
      const w = weekKey(now()), p = load(u), mineRuns = store.openRuns(u.id).filter(r => !expire(u, r));
      return { week: w, end: weekEnd(now()), levels: (C.words.length >= 10 ? [0, 1, 2, 3] : [1, 2, 3]).map(lv => { const board = `exam-${lv}|${w}`, r = store.runByKey(u.id, board); return { lv, name: LEVEL[lv], n: EXAM[lv].n, min: EXAM[lv].min, st: r ? (r.st === 'done' ? 'done' : 'open') : 'new', run: r?.id, score: r?.st === 'done' ? r.data.res.score : null, best: p.exams[lv]?.best ?? null }; }), subjects: C.subjects.map(s => ({ ...s, best: p.certs[s.id]?.best ?? null })), cert: CERT, open: mineRuns.find(r => r.kind === 'exam')?.id };
    },
    examStart(a, { u }) {
      const cur = store.openRuns(u.id).find(r => r.kind === 'exam' && !expire(u, r)); if (cur) return { ...examView(cur), resumed: true };
      const w = weekKey(now()); let r;
      if (a.kind === 'cert') { const s = C.S[a.s] || no('科目がありません', 404); r = newRun(u, 'exam', '', { kind: 'cert', key: s.id, title: `${s.name} 科目試験`, end: now() + CERT.min * 60e3, ans: [], qs: examSet('cert', s.id, id(8)) }); }
      else {
        const lv = EXAM[a.lv] ? +a.lv : no('級を選んでください'), board = `exam-${lv}|${w}`, off = a.official !== false; if (off && store.runByKey(u.id, board)) no('今週の公式試験は受験済みです。練習なら何度でも受けられます', 409);
        r = newRun(u, 'exam', off ? board : '', { kind: 'level', key: lv, official: off, title: `${LEVEL[lv]} ${off ? '公式試験' : '練習試験'}`, end: now() + EXAM[lv].min * 60e3, ans: [], qs: examSet('level', lv, off ? w : id(8)) });
      }
      return examView(r);
    },
    examGet(a, { u }) { const r = mine(u, a.run); if (r.st === 'done' || expire(u, r)) return { done: true, res: r.data.res }; return examView(r); },
    examSave(a, { u }) { const r = mine(u, a.run); if (r.st === 'done' || expire(u, r)) return { done: true }; if (a.i >= 0 && a.i < r.data.qs.length) { r.data.ans[a.i] = a.a; store.putRun(r); } return { now: now(), end: r.data.end }; },
    examFinish(a, { u }) { const r = mine(u, a.run); return examClose(u, r); },
    // 案件
    cases(a, { u }) {
      const p = load(u), w = weekKey(now()), op = store.openRuns(u.id).filter(r => r.kind === 'sim'), G = gates(C, p);
      const one = c => { const k = p.cases[c.id], board = `${c.kind}-${c.lv}|${w}`, of = officialCase(c.kind, c.lv, w)?.id === c.id, r = of && store.runByKey(u.id, board); return { id: c.id, kind: c.kind, lv: c.lv, track: trackOf(c), title: c.title, sub: c.sub, product: c.product, model: c.model, vendor: c.vendor, place: c.place, est: c.est, budget: c.budget, learn: c.learn.map(s => C.S[s].name), best: k?.best || null, grade: k?.n ? k.grade : undefined, n: k?.n || 0, open: op.find(r => r.data.s.c === c.id && !r.data.official)?.id, official: of ? { st: r ? r.st : 'new', run: r?.id, score: r?.st === 'done' ? r.data.res.total : null } : null }; };
      return { end: weekEnd(now()), all: !!p.all, tracks: Object.entries(G).map(([t, l]) => ({ id: t, name: TRACK[t], open: Object.values(l).some(x => x.open), levels: Object.entries(l).map(([lv, x]) => { const cs = C.cases.filter(c => trackOf(c) === t && c.lv === +lv); return { lv: +lv, open: x.open, need: x.need, n: cs.length, a: cs.filter(c => (p.cases[c.id]?.best || 0) >= A_OK).length, cases: x.open ? cs.map(one) : [], hint: x.open || +lv === 4 ? [] : cs.map(c => ({ product: c.product, model: c.model })) }; }) })) };
    },
    simStart(a, { u }) {
      const c = C.C[a.id] || no('案件がありません', 404), w = weekKey(now()), board = `${c.kind}-${c.lv}|${w}`, p = load(u); let r; if (!allowed(C, p, c)) no(c.lv === 4 ? '案件がありません' : 'この現場は、まだ任されていません。現場の画面で、開く条件を確かめてください', c.lv === 4 ? 404 : 403);
      if (a.official) { if (officialCase(c.kind, c.lv, w)?.id !== c.id) no('今週の公式戦の案件ではありません'); r = store.runByKey(u.id, board); if (r?.st === 'done') no('今週の公式戦は終えています。練習なら何度でも遊べます', 409); r ||= newRun(u, 'sim', board, { official: true, s: start(c, `official|${w}`, { official: true }) }); }
      else {
        const op = store.openRuns(u.id).find(r => r.kind === 'sim' && r.data.s.c === c.id && !r.data.official); if (op && !a.fresh) r = op;
        else { if (op) { op.st = 'quit'; store.putRun(op); } const twin = c.kind === 'aud' && C.cases.find(x => x.pair === c.pair && x.kind === 'ins'), prior = (twin && p.cases[twin.id]?.outcome) || 'none', last = p.cases[c.id]?.w; let s; for (let i = 0; i < 6; i++) { s = start(c, id(8), { prior }); if (JSON.stringify(s.w) !== last) break; } (p.cases[c.id] ??= { n: 0, best: 0 }).w = JSON.stringify(s.w); save(u, p); r = newRun(u, 'sim', '', { s }); }
      }
      return { run: r.id, v: view(c, r.data.s) };
    },
    simGet(a, { u }) { const r = mine(u, a.run); if (r.kind !== 'sim') no('案件ではありません'); return r.st === 'done' ? { run: r.id, res: r.data.res } : { run: r.id, v: view(C.C[r.data.s.c], r.data.s) }; },
    simAct(a, { u }) {
      const r = mine(u, a.run); if (r.kind !== 'sim' || r.st !== 'open') no('この案件は終了しています', 409); const c = C.C[r.data.s.c], s = structuredClone(r.data.s); let out;
      try { out = act(c, s, a.act || {}); } catch (e) { if (e.user) no(e.message, 409); throw e; }
      r.data.s = s; if (s.ph === 'done') { const res = simClose(u, r); return { run: r.id, out, res }; }
      store.putRun(r); return { run: r.id, out, v: view(c, s) };
    },
    simQuit(a, { u }) { const r = mine(u, a.run); if (r.data.official) no('公式戦は、週の終わりまで続きから再開できます'); r.st = 'quit'; store.putRun(r); return {}; },
    history(a, { u }) { return store.doneRuns(u.id, 20).filter(r => r.data.res).map(r => ({ run: r.id, k: r.kind, t: r.data.res.title, score: r.data.res.total && r.kind === 'sim' ? r.data.res.total : r.data.res.score, grade: r.data.res.grade, official: !!r.data.official, at: r.upd })); },
    // 順位。ほかの人については、上位 10 人の苗字と点だけを返す
    ranking(a, { u }) {
      const kind = ['exam', 'ins', 'aud'].includes(a.kind) ? a.kind : 'exam', p = load(u), lvs = kind === 'exam' ? (C.words.length >= 10 ? [0, 1, 2, 3] : [1, 2, 3]) : [1, 2, 3, 4].filter(l => { const o = officialCase(kind, l, weekKey(now())); return o && (l < 4 || seen4(p, o)); }), lv = lvs.includes(+a.lv) ? +a.lv : lvs[0], w = weekKey(now() - (a.back ? 7 * DAY : 0)), board = `${kind}-${lv}|${w}`, until = cfg.rankDaily ? morning(now(), 0) > now() ? morning(now(), -1) : morning(now(), 0) : now() + 1;
      const top = store.top(board, until, 10), me = store.myScore(board, u.id), c = kind !== 'exam' && officialCase(kind, lv, w);
      const mine = store.myScores(u.id).filter(s => s.board.startsWith(`${kind}-${lv}|`)).map(s => ({ week: s.board.split('|')[1], score: s.score })).sort((x, y) => (x.week < y.week ? -1 : 1)).slice(-8);
      return { kind, lv, lvs: lvs.map(l => ({ lv: l, name: LEVEL[l] })), offline: cfg.offline, aim: AIM, mine, week: w, daily: cfg.rankDaily, title: c ? c.title : kind === 'exam' ? `${LEVEL[lv]} 公式試験` : null, top: top.map(r => ({ name: r.name, score: r.score, ...(r.uid === u.id ? { me: true } : {}) })), me: me ? { score: me.score } : null };
    },
    me(a, { u }) {
      const p = load(u), t = T(p), st = allStars(C, p), n = Object.values(st).reduce((x, y) => x + y, 0);
      return { user: { emp: u.emp, name: u.name }, total: n, rank: rankOf(n), next: nextRank(n) && { n: nextRank(n)[0] - n, name: nextRank(n)[1] }, stars: C.subjects.map(s => ({ id: s.id, name: s.name, hall: s.hall, n: st[s.id] })), set: p.set, days: p.days.length, lessons: Object.values(p.lessons).filter(l => l.done).length, ofLessons: C.lessons.length, conf: p.conf, words: { ok: wordsOk(C, p), of: C.words.length }, looked: p.looked || 0, offline: cfg.offline,
        lic: (p.lic || []).filter(x => !x.sample).length, deeds: DEEDS.map(d => ({ name: d.name, d: d.d, at: p.titles[d.id] || null })), tactics: p.tactics,
        fug: C.traps.map(x => { const f = p.fug[x.id]; return f ? { id: x.id, name: x.name, real: x.real, tip: x.tip, g: x.g, st: f.st, lv: f.lv, n: f.n, from: f.from, born: f.born, days: daysBetween(f.born, t), due: f.st === 'loose' ? Math.max(0, daysBetween(t, f.due)) : null, now: f.st === 'loose' && f.due <= t, caught: f.hist.length } : { id: x.id, g: x.g }; }) };
    },
    settings(a, { u }) { const p = load(u); if (['l', 'r'].includes(a.hand)) p.set.hand = a.hand; if (['m', 'l'].includes(a.size)) p.set.size = a.size; if (['0', '1'].includes(String(a.snd))) p.set.snd = +a.snd; if (['0', '1', '2', '3'].includes(String(a.guide))) p.set.guide = +a.guide; save(u, p); return p.set; },
    async password(a, { u, sid }) { const pw = String(a.pw ?? ''); if (pw.length < 8) no('新しいパスワードは 8 文字以上にしてください'); if (await hash(String(a.old ?? ''), u.salt) !== u.hash) no('今のパスワードが違います', 403); const salt = id(16); store.setPassword(u.id, salt, await hash(pw, salt)); store.dropSessions(u.id, sid); return {}; },
    skip(a, { u }) { if (!isDemo(u)) no('できない操作です', 404); const p = load(u); p.skew = Math.max(0, (p.skew || 0) + Math.max(1, Math.min(30, a.days | 0)) * DAY); save(u, p); return { skew: Math.round(p.skew / DAY) }; },
    /** おためし用の社員だけ: 条件を飛ばして、全部の現場へ入れるようにする（もう一度押すと戻る） */
    demoOpen(a, { u }) { if (!isDemo(u)) no('できない操作です', 404); const p = load(u); p.all = p.all ? 0 : 1; save(u, p); return { all: !!p.all }; },
    // ---- SQA 監査員認定証（名称と条件は仮） ----
    licence(a, { u }) { const p = load(u); return { def: { name: CERT_DEF.name, note: CERT_DEF.note, months: CERT_DEF.months }, name: p.licName || u.name, demo: isDemo(u), levels: licences(C, p, T(p)), list: [...(p.lic || [])].reverse(), now: T(p) }; },
    licenceIssue(a, { u }) {
      const p = load(u), t = T(p), lv = +a.lv, name = String(a.name ?? '').normalize('NFKC').replace(/\s+/g, ' ').trim(), sample = !!a.sample && isDemo(u); if (!name || name.length > 24 || /[<>&"]/.test(name)) no('認定証に載せる名前を、24 文字までで入れてください');
      const l = licences(C, p, t).find(x => x.lv === lv); if (!sample && !l?.can) no('まだ発行の条件を満たしていません', 403); p.licName = name; const x = issue(C, p, sample ? 4 : lv, name, t, `EDU-SQA${sample ? 4 : lv}-${new Date(t + 9 * 36e5).getUTCFullYear()}-${id(3).toUpperCase()}`, sample); save(u, p); return x;
    },
    // ---- ことばの基礎（入門の 4 択） ----
    words(a, { u }) { const p = load(u); return { cats: C.cats.map(s => ({ id: s.id, name: s.name, ok: wordsOk(C, p, s.id), of: C.words.filter(q => q.s === s.id).length })).filter(s => s.of), ok: wordsOk(C, p), of: C.words.length }; },
    wordStart(a, { u }) {
      const p = load(u), s = C.S[a.s]?.id || '', items = wordSet(C, p, s, id(6)); if (!items.length) no('この分類の問題は、まだありません', 404);
      for (const o of store.openRuns(u.id)) if (o.kind === 'word') { o.st = 'quit'; store.putRun(o); } const r = newRun(u, 'word', '', { s, items, i: 0, ok: 0, was: allStars(C, p) });
      return { run: r.id, s, name: s ? C.S[s].name : 'おまかせ', qs: items.map(x => ({ ...pubQ(x), sn: C.S[C.Q[x.id].s].name, done: !!p.q[x.id]?.ok })) };
    },
    wordAnswer(a, { u }) {
      const r = mine(u, a.run), d = r.data, x = d.items[d.i]; if (r.kind !== 'word' || r.st !== 'open' || !x || a.i !== d.i) no('この問題は回答済みです', 409);
      const p = load(u), t = T(p), b = snap(p), q = C.Q[x.id], g = grade(q, x.seed, a.a); record(C, p, q, g.ok, null, t); const gn = gain(p, b, t); save(u, p); d.i++; if (g.ok) d.ok++;
      if (gn.stars.length || gn.titles.length || gn.rank || gn.opens.length) d.gain = { opens: [...(d.gain?.opens || []), ...gn.opens], stars: [...(d.gain?.stars || []), ...gn.stars], titles: [...(d.gain?.titles || []), ...gn.titles], rank: gn.rank || d.gain?.rank }; const end = d.i >= d.items.length; if (end) r.st = 'done'; store.putRun(r);
      return { ...g, term: q.w, end, ...(end ? { n: d.items.length, hit: d.ok, gain: d.gain, all: { ok: wordsOk(C, p, d.s), of: C.words.filter(q => !d.s || q.s === d.s).length } } : {}) };
    },
    // ---- 辞書 ----
    dict(a, { u }) {
      const p = load(u), q = String(a.q ?? '').slice(0, 60), T1 = w => ({ id: w.id, t: w.t, y: w.y, d: w.d, sn: C.S[w.s]?.name });
      if (!key(q)) return { recent: (p.dict || []).filter(i => C.W[i]).map(i => T1(C.W[i])), cats: C.cats.map(s => ({ id: s.id, name: s.name, n: C.terms.filter(w => w.s === s.id).length })).filter(s => s.n), n: C.terms.length };
      const r = find(q, d => d.k !== 'q' || !!p.q[d.id]), top = r[0]?.s || 0, pick = (k, n, min) => r.filter(x => x.k === k && x.s >= min).slice(0, n);
      return { q, exact: r.some(x => x.k === 'term' && x.s >= 58), terms: pick('term', 12, Math.max(24, top * (top >= 94 ? .62 : .45))).map((x, i) => ({ ...T1(C.W[x.id]), ...(i ? {} : { m: C.W[x.id].m }) })), lessons: pick('lesson', 5, 30).map(x => { const l = C.L[x.id], z = p.lessons[l.id]; return { id: l.id, t: l.title, sn: C.S[l.s].name, take: l.take, at: z?.done || null }; }).sort((x, y) => !!y.at - !!x.at), qs: pick('q', 5, 30).map(x => ({ id: x.id, t: brief(build(C.Q[x.id], 'review').pub), ok: p.q[x.id].last, at: p.q[x.id].at })), traps: pick('trap', 2, 40).map(x => ({ id: x.id, t: C.T[x.id].real, tip: C.T[x.id].tip })) };
    },
    dictList(a, { u }) { void u; const s = C.S[a.s] || no('分類がありません', 404); return { id: s.id, name: s.name, terms: C.terms.filter(w => w.s === s.id).sort((x, y) => x.y.localeCompare(y.y, 'ja')).map(w => ({ id: w.id, t: w.t, y: w.y, d: w.d })) }; },
    term(a, { u }) {
      const w = C.W[a.id] || no('用語がありません', 404), p = load(u), ks = [w.t, ...(w.al || [])].map(key).filter(x => x.length > 1), has = o => { const t = key(JSON.stringify(o)); return ks.some(k => t.includes(k)); };
      p.dict = [w.id, ...(p.dict || []).filter(i => i !== w.id)].slice(0, 12); p.looked = (p.looked || 0) + 1; award(C, p, T(p)); save(u, p);
      const l = [...new Set([w.l, ...C.lessons.filter(l => has([l.title, l.cards.map(c => [c.h, c.t]), l.take])).map(l => l.id)])].filter(i => C.L[i]).slice(0, 4);
      return { id: w.id, t: w.t, y: w.y, r: w.r, al: w.al || [], d: w.d, m: w.m, src: w.src, fig: w.fig, sn: C.S[w.s]?.name, rel: (w.rel || []).filter(i => C.W[i]).map(i => ({ id: i, t: C.W[i].t })), lessons: l.map(i => ({ id: i, t: C.L[i].title, at: p.lessons[i]?.done || null })), cases: C.cases.filter(c => seen4(p, c) && has([c.title, c.product, c.docs?.map(d => d.rows), c.judge.map(j => [j.t, j.q])])).slice(0, 4).map(c => ({ id: c.id, t: c.title, lv: c.lv, kind: c.kind })) };
    },
    /** 前に解いた問題を、答えと解説つきで見返す */
    solved(a, { u }) { const q = C.Q[a.id], p = load(u); if (!q || !p.q[a.id]) no('まだ解いていない問題です', 404); const pub = pubQ({ id: q.id, seed: 'review' }), g = grade(q, 'review', q.type === 'read' ? '' : -1); return { ...pub, ...g, ok: true, sn: C.S[q.s].name }; },
    // ---- 成績コード（個人版だけ。サーバー版は順位をそのまま共有する） ----
    codeMine(a, { u }) { const w = weekKey(now()), p = load(u); if (p.who == null) { p.who = parseInt(id(2), 16) & 65535; save(u, p); } const list = store.myScores(u.id).filter(s => s.board.endsWith('|' + w)).map(s => { const m = /^(\w+)-(\d)\|/.exec(s.board); return { kind: m[1], lv: +m[2], score: s.score, tie: s.tie }; }); return { week: w, end: weekEnd(now()), n: list.length, list: list.map(x => ({ kind: x.kind, lv: LEVEL[x.lv], score: x.score })), code: list.length ? encode({ week: w, name: u.name, who: p.who, list }) : null, people: people() }; },
    codeAdd(a, { u }) {
      if (!store.addGuest) no('この版では使いません', 404); const { list, bad } = decodeAll(a.t), p = load(u), got = new Map(); let mineN = 0, old = 0; if (!list.length) no(bad ? 'コードが途中で切れているか、文字が変わっています。もう一度コピーしてもらってください' : '成績コードが見つかりません。「KQA」で始まる文字を貼り付けてください');
      const w0 = weekKey(now() - 7 * 7 * DAY); for (const x of list) { if (x.who === p.who && x.name === u.name) { mineN++; continue; } if (x.week < w0 || x.week > weekKey(now())) { old++; continue; } for (const s of x.list) if (store.addGuest({ uid: `g${x.who}|${x.name}`, name: x.name, board: `${s.kind}-${s.lv}|${x.week}`, score: s.score, tie: s.tie, at: now() })) got.set(x.name + x.who, x.name); else if (!got.has(x.name + x.who)) got.set(x.name + x.who, x.name); }
      return { names: [...got.values()], bad, mine: mineN, old, people: people() };
    },
    codeDrop(a) { if (!store.dropGuests) no('この版では使いません', 404); store.dropGuests(String(a.id)); return { people: people() }; }
  };
  function people() { const m = new Map(); for (const g of store.guests?.() || []) { const k = m.get(g.uid) || { id: g.uid, name: g.name, n: 0, week: '' }; k.n++; if (g.board.split('|')[1] > k.week) k.week = g.board.split('|')[1]; m.set(g.uid, k); } return [...m.values()]; }

  /** 1 件の要求を処理する。token はログインの証 */
  async function call(method, args, { token, ip = '' } = {}) {
    args = args && typeof args === 'object' ? args : {};
    if (Object.hasOwn(open, method)) return open[method](args, { ip });
    if (!Object.hasOwn(api, method)) no('できない操作です', 404);
    const sid = token ? await sha(token) : null, s = sid && store.getSession(sid); if (!s || s.exp < now()) no('ログインしてください', 401);
    const u = store.getUser(s.uid); if (!u) no('ログインしてください', 401);
    return api[method](args, { u, sid, ip });
  }
  return { call, C, cfg };
}
