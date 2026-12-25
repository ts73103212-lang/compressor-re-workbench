// 3D 表示: ユニット / 部品単体 / 応力コンター / 固有モード / 点群偏差 / 流れと回転のアニメーション
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/OrbitControls.js';
import { S, api, emit } from './ui.js';

const cache = new Map();
export async function getMesh(type, values, key) {
  if (!cache.has(key)) {
    if (cache.size > 360) { const [k, o] = cache.entries().next().value; cache.delete(k); o.then(m => { m.g?.dispose(); m.ge?.dispose(); }).catch(() => {}); }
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

// 材質の分類。[名称, 色分け表示の色, 金属感, 粗さ, 材質名の型]
export const MATG = [['ガスケット', '#e08a1e', 0, .85, /うず巻|黒鉛|ジョイント|ゴム|PTFE|非石綿/], ['ケーブル・樹脂', '#3a3f45', 0, .8, /ケーブル|樹脂|PVC|導線/], ['銅合金', '#c9a13b', .75, .32, /黄銅|青銅|^C\d{4}|CAC|銅/], ['ステンレス', '#8fc3d9', .8, .3, /^SUS|^SCS/], ['アルミ合金', '#b9a6e0', .55, .42, /^ADC|^AC\d|^A\d{4}|アルミ/], ['鋳鉄・鋳鋼', '#4f7cac', .2, .66, /^FC|^SCPH|^SC\d|^SCW/], ['鍛鋼・合金鋼（軸・ボルト）', '#a4583f', .6, .38, /^SCM|^SF|^SNCM|^S\d\dC/], ['炭素鋼（板・管）', '#7f9a86', .3, .52, /./]];
export const matg = m => MATG.find(q => q[4].test(m || ''));
// 3D 上の印: 丸の番号、文字の札、点
function badge(t, p, col) {
  const c = document.createElement('canvas'), g = c.getContext('2d'), s = t == null ? '' : String(t), long = s.length > 2, F = 'bold 30px "Meiryo UI",Meiryo,"Hiragino Sans","Noto Sans JP",sans-serif'; g.font = F; const w = long ? Math.ceil(g.measureText(s).width) + 28 : 64;
  c.width = w; c.height = 64; g.fillStyle = col; g.strokeStyle = '#fff'; g.lineWidth = 4; g.beginPath(); long ? g.roundRect(3, 9, w - 6, 46, 10) : g.arc(32, 32, s ? 26 : 13, 0, 7); g.fill(); g.stroke(); g.fillStyle = '#fff'; g.font = F; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(s, w / 2, 34);
  const q = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false, sizeAttenuation: false })); q.scale.set(.036 * w / 64, .036, 1); q.position.set(...p); q.userData.pt = 1; q.renderOrder = 960; q.raycast = () => {}; return q;
}
// 配置 [位置, z軸, x軸] または 16 要素 → 行列
export function frame(q) { if (q.isMatrix4) return q.clone(); if (q.length === 16) return new THREE.Matrix4().fromArray(q); const [o, z, x] = q.map(a => new THREE.Vector3(...a)); return new THREE.Matrix4().makeBasis(x, z.clone().cross(x), z).setPosition(o); }
function wire(q) { const g = new THREE.BufferGeometry().setFromPoints(q.pts.map(p => new THREE.Vector3(...p))); g.setAttribute('color', new THREE.Float32BufferAttribute(q.pts.flatMap((_, i) => new THREE.Color(q.cols ? q.cols[i] : q.color || '#d9480f').toArray()), 3)); const l = new THREE.Line(g, new THREE.LineBasicMaterial({ vertexColors: true, depthTest: false, transparent: true })); l.renderOrder = 940; return l; }
// 太さのある折れ線（応力・温度などの色分け用）。点ごとの色を区間内で滑らかにつなぐ
function rope(q) {
  const P = [], N = [], I = [], C = [], c = new THREE.Color(), n = 12, col = i => c.set(q.cols ? q.cols[i] : q.color || '#d9480f');
  for (let k = 1; k < q.pts.length; k++) { const a = new THREE.Vector3(...q.pts[k - 1]), b = new THREE.Vector3(...q.pts[k]), d = b.clone().sub(a); if (d.length() < 1e-6) continue; d.normalize(); const u = new THREE.Vector3(...(Math.abs(d.z) < .9 ? [0, 0, 1] : [1, 0, 0])).cross(d).normalize(), v = d.clone().cross(u), o = P.length / 3; for (let i = 0; i <= n; i++) { const t = 2 * Math.PI * i / n, w = u.clone().multiplyScalar(Math.cos(t)).addScaledVector(v, Math.sin(t)); [[a, k - 1], [b, k]].forEach(([e, j]) => { P.push(e.x + w.x * q.r, e.y + w.y * q.r, e.z + w.z * q.r); N.push(w.x, w.y, w.z); col(j); C.push(c.r, c.g, c.b); }); if (i < n) { const z = o + i * 2; I.push(z, z + 2, z + 1, z + 1, z + 2, z + 3); } } }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.setIndex(I); return new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .7, metalness: 0, side: THREE.DoubleSide }));
}
// 外側を透かす対象（中に部品が入る物）と、動作が重い時に回転中だけ省く小物
const SHELL = new Set(['screw_casing', 'screw_cover', 'volute', 'gearbox', 'crankcase', 'cylinder', 'cyl_head', 'distpiece', 'vessel', 'hvessel', 'hx', 'utube', 'bottle']), TINY = new Set(['studs', 'boltset', 'bundle', 'gasket']);
// 映り込み用の簡単な周囲（上が明るい部屋）
function surround(r) {
  const s = new THREE.Scene(), g = new THREE.BoxGeometry(1, 1, 1), P = (c, k, p, z) => { const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(...p); m.scale.set(...z); s.add(m); };
  P(0xb9c3cd, .55, [0, 0, 0], [20, 20, 20]); P(0xffffff, 3.2, [0, 0, 9.5], [13, 13, .2]); P(0xffffff, 2.2, [-9.5, -5, 3], [.2, 8, 7]); P(0xffffff, 1.6, [9.5, 4, 3], [.2, 8, 6]); P(0xffffff, 1.4, [2, -9.5, 3], [9, .2, 5]); P(0x56616d, .6, [0, 0, -9.6], [19, 19, .2]);
  const G = new THREE.PMREMGenerator(r), t = G.fromScene(s, .035).texture; G.dispose(); g.dispose(); return t;
}
export class View3D {
  constructor(el) {
    this.el = el;
    this.r = new THREE.WebGLRenderer({ antialias: true, alpha: true, stencil: true, powerPreference: 'high-performance' });
    this.r.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.r.localClippingEnabled = true;
    this.r.outputColorSpace = THREE.SRGBColorSpace;
    el.append(this.r.domElement);
    this.scene = new THREE.Scene();
    this.cam = new THREE.PerspectiveCamera(32, 1, 5, 60000);
    this.cam.up.set(0, 0, 1);
    this.ctl = new OrbitControls(this.cam, this.r.domElement);
    this.ctl.enableDamping = false; this.ctl.zoomToCursor = true;
    this.ctl.addEventListener('change', () => this.draw()); this.ctl.addEventListener('start', () => { this.touched = true; this.moving = true; clearTimeout(this.lt); if (this.slow) this.lite(true); }); this.ctl.addEventListener('end', () => { this.moving = false; clearTimeout(this.lt); this.lt = setTimeout(() => this.lite(false), 220); });
    // 環境光（映り込み）＋ 固定の主光源（影あり）＋ 視点から当てる補助光
    this.scene.environment = surround(this.r); this.scene.environmentIntensity = .62;
    this.r.shadowMap.enabled = true; this.r.shadowMap.type = THREE.PCFShadowMap; this.r.shadowMap.autoUpdate = false;
    this.sun = new THREE.DirectionalLight(0xffffff, 1.5); this.sun.castShadow = true; this.sun.shadow.mapSize.set(2048, 2048); this.scene.add(this.sun, this.sun.target);
    this.key = new THREE.DirectionalLight(0xffffff, .75); this.cam.add(this.key); this.key.position.set(.5, .8, 1); this.scene.add(this.cam);
    this.floor = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ color: 0x20303f, opacity: .2 })); this.floor.receiveShadow = true; this.floor.visible = false; this.scene.add(this.floor);
    this.root = new THREE.Group(); this.scene.add(this.root);
    this.fx = new THREE.Group(); this.scene.add(this.fx);
    this.mark = new THREE.Group(); this.scene.add(this.mark);
    this.over = new THREE.Group(); this.scene.add(this.over); this.ov = {};  // 名前付きの重ね描き（overlay）
    this.caps = new THREE.Group(); this.scene.add(this.caps);              // 断面の切り口
    this.plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0); this.clip = null; this.edges = true; this.items = new Map(); this.token = 0;
    this.sel = new Set(); this.ray = new THREE.Raycaster(); this.mode = null;
    this.ro = new ResizeObserver(() => this.size()); this.ro.observe(el); this.size();
    let d = null;
    this.r.domElement.addEventListener('pointerdown', e => { d = [e.clientX, e.clientY]; });
    this.r.domElement.addEventListener('pointerup', e => { if (d && Math.hypot(e.clientX - d[0], e.clientY - d[1]) < 4 && e.button === 0) this.click(e); d = null; });
    this.r.domElement.addEventListener('dblclick', () => { const q = this.hit; if (q && !this.onplace) { this.ctl.target.copy(q.point); this.ctl.update(); this.draw(); } });
    let mv = 0; this.r.domElement.addEventListener('pointermove', e => { if (e.buttons || mv || !this.onhover) return; mv = requestAnimationFrame(() => { mv = 0; const q = this.mode === 'unit' && !this.raf ? this.cast(e) : null; this.onhover?.(q?.object.userData.iid || null, e.offsetX + this.r.domElement.offsetLeft, e.offsetY); }); });
    this.r.domElement.addEventListener('pointerleave', () => this.onhover?.(null));
  }
  dispose() { this.stop(); this.ro.disconnect(); clearTimeout(this.lt); if (this.q) cancelAnimationFrame(this.q); this.q = 1; this.token++; this.clear(); this.scene.environment?.dispose(); this.ctl.dispose(); this.r.dispose(); this.r.forceContextLoss(); this.r.domElement.remove(); }
  split(on) { const c = !!this.sp !== !!on; this.sp = on; this.r.domElement.style.marginLeft = on ? '50%' : ''; this.size(); if (c) this.fit('iso'); }
  size() { const w = Math.floor(this.el.clientWidth * (this.sp ? .5 : 1)), h = this.el.clientHeight; if (!w || !h) return; this.r.setSize(w, h); this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); this.draw(); }
  draw() { if (this.q) return; this.q = requestAnimationFrame(t => { this.q = 0; if (this.cutq) this.cut(); this.floor.visible = this.ground && this.cam.position.z > this.floor.position.z; this.r.render(this.scene, this.cam); if (this.moving) requestAnimationFrame(u => this.pace(u - t)); }); }
  // 回転が滑らかでない時は、動かしている間だけ解像度を下げ、線と小物を省く
  pace(d) { this.avg = (this.avg || 16) * .75 + Math.min(d, 400) * .25; if (this.avg > 60 && this.moving && !this.isLite) { this.slow = true; this.lite(true); } }
  lite(on) {
    if (!!on === !!this.isLite) return; this.isLite = on; this.r.setPixelRatio(on ? .6 : Math.min(devicePixelRatio, 2)); if (!on && this.avg < 25) this.slow = false; if (!on) this.avg = 16; this.style();
  }
  clear() { this.stop(); this.uncut(); this.hi = null; this.ground = false; for (const g of [this.root, this.fx, this.mark]) { g.traverse(o => { if (o.geometry && !o.userData.keep) o.geometry.dispose(); if (o.material) [o.material].flat().forEach(m => m.dispose()); }); g.clear(); } this.items.clear(); this.sel.clear(); this.fem = null; this.mode = null; }
  mat(color, o = {}) { const c = this.clip ? [this.plane] : []; return new THREE.MeshStandardMaterial({ color, metalness: .15, roughness: .62, side: THREE.DoubleSide, clippingPlanes: c, ...o }); }
  geo(m) {
    if (!m.g) {
      const g = m.g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(m.v, 3)); g.setAttribute('normal', new THREE.BufferAttribute(m.n, 3)); g.setIndex(new THREE.BufferAttribute(new Uint32Array(m.t), 1)); g.computeBoundingBox(); g.computeBoundingSphere();
      m.ge = new THREE.BufferGeometry(); m.ge.setAttribute('position', new THREE.BufferAttribute(m.e, 3));
    }
    return m;
  }
  add(iid, m, q, M, o = {}) {
    this.geo(m); const f = matg(q.material);
    const g = new THREE.Group(), a = new THREE.Mesh(m.g, this.mat(q.color, { metalness: f[2], roughness: f[3], clipShadows: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, ...o })), e = new THREE.LineSegments(m.ge, new THREE.LineBasicMaterial({ color: 0x1d2733, transparent: true, opacity: .6, clippingPlanes: this.clip ? [this.plane] : [] }));
    a.userData = { iid, m, keep: true }; a.castShadow = a.receiveShadow = true; e.userData.keep = true; e.name = 'edge'; e.visible = this.edges; g.add(a, e);
    if (M) { g.matrixAutoUpdate = false; g.matrix.fromArray(M); g.userData.M = g.matrix.clone(); }
    this.root.add(g); const x = { B: M && g.matrix.clone(), g, a, e, m, color: q.color, type: q.type, mt: q.material }; this.items.set(iid, x); return x;
  }
  drop(i) { const x = this.items.get(i); if (!x) return; this.uncut(); if (this.hi?.parent === x.g) this.hi = null; this.root.remove(x.g); x.a.material.dispose(); x.e.material.dispose(); this.items.delete(i); }
  // 部品の外接箱（ユニット座標）
  wbox(x) { const b = x.m.g ? (x.m.g.boundingBox || (x.m.g.computeBoundingBox(), x.m.g.boundingBox)).clone() : new THREE.Box3().setFromObject(x.g); return x.g.userData.M ? b.applyMatrix4(x.g.userData.M) : b; }
  /* ユニット全体。形状が変わった部品だけ読み直す */
  async unit(p, on) {
    const t = ++this.token, first = this.mode !== 'unit';
    if (first) { this.clear(); this.mode = 'unit'; this.touched = false; }
    const ids = new Set(p.parts.map(q => q.iid));
    for (const i of [...this.items.keys()]) if (!ids.has(i)) this.drop(i);
    let n = 0, err = 0; on?.(0, p.parts.length);
    await Promise.all(p.parts.map(async q => {
      const old = this.items.get(q.iid);
      if (!old || old.key !== q.key) {
        let m; try { m = await getMesh(q.type, p.V[q.iid], q.key); } catch { err++; if (t === this.token) on?.(++n, p.parts.length); return; }
        if (t !== this.token) return;
        this.drop(q.iid); this.add(q.iid, m, q, q.matrix).key = q.key;
        if (first && !this.touched) this.fit('iso');
      } else { old.B.fromArray(q.matrix); old.g.matrix.copy(old.B); old.g.userData.M = old.B.clone(); if (old.mt !== q.material) { const f = matg(old.mt = q.material); old.a.material.metalness = f[2]; old.a.material.roughness = f[3]; } }
      on?.(++n, p.parts.length); this.style(); this.draw();
    }));
    if (t !== this.token) return;
    if (first && !this.touched) this.fit('iso'); else this.sunfit(); if (this.posed) this.pose(this.posed); this.style(); on?.(-1, err);
  }
  async part(q, V, keep) {
    this.idle?.(); const t = ++this.token, m = await getMesh(q.type, V, q.key); if (t !== this.token) return;
    const was = this.mode === 'part:' + q.iid; this.clear(); this.mode = 'part:' + q.iid; this.add(q.iid, m, q, null); this.style(); if (!was && !keep) this.fit('iso'); else this.sunfit(); this.draw(); return m;
  }
  style() {
    const s = S.sel, U = this.mode === 'unit', c = this.clip ? [this.plane] : [], T = Object.assign({}, ...Object.values(this.ov).map(q => q.tint));
    for (const [i, x] of this.items) {
      x.g.visible = !(U && S.hidden.has(i)); if (!x.a.material.isMeshStandardMaterial || !x.type) { x.a.material.clippingPlanes = c; continue; }
      const m = x.a.material, gh = U && !!this.xray && SHELL.has(x.type), k = `${gh}|${!!this.clip}`; if (x.k !== k) { x.k = k; m.transparent = gh; m.opacity = gh ? .2 : 1; m.depthWrite = !gh; m.clippingPlanes = x.e.material.clippingPlanes = c; x.e.material.opacity = gh ? .3 : .6; x.a.castShadow = !gh; m.needsUpdate = x.e.material.needsUpdate = true; }
      m.color.set(U && (T[i] || this.colorBy?.(i)) || x.color); m.emissive.set(U && i === s ? 0x1f5fa8 : 0); m.emissiveIntensity = .42; x.a.visible = !(this.isLite && TINY.has(x.type)); x.e.visible = this.edges && !this.isLite;
    }
    // 選択中の部品は、ほかの部品に隠れていても輪郭が見えるようにする
    const h = U && this.items.get(s); if (this.hi?.parent !== (h ? h.g : undefined)) { this.hi?.removeFromParent(); this.hi?.material.dispose(); this.hi = null; if (h) { this.hi = new THREE.LineSegments(h.m.ge, new THREE.LineBasicMaterial({ color: 0x1565d8, transparent: true, opacity: .5, depthTest: false })); this.hi.renderOrder = 900; this.hi.raycast = () => {}; this.hi.userData.keep = true; h.g.add(this.hi); } }
    if (this.hi) this.hi.material.clippingPlanes = c;
    this.r.shadowMap.needsUpdate = true; this.cutq = true; this.paintSel(); this.draw();
  }
  box() { const b = new THREE.Box3(); for (const x of this.items.values()) if (x.g.visible) b.union(this.wbox(x)); return b; }
  /* 全体（i を渡すとその部品）が画面に収まるように視点を合わせる。d=見る向き、省略すると今の向きのまま */
  fit(d, i) {
    const one = i && this.items.get(i), L = one ? [one] : [...this.items.values()].filter(x => x.g.visible), b = new THREE.Box3(), Q = []; for (const x of L) { const w = this.wbox(x); if (w.isEmpty()) continue; b.union(w); for (let k = 0; k < 8; k++) Q.push(new THREE.Vector3(k & 1 ? w.max.x : w.min.x, k & 2 ? w.max.y : w.min.y, k & 4 ? w.max.z : w.min.z)); } if (b.isEmpty()) return;
    const c = b.getCenter(new THREE.Vector3()), r = b.getSize(new THREE.Vector3()).length() / 2, D = { iso: [.75, -1.15, .72], front: [0, -1, 0], back: [0, 1, 0], top: [0, -.0001, 1], right: [1, 0, 0], left: [-1, 0, 0] }[d];
    const v = D ? new THREE.Vector3(...D).normalize() : this.cam.position.clone().sub(this.ctl.target).normalize(), R = new THREE.Vector3(0, 0, 1).cross(v).normalize(), U = v.clone().cross(R), ty = Math.tan(this.cam.fov * Math.PI / 360), tx = ty * this.cam.aspect, m = one ? 1.9 : 1.1; let k = r * 3;
    for (let n = 0; n < 4; n++) { let x0 = 9e9, x1 = -9e9, y0 = 9e9, y1 = -9e9, e = 0; for (const p of Q) { const q = p.clone().sub(c), z = q.dot(v), x = q.dot(R), y = q.dot(U), w = Math.max(k - z, 1); x0 = Math.min(x0, x / w); x1 = Math.max(x1, x / w); y0 = Math.min(y0, y / w); y1 = Math.max(y1, y / w); } c.addScaledVector(R, (x0 + x1) / 2 * k).addScaledVector(U, (y0 + y1) / 2 * k); for (const p of Q) { const q = p.clone().sub(c), z = q.dot(v); e = Math.max(e, z + m * Math.abs(q.dot(R)) / tx, z + m * Math.abs(q.dot(U)) / ty); } k = e; }
    this.ctl.target.copy(c); this.cam.position.copy(c).addScaledVector(v, k); this.R = this.box().getSize(new THREE.Vector3()).length() / 2; this.cam.near = Math.max(Math.min(k / 200, this.R / 50), .5); this.cam.far = (k + this.R) * 12; this.cam.updateProjectionMatrix(); this.ctl.update(); this.C = c; this.sunfit(); this.draw();
  }
  // 影の範囲と床の高さを、表示中の部品に合わせる
  sunfit() {
    this.ground = this.mode === 'unit' || !!this.mode?.startsWith('part:'); if (!this.ground) return; const b = this.box(); if (b.isEmpty()) return; const c = b.getCenter(new THREE.Vector3()), r = b.getSize(new THREE.Vector3()).length() / 2, s = this.sun, k = s.shadow.camera;
    s.position.copy(c).add(new THREE.Vector3(-.42, -.62, 1.15).normalize().multiplyScalar(r * 3)); s.target.position.copy(c); s.target.updateMatrixWorld(); k.left = k.bottom = -r * 1.04; k.right = k.top = r * 1.04; k.near = r; k.far = r * 5.4; k.updateProjectionMatrix(); s.shadow.normalBias = r * .0016; s.shadow.bias = -.0004; s.shadow.radius = 2.2;
    this.floor.scale.set(r * 7, r * 7, 1); this.floor.position.set(c.x, c.y, b.min.z - r * .002); this.r.shadowMap.needsUpdate = true;
  }
  setClip(ax, f) {
    this.clip = ax; if (ax) { const b = this.box(), k = 'xyz'.indexOf(ax), n = [0, 0, 0]; n[k] = ax === 'y' ? 1 : -1; const a = b.min.getComponent(k), z = b.max.getComponent(k), p = a + (z - a) * f; this.plane.normal.set(...n); this.plane.constant = -n[k] * p; this.cp = p; }
    this.style(); if (this.fem) { this.fem.mat.clippingPlanes = ax ? [this.plane] : []; this.fem.mat.needsUpdate = true; } this.draw();
  }
  uncut() { for (const x of this.items.values()) { x.st?.forEach(q => q.removeFromParent()); x.st = null; } for (const q of this.caps.children) { q.geometry.dispose(); q.material.dispose(); } this.caps.clear(); }
  /* 断面の切り口をふさぐ。部品ごとに裏面と表面の数の差（ステンシル）で中身を判定し、斜線を付けた面を張る */
  cut() {
    this.cutq = false; this.uncut(); if (!this.clip || !this.ground) return; const k = 'xyz'.indexOf(this.clip), [u, v] = [[1, 2], [0, 2], [0, 1]][k], sg = this.plane.normal.getComponent(k), p = this.cp, seg = []; let r = 1;
    this.sm ||= [[THREE.BackSide, THREE.IncrementWrapStencilOp], [THREE.FrontSide, THREE.DecrementWrapStencilOp]].map(([side, op]) => new THREE.MeshBasicMaterial({ side, depthWrite: false, depthTest: false, colorWrite: false, stencilWrite: true, stencilFunc: THREE.AlwaysStencilFunc, stencilFail: op, stencilZFail: op, stencilZPass: op, clippingPlanes: [this.plane] }));
    for (const x of this.items.values()) {
      if (!x.g.visible || !x.a.visible) continue; const b = this.wbox(x), lo = b.min.getComponent(k), hi = b.max.getComponent(k); if (sg > 0 ? hi <= p : lo >= p) { x.a.visible = x.e.visible = false; continue; } if (lo >= p || hi <= p) continue;
      x.st = this.sm.map(m => { const q = new THREE.Mesh(x.m.g, m); q.renderOrder = r; q.userData.keep = true; q.raycast = () => {}; x.g.add(q); return q; });
      const w = [b.min.getComponent(u), b.max.getComponent(u), b.min.getComponent(v), b.max.getComponent(v)], e = this.raf ? .3 * Math.max(w[1] - w[0], w[3] - w[2]) : 1, P = []; for (const [i, j] of [[0, 2], [1, 2], [1, 3], [0, 3]]) { const q = [0, 0, 0]; q[k] = p; q[u] = w[i] + (i ? e : -e); q[v] = w[j] + (j > 2 ? e : -e); P.push(...q); }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setIndex([0, 1, 2, 0, 2, 3]);
      const m = new THREE.MeshBasicMaterial({ color: x.a.material.color.clone().lerp(new THREE.Color(0xffffff), .32), side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, stencilWrite: true, stencilRef: 0, stencilFunc: THREE.NotEqualStencilFunc, stencilFail: THREE.ReplaceStencilOp, stencilZFail: THREE.ReplaceStencilOp, stencilZPass: THREE.ReplaceStencilOp }), z = r % 2 ? '+' : '-', n = (r % 3 + 7) * this.r.getPixelRatio();
      m.onBeforeCompile = o => { o.fragmentShader = o.fragmentShader.replace('#include <opaque_fragment>', `if (mod(gl_FragCoord.x ${z} gl_FragCoord.y, ${n.toFixed(1)}) < ${(1.1 * this.r.getPixelRatio()).toFixed(1)}) outgoingLight *= .52;\n#include <opaque_fragment>`); }; m.customProgramCacheKey = () => z + n;
      const q = new THREE.Mesh(g, m); q.renderOrder = r + .5; q.onAfterRender = R => R.clearStencil(); this.caps.add(q); r++; if (!this.raf) this.slice(x, k, p, seg);
    }
    if (seg.length) { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(seg, 3)); this.caps.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x0e1a26 }))); }
  }
  // 切り口の輪郭線: 三角形と平面の交線
  slice(x, k, p, out) {
    const M = x.g.userData.M?.elements || [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], { v, t } = x.m, n = v.length / 3, d = new Float32Array(n); for (let i = 0; i < n; i++) d[i] = M[k] * v[i * 3] + M[4 + k] * v[i * 3 + 1] + M[8 + k] * v[i * 3 + 2] + M[12 + k] - p;
    for (let i = 0; i < t.length; i += 3) {
      const a = d[t[i]] > 0, b = d[t[i + 1]] > 0, c = d[t[i + 2]] > 0; if (a === b && b === c) continue;
      for (const [q, r] of a !== b ? b !== c ? [[0, 1], [1, 2]] : [[0, 1], [0, 2]] : [[0, 2], [1, 2]]) { const A = t[i + q], B = t[i + r], f = d[A] / (d[A] - d[B]), X = v[A * 3] + (v[B * 3] - v[A * 3]) * f, Y = v[A * 3 + 1] + (v[B * 3 + 1] - v[A * 3 + 1]) * f, Z = v[A * 3 + 2] + (v[B * 3 + 2] - v[A * 3 + 2]) * f; for (let j = 0; j < 3; j++) out.push(M[j] * X + M[4 + j] * Y + M[8 + j] * Z + M[12 + j]); }
    }
  }
  /* ---- 呼び出し側（部品の追加・配置の検討など）が使う入口。部品は iid で指定し、座標はユニット座標 mm ---- */
  /* 部品を仮の配置で表示する。map = {iid: [位置, z軸, x軸] または 16 要素の行列（列優先）}。null で元の配置に戻す。保存はしない */
  pose(map) {
    for (const [i, x] of this.items) { if (!x.B) continue; const q = map?.[i]; x.g.userData.M = q ? frame(q) : x.B.clone(); x.g.matrix.copy(x.g.userData.M); }
    this.posed = map; this.cutq = true; this.r.shadowMap.needsUpdate = true; this.draw();
  }
  /* 名前付きの重ね描き。同じ名前で呼ぶと置き換わり、null で消える。3D の選択の邪魔はしない
     ghosts: [{type, values, at, color, opacity}] 仮の形状（形状の作成が終わるまで待つ。作れない時は例外）
     points: [{p, text, color}] 印（text が 2 文字以下は丸、長い時は札、無い時は点）
     lines:  [{pts, color, cols, r}] 折れ線。cols=点ごとの色、r=太さの半径 mm（省略すると細線で、部品に隠れない）
     arrows: [{p, d, color, len}] 矢印
     tint:   {iid: 色} 部品の塗り替え */
  async overlay(name, o) {
    const k = (this.ov[name] ||= { g: new THREE.Group(), t: 0 }), t = ++k.t; if (!k.g.parent) this.over.add(k.g);
    const M = o?.ghosts ? await Promise.all(o.ghosts.map(q => getMesh(q.type, q.values, 'g' + JSON.stringify([q.type, q.values])))) : []; if (t !== k.t) return false;
    k.g.traverse(q => { if (q.geometry && !q.userData.keep) q.geometry.dispose(); if (q.material) { q.material.map?.dispose(); q.material.dispose(); } }); k.g.clear(); const re = k.tint || o?.tint; k.tint = o?.tint || null;
    M.forEach((m, i) => { this.geo(m); const q = o.ghosts[i], g = new THREE.Group(), a = new THREE.Mesh(m.g, new THREE.MeshStandardMaterial({ color: q.color || 0xf08c2e, metalness: .1, roughness: .6, transparent: true, opacity: q.opacity || .72, side: THREE.DoubleSide })), e = new THREE.LineSegments(m.ge, new THREE.LineBasicMaterial({ color: 0x8a3d00 })); a.userData.keep = e.userData.keep = true; g.add(a, e); if (q.at) { g.matrixAutoUpdate = false; g.matrix.copy(frame(q.at)); } k.g.add(g); });
    for (const q of o?.lines || []) if (q.pts.length > 1) k.g.add(q.r ? rope(q) : wire(q));
    for (const q of o?.points || []) k.g.add(badge(q.text, q.p, q.color || '#d9480f'));
    for (const q of o?.arrows || []) { const L = q.len || (this.R || 1000) * .13, a = new THREE.ArrowHelper(new THREE.Vector3(...q.d).normalize(), new THREE.Vector3(...q.p), L, q.color || 0xd9480f, L * .27, L * .15); a.traverse(c => { if (c.material) { c.material.depthTest = false; c.material.transparent = true; c.renderOrder = 950; } }); k.g.add(a); }
    if (re) this.style(); this.draw(); return true;
  }
  /* 重ね描き・仮の配置・クリック待ちをすべてやめる */
  bare() { this.capture(null); if (this.posed) this.pose(null); for (const k in this.ov) this.overlay(k, null); }
  /* 3D のクリックで位置を受け取る。f({iid, p:位置, n:外向き法線, c:平らな面の中心 または null})。o.skip=対象から外す部品の iid、o.edge=近くの角へ寄せた位置 s も返す。f=null で終了 */
  capture(f, o = {}) { this.onplace = f || null; this.skip = f ? o.skip : null; this.edge = !!(f && o.edge); this.r.domElement.style.cursor = f ? 'crosshair' : ''; }
  cast(e) {
    const b = this.r.domElement.getBoundingClientRect(); this.ray.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), this.cam);
    const o = this.fem ? [this.fem.mesh] : [...this.items].filter(([i, x]) => x.g.visible && x.a.visible && x.a.material.opacity === 1 && i !== this.skip).map(q => q[1].a);
    return this.ray.intersectObjects(o, false).find(q => !this.clip || this.plane.distanceToPoint(q.point) >= -1e-3);
  }
  click(e) {
    const q = this.hit = this.cast(e);
    if (this.fem) { this.onprobe?.(q); return; }
    if (this.mode === 'unit' && this.onplace) { const n = this.edge ? this.corner(e, q) : null, r = q || n?.q; if (r) { const o = this.facet(r); o.s = n?.s || null; this.onplace(o); } return; }
    if (this.mode === 'unit') { emit('pick', q?.object.userData.iid || null); return; }
    if (!q) return;
    if (this.onpoint) { const m = q.object.userData.m; let p = q.point.clone(); if (!e.altKey) p = this.snap(m, p, e) || p; this.onpoint(p.toArray()); return; }
    if (this.pickFaces) { const f = q.object.userData.m.f[q.faceIndex]; this.sel.has(f) ? this.sel.delete(f) : this.sel.add(f); this.paintSel(); this.onfaces?.([...this.sel]); }
  }
  // クリックした面の位置・外向き法線・（平らな面なら）中心。すべてユニット座標
  facet(q) {
    const { iid, m } = q.object.userData, W = q.object.matrixWorld, N = m.n, t = m.t, f = m.f[q.faceIndex], nw = a => { a.transformDirection(W); for (const k of 'xyz') if (Math.abs(a[k]) < 2e-3) a[k] = 0; return a.normalize(); };
    let flat = true, A = 0; const n0 = new THREE.Vector3(...N.slice(t[q.faceIndex * 3] * 3, t[q.faceIndex * 3] * 3 + 3)), c = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3(), d = new THREE.Vector3();
    for (let i = 0; i < m.f.length && flat; i++) { if (m.f[i] !== f) continue; a.fromArray(m.v, t[i * 3] * 3); b.fromArray(m.v, t[i * 3 + 1] * 3); d.fromArray(m.v, t[i * 3 + 2] * 3); const g = a.clone().add(b).add(d).divideScalar(3), s = b.sub(a).cross(d.sub(a)), w = s.length(); if (w < 1e-6) continue; if (s.dot(n0) / w < .9995) flat = false; c.addScaledVector(g, w); A += w; }
    const n = nw(flat || !q.normal ? n0.clone() : q.normal.clone()); if (n.dot(this.ray.ray.direction) > 0) n.negate();
    return { iid, p: q.point.toArray(), n: n.toArray(), c: flat && A ? c.divideScalar(A).applyMatrix4(W).toArray() : null };
  }
  // クリックの近く（5 px 四方）に見えている部品の角のうち、画面で最も近いもの。輪郭の外側をわずかに外したクリックも拾う
  corner(e, q0) {
    let b = null; const seen = new Set();
    for (const [x, y] of [[0, 0], [5, 0], [-5, 0], [0, 5], [0, -5], [4, 4], [-4, 4], [4, -4], [-4, -4]]) { const q = x || y ? this.cast({ clientX: e.clientX + x, clientY: e.clientY + y }) : q0, i = q?.object.userData.iid; if (!q || seen.has(i)) continue; seen.add(i); const s = this.snap(q.object.userData.m, q.point, e, q.object.matrixWorld); if (!b || (s && this.sd < b.d)) b = { q, s: s?.toArray() || null, d: s ? this.sd : 99 }; }
    return b;
  }
  // エッジ端点・エッジ上の近い点へ寄せる（画面上 14px 以内）
  snap(m, p, ev, W) {
    if (W) p = p.clone().applyMatrix4(W.clone().invert());                // W=部品の配置。渡すとユニット座標で返す
    const b = this.r.domElement.getBoundingClientRect(), v = new THREE.Vector3(), E = m.e; let bd = 14, bp = null; const T = (W ? p.clone().applyMatrix4(W) : p).distanceTo(this.cam.position) * .06;
    for (let i = 0; i < E.length; i += 3) {
      if (Math.abs(E[i] - p.x) + Math.abs(E[i + 1] - p.y) + Math.abs(E[i + 2] - p.z) > T * 2) continue;
      v.set(E[i], E[i + 1], E[i + 2]); if (W) v.applyMatrix4(W); v.project(this.cam); const d = Math.hypot((v.x + 1) / 2 * b.width - (ev.clientX - b.left), (1 - v.y) / 2 * b.height - (ev.clientY - b.top)); if (d < bd) { bd = d; bp = i; }
    }
    this.sd = bd; if (bp == null) return null; const o = new THREE.Vector3(E[bp], E[bp + 1], E[bp + 2]); return W ? o.applyMatrix4(W) : o;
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
    L.forEach((p, i) => this.mark.add(badge(i + 1, p, '#d9480f'))); this.draw();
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
      if (this.cutq) this.cut(); this.r.render(this.scene, this.cam);
    }; f(); this.cutq = true;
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
  /* 視点を、写真を撮った位置と向きに近づける。q = {rvec, tvec, f, h}（画角の違いは距離で補う） */
  like(q) {
    const r = new THREE.Vector3(...q.rvec), a = r.length(), R = new THREE.Matrix4().makeRotationAxis(a ? r.divideScalar(a) : new THREE.Vector3(1, 0, 0), a).transpose(), C = new THREE.Vector3(...q.tvec).applyMatrix4(R).negate(), d = new THREE.Vector3(0, 0, 1).applyMatrix4(R), b = this.box(); if (b.isEmpty()) return;
    const L = Math.max(b.getCenter(new THREE.Vector3()).sub(C).dot(d), 100), k = L * q.h / 2 / q.f / Math.tan(this.cam.fov * Math.PI / 360) / Math.min(this.cam.aspect, 1); this.fit(); this.touched = true;
    this.ctl.target.copy(C).addScaledVector(d, L); this.cam.position.copy(this.ctl.target).addScaledVector(d, -k); this.ctl.update(); this.draw();
  }
  still() { this.stop(); this.fx.clear(); for (const x of this.items.values()) if (x.g.userData?.M) x.g.matrix.copy(x.g.userData.M); this.cutq = true; this.draw(); }
  png() { this.r.render(this.scene, this.cam); const a = this.r.domElement, c = document.createElement('canvas'), g = c.getContext('2d'); c.width = a.width; c.height = a.height; g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(a, 0, 0); return new Promise(r => c.toBlob(r)); }
}
