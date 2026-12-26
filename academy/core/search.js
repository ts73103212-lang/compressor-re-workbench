// 辞書のあいまい検索。ひらがな・カタカナ・全角半角・長音・打ち間違いのちがいを吸収する。外部の部品は使わない
const VAR = { 熔: '溶', 鎔: '溶', 撿: '検', 劔: '剣', 螺: 'ね', 捻: 'ね', 釦: 'ぼ', 罅: '割', 錆: 'さび', 銹: 'さび', 疵: 'きず', 傷: 'きず', 瑕: 'きず', 歪: 'ひず', 撓: 'たわ', 図: '図', 圖: '図' };
const SMALL = { ぁ: 'あ', ぃ: 'い', ぅ: 'う', ぇ: 'え', ぉ: 'お', っ: 'つ', ゃ: 'や', ゅ: 'ゆ', ょ: 'よ', ゎ: 'わ', ぢ: 'じ', づ: 'ず', を: 'お', ゔ: 'ぶ' };
/** くらべるための形にそろえる */
export const key = s => [...String(s ?? '').normalize('NFKC').toLowerCase()].map(c => { if (c >= 'ァ' && c <= 'ヶ') c = String.fromCharCode(c.charCodeAt(0) - 96); return VAR[c] ?? SMALL[c] ?? c; }).join('').replace(/[\s・ー\-‐–—~〜()（）「」『』【】[\]、。，．,.!！?？:：;；/／'"`*＊→=＝|｜_]/g, '');
const grams = k => { const c = [...k]; return c.length < 2 ? c : c.slice(0, -1).map((x, i) => x + c[i + 1]); };
function near(a, b) {                                            // 編集距離（隣どうしの入れ替えも 1 回と数える）から似ている度合い 0〜1
  const A = [...a], B = [...b], n = A.length, m = B.length; if (!n || !m) return 0; if (Math.abs(n - m) > Math.max(n, m) * .5) return 0;
  let p2 = null, p = Array.from({ length: m + 1 }, (_, j) => j);
  for (let i = 1; i <= n; i++) { const c = [i]; for (let j = 1; j <= m; j++) { c[j] = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (A[i - 1] !== B[j - 1])); if (i > 1 && j > 1 && A[i - 1] === B[j - 2] && A[i - 2] === B[j - 1]) c[j] = Math.min(c[j], p2[j - 2] + 1); } p2 = p; p = c; }
  return 1 - p[m] / Math.max(n, m);
}
/** 見出しとの近さ 0〜100 */
function nameScore(q, n) {
  if (!n) return 0; if (q === n) return 100; const ql = [...q].length, nl = [...n].length;
  if (n.startsWith(q)) return 82 + 12 * ql / nl; if (nl > 2 && q.startsWith(n)) return 66 + 12 * nl / ql; if (n.includes(q)) return ql > 2 || /[一-龠]/.test(q) ? (ql > 1 ? 64 : 40) + 14 * ql / nl : 38 + 14 * ql / nl; if (nl > (/[一-龠]/.test(n) ? 1 : 2) && q.includes(n)) return 58 + 10 * nl / ql;
  if (ql < 3) return 0; const s = near(q, n); return s >= .62 ? 20 + 52 * s : 0;
}
const plain = x => (x == null ? '' : typeof x === 'string' ? x : Array.isArray(x) ? x.map(plain).join(' ') : '');

export function makeIndex(C) {
  const docs = [], df = new Map(), add = (k, id, names, text) => { const t = key(text), g = new Set(grams(t)); for (const x of g) df.set(x, (df.get(x) || 0) + 1); docs.push({ k, id, names: [...new Set(names.map(key))].filter(Boolean), t }); };
  for (const w of C.terms) add('term', w.id, [w.t, w.y, ...(w.al || [])], [w.t, w.y, ...(w.al || []), w.d, w.m].join(' '));
  for (const l of C.lessons) add('lesson', l.id, [l.title], [l.title, l.hook.scene, l.hook.q, l.hook.reveal, ...l.cards.flatMap(c => [c.h, c.t]), l.say.q, ...l.say.pts.map(p => p.t), l.say.model, l.take].join(' '));
  for (const q of C.questions) add('q', q.id, [], [q.scene, q.q, plain(q.o), q.why].join(' '));
  for (const t of C.traps) add('trap', t.id, [t.name, t.real], [t.name, t.real, t.tip].join(' '));
  const N = docs.length, idf = g => Math.log(1 + N / (1 + (df.get(g) || 0)));
  const textScore = (q, d) => { if ([...q].length > 1 && d.t.includes(q)) return 52; const G = grams(q); if (G.length < 2) return 0; let a = 0, b = 0; for (const g of G) { const w = idf(g); b += w; if (d.t.includes(g)) a += w; } const f = a / b; return f > .55 ? f * 46 : 0; };
  /** q=入力。keep(doc) が false の物は出さない。戻りは点の高い順 */
  return function find(q, keep = () => true) {
    const whole = key(q), parts = String(q).normalize('NFKC').split(/[\s、,]+/).map(key).filter(Boolean); if (!whole) return [];
    const one = (k, d) => { let s = 0; for (const n of d.names) s = Math.max(s, nameScore(k, n)); return Math.max(s, s >= 60 ? 0 : textScore(k, d)); }, out = [];
    for (const d of docs) { if (!keep(d)) continue; let s = one(whole, d); if (parts.length > 1) { const l = parts.map(p => one(p, d)); s = Math.max(s, (l.reduce((a, b) => a + b, 0) / l.length) * (l.every(Boolean) ? 1 : .45)); } if (s >= 24) out.push({ k: d.k, id: d.id, s }); }
    return out.sort((a, b) => b.s - a.s);
  };
}
