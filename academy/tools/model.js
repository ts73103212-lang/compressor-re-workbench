// 3D モデル（web/models/*.bin）の読込みと、光線が当たる位置の計算。
// 使い方: node tools/model.js vessel  400,0,900  -1,0,0   → 当たった点・面の向き・裏側までの厚さ
import { readFileSync } from 'node:fs';
export function loadModel(name) {
  const b = readFileSync(new URL(`../web/models/${name}.bin`, import.meta.url)), n = b.readUInt32LE(0), h = JSON.parse(b.subarray(4, 4 + n)), a4 = x => x + (-x & 3);
  let o = 4 + n; const buf = b.buffer.slice(b.byteOffset, b.byteOffset + b.length), q = new Int16Array(buf, o, h.nv * 3); o = a4(o + h.nv * 6) + h.nv * 4;
  const t = new (h.wide ? Uint32Array : Uint16Array)(buf, o, h.nt * 3), k = h.half / 32000, p = Float64Array.from(q, (x, i) => x * k + h.center[i % 3]);
  return { h, p, t };
}
export function raycast(m, [ox, oy, oz, dx, dy, dz]) {
  const L = Math.hypot(dx, dy, dz); dx /= L; dy /= L; dz /= L; const hits = [];
  for (let i = 0; i < m.t.length; i += 3) {
    const [a, b, c] = [m.t[i] * 3, m.t[i + 1] * 3, m.t[i + 2] * 3], P = m.p;
    const e1 = [P[b] - P[a], P[b + 1] - P[a + 1], P[b + 2] - P[a + 2]], e2 = [P[c] - P[a], P[c + 1] - P[a + 1], P[c + 2] - P[a + 2]];
    const h = [dy * e2[2] - dz * e2[1], dz * e2[0] - dx * e2[2], dx * e2[1] - dy * e2[0]], det = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2]; if (Math.abs(det) < 1e-9) continue;
    const s = [ox - P[a], oy - P[a + 1], oz - P[a + 2]], u = (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]) / det; if (u < 0 || u > 1) continue;
    const q = [s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0]], v = (dx * q[0] + dy * q[1] + dz * q[2]) / det; if (v < 0 || u + v > 1) continue;
    const t = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) / det; if (t <= 0) continue;
    const nr = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]], nl = Math.hypot(...nr) || 1; hits.push({ d: t, p: [ox + dx * t, oy + dy * t, oz + dz * t], n: nr.map(x => x / nl) });
  }
  return hits.sort((a, b) => a.d - b.d);
}
if (process.argv[1]?.endsWith('model.js')) {
  const [, , name, from, dir] = process.argv, m = loadModel(name);
  if (!from) console.log(m.h.values, '中心', m.h.center, '半径', m.h.half);
  else for (const h of raycast(m, [...from.split(',').map(Number), ...dir.split(',').map(Number)]).slice(0, 4)) console.log('距離', h.d.toFixed(1), '点', h.p.map(x => x.toFixed(1)).join(', '), '面の向き', h.n.map(x => x.toFixed(2)).join(', '));
}
