// 検査・監査の案件を動かすエンジン。案件の書き方は docs/教材追加ガイド.md
import { rng } from './rng.js';

// 級ごとの助け。hint=コミさんに聞く時の分（-1 は同行なし）、max=聞ける回数、tags=目盛の読み違いをその場で直す
const LV = [, { hint: 0, tags: true }, { hint: 5, tags: false }, { hint: 5, max: 3, tags: false }, { hint: -1, tags: false }];
const arr = x => (x == null ? [] : Array.isArray(x) ? x : [x]);
const NEG = /不合格|不適合|取り下げない|止める|出荷しない/;

// ---- 条件と文字 ----
export function cond(s, c) {
  if (!c) return true;
  if (Array.isArray(c)) return c.some(x => cond(s, x));
  for (const [k, v] of Object.entries(c)) {
    let r;
    switch (k) {
      case 'flag': r = arr(v).every(x => s.f[x]); break;
      case 'noflag': r = arr(v).every(x => !s.f[x]); break;
      case 'has': r = arr(v).every(x => s.ev.includes(x)); break;
      case 'hasnt': r = arr(v).every(x => !s.ev.includes(x)); break;
      case 'after': r = s.t >= v; break;
      case 'trust': r = s.trust >= v; break;
      case 'distrust': r = s.trust <= v; break;
      case 'said': r = Object.entries(v).every(([j, a]) => arr(a).includes(s.j[j]?.a)); break;
      case 'any': r = v.some(x => cond(s, x)); break;
      case 'not': r = !cond(s, v); break;
      default: r = arr(v).includes(s.w[k]);
    }
    if (!r) return false;
  }
  return true;
}
const first = (s, list) => list.find(x => cond(s, x.when));
export function tx(s, t) {
  if (t == null) return '';
  if (Array.isArray(t)) { const h = first(s, t); return h ? tx(s, h.t ?? h.v) : ''; }
  return String(t).replace(/\{\{(\w+)\}\}/g, (_, k) => s.n[k] ?? '？');
}

// ---- 証拠の出どころ ----
const IX = new WeakMap();
export function index(c) {
  if (IX.has(c)) return IX.get(c);
  const src = {}, add = (id, x) => { if (id) (src[id] ??= []).push(x); };
  for (const d of c.docs || []) d.rows.forEach((r, i) => { r.ev ??= `${d.id}.${i}`; add(r.ev, { k: 'doc', where: `書類「${d.t}」`, d, r }); });
  for (const p of c.points || []) for (const e of arr(p.ev)) add(e.ev || e, { k: 'meas', where: `測定「${p.name}」`, p, when: e.when });
  for (const m of c.marks || []) add(m.ev, { k: 'look', where: '製品の外観', m });
  if (c.marks?.length) add('no-flaw', { k: 'clean', where: '製品の外観（見終えて「きずは見つからなかった」と控える）' });
  const last = c.judge?.at(-1); if (last && !last.others) Object.defineProperty(last, 'others', { value: c.judge.slice(0, -1) });   // 総合の判定は、ほかの判定の根拠で支えられる
  for (const [id, t] of Object.entries(c.tools || {})) add(t.check?.ev, { k: 'tool', where: `測定器の点検「${t.name}」`, tool: id });
  for (const z of c.scenes || []) for (const it of z.items) add(it.ev, { k: 'scene', where: `現場「${z.name}」の${it.name}`, z, it });
  for (const t of c.talk || []) for (const a of t.ask) for (const r of a.re) add(r.ev, { k: 'talk', where: `${c.cast[t.who].name}への質問「${t.t}」`, t, a, r });
  for (const e of c.events || []) for (const o of e.opts) add(o.ev, { k: 'talk', where: `${c.cast[e.who]?.name || '現場'}とのやり取り`, e, o });
  for (const x of c.cross || []) for (const r of x.re) add(r.ev, { k: 'cross', where: '照合', x, r });
  const r = { src };
  IX.set(c, r);
  return r;
}
const base = id => id.replace(/~$/, '');
const pname = p => (!p.what || p.name.includes(p.what) ? p.name : `${p.name} ${p.what}`);
export function evText(c, s, id) {
  const b = base(id), def = c.ev?.[b], from = srcOf(c, s, b);
  if (from?.k === 'meas') { const m = [...s.m].reverse().find(x => x.ev === id) || [...s.m].reverse().find(x => base(x.ev) === b); if (m) return `${pname(from.p)}：${m.r} ${m.unit}（${m.tn}）`; }
  if (def) return tx(s, def.t ?? def) + (from?.k === 'look' && s.marks[from.m.id] ? `（見立て：${s.marks[from.m.id].g}）` : '');
  if (s.et?.[b]) return s.et[b];                                    // 実際に聞いた・照合した時の文
  if (from?.k === 'doc') return `${from.d.short || from.d.t}：${from.r.k} ${tx(s, from.r.v)}`;
  if (from?.k === 'meas') return `${pname(from.p)}の測定値`;
  if (from?.k === 'look') return tx(s, from.m.t);
  if (from?.k === 'scene') return tx(s, from.it.t);
  if (from?.k === 'clean') return `現物の外観を一通り見た。${Object.keys(s.marks).length ? '見立てた所のほかに、' : ''}気になる所は見つからなかった`;
  if (from?.k === 'tool') return tx(s, c.tools[from.tool].check.t);
  if (from?.k === 'talk') return tx(s, from.r?.t ?? from.o.re);
  if (from?.k === 'cross') return tx(s, from.r.t);
  return b;
}
// 今回の事情で、その証拠が手に入る出どころ（まだ見ていない証拠は、順調に調べた場合で考える）
function srcOf(c, s, b) {
  const l = index(c).src[b] || []; if (l.length < 2) return l[0];
  return l.find(q => cond({ ...s, f: new Proxy(s.f, { get: () => 1 }), ev: { includes: () => true }, t: 1e9, trust: 10 }, q.r?.when || q.m?.when || q.it?.when || q.o?.when || q.when)) || l[0];
}
function whereOf(c, s, id) {
  const x = srcOf(c, s, base(id));
  if (!x) return '';
  if (x.k === 'cross') return `「${evText(c, s, x.x.a)}」と「${evText(c, s, x.x.b)}」の照合`;
  return x.where;
}

