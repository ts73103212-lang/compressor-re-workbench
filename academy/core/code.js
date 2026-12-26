// 成績コード: 1 人の 1 週分の公式の成績を、短い文字にする。通信なしで見せ合うためのもの。
// 入るのは、苗字・週・点・かかった時間と、端末で作った見分け用の番号だけ。従業員番号や弱点は入らない
import { hash } from './rng.js';
import { weekKey, DAY } from './time.js';
const KIND = ['exam', 'ins', 'aud'], AB = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789', E0 = Date.parse('2026-01-05T00:00:00+09:00');   // 見間違えやすい I l 0 1 O は使わない
const weekNo = w => { for (let i = 0; i < 2600; i++) if (weekKey(E0 + i * 7 * DAY) === w) return i; return -1; };
const pack = b => { let n = 0n; for (const x of [1, ...b]) n = n * 256n + BigInt(x); let s = ''; while (n) { s = AB[Number(n % 57n)] + s; n /= 57n; } return s; };
const unpack = s => { let n = 0n; for (const c of s) { const i = AB.indexOf(c); if (i < 0) return null; n = n * 57n + BigInt(i); } const b = []; while (n) { b.unshift(Number(n % 256n)); n /= 256n; } return b.shift() === 1 ? b : null; };
const sum = b => hash('KQA' + b.join(',')) & 0xffffff;

/** who = 0〜65535 の番号（同じ苗字の人を見分ける）、list = [{ kind, lv, score, tie }] */
export function encode({ week, name, who, list }) {
  const nm = [...new TextEncoder().encode(name)], w = weekNo(week), b = [1, w >> 8, w & 255, who >> 8, who & 255, nm.length, ...nm];
  for (const x of list) { const t = Math.max(0, Math.min(65535, Math.round(x.tie))); b.push(KIND.indexOf(x.kind) * 16 + x.lv, x.score >> 8, x.score & 255, t >> 8, t & 255); }
  const c = sum(b); return 'KQA' + pack([...b, c >> 16, c >> 8 & 255, c & 255]) + '.';
}
/** 文章の中から成績コードを全部探す。会話をまるごと貼り付けてもよい */
export function decodeAll(text) {
  const out = []; let bad = 0;
  for (const m of String(text ?? '').normalize('NFKC').replace(/KQA([A-Za-z0-9\s]{12,600}?)\./g, (_, s) => `KQA${s.replace(/\s+/g, '')}.`).matchAll(/KQA([A-Za-z0-9]{12,400})\./g)) {
    const b = unpack(m[1]), c = b && b.splice(-3); if (!b || b.length < 8 || (c[0] << 16 | c[1] << 8 | c[2]) !== sum(b) || b[0] !== 1) { bad++; continue; }
    const n = b[5], name = new TextDecoder().decode(new Uint8Array(b.slice(6, 6 + n))), list = []; for (let i = 6 + n; i + 4 < b.length; i += 5) { const kind = KIND[b[i] >> 4], lv = b[i] & 15, score = b[i + 1] << 8 | b[i + 2]; if (kind && lv <= 4 && score <= 1000) list.push({ kind, lv, score, tie: b[i + 3] << 8 | b[i + 4] }); }
    if (list.length && /^[\p{L}ー々ヶ'-]{1,12}$/u.test(name)) out.push({ week: weekKey(E0 + (b[1] << 8 | b[2]) * 7 * DAY), name, who: b[3] << 8 | b[4], list }); else bad++;
  }
  return { list: out, bad };
}
