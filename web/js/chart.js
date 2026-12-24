// SVG の折れ線・横棒グラフ（十字カーソルと吹き出し付き）
import { h, num } from './ui.js';
const NS = 'http://www.w3.org/2000/svg';
export const COL = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac'];
const s = (t, a, ...c) => { const e = document.createElementNS(NS, t); for (const k in a) if (a[k] != null) e.setAttribute(k, a[k]); e.append(...c); return e; };
export function ticks(a, b, n = 5) {
  if (!(b > a)) b = a + 1;
  const r = (b - a) / n, m = 10 ** Math.floor(Math.log10(r)), q = r / m, st = (q > 5 ? 10 : q > 2 ? 5 : q > 1 ? 2 : 1) * m, o = [];
  for (let x = Math.ceil(a / st - 1e-9) * st; x <= b + st * 1e-6; x += st) o.push(+x.toPrecision(12));
  return o;
}
/* o: {x:'横軸名', y:'縦軸名', series:[{name,pts:[[x,y]],c,dash,label}], refs:[{y|x,name}], marks:[{x,y,name}], x0,y0,x1,y1, logx, height} */
export function line(o) {
  const W = 480, H = o.height || 270, L = 54, R = 18, T = 14, B = 40, ser = o.series.filter(q => q.pts.length);
  const all = ser.flatMap(q => q.pts).filter(p => p[1] != null), lx = o.logx ? Math.log10 : x => x;
  const ext = [...(o.marks || [])];
  let x0 = o.x0 ?? Math.min(...all.map(p => p[0]), ...ext.map(p => p.x)), x1 = o.x1 ?? Math.max(...all.map(p => p[0]), ...ext.map(p => p.x));
  let y0 = o.y0 ?? Math.min(...all.map(p => p[1]), ...ext.map(p => p.y), ...(o.refs || []).filter(r => r.y != null).map(r => r.y)), y1 = o.y1 ?? Math.max(...all.map(p => p[1]), ...ext.map(p => p.y), ...(o.refs || []).filter(r => r.y != null).map(r => r.y));
  if (!all.length) return h('p.empty', null, '表示できるデータがありません');
  if (o.y0 == null) { const d = (y1 - y0) * .08 || 1; if (y0 >= 0 && y0 < (y1 - y0) * .5) y0 = 0; else y0 -= d; y1 += d; } else if (o.y1 == null) y1 += (y1 - y0) * .08;
  const X = x => L + (lx(x) - lx(x0)) / (lx(x1) - lx(x0) || 1) * (W - L - R), Y = y => H - B - (y - y0) / (y1 - y0 || 1) * (H - T - B);
  const g = s('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `${o.y} と ${o.x} のグラフ` });
  for (const y of ticks(y0, y1)) g.append(s('line', { x1: L, x2: W - R, y1: Y(y), y2: Y(y), stroke: 'var(--grid)' }), s('text', { x: L - 6, y: Y(y) + 4, 'text-anchor': 'end' }, num(y, 3)));
  const xt = o.logx ? Array.from({ length: 13 }, (_, i) => 10 ** i).filter(v => v >= x0 * .99 && v <= x1 * 1.01) : ticks(x0, x1, 6);
  for (const x of xt) g.append(s('line', { x1: X(x), x2: X(x), y1: H - B, y2: H - B + 4, stroke: 'var(--axis)' }), s('text', { x: X(x), y: H - B + 17, 'text-anchor': 'middle' }, o.logx ? '1e' + Math.round(Math.log10(x)) : num(x, 3)));
  g.append(s('line', { x1: L, x2: W - R, y1: H - B, y2: H - B, stroke: 'var(--axis)' }), s('text', { x: (L + W - R) / 2, y: H - 5, 'text-anchor': 'middle' }, o.x), s('text', { x: 2, y: 9 }, o.y));
  for (const r of o.refs || []) {
    const a = r.y != null ? { x1: L, x2: W - R, y1: Y(r.y), y2: Y(r.y) } : { x1: X(r.x), x2: X(r.x), y1: T, y2: H - B };
    if (r.x != null && (r.x < x0 || r.x > x1)) continue;
    g.append(s('line', { ...a, stroke: '#666', 'stroke-width': 1.5, 'stroke-dasharray': '6 4' }));
    g.append(r.y != null ? s('text', { x: W - R, y: Y(r.y) - 5, 'text-anchor': 'end' }, r.name) : s('text', { x: X(r.x) + (X(r.x) > W * .7 ? -5 : 5), y: T + 9, 'text-anchor': X(r.x) > W * .7 ? 'end' : 'start' }, r.name));
  }
  const id = 'c' + Math.random().toString(36).slice(2);
  g.append(s('clipPath', { id }, s('rect', { x: L, y: T - 4, width: W - L - R, height: H - T - B + 4 })));
  ser.forEach((q, i) => {
    q.c ||= COL[i % 5]; let d = '', pen = false;
    for (const p of q.pts) { if (p[1] == null) { pen = false; continue; } d += `${pen ? 'L' : 'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`; pen = true; }
    g.append(s('path', { d, fill: 'none', stroke: q.c, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', 'stroke-dasharray': q.dash, 'clip-path': `url(#${id})` }));
    if (q.dots) for (const p of q.pts) g.append(s('circle', { cx: X(p[0]), cy: Y(p[1]), r: 4, fill: q.c, stroke: '#fff', 'stroke-width': 2 }));
  });
  for (const m of o.marks || []) { const rt = X(m.x) > W * .68; g.append(s('circle', { cx: X(m.x), cy: Y(m.y), r: 5.5, fill: '#1b2430', stroke: '#fff', 'stroke-width': 2 }), s('text', { x: X(m.x) + (rt ? -9 : 9), y: Y(m.y) - 8, 'text-anchor': rt ? 'end' : 'start', style: 'fill:#1b2430;font-weight:600' }, m.name)); }
  const cur = s('line', { y1: T, y2: H - B, stroke: '#8a95a3', visibility: 'hidden' }), tt = h('div.tt', { hidden: true }), box = h('div.ch', null);
  g.append(cur);
  g.addEventListener('pointermove', e => {
    const r = g.getBoundingClientRect(), px = (e.clientX - r.left) / r.width * W;
    if (px < L - 4 || px > W - R + 4) return out();
    const t = lx(x0) + (px - L) / (W - L - R) * (lx(x1) - lx(x0)); let bx = null;
    const rows = ser.map(q => { let b = null; for (const p of q.pts) if (p[1] != null && (!b || Math.abs(lx(p[0]) - t) < Math.abs(lx(b[0]) - t))) b = p; if (b && (bx == null || Math.abs(lx(b[0]) - t) < Math.abs(lx(bx) - t))) bx = b[0]; return [q, b]; }).filter(z => z[1] && Math.abs(X(z[1][0]) - px) < 26);
    if (!rows.length) return out();
    cur.setAttribute('x1', X(bx)); cur.setAttribute('x2', X(bx)); cur.setAttribute('visibility', 'visible');
    tt.hidden = false; tt.replaceChildren(h('div.mut', null, `${o.x} ${num(bx, 3)}`), ...rows.map(([q, b]) => h('div', null, h('i', { style: { display: 'inline-block', width: '10px', height: '3px', background: q.c, marginRight: '5px', verticalAlign: '3px' } }), h('b', null, num(b[1], 3)), ' ', q.name || '')));
    const lf = (X(bx) / W) * r.width; tt.style.left = (lf > r.width * .6 ? lf - tt.offsetWidth - 10 : lf + 10) + 'px'; tt.style.top = '12px';
  });
  const out = () => { cur.setAttribute('visibility', 'hidden'); tt.hidden = true; };
  g.addEventListener('pointerleave', out);
  if (ser.length > 1) box.append(h('div.lg', null, ser.filter(q => q.name).map(q => h('span', null, h('i', { style: { background: q.c } }), q.name))));
  box.append(g, tt);
  return box;
}
/* 横棒: rows [{name, v, text}] */
export function bars(rows, o = {}) {
  const m = Math.max(...rows.map(r => Math.abs(r.v)), 1e-12);
  return h('div', { style: { display: 'grid', gridTemplateColumns: 'minmax(90px,auto) 1fr auto', gap: '5px 9px', alignItems: 'center', fontSize: '12.5px' } }, rows.map(r => [h('span', null, r.name), h('div', { title: r.text, style: { height: '14px', width: `${Math.max(Math.abs(r.v) / m * 100, .6)}%`, background: r.c || o.c || COL[0], borderRadius: '0 4px 4px 0' } }), h('span', { style: { fontVariantNumeric: 'tabular-nums' } }, r.text)]));
}
