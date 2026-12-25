// 写真・図面の表示（拡大縮小できるキャンバス）。mode=今の操作（'rect' は囲む、それ以外は点を指す。null は見るだけ）
// onpt(点)・onrect(枠) で受け取る。grab(点, 許す距離) が番号を返すと、その点をつかんで動かせる（ondrag(番号, 点, 離した時 true)）
import { h } from './ui.js';
export class Pic {
  constructor(box) {
    this.box = box; this.c = h('canvas'); this.el = h('div.pv', null, this.c); this.z = 1; this.x = this.y = 0;
    new ResizeObserver(() => { this.fit0 ? this.fit() : this.draw(); }).observe(this.el);
    const E = this.el, at = e => { const b = E.getBoundingClientRect(); return [(e.clientX - b.left - this.x) / this.z, (e.clientY - b.top - this.y) / this.z]; };
    E.oncontextmenu = e => e.preventDefault();
    E.onwheel = e => { e.preventDefault(); const b = E.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, k = Math.min(Math.max(this.z * Math.exp(-e.deltaY * .0015), .03), 24); this.x = x - (x - this.x) * k / this.z; this.y = y - (y - this.y) * k / this.z; this.z = k; this.fit0 = false; this.draw(); };
    E.onpointerdown = e => { E.setPointerCapture(e.pointerId); const p = at(e); this.d = { X: e.clientX, Y: e.clientY, x: e.clientX, y: e.clientY, p, box: this.mode === 'rect' && e.button === 0, m: 0, g: e.button === 0 ? this.grab?.(p, 9 / this.z) ?? null : null }; };
    E.onpointermove = e => { this.m = at(e); const d = this.d; if (d) { d.m = Math.max(d.m, Math.hypot(e.clientX - d.X, e.clientY - d.Y)); if (d.box) this.rect = [...d.p, ...this.m]; else if (d.g != null) { if (d.m > 4) this.ondrag?.(d.g, this.m, false); } else if (d.m > 4) { this.x += e.clientX - d.x; this.y += e.clientY - d.y; this.fit0 = false; } d.x = e.clientX; d.y = e.clientY; } this.draw(); };
    E.onpointerup = e => { const d = this.d; this.d = null; if (!d) return; if (d.g != null) { if (d.m > 4) this.ondrag?.(d.g, at(e), true); return; } if (d.box) { const r = this.rect; this.rect = null; if (d.m > 8 && r) this.onrect?.([Math.min(r[0], r[2]), Math.min(r[1], r[3]), Math.max(r[0], r[2]), Math.max(r[1], r[3])].map((v, i) => Math.min(Math.max(v, 0), i % 2 ? this.img.height : this.img.width))); this.draw(); } else if (d.m <= 4 && e.button === 0) this.onpt?.(at(e)); };
    E.onpointerleave = () => { this.m = null; this.draw(); }; E.ondblclick = () => { if (!this.mode) this.fit(); };
  }
  async load(u) { if (this.u === u) return; this.u = u; const i = new Image(); i.src = u; try { await i.decode(); } catch { return; } if (this.u !== u) return; this.img = i; this.fit(); }
  fit() { if (!this.img) return; const w = this.el.clientWidth, H = this.el.clientHeight; if (!w || !H) return; this.z = Math.min(w / this.img.width, H / this.img.height) * .97; this.x = (w - this.img.width * this.z) / 2; this.y = (H - this.img.height * this.z) / 2; this.fit0 = true; this.draw(); }
  draw() { if (this.q) return; this.q = requestAnimationFrame(() => { this.q = 0; this.paint(); }); }
  paint() {
    const w = this.el.clientWidth, H = this.el.clientHeight, r = Math.min(devicePixelRatio, 2), c = this.c; if (!w || !this.img) return; if (c.width !== w * r || c.height !== H * r) { c.width = w * r; c.height = H * r; c.style.width = w + 'px'; c.style.height = H + 'px'; }
    const g = c.getContext('2d'); g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, H); g.imageSmoothingEnabled = this.z < 3; g.drawImage(this.img, this.x, this.y, this.img.width * this.z, this.img.height * this.z);
    const T = p => [p[0] * this.z + this.x, p[1] * this.z + this.y]; this.over?.(g, T, this);
    if (this.rect) { const a = T(this.rect.slice(0, 2)), b = T(this.rect.slice(2)); g.strokeStyle = '#ffb020'; g.lineWidth = 2; g.setLineDash([6, 4]); g.strokeRect(a[0], a[1], b[0] - a[0], b[1] - a[1]); g.setLineDash([]); }
    if (this.m && this.mode && this.mode !== 'rect') { // 拡大鏡
      const k = Math.max(this.z * 4, 3), R = 62, a = T(this.m), X = a[0] > w / 2 ? 74 : w - 74, Y = 74; g.save(); g.beginPath(); g.arc(X, Y, R, 0, 7); g.clip(); g.fillStyle = '#222'; g.fillRect(X - R, Y - R, 2 * R, 2 * R); g.imageSmoothingEnabled = false; g.drawImage(this.img, X - this.m[0] * k, Y - this.m[1] * k, this.img.width * k, this.img.height * k); g.strokeStyle = '#ff3b30'; g.lineWidth = 1; g.beginPath(); g.moveTo(X - R, Y); g.lineTo(X + R, Y); g.moveTo(X, Y - R); g.lineTo(X, Y + R); g.stroke(); g.restore(); g.strokeStyle = '#fff'; g.lineWidth = 2; g.beginPath(); g.arc(X, Y, R, 0, 7); g.stroke();
    }
  }
}
export const dot = (g, p, t, c = '#d9480f') => { g.fillStyle = c; g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.beginPath(); g.arc(p[0], p[1], 4, 0, 7); g.fill(); g.stroke(); if (t) label(g, [p[0] + 9, p[1] - 9], t, c); };
export const label = (g, p, t, c = '#1b2430') => { g.font = '600 12.5px "Meiryo UI",Meiryo,"IPAPGothic",sans-serif'; const w = g.measureText(t).width; g.fillStyle = c; g.fillRect(p[0] - 4, p[1] - 14, w + 8, 18); g.fillStyle = '#fff'; g.fillText(t, p[0], p[1]); };
