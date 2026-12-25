// 教材の索引
export function makeContent({ subjects, traps, lessons, questions, cases }) {
  const by = a => Object.fromEntries(a.map(x => [x.id, x]));
  lessons = [...lessons].sort((a, b) => subjects.findIndex(s => s.id === a.s) - subjects.findIndex(s => s.id === b.s) || a.n - b.n);
  cases = [...cases].sort((a, b) => a.lv - b.lv || a.id.localeCompare(b.id));
  return { subjects, traps, lessons, questions, cases, S: by(subjects), T: by(traps), L: by(lessons), Q: by(questions), C: by(cases) };
}
