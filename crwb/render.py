"""簡易ソフトウェアレンダラ（サンプル写真の合成・試験用）。GPU 不要"""
from __future__ import annotations
import numpy as np


def raster(V, T, C, K, R, t, w, h, bg=None, light=(0.3, -0.5, 0.8), amb=.35):
    """V(N,3) を姿勢 [R|t] のカメラ K で描画。C は三角形ごとの色(0..1)。戻り: 画像(BGR uint8), 深度"""
    P = V @ R.T + t
    z = P[:, 2]
    uv = np.c_[K[0, 0] * P[:, 0] / z + K[0, 2], K[1, 1] * P[:, 1] / z + K[1, 2]]
    A, B, D = uv[T[:, 0]], uv[T[:, 1]], uv[T[:, 2]]
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    l = np.array(light) / np.linalg.norm(light)
    cam = -R.T @ t
    ctr = V[T].mean(1)
    vd = cam - ctr
    vd /= np.linalg.norm(vd, axis=1, keepdims=True)
    front = (fn * vd).sum(1) > 0
    sh = amb + .5 * np.clip(fn @ l, 0, 1) + .25 * np.clip((fn * vd).sum(1), 0, 1)
    col = np.clip(C * sh[:, None], 0, 1)
    img = np.full((h, w, 3), 235, "f4") if bg is None else bg.astype("f4").copy()
    zb = np.full((h, w), np.inf)
    ok = front & (z[T] > 1).all(1)
    lo = np.floor(np.minimum(np.minimum(A, B), D)).astype(int)
    hi = np.ceil(np.maximum(np.maximum(A, B), D)).astype(int)
    ok &= (hi[:, 0] >= 0) & (hi[:, 1] >= 0) & (lo[:, 0] < w) & (lo[:, 1] < h)
    iz = 1 / z
    for i in np.nonzero(ok)[0]:
        x0, y0 = max(lo[i, 0], 0), max(lo[i, 1], 0)
        x1, y1 = min(hi[i, 0] + 1, w), min(hi[i, 1] + 1, h)
        if x0 >= x1 or y0 >= y1:
            continue
        a, b, c = A[i], B[i], D[i]
        den = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(den) < 1e-9:
            continue
        xs, ys = np.arange(x0, x1) + .5, np.arange(y0, y1)[:, None] + .5
        w1 = ((xs - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (ys - a[1])) / den
        w2 = ((b[0] - a[0]) * (ys - a[1]) - (xs - a[0]) * (b[1] - a[1])) / den
        w0 = 1 - w1 - w2
        m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not m.any():
            continue
        d = 1 / np.maximum(w0 * iz[T[i, 0]] + w1 * iz[T[i, 1]] + w2 * iz[T[i, 2]], 1e-12)
        sub = zb[y0:y1, x0:x1]
        m &= d < sub
        sub[m] = d[m]
        img[y0:y1, x0:x1][m] = col[i][::-1] * 255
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
