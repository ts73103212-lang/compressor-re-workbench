// 教材の索引
/** 辞書の分類。10 科目のほかに、製品・機械のことばを持つ */
export const PROD = { id: 'prod', name: '製品・機械', short: '製品' };
export function makeContent({ subjects, traps, lessons, questions, cases, terms = [] }) {
  const by = a => Object.fromEntries(a.map(x => [x.id, x]));
  lessons = [...lessons].sort((a, b) => subjects.findIndex(s => s.id === a.s) - subjects.findIndex(s => s.id === b.s) || a.n - b.n);
  cases = [...cases].sort((a, b) => a.lv - b.lv || a.id.localeCompare(b.id));
  return { subjects, traps, lessons, questions, cases, terms, W: by(terms), S: by(subjects), T: by(traps), L: by(lessons), Q: by(questions), C: by(cases) };
}
