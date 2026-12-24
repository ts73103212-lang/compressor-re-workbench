// 3D 表示: ユニット / 部品単体 / 応力コンター / 固有モード / 点群偏差 / 流れと回転のアニメーション
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/OrbitControls.js';
import { S, api, emit } from './ui.js';

const cache = new Map();
export async function getMesh(type, values, key) {
  if (!cache.has(key)) {
    if (cache.size > 160) cache.delete(cache.keys().next().value);
    cache.set(key, api('/mesh', { body: { type, values }, bin: true }).catch(e => { cache.delete(key); throw e; }));
  }
  return cache.get(key);
}
// 応力表示の配色。既定は明るさが単調に変わる配色、従来の虹色も選べる
const MAPS = {
  std: [[.19, .22, .52], [.16, .42, .70], [.13, .60, .67], [.36, .75, .48], [.78, .83, .28], [.98, .70, .22], [.90, .35, .18], [.62, .08, .15]],
  rainbow: [[0, 0, 1], [0, .5, 1], [0, 1, 1], [0, 1, .5], [0, 1, 0], [.5, 1, 0], [1, 1, 0], [1, .5, 0], [1, 0, 0]],
  div: [[.10, .29, .59], [.33, .56, .87], [.72, .84, .95], [.93, .93, .93], [.96, .75, .70], [.90, .42, .38], [.65, .12, .13]],
};
export function cmap(name, t) {
  const m = MAPS[name] || MAPS.std, x = Math.min(Math.max(t, 0), 1) * (m.length - 1), i = Math.min(Math.floor(x), m.length - 2), f = x - i;
  return [0, 1, 2].map(k => m[i][k] + (m[i + 1][k] - m[i][k]) * f);
}
export const cssMap = (n, bands) => { const o = [], N = bands || 24; for (let i = 0; i < N; i++) { const c = cmap(n, bands ? (i + .5) / N : i / (N - 1)).map(q => Math.round(q * 255)); if (bands) o.push(`rgb(${c}) ${i / N * 100}% ${(i + 1) / N * 100}%`); else o.push(`rgb(${c})`); } return `linear-gradient(to top,${o.join(',')})`; };

