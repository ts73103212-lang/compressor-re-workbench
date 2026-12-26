// 社内デモ用の架空データ。実在の社員・製品とは関係ない
import { rng } from './rng.js';
import { weekKey, DAY } from './time.js';
export const DEMO_CODE = 'hinode-2026', DEMO_PW = 'academy-demo';
export const DEMO_USERS = [['900001', '灘'], ['900002', '須磨'], ['900003', '垂水']];
const NAMES = ['明石', '加古', '高砂', '播磨', '淡路', '舞子', '塩屋', '長田', '岡本', '住吉', '御影', '石屋', '六甲', '摩耶', '王子', '春日', '花隈', '湊川', '夢野', '北野', '生田', '布引', '東灘', '西代'];
/** peers=架空の同僚 24 人の成績も入れるか（社内サーバーのデモだけ） */
export async function seedDemo(store, crypto, { peers = true } = {}) {
  if (store.getUserByEmp(DEMO_USERS[0][0])) return;
  const t = Date.now(), mk = async (emp, name, pw) => { const salt = crypto.id(16); return store.addUser({ emp, name, salt, hash: await crypto.hash(pw, salt), at: t }); };
  for (const [e, n] of DEMO_USERS) await mk(e, n, DEMO_PW);
  if (!peers) return;
  const r = rng('demo'), w = [weekKey(t), weekKey(t - 7 * DAY)]; let i = 0;
  for (const n of NAMES) {
    const u = await mk(String(910001 + i++), n, crypto.id(16));                       // 架空の同僚。ログインはできない
    for (const [k, wk] of w.entries()) for (const kind of ['exam', 'ins', 'aud']) for (const lv of kind === 'exam' ? [0, 1, 2, 3] : [1, 2, 3]) if (r.f() < [.9, .8, .55, .35][lv]) store.addScore({ uid: u.id, board: `${kind}-${lv}|${wk}`, score: kind === 'exam' ? r.int(4, 10 - (lv > 2)) * 100 : r.int(38, 97 - lv * 3) * 10 + r.int(0, 9), tie: r.int(60, 400), at: t - (k * 7 * DAY) - 60e3 });
  }
}