// ---- 開始 ----
export function worlds(c) {
  let all = [{}];
  for (const [k, vs] of Object.entries(c.world || {})) all = all.flatMap(w => vs.map(v => ({ ...w, [k]: v })));
  return all.filter(w => !(c.ban || []).some(b => Object.entries(b).every(([k, v]) => arr(v).includes(w[k]))));
}
export function start(c, seed, opt = {}) { index(c);
  const r = rng(c.id + '|' + seed), all = worlds(c), w = { ...(opt.world || r.pick(all)), prior: opt.prior || 'none' };
  const n = {};
  for (const [k, d] of Object.entries(c.nums || {})) { const [lo, hi] = d.by ? d[w[d.by]] ?? d.else : d.r; n[k] = r.num(lo, hi, d.dp ?? 2).toFixed(d.dp ?? 2); }
  return { c: c.id, seed, w, n, t: 0, trust: 5, f: {}, ev: [], got: {}, docs: {}, tools: {}, m: [], marks: {}, sc: {}, asked: {}, fired: {}, pend: null, cross: [], hints: 0, j: {}, ph: 'work', log: [], official: !!opt.official };
}

// ---- 行動 ----
const T = m => String(m);
function log(s, k, x) { s.log.push({ t: s.t, k, x }); }
function see(s, id) { if (id) s.got[id] = 1; }
function heard(s, id, t) { if (id) (s.et ??= {})[id] = t; }
function apply(s, e) {
  if (e.set) for (const f of arr(e.set)) s.f[f] = 1;
  if (e.trust) s.trust = Math.max(0, Math.min(10, s.trust + e.trust));
  if (e.time) s.t += e.time;
  see(s, e.ev);
}
function trigger(c, s) {
  if (s.pend) return;
  const e = (c.events || []).find(e => (e.phase || 'work') === (s.ph === 'close' ? 'close' : 'work') && !(e.id in s.fired) && e.when && cond(s, e.on) && cond(s, e.when));
  if (e) s.pend = e.id;
}
const fail = m => { throw Object.assign(new Error(m), { user: true }); };

