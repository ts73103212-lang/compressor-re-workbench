"""ソフトウェアレンダラ（GPU 不要）。写真との照合とサンプル写真の合成に使う"""
from __future__ import annotations
import math
import numpy as np
try:
    from numba import njit
except ImportError:
    def njit(**_):
        return lambda f: f


@njit(cache=True)
def _zbuf(uv, z, T, w, h):
    zb = np.full((h, w), np.inf)
    tid = np.full((h, w), -1, np.int32)
    for i in range(len(T)):
        a, b, c = T[i, 0], T[i, 1], T[i, 2]
        if z[a] <= 1 or z[b] <= 1 or z[c] <= 1:
            continue
        ax, ay, bx, by, cx, cy = uv[a, 0], uv[a, 1], uv[b, 0], uv[b, 1], uv[c, 0], uv[c, 1]
        den = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(den) < 1e-9:
            continue
        x0, x1 = max(int(math.floor(min(ax, bx, cx) - .5)), 0), min(int(math.ceil(max(ax, bx, cx) + .5)), w)
        y0, y1 = max(int(math.floor(min(ay, by, cy) - .5)), 0), min(int(math.ceil(max(ay, by, cy) + .5)), h)
        ia, ib, ic = 1 / z[a], 1 / z[b], 1 / z[c]
        for y in range(y0, y1):
            py = y + .5
            for x in range(x0, x1):
                px = x + .5
                w1 = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / den
                w2 = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / den
                w0 = 1 - w1 - w2
                if w0 < -1e-6 or w1 < -1e-6 or w2 < -1e-6:
                    continue
                d = 1 / (w0 * ia + w1 * ib + w2 * ic)
                if d < zb[y, x]:
                    zb[y, x] = d
                    tid[y, x] = i
    return zb, tid


def project(V, K, R, t):
    P = V @ R.T + t
    z = P[:, 2]
    zz = np.where(np.abs(z) < 1e-6, 1e-6, z)
    return np.c_[K[0, 0] * P[:, 0] / zz + K[0, 2], K[1, 1] * P[:, 1] / zz + K[1, 2]], z


def depth(V, T, K, R, t, w, h):
    uv, z = project(V, K, R, t)
    return _zbuf(uv, z, np.ascontiguousarray(T, dtype=np.int32), int(w), int(h))


def raster(V, T, C, K, R, t, w, h, bg=None, light=(0.3, -0.5, 0.8), amb=.35, spec=.0):
    """V(N,3) を姿勢 [R|t] のカメラ K で描画。C は三角形ごとの色(0..1)。戻り: 画像(BGR uint8), 深度"""
    V = np.asarray(V, float)
    zb, tid = depth(V, T, K, R, t, w, h)
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    l = np.array(light) / np.linalg.norm(light)
    vd = -R.T @ t - V[T].mean(1)
    vd /= np.linalg.norm(vd, axis=1, keepdims=True)
    nv = (fn * vd).sum(1)
    fn = np.where(nv[:, None] < 0, -fn, fn)
    hv = vd + l
    hv /= np.linalg.norm(hv, axis=1, keepdims=True)
    sh = amb + .5 * np.clip(fn @ l, 0, 1) + .25 * np.abs(nv)
    col = np.clip(C * sh[:, None] + spec * np.clip((fn * hv).sum(1), 0, 1)[:, None] ** 24, 0, 1)
    img = np.full((h, w, 3), 235, "f4") if bg is None else bg.astype("f4").copy()
    m = tid >= 0
    img[m] = col[tid[m]][:, ::-1] * 255
    return img.astype("u1"), zb


def look_at(eye, target, up=(0, 0, 1)):
    eye, target = np.array(eye, float), np.array(target, float)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    d = np.cross(f, r)
    R = np.vstack([r, d, f])
    return R, -R @ eye


def intrinsics(f, w, h):
    return np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]])
