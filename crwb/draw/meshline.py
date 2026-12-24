"""メッシュからの陰線処理（全体図と、曲面の多い部品用）。
稜線（面の折れ目）と輪郭線を三角形から取り出し、正投影の深度画像で見える部分だけを残す"""
from __future__ import annotations
import math
import numpy as np
from ..render import njit


@njit(cache=True)
def _zortho(x, y, d, T, w, h):
    zb = np.full((h, w), -np.inf, np.float32)
    for i in range(len(T)):
        a, b, c = T[i, 0], T[i, 1], T[i, 2]
        ax, ay, bx, by, cx, cy = x[a], y[a], x[b], y[b], x[c], y[c]
        den = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(den) < 1e-9:
            continue
        x0, x1 = max(int(math.floor(min(ax, bx, cx) - .5)), 0), min(int(math.ceil(max(ax, bx, cx) + .5)), w)
        y0, y1 = max(int(math.floor(min(ay, by, cy) - .5)), 0), min(int(math.ceil(max(ay, by, cy) + .5)), h)
        for v in range(y0, y1):
            q = v + .5
            for u in range(x0, x1):
                p = u + .5
                w1 = ((p - ax) * (cy - ay) - (cx - ax) * (q - ay)) / den
                w2 = ((bx - ax) * (q - ay) - (p - ax) * (by - ay)) / den
                if w1 < -1e-6 or w2 < -1e-6 or w1 + w2 > 1 + 1e-6:
                    continue
                z = d[a] + w1 * (d[b] - d[a]) + w2 * (d[c] - d[a])
                if z > zb[v, u]:
                    zb[v, u] = z
    return zb


@njit(cache=True)
def _visible(P, Q, zb, eps, step):
    """線分ごとに見える区間を返す: (線分番号, t0, t1)"""
    h, w = zb.shape
    out = []
    for i in range(len(P)):
        L = math.hypot(Q[i, 0] - P[i, 0], Q[i, 1] - P[i, 1])
        n = max(int(L / step), 1)
        t0 = -1.0
        for k in range(n):
            t = (k + .5) / n
            x, y, d = P[i, 0] + t * (Q[i, 0] - P[i, 0]), P[i, 1] + t * (Q[i, 1] - P[i, 1]), P[i, 2] + t * (Q[i, 2] - P[i, 2])
            u, v = int(math.floor(x)), int(math.floor(y))
            m = np.inf
            for a in range(max(u - 1, 0), min(u + 2, w)):
                for b in range(max(v - 1, 0), min(v + 2, h)):
                    if zb[b, a] < m:
                        m = zb[b, a]
            ok = d >= m - eps
            if ok and t0 < 0:
                t0 = k / n
            if not ok and t0 >= 0:
                out.append((i, t0, k / n))
                t0 = -1.0
        if t0 >= 0:
            out.append((i, t0, 1.0))
    return out


def edges(m, n):
    """メッシュ m（v, t, n, f）の稜線と、方向 n から見た輪郭線。戻り: 線分 (N,2,3)"""
    v, t, vn = m["v"].astype(float), m["t"], m["n"].astype(float)
    out = []
    # 稜線: 別の面どうしが角度をもって接する辺
    _, w = np.unique(np.round(v, 2), axis=0, return_inverse=True)
    w = w.ravel()
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    f = np.tile(m["f"], 3)
    k = np.sort(w[e], axis=1)
    ok = k[:, 0] != k[:, 1]
    e, f, k = e[ok], f[ok], k[ok]
    key = k[:, 0].astype(np.int64) * (w.max() + 1) + k[:, 1]
    o = np.argsort(key, kind="stable")
    e, f, key = e[o], f[o], key[o]
    st = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    cnt = np.diff(np.r_[st, len(key)])
    one = st[cnt == 1]
    two = st[cnt >= 2]
    a = vn[e[two, 0]] + vn[e[two, 1]]
    b = vn[e[two + 1, 0]] + vn[e[two + 1, 1]]
    c = (a * b).sum(1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-12)
    sharp = two[(f[two] != f[two + 1]) & (c < math.cos(math.radians(18)))]
    q = np.asarray(n, float)
    seam = two[((a @ q > 0) != (b @ q > 0))]                              # 面の継ぎ目がちょうど輪郭になる所
    s = np.unique(np.r_[one, sharp, seam])
    out.append(np.stack([v[e[s, 0]], v[e[s, 1]]], 1))
    # 輪郭線: 頂点の法線が手前向きから裏向きに変わる所を三角形の中で結ぶ
    s = vn @ np.asarray(n, float)
    s = np.where(np.abs(s) < 1e-4, 1e-4, s)
    S, Vt = s[t], v[t]
    mix = (S.min(1) < 0) & (S.max(1) > 0)
    S, Vt = S[mix], Vt[mix]
    if len(S):
        neg = S < 0
        lone = np.where(neg.sum(1) == 1, neg.argmax(1), (~neg).argmax(1))
        r = np.arange(len(S))
        i, j = (lone + 1) % 3, (lone + 2) % 3
        cut = lambda q: Vt[r, lone] + (S[r, lone] / (S[r, lone] - S[r, q]))[:, None] * (Vt[r, q] - Vt[r, lone])
        out.append(np.stack([cut(i), cut(j)], 1))
    return np.concatenate(out)


