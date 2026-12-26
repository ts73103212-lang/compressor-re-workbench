// 3D 検査。指で回して近づき、光の向きを変えると、浅いきずは斜めの光でだけ影が出る
import * as THREE from '../vendor/three.module.min.js';
import { DecalGeometry } from '../vendor/DecalGeometry.js';

const V = THREE.Vector3, cache = {};
async function load(name) {
  if (cache[name]) return cache[name];
  let b; const emb = globalThis.KQA_MODELS?.[name]; if (emb) b = await new Response(new Blob([Uint8Array.from(atob(emb), c => c.charCodeAt(0))]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer(); else { const r = await fetch(`/models/${name}.bin`); if (!r.ok) throw Error('3D データを読めませんでした'); b = await r.arrayBuffer(); }
  const d = new DataView(b), n = d.getUint32(0, true), h = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n))), a4 = x => x + (-x & 3); let o = 4 + n;
  const g = new THREE.BufferGeometry(), pos = Float32Array.from(new Int16Array(b, o, h.nv * 3), x => x / 32000); o = a4(o + h.nv * 6); const nr = new Int8Array(b, o, h.nv * 4), nm = new Float32Array(h.nv * 3); for (let i = 0; i < h.nv; i++) for (let k = 0; k < 3; k++) nm[i * 3 + k] = nr[i * 4 + k] / 127; o += h.nv * 4;
  const I = h.wide ? Uint32Array : Uint16Array, ix = new I(b, o, h.nt * 3); o = a4(o + h.nt * 3 * I.BYTES_PER_ELEMENT); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nm, 3)); g.setIndex(new THREE.BufferAttribute(ix.slice(), 1)); g.computeBoundingSphere();
  const e = new THREE.BufferGeometry(); e.setAttribute('position', new THREE.BufferAttribute(Float32Array.from(new Int16Array(b, o, h.ns * 3), x => x / 32000), 3));
  return (cache[name] = { h, g, e });
}

