// 閲覧版の折れ線・横棒。幅に合わせて描き直し、なぞると値が出る。数値表も付ける
import { h, num } from './dom.js';
const NS = 'http://www.w3.org/2000/svg';
const s = (t, a, ...c) => { const e = document.createElementNS(NS, t); for (const k in a) if (a[k] != null) e.setAttribute(k, a[k]); e.append(...c); return e; };
function ticks(a, b, n) { const r = (b - a) / n, m = 10 ** Math.floor(Math.log10(r)), q = r / m, st = (q > 5 ? 10 : q > 2 ? 5 : q > 1 ? 2 : 1) * m, o = []; for (let x = Math.ceil(a / st - 1e-9) * st; x <= b + st * 1e-6; x += st) o.push(+x.toPrecision(12)); return o; }
/* o: { x, y: 軸名, series: [{name, c, main, pts}], refs: [{x|y, name}], marks: [{x, y, name}], y0 } */
export function chart(o) {
  const g = s('svg', { role: 'img', 'aria-label': `${o.x} と ${o.y} のグラフ` }), tt = h('div.tt', { hidden: true }), box = h('div.ch', null, g, tt), ser = o.series.filter(q => q.pts.length), all = ser.flatMap(q => q.pts), refs = (o.refs || []).filter(r => (r.x ?? r.y) != null);
  const xs = [...all.map(p => p[0]), ...o.marks.map(m => m.x), ...refs.filter(r => r.x != null).map(r => r.x)], ys = [...all.map(p => p[1]), ...o.marks.map(m => m.y), ...refs.filter(r => r.y != null).map(r => r.y)];
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = o.y0 ?? Math.min(...ys), y1 = Math.max(...ys); const dy = (y1 - y0) * .09 || 1; if (o.y0 == null) y0 = y0 >= 0 && y0 < (y1 - y0) * .5 ? 0 : y0 - dy; y1 += dy; let W = 0, X, Y; const H = 300, L = 58, R = 54, T = 34, B = 52;
  const draw = () => {
    const w = g.clientWidth; if (!w || w === W) return; W = w; g.setAttribute('viewBox', `0 0 ${W} ${H}`); g.replaceChildren();
    X = x => L + (x - x0) / (x1 - x0 || 1) * (W - L - R); Y = y => H - B - (y - y0) / (y1 - y0 || 1) * (H - T - B);
    for (const y of ticks(y0, y1, 5)) g.append(s('line', { x1: L, x2: W - R, y1: Y(y), y2: Y(y), stroke: 'var(--grid)' }), s('text', { x: L - 8, y: Y(y) + 5, 'text-anchor': 'end' }, num(y, 3)));
    for (const x of ticks(x0, x1, W > 480 ? 6 : 3)) g.append(s('line', { x1: X(x), x2: X(x), y1: H - B, y2: H - B + 5, stroke: 'var(--ink2)' }), s('text', { x: X(x), y: H - B + 22, 'text-anchor': 'middle' }, num(x, 3)));
    g.append(s('line', { x1: L, x2: W - R, y1: H - B, y2: H - B, stroke: 'var(--ink2)' }), s('text', { x: (L + W - R) / 2, y: H - 6, 'text-anchor': 'middle' }, o.x), s('text', { x: 0, y: 16 }, o.y));
    for (const r of refs) { const v = r.y == null, a = v ? { x1: X(r.x), x2: X(r.x), y1: T, y2: H - B } : { x1: L, x2: W - R, y1: Y(r.y), y2: Y(r.y) }, e = v && X(r.x) > W * .6; g.append(s('line', { ...a, stroke: 'var(--ink2)', 'stroke-width': 1.5, 'stroke-dasharray': '6 4' }), v ? s('text', { x: X(r.x) + (e ? -6 : 6), y: H - B - 8, 'text-anchor': e ? 'end' : 'start' }, r.name) : s('text', { x: L + 6, y: Y(r.y) + (o.marks[0]?.y >= r.y ? 18 : -7) }, r.name)); }
    const lab = []; for (const q of ser) { g.append(s('path', { d: q.pts.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join(''), fill: 'none', stroke: q.c, 'stroke-width': q.main ? 3.5 : 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' })); const p = q.pts.at(-1); lab.push({ q, x: X(p[0]) + 7, y: Y(p[1]) + 5 }); }
    lab.sort((a, b) => a.y - b.y); for (let i = 1; i < lab.length; i++) if (Math.abs(lab[i].x - lab[i - 1].x) < 44 && lab[i].y - lab[i - 1].y < 17) lab[i].y = lab[i - 1].y + 17;
    for (const l of lab) g.append(s('text', { x: Math.min(l.x, W - 46), y: l.y, class: l.q.main ? 'hd' : null }, l.q.name));
    for (const m of o.marks) { const e = X(m.x) > W * .55; g.append(s('circle', { cx: X(m.x), cy: Y(m.y), r: 7, fill: 'var(--hot)', stroke: 'var(--pane)', 'stroke-width': 2 }), s('text', { x: X(m.x) + (e ? -12 : 12), y: Y(m.y) - 11, 'text-anchor': e ? 'end' : 'start', class: 'hd' }, m.name)); }
    cur = s('line', { y1: T, y2: H - B, stroke: 'var(--ink2)', visibility: 'hidden' }); g.append(cur);
  }; let cur = null; const ro = new ResizeObserver(draw); ro.observe(g);
  const out = () => { cur?.setAttribute('visibility', 'hidden'); tt.hidden = true; };
  g.addEventListener('pointermove', e => {
    const b = g.getBoundingClientRect(), x = e.clientX - b.left, R2 = ser.map(q => [q, q.pts.reduce((a, p) => Math.abs(X(p[0]) - x) < Math.abs(X(a[0]) - x) ? p : a)]).filter(r => Math.abs(X(r[1][0]) - x) < 24); if (!R2.length) return out();
    const v = R2.reduce((a, r) => Math.abs(X(r[1][0]) - x) < Math.abs(X(a) - x) ? r[1][0] : a, R2[0][1][0]); cur.setAttribute('x1', X(v)); cur.setAttribute('x2', X(v)); cur.setAttribute('visibility', 'visible'); tt.hidden = false;
    tt.replaceChildren(h('div', null, `${o.x.split(' ')[0]} ${num(v, 3)}`), ...R2.map(([q, p]) => h('div', null, `${q.name}　`, h('b', null, num(p[1], 3))))); tt.style.left = (X(v) > W * .6 ? X(v) - tt.offsetWidth - 10 : X(v) + 10) + 'px';
  });
  g.addEventListener('pointerleave', out);
  const n = Math.max(...ser.map(q => q.pts.length));
  return h('div', null, box, h('details', null, h('summary', null, '数値表'), h('div.scroll', null, h('table', null, h('thead', null, h('tr', null, ser.map(q => h('th.r', { scope: 'col', colspan: 2 }, `${q.name}（${o.x.split(' ')[0]}・${o.y.split(' ')[0]}）`)))), h('tbody', null, Array.from({ length: n }, (_, i) => h('tr', null, ser.map(q => [h('td.r', null, q.pts[i] ? num(q.pts[i][0], 3) : ''), h('td.r', null, q.pts[i] ? num(q.pts[i][1], 3) : '')]))))))));
}
export function bars(L) { const m = Math.max(...L.map(r => r.v), 1e-12); return h('div.bars', null, L.map(r => [h('span', null, r.name), h('i', { style: { width: `${r.v / m * 100}%` } }), h('span.r', null, r.text)])); }
