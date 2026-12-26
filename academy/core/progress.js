// 学習の記録: ★、異常図鑑（見逃した異常の、日を置いた再挑戦）、称号
import { morning, daysBetween, dayKey } from './time.js';
import { rng } from './rng.js';

export const newProgress = () => ({ v: 1, lessons: {}, q: {}, since: {}, spaced: {}, fug: {}, dict: [], certs: {}, exams: {}, cases: {}, titles: {}, tactics: {}, conf: { hi: [0, 0], lo: [0, 0] }, days: [], set: { hand: 'r', size: 'm', snd: 1, guide: 2 }, cur: null, skew: 0, lic: [] });

// ---- ★（1 つ 1 つが建物の 1 階分の明かりになる） ----
export const CERT_OK = .75, CASE_OK = 800, SPACED = 3, WORDS = 10, PASS = 650;
export const wordsOk = (C, p, sid) => C.words.filter(q => (!sid || q.s === sid) && p.q[q.id]?.ok).length;
export function stars(C, p, sid) {
  const L = C.lessons.filter(l => l.s === sid), done = L.filter(l => p.lessons[l.id]?.done).length, cert = p.certs[sid]?.best || 0;
  const cs = C.cases.filter(c => c.learn.includes(sid)), best = Math.max(0, ...cs.map(c => p.cases[c.id]?.best || 0)), sp = (p.spaced[sid] || []).length;
  return [
    { t: 'はじめる', d: `学習を 1 つ終えるか、ことばの基礎で ${WORDS} 語正解する`, have: done ? 1 : Math.min(1, wordsOk(C, p, sid) / WORDS), need: 1, show: done ? '' : `${Math.min(WORDS, wordsOk(C, p, sid))} / ${WORDS} 語` },
    { t: '学びきる', d: `学習 ${L.length} つをすべて終える`, have: done, need: L.length },
    { t: '試す', d: `科目試験で ${CERT_OK * 100}% 以上`, have: Math.min(cert, CERT_OK), need: CERT_OK, pct: cert },
    { t: '日を置いて思い出す', d: `翌日以降に正解した日が ${SPACED} 日`, have: Math.min(SPACED, sp), need: SPACED },
    { t: '現場で使う', d: `関係する検査・監査で ${CASE_OK} 点以上`, have: Math.min(best, CASE_OK), need: CASE_OK, pct: best, cases: cs.map(c => c.id) }
  ].map(x => ({ ...x, ok: x.have >= x.need }));
}
export const starCount = (C, p, sid) => stars(C, p, sid).filter(x => x.ok).length;
export const allStars = (C, p) => Object.fromEntries(C.subjects.map(s => [s.id, starCount(C, p, s.id)]));

