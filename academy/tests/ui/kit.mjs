// 画面の試験の共通部分。Playwright が要る（アプリ本体には不要）。使い方は docs/検証報告.md
import { createRequire } from 'node:module'; import { existsSync } from 'node:fs'; import { mkdtempSync, rmSync } from 'node:fs'; import { tmpdir } from 'node:os'; import { join } from 'node:path';
const req = createRequire(existsSync('/opt/node22/lib/node_modules/playwright') ? '/opt/node22/lib/node_modules/' : import.meta.url); export const { chromium, devices, webkit } = req('playwright');
import { loadContent } from '../../server/load.js'; import { createApp, crypto } from '../../server/app.js'; import { openDb } from '../../server/db.js'; import { seedDemo } from '../../core/demo.js'; import { build, grade } from '../../core/quiz.js';
export const C = await loadContent();
export async function boot() { const dir = mkdtempSync(join(tmpdir(), 'kqa-ui-')), store = openDb(join(dir, 'a.db')), config = { demo: true, entryCode: 'hinode-2026' }, { server } = createApp({ content: C, store, config }); await seedDemo(store, crypto); await new Promise(r => server.listen(0, '127.0.0.1', r)); return { U: `http://127.0.0.1:${server.address().port}`, store, stop: async () => { server.closeAllConnections(); await new Promise(r => server.close(r)); store.close(); rmSync(dir, { recursive: true, force: true }); } }; }
export const launch = () => chromium.launch({ env: { ...process.env, LANG: 'C.UTF-8', LC_ALL: 'C.UTF-8' }, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
export const phone = (d = 'iPhone 13') => { const { defaultBrowserType: _, ...x } = devices[d]; return { ...x, deviceScaleFactor: 1 }; };
/** 画面に出ている問題を、教材と照らして解く */
export function solve(q) { for (const x of C.questions) { if (x.s !== q.s || x.lv !== q.lv || (x.type || 'choice') !== q.type) continue; if (q.type === 'read' && x.q === q.q) return { read: q.fig.v }; if (x.make || !x.o) continue; if (x.q === q.q && x.o.length === q.o.length && x.o.every(o => q.o.includes(o))) return { id: x.id, trap: x.trap, right: q.type === 'choice' ? q.o.indexOf(x.o[x.a]) : (q.type === 'multi' ? x.a.map(i => x.o[i]) : x.o).map(o => q.o.indexOf(o)) }; } return null; }
export { build, grade };
let n = 0, ng = 0; export const ok = (c, t) => { n++; if (!c) { ng++; process.exitCode = 1; } console.log(`${c ? '✔' : '✖'} ${t}`); }; export const sum = () => console.log(`${n - ng} / ${n} 件が合格`);
