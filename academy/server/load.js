// content/ の中のファイルを全部読む。置くだけで教材が増える
import { readdirSync } from 'node:fs';
import { makeContent } from '../core/content.js';
const root = new URL('../content/', import.meta.url);
const all = async d => (await Promise.all(readdirSync(new URL(d + '/', root)).filter(f => f.endsWith('.js')).sort().map(f => import(new URL(`${d}/${f}`, root))))).map(m => m.default);
export async function loadContent() {
  const one = async f => (await import(new URL(f, root))).default;
  return makeContent({ subjects: await one('subjects.js'), traps: await one('traps.js'), lessons: (await all('lessons')).flat(), questions: (await all('questions')).flat(), cases: await all('cases'), terms: (await all('terms')).flat() });
}
