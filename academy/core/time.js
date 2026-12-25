// 時刻はすべて日本時間。順位の週は月曜 0 時、学習の 1 日は朝 5 時に切り替わる（夜勤の途中で日付が変わらないように）
const JST = 9 * 3600e3, DAWN = 5 * 3600e3;
export const DAY = 86400e3;
export const dayKey = ms => new Date(ms + JST - DAWN).toISOString().slice(0, 10);
export function weekKey(ms) {                                   // ISO 週（月曜始まり）
  const d = new Date(ms + JST); d.setUTCHours(0, 0, 0, 0);
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7));
  const y = d.getUTCFullYear(), w = Math.ceil(((d - Date.UTC(y, 0, 1)) / DAY + 1) / 7);
  return `${y}-W${String(w).padStart(2, '0')}`;
}
export function weekEnd(ms) {                                   // 今週の終わり（次の月曜 0 時、日本時間）
  const d = new Date(ms + JST); d.setUTCHours(0, 0, 0, 0);
  return d.getTime() + (8 - (d.getUTCDay() || 7)) * DAY - JST;
}
export const daysBetween = (a, b) => Math.round((Date.parse(dayKey(b)) - Date.parse(dayKey(a))) / DAY);
/** n 日後の午前 5 時（日本時間）。学習の再登場はこの時刻から */
export const morning = (ms, n) => Date.parse(dayKey(ms + n * DAY)) - JST + DAWN;
