// 閲覧版の 3D 表示: 部品の並び、断面（切り口つき）、分解、選択、応力の色付け
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';

const DIR = { iso: [.78, -1.1, .62], front: [0, -1, 0], top: [0, -.0001, 1], right: [1, 0, 0] };
const V3 = (...a) => new THREE.Vector3(...a);
// 応力の配色（本体と同じ。明るさがほぼ一方向に変わる）
const MAP = [[.19, .22, .52], [.16, .42, .70], [.13, .60, .67], [.36, .75, .48], [.78, .83, .28], [.98, .70, .22], [.90, .35, .18], [.62, .08, .15]];
export function cmap(t) { const x = Math.min(Math.max(t, 0), 1) * (MAP.length - 1), i = Math.min(Math.floor(x), MAP.length - 2), f = x - i; return [0, 1, 2].map(k => MAP[i][k] + (MAP[i + 1][k] - MAP[i][k]) * f); }

/* ---- 詰めた数値列を戻す（tools/make_viewer.py の squeeze と対） ---- */
class Cols {
  static async open(b64) {
    if (!self.DecompressionStream) throw new Error('このブラウザは古いため、形状を開けません。最新のブラウザで開いてください');
    const s = atob(b64), z = new Uint8Array(s.length); for (let i = 0; i < z.length; i++) z[i] = s.charCodeAt(i);
    return new Cols(new Uint8Array(await new Response(new Blob([z]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()));
  }
  constructor(b) { this.b = b; this.p = 0; }
  take(n) { const { b, p } = this, o = new Int32Array(n); for (let i = 0; i < n; i++) { const u = b[p + i] | b[p + n + i] << 8 | b[p + 2 * n + i] << 16; o[i] = u & 1 ? -((u + 1) >> 1) : u >> 1; } this.p += 3 * n; return o; }
  sum(n) { const o = this.take(n); for (let i = 1; i < n; i++) o[i] += o[i - 1]; return o; }
}
const total = a => { let s = 0; for (const x of a) s += x; return s; };
// 面・線の型と置き場所を読む
function shapes(c, nT, nI, tri) {
  const nv = c.take(nT), nt = tri ? c.take(nT) : null, m = total(nv), P = [c.take(m), c.take(m), c.take(m)], at = [];
  let k = 0; for (let t = 0; t < nT; t++) { at.push(k); for (const p of P) for (let i = k + 1; i < k + nv[t]; i++) p[i] += p[i - 1]; k += nv[t]; }
  return { nv, nt, P, at, I: [c.sum(nI), c.sum(nI), c.sum(nI), c.sum(nI)] };
}
function indices(c, nt) {
  const T = c.take(total(nt) * 3), at = []; let k = 0;
  for (const n of nt) { at.push(k); let m = -1; for (let i = k; i < k + n * 3; i++) { T[i] = m + 1 - T[i]; if (T[i] > m) m = T[i]; } k += n * 3; }
  return { T, at };
}
export async function decodeMesh(r) {
  const c = await Cols.open(r.d), [nT, nI, nE, nEI] = r.n, s = r.s, F = shapes(c, nT, nI, true), X = indices(c, F.nt), E = shapes(c, nE, nEI, false);
  const v = new Float32Array(r.nv * 3), t = new Uint32Array(r.nt * 3); let a = 0, b = 0;
  for (let i = 0; i < nI; i++) {
    const j = F.I[0][i], n = F.nv[j], o = F.at[j], w = X.at[j], q = F.nt[j] * 3;
    for (let k = 0; k < q; k++) t[b + k] = X.T[w + k] + a;
    for (let k = 0; k < n; k++) for (let d = 0; d < 3; d++) v[(a + k) * 3 + d] = (F.P[d][o + k] + F.I[d + 1][i]) * s;
    a += n; b += q;
  }
  const e = new Float32Array(r.ne * 6); b = 0;
  for (let i = 0; i < nEI; i++) { const j = E.I[0][i], o = E.at[j]; for (let k = 1; k < E.nv[j]; k++) for (const z of [k - 1, k]) for (let d = 0; d < 3; d++) e[b++] = (E.P[d][o + z] + E.I[d + 1][i]) * s; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(v, 3)); g.setIndex(new THREE.BufferAttribute(t, 1)); g.computeVertexNormals(); g.computeBoundingBox(); g.computeBoundingSphere();
  const l = new THREE.BufferGeometry(); l.setAttribute('position', new THREE.BufferAttribute(e, 3)); l.computeBoundingSphere();
  return { g, l };
}
export async function decodeFem(r) {
  const c = await Cols.open(r.d), n = r.nv, X = new Float32Array(n * 3), U = new Float32Array(n * 3), F = new Float32Array(n);
  for (let d = 0; d < 3; d++) { const q = c.sum(n); for (let i = 0; i < n; i++) X[i * 3 + d] = q[i] * r.s + r.o[d]; }
  { const q = c.sum(n); for (let i = 0; i < n; i++) F[i] = q[i] * r.vm; }
  for (let d = 0; d < 3; d++) { const q = c.sum(n); for (let i = 0; i < n; i++) U[i * 3 + d] = q[i] * r.us; }
  return { X, U, vm: F, T: new Uint32Array(indices(c, [r.nt]).T) };
}

/* ---- 表示 ---- */
export class View3D {
  constructor(el) {
    this.el = el; this.items = new Map(); this.clip = null; this.edges = true; this.show = 'all'; this.off = new Set(); this.sel = null; this.ex = 0; this.box = null;
    const r = this.r = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    r.setPixelRatio(Math.min(devicePixelRatio, 2)); r.localClippingEnabled = true; r.shadowMap.enabled = true; r.shadowMap.type = THREE.PCFShadowMap; r.shadowMap.autoUpdate = false;
    r.domElement.setAttribute('aria-label', '3D 表示。ドラッグで回転、2 本指または右ドラッグで移動、ホイールかつまむ操作で拡大'); r.domElement.tabIndex = 0; el.prepend(r.domElement);
    this.scene = new THREE.Scene(); this.cam = new THREE.PerspectiveCamera(26, 1, 5, 60000); this.cam.up.set(0, 0, 1); this.scene.add(this.cam);
    this.ctl = new OrbitControls(this.cam, r.domElement); this.ctl.zoomToCursor = true; this.ctl.addEventListener('change', () => this.draw()); this.ctl.addEventListener('start', () => { this.touched = true; });
    this.scene.environment = this.sky(); this.scene.environmentRotation.set(Math.PI / 2, 0, 0); this.scene.environmentIntensity = .62;
    this.sun = new THREE.DirectionalLight(0xffffff, 1.9); this.sun.castShadow = true; this.sun.shadow.mapSize.set(2048, 2048); this.sun.shadow.radius = 5; this.scene.add(this.sun, this.sun.target);
    this.head = new THREE.DirectionalLight(0xffffff, .55); this.head.position.set(-.4, .3, 1); this.cam.add(this.head);
    this.root = new THREE.Group(); this.femRoot = new THREE.Group(); this.femRoot.visible = false; this.scene.add(this.root, this.femRoot);
    this.floor = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: .26 })); this.floor.receiveShadow = true; this.floor.visible = false; this.scene.add(this.floor);
    this.plane = new THREE.Plane(V3(0, 1, 0), 0);
    this.rt = new THREE.WebGLRenderTarget(1, 1); this.ray = new THREE.Raycaster();
    this.ro = new ResizeObserver(() => this.size()); this.ro.observe(el); this.size(); this.events();
  }
  // 金属の映り込み用の簡単な部屋
  sky() {
    const s = new THREE.Scene(), add = (w, h, d, x, y, z, c, k) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(x, y, z); s.add(m); };
    add(20, 20, 20, 0, 0, 0, 0x9da1a6, .55); add(12, .2, 12, 0, 9.5, 0, 0xffffff, 3.2); add(.2, 7, 14, -9.5, 2, 0, 0xffffff, 1.5); add(14, 7, .2, 0, 2, 9.5, 0xffffff, 1.1); add(20, .2, 20, 0, -9.6, 0, 0x55585c, .5);
    const p = new THREE.PMREMGenerator(this.r), t = p.fromScene(s, .05).texture; p.dispose(); return t;
  }
  size() { const w = this.el.clientWidth, h = this.el.clientHeight; if (!w || !h) return; const c = this.cam.aspect; this.r.setSize(w, h); this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); if (!this.touched && this.dir && Math.abs(c - w / h) > 1e-3) this.fit(this.dir); this.draw(); }
  draw() { if (!this.q) this.q = requestAnimationFrame(() => { this.q = 0; this.r.render(this.scene, this.cam); }); }
  shade() { this.r.shadowMap.needsUpdate = true; this.draw(); }
  material(color) {
    const m = new THREE.MeshStandardMaterial({ color, metalness: .32, roughness: .5, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, envMapIntensity: 1 });
    const c = new THREE.Color(color).lerp(new THREE.Color(0xffffff), .12), q = c.getRGB({}, THREE.SRGBColorSpace), k = { value: V3(q.r, q.g, q.b) };
    // 切り口: 閉じた形では、裏面が最初に見えるのは切断面から中を見た時だけなので、裏面を斜線で塗ると切り口になる
    m.onBeforeCompile = s => {
      s.uniforms.uCut = k;
      s.fragmentShader = 'uniform vec3 uCut;\n' + s.fragmentShader.replace('#include <dithering_fragment>', `#include <dithering_fragment>
#if NUM_CLIPPING_PLANES > 0
  if (!gl_FrontFacing) {
    float h = step(0.82, fract((gl_FragCoord.x + gl_FragCoord.y) / 11.0));
    gl_FragColor.rgb = mix(uCut, uCut * 0.45, h);
  }
#endif`);
    };
    m.customProgramCacheKey = () => 'cut'; return m;
  }
  clear() {
    this.root.clear(); for (const x of this.items.values()) { x.a.geometry.dispose(); x.e.geometry.dispose(); x.a.material.dispose(); x.e.material.dispose(); x.id.dispose(); }
    this.items.clear(); this.sel = null; this.ex = 0; this.dir = null; this.touched = false; this.floor.visible = false; this.draw();
  }
  add(p, m) {
    const g = new THREE.Group(), a = new THREE.Mesh(m.g, this.material(p.col)), e = new THREE.LineSegments(m.l, new THREE.LineBasicMaterial({ color: 0x15181c, transparent: true, opacity: .5 }));
    a.castShadow = a.receiveShadow = true; g.add(a, e); g.matrixAutoUpdate = false; this.root.add(g);
    const n = this.items.size + 1, x = { p, g, a, e, M: new THREE.Matrix4().fromArray(p.M), ex: V3(...p.ex), id: new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }), n };
    x.id.color.setRGB((n >> 8 & 255) / 255, (n & 255) / 255, 1); this.items.set(p.i, x); this.place(x);
  }
  place(x) { x.g.matrix.copy(x.M); const v = x.ex, e = x.g.matrix.elements; e[12] += v.x * this.ex; e[13] += v.y * this.ex; e[14] += v.z * this.ex; x.g.matrixWorldNeedsUpdate = true; }
  explode(f) { this.ex = f; for (const x of this.items.values()) this.place(x); this.ground(); this.shade(); }
  vis(x) { return this.show === 'solo' && this.sel ? x.p.i === this.sel : !this.off.has(x.p.c); }
  style() {
    const cl = this.clip ? [this.plane] : null;
    for (const x of this.items.values()) {
      const on = x.p.i === this.sel, gh = this.show === 'ghost' && this.sel && !on, m = x.a.material;
      x.g.visible = this.vis(x); m.transparent = gh; m.opacity = gh ? .1 : 1; m.depthWrite = !gh; m.clippingPlanes = cl; m.emissive.set(on ? 0xd8480c : 0); m.emissiveIntensity = on ? .62 : 0;
      x.a.castShadow = !gh; x.e.visible = this.edges; x.e.material.opacity = gh ? .1 : on ? .85 : .5; x.e.material.clippingPlanes = cl; m.needsUpdate = x.e.material.needsUpdate = true;
    }
    if (this.femMesh) { this.femMesh.material.clippingPlanes = cl; this.femMesh.material.needsUpdate = true; }
    this.ground(); this.shade();
  }
  corners() { // 表示中の部品の外形の角
    const o = [], put = (b, M, e) => { for (let i = 0; i < 8; i++) { const v = V3(i & 1 ? b.max.x : b.min.x, i & 2 ? b.max.y : b.min.y, i & 4 ? b.max.z : b.min.z); if (M) v.applyMatrix4(M); if (e) v.addScaledVector(e, this.ex); o.push(v); } };
    if (this.femMesh && this.femRoot.visible) put(this.femMesh.geometry.boundingBox); else { let n = 0; for (const x of this.items.values()) if (this.vis(x)) { put(x.a.geometry.boundingBox, x.M, x.ex); n++; } if (this.box && !this.loaded) put(this.box); }
    return o;
  }
  ground() {
    const b = new THREE.Box3().setFromPoints(this.corners()), on = !b.isEmpty() && this.show !== 'solo' && !this.femRoot.visible; this.floor.visible = on; if (b.isEmpty()) return;
    const c = b.getCenter(V3()), R = b.getSize(V3()).length() / 2, s = this.sun.shadow.camera; this.floor.position.set(c.x, c.y, b.min.z - 2); this.floor.scale.set(R * 6, R * 6, 1);
    this.sun.target.position.copy(c); this.sun.position.copy(c).add(V3(-.55, -.6, 1.25).multiplyScalar(R * 2)); s.left = s.bottom = -R * 1.05; s.right = s.top = R * 1.05; s.near = R * .3; s.far = R * 6; s.updateProjectionMatrix(); this.sun.shadow.bias = -.0004; this.sun.shadow.normalBias = R / 1024 * 1.6;
    if (this.clip) this.cutAt();
  }
  /* d: 標準ビュー名、または今の向きのまま。表示中の部品が画面いっぱいに入る距離を求める */
  fit(d) {
    const P = this.corners(); if (!P.length) return; if (d) { this.dir = d; this.touched = false; }
    const v = d ? V3(...DIR[d]).normalize() : this.cam.position.clone().sub(this.ctl.target).normalize(), r = V3().crossVectors(Math.abs(v.z) > .999 ? V3(0, 1, 0) : V3(0, 0, 1), v).normalize(), u = V3().crossVectors(v, r);
    const c = new THREE.Box3().setFromPoints(P).getCenter(V3()), ty = Math.tan(this.cam.fov * Math.PI / 360) * .93, tx = ty * this.cam.aspect; let D = 0;
    for (let k = 0; k < 5; k++) {
      let a = [1e9, -1e9, 1e9, -1e9]; D = 0; const Q = P.map(p => { const q = p.clone().sub(c); return [q.dot(r), q.dot(u), q.dot(v)]; });
      for (const [x, y, z] of Q) D = Math.max(D, z + Math.abs(x) / tx, z + Math.abs(y) / ty);
      for (const [x, y, z] of Q) { const w = D - z; a = [Math.min(a[0], x / w), Math.max(a[1], x / w), Math.min(a[2], y / w), Math.max(a[3], y / w)]; }
      c.addScaledVector(r, (a[0] + a[1]) / 2 * D).addScaledVector(u, (a[2] + a[3]) / 2 * D);
    }
    this.ctl.target.copy(c); this.cam.position.copy(c).addScaledVector(v, D); this.cam.near = Math.max(D / 100, .5); this.cam.far = D * 10; this.cam.updateProjectionMatrix(); this.ctl.update(); this.draw();
  }
  /* 断面: { ax: 'x'|'y'|'z', f: 0〜1, flip } または null */
  cut(o) { const c = !!this.clip !== !!o; this.clip = o; if (o) this.cutAt(); c ? this.style() : this.draw(); }
  cutAt() { const { ax, f, flip } = this.clip, k = 'xyz'.indexOf(ax), b = new THREE.Box3().setFromPoints(this.corners()), p = b.min.getComponent(k) + b.getSize(V3()).getComponent(k) * f, s = (ax === 'y' ? 1 : -1) * (flip ? -1 : 1), n = V3(); n.setComponent(k, s); this.plane.set(n, -s * p); this.clip.at = p; }
  events() {
    const c = this.r.domElement; let d = null, t = 0;
    c.addEventListener('pointerdown', e => { d = [e.clientX, e.clientY, performance.now()]; this.onhover?.(null); });
    c.addEventListener('pointerup', e => { if (d && Math.hypot(e.clientX - d[0], e.clientY - d[1]) < 6 && performance.now() - d[2] < 600 && e.button === 0) { if (this.femRoot.visible) this.probe(e); else this.onpick?.(this.pick(e)); } d = null; });
    c.addEventListener('pointermove', e => { if (e.pointerType !== 'mouse' || e.buttons || this.femRoot.visible || performance.now() - t < (this.slow || 60)) return; const a = performance.now(); const i = this.pick(e); t = performance.now(); this.slow = Math.min(Math.max((t - a) * 5, 60), 2000); this.onhover?.(i, e.offsetX, e.offsetY); });
    c.addEventListener('pointerleave', () => this.onhover?.(null));
    c.addEventListener('webglcontextlost', e => { e.preventDefault(); this.onlost?.(); });
  }
  // 部品番号を色にして 1 画素だけ描き、触った部品を求める（断面・非表示もそのまま効く）
  pick(e) {
    const b = this.r.domElement.getBoundingClientRect(), r = this.r, buf = new Uint8Array(4), f = this.floor.visible, X = [...this.items.values()].filter(x => x.g.visible && !(x.a.material.transparent)), H = [...this.items.values()].filter(x => x.g.visible && x.a.material.transparent);
    this.cam.setViewOffset(b.width, b.height, e.clientX - b.left, e.clientY - b.top, 1, 1); this.floor.visible = false; for (const x of H) x.g.visible = false;
    for (const x of X) { x.m = x.a.material; x.id.clippingPlanes = x.m.clippingPlanes; x.a.material = x.id; x.e.visible = false; }
    r.setRenderTarget(this.rt); r.setClearColor(0, 0); r.clear(); r.render(this.scene, this.cam); r.readRenderTargetPixels(this.rt, 0, 0, 1, 1, buf); r.setRenderTarget(null);
    for (const x of X) { x.a.material = x.m; x.e.visible = this.edges; } for (const x of H) x.g.visible = true; this.floor.visible = f; this.cam.clearViewOffset(); this.draw();
    const n = buf[2] > 200 ? buf[0] * 256 + buf[1] : 0; for (const x of this.items.values()) if (x.n === n) return x.p.i; return null;
  }
  /* ---- 応力 ---- */
  fem(on, d) {
    if (!on) { if (this.femRoot.visible) { this.femRoot.visible = false; this.root.visible = true; if (this.keep) { this.cam.position.copy(this.keep[0]); this.ctl.target.copy(this.keep[1]); this.cam.near = this.keep[2]; this.cam.far = this.keep[3]; this.cam.updateProjectionMatrix(); this.ctl.update(); } this.keep = null; this.style(); } return; }
    if (!this.femRoot.visible) this.keep = [this.cam.position.clone(), this.ctl.target.clone(), this.cam.near, this.cam.far];
    this.root.visible = false; this.femRoot.visible = true; if (this.femD === d) { this.ground(); this.draw(); return; }
    if (this.femMesh) { this.femRoot.clear(); this.femMesh.geometry.dispose(); this.femMesh.material.dispose(); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(d.X.slice(), 3)); g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(d.X.length), 3)); g.setIndex(new THREE.BufferAttribute(d.T, 1)); g.computeVertexNormals(); g.computeBoundingBox(); g.computeBoundingSphere();
    const m = this.material(0xb9bdc2); m.vertexColors = true; m.color.set(0xffffff); m.metalness = 0; m.roughness = .75; this.femMesh = new THREE.Mesh(g, m); this.femRoot.add(this.femMesh); this.femD = d; this.style(); this.fit('iso');
  }
  paint(field, hi, k) {
    const d = this.femD, g = this.femMesh.geometry, C = g.attributes.color, P = g.attributes.position.array, c = new THREE.Color(), n = d.vm.length; this.F = field === 'u' ? Float32Array.from({ length: n }, (_, i) => Math.hypot(d.U[i * 3], d.U[i * 3 + 1], d.U[i * 3 + 2])) : d.vm;
    for (let i = 0; i < n; i++) { c.setRGB(...cmap(this.F[i] / hi), THREE.SRGBColorSpace); C.setXYZ(i, c.r, c.g, c.b); } for (let i = 0; i < P.length; i++) P[i] = d.X[i] + d.U[i] * k;
    C.needsUpdate = g.attributes.position.needsUpdate = true; g.computeVertexNormals(); g.computeBoundingSphere(); this.draw();
  }
  probe(e) {
    const b = this.r.domElement.getBoundingClientRect(); this.ray.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), this.cam);
    const q = this.ray.intersectObject(this.femMesh, false).find(h => !this.clip || this.plane.distanceToPoint(h.point) >= 0); if (!q) { this.onprobe?.(null); return; }
    const P = this.femMesh.geometry.attributes.position.array, I = [q.face.a, q.face.b, q.face.c], w = I.map(i => 1 / (Math.hypot(P[i * 3] - q.point.x, P[i * 3 + 1] - q.point.y, P[i * 3 + 2] - q.point.z) + 1e-6)), s = w[0] + w[1] + w[2];
    this.onprobe?.(I.reduce((a, i, k) => a + this.F[i] * w[k], 0) / s, e.offsetX, e.offsetY);
  }
}