// ---- 称号 ----
export const RANKS = [[0, '入校生'], [3, '見習い検査員'], [8, '検査員'], [18, '主任検査員'], [30, '上級検査員'], [45, '品質の案内人'], [60, '灯台守']];
export const rankOf = n => RANKS.findLast(r => n >= r[0])[1];
export const nextRank = n => RANKS.find(r => n < r[0]);
export const DEEDS = [
  { id: 'lamp', name: '最初の灯', d: '学習を 1 つ終えた', ok: p => Object.values(p.lessons).some(l => l.done) },
  { id: 'again', name: '再会', d: '以前見逃した異常を、日を置いて見抜いた', ok: p => Object.values(p.fug).some(f => f.hist?.length) },
  { id: 'stop', name: '止める勇気', d: '現場の重大な危険を、その場で止めた', ok: p => p.f_stop },
  { id: 'fair', name: '冤罪なし', d: '監査で、無実の指摘を 1 つもせずに A 評価以上', ok: p => p.f_fair },
  { id: 'rake', name: '斜光の目', d: '光を斜めに当てて、隠れたきずを見つけた', ok: p => p.f_rake },
  { id: 'both', name: '両面の目', d: '同じ製品を、検査と監査の両方で 650 点以上', ok: (p, C) => C.cases.some(a => a.kind === 'ins' && p.cases[a.id]?.best >= 650 && C.cases.some(b => b.kind === 'aud' && b.pair === a.pair && p.cases[b.id]?.best >= 650)) },
  { id: 'proof', name: '根拠の人', d: '中級以上の案件で、根拠の点が満点', ok: p => p.f_proof },
  { id: 'calm', name: '動じない人', d: '5 種類の手口に、証拠で返した', ok: p => Object.keys(p.tactics).length >= 5 },
  { id: 'word', name: 'ことばの土台', d: 'ことばの基礎で、100 語に正解した', ok: (p, C) => wordsOk(C, p) >= 100 },
  { id: 'dict', name: '調べる習慣', d: '辞書で 20 語を調べた', ok: p => (p.looked || 0) >= 20 },
  { id: 'know', name: '己を知る', d: '「確信あり」の 20 答で正解率 90% 以上', ok: p => p.conf.hi[0] >= 20 && p.conf.hi[1] / p.conf.hi[0] >= .9 },
  { id: 'shelf', name: '図鑑の達人', d: '5 種類の異常を、図鑑に登録した', ok: p => Object.values(p.fug).filter(f => f.st === 'kept').length >= 5 },
  { id: 'trip', name: '出張デビュー', d: '受入検査で力をつけ、出張検査を任された', ok: (p, C) => !!gates(C, p).out[2]?.need.every(x => x.ok) },
  { id: 'sqa', name: '監査デビュー', d: '監査の勉強を終え、サプライヤ監査を任された', ok: (p, C) => !!gates(C, p).aud[2]?.need.every(x => x.ok) },
  { id: 'ahead', name: '一歩先の目', d: '見落としやすいリスクまで捉えて、S 評価を取った', ok: p => Object.values(p.cases).some(k => k.grade === 'S' && k.ahead) },
  { id: 'high', name: '上級の現場', d: '上級の案件を B 評価以上で終えた', ok: (p, C) => C.cases.some(c => c.lv === 3 && p.cases[c.id]?.best >= PASS) },
  { id: 'top', name: 'ユニットを見た人', d: '最上級の案件を B 評価以上で終えた', ok: (p, C) => C.cases.some(c => c.lv === 4 && p.cases[c.id]?.best >= PASS) }
];
/** 担当できる仕事。受入検査（in）→ 出張検査（out）→ 監査（aud）。A 評価以上（800 点）で次が開く */
export const TRACK = { in: '受入検査', out: '出張検査', aud: '監査' }, A_OK = 800, TRIP = 4, AUD_CERT = .75;
export const trackOf = c => (c.kind === 'aud' ? 'aud' : c.track || 'in');
const LVN = ['入門', '初級', '中級', '上級', '最上級'];
export function gates(C, p) {
  const isA = c => (p.cases[c.id]?.best || 0) >= A_OK, of = (t, l) => C.cases.filter(c => trackOf(c) === t && l.includes(c.lv)), cnt = (t, l, n) => { const x = of(t, l), have = x.filter(isA).length, need = n ?? x.length; return { t: n ? `${TRACK[t]}で A 評価以上を ${n} つ` : `${TRACK[t]}の${l.map(i => LVN[i]).join('・')}を、すべて A 評価以上`, have: Math.min(have, need), need, ok: have >= need && need > 0 }; };
  const al = C.lessons.filter(l => l.s === 'audit'), ad = al.filter(l => p.lessons[l.id]?.done).length, ce = p.certs.audit?.best || 0, trip = cnt('in', [1, 2], TRIP);
  const prep = [trip, { t: '監査の学習をすべて終える', have: ad, need: al.length, ok: ad >= al.length, go: 'subject/audit' }, { t: `監査の科目試験で ${AUD_CERT * 100}% 以上`, have: ce >= AUD_CERT ? 1 : 0, need: 1, ok: ce >= AUD_CERT, go: 'subject/audit' }];
  const G = { in: { 1: [], 2: [] }, out: { 2: [trip], 3: [trip, cnt('out', [2])], 4: [trip, cnt('out', [2]), cnt('out', [3])] }, aud: { 2: prep, 3: [...prep, cnt('aud', [2])], 4: [...prep, cnt('aud', [2]), cnt('aud', [3])] } }, out = {};
  for (const [t, l] of Object.entries(G)) { out[t] = {}; for (const [lv, need] of Object.entries(l)) if (of(t, [+lv]).length) out[t][lv] = { open: !!p.all || need.every(x => x.ok), need }; }
  return out;
}
export const allowed = (C, p, c) => !!gates(C, p)[trackOf(c)][c.lv]?.open;
export const opened = (C, p) => Object.entries(gates(C, p)).flatMap(([t, l]) => Object.entries(l).filter(x => x[1].open).map(x => `${t}-${x[0]}`));
/** 次の目標（ホームに 1 行だけ出す） */
export function goal(C, p) { const g = gates(C, p); for (const [t, lv] of [['out', 2], ['aud', 2], ['out', 3], ['aud', 3], ['out', 4], ['aud', 4]]) { const x = g[t][lv]; if (x && !x.open) return { t, lv, name: `${TRACK[t]}${lv > 2 ? `の${LVN[lv]}` : ''}`, need: x.need.filter(n => !n.ok) }; } return null; }
export function award(C, p, now) { const got = []; for (const d of DEEDS) if (!p.titles[d.id] && d.ok(p, C)) { p.titles[d.id] = now; got.push({ name: d.name, d: d.d }); } return got; }

