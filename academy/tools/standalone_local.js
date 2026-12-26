// 個人版: サーバーの代わりに、この端末の中だけで全機能を動かす。通信はしない。
// 答えも記録も端末の中にあるので、点は人事評価などには使わない。
import content from 'virtual:content';
import opt from 'virtual:options';
import { createService } from '../core/service.js';
import { memStore } from '../core/memstore.js';
import { seedDemo } from '../core/demo.js';

const KEY = 'kqa-personal-1', hex = n => [...globalThis.crypto.getRandomValues(new Uint8Array(n))].map(b => b.toString(16).padStart(2, '0')).join('');
// 端末の中だけで使う、簡単な要約値（社内サーバー版は scrypt と SHA-256 を使う）
export const mix = t => { let o = ''; for (let k = 0; k < 4; k++) { let a = 0xdeadbeef ^ k * 7919, b = 0x41c6ce57 ^ k * 104729; for (const c of String(t)) { const x = c.codePointAt(0); a = Math.imul(a ^ x, 2654435761); b = Math.imul(b ^ x, 1597334677); } a = Math.imul(a ^ a >>> 16, 2246822507) ^ Math.imul(b ^ b >>> 13, 3266489909); o += (a >>> 0).toString(16).padStart(8, '0'); } return o; };
const cr = { id: hex, sha: async t => mix(t), hash: async (p, s) => mix(s + '|' + p.normalize('NFKC')) };
const parse = t => { try { const d = JSON.parse(t); return Array.isArray(d?.users) && d.prog && d.runs && Array.isArray(d.scores) ? d : null; } catch { return null; } };
const read = () => { try { return parse(localStorage.getItem(KEY)); } catch { return null; } };
let db = read(), tm = 0, warned = false, stop = false;
try { localStorage.setItem(KEY + '-t', '1'); localStorage.removeItem(KEY + '-t'); } catch { globalThis.KQA_NOSAVE = true; }
const write = () => { tm = 0; if (stop) return; try { localStorage.setItem(KEY, JSON.stringify(db)); } catch { if (!warned) { warned = true; console.warn('この開き方では、閉じると記録が消えます'); globalThis.KQA_NOSAVE = true; } } };
const store = memStore(db || undefined, d => { db = d; if (!tm) tm = setTimeout(write, 120); }); db = store.data; addEventListener('pagehide', write); addEventListener('visibilitychange', () => { if (document.hidden) write(); });
// 終わった記録は、公式の成績と最近の 60 件だけを残す（端末の保存できる量は約 5MB）
const old = Object.values(db.runs).filter(r => r.st !== 'open' && !r.key).sort((a, b) => b.upd - a.upd); for (const r of [...old.filter(r => r.st === 'quit' || ['quick', 'word'].includes(r.kind)), ...old.filter(r => r.st === 'done').slice(60)]) delete db.runs[r.id];
const ready = seedDemo(store, cr, { peers: false }), svc = createService({ content, store, ...cr, config: { demo: true, offline: true, entryHash: opt.entryHash, entryHint: opt.entryHint, sessionDays: 120 } });
globalThis.KQA_LOCAL = async (m, a) => { await ready; const out = structuredClone(await svc.call(m, structuredClone(a || {}), { token: db.tok, ip: '' })); if (out?.token) { db.tok = out.token; write(); return { user: out.user }; } if (m === 'logout') { db.tok = null; write(); } return out; };
globalThis.KQA_BACKUP = { save: () => { write(); return JSON.stringify(db); }, check: t => !!parse(t), load: t => { stop = true; localStorage.setItem(KEY, t); } };
