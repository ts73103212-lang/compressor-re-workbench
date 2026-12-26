// 試験の共通の道具: 本物の教材と、記憶の中だけの保存先でアプリを組み立てる
import { createHash, randomBytes } from 'node:crypto';
import { loadContent } from '../server/load.js';
import { createService } from '../core/service.js';
import { memStore } from '../core/memstore.js';
import { build, grade } from '../core/quiz.js';

export const C = await loadContent();
export const sha = t => createHash('sha256').update(String(t)).digest('hex');
export function app(config = {}, at = Date.parse('2026-12-02T10:00:00+09:00')) {
  const clock = { t: at }, store = memStore(), svc = createService({ content: C, store, now: () => clock.t, id: n => randomBytes(n).toString('hex'), sha, hash: async (p, s) => sha(s + p), config: { entryCode: 'gate-0000', ...config } });
  const join = async (emp, name, pw = 'password-1') => { const { token } = await svc.call('register', { emp, name, pw, code: 'gate-0000' }, { ip: 'i' + emp }); return (m, a) => svc.call(m, a, { token, ip: 'i' + emp }); };
  return { svc, store, clock, join };
}
export const DAY = 864e5;
/** 現場の一覧に出ている案件（旧 pairs の代わり） */
export const casesOf = r => r.tracks.flatMap(t => t.levels.flatMap(l => l.cases));
/** 全部の現場を開いた状態にする（おためし用の印を直接つける） */
export const openAll = (store, emp) => { const id = store.getUserByEmp(emp).id; store.putProgress(id, { ...(store.getProgress(id) || {}), all: 1 }); return id; };
/** 正しい答え（番号の並びは出題ごとに変わる） */
export const rightOf = (id, seed) => { const q = C.Q[id], g = grade(q, seed, -1); return build(q, seed).pub.type === 'choice' ? g.right[0] : g.right; };
