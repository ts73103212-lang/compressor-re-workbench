// アプリの機能（ログイン・学習・試験・案件・順位）。保存先と時計は外から渡す。サーバーと 1 ファイル体験版で共用
import { rng } from './rng.js';
import { weekKey, weekEnd, daysBetween, morning, DAY } from './time.js';
import { build, grade } from './quiz.js';
import { start, act, view, result } from './sim.js';
import { newProgress, stars, allStars, rankOf, nextRank, DEEDS, award, dueTraps, forecast, record, escape, quickSet, hits, touch, CERT_OK, NOTE_AFTER } from './progress.js';

export class UserError extends Error { constructor(m, code = 400) { super(m); this.user = true; this.code = code; } }
const no = (m, c) => { throw new UserError(m, c); };
const EXAM = { 1: { n: 10, min: 6, mix: { 1: 7, 2: 3 } }, 2: { n: 10, min: 7, mix: { 1: 2, 2: 6, 3: 2 } }, 3: { n: 10, min: 8, mix: { 2: 4, 3: 6 } } };
const CERT = { n: 8, min: 8 };
// 後日「あの時の問題」と思い出せる長さの見出し
const brief = q => { const t = x => String(x || '').replace(/\*\*/g, ''), s = t(q.scene), n = t(q.q); return n.length >= 24 || !s ? (n.length > 70 ? n.slice(0, 69) + '…' : n) : `${s.length > 46 ? s.slice(0, 45) + '…' : s} ${n}`; };
export const LEVEL = [, '初級', '中級', '上級'];