/** 1 つの行動を進める。s を書き換え、画面に出す結果を返す */
export function act(c, s, a) {
  index(c);
  if (s.ph === 'done') fail('この案件は終了しています');
  if (s.pend && a.a !== 'event' && !['pin', 'unpin'].includes(a.a)) fail('先に目の前の相手に答えてください');
  if (s.m.at(-1)?.r === null && !['reading', 'pin', 'unpin'].includes(a.a)) fail('先に、目盛を読んでください');
  const work = () => { if (s.ph !== 'work') fail('調査は終わっています'); };
  let out = {};
  switch (a.a) {
    case 'doc': {
      work(); const d = (c.docs || []).find(d => d.id === a.id && cond(s, d.when)) || fail('その書類はありません');
      if (!s.docs[d.id]) { s.docs[d.id] = 1; s.t += d.cost ?? 3; log(s, 'doc', `書類を読んだ：${d.t}`); }
      for (const r of d.rows) if (cond(s, r.when)) see(s, r.ev);
      out = { doc: d.id }; break;
    }
    case 'pin': { const b = base(a.ev); if (!s.got[b] && !s.got[a.ev]) fail('まだ確かめていない事実です'); if (!s.ev.includes(a.ev)) s.ev.push(a.ev); break; }
    case 'unpin': s.ev = s.ev.filter(x => x !== a.ev); for (const j of Object.values(s.j)) j.e = (j.e || []).filter(x => x !== a.ev); break;
    case 'tool': {
      work(); const t = c.tools?.[a.id] || fail('その測定器はありません');
      if (!t.check) { out = { t: '点検する所はありません。' }; break; }
      if (!s.tools[a.id]) { s.tools[a.id] = 1; s.t += t.check.cost ?? 3; log(s, 'tool', `測定器を点検した：${t.name}`); if (t.check.set) s.f[t.check.set] = 1; }
      see(s, t.check.ev);
      out = { t: tx(s, t.check.t), ev: t.check.ev, label: t.label && { ...t.label, state: tx(s, t.label.state) || undefined, due: tx(s, t.label.due) } }; break;
    }
    case 'measure': {
      work(); const p = (c.points || []).find(p => p.id === a.pt && cond(s, p.when)) || fail('その場所は測れません'), t = c.tools[a.tool] || fail('その測定器はありません'), u = p.tools[a.tool];
      if (!u) { s.t += 2; log(s, 'miss', `${t.name}を${p.name}に当てたが、測れなかった`); out = { na: `${t.name}では「${p.name}」の${p.what || '寸法'}は測れません。` }; break; }
      const key = Array.isArray(u.v) ? first(s, u.v).v : u.v, bias = !s.tools[a.tool] && t.bias && first(s, arr(t.bias));
      const v = Number(s.n[key]) + (bias ? bias.v : 0), step = t.step || 10 ** -(t.dp ?? 2), dp = t.dp ?? 2;
      const shown = (Math.round(v / step) * step).toFixed(dp);
      s.t += t.cost ?? 5;
      const ev = (Array.isArray(p.ev) ? first(s, p.ev).ev : p.ev) + (u.weak || bias ? '~' : '');
      const m = { pt: p.id, tool: a.tool, tn: t.name, unit: t.unit || 'mm', v: shown, r: shown, ev, weak: u.weak || (bias ? '測定器の点検をせずに測った' : undefined), bias: !!bias };
      if (t.read && t.read !== 'digital') { s.m.push({ ...m, r: null }); out = { read: { k: t.read, v: Number(shown), unit: m.unit, dp, name: t.name, pt: p.name, fig: t.fig } }; }
      else { s.m.push(m); see(s, ev); out = { value: `${shown} ${m.unit}`, pt: p.name, tool: t.name, ev }; }
      log(s, 'meas', `${p.name}を${t.name}で測った`); break;
    }
    case 'reading': {
      const m = s.m.at(-1); if (!m || m.r !== null) fail('読む目盛がありません');
      const x = Number(String(a.v).normalize('NFKC')); if (!Number.isFinite(x) || a.v === '') fail('数字を入れてください');
      const t = c.tools[m.tool]; m.r = x.toFixed(t.dp ?? 2); m.mis = Math.abs(x - Number(m.v)) > (t.step || 10 ** -(t.dp ?? 2)) * .6;
      if (m.mis && !m.ev.endsWith('~')) m.ev += '~';
      see(s, m.ev); out = { value: `${m.r} ${m.unit}`, ev: m.ev, mis: LVof(c).tags && m.mis ? `もう一度読むと ${m.v} ${m.unit} でした。` : undefined };
      if (out.mis) { m.r = m.v; m.ev = m.weak ? m.ev : base(m.ev); see(s, m.ev); out.ev = m.ev; out.value = `${m.v} ${m.unit}`; } break;
    }
    case 'look': work(); if (!s.sc.look) { s.sc.look = 1; s.t += c.lookCost ?? 5; log(s, 'look', '製品の外観を見た'); } break;
    case 'clean': work(); if (!s.sc.look) fail('先に外観を見てください'); see(s, 'no-flaw'); if (!s.ev.includes('no-flaw')) s.ev.push('no-flaw'); log(s, 'look', '外観に、気になる所は見つからなかったと控えた'); break;
    case 'mark': {
      work(); const m = (c.marks || []).find(m => m.id === a.id && cond(s, m.when)) || fail('印はありません');
      if (s.marks[m.id]) fail('もう確かめた所です');
      if (!m.opts.includes(a.g)) fail('見立てを選んでください');
      s.marks[m.id] = { g: a.g, ok: a.g === m.is }; s.t += 2; if (m.set) s.f[m.set] = 1;
      const ev = m.ev && m.ev + (a.g === m.is ? '' : '~'); see(s, ev); log(s, 'look', `外観の印を「${a.g}」と見立てた`);
      out = { t: tx(s, m.t), ev, g: a.g }; break;
    }
    case 'scene': {
      work(); const z = (c.scenes || []).find(z => z.id === a.sc && cond(s, z.when)), it = z?.items.find(i => i.id === a.id && cond(s, i.when)) || fail('そこには何もありません');
      const k = `${z.id}/${it.id}`; if (!s.sc[k]) { s.sc[k] = 1; s.t += it.cost ?? 2; log(s, 'scene', `${z.name}：${it.name}を見た`); if (it.set) s.f[it.set] = 1; }
      see(s, it.ev); out = { t: tx(s, it.t), ev: it.ev, name: it.name };
      if (it.fire && !(it.fire in s.fired)) s.pend = it.fire; break;
    }
    case 'ask': {
      work(); const t = (c.talk || []).find(t => t.id === a.id && cond(s, t.when)), q = t?.ask.find(q => q.id === a.q && cond(s, q.when)) || fail('その話題は今は聞けません');
      const k = `${t.id}/${q.id}`, r = first(s, q.re); s.t += q.cost ?? 4; s.asked[k] = 1;
      log(s, 'ask', `${c.cast[t.who].name}に聞いた：${tx(s, q.t)}`);
      out = { who: t.who, q: tx(s, q.t), t: tx(s, r.t), cue: tx(s, r.cue) || undefined, ev: r.ev }; apply(s, r); (s.said ??= {})[k] = { t: out.t, cue: out.cue, ev: r.ev }; heard(s, r.ev, out.t);
      if (r.fire && !(r.fire in s.fired)) s.pend = r.fire; break;
    }
    case 'cross': {
      work(); if (a.x === a.y || !s.ev.includes(a.x) || !s.ev.includes(a.y)) fail('控えた事実を 2 つ選んでください');
      const x = (c.cross || []).find(x => (x.a === a.x && x.b === a.y) || (x.a === a.y && x.b === a.x)), r = x && first(s, x.re); s.t += 2;
      log(s, 'cross', `照合した：${evText(c, s, a.x)} × ${evText(c, s, a.y)}`);
      const done = { x: a.x, y: a.y, r: r?.r || '-' }; if (!s.cross.some(q => q.x === a.x && q.y === a.y)) s.cross.push(done);
      if (r) { see(s, r.ev); heard(s, r.ev, tx(s, r.t)); if (r.ev && !s.ev.includes(r.ev)) s.ev.push(r.ev); if (r.set) s.f[r.set] = 1; }
      out = r ? { r: r.r, t: tx(s, r.t), ev: r.ev } : { r: '-', t: 'この 2 つからは、一致とも食い違いとも言えません。' }; break;
    }
    case 'hint': {
      work(); const L = LVof(c); if (L.hint < 0) fail('最上級の現場に、コミさんはいません'); if (L.max && s.hints >= L.max) fail(`コミさんに聞けるのは ${L.max} 回までです`);
      s.hints++; s.t += L.hint; const h = first(s, c.hints || []); out = { t: h ? tx(s, h.t) : '必要な事実はそろっています。判定に進みましょう。' }; break;
    }
    case 'event': {
      const e = c.events.find(e => e.id === s.pend) || fail('答える相手がいません'), o = e.opts[a.o]; if (!o || !cond(s, o.when)) fail('選択肢を選んでください');
      s.fired[e.id] = a.o; s.pend = null; log(s, 'event', `${tx(s, o.t)}`); apply(s, o);
      if (o.change) for (const [j, v] of Object.entries(o.change)) if (s.j[j] && s.j[j].a !== v) { s.j[j].was ??= s.j[j].a; s.j[j].a = v; }
      out = { re: tx(s, o.re), who: e.who, ev: o.ev, event: 1 }; heard(s, o.ev, out.re); if (o.ev && !s.ev.includes(o.ev)) { s.ev.push(o.ev); (s.au ??= {})[o.ev] = 1; }
      if (s.ph === 'close') { trigger(c, s); if (!s.pend) { s.ph = 'done'; } } break;
    }
    case 'judge': {                                                // 早く切り上げても、時間で起きる出来事は必ず通る（成績の条件をそろえる）
      if (s.ph !== 'work') fail('判定は始まっています');
      const late = (c.events || []).find(e => (e.phase || 'work') === 'work' && !(e.id in s.fired) && e.when && JSON.stringify(e.when).includes('"after"') && cond(s, e.on) && cond({ ...s, t: 1e9 }, e.when));
      if (late) { s.pend = late.id; out = { wait: 1 }; } else s.ph = 'judge'; break;
    }
    case 'back': if (s.ph !== 'judge' || s.up) fail('現場には戻れません'); s.ph = 'work'; break;
    case 'set': {
      if (s.ph !== 'judge') fail('まだ判定に進んでいません'); const j = c.judge.find(j => j.id === a.id) || fail('その項目はありません');
      const e = arr(a.e).filter(x => s.ev.includes(x)).slice(0, 3); if (a.v != null && !j.o[a.v]) fail('判定を選んでください'); s.j[j.id] = { a: a.v ?? null, e }; break;
    }
    case 'submit': {
      if (s.ph !== 'judge') fail('まだ判定に進んでいません'); const rest = c.judge.filter(j => s.j[j.id]?.a == null); if (rest.length) fail(`まだ判定していない項目があります：${rest[0].t}`);
      log(s, 'judge', '判定を提出した'); s.ph = 'close'; trigger(c, s); if (!s.pend) s.ph = 'done'; break;
    }
    default: fail('できない操作です');
  }
  if (s.ph === 'work' && s.m.at(-1)?.r !== null) { trigger(c, s); if (s.t >= c.budget && !s.pend) { s.ph = 'judge'; s.up = 1; out.timeup = true; log(s, 'time', '持ち時間を使い切った'); } }
  return out;
}
const LVof = c => LV[c.lv] || LV[4];

