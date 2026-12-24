// 要素の作成と数値の表記。データの文字は必ず文字として入れる（HTML として解釈しない）
export function h(tag, at, ...ch) {
  const [n, ...cl] = tag.split('.'), [t, id] = n.split('#'), e = document.createElement(t || 'div'); if (id) e.id = id; if (cl.length) e.className = cl.join(' ');
  for (const [k, v] of Object.entries(at || {})) { if (v == null || v === false) continue; if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'style') Object.assign(e.style, v); else e.setAttribute(k, v === true ? '' : v); }
  for (const c of ch.flat(9)) if (c != null && c !== false) e.append(c.nodeType ? c : String(c)); return e;
}
export const fill = (e, ...c) => { e.replaceChildren(...c.flat(9).filter(x => x != null && x !== false)); return e; };
export const num = (x, d = 2) => x == null || Number.isNaN(x) ? '—' : typeof x !== 'number' ? String(x) : x && Math.abs(x) < 10 ** -d ? x.toPrecision(2) : x.toLocaleString('ja-JP', { maximumFractionDigits: d });
