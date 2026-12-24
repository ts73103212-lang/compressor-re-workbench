"""配置検討で使う形状の共通処理: 表面の点群（すきまの計算）、質量と重心、外接箱"""
from __future__ import annotations
import functools, json
import numpy as np
from ..core import REGISTRY
from ..parts.unit import matrix
from ..standards import MATERIALS

SP = 30.0                                                                # 表面の点の間隔 mm


def _js(v):
    return json.dumps(v, sort_keys=True, default=float)


def sample(v, t, sp=SP):
    """三角形の面を間隔 sp 以下の点で覆う"""
    q = v[t].astype(float)
    e = np.linalg.norm(q[:, [1, 2, 0]] - q, axis=2)
    k = e.argmax(1)
    i = np.arange(len(q))
    a, b, c = q[i, k], q[i, (k + 1) % 3], q[i, (k + 2) % 3]              # a-b が最長辺
    L = e.max(1)
    h = np.linalg.norm(np.cross(b - a, c - a), axis=1) / np.maximum(L, 1e-9)
    n1, n2 = np.ceil(L / sp).astype(int), np.ceil(h / sp).astype(int)
    out = [v.astype(float)]
    for n, m in {(x, y) for x, y in zip(n1.tolist(), n2.tolist()) if x > 1}:
        s = (n1 == n) & (n2 == m)
        A, B, C = a[s], b[s], c[s]
        for j in range(m + 1 if m > 1 else 1):
            f = j / m if m else 0
            r = max(1, int(np.ceil(n * (1 - f))))
            u = np.linspace(0, 1, r + 1)[:, None, None]
            out.append(((A + u * (B - A)) * (1 - f) + f * C).reshape(-1, 3))
    p = np.vstack(out)
    _, i = np.unique(np.round(p / (sp * .4)).astype(np.int64), axis=0, return_index=True)
    return p[i]


@functools.lru_cache(2048)
def _cloud(type_, js):
    from ..geom import mesh_of
    m = mesh_of(type_, json.loads(js))
    return sample(m["v"], m["t"])


def cloud(type_, v):
    """部品座標の表面点"""
    return _cloud(type_, _js(v))


def to_world(pl, p):
    M = matrix(pl)
    return np.asarray(p, float) @ M[:3, :3].T + M[:3, 3]


@functools.lru_cache(4096)
def _inertia(type_, js, mat):
    from ..geom import MASS_FACTOR, mesh_of
    v = json.loads(js)
    m = mesh_of(type_, v)
    q = m["v"].astype(float)[m["t"]]
    d = np.einsum("ij,ij->i", q[:, 0], np.cross(q[:, 1], q[:, 2])) / 6
    V = d.sum()
    c = (q.sum(1) / 4 * d[:, None]).sum(0) / V if abs(V) > 1 else q.mean((0, 1))
    C = REGISTRY[type_]
    k = MASS_FACTOR.get(type_, 1.0) * C.mass_factor(C.clean(v))
    return m["vol"] * MATERIALS[mat]["rho"] * 1e-9 * k, tuple(map(float, c)), tuple(map(float, m["bbox"]))


def inertia(type_, v, mat=None):
    """(質量 kg, 重心（部品座標）, 外接箱)。質量は画面に出る値（CAD の体積から求めた値）と同じ"""
    return _inertia(type_, _js(v), mat or REGISTRY[type_].material)


def seg_points(P, step=25.0):
    """折れ線に沿った点と、始点からの距離"""
    P = np.asarray(P, float)
    out, S, s0 = [], [], 0.0
    for a, b in zip(P, P[1:]):
        L = float(np.linalg.norm(b - a))
        n = max(1, int(np.ceil(L / step)))
        u = np.linspace(0, 1, n + 1)[:-1]
        out.append(a + u[:, None] * (b - a))
        S.append(s0 + u * L)
        s0 += L
    return np.vstack(out + [P[-1:]]), np.concatenate(S + [[s0]])


def upkeep(U, V, pl):
    """保守に使う空間（ユニット座標の箱）。[dict(iid, name, what, lo, hi, alt)]。alt が同じ物は、どれか 1 つ空いていればよい"""
    out = []

    def put(i, nm, what, lo, hi, alt=None):
        c = np.array([[(lo, hi)[k >> j & 1][j] for j in range(3)] for k in range(8)], float)
        w = to_world(pl[i], c)
        out.append(dict(iid=i, name=nm, what=what, lo=w.min(0), hi=w.max(0), alt=alt))
    for i, t, nm, _ in U.parts:
        v = V[i]
        if t == "hx":
            r, e = v["Di"] / 2 + v["t"] + 50, 2 * v["tt"] + v["Lc"] + 20
            for lo, hi in ((-e - v["L"], -e), (v["L"] + e, 2 * v["L"] + e)):
                put(i, nm, "伝熱管束を引き抜く空間", (-r, -r, lo), (r, r, hi), alt=i)
        elif t == "panel":
            put(i, nm, "扉を開けて作業する空間", (-v["W"] / 2, -v["D"] / 2 - 800, 0), (v["W"] / 2, -v["D"] / 2 - 40, v["H"]))
        elif t == "filter":
            put(i, nm, "エレメントを抜く空間", (-v["D"] / 2, -v["D"] / 2, v["h"] + v["H"] + 45), (v["D"] / 2, v["D"] / 2, v["h"] + 1.8 * v["H"]))
        elif t == "relief":
            put(i, nm, "安全弁を取り外す空間", (-60, -60, v["H"] + 5), (60, 60, v["H"] + 250))
    return out
