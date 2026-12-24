// 共通の小道具: 要素作成、通信、通知、ダイアログ、数値表示
export const S = { meta: null, p: null, sel: null, step: 'model', jobs: new Map(), hidden: new Set() };
const subs = new Map();
export const on = (k, f) => { if (!subs.has(k)) subs.set(k, new Set()); subs.get(k).add(f); return () => subs.get(k).delete(f); };
export const emit = (k, a) => [...(subs.get(k) || [])].forEach(f => f(a));

export function h(tag, at, ...ch) {
  const [t, ...cl] = tag.split('.');
  const e = document.createElement(t || 'div');
  if (cl.length) e.className = cl.join(' ');
  for (const [k, v] of Object.entries(at || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'cls') e.className += ' ' + v;
    else if (k === 'style' && typeof v === 'object') Object.assign(e.style, v);
    else if (k in e && k !== 'list' && typeof v !== 'string') e[k] = v;
    else if (k === 'value') e.value = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  add(e, ch);
  return e;
}
export function add(e, ch) { for (const c of [ch].flat(9)) if (c != null && c !== false) e.append(c.nodeType ? c : String(c)); return e; }
export const fill = (e, ...ch) => { e.replaceChildren(); return add(e, ch); };

export function num(x, d = 2) {
  if (x == null || Number.isNaN(x)) return '—';
  if (typeof x !== 'number') return String(x);
  const a = Math.abs(x);
  if (a && a < 10 ** -d) return x.toPrecision(2);
  return x.toLocaleString('ja-JP', { maximumFractionDigits: d });
}
// 経路点など、数値でない値も読める形にする
export const pathLen = v => v.reduce((a, p, i) => i ? a + Math.hypot(...p.map((x, k) => x - v[i - 1][k])) : 0, 0);
export const val = x => Array.isArray(x) ? `${x.length} 点・延長 ${num(pathLen(x), 0)} mm` : num(x);
export const unitOf = q => q.unit === '-' || (q.kind === 'choice' && q.choices.some(c => typeof c === 'string')) ? '' : q.unit;    // 文字の選択肢に単位は付けない
export const pct = (x, d = 1) => x == null ? '—' : `${(x * 100).toFixed(d)}%`;
export const STN = { ok: '適合', warn: '注意', ng: '不適合', na: '判定できない' };
export const tag = (c, t, tip) => h('span.tag', { cls: c, title: tip }, t);
export const stag = s => tag(s, { ok: '✓ ', warn: '! ', ng: '✕ ', na: '? ' }[s] + STN[s]);
export const src = (s, tip) => tag(s, S.meta.sources[s] || s, tip);
export const btn = (t, f, o = {}) => h('button.btn', { type: 'button', onclick: f, ...o }, t);

export function toast(m, k = '', act) {
  const e = h('div.toast', { cls: k }, h('span', { style: { flex: 1 } }, m), act && h('button', { style: { textDecoration: 'underline' }, onclick: () => { e.remove(); act.f(); } }, act.t), h('button', { 'aria-label': '閉じる', onclick: () => e.remove() }, '✕'));
  document.getElementById('toasts').append(e);
  setTimeout(() => e.remove(), k === 'ng' ? 11000 : 5000);
}

export async function api(path, o = {}) {
  const q = { method: o.method || (o.body || o.form ? 'POST' : 'GET') };
  if (o.body) { q.body = JSON.stringify(o.body); q.headers = { 'Content-Type': 'application/json' }; }
  if (o.form) q.body = o.form;
  let r;
  try { r = await fetch('/api' + path, q); } catch { throw new Error('サーバーに接続できません。起動した画面が閉じられていないか確認してください'); }
  if (!r.ok) {
    let m = `処理に失敗しました（${r.status}）`;
    try { const j = await r.json(); m = j.error || m; } catch { /* 本文なし */ }
    const e = new Error(m); e.status = r.status; throw e;
  }
  return o.raw ? r : o.bin ? unpack(await r.arrayBuffer()) : r.json();
}
export function unpack(b) {
  const n = new DataView(b).getUint32(0, true), hd = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n)));
  for (const a of hd.arrays) {
    const T = a.type === 'f' ? Float32Array : a.type === 'u' ? Uint32Array : Int32Array;
    hd[a.name] = new T(b, 4 + n + a.off, a.shape.reduce((x, y) => x * y, 1)); hd[a.name + 'Shape'] = a.shape;
  }
  return hd;
}
// 失敗を画面に出す実行枠。ボタンの二重押しも防ぐ
export async function run(f, b) {
  if (b) b.disabled = true;
  try { return await f(); } catch (e) { console.warn(e); toast(e.message, 'ng'); return undefined; } finally { if (b) b.disabled = false; }
}
export const P = s => `/p/${S.p.id}${s}`;
export function setP(p, why) { S.p = p; emit('p', why); }
export async function reload(why) { setP(await api('/p/' + S.p.id), why); }
export async function edit(b, quiet) {
  const p = await run(async () => api(P('/edit'), { body: b }));
  if (p) { setP(p, 'edit'); if (!quiet) return true; }
  return !!p;
}
export const part = iid => S.p.parts.find(q => q.iid === iid);
export const spec = iid => S.meta.parts[part(iid).type];
export const srcOf = (iid, k) => (S.p.linked[iid] || []).includes(k) ? { src: 'linked' } : ((S.p.meta[iid] || {})[k] || { src: 'assumed' });

