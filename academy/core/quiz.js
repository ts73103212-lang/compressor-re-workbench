// 出題と採点。答えはサーバー側だけが持ち、画面には pub だけを渡す
import { rng } from './rng.js';

const INST = { mic: { step: .01, dp: 2, tol: .006 }, caliper: { step: .05, dp: 2, tol: .026 }, dial: { step: .01, dp: 2, tol: .006 } };

/** 問題と種から 1 問を組み立てる。戻り: { pub: 画面に渡す内容, key: 採点用 } */
export function build(q, seed) {
  const r = rng(q.id + '|' + seed);
  const b = q.make ? { ...q, ...q.make(r) } : q;
  const pub = { id: q.id, s: q.s, lv: q.lv, type: b.type || 'choice', scene: b.scene, q: b.q, fig: b.fig };
  if (pub.type === 'read') {
    const I = INST[b.inst], [lo, hi] = b.range, v = Number((Math.round(r.num(lo, hi, 4) / I.step) * I.step).toFixed(I.dp));
    return { pub: { ...pub, fig: { k: b.inst, v, big: true }, unit: b.unit || 'mm', step: I.step }, key: { v, tol: I.tol, dp: I.dp }, b };
  }
  const perm = r.shuffle(b.o.map((_, i) => i));
  if (pub.type === 'order' && perm.every((x, i) => x === i)) perm.reverse();
  return { pub: { ...pub, o: perm.map(i => b.o[i]) }, key: { perm, a: b.a }, b };
}

/** ans: choice=番号 / multi=番号の配列 / order=並べた番号の配列 / read=数値 */
export function grade(q, seed, ans) {
  const { pub, key, b } = build(q, seed), out = { why: b.why, src: b.src || '一般' };
  if (pub.type === 'read') {
    const x = Number(ans);
    return { ...out, ok: ans !== '' && ans != null && Math.abs(x - key.v) <= key.tol, right: key.v.toFixed(key.dp) };
  }
  const shown = i => key.perm.indexOf(i);
  if (pub.type === 'order') {
    const got = Array.isArray(ans) ? ans.map(i => key.perm[i]) : [];
    return { ...out, ok: got.length === key.perm.length && got.every((x, i) => x === i), right: b.o.map((_, i) => shown(i)) };
  }
  if (pub.type === 'multi') {
    const got = Array.isArray(ans) ? [...new Set(ans.map(i => key.perm[i]))] : [];
    const bad = got.find(i => !b.a.includes(i));
    return { ...out, ok: got.length === b.a.length && bad === undefined, right: b.a.map(shown), ng: b.ng?.[bad] };
  }
  const pick = key.perm[ans];
  return { ...out, ok: pick === b.a, right: [shown(b.a)], ng: pick === b.a ? undefined : b.ng?.[pick] };
}
