// SQA 監査員認定証。名称・条件・期限は仮（正式には未定）。変える時はこのファイルだけを直す
import { gates, trackOf, A_OK } from './progress.js';
export const CERT_DEF = { name: 'SQA監査員認定証', issuer: '品質アカデミー（社内教育・仮）', months: 12, note: '有効期限は、学習や現場に取り組むたびに 12 か月先へ延びます。教育用の仮の認定証です。正式な名称と発行条件は、まだ決まっていません。', level: { 2: '中級', 3: '上級', 4: '最上級' } };
const plus = (t, m) => { const d = new Date(t + 9 * 36e5), y = d.getUTCFullYear(), k = d.getUTCMonth() + m, last = new Date(Date.UTC(y, k + 1, 0)).getUTCDate(); return Date.UTC(y, k, Math.min(d.getUTCDate(), last)) - 9 * 36e5; };
/** 遊んだ日に、切れていない認定証の期限を延ばす。1 年まったく遊ばないと切れる */
export function keep(p, now) { for (const x of p.lic || []) if (now <= x.until) x.until = plus(now, CERT_DEF.months); }
/** 級ごとの条件と、持っている認定証 */
export function licences(C, p, now) {
  const g = gates(C, p).aud;
  return Object.keys(CERT_DEF.level).map(Number).filter(lv => g[lv]).map(lv => {
    const cs = C.cases.filter(c => trackOf(c) === 'aud' && c.lv === lv), a = cs.filter(c => (p.cases[c.id]?.best || 0) >= A_OK), have = [...(p.lic || [])].reverse().find(x => x.lv === lv && !x.sample);
    const need = [...g[lv].need, { t: `監査の${CERT_DEF.level[lv]}を、すべて A 評価以上`, have: a.length, need: cs.length, ok: a.length >= cs.length }], met = need.every(x => x.ok), over = have && now > have.until, study = (p.certs.audit?.at || 0) > (have?.until || 0) && (p.certs.audit?.last ?? p.certs.audit?.best ?? 0) >= .75;
    return { lv, name: CERT_DEF.level[lv], need, met, have: have && { ...have, expired: over }, can: met && (!have || (over && study)), renew: !!over && !study };
  });
}
export function issue(C, p, lv, name, now, no, sample) {
  const x = { no, lv, level: CERT_DEF.level[lv], title: CERT_DEF.name, issuer: CERT_DEF.issuer, note: CERT_DEF.note, name, scope: C.cases.filter(c => trackOf(c) === 'aud' && c.lv <= lv && (sample || (p.cases[c.id]?.best || 0) >= A_OK)).map(c => c.short || c.title), at: now, until: plus(now, CERT_DEF.months), ...(sample ? { sample: 1 } : {}) };
  (p.lic ??= []).push(x); return x;
}