// ---- 画面に渡す内容（正解・未発見のことは入れない） ----
export function view(c, s) {
  index(c);
  const L = LVof(c), pinned = id => s.ev.includes(id), row = r => ({ ev: r.ev, k: r.k, v: tx(s, r.v), pin: pinned(r.ev) });
  const seenAt = z => it => { const k = `${z.id}/${it.id}`; return { id: it.id, p: it.p, x: it.x, y: it.y, s: it.s || 1, name: it.name, look: it.look, done: s.sc[k] ? { t: tx(s, it.t), ev: it.ev } : undefined }; };
  const e = s.pend && c.events.find(e => e.id === s.pend);
  return {
    id: c.id, kind: c.kind, lv: c.lv, title: c.title, sub: c.sub, product: c.product, vendor: c.vendor, place: c.place, model: c.model, budget: c.budget, est: c.est, official: s.official,
    brief: c.brief.map(t => tx(s, t)).filter(Boolean), t: Math.min(s.t, c.budget), over: s.t > c.budget, ph: s.ph, up: !!s.up, trust: s.trust,
    cast: Object.fromEntries(Object.entries(c.cast).map(([k, p]) => [k, { name: p.name, role: p.role, look: p.look, note: L.tags ? p.note : undefined }])),
    reqs: Object.fromEntries(Object.entries(c.reqs || {}).map(([k, r]) => [k, { t: tx(s, r.t), src: r.src || '仮' }])),
    docs: (c.docs || []).filter(d => cond(s, d.when)).map(d => ({ id: d.id, t: d.t, cost: d.cost ?? 3, open: !!s.docs[d.id], ...(s.docs[d.id] ? { look: d.look, fig: d.fig && fillFig(s, d.fig), head: tx(s, d.head), foot: tx(s, d.foot), src: d.src || '仮', rows: d.rows.filter(r => cond(s, r.when)).map(row) } : {}) })),
    tools: Object.entries(c.tools || {}).map(([id, t]) => ({ id, name: t.name, read: t.read, cost: t.cost ?? 5, note: t.note, check: !!t.check, checked: s.tools[id] ? tx(s, t.check?.t) : undefined, ev: s.tools[id] ? t.check?.ev : undefined })),
    points: (c.points || []).filter(p => cond(s, p.when)).map(p => ({ id: p.id, name: p.name, what: p.what, at: p.at, spec: p.spec && tx(s, p.spec) })),
    meas: s.m.filter(m => m.r !== null).map(m => ({ pt: m.pt, r: m.r, unit: m.unit, tn: m.tn, ev: m.ev, pin: pinned(m.ev) })), reading: s.m.at(-1)?.r === null ? { k: c.tools[s.m.at(-1).tool].read, v: Number(s.m.at(-1).v), unit: s.m.at(-1).unit, name: s.m.at(-1).tn, pt: c.points.find(p => p.id === s.m.at(-1).pt).name, fig: c.tools[s.m.at(-1).tool].fig } : undefined,
    hasMarks: !!c.marks?.length, looked: !!s.sc.look, clean: s.ev.includes('no-flaw'), lookCost: c.lookCost ?? 5, marks: s.sc.look ? (c.marks || []).filter(m => cond(s, m.when)).map(m => ({ id: m.id, kind: m.kind, ray: m.ray, size: m.size, rot: m.rot, rake: m.rake, txt: m.txt, opts: m.opts, done: s.marks[m.id] && { g: s.marks[m.id].g, t: tx(s, m.t), ev: m.ev && m.ev + (s.marks[m.id].ok ? '' : '~') } })) : [],
    scenes: (c.scenes || []).filter(z => cond(s, z.when)).map(z => ({ id: z.id, name: z.name, bg: z.bg, items: z.items.filter(i => cond(s, i.when)).map(seenAt(z)) })),
    talk: (c.talk || []).filter(t => cond(s, t.when)).map(t => ({ id: t.id, who: t.who, t: tx(s, t.t), ask: t.ask.filter(q => cond(s, q.when)).map(q => ({ id: q.id, t: tx(s, q.t), how: L.tags ? q.how : undefined, cost: q.cost ?? 4, re: s.said?.[`${t.id}/${q.id}`] })) })).filter(t => t.ask.length),
    ev: s.ev.map(id => ({ id, t: evText(c, s, id), k: index(c).src[base(id)]?.[0]?.k || 'talk' })), cross: s.cross,
    canCross: L.tags ? (c.cross || []).filter(x => pinned(x.a) && pinned(x.b) && !s.cross.some(q => (q.x === x.a && q.y === x.b) || (q.x === x.b && q.y === x.a))).length : undefined,
    judge: c.judge.map(j => ({ id: j.id, t: j.t, q: j.q, o: j.o, req: j.req, w: j.w || 1, a: s.j[j.id]?.a ?? null, e: s.j[j.id]?.e || [] })),
    hint: L.hint, hintLeft: L.max ? Math.max(0, L.max - s.hints) : undefined, event: e ? { id: e.id, who: e.who, danger: L.tags && !!e.danger, t: tx(s, e.t), close: e.phase === 'close', opts: e.opts.map((o, i) => ({ i, t: tx(s, o.t), when: o.when })).filter(o => cond(s, o.when)).map(({ i, t }) => ({ i, t })) } : null
  };
}
const fillFig = (s, f) => Object.fromEntries(Object.entries(f).map(([k, v]) => [k, typeof v === 'string' ? tx(s, v) : v]));

