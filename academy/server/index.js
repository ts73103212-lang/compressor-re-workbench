// 起動: node server/index.js [--demo] [--lan] [--port 8700]
import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { networkInterfaces } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomInt } from 'node:crypto';
import { loadContent } from './load.js';
import { openDb } from './db.js';
import { createApp, crypto } from './app.js';
import { seedDemo, DEMO_CODE, DEMO_PW, DEMO_USERS } from '../core/demo.js';

const arg = n => { const i = process.argv.indexOf('--' + n); return i < 0 ? undefined : process.argv[i + 1]?.startsWith('--') || process.argv[i + 1] === undefined ? true : process.argv[i + 1]; }, E = process.env;
const demo = !!arg('demo'), port = Number(arg('port') || E.ACADEMY_PORT || 8700), host = arg('lan') ? '0.0.0.0' : E.ACADEMY_HOST || '127.0.0.1';
const dir = E.ACADEMY_DATA || fileURLToPath(new URL(demo ? '../data-demo/' : '../data/', import.meta.url)); mkdirSync(dir, { recursive: true, mode: 0o700 });
let entryCode = E.ACADEMY_ENTRY_CODE; const cf = join(dir, 'entry-code.txt');
if (demo) entryCode = DEMO_CODE; else if (!entryCode) { if (existsSync(cf)) entryCode = readFileSync(cf, 'utf8').trim(); else { const a = 'abcdefghjkmnpqrstuvwxyz23456789'; entryCode = Array.from({ length: 12 }, () => a[randomInt(a.length)]).join(''); writeFileSync(cf, entryCode + '\n', { mode: 0o600 }); } }
const rf = join(dir, 'roster.csv'), roster = !demo && existsSync(rf) ? new Map(readFileSync(rf, 'utf8').replace(/^\uFEFF/, '').split(/\r?\n/).map(l => l.split(',').map(x => x.normalize('NFKC').trim())).filter(l => l[0] && l[1])) : null;
const tls = E.ACADEMY_TLS_KEY && E.ACADEMY_TLS_CERT ? { key: readFileSync(E.ACADEMY_TLS_KEY), cert: readFileSync(E.ACADEMY_TLS_CERT) } : null;
const content = await loadContent(), store = openDb(join(dir, 'academy.db')); store.tidy(); setInterval(() => store.tidy(), 6 * 3600e3).unref();
if (demo) await seedDemo(store, crypto);
const { server } = createApp({ content, store, tls, dev: !!arg('dev'), trustProxy: E.ACADEMY_TRUST_PROXY === '1', config: { demo, entryCode, roster, rankDaily: E.ACADEMY_RANK_DAILY === '1' } });
server.on('error', e => { console.error(e.code === 'EADDRINUSE' ? `ポート ${port} は使用中です。--port で別の番号を指定してください` : e.message); process.exit(1); });
server.listen(port, host, () => {
  const s = tls ? 'https' : 'http', ips = Object.values(networkInterfaces()).flat().filter(i => i.family === 'IPv4' && !i.internal).map(i => i.address);
  console.log(`\nKOBELCO Quality ACADEMY${demo ? '（社内デモ）' : ''}\n  この PC        ${s}://localhost:${port}`);
  if (host === '0.0.0.0') for (const ip of ips) console.log(`  同じ Wi-Fi から ${s}://${ip}:${port}`);
  if (demo) console.log(`\n  テスト用ログイン: ${DEMO_USERS.map(u => u.join(' ')).join(' / ')}　パスワード ${DEMO_PW}\n  新規登録の入館パスワード: ${DEMO_CODE}`);
  else { console.log(`\n  入館パスワード: ${E.ACADEMY_ENTRY_CODE ? '（環境変数で設定済み）' : cf + ' を参照'}\n  社員名簿の照合: ${roster ? `あり（${roster.size} 名）` : 'なし。roster.csv（従業員番号,苗字）を置くと、名簿の人だけが登録できます'}`); if (!tls && host !== '127.0.0.1') console.log('  注意: 暗号化なし（http）です。本番では https で公開してください'); }
  console.log('\n閉じる時は Ctrl + C\n');
});
for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => { server.close(() => { store.close(); process.exit(0); }); server.closeIdleConnections(); setTimeout(() => process.exit(0), 3000).unref(); });
