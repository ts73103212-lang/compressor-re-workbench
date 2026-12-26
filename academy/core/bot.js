// 案件を自動で遊ぶ。教材の点検（満点が取れるか、時間が足りるか）と試験に使う
import { start, act, view, answer, needs, result, cond } from './sim.js';

/** できることを全部やる手順を作り、満点の判定を出す */
export function bestPlay(c, world, opt = {}) {
  const big = { ...c, budget: 1e6 };
  const s = start(big, 'bot', { world, ...opt }), acts = [];
  const go = a => { act(big, s, a); acts.push(a); };
  const clear = () => { let g = 0; while (s.pend && g++ < 20) { const e = c.events.find(e => e.id === s.pend); let b = -1; e.opts.forEach((o, i) => { if (cond(s, o.when) && !o.change && (b < 0 || (o.sc ?? 1) > (e.opts[b].sc ?? 1))) b = i; }); if (b < 0) b = e.opts.findIndex(o => cond(s, o.when)); go({ a: 'event', o: b }); } };
  const step = a => { go(a); clear(); };
  let t = 0;
  for (let n = 0, again = true; again && n < 20; n++) {
    again = false; const did = () => { again = true; };
    for (const [id, t] of Object.entries(c.tools || {})) if (t.check && !s.tools[id]) { step({ a: 'tool', id }); did(); }
    if (!s.sc.look && c.marks?.length) { step({ a: 'look' }); did(); }
    for (const d of c.docs || []) if (!s.docs[d.id] && cond(s, d.when)) { step({ a: 'doc', id: d.id }); did(); }
    for (const m of c.marks || []) if (!s.marks[m.id] && cond(s, m.when)) { step({ a: 'mark', id: m.id, g: m.is }); did(); }
    for (const z of c.scenes || []) if (cond(s, z.when)) for (const i of z.items) if (!s.sc[`${z.id}/${i.id}`] && cond(s, i.when)) { step({ a: 'scene', sc: z.id, id: i.id }); did(); }
    for (const p of c.points || []) if (cond(s, p.when)) for (const [t, u] of Object.entries(p.tools)) if (!u.weak) {
      const ev = Array.isArray(p.ev) ? p.ev.find(e => cond(s, e.when)).ev : p.ev;
      if (s.m.some(m => m.pt === p.id && m.tool === t && m.ev === ev)) continue;
      go({ a: 'measure', pt: p.id, tool: t }); if (s.m.at(-1).r === null) go({ a: 'reading', v: s.m.at(-1).v }); clear(); did();
    }
    for (const k of c.talk || []) for (const q of k.ask) if (cond(s, k.when) && cond(s, q.when) && !q.bad && !s.asked[`${k.id}/${q.id}`]) { step({ a: 'ask', id: k.id, q: q.id }); did(); }
    if (s.sc.look && c.marks?.length && !s.ev.includes('no-flaw')) { step({ a: 'clean' }); did(); }
    for (const e of Object.keys(s.got)) if (!s.ev.includes(e)) { step({ a: 'pin', ev: e }); did(); }
    for (const x of c.cross || []) if (s.ev.includes(x.a) && s.ev.includes(x.b) && !s.cross.some(q => q.x === x.a && q.y === x.b)) { step({ a: 'cross', x: x.a, y: x.b }); did(); }
    if (!again && !t) { t = s.t; s.t += 1e4; act(big, s, { a: 'pin', ev: Object.keys(s.got)[0] }); clear(); again = true; }          // 時間で起きる出来事も踏む
  }
  return { s, acts, t };
}
function best(c, s) { const e = c.events.find(e => e.id === s.pend); let b = -1; e.opts.forEach((o, i) => { if (cond(s, o.when) && (b < 0 || (o.sc ?? 1) > (e.opts[b].sc ?? 1))) b = i; }); act(c, s, { a: 'event', o: b }); }
/** 判定まで進める。wrong: 判定 id → 選ぶ番号（間違える試験用） */
export function finish(c, s, wrong = {}) {
  let k = 0; while (s.ph === 'work' && k++ < 20) { act(c, s, { a: 'judge' }); while (s.pend) best(c, s); }
  for (const j of c.judge) { const a = answer(s, j), z = needs(s, j), have = z && z.map(e => e.filter(x => s.ev.includes(x))).sort((p, q) => q.length - p.length); const full = z?.find(e => e.every(x => s.ev.includes(x))); act(c, s, { a: 'set', id: j.id, v: wrong[j.id] ?? a.a, e: full || have?.[0] || [] }); }
  act(c, s, { a: 'submit' });
  let g = 0; while (s.pend && g++ < 20) best(c, s);
  return result(c, s);
}
/** 決まった手順をなぞる。途中でできない手は飛ばす */
export function replay(c, world, acts, opt) {
  const s = start(c, 'bot', { world, ...opt });
  for (const a of acts) { if (s.ph !== 'work') break; try { while (s.pend && a.a !== 'event') best(c, s); if ((a.a === 'event' && !s.pend) || a.a === 'reading') continue; act(c, s, a); if (s.m.at(-1)?.r === null) act(c, s, { a: 'reading', v: s.m.at(-1).v }); view(c, s); } catch (e) { if (!e.user) throw e; } }
  while (s.pend) best(c, s);
  return s;
}
/** 要らない手を削って、S 評価（判定の根拠と、見落としやすいリスク）に必要な最短に近い手順を求める */
export function shortPlay(c, world, acts, opt) {
  const good = l => { const s = replay(c, world, l, opt); if (s.up) return null; const r = finish(c, s); return r.items.every(i => i.ok && (i.str === null || i.str >= .99)) && r.parts.plan >= 95 && !r.caps.length && r.risk.every(q => q.got) ? r : null; };
  let l = acts.filter(a => a.a !== 'event');
  const big = { ...c, budget: 1e6 }, ok0 = x => { const s = replay(big, world, x, opt), r = finish(big, s); return r.items.every(i => i.ok && (i.str === null || i.str >= .99)) && r.parts.plan >= 95 && !r.caps.length && r.risk.every(q => q.got) ? r : null; };
  if (!ok0(l)) return null;
  for (let i = l.length - 1; i >= 0; i--) { const x = l.filter((_, k) => k !== i); if (ok0(x)) l = x; }
  const s = replay(big, world, l, opt); return { t: s.t, acts: l, fit: !!good(l) };
}