// ---- きずの絵 ----
const seeded = s => () => (s = (s * 16807) % 2147483647) / 2147483647;
function paint(kind, id, txt) {
  const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d'), r = seeded(7 + [...String(id)].reduce((a, q) => a * 31 + q.charCodeAt(0), 1) % 9999); x.lineCap = 'round';
  const line = (w, col, dx = 0, dy = 0) => { x.strokeStyle = col; x.lineWidth = w; x.stroke(); };
  const jag = (amp, y0 = 128) => { const p = []; for (let i = 0; i <= 14; i++) p.push([18 + i * 16, y0 + (r() - .5) * amp * 2]); return p; }, path = (p, dx = 0, dy = 0) => { x.beginPath(); p.forEach(([a, b], i) => (i ? x.lineTo(a + dx, b + dy) : x.moveTo(a + dx, b + dy))); };
  switch (kind) {
    case 'crack': { const p = jag(13); path(p, 0, 3); line(5, '#ffffff90'); path(p); line(4, '#0a0f11'); path([p[8], [p[8][0] + 18, p[8][1] - 26]]); line(2.4, '#0a0f11'); break; }
    case 'scratch': { path([[20, 150], [238, 108]], 0, 3); line(4, '#ffffff90'); path([[20, 150], [238, 108]]); line(2.4, '#2d3a3f'); break; }
    case 'dent': { const g = x.createRadialGradient(112, 112, 6, 128, 128, 88); g.addColorStop(0, '#0b1216cc'); g.addColorStop(.6, '#0b121677'); g.addColorStop(1, '#0b121600'); x.fillStyle = g; x.beginPath(); x.ellipse(128, 128, 92, 70, .4, 0, 7); x.fill(); x.beginPath(); x.ellipse(128, 128, 82, 62, .4, .1, 1.9); line(7, '#ffffffd0'); x.beginPath(); x.ellipse(128, 128, 82, 62, .4, 3.2, 5.1); line(5, '#0b1216b0'); break; }
    case 'stain': case 'rust': { const col = kind === 'rust' ? ['#9a4a16', '#c0682a'] : ['#6b4a26', '#8d6a3f']; for (let i = 0; i < 46; i++) { const a = r() * 6.3, d = r() ** .6 * 86, R = 9 + r() * 24, X = 128 + Math.cos(a) * d, Y = 128 + Math.sin(a) * d * .7, g = x.createRadialGradient(X, Y, 1, X, Y, R); g.addColorStop(0, col[i % 2] + '66'); g.addColorStop(1, col[i % 2] + '00'); x.fillStyle = g; x.fillRect(X - R, Y - R, R * 2, R * 2); } break; }
    case 'grind': { x.beginPath(); x.ellipse(128, 128, 112, 78, 0, 0, 7); x.clip(); x.fillStyle = '#eef2f255'; x.fillRect(0, 0, 256, 256); for (let i = 0; i < 90; i++) { const y = r() * 256; x.beginPath(); x.moveTo(-10, y + 40); x.quadraticCurveTo(128, y - 30 - r() * 14, 266, y + 34); line(.8 + r() * 1.8, r() > .5 ? '#ffffffb0' : '#33444a90'); } break; }
    case 'porosity': for (const [a, b, R] of [[96, 120, 13], [130, 104, 9], [150, 138, 15], [118, 156, 8], [170, 112, 7]]) { x.beginPath(); x.arc(a, b, R, 0, 7); x.fillStyle = '#0a0f11'; x.fill(); x.beginPath(); x.arc(a, b + 1, R, .4, 2.6); line(3, '#ffffffa0'); } break;
    case 'undercut': { const p = jag(5); path(p, 0, 7); line(5, '#ffffff80'); path(p); line(13, '#0f191dcc'); break; }
    case 'spatter': for (let i = 0; i < 15; i++) { const X = 30 + r() * 196, Y = 30 + r() * 196, R = 5 + r() * 11, g = x.createRadialGradient(X - R * .3, Y - R * .3, 1, X, Y, R); g.addColorStop(0, '#ffffff'); g.addColorStop(.6, '#8b979b'); g.addColorStop(1, '#2c393e'); x.fillStyle = g; x.beginPath(); x.arc(X, Y, R, 0, 7); x.fill(); } break;
    case 'arc': { const g = x.createRadialGradient(128, 128, 4, 128, 128, 74); g.addColorStop(0, '#f1f4f4'); g.addColorStop(.25, '#2a2320'); g.addColorStop(.6, '#5a4a7a88'); g.addColorStop(1, '#7a6a2a00'); x.fillStyle = g; x.fillRect(40, 40, 176, 176); break; }
    case 'burr': { const p = jag(9); path(p, 0, 4); line(6, '#00000070'); path(p); line(6, '#ffffffe0'); break; }
    case 'ptred': { x.fillStyle = '#ffffffd8'; x.beginPath(); x.ellipse(128, 128, 124, 100, 0, 0, 7); x.fill(); const p = jag(12); path(p); line(20, '#cf3b2b55'); path(p); line(8, '#c22a1c'); break; }
    case 'punch': { x.fillStyle = '#10191d'; x.font = 'bold 74px monospace'; x.textAlign = 'center'; const s = '▪▪▪▪'; x.fillStyle = '#ffffff70'; for (let i = 0; i < 6; i++) { const X = 34 + i * 38; for (let k = 0; k < 9; k++) { const a = X + (k % 3) * 11 - 11, b = 108 + Math.floor(k / 3) * 18; if (r() > .38) { x.fillStyle = '#ffffff80'; x.fillRect(a + 1.5, b + 1.5, 8, 14); x.fillStyle = '#10191d'; x.fillRect(a, b, 8, 14); } } } void s; break; }
    case 'arrow': x.fillStyle = '#f7f9f9'; x.strokeStyle = '#10191d'; x.lineWidth = 7; x.beginPath(); for (const [i, [a, b]] of [[26, 104], [150, 104], [150, 62], [234, 128], [150, 194], [150, 152], [26, 152]].entries()) i ? x.lineTo(a, b) : x.moveTo(a, b); x.closePath(); x.fill(); x.stroke(); break;
    case 'plate': x.fillStyle = '#e9edec'; x.strokeStyle = '#2c3a3f'; x.lineWidth = 6; x.fillRect(22, 66, 212, 124); x.strokeRect(22, 66, 212, 124); x.fillStyle = '#2c3a3f'; for (const [i, w] of [150, 176, 120, 164].entries()) x.fillRect(42, 86 + i * 25, w, 9); break;
    case 'hole': { const g = x.createRadialGradient(128, 128, 8, 128, 128, 74); g.addColorStop(0, '#05090b'); g.addColorStop(.86, '#0c1417'); g.addColorStop(1, '#0c141700'); x.fillStyle = g; x.fillRect(40, 40, 176, 176); x.beginPath(); x.arc(128, 128, 80, 0, 7); line(9, '#c77a2f'); break; }
    case 'drip': { for (const [a, b, w, h] of [[92, 40, 30, 150], [128, 58, 44, 176], [164, 48, 24, 110]]) { const g = x.createLinearGradient(0, b, 0, b + h); g.addColorStop(0, '#2a1c0a20'); g.addColorStop(.7, '#2a1c0ab8'); g.addColorStop(1, '#2a1c0a'); x.fillStyle = g; x.beginPath(); x.moveTo(a, b); x.quadraticCurveTo(a + w * .7, b + h * .8, a, b + h); x.quadraticCurveTo(a - w * .7, b + h * .8, a, b); x.fill(); } break; }
    case 'marker': {                                               // 白いペンの手書き。txt に文字、~ はこすれて消えた字
      const G = { K: [[[0, 0], [0, 10]], [[6, 0], [0, 6], [6, 10]]], P: [[[0, 10], [0, 0], [5, .5], [5, 5], [0, 5.5]]], '×': [[[0, 2], [6, 9]], [[6, 2], [0, 9]]], '-': [[[1, 5], [5, 5]]], 0: [[[3, 0], [0, 3], [0, 7], [3, 10], [6, 7], [6, 3], [3, 0]]], 1: [[[2, 2], [4, 0], [4, 10]]], 2: [[[0, 2], [3, 0], [6, 2.5], [0, 10], [6, 10]]], 3: [[[0, 1], [5, 0], [2, 4], [6, 7], [0, 10]]], 4: [[[4, 0], [0, 7], [6, 7]], [[4.5, 4], [4.5, 10]]], 5: [[[6, 0], [1, 0], [0, 4], [6, 6], [0, 10]]], 6: [[[5, 0], [0, 6], [3, 10], [6, 7], [0, 6]]], 7: [[[0, 0], [6, 0], [2.5, 10]]], 8: [[[3, 5], [0, 2], [3, 0], [6, 2], [0, 8], [3, 10], [6, 8], [3, 5]]], 9: [[[6, 4], [0, 4], [3, 0], [6, 4], [2, 10]]] }, T = [...(txt || 'K-0427')], st = Math.min(46, 222 / T.length), sc = st / 8.8;
      T.forEach((c, i) => { const X0 = 128 - T.length * st / 2 + i * st + 5; if (c === '~') { for (let k = 0; k < 12; k++) { x.beginPath(); const X = X0 - 4 + r() * st * .7, Y = 100 + r() * 56; x.moveTo(X, Y); x.lineTo(X + 12 + r() * 20, Y + r() * 8 - 4); line(4 + r() * 6, '#f4f6f026'); } return; } for (const p of G[c] || []) { x.beginPath(); p.forEach(([a, b], j) => x[j ? 'lineTo' : 'moveTo'](X0 + a * sc, 128 + (b - 5) * sc * 1.45)); line(9, '#f4f6f0'); } }); break; }
    default: x.beginPath(); x.arc(128, 128, 60, 0, 7); line(6, '#10191d');
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
function beads(h, mat) {                                        // 圧力容器の溶接ビード（見やすいよう少し太め）
  const g = new THREE.Group(), ro = h.values.Di / 2 + h.values.t, H = h.half, c = h.center, mm = (x, y, z) => new V((x - c[0]) / H, (y - c[1]) / H, (z - c[2]) / H);
  const tube = (pts, closed, r) => { const cv = new THREE.CatmullRomCurve3(pts, closed, 'catmullrom', .3), n = Math.min(420, Math.round(cv.getLength() * H / 7)), t = new THREE.TubeGeometry(cv, n, r / H, 6, closed), p = t.attributes.position; for (let i = 0; i <= n; i++) { const o = cv.getPointAt(i / n % 1 || (i === n && !closed ? 1 : 0)), k = 1 + .22 * Math.cos(i * 2.1); for (let j = 0; j <= 6; j++) { const q = i * 7 + j; p.setXYZ(q, o.x + (p.getX(q) - o.x) * k, o.y + (p.getY(q) - o.y) * k, o.z + (p.getZ(q) - o.z) * k); } } t.computeVertexNormals(); g.add(new THREE.Mesh(t, mat)); };
  const ring = z => Array.from({ length: 48 }, (_, i) => mm(ro * Math.cos(i / 48 * 2 * Math.PI), ro * Math.sin(i / 48 * 2 * Math.PI), z)); tube(ring(0), true, 5); tube(ring(h.values.TL), true, 5);
  const la = 2.3; tube(Array.from({ length: 12 }, (_, i) => mm(ro * Math.cos(la), ro * Math.sin(la), i / 11 * h.values.TL)), false, 4.5);
  for (const [a, z, od] of [[h.values.a1, h.values.z1, 114.3], [h.values.a3, h.values.z3, 60.5], [h.values.a6, h.values.z6, 318.5]]) { const A = a * Math.PI / 180, r = od / 2 + 3; tube(Array.from({ length: 36 }, (_, i) => { const q = i / 36 * 2 * Math.PI, s = r * Math.cos(q), x = Math.sqrt(ro * ro - s * s) + 1; return mm(x * Math.cos(A) - s * Math.sin(A), x * Math.sin(A) + s * Math.cos(A), z + r * Math.sin(q)); }), true, 6); }
  return g;
}

/** host に 3D を置く。marks: [{id,kind,ray,size,rake,rot,done}]、onMark(id)、onMiss() */
export async function viewer(host, name, { marks = [], pins = [], onMark = () => {}, onPin = () => {}, onMiss = () => {}, onPart = () => {}, onReady = () => {} } = {}) {
  const M = await load(name); if (!host.isConnected) return null;
  const R = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' }); R.setPixelRatio(Math.min(2, devicePixelRatio || 1)); host.append(R.domElement); R.domElement.setAttribute('aria-label', '3D の製品。指でなぞると回り、2 本の指で近づく'); R.domElement.tabIndex = 0; R.domElement.setAttribute('role', 'application');
  const S = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, .01, 30); cam.up.set(0, 0, 1);
  const skin = c => new THREE.MeshStandardMaterial({ color: c, metalness: .12, roughness: .5, side: THREE.DoubleSide }), G = M.h.groups; if (G && !M.g.groups.length) G.forEach((q, i) => M.g.addGroup(q.s, q.k, i));
  const mesh = new THREE.Mesh(M.g, G ? G.map(q => skin(q.c)) : skin({ rod: '#aeb9bc', impeller: '#bcc4c4', vessel: '#93a5a8', flange: '#b7c1c3', plate: '#8f9ba0' }[name] || '#aeb9bc')); S.add(mesh);
  S.add(new THREE.LineSegments(M.e, new THREE.LineBasicMaterial({ color: '#12303a', transparent: true, opacity: .4 }))); if (name === 'vessel') S.add(beads(M.h, new THREE.MeshStandardMaterial({ color: '#8b8175', metalness: .4, roughness: .55 })));
  S.add(new THREE.HemisphereLight('#ffffff', '#7d8f96', 2.1)); const torch = new THREE.DirectionalLight('#fff6e2', 2.7); S.add(torch, torch.target);
  const rc = new THREE.Raycaster(), H = M.h.half, cc = new V(...M.h.center), list = [];
  function setMarks(ms) {
    for (const m of list) { S.remove(m.mesh, m.ring); m.mesh.geometry.dispose(); m.mesh.material.map?.dispose(); m.mesh.material.dispose(); } list.length = 0;
    for (const m of ms) {
      const o = new V(...m.ray.slice(0, 3)).sub(cc).divideScalar(H), d = new V(...m.ray.slice(3)).normalize(); rc.set(o, d); const h = rc.intersectObject(mesh)[0]; if (!h) continue;
      const n = h.face.normal.clone(); if (n.dot(d) > 0) n.negate(); const z = Math.max(.012, m.size / H), look = new THREE.Object3D(); look.up.set(0, 0, 1); if (Math.abs(n.z) > .95) look.up.set(0, 1, 0); look.position.copy(h.point); look.lookAt(h.point.clone().add(n)); if (m.rot) look.rotateZ(m.rot * Math.PI / 180);
      const g = new DecalGeometry(mesh, h.point, look.rotation, new V(z, z, z * .7)), q = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map: paint(m.kind, m.id, m.txt), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, roughness: .6, metalness: .1 })); q.renderOrder = 2;
      const ring = new THREE.Mesh(new THREE.RingGeometry(z * .72, z * .72 + .008, 40), new THREE.MeshBasicMaterial({ color: '#cf3b2b', side: THREE.DoubleSide, transparent: true, depthTest: false })); ring.position.copy(h.point).addScaledVector(n, .004); ring.quaternion.copy(look.quaternion); ring.visible = !!m.done; ring.renderOrder = 3; S.add(q, ring); list.push({ m, p: h.point.clone(), n, z, mesh: q, ring, seen: 1 });
    }
    draw();
  }
  // 測る場所の札
  const tags = pins.map(p => { const b = document.createElement('button'); b.className = 'tag3'; b.type = 'button'; b.textContent = p.label; b.setAttribute('aria-label', p.name); b.onclick = () => onPin(p.id); host.append(b); return { p, b, at: new V(...p.at).sub(cc).divideScalar(H) }; });
  const place = () => { const w = host.clientWidth, h = host.clientHeight, D = new V(); const put = []; for (const q of tags) { D.copy(q.at).project(cam); let x = (D.x + 1) / 2 * w, y = (1 - D.y) / 2 * h; for (let i = 0; i < 6 && put.some(p => Math.hypot(p[0] - x, p[1] - y) < 40); i++) { y -= 21; x += 34; } put.push([x, y]); q.b.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%)`; q.b.setAttribute('aria-pressed', q.p.id === on3); } }; let on3 = null;
  // 視点
  const box = new THREE.Box3().setFromBufferAttribute(M.g.attributes.position), home = (([az, el, r]) => ({ az, el, r }))({ rod: [.75, .22, 3.5], impeller: [-.9, .85, 4.3], flange: [-.9, .8, 4.3], plate: [-1.95, .75, 3.6], unit: [-2.2, .42, 4.3], gauge: [-1.25, .2, 4], valve: [-1.35, .35, 3.6], pipe: [-1.25, .3, 3.6], base: [-1.2, .55, 3.7], gearbox: [-.85, .5, 4.3], hx: [-2.4, .3, 3.9], motor: [-.7, .4, 4.2], screw: [-1, .42, 4] }[name] || [.75, .22, 4.4]), tg = box.getCenter(new V()), v = { ...home, t: tg.clone() }; let tilt = 0, light = 0, raf = 0, dead = false, anim = null;
  const roll = name === 'rod'; if (roll) cam.up.set(0, 1, 0);                    // 細長い軸は、縦画面では斜めに置く
  const dir = () => { const c = Math.cos(v.el), a = [Math.cos(v.az) * c, Math.sin(v.az) * c, Math.sin(v.el)]; return roll ? new V(a[0], a[2], a[1]) : new V(...a); };
  function draw() { if (!raf && !dead) raf = requestAnimationFrame(render); }
  function render() {
    raf = 0; if (dead) return; if (anim) { const k = Math.min(1, (performance.now() - anim.t0) / 520), e = 1 - (1 - k) ** 3; for (const q of ['az', 'el', 'r']) v[q] = anim.a[q] + (anim.b[q] - anim.a[q]) * e; v.t.lerpVectors(anim.a.t, anim.b.t, e); if (k >= 1) anim = null; else setTimeout(draw, 0); }
    const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; const sz = R.getSize(new THREE.Vector2()); if (sz.x !== w || sz.y !== h) { R.setSize(w, h); cam.aspect = w / h; cam.fov = w < h ? 36 : 30; cam.updateProjectionMatrix(); }
    const D = dir(); cam.position.copy(v.t).addScaledVector(D, v.r); cam.lookAt(v.t); tilt = roll ? Math.max(0, Math.min(1, (1.7 - w / h) / .7)) * .95 : 0; if (tilt) cam.rotateZ(tilt); cam.updateMatrixWorld();
    const X = new V(), Y = new V(), Z = new V(); cam.matrixWorld.extractBasis(X, Y, Z); const a = light * 1.5; torch.position.copy(v.t).addScaledVector(Z, Math.cos(a) * 4).addScaledVector(X, Math.sin(a) * 4).addScaledVector(Y, .5 + Math.abs(light) * .3); torch.target.position.copy(v.t); const L = torch.position.clone().sub(v.t).normalize();
    for (const q of list) { let o = 1; if (q.m.rake && !q.m.done && !q.m.show) { const g = 1 - Math.abs(q.n.dot(L)); o = Math.max(0, Math.min(1, (g - .5) / .3)) * Math.max(.25, Math.min(1, (3.2 - v.r) / 1.4)); } q.seen = o; q.mesh.material.opacity = o; q.mesh.visible = o > .02; }
    R.render(S, cam); place();
  }
  function go(b) { anim = { t0: performance.now(), a: { az: v.az, el: v.el, r: v.r, t: v.t.clone() }, b }; if (matchMedia('(prefers-reduced-motion: reduce)').matches) anim.t0 -= 1e4; draw(); }
  const min = .42, max = 6, zoom = k => { v.r = Math.max(min, Math.min(max, v.r * k)); draw(); }, turn = (x, y) => { const c = Math.cos(tilt), n = Math.sin(tilt), dx = x * c - y * n, dy = x * n + y * c, k = .008 * Math.min(1, .25 + v.r / 4); v.az -= dx * k; v.el = Math.max(-1.45, Math.min(1.45, v.el + dy * k)); draw(); };
  const pan = (dx, dy) => { const X = new V(), Y = new V(), Z = new V(); cam.matrixWorld.extractBasis(X, Y, Z); const k = v.r * .0012; v.t.addScaledVector(X, -dx * k).addScaledVector(Y, dy * k).clampLength(0, 1.1); draw(); };
  const el = R.domElement, pt = new Map(); let moved = 0, pinch = 0;
  el.addEventListener('pointerdown', e => { el.setPointerCapture(e.pointerId); pt.set(e.pointerId, [e.clientX, e.clientY]); if (pt.size === 1) moved = 0; else pinch = 0; anim = null; });
  el.addEventListener('pointermove', e => { const o = pt.get(e.pointerId); if (!o) return; const dx = e.clientX - o[0], dy = e.clientY - o[1]; pt.set(e.pointerId, [e.clientX, e.clientY]); if (pt.size === 1) { moved += Math.hypot(dx, dy); if (moved > 7) (e.shiftKey || e.buttons === 2 ? pan : turn)(dx, dy); } else { moved = 99; const [a, b] = [...pt.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) zoom(pinch / d); pinch = d; pan(dx / 2, dy / 2); } });
  const up = e => { pt.delete(e.pointerId); }; el.addEventListener('click', e => { if (moved <= 7) tap(e); });  // 指を離した瞬間に画面を開くと、続く click がその画面を閉じてしまうため、click で受ける
  el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); el.addEventListener('contextmenu', e => e.preventDefault());
  el.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(e.deltaY * .0012)); }, { passive: false }); el.addEventListener('keydown', e => { const k = { ArrowLeft: [-24, 0], ArrowRight: [24, 0], ArrowUp: [0, -24], ArrowDown: [0, 24] }[e.key]; if (k) { e.preventDefault(); turn(...k); } else if (e.key === '+') zoom(.85); else if (e.key === '-') zoom(1.18); });
  function tap(e) {
    const b = el.getBoundingClientRect(); rc.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), cam); const h = rc.intersectObject(mesh)[0]; if (!h) return; const px = 2 * v.r * Math.tan(cam.fov * Math.PI / 360) / b.height;
    const c = list.filter(q => q.seen > .12).map(q => [q.p.distanceTo(h.point) - Math.max(q.z * .6, px * 26), q]).sort((a, b) => a[0] - b[0])[0]; if (c && c[0] <= 0) onMark(c[1].m.id); else { const f = h.faceIndex * 3, g = G?.find(q => f >= q.s && f < q.s + q.k); if (g) onPart(g.n); onMiss(); if (v.r > 1.6) go({ az: v.az, el: v.el, r: v.r * .62, t: v.t.clone().lerp(h.point, .8) }); }
  }
  const ro = new ResizeObserver(draw); ro.observe(host); setMarks(marks); draw(); onReady();
  return {
    setMarks, setLight: x => { light = x; draw(); }, reset: () => go({ ...home, t: tg.clone() }), zoom: k => zoom(k),
    focus(id) {                                                 // 手前の部品に隠れない向きを探して、近づく
      const q = list.find(q => q.m.id === id); if (!q) return; q.ring.visible = true; const n = q.n, r = Math.max(.8, q.z * 9), up = roll ? n.y : n.z, az = Math.abs(up) > .97 ? v.az : roll ? Math.atan2(n.z, n.x) : Math.atan2(n.y, n.x), el0 = Math.asin(Math.max(-.98, Math.min(.98, up)));
      const keep = [v.az, v.el], c = [.25, -.25, .5, -.5, .8, -.8, 1.1, -1.1, 1.35, -1.35].flatMap(a => [.15, .5, -.4, .85, -.8].map(e => [az + a, Math.max(-1.3, Math.min(1.3, el0 + e)), Math.abs(a) + Math.abs(e)])).sort((a, b) => a[2] - b[2]);
      const clear = ([a, e]) => { v.az = a; v.el = e; const D = dir(); if (D.dot(n) < .15) return false; rc.set(q.p.clone().addScaledVector(D, r), D.negate()); const h = rc.intersectObject(mesh)[0]; return !h || h.distance > r - .012; }, best = c.find(clear) || c[0]; [v.az, v.el] = keep;
      go({ az: best[0], el: best[1], r, t: q.p.clone() });
    },
    pick(id) { on3 = id; draw(); },
    seen: () => list.map(q => [q.m.id, q.seen]), where: id => { const q = list.find(q => q.m.id === id), p = q.p.clone().project(cam), b = el.getBoundingClientRect(); return [b.left + (p.x + 1) / 2 * b.width, b.top + (1 - p.y) / 2 * b.height]; },
    dispose() { dead = true; cancelAnimationFrame(raf); ro.disconnect(); setMarks([]); [].concat(mesh.material).forEach(x => x.dispose()); R.dispose(); R.forceContextLoss?.(); el.remove(); tags.forEach(q => q.b.remove()); }
  };
}
