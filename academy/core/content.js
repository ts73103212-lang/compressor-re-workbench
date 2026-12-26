// 教材の索引
/** 辞書の分類。10 科目のほかに、製品・機械と、安全・現場のことばを持つ */
export const PROD = { id: 'prod', name: '製品・機械', short: '製品' }, SAFE = { id: 'safe', name: '安全・現場', short: '安全' };
/** 用語から、入門の 4 択「◯◯とは？」を作る。o[0] が正解（出題の時に並べ替える） */
const word = w => ({ id: 'w:' + w.id, w: w.id, s: w.s, lv: 0, type: 'choice', q: w.q || `「${w.t}」とは？`, o: [w.d, ...w.x], a: 0, why: w.m, src: w.src, fig: w.fig });
export function makeContent({ subjects, traps, lessons, questions, cases, terms = [] }) {
  const by = a => Object.fromEntries(a.map(x => [x.id, x])), words = terms.filter(w => w.x).map(word), cats = [...subjects, PROD, SAFE];
  lessons = [...lessons].sort((a, b) => subjects.findIndex(s => s.id === a.s) - subjects.findIndex(s => s.id === b.s) || a.n - b.n);
  cases = [...cases].sort((a, b) => a.lv - b.lv || a.id.localeCompare(b.id));
  return { subjects, traps, lessons, questions, cases, terms, words, cats, W: by(terms), S: { ...by(subjects), prod: PROD, safe: SAFE }, T: by(traps), L: by(lessons), Q: { ...by(questions), ...by(words) }, C: by(cases) };
}