// ---- 異常図鑑: 見逃した異常は、日を置いて別の問題で再挑戦になる ----
const NEXT = [1, 3, 7];                                         // 見逃し→翌日、1 回見抜く→3 日後、2 回→7 日後、3 回で図鑑に登録
export function escape(p, trap, now, from) {
  const f = p.fug[trap] ?? { n: 0, seen: [], hist: [] };
  p.fug[trap] = { ...f, st: 'loose', lv: 0, n: f.n + 1, born: now, due: morning(now, NEXT[0]), from, seen: [...new Set([...f.seen, ...(from.k === 'q' ? [from.id] : [])])].slice(-12) };
}
function capture(p, trap, now, qid) {
  const f = p.fug[trap]; f.lv++; f.hist.push({ at: now, q: qid }); f.seen = [...new Set([...f.seen, qid])].slice(-12);
  if (f.lv >= NEXT.length) { f.st = 'kept'; f.due = null; } else f.due = morning(now, NEXT[f.lv]);
  return f;
}
export const dueTraps = (p, now) => Object.entries(p.fug).filter(([, f]) => f.st === 'loose' && f.due <= now).sort((a, b) => a[1].due - b[1].due).map(x => x[0]);
export function forecast(p, now) {                              // 次に再挑戦が来る日
  const l = Object.values(p.fug).filter(f => f.st === 'loose' && f.due > now).map(f => f.due); if (!l.length) return null;
  const m = Math.min(...l), d = Math.max(0, daysBetween(now, m)); return { days: d, n: l.filter(x => dayKey(x) === dayKey(m)).length };
}
export function disguise(C, p, trap, seed) {                   // 前と違う製品・科目の問題に化ける
  const f = p.fug[trap], r = rng(seed), all = r.shuffle(C.questions.filter(q => q.trap === trap)), fresh = all.filter(q => !f?.seen.includes(q.id));
  return fresh.find(q => q.s !== f?.from?.s) || fresh[0] || all.sort((a, b) => (p.q[a.id]?.at || 0) - (p.q[b.id]?.at || 0))[0];
}

/** 1 問の答えを記録する。fug=再挑戦として出した時の型 */
export function record(C, p, q, ok, conf, now, { fug, said, text } = {}) {
  touch(p, now);
  const r = (p.q[q.id] ??= { n: 0, ok: 0 }); r.n++; if (ok) r.ok++; r.at = now; r.last = ok ? 1 : 0;
  if (conf) { const c = p.conf[conf]; c[0]++; if (ok) c[1]++; }
  if (ok && p.since[q.s] && daysBetween(p.since[q.s], now) >= 1) { const l = (p.spaced[q.s] ??= []), k = dayKey(now); if (!l.includes(k)) l.push(k); }
  p.since[q.s] ??= now;
  const T = C.T[q.trap]; if (!T) return {};
  if (!ok) { const again = !!p.fug[q.trap]; escape(p, q.trap, now, { k: 'q', id: q.id, s: q.s, label: String(text || q.q || ''), said: said?.slice(0, 60), hi: conf === 'hi' }); return { lost: { id: T.id, name: T.name, real: T.real, tip: T.tip, g: T.g, again, hi: conf === 'hi' } }; }
  if (fug && p.fug[fug]?.st === 'loose') { const b = { ...p.fug[fug] }, f = capture(p, fug, now, q.id); return { caught: { id: T.id, name: T.name, real: T.real, tip: T.tip, g: T.g, days: daysBetween(b.born, now), from: b.from, lv: f.lv, kept: f.st === 'kept', next: f.due ? daysBetween(now, f.due) : null } }; }
  return {};
}
export function touch(p, now) { const k = dayKey(now); if (p.days.at(-1) !== k) p.days = [...p.days, k].slice(-400); }

/** 今日の 3 分。再挑戦 → 学んだ科目の問題 */
export function quickSet(C, p, now, seed) {
  const r = rng(seed), items = [], used = new Set(), add = (q, fug) => { if (q && !used.has(q.id)) { used.add(q.id); items.push({ k: 'q', id: q.id, seed: seed + q.id, fug }); } };
  for (const t of dueTraps(p, now).slice(0, 2)) add(disguise(C, p, t, seed + t), t);
  const known = C.subjects.filter(s => p.since[s.id]).map(s => s.id), pool = C.questions.filter(q => (known.length ? known.includes(q.s) : q.lv === 1) && q.lv <= 1 + Math.max(1, starCount(C, p, q.s)));
  const score = q => (p.q[q.id] ? (p.q[q.id].last ? 2 + p.q[q.id].at / 1e14 : 1) : 0) + r.f() * .9;
  for (const q of pool.map(q => [score(q), q]).sort((a, b) => a[0] - b[0]).map(x => x[1])) { if (items.length >= 3) break; if (items.filter(i => i.k === 'q' && C.Q[i.id].s === q.s).length < 2) add(q); }
  return r.shuffle(items);
}
/** ことばの基礎 n 語。前に間違えた語 → まだの語 → 前に正解した古い語 */
export function wordSet(C, p, sid, seed, n = 5) {
  const r = rng(seed), rank = q => { const a = p.q[q.id]; return a ? (a.last ? 2 + a.at / 1e14 : 0) : 1; };
  return r.shuffle(C.words.filter(q => !sid || q.s === sid)).map(q => [rank(q), q]).sort((a, b) => a[0] - b[0]).slice(0, n).map(x => ({ id: x[1].id, seed: seed + x[1].id }));
}
