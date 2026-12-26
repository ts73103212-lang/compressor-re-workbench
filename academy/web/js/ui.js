// 画面づくりの共通部品。html`…` に入れた値は、必ず文字として扱う（HTML にはならない）
export class Raw { constructor(s) { this.s = s; } }
export const raw = s => new Raw(s);
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const fmt = v => (v == null || v === false || v === true ? '' : v instanceof Raw ? v.s : Array.isArray(v) ? v.map(fmt).join('') : esc(v));
export const html = (st, ...v) => new Raw(st.reduce((a, s, i) => a + s + (i < v.length ? (typeof v[i] === 'boolean' && /aria-[a-z]+="$/.test(s) ? String(v[i]) : fmt(v[i])) : ''), ''));
export const md = t => raw(esc(t).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br>'));
export const put = (el, h) => { el.innerHTML = fmt(h); return el; };
export const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
export const on = (el, map) => { el.onclick = e => { const b = e.target.closest('[data-a]'); if (!b || !el.contains(b) || b.disabled || b.getAttribute('aria-disabled') === 'true') return; const f = map[b.dataset.a]; if (f) { e.preventDefault(); f(b.dataset, b, e); } }; };

/** 横に並ぶ札。描き直しても位置を保ち、選んだ札を「となりの札も見える所」まで寄せる */
const SX = {};
export function rail(root, scope) {
  $$('.chips,.cast', root).forEach((el, i) => {
    const k = `${scope}|${i}`; el.scrollLeft = SX[k] || 0; el.addEventListener('scroll', () => { SX[k] = el.scrollLeft; }, { passive: true });
    const c = $('[aria-pressed=true]', el); if (!c) return; const a = c.getBoundingClientRect(), b = el.getBoundingClientRect(), g = Math.min(84, b.width * .22), dx = a.left < b.left + g ? a.left - b.left - g : a.right > b.right - g ? a.right - b.right + g : 0;
    if (Math.abs(dx) > 2) { SX[k] = Math.max(0, Math.min(el.scrollWidth - el.clientWidth, el.scrollLeft + dx)); el.scrollTo({ left: SX[k], behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); }
  });
}

// ---- 〇×の音。音の部品は使わず、その場で作る ----
let ac = null, snd = true; export const setSound = v => { snd = !!v; };
const wake = () => { if (!snd) return null; try { ac ??= new (globalThis.AudioContext || globalThis.webkitAudioContext)(); if (ac.state === 'suspended') ac.resume(); return ac; } catch { return null; } };
globalThis.addEventListener?.('pointerdown', wake, { capture: true, passive: true });   // スマホは、触った時にしか音を始められない
export function chime(ok) {
  const c = wake(); if (!c) return; const t = c.currentTime + .02, tone = (f, at, len, type, vol) => { const o = c.createOscillator(), g = c.createGain(); o.type = type; o.frequency.value = f; g.gain.setValueAtTime(0, t + at); g.gain.linearRampToValueAtTime(vol, t + at + .012); g.gain.exponentialRampToValueAtTime(.0008, t + at + len); o.connect(g).connect(c.destination); o.start(t + at); o.stop(t + at + len + .05); };
  if (ok) { tone(1318.5, 0, .32, 'sine', .16); tone(2637, 0, .14, 'sine', .03); tone(1046.5, .15, .6, 'sine', .16); tone(2093, .15, .22, 'sine', .03); } else { tone(174.6, 0, .17, 'triangle', .2); tone(164.8, .2, .34, 'triangle', .2); }
}

/** S 評価の短い音（BGM ではない） */
export function fanfare(big) {
  const c = wake(); if (!c) return; const t = c.currentTime + .05, N = big ? [[523.3, 0], [659.3, .13], [784, .26], [1046.5, .39], [784, .39], [1318.5, .72], [1046.5, .72], [784, .72]] : [[659.3, 0], [784, .12], [1046.5, .24]];
  for (const [f, at] of N) { const o = c.createOscillator(), g = c.createGain(), len = at >= .7 ? 1.5 : .5; o.type = 'triangle'; o.frequency.value = f; g.gain.setValueAtTime(0, t + at); g.gain.linearRampToValueAtTime(.12, t + at + .015); g.gain.exponentialRampToValueAtTime(.0008, t + at + len); o.connect(g).connect(c.destination); o.start(t + at); o.stop(t + at + len + .05); }
}

// ---- サーバーとの通信 ----
export class ApiError extends Error { constructor(m, code) { super(m); this.code = code; } }
let onAuth = () => {};
export const setAuthLost = f => { onAuth = f; };
async function remote(m, a) {
  let r; try { r = await fetch('/api/' + m, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Kqa': '1' }, body: JSON.stringify(a || {}), credentials: 'same-origin' }); } catch { throw new ApiError('通信できません。電波の届く所でもう一度お試しください。ここまでの記録は保存されています', 0); }
  const j = await r.json().catch(() => ({ error: '応答を読めませんでした' })); if (!r.ok) throw new ApiError(j.error || '問題が起きました', r.status); return j;
}
export async function api(m, a) {
  try { return await (globalThis.KQA_LOCAL || remote)(m, a); }
  catch (e) { if (e.code === 401 && !['login', 'register', 'home'].includes(m)) onAuth(); throw e; }
}
/** 二度押しを防ぎながら通信し、失敗はお知らせに出す */
let busy = false;
export async function run(f) { if (busy) return; busy = true; document.body.classList.add('busy'); try { return await f(); } catch (e) { toast(e.message || '問題が起きました'); if (!(e instanceof ApiError) && !e.user) console.error(e); } finally { busy = false; document.body.classList.remove('busy'); } }

let tt;
export function toast(t) { const el = $('#toast'); el.textContent = t; el.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => el.classList.remove('on'), 4200); }

// ---- 下から出る面 ----
let sheetClose = null;
export function sheet(h, { onAct = {}, lock = false, cls = '', label = '詳しい内容' } = {}) {
  closeSheet(); const w = document.createElement('div'); w.className = 'sheetwrap ' + cls; const back = document.activeElement;
  put(w, html`<div class="veil"></div><div class="sheet" role="dialog" aria-modal="true" aria-label="${label}" tabindex="-1">${lock ? '' : html`<button class="grab" data-a="close" aria-label="閉じる"><i></i></button>`}<div class="sheetin">${h}</div></div>`);
  document.body.append(w); requestAnimationFrame(() => w.classList.add('on')); const s = $('.sheet', w); s.focus({ preventScroll: true });
  const close = () => { if (sheetClose !== close) return; sheetClose = null; w.classList.remove('on'); setTimeout(() => w.remove(), 180); back?.focus?.({ preventScroll: true }); };
  const t0 = performance.now(); sheetClose = close; if (!lock) $('.veil', w).onclick = () => { if (performance.now() - t0 > 350) close(); };
  on(w, { close, ...Object.fromEntries(Object.entries(onAct).map(([k, f]) => [k, (d, b, e) => f(d, b, e, close)])) });
  w.onkeydown = e => { if (e.key === 'Escape' && !lock) close(); if (e.key === 'Tab') { const l = $$('button:not(:disabled),input,textarea,[tabindex="0"]', s); if (!l.length) return; if (e.shiftKey && document.activeElement === l[0]) { e.preventDefault(); l.at(-1).focus(); } else if (!e.shiftKey && document.activeElement === l.at(-1)) { e.preventDefault(); l[0].focus(); } } };
  return { el: s, close };
}
export function closeSheet() { sheetClose?.(); }
export const ask = (t, yes, sub, noT = 'やめる') => new Promise(ok => { sheet(html`<h2>${t}</h2>${sub && html`<p class="sub">${sub}</p>`}<div class="col"><button class="btn main" data-a="y">${yes}</button><button class="btn" data-a="n">${noT}</button></div>`, { lock: true, label: t, onAct: { y: (d, b, e, c) => { c(); ok(true); }, n: (d, b, e, c) => { c(); ok(false); } } }); });

export const date = ms => { const d = new Date(ms); return `${d.getMonth() + 1}月${d.getDate()}日`; };
export const mmss = s => `${Math.floor(s / 60)}:${String(Math.max(0, Math.floor(s % 60))).padStart(2, '0')}`;
export const ago = n => (n <= 0 ? '今日' : n === 1 ? '昨日' : `${n}日前`);
/** 出典の区別。仮=教育用の仮設定、実=公開規格・法令、一般=工学の一般知識 */
export const src = s => { const m = /^(仮|実|一般)\s*(.*)$/.exec(s || '一般'); if (!m) return html`<span class="src">${s}</span>`; const k = { 仮: ['kari', '教育用の仮設定'], 実: ['jitsu', '公開規格・法令'], 一般: ['ippan', '一般的な知識'] }[m[1]] || ['ippan', '']; return html`<span class="src ${k[0]}"><b>${k[1]}</b>${m[2] && html`<span>${m[2]}</span>`}${m[1] === '実' && html`<span class="srcn">細部は原本で確認</span>`}</span>`; };
