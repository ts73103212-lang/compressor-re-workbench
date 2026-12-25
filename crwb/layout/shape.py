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


def _run(type_, v):
    """管・線の中心線の点と、長さで重み付けした重心"""
    if type_ == "line":
        P = [np.array(q, float) for q in v["path"]]
        seg = REGISTRY["line"].seg(v)[0]
        q = np.vstack([np.linspace(s[1], s[2], max(2, int(np.linalg.norm(s[2] - s[1]) / SP) + 2)) if s[0] == "L" else np.array([s[1], s[2], s[3]]) for s in seg])
    else:
        P = [np.array(q, float) for q in v["path"]]
        q = seg_points(P, SP)[0]
    d = np.linalg.norm(np.diff(q, axis=0), axis=1)
    return q, ((q[1:] + q[:-1]) / 2 * d[:, None]).sum(0) / max(d.sum(), 1e-9), float(d.sum())


@functools.lru_cache(2048)
def _tube(js):
    """配管の表面の点。CAD の形状を作らず、中心線の周りに置く（引き直しのたびに形が変わるため）"""
    from ..standards import PIPE, flange
    v = json.loads(js)
    q, _, _ = _run("line", v)
    r, a = PIPE[int(v["dn"])][0] / 2, np.arange(12) * np.pi / 6
    u = np.gradient(q, axis=0)
    u /= np.maximum(np.linalg.norm(u, axis=1), 1e-9)[:, None]
    k = np.where(np.abs(u[:, 2:3]) < .9, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
    x = np.cross(k, u)
    x /= np.linalg.norm(x, axis=1)[:, None]
    y = np.cross(u, x)
    ring = np.cos(a)[None, :, None] * x[:, None] + np.sin(a)[None, :, None] * y[:, None]
    out = [(q[:, None] + r * ring).reshape(-1, 3)]
    for i, e, sg in ((0, v["e1"], 1), (-1, v["e2"], -1)):
        if e not in ("なし", "溶接"):
            fo, tf = flange(v["dn"], e)[0], flange(v["dn"], e)[4]
            out += [q[i] + sg * h * u[i] + fo / 2 * f * ring[i] for h in (0, tf) for f in (1, .85)]
    return np.vstack(out)


@functools.lru_cache(2048)
def _cloud(type_, js):
    from ..geom import mesh_of
    m = mesh_of(type_, json.loads(js))
    return sample(m["v"], m["t"])


def cloud(type_, v):
    """部品座標の表面点"""
    return _tube(_js(v)) if type_ == "line" else _cloud(type_, _js(v))


def to_world(pl, p):
    M = matrix(pl)
    return np.asarray(p, float) @ M[:3, :3].T + M[:3, 3]


@functools.lru_cache(4096)
def _inertia(type_, js, mat):
    from ..geom import MASS_FACTOR, mesh_of
    v = json.loads(js)
    if type_ == "line":                                                  # 寸法の式で求める（CAD との差は試験で確認）
        from .catalog import body
        q, c, _ = _run(type_, v)
        return body(type_, v, mat).mass, tuple(map(float, c)), (*q.min(0).tolist(), *q.max(0).tolist())
    if type_ == "cable":
        q, c, L = _run(type_, v)
        return np.pi / 4 * v["od"] ** 2 * L * v["n"] * MATERIALS[mat]["rho"] * 1e-9 * REGISTRY[type_].mass_factor(REGISTRY[type_].clean(v)), tuple(map(float, c)), (*q.min(0).tolist(), *q.max(0).tolist())
    m = mesh_of(type_, v)
    q = m["v"].astype(float)[m["t"]]
    d = np.einsum("ij,ij->i", q[:, 0], np.cross(q[:, 1], q[:, 2])) / 6
    V = d.sum()
    c = (q.sum(1) / 4 * d[:, None]).sum(0) / V if abs(V) > 1 else q.mean((0, 1))
    C = REGISTRY[type_]
    k = MASS_FACTOR.get(type_, 1.0) * C.mass_factor(C.clean(v))
    return m["vol"] * MATERIALS[mat]["rho"] * 1e-9 * k, tuple(map(float, c)), tuple(map(float, m["bbox"]))


def inertia(type_, v, mat=None):
    """(質量 kg, 重心（部品座標）, 外接箱)。配管とケーブルは寸法の式、ほかは画面に出る値（CAD の体積から求めた値）と同じ"""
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
        elif t == "utube":
            C = REGISTRY["utube"]
            g, r = C.geo(v), v["Di"] / 2 + v["t"] + 50
            put(i, nm, "U 字管束を引き抜く空間", (g["xs"] - 1.05 * g["L1"], -r, v["hs"] - r), (g["xc"] - 25, r, v["hs"] + r))
        elif t == "vrecip":
            C = REGISTRY["vrecip"]
            g, r = C.geo(v), max(C.Do(v, k) for k in range(1, int(v["n"]) + 1)) / 2 + 50
            z = g["z2"] + 110 + .1 * v["B1"]
            put(i, nm, "ピストンとロッドを上へ引き抜く空間", (g["x"][0] - r, -r, z), (g["x"][-1] + r, r, z + v["Hc"] + .9 * v["Lg"]))
        elif t in ("igturbo", "ohturbo"):
            C = REGISTRY[t]
            for q in C.stages(v) if t == "igturbo" else [C.stage(v)]:
                (x, y, z), a = q.port("suc")[0], q.n[0]
                put(i, nm, "吸込管を外して羽根車を抜く空間", (min(x + 5 * a, x + a * .9 * q.D2), y - .5 * q.D2, z - .5 * q.D2), (max(x + 5 * a, x + a * .9 * q.D2), y + .5 * q.D2, z + .5 * q.D2))
        elif t == "panel":
            put(i, nm, "扉を開けて作業する空間", (-v["W"] / 2, -v["D"] / 2 - 800, 0), (v["W"] / 2, -v["D"] / 2 - 40, v["H"]))
        elif t == "filter":
            put(i, nm, "エレメントを抜く空間", (-v["D"] / 2, -v["D"] / 2, v["h"] + v["H"] + 45), (v["D"] / 2, v["D"] / 2, v["h"] + 1.8 * v["H"]))
        elif t == "relief":
            put(i, nm, "安全弁を取り外す空間", (-60, -60, v["H"] + 5), (60, 60, v["H"] + 250))
    return out