export async function job(start, onDone, label) {
  const j = await run(start);
  if (!j) return;
  const pid = S.p?.id;
  S.jobs.set(j.id, j); emit('jobs');
  return new Promise(res => {
    const t = setInterval(async () => {
      let r;
      try { r = await api('/jobs/' + j.id); } catch (e) { if (e.status === 404) { r = { ...j, state: 'error', error: '計算が見つかりません（サーバーが再起動しました）' }; } else return; }
      S.jobs.set(j.id, r); emit('jobs');
      if (['queued', 'running'].includes(r.state)) return;
      clearInterval(t); S.jobs.delete(j.id); emit('jobs');
      if (r.state === 'done') {
        if (S.p?.id === pid) { try { await reload('job'); } catch { /* 次の操作で更新 */ } if (onDone) await onDone(r.result); }
        toast(`${label || r.label} が終わりました（${r.sec} 秒）`, 'ok');
      } else if (r.state === 'error') toast(`${r.label}: ${r.error}`, 'ng');
      else toast(`${r.label} を中止しました`);
      emit('jobend', r); res(r.state === 'done' ? r.result : undefined);
    }, 350);
  });
}
export const busy = fn => [...S.jobs.values()].some(j => j.fn === fn);

export function dialog(title, body, okText = '決定', onOk, o = {}) {
  return new Promise(res => {
    const ok = h('button.btn.pri', { type: 'submit' }, okText);
    const f = h('form.dlg', { onsubmit: async e => { e.preventDefault(); if (onOk) { const r = await run(() => onOk(), ok); if (r === undefined || r === false) return; res(r); } else res(true); d.close(); } }, h('h2', null, title), body, h('div.ft', null, !o.noCancel && h('button.btn', { type: 'button', onclick: () => d.close() }, 'やめる'), ok));
    const d = h('dialog', { onclose: () => { d.remove(); res(null); } }, f);
    document.body.append(d); d.showModal();
  });
}
export const confirmD = (t, m, ok) => dialog(t, h('p', null, m), ok);
export async function download(url, name) {
  await run(async () => { const r = await api(url, { raw: true }), b = await r.blob(), cd = r.headers.get('Content-Disposition') || '', m = cd.match(/UTF-8''([^;]+)/); save(b, name || (m ? decodeURIComponent(m[1]) : 'file')); });
}
export function save(b, name) { const a = h('a', { href: URL.createObjectURL(b), download: name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2e4); }
export const table = (hd, rows, o = {}) => h('div.scrollx', o.max ? { style: { maxHeight: o.max, overflowY: 'auto' } } : null, h('table.t', null, h('thead', null, h('tr', null, hd.map(x => h('th', { cls: x[0] === '>' ? 'r' : '' }, x.replace(/^>/, ''))))), h('tbody', null, rows.map(r => r.nodeType ? r : h('tr', null, r.map((c, i) => h('td', { cls: hd[i][0] === '>' ? 'r' : '' }, c)))))));
export const pick = (accept, multi) => new Promise(r => { const i = h('input', { type: 'file', accept, multiple: !!multi }); i.onchange = () => r([...i.files]); i.oncancel = () => r([]); i.click(); });