let dt; const dotTex = () => { if (!dt) { const c = document.createElement('canvas'); c.width = c.height = 32; const g = c.getContext('2d'); g.fillStyle = '#fff'; g.beginPath(); g.arc(16, 16, 14, 0, 7); g.fill(); dt = new THREE.CanvasTexture(c); } return dt; };
export class View3D {
  constructor(el) {
    this.el = el;
    this.r = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.r.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.r.localClippingEnabled = true;
    this.r.outputColorSpace = THREE.SRGBColorSpace;
    el.append(this.r.domElement);
    this.scene = new THREE.Scene();
    this.cam = new THREE.PerspectiveCamera(32, 1, 5, 60000);
    this.cam.up.set(0, 0, 1);
    this.ctl = new OrbitControls(this.cam, this.r.domElement);
    this.ctl.enableDamping = false; this.ctl.zoomToCursor = true;
    this.ctl.addEventListener('change', () => this.draw()); this.ctl.addEventListener('start', () => { this.touched = true; });
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8a94a0, 1.6));
    this.key = new THREE.DirectionalLight(0xffffff, 1.9); this.cam.add(this.key); this.key.position.set(.5, .8, 1); this.scene.add(this.cam);
    this.root = new THREE.Group(); this.scene.add(this.root);
    this.fx = new THREE.Group(); this.scene.add(this.fx);
    this.mark = new THREE.Group(); this.scene.add(this.mark);
    this.plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0); this.clip = null; this.edges = true; this.items = new Map(); this.token = 0;
    this.sel = new Set(); this.ray = new THREE.Raycaster(); this.mode = null;
    new ResizeObserver(() => this.size()).observe(el); this.size();
    let d = null;
    this.r.domElement.addEventListener('pointerdown', e => { d = [e.clientX, e.clientY]; });
    this.r.domElement.addEventListener('pointerup', e => { if (d && Math.hypot(e.clientX - d[0], e.clientY - d[1]) < 4 && e.button === 0) this.click(e); d = null; });
    this.r.domElement.addEventListener('dblclick', () => { const q = this.hit; if (q) { this.ctl.target.copy(q.point); this.ctl.update(); this.draw(); } });
  }
  split(on) { const c = !!this.sp !== !!on; this.sp = on; this.r.domElement.style.marginLeft = on ? '50%' : ''; this.size(); if (c) this.fit('iso'); }
  size() { const w = Math.floor(this.el.clientWidth * (this.sp ? .5 : 1)), h = this.el.clientHeight; if (!w || !h) return; this.r.setSize(w, h); this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); this.draw(); }
  draw() { if (this.q) return; this.q = requestAnimationFrame(() => { this.q = 0; this.r.render(this.scene, this.cam); }); }
  clear() { this.stop(); for (const g of [this.root, this.fx, this.mark]) { g.traverse(o => { if (o.geometry && !o.userData.keep) o.geometry.dispose(); if (o.material) [o.material].flat().forEach(m => m.dispose()); }); g.clear(); } this.items.clear(); this.sel.clear(); this.fem = null; this.mode = null; }
  mat(color, o = {}) { const c = this.clip ? [this.plane] : []; return new THREE.MeshStandardMaterial({ color, metalness: .15, roughness: .62, side: THREE.DoubleSide, clippingPlanes: c, ...o }); }
  geo(m) {
    if (!m.g) {
      const g = m.g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(m.v, 3)); g.setAttribute('normal', new THREE.BufferAttribute(m.n, 3)); g.setIndex(new THREE.BufferAttribute(new Uint32Array(m.t), 1)); g.computeBoundingBox(); g.computeBoundingSphere();
      m.ge = new THREE.BufferGeometry(); m.ge.setAttribute('position', new THREE.BufferAttribute(m.e, 3));
    }
    return m;
  }
  add(iid, m, color, M, o = {}) {
    this.geo(m);
    const g = new THREE.Group(), a = new THREE.Mesh(m.g, this.mat(color, o)), e = new THREE.LineSegments(m.ge, new THREE.LineBasicMaterial({ color: 0x27313d, transparent: true, opacity: .55, clippingPlanes: this.clip ? [this.plane] : [] }));
    a.userData = { iid, m, keep: true }; e.userData.keep = true; e.name = 'edge'; e.visible = this.edges; g.add(a, e);
    if (M) { g.matrixAutoUpdate = false; g.matrix.fromArray(M); g.userData.M = g.matrix.clone(); }
    this.root.add(g); this.items.set(iid, { g, a, e, m, color }); return g;
  }
  /* ユニット全体。形状が変わった部品だけ読み直す */
  async unit(p, on) {
    const t = ++this.token, first = this.mode !== 'unit';
    if (first) { this.clear(); this.mode = 'unit'; this.touched = false; }
    const ids = new Set(p.parts.map(q => q.iid));
    for (const [i, x] of this.items) if (!ids.has(i)) { this.root.remove(x.g); this.items.delete(i); }
    let n = 0, err = 0; on?.(0, p.parts.length);
    await Promise.all(p.parts.map(async q => {
      const old = this.items.get(q.iid);
      if (!old || old.key !== q.key) {
        let m; try { m = await getMesh(q.type, p.V[q.iid], q.key); } catch { err++; if (t === this.token) on?.(++n, p.parts.length); return; }
        if (t !== this.token) return;
        const o2 = this.items.get(q.iid); if (o2) this.root.remove(o2.g);
        this.add(q.iid, m, q.color, q.matrix); this.items.get(q.iid).key = q.key;
        if (first && !this.touched) this.fit('iso');
      } else { old.g.matrix.fromArray(q.matrix); old.g.userData.M = old.g.matrix.clone(); }
      on?.(++n, p.parts.length); this.style(); this.draw();
    }));
    if (t !== this.token) return;
    if (first && !this.touched) this.fit('iso'); this.style(); on?.(-1, err);
  }
  async part(q, V, keep) {
    this.idle?.(); const t = ++this.token, m = await getMesh(q.type, V, q.key); if (t !== this.token) return;
    const was = this.mode === 'part:' + q.iid; this.clear(); this.mode = 'part:' + q.iid; this.add(q.iid, m, q.color, null); this.style(); if (!was && !keep) this.fit('iso'); this.draw(); return m;
  }
  style() {
    const xr = this.xray, s = S.sel;
    for (const [i, x] of this.items) {
      const hid = this.mode === 'unit' && S.hidden.has(i); x.g.visible = !hid;
      const gh = this.mode === 'unit' && (xr && ['casing', 'cover_d', 'cover_s', 'vol1', 'vol2', 'gear', 'frame', 'cyl1', 'cyl2', 'dp1', 'dp2', 'head1', 'head2'].includes(i));
      x.a.material.transparent = gh; x.a.material.opacity = gh ? .2 : 1; x.a.material.depthWrite = !gh; x.a.material.needsUpdate = true;
      x.a.material.emissive.set(this.mode === 'unit' && i === s ? 0x1f5fa8 : 0); x.a.material.emissiveIntensity = .5; x.e.visible = this.edges;
      const c = this.clip ? [this.plane] : []; x.a.material.clippingPlanes = c; x.e.material.clippingPlanes = c;
    }
    this.paintSel(); this.draw();
  }
  box() { const b = new THREE.Box3(); for (const x of this.items.values()) if (x.g.visible) { const q = x.m.g ? x.m.g.boundingBox.clone() : new THREE.Box3().setFromObject(x.g); if (x.m.g && x.g.userData.M) q.applyMatrix4(x.g.userData.M); b.union(q); } return b; }
  fit(d) {
    const b = this.box(); if (b.isEmpty()) return; const c = b.getCenter(new THREE.Vector3()), r = b.getSize(new THREE.Vector3()).length() / 2;
    const D = { iso: [.75, -1.15, .72], front: [0, -1, 0], back: [0, 1, 0], top: [0, -.0001, 1], right: [1, 0, 0], left: [-1, 0, 0] }[d];
    const v = D ? new THREE.Vector3(...D).normalize() : this.cam.position.clone().sub(this.ctl.target).normalize(), k = r / Math.sin(Math.min(16, Math.atan(Math.tan(16 * Math.PI / 180) * this.cam.aspect) * 180 / Math.PI) * Math.PI / 180) * .98;
    this.ctl.target.copy(c); this.cam.position.copy(c).addScaledVector(v, k); this.cam.near = Math.max(k / 200, .5); this.cam.far = k * 12; this.cam.updateProjectionMatrix(); this.ctl.update(); this.R = r; this.C = c; this.draw();
  }
  setClip(ax, f) {
    this.clip = ax; if (ax) { const b = this.box(), k = 'xyz'.indexOf(ax), n = [0, 0, 0]; n[k] = ax === 'y' ? 1 : -1; const a = b.min.getComponent(k), z = b.max.getComponent(k), p = a + (z - a) * f; this.plane.normal.set(...n); this.plane.constant = -n[k] * p; }
    this.style(); if (this.fem) { this.fem.mat.clippingPlanes = ax ? [this.plane] : []; this.fem.mat.needsUpdate = true; } this.draw();
  }
  cast(e) {
    const b = this.r.domElement.getBoundingClientRect(); this.ray.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), this.cam);
    const o = this.fem ? [this.fem.mesh] : [...this.items.values()].filter(x => x.g.visible && x.a.material.opacity === 1).map(x => x.a);
    return this.ray.intersectObjects(o, false).find(q => !this.clip || this.plane.distanceToPoint(q.point) >= -1e-3);
  }
  click(e) {
    const q = this.hit = this.cast(e);
    if (this.fem) { this.onprobe?.(q); return; }
    if (this.mode === 'unit') { emit('pick', q?.object.userData.iid || null); return; }
    if (!q) return;
    if (this.onpoint) { const m = q.object.userData.m; let p = q.point.clone(); if (!e.altKey) p = this.snap(m, p, e) || p; this.onpoint(p.toArray()); return; }
    if (this.pickFaces) { const f = q.object.userData.m.f[q.faceIndex]; this.sel.has(f) ? this.sel.delete(f) : this.sel.add(f); this.paintSel(); this.onfaces?.([...this.sel]); }
  }
  // エッジ端点・エッジ上の近い点へ寄せる（画面上 14px 以内）
  snap(m, p, ev) {
    const b = this.r.domElement.getBoundingClientRect(), v = new THREE.Vector3(), E = m.e; let bd = 14, bp = null; const T = p.distanceTo(this.cam.position) * .06;
    for (let i = 0; i < E.length; i += 3) {
      if (Math.abs(E[i] - p.x) + Math.abs(E[i + 1] - p.y) + Math.abs(E[i + 2] - p.z) > T * 2) continue;
      v.set(E[i], E[i + 1], E[i + 2]).project(this.cam); const d = Math.hypot((v.x + 1) / 2 * b.width - (ev.clientX - b.left), (1 - v.y) / 2 * b.height - (ev.clientY - b.top)); if (d < bd) { bd = d; bp = i; }
    }
    return bp == null ? null : new THREE.Vector3(E[bp], E[bp + 1], E[bp + 2]);
  }
  paintSel() {
    this.selM?.geometry.dispose(); if (this.selM) this.mark.remove(this.selM); this.selM = null;
    const x = this.items.values().next().value; if (!x || !this.mode?.startsWith('part')) return;
    const L = [[this.sel, 0xf28c28], ...(this.groups || [])].filter(q => q[0].size); if (!L.length) { this.draw(); return; }
    const I = [], C = [], c = new THREE.Color(), m = x.m;
    for (let i = 0; i < m.f.length; i++) { const g = L.find(q => q[0].has(m.f[i])); if (!g) continue; c.set(g[1]); for (let k = 0; k < 3; k++) { const j = m.t[i * 3 + k] * 3; I.push(m.v[j], m.v[j + 1], m.v[j + 2]); C.push(c.r, c.g, c.b); } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(I, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    this.selM = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, transparent: true, opacity: .8 })); this.mark.add(this.selM); this.draw();
  }
  points(L) { // 対応点の番号表示
    for (const o of [...this.mark.children]) if (o.userData.pt) this.mark.remove(o);
    L.forEach((p, i) => { const c = document.createElement('canvas'); c.width = c.height = 64; const g = c.getContext('2d'); g.fillStyle = '#d9480f'; g.beginPath(); g.arc(32, 32, 26, 0, 7); g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 4; g.stroke(); g.fillStyle = '#fff'; g.font = 'bold 32px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(i + 1, 32, 34); const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false, sizeAttenuation: false })); s.scale.set(.036, .036, 1); s.position.set(...p); s.userData.pt = 1; this.mark.add(s); }); this.draw();
  }
  /* 応力・変位・固有モード */
  showFem(d, o) {
    const nw = !this.fem || this.fem.d !== d;
    if (nw) {
      this.idle?.(); this.token++; this.clear(); this.mode = 'fem';
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(d.X.slice(), 3)); g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(d.X.length), 3)); g.setIndex(new THREE.BufferAttribute(new Uint32Array(d.T), 1)); g.computeVertexNormals();
      const mat = new THREE.MeshStandardMaterial({ vertexColors: true, metalness: 0, roughness: .8, side: THREE.DoubleSide, clippingPlanes: this.clip ? [this.plane] : [] }), mesh = new THREE.Mesh(g, mat);
      this.root.add(mesh); this.fem = { d, mesh, mat, g }; g.computeBoundingBox(); this.items.set('fem', { g: mesh, a: mesh, e: { visible: 0, material: {} }, m: { g } });
      const w = new THREE.LineSegments(new THREE.WireframeGeometry(g), new THREE.LineBasicMaterial({ color: 0x20303f, transparent: true, opacity: .16 })); w.visible = false; mesh.add(w); this.fem.wire = w;
      if (this.keepCam !== o.id) this.fit('iso'); this.keepCam = o.id;
    }
    this.fem.o = o; this.recolor(); this.deform(1); this.stop(); if (o.anim) { const t0 = performance.now(), f = () => { this.raf = requestAnimationFrame(f); this.deform(Math.sin((performance.now() - t0) / 1000 * Math.PI)); }; f(); }
  }
  field() { const { d, o } = this.fem, n = d.X.length / 3; if (o.field === 'mode' || o.field === 'u') { const b = o.field === 'mode' ? o.mode * n * 3 : 0, A = o.field === 'mode' ? d.modes : d.u, r = new Float32Array(n); for (let i = 0; i < n; i++) r[i] = Math.hypot(A[b + i * 3], A[b + i * 3 + 1], A[b + i * 3 + 2]); return r; } return d[o.field]; }
  recolor() {
    const { o, g } = this.fem, F = this.fem.F = this.field(), c = g.attributes.color, col = new THREE.Color(), lo = o.lo, hi = o.hi; const nb = o.bands;
    for (let i = 0; i < F.length; i++) { let t = (F[i] - lo) / (hi - lo || 1); if (nb) t = (Math.min(Math.floor(Math.min(Math.max(t, 0), .99999) * nb), nb - 1) + .5) / nb; const q = o.cond ? [.72, .76, .8] : cmap(o.map, t); col.setRGB(...q, THREE.SRGBColorSpace); c.setXYZ(i, col.r, col.g, col.b); } c.needsUpdate = true;
    this.fem.wire.visible = !!o.wire;
    if (o.cond) { const T = this.fem.d.T, tg = this.fem.d.tag, K = [null, [.12, .37, .66], [.95, .5, .12], [.65, .2, .62]]; for (let i = 0; i < tg.length; i++) if (tg[i]) { col.setRGB(...K[tg[i]], THREE.SRGBColorSpace); for (let k = 0; k < 3; k++) c.setXYZ(T[i * 3 + k], col.r, col.g, col.b); } }
  }
  deform(s) { const { d, o, g } = this.fem, P = g.attributes.position.array, n = P.length, U = o.field === 'mode' ? d.modes : d.u, b = o.field === 'mode' ? o.mode * n : 0, k = (o.scale || 0) * s; for (let i = 0; i < n; i++) P[i] = d.X[i] + (U ? U[b + i] * k : 0); g.attributes.position.needsUpdate = true; if (k) g.computeVertexNormals(); this.draw(); }
  /* 点群の偏差 */
  showCloud(d, o) {
    this.idle?.(); this.token++; this.clear(); this.mode = 'cloud'; const lim = o.lim;
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(d.v, 3)); g.setAttribute('normal', new THREE.BufferAttribute(d.n, 3)); g.setIndex(new THREE.BufferAttribute(new Uint32Array(d.t), 1)); const C = new Float32Array(d.v.length), col = new THREE.Color();
    for (let i = 0; i < d.dev.length; i++) { const q = d.dev[i] > 1e8 ? [.62, .64, .67] : cmap('div', d.dev[i] / lim / 2 + .5); col.setRGB(...q, THREE.SRGBColorSpace); C.set([col.r, col.g, col.b], i * 3); }
    g.setAttribute('color', new THREE.BufferAttribute(C, 3)); g.computeBoundingBox(); const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .8, side: THREE.DoubleSide, clippingPlanes: this.clip ? [this.plane] : [] })); m.visible = o.surf; this.root.add(m); this.items.set('c', { g: m, a: m, e: { visible: 0, material: {} }, m: { g } });
    if (o.pts) { const q = new THREE.BufferGeometry(), D = new Float32Array(d.pts.length); q.setAttribute('position', new THREE.BufferAttribute(d.pts, 3)); for (let i = 0; i < d.r.length; i++) { col.setRGB(...cmap('div', d.r[i] / lim / 2 + .5), THREE.SRGBColorSpace); D.set([col.r, col.g, col.b], i * 3); } q.setAttribute('color', new THREE.BufferAttribute(D, 3)); this.root.add(new THREE.Points(q, new THREE.PointsMaterial({ size: 2.2, sizeAttenuation: false, vertexColors: true, clippingPlanes: this.clip ? [this.plane] : [] }))); }
    if (this.keepCam !== o.id) { m.visible = true; this.fit('iso'); m.visible = o.surf; } this.keepCam = o.id; this.draw();
  }
  stop() { if (this.raf) cancelAnimationFrame(this.raf); this.raf = 0; }
  /* 運転アニメーション: 流れの粒子と回転・往復 */
  play(p, r) {
    this.stop(); this.fx.clear(); if (this.mode !== 'unit') return;
    const CL = { s: 0x2f7fe0, d: 0xe5532d, c: 0x12a386, x: 0xe0a020 }, paths = p.flow.map(f => { const v = f[1].map(q => new THREE.Vector3(...q)), L = [0]; for (let i = 1; i < v.length; i++) L.push(L[i - 1] + v[i].distanceTo(v[i - 1])); return { v, L, c: CL[f[2]] || 0x2f7fe0, tot: L.at(-1) }; }).filter(q => q.tot > 1);
    const N = paths.map(q => Math.max(4, Math.round(q.tot / 95))), n = N.reduce((a, b) => a + b, 0), g = new THREE.BufferGeometry(), P = new Float32Array(n * 3), C = new Float32Array(n * 3), col = new THREE.Color(); let k = 0;
    paths.forEach((q, i) => { col.set(q.c); for (let j = 0; j < N[i]; j++) C.set([col.r, col.g, col.b], 3 * k++); }); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3));
    const pt = new THREE.Points(g, new THREE.PointsMaterial({ map: dotTex(), alphaTest: .4, size: 11, sizeAttenuation: false, vertexColors: true, depthTest: false, transparent: true, opacity: .9 })); pt.renderOrder = 9; pt.frustumCulled = false; this.fx.add(pt);
    for (const q of paths) { const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(q.v), new THREE.LineBasicMaterial({ color: q.c, depthTest: false, transparent: true, opacity: .4 })); l.renderOrder = 8; this.fx.add(l); }
    const t0 = performance.now(), spin = (i, w) => { const x = this.items.get(i); if (!x) return; x.g.matrix.copy(x.g.userData.M).multiply(new THREE.Matrix4().makeRotationZ(w)); };
    const f = () => {
      this.raf = requestAnimationFrame(f); const t = (performance.now() - t0) / 1000; let k = 0;
      paths.forEach((q, i) => { for (let j = 0; j < N[i]; j++) { const s = ((j / N[i] + t * 420 / q.tot) % 1) * q.tot; let a = 1; while (a < q.L.length - 1 && q.L[a] < s) a++; const u = (s - q.L[a - 1]) / (q.L[a] - q.L[a - 1] || 1); P[k++] = q.v[a - 1].x + (q.v[a].x - q.v[a - 1].x) * u; P[k++] = q.v[a - 1].y + (q.v[a].y - q.v[a - 1].y) * u; P[k++] = q.v[a - 1].z + (q.v[a].z - q.v[a - 1].z) * u; } }); g.attributes.position.needsUpdate = true;
      const w = t * 1.6;
      if (p.kind === 'screw') { const z = p.V.male; spin('male', w); spin('female', (p.V.male.z2 % 2 ? 1 : 1) * this.femaleSign(p) * w * z.z1 / z.z2); }
      else if (p.kind === 'turbo') for (const i of ['pinion', 'imp1', 'imp2']) { const x = this.items.get(i), z = this.items.get('pinion'); if (!x || !z) continue; const a = new THREE.Vector3().setFromMatrixColumn(z.g.userData.M, 2), b = new THREE.Vector3().setFromMatrixColumn(x.g.userData.M, 2); spin(i, w * Math.sign(a.dot(b))); }
      else this.recip(p, w);
      this.r.render(this.scene, this.cam);
    }; f();
  }
  femaleSign(p) { const a = this.items.get('male'), b = this.items.get('female'); if (!a || !b) return -1; const f = m => { const e = m.elements; return Math.sign(new THREE.Matrix4().copy(m).determinant()) * e[8]; }; return -Math.sign(f(a.g.userData.M) * f(b.g.userData.M)); }
  /* スライダクランク機構。連接棒の大端はピン、小端はクロスヘッドに一致させる */
  recip(p, w) {
    const ck = this.items.get('crank'); if (!ck) return; ck.g.matrix.copy(ck.g.userData.M).multiply(new THREE.Matrix4().makeRotationZ(w));
    const e = p.V.crank.S / 2, M = ck.g.userData.M;
    for (const i of ['1', '2']) {
      const rod = this.items.get('rod' + i), xh = this.items.get('xh' + i); if (!rod || !xh) continue;
      const R0 = rod.g.userData.M, big = new THREE.Vector3().setFromMatrixPosition(R0), sm = new THREE.Vector3(p.V['rod' + i].L, 0, 0).applyMatrix4(R0);
      const c0 = new THREE.Vector3().setFromMatrixPosition(M), ax = new THREE.Vector3().setFromMatrixColumn(M, 2), z = big.clone().sub(c0).dot(ax), cen = c0.clone().addScaledVector(ax, z), pin = big.clone().sub(cen).applyAxisAngle(ax, w).add(cen);
      const xa = new THREE.Vector3().setFromMatrixColumn(this.items.get('cyl' + i).g.userData.M, 2).normalize(); if (xa.dot(sm.clone().sub(cen)) < 0) xa.negate();
      const rel = pin.clone().sub(cen), along = rel.dot(xa), perp2 = rel.lengthSq() - along * along, L = p.V['rod' + i].L, off = sm.clone().sub(cen); const s = along + Math.sqrt(Math.max(L * L - perp2, 1)), d = xa.clone().multiplyScalar(s - off.dot(xa)), T = new THREE.Matrix4().makeTranslation(d.x, d.y, d.z);
      for (const j of ['xh', 'prod', 'pis']) { const x = this.items.get(j + i); if (x) x.g.matrix.copy(T).multiply(x.g.userData.M); }
      const X = sm.clone().add(d).sub(pin).normalize(), Zr = new THREE.Vector3().setFromMatrixColumn(R0, 2), Y = new THREE.Vector3().crossVectors(Zr, X).normalize(), m = new THREE.Matrix4().makeBasis(X, Y, Zr); m.setPosition(pin); rod.g.matrix.copy(m);
    }
  }
  still() { this.stop(); this.fx.clear(); for (const x of this.items.values()) if (x.g.userData?.M) x.g.matrix.copy(x.g.userData.M); this.draw(); }
  png() { this.r.render(this.scene, this.cam); return new Promise(r => this.r.domElement.toBlob(r)); }
}