def merge(a, b, px):
    """同じ直線上で重なる線分をまとめる（円を真横から見た時など）"""
    d = b - a
    L = np.hypot(*d.T)
    k = L > 0
    a, b, d = a[k], b[k], d[k] / L[k][:, None]
    f = (d[:, 0] < -1e-9) | ((np.abs(d[:, 0]) <= 1e-9) & (d[:, 1] < 0))
    d[f] *= -1
    an = np.arctan2(d[:, 1], d[:, 0])
    an = np.where(an < -math.pi / 2 + 1e-4, an + math.pi, an)
    ka = np.round(an / 2e-3).astype(int)
    u = np.stack([np.cos(ka * 2e-3), np.sin(ka * 2e-3)], 1)
    off = np.round((a[:, 0] * -u[:, 1] + a[:, 1] * u[:, 0]) / (px * .7)).astype(int)
    p, q = (a * u).sum(1), (b * u).sum(1)
    lo, hi = np.minimum(p, q), np.maximum(p, q)
    A, B = np.where((p <= q)[:, None], a, b), np.where((p <= q)[:, None], b, a)
    o = np.lexsort((lo, off, ka))
    out, g, end = [], None, None
    for i in o:
        k = (ka[i], off[i])
        if k == g and lo[i] < end + px * .5:
            if hi[i] > end:
                end = hi[i]
                out[-1][1] = i
        else:
            g, end = k, hi[i]
            out.append([i, i])
    I = np.array(out)
    return A[I[:, 0]], B[I[:, 1]]


def project(meshes, view, res=4200, simplify=6e-5):
    """meshes: dict(v,t,n,f) の並び（同じ座標系）。戻り値は hlr.project と同じ形"""
    from . import hlr
    n, x = (np.asarray(q, float) / np.linalg.norm(q) for q in (view.normal, view.xdir))
    y = np.cross(n, x)
    B = np.stack([x, y, n], 1)
    V = [m["v"].astype(float) @ B for m in meshes]
    lo, hi = np.min([q[:, :2].min(0) for q in V], 0), np.max([q[:, :2].max(0) for q in V], 0)
    px = max(float((hi - lo).max()) / res, 1e-6)
    w, h = (np.ceil((hi - lo) / px).astype(int) + 6)
    off = np.cumsum([0] + [len(q) for q in V])
    A = np.vstack(V)
    T = np.vstack([m["t"] + o for m, o in zip(meshes, off)]).astype(np.int32)
    X, Y = (A[:, 0] - lo[0]) / px + 3, (A[:, 1] - lo[1]) / px + 3
    zb = _zortho(X, Y, A[:, 2], T, int(w), int(h))
    E = np.concatenate([edges(m, n) for m in meshes]) @ B
    P, Q = E[:, 0].copy(), E[:, 1].copy()
    for q in (P, Q):
        q[:, :2] = (q[:, :2] - lo) / px + 3
    keep = np.hypot(*(P - Q)[:, :2].T) > 1e-3
    P, Q = np.ascontiguousarray(P[keep]), np.ascontiguousarray(Q[keep])
    R = np.array(_visible(P, Q, zb, 2.5 * px, 1.5), float).reshape(-1, 3)
    i = R[:, 0].astype(int)
    a, b = (((P[i] + R[:, [k]] * (Q[i] - P[i]))[:, :2] - 3) * px + lo for k in (1, 2))
    D = float(np.linalg.norm(hi - lo))
    a, b = merge(a, b, px)
    segs = [(tuple(p), tuple(q)) for p, q in zip(a.tolist(), b.tolist())]
    vis = [hlr._arc(c, D * 2.5e-4) or ("P", hlr._simplify(c, D * simplify)) for c in hlr.chain(segs, D * 2e-6)]
    vis = [e for e in vis if e[0] == "A" or len(e[1]) > 2 or math.dist(e[1][0], e[1][-1]) > 1.2 * px]
    return dict(vis=vis, hid=[], smooth=[], faces=[], bbox=(float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])))