export function createService({ content: C, store, now = Date.now, id, hash, sha, config = {} }) {
  const cfg = { demo: false, entryCode: '', empPattern: '^[0-9]{4,8}$', rankDaily: false, sessionDays: 14, roster: null, ...config };
  const fails = new Map();
  const empOf = e => String(e ?? '').normalize('NFKC').trim(), nameOf = n => String(n ?? '').normalize('NFKC').trim();
  const block = k => { const f = fails.get(k); if (f && f.n >= 8 && now() - f.at < 10 * 60e3) no('続けて間違えたため、10 分ほど待ってからもう一度お試しください', 429); };
  const miss = k => { const f = fails.get(k); fails.set(k, { n: f && now() - f.at < 10 * 60e3 ? f.n + 1 : 1, at: now() }); if (fails.size > 5000) fails.clear(); };
  const load = u => ({ ...newProgress(), ...store.getProgress(u.id) }), save = (u, p) => store.putProgress(u.id, p);
  const T = p => now() + (cfg.demo ? p.skew || 0 : 0);                    // 学習の時計。体験用の「日付を進める」はここだけに効く

  async function session(u) { const token = id(32); store.putSession(await sha(token), u.id, now() + cfg.sessionDays * DAY); return { token, user: { emp: u.emp, name: u.name } }; }
  function check(emp, name) {
    if (!new RegExp(cfg.empPattern).test(emp)) no('従業員番号は、数字だけで入れてください（4〜8 桁）');
    if (!/^[\p{sc=Han}\p{sc=Hiragana}\p{sc=Katakana}ーA-Za-z々ヶ'-]{1,12}$/u.test(name)) no('苗字は、空白を入れずに 12 文字までで入れてください');
  }
  const gain = (p, b, t) => { const a = allStars(C, p), got = award(C, p, t), n = Object.values(a).reduce((x, y) => x + y, 0), m = Object.values(b).reduce((x, y) => x + y, 0); return { stars: C.subjects.filter(s => a[s.id] > b[s.id]).map(s => ({ s: s.id, name: s.name, hall: s.hall, from: b[s.id], to: a[s.id] })), titles: got, rank: rankOf(n) !== rankOf(m) ? rankOf(n) : undefined }; };
  const mine = (u, rid) => { const r = store.getRun(rid); if (!r || r.uid !== u.id) no('記録が見つかりません', 404); return r; };
  const newRun = (u, kind, key, data) => { const r = { id: id(12), uid: u.id, kind, key, st: 'open', at: now(), data }; store.putRun(r); return r; };
  const officialCase = (kind, lv, w) => { const l = C.cases.filter(c => c.kind === kind && c.lv === lv); return l.length ? l[rng('case|' + kind + lv + w).int(0, l.length - 1)] : null; };

  // ---- 試験 ----
  function examSet(kind, x, seed) {
    const r = rng('exam|' + kind + x + seed), out = [], per = {};
    const take = (n, f, cap) => { for (const q of r.shuffle(C.questions.filter(f))) { if (n <= 0) break; if (out.includes(q) || (per[q.s] || 0) >= cap) continue; out.push(q); per[q.s] = (per[q.s] || 0) + 1; n--; } return n; };
    if (kind === 'cert') take(CERT.n, q => q.s === x, 99);
    else for (const [lv, n] of Object.entries(EXAM[x].mix)) { const rest = take(n, q => q.lv === +lv, 2); if (rest) take(rest, q => q.lv === +lv, 99); }
    return out.map(q => ({ id: q.id, seed: `${seed}|${q.id}` }));
  }
  const examView = r => ({ run: r.id, kind: r.data.kind, title: r.data.title, end: r.data.end, now: now(), total: r.data.qs.length, ans: r.data.ans, qs: r.data.qs.map(x => { const { id: _, ...pub } = build(C.Q[x.id], x.seed).pub; return pub; }) });
  function examClose(u, r) {
    if (r.st === 'done') return r.data.res;
    const d = r.data, p = load(u), t = T(p), b = allStars(C, p), items = [], lost = [];
    d.qs.forEach((x, i) => {
      const q = C.Q[x.id], a = d.ans[i], g = grade(q, x.seed, a ?? (q.type === 'read' ? '' : -1)), pub = build(q, x.seed).pub, said = a == null ? '未回答' : pub.o && !Array.isArray(a) ? pub.o[a] : undefined;
      const f = record(C, p, q, g.ok, null, t, { said, text: brief(pub) }); if (f.lost) lost.push(f.lost); items.push({ ...pub, a: a ?? null, ...g });
    });
    const ok = items.filter(i => i.ok).length, secs = Math.min(Math.round((now() - r.at) / 1000), Math.round((d.end - r.at) / 1000)), score = Math.round(1000 * ok / items.length);
    if (d.kind === 'cert') { const c = (p.certs[d.key] ??= { best: 0 }); c.best = Math.max(c.best, ok / items.length); c.at = t; }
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
    const c = C.C[r.data.s.c], s = r.data.s, res = result(c, s), p = load(u), t = T(p), b = allStars(C, p); touch(p, t);
    const k = (p.cases[c.id] ??= { n: 0, best: 0 }); k.n++; k.first ??= res.total; k.last = res.total; k.grade = res.total >= k.best ? res.grade : k.grade; k.best = Math.max(k.best, res.total); k.at = t;
    const ng = res.items.some(i => i.right && /不|隔離|保留|差し戻/.test(i.right)); k.outcome = res.items.some(i => i.kind === 'miss') ? 'missed' : ng ? 'caught' : 'none';
    for (const x of c.learn) p.since[x] ??= t;
    const lost = res.traps.map(x => { const again = !!p.fug[x.trap]; escape(p, x.trap, t, { k: 'case', id: c.id, s: x.s, label: `${c.title}：${x.label}`, said: x.said }); const q = C.T[x.trap]; return { id: q.id, name: q.name, real: q.real, tip: q.tip, g: q.g, again }; });
    for (const e of res.events) if (e.tactic && e.sc === 2) p.tactics[e.tactic] ??= t;
    if (res.events.some(e => e.danger && e.sc === 2)) p.f_stop = 1; if (c.kind === 'aud' && res.total >= 800 && !res.items.some(i => i.over)) p.f_fair = 1;
    if (c.marks?.some(m => m.rake && s.marks[m.id]?.ok)) p.f_rake = 1; if (c.lv >= 2 && res.parts.proof >= 300) p.f_proof = 1;
    if (r.data.official) store.addScore({ uid: u.id, board: r.key, score: res.total, tie: res.time, at: now() });
    const g = gain(p, b, t); save(u, p); const twin = C.cases.find(x => x.pair === c.pair && x.kind !== c.kind);
    r.st = 'done'; r.data.res = { ...res, run: r.id, id: c.id, lv: c.lv, sub: c.sub, model: c.model, lost, gain: g, best: k.best, nth: k.n, prev: k.n > 1 ? k.first : null, twin: twin && { id: twin.id, kind: twin.kind, title: twin.title, done: !!p.cases[twin.id] } }; store.putRun(r);
    return r.data.res;
  }

  const pubQ = x => { const { id: _, ...q } = build(C.Q[x.id], x.seed).pub; return q; };
  const noteView = n => ({ id: n.id, l: n.l, title: C.L[n.l]?.title, q: C.L[n.l]?.say.q, at: n.at, t: n.t, hit: n.hit, rev: n.rev, due: n.due });

  // ---- 公開する機能。a=入力、x={ u: 利用者, ip } ----
  const open = {
    info: () => ({ demo: cfg.demo, trial: !!cfg.trial, subjects: C.subjects }),
    async register(a, x) {
      const emp = empOf(a.emp), name = nameOf(a.name), pw = String(a.pw ?? ''); block('r' + x.ip); check(emp, name);
      if (!cfg.entryCode || String(a.code ?? '').normalize('NFKC').trim() !== cfg.entryCode) { miss('r' + x.ip); no('入館パスワードが違います。社内の案内を確認してください', 403); }
      if (cfg.roster && cfg.roster.get(emp) !== name) { miss('r' + x.ip); no('従業員番号と苗字の組が、名簿にありません。管理者に確認してください', 403); }
      if (pw.length < 8) no('自分のパスワードは 8 文字以上にしてください'); if (pw === cfg.entryCode || pw === emp) no('入館パスワードや従業員番号とは違うパスワードにしてください');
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
      const nextL = C.lessons.filter(l => !p.lessons[l.id]?.done).sort((x, y) => x.n - y.n || (st[x.s] - st[y.s]))[0], w = weekKey(now()), due = dueTraps(p, t).length, notes = p.notes.filter(x => x.due <= t).length;
      const resume = runs.map(r => r.kind === 'sim' ? { k: 'sim', run: r.id, t: C.C[r.data.s.c].title, sub: `残り ${Math.max(0, C.C[r.data.s.c].budget - r.data.s.t)} 分${r.data.official ? '・公式戦' : ''}`, at: r.upd } : r.kind === 'exam' ? { k: 'exam', run: r.id, t: r.data.title, sub: '時間が進んでいます', at: Infinity, end: r.data.end } : { k: 'quick', run: r.id, t: '今日の3分', sub: `${r.data.i + 1} / ${r.data.items.length} 問目`, at: r.upd });
      if (p.cur && C.L[p.cur.id]) resume.push({ k: 'lesson', id: p.cur.id, t: C.L[p.cur.id].title, sub: '学習の途中', at: p.cur.at });
      return { user: { emp: u.emp, name: u.name }, demo: cfg.demo, skew: Math.round((p.skew || 0) / DAY), set: p.set, total: n, max: C.subjects.length * 5, rank: rankOf(n), next: nextRank(n) && { n: nextRank(n)[0] - n, name: nextRank(n)[1] }, lamps: C.subjects.map(s => ({ ...s, floors: stars(C, p, s.id).map(f => f.ok ? 3 : Math.floor(f.have / f.need * 3)), n: st[s.id] })),
        resume: resume.sort((x, y) => y.at - x.at).slice(0, 3), due, notes, forecast: forecast(p, t), lesson: nextL && { id: nextL.id, t: nextL.title, s: C.S[nextL.s].name }, first: !Object.keys(p.lessons).length && !Object.keys(p.q).length, days: p.days.length, week: { key: w, end: weekEnd(now()) }, back: p.days.length > 1 ? daysBetween(Date.parse(p.days.at(-1)), t) : 0 };
    },
    library(a, { u }) { const p = load(u); return C.subjects.map(s => ({ ...s, n: stars(C, p, s.id).filter(x => x.ok).length, done: C.lessons.filter(l => l.s === s.id && p.lessons[l.id]?.done).length, of: C.lessons.filter(l => l.s === s.id).length })); },
    subject(a, { u }) { const s = C.S[a.id] || no('科目がありません', 404), p = load(u); return { ...s, stars: stars(C, p, s.id).map(x => ({ ...x, cases: x.cases?.map(i => ({ id: i, title: C.C[i].title, lv: C.C[i].lv, kind: C.C[i].kind, best: p.cases[i]?.best || 0 })) })), lessons: C.lessons.filter(l => l.s === s.id).map(l => ({ id: l.id, title: l.title, take: p.lessons[l.id]?.done ? l.take : undefined, done: !!p.lessons[l.id]?.done })), cert: p.certs[s.id]?.best ?? null, nq: CERT.n, min: CERT.min }; },
    lesson(a, { u }) {
      const l = C.L[a.id] || no('学習がありません', 404), p = load(u), sd = id(6), step = p.cur?.id === l.id ? p.cur.step : 0;
      if (step === 0) { p.cur = { id: l.id, step: 0, at: T(p), seed: sd }; save(u, p); } const seed = p.cur.seed || sd;
      return { id: l.id, s: C.S[l.s], title: l.title, step, hook: l.hook, cards: l.cards, take: l.take, say: { q: l.say.q, n: l.say.pts.length }, drill: l.drill.map(d => pubQ({ id: d, seed: seed + d })), done: !!p.lessons[l.id]?.done };
    },
    lessonStep(a, { u }) { const p = load(u); if (p.cur?.id === a.id) { p.cur.step = Math.max(0, Math.min(99, a.step | 0)); p.cur.at = T(p); save(u, p); } return {}; },
    lessonAnswer(a, { u }) {
      const l = C.L[a.id] || no('学習がありません', 404), p = load(u), q = C.Q[l.drill[a.i]] || no('問題がありません'), seed = (p.cur?.id === l.id ? p.cur.seed : '') + q.id, t = T(p), g = grade(q, seed, a.a), pub = build(q, seed).pub;
      const f = record(C, p, q, g.ok, a.conf === 'hi' ? 'hi' : 'lo', t, { said: pub.o?.[a.a], text: brief(pub) }); save(u, p); return { ...g, ...f };
    },
    lessonSay(a, { u }) {
      const l = C.L[a.id] || no('学習がありません', 404), t = String(a.t ?? '').trim().slice(0, 600); if (t.length < 5) no('5 文字以上で書いてください');
      const p = load(u), now_ = T(p), hit = hits(l, t); p.notes = p.notes.filter(n => !(n.l === l.id && now_ - n.at < 3600e3 && !n.rev.length)); p.notes.push({ id: id(6), l: l.id, at: now_, t, hit, rev: [], due: morning(now_, 5) }); save(u, p);
      return { hit, pts: l.say.pts.map(x => x.t), model: l.say.model };
    },
    lessonDone(a, { u }) {
      const l = C.L[a.id] || no('学習がありません', 404), p = load(u), t = T(p), b = allStars(C, p); touch(p, t); const first = !p.lessons[l.id]?.done; p.lessons[l.id] = { done: p.lessons[l.id]?.done || t, last: t }; p.since[l.s] ??= t; if (p.cur?.id === l.id) p.cur = null;
      const g = gain(p, b, t); save(u, p); const nx = C.lessons.find(x => x.s === l.s && !p.lessons[x.id]?.done); return { first, take: l.take, s: C.S[l.s], n: stars(C, p, l.s).filter(x => x.ok).length, floors: stars(C, p, l.s).map(f => f.ok ? 3 : Math.floor(f.have / f.need * 3)), gain: g, next: nx && { id: nx.id, title: nx.title }, forecast: forecast(p, t) };
    },
    // 今日の 3 分
    quickStart(a, { u }) {
      const op = store.openRuns(u.id).find(r => r.kind === 'quick'), p = load(u); const r = op || newRun(u, 'quick', '', { i: 0, items: quickSet(C, p, T(p), id(6)), log: [] }); return api.quickGet({ run: r.id }, { u });
    },
    quickGet(a, { u }) {
      const r = mine(u, a.run), d = r.data, x = d.items[d.i], p = load(u); if (!x) { r.st = 'done'; store.putRun(r); const n = d.log.length; return { run: r.id, end: true, n, ok: d.log.filter(l => l.ok).length, caught: d.log.filter(l => l.caught).map(l => l.caught), lost: d.log.filter(l => l.lost).map(l => l.lost), gain: d.gain, forecast: forecast(p, T(p)) }; }
      const nt = x.k === 'note' && p.notes.find(n => n.id === x.id); return { run: r.id, i: d.i, n: d.items.length, k: x.k, q: x.k === 'q' ? { ...pubQ(x), sn: C.S[C.Q[x.id].s].name } : undefined, note: nt ? { ...noteView(nt), days: daysBetween(nt.at, T(p)) } : undefined };
    },
    quickAnswer(a, { u }) {
      const r = mine(u, a.run), d = r.data, x = d.items[d.i]; if (r.st !== 'open' || !x || a.i !== d.i) no('この問題は回答済みです', 409); const p = load(u), t = T(p), b = allStars(C, p); let out;
      if (x.k === 'note') out = a.t ? api.noteRevise({ id: x.id, t: a.t }, { u }) : { skip: true };
      else { const q = C.Q[x.id], g = grade(q, x.seed, a.a), pub = build(q, x.seed).pub, f = record(C, p, q, g.ok, a.conf === 'hi' ? 'hi' : 'lo', t, { fug: x.fug, said: pub.o?.[a.a], text: brief(pub) }), gn = gain(p, b, t); save(u, p); d.log.push({ ok: g.ok, ...f }); if (gn.stars.length || gn.titles.length || gn.rank) d.gain = { stars: [...(d.gain?.stars || []), ...gn.stars], titles: [...(d.gain?.titles || []), ...gn.titles], rank: gn.rank || d.gain?.rank }; out = { ...g, ...f }; }
      d.i++; store.putRun(r); return { ...out, last: d.i >= d.items.length };
    },
    noteRevise(a, { u }) {
      const p = load(u), n = p.notes.find(n => n.id === a.id) || no('記録がありません', 404), l = C.L[n.l], t = String(a.t ?? '').trim().slice(0, 600), now_ = T(p); if (t.length < 5) no('5 文字以上で書いてください');
      const old = n.rev.at(-1) || n; n.rev.push({ at: now_, t, hit: hits(l, t) }); n.due = morning(now_, 21); touch(p, now_); const got = award(C, p, now_); save(u, p); return { before: old.t, bhit: old.hit, hit: n.rev.at(-1).hit, pts: l.say.pts.map(x => x.t), model: l.say.model, titles: got };
    },
    // 試験
    exams(a, { u }) {
      const w = weekKey(now()), p = load(u), mineRuns = store.openRuns(u.id).filter(r => !expire(u, r));
      return { week: w, end: weekEnd(now()), levels: [1, 2, 3].map(lv => { const board = `exam-${lv}|${w}`, r = store.runByKey(u.id, board); return { lv, name: LEVEL[lv], n: EXAM[lv].n, min: EXAM[lv].min, st: r ? (r.st === 'done' ? 'done' : 'open') : 'new', run: r?.id, score: r?.st === 'done' ? r.data.res.score : null, best: p.exams[lv]?.best || null }; }), subjects: C.subjects.map(s => ({ ...s, best: p.certs[s.id]?.best ?? null })), cert: CERT, open: mineRuns.find(r => r.kind === 'exam')?.id };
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
      const p = load(u), w = weekKey(now()), op = store.openRuns(u.id).filter(r => r.kind === 'sim');
      const one = c => { const k = p.cases[c.id], board = `${c.kind}-${c.lv}|${w}`, of = officialCase(c.kind, c.lv, w)?.id === c.id, r = of && store.runByKey(u.id, board); return { id: c.id, kind: c.kind, lv: c.lv, title: c.title, sub: c.sub, vendor: c.vendor, place: c.place, est: c.est, budget: c.budget, learn: c.learn.map(s => C.S[s].name), best: k?.best || null, grade: k?.grade, n: k?.n || 0, open: op.find(r => r.data.s.c === c.id && !r.data.official)?.id, official: of ? { st: r ? r.st : 'new', run: r?.id, score: r?.st === 'done' ? r.data.res.total : null } : null }; };
      const pairs = [...new Set(C.cases.map(c => c.pair))]; return { end: weekEnd(now()), pairs: pairs.map(x => { const l = C.cases.filter(c => c.pair === x), i = l.find(c => c.kind === 'ins') || l[0]; return { id: x, product: i.product, model: i.model, lv: Math.min(...l.map(c => c.lv)), both: l.length > 1 && l.every(c => p.cases[c.id]), cases: l.sort((m, n) => (m.kind < n.kind ? 1 : -1)).map(one) }; }) };
    },
    simStart(a, { u }) {
      const c = C.C[a.id] || no('案件がありません', 404), w = weekKey(now()), board = `${c.kind}-${c.lv}|${w}`, p = load(u); let r;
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
      const kind = ['exam', 'ins', 'aud'].includes(a.kind) ? a.kind : 'exam', lv = [1, 2, 3].includes(+a.lv) ? +a.lv : 1, w = weekKey(now() - (a.back ? 7 * DAY : 0)), board = `${kind}-${lv}|${w}`, until = cfg.rankDaily ? morning(now(), 0) > now() ? morning(now(), -1) : morning(now(), 0) : now() + 1;
      const top = store.top(board, until, 10), me = store.myScore(board, u.id), c = kind !== 'exam' && officialCase(kind, lv, w);
      return { kind, lv, week: w, daily: cfg.rankDaily, title: c ? c.title : kind === 'exam' ? `${LEVEL[lv]} 公式試験` : null, top: top.map(r => ({ name: r.name, score: r.score, ...(r.uid === u.id ? { me: true } : {}) })), me: me ? { score: me.score } : null };
    },
    me(a, { u }) {
      const p = load(u), t = T(p), st = allStars(C, p), n = Object.values(st).reduce((x, y) => x + y, 0);
      return { user: { emp: u.emp, name: u.name }, total: n, rank: rankOf(n), next: nextRank(n) && { n: nextRank(n)[0] - n, name: nextRank(n)[1] }, stars: C.subjects.map(s => ({ id: s.id, name: s.name, hall: s.hall, n: st[s.id] })), set: p.set, days: p.days.length, lessons: Object.values(p.lessons).filter(l => l.done).length, ofLessons: C.lessons.length, conf: p.conf, demo: cfg.demo, skew: Math.round((p.skew || 0) / DAY),
        deeds: DEEDS.map(d => ({ name: d.name, d: d.d, at: p.titles[d.id] || null })), tactics: p.tactics,
        fug: C.traps.map(x => { const f = p.fug[x.id]; return f ? { id: x.id, name: x.name, real: x.real, tip: x.tip, g: x.g, st: f.st, lv: f.lv, n: f.n, from: f.from, born: f.born, days: daysBetween(f.born, t), due: f.st === 'loose' ? Math.max(0, daysBetween(t, f.due)) : null, now: f.st === 'loose' && f.due <= t, caught: f.hist.length } : { id: x.id, g: x.g }; }), notes: p.notes.map(noteView).reverse().map(x => ({ ...x, ready: x.due <= t, days: daysBetween(x.at, t) })) };
    },
    settings(a, { u }) { const p = load(u); if (['l', 'r'].includes(a.hand)) p.set.hand = a.hand; if (['m', 'l'].includes(a.size)) p.set.size = a.size; save(u, p); return p.set; },
    async password(a, { u, sid }) { const pw = String(a.pw ?? ''); if (pw.length < 8) no('新しいパスワードは 8 文字以上にしてください'); if (await hash(String(a.old ?? ''), u.salt) !== u.hash) no('今のパスワードが違います', 403); const salt = id(16); store.setPassword(u.id, salt, await hash(pw, salt)); store.dropSessions(u.id, sid); return {}; },
    skip(a, { u }) { if (!cfg.demo) no('できない操作です', 404); const p = load(u); p.skew = Math.max(0, (p.skew || 0) + Math.max(1, Math.min(30, a.days | 0)) * DAY); save(u, p); return { skew: Math.round(p.skew / DAY) }; }
  };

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