// ---- 採点と講評 ----
export const GRADES = [[900, 'S'], [800, 'A'], [650, 'B'], [450, 'C'], [0, 'D']], gradeOf = n => GRADES.find(g => n >= g[0])[1];
export function answer(s, j) { return first(s, j.ans); }
export function needs(s, j) { const z = (j.need && first(s, j.need))?.sets?.filter(x => Array.isArray(x) || cond(s, x.when)).map(x => (Array.isArray(x) ? x : x.e)); if (!z?.length && j.others) { const o = j.others.flatMap(x => needs(s, x) || []); return o.length ? o : null; } return z?.length ? z : null; }
export function result(c, s) {
  index(c);
  const items = [], traps = [], add = (trap, label, said, sj) => trap && traps.push({ trap, label, said, s: sj });
  let gotJ = 0, maxJ = 0, gotE = 0, maxE = 0, fat = 0; const caps = [];
  for (const j of c.judge) {
    const w = j.w || 1, A = answer(s, j), me = s.j[j.id] || { a: null, e: [] }, ok = me.a === A.a, half = !ok && arr(A.half).includes(me.a), sets = needs(s, j);
    maxJ += w;
    const neg = i => (j.neg ? j.neg.includes(i) : NEG.test(j.o[i] || ''));
    let str = null, best = null;
    if (sets) {
      const rate = sets.map(z => z.filter(e => me.e.includes(e)).length / z.length); const bi = rate.indexOf(Math.max(...rate)); best = sets[bi];
      if (rate[bi] === 0) { const pinned = sets.map(z => z.filter(e => s.ev.includes(e)).length / z.length); best = sets[pinned.indexOf(Math.max(...pinned))]; }
      const extra = me.e.filter(e => !sets.flat().includes(e) && !arr(j.also).includes(e)).length;
      str = ok || half ? Math.max(0, rate[bi] - extra * .1) : 0; maxE += w; gotE += str * w;
    }
    gotJ += (ok ? w : half ? w / 2 : 0) * (sets && !str ? .5 : 1);                       // 根拠のない正解は、偶然と見て半分だけ
    const fatal = arr(A.fatal).includes(me.a); if (fatal) fat++, caps.push(`「${j.t}」の見誤りは、現実なら大きな流出につながります`);
    const over = !ok && !half && neg(me.a) && !neg(A.a);
    const gap = (best || []).filter(e => !me.e.includes(e)).map(e => ({ t: evText(c, s, e), where: whereOf(c, s, e), st: s.ev.includes(e) ? 'unused' : s.got[e] ? 'seen' : s.got[e + '~'] || s.ev.includes(e + '~') ? 'weak' : 'none' }));
    const it = { id: j.id, t: j.t, req: j.req && c.reqs[j.req] && { t: tx(s, c.reqs[j.req].t), src: c.reqs[j.req].src || '仮' }, me: j.o[me.a] ?? '未回答', was: me.was != null ? j.o[me.was] : undefined, right: j.o[A.a], ok, half, fatal, over, str, key: (best || []).map(e => evText(c, s, e)), used: me.e.map(e => ({ t: evText(c, s, e), ok: !sets || sets.flat().includes(e) || arr(j.also).includes(e), weak: e.endsWith('~') ? s.m.find(m => m.ev === e)?.weak || (s.m.some(m => m.ev === e && m.mis) ? '読み違えた値' : '見立てが違う') : undefined })), gap, why: tx(s, j.why) };
    it.kind = ok ? (str === null || str >= .99 ? 'good' : 'weak') : half ? 'half' : over ? 'over' : 'miss';
    it.komi = tx(s, it.kind === 'good' ? j.komi?.ok : j.komi?.ng) || undefined;
    items.push(it);
    if (it.kind === 'miss' || it.kind === 'over' || (it.kind === 'weak' && str < .5)) add(over ? j.trapOver || 'guess' : j.trap, `${j.t}`, it.me, j.s);
  }
  // 対応（やり取り・危険への対処）
  const evs = []; let sc = 0, n = 0;
  for (const e of c.events || []) {
    if (e.id in s.fired) {
      const o = e.opts[s.fired[e.id]], w = e.danger ? 2 : 1, m = o.sc ?? 1; sc += m / 2 * w; n += w; const bi = e.opts.reduce((b, x, i) => (cond(s, x.when) && (b < 0 || (x.sc ?? 1) > (e.opts[b].sc ?? 1)) ? i : b), -1);
      evs.push({ who: c.cast[e.who]?.name, t: tx(s, e.t), me: tx(s, o.t), sc: m, note: tx(s, o.note), best: m < 2 && bi >= 0 && bi !== s.fired[e.id] ? tx(s, e.opts[bi].t) : undefined, bestNote: m < 2 && bi >= 0 && bi !== s.fired[e.id] ? tx(s, e.opts[bi].note) : undefined, tactic: e.tactic, danger: !!e.danger });
      if (m === 0) add(e.trap || (e.danger ? 'danger' : 'press'), tx(s, e.t).slice(0, 40), tx(s, o.t), 'audit'); if (e.danger && m === 0) caps.push('重大な危険・法令違反に、その場で対応しませんでした');
    } else if (e.danger && e.on && cond(s, e.on)) { n += 2; evs.push({ who: '現場', t: tx(s, e.missed || e.t), me: '気づかずに通り過ぎた', sc: 0, danger: true, tactic: undefined, missed: true, note: tx(s, e.missedNote) || '人の危険は、評価の終わりを待たずに止めます。' }); caps.push('現場の重大な危険を見逃しました'); add('danger', '現場の危険', '気づかなかった', 'audit'); }
  }
  const bad = []; for (const k of Object.keys(s.asked)) { const [t, q] = k.split('/'), Q = c.talk.find(x => x.id === t).ask.find(x => x.id === q); if (Q.bad) { bad.push({ t: tx(s, Q.t), why: tx(s, Q.bad) }); add(Q.how === 'lead' || Q.how === 'closed' ? 'lead' : 'guess', '聞き方', tx(s, Q.t), 'audit'); } }
  const conduct = Math.max(0, (n ? sc / n : 1) - Math.min(.4, bad.length * .1));
  // 段取り
  const plan = []; let P = 100; const cut = (v, t) => { P -= v; plan.push({ v, t }); };
  const okPts = new Set(s.m.filter(m => !m.ev.endsWith('~')).map(m => m.pt));
  for (const m of s.m) { if (m.mis) { cut(10, `${c.points.find(p => p.id === m.pt).name}の目盛を読み違えた（${m.r} → 正しくは ${m.v}）`); add('symbol', '目盛の読み', m.r, 'meas'); } else if (m.ev.endsWith('~') && !okPts.has(m.pt)) { cut(15, `${c.points.find(p => p.id === m.pt).name}：${m.weak}`); add(m.bias ? 'calib' : 'gauge', '測定器の選び方', m.tn, 'meas'); } }
  for (const [id, m] of Object.entries(s.marks)) if (!m.ok) { const k = c.marks.find(x => x.id === id); cut(10, `外観の印を「${m.g}」と見立てたが、「${k.is}」だった`); add('flaw', '外観の見立て', m.g, 'ndt'); }
  if (s.up) cut(20, '持ち時間を使い切った'); const idle = s.cross.filter(x => x.r === '-').length; if (idle > 2) cut(Math.min(20, (idle - 2) * 5), `関係のない照合が ${idle} 回あった`); if (s.hints && LVof(c).hint > 0) cut(Math.min(15, s.hints * 5), `コミさんに ${s.hints} 回聞いた`);
  P = Math.max(0, P);
  const parts = { judge: Math.round(400 * gotJ / maxJ), proof: Math.round(300 * (maxE ? gotE / maxE : 1)), conduct: Math.round(200 * conduct), plan: P };
  let total = parts.judge + parts.proof + parts.conduct + parts.plan;
  // 評価の上限。何も控えずに出した判定は、当たっていても D。根拠が薄いほど上限が下がり、見落としやすいリスクを捉えていないと S にならない
  const risk = (c.risk || []).filter(x => cond(s, x.when)).map(x => ({ t: tx(s, x.t), tip: tx(s, x.tip), got: arr(x.ev).some(e => s.ev.includes(e)) })), rate = maxE ? gotE / maxE : 1, lim = [];
  const none = s.ev.every(e => s.au?.[e]);                                                  // 相手とのやりとりで勝手に入った事実だけなら、自分では何も控えていない
  if (none) lim.push([400, '事実を一つも自分で控えずに判定しました']); if (caps.length) lim.push([440, caps[0]]);
  if (s.ev.length && rate === 0) lim.push([440, '示した根拠が、どの判定も支えていませんでした']); else if (rate < .4) lim.push([640, '判定を支える根拠が、半分もありませんでした']); else if (rate < .7) lim.push([790, '判定を支える根拠が足りませんでした']);
  if (risk.some(x => !x.got)) lim.push([899, '見落としやすいリスクまでは、捉えていませんでした']);
  lim.sort((a, b) => a[0] - b[0]); const cap = lim.find(x => total > x[0]); if (cap) total = cap[0]; const why = none ? 'bare' : fat ? 'fatal' : caps.length ? 'danger' : undefined;
  // 手がかりが見える所にあったのに見つけなかった外観の印
  const unseen = (c.marks || []).filter(m => cond(s, m.when) && !s.marks[m.id] && !m.decoy).map(m => ({ t: tx(s, m.t), id: m.id, is: m.is, rake: !!m.rake, ray: m.ray, kind: m.kind, txt: m.txt, size: m.size }));
  const seenTrap = new Set(), uniq = traps.filter(t => !seenTrap.has(t.trap) && seenTrap.add(t.trap));
  return { total, grade: gradeOf(total), cap: cap && { max: cap[0], t: cap[1] }, why, risk, lv: c.lv, parts, caps: [...new Set(caps)], items, events: evs, bad, plan, unseen, traps: uniq, truth: tx(s, c.truth), mirror: tx(s, c.mirror), time: Math.min(s.t, c.budget), budget: c.budget, log: s.log, ok: items.every(i => i.ok), kind: c.kind, title: c.title, official: s.official, tactics: evs.filter(e => e.tactic).map(e => e.tactic) };
}
