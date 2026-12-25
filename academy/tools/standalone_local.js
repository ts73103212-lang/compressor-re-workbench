// 1 ファイル体験版: サーバーの代わりに、この端末の中だけで全機能を動かす。
// 答えも保存も端末の中にあるので、本番や公式の成績には使わない。
import content from 'virtual:content';
import { createService } from '../core/service.js';
import { memStore } from '../core/memstore.js';
import { seedDemo, DEMO_CODE } from '../core/demo.js';

const KEY = 'kqa-trial-1', hex = n => [...globalThis.crypto.getRandomValues(new Uint8Array(n))].map(b => b.toString(16).padStart(2, '0')).join('');
// 守る相手がいない体験版だけの、簡単な要約値（本番のサーバーは scrypt と SHA-256 を使う）
const mix = t => { let o = ''; for (let k = 0; k < 4; k++) { let a = 0xdeadbeef ^ k * 7919, b = 0x41c6ce57 ^ k * 104729; for (const c of String(t)) { const x = c.codePointAt(0); a = Math.imul(a ^ x, 2654435761); b = Math.imul(b ^ x, 1597334677); } a = Math.imul(a ^ a >>> 16, 2246822507) ^ Math.imul(b ^ b >>> 13, 3266489909); o += (a >>> 0).toString(16).padStart(8, '0'); } return o; };
const cr = { id: hex, sha: async t => mix(t), hash: async (p, s) => mix(s + '|' + p.normalize('NFKC')) };
const read = () => { try { const d = JSON.parse(localStorage.getItem(KEY)); return d?.users?.length ? d : null; } catch { return null; } };
let db = read(), tm = 0, warned = false; const write = () => { tm = 0; try { localStorage.setItem(KEY, JSON.stringify(db)); } catch { if (!warned) { warned = true; console.warn('この開き方では、閉じると記録が消えます'); } } };
const store = memStore(db || undefined, d => { db = d; if (!tm) tm = setTimeout(write, 120); }); db = store.data; addEventListener('pagehide', write); addEventListener('visibilitychange', () => { if (document.hidden) write(); });
const ready = seedDemo(store, cr), svc = createService({ content, store, ...cr, config: { demo: true, trial: true, entryCode: DEMO_CODE } });
globalThis.KQA_LOCAL = async (m, a) => { await ready; const out = structuredClone(await svc.call(m, structuredClone(a || {}), { token: db.tok, ip: '' })); if (out?.token) { db.tok = out.token; write(); return { user: out.user }; } if (m === 'logout') { db.tok = null; write(); } return out; };
