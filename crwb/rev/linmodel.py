"""寸法を少し変えた時に表面と稜線がどう動くか（寸法感度）を数値差分で求める"""
from __future__ import annotations
import numpy as np
from scipy.spatial import cKDTree
from ..core import REGISTRY
from ..geom import feature_edges, fine_mesh, sample_surface
from ..parts import unit as _parts  # noqa: F401 別プロセスでも部品を登録する


def _geo(a):
    type_, v, surf = a
    try:
        e = feature_edges(type_, v)
        m = fine_mesh(type_, v) if surf else None
        return e, m
    except Exception:
        return None


def step_of(p, v):
    d = max(abs(v[p.key]) * .012, (p.hi - p.lo) * 2e-4, .15 if p.unit == "mm" else .2)
    return d if v[p.key] + d <= p.hi else -d


class LinModel:
    def __init__(s, type_, values, keys, pool=None, n=40000, progress=None):
        s.type, s.keys = type_, []
        cls = REGISTRY[type_]
        s.v = cls.clean(values)
        P = {p.key: p for p in cls.params}
        jobs, info = [(type_, s.v, True)], []
        for k in keys:
            if P[k].kind != "float":
                continue
            for sg in (1, -1):
                d = sg * step_of(P[k], s.v)
                try:
                    q = cls.clean({**s.v, k: s.v[k] + d})
                except ValueError:
                    continue
                jobs.append((type_, q, True))
                info.append((k, d))
                break
        if pool:
            fs = [pool.submit(_geo, j) for j in jobs]
            R = []
            for i, f in enumerate(fs):
                R.append(f.result())
                if progress:
                    progress((i + 1) / len(fs))
        else:
            R = [_geo(j) for j in jobs]
        if R[0] is None:
            raise ValueError("現在の寸法で形状を作れません")
        s.edge, s.mesh = R[0]
        s.E = s.edge["p"].astype(float)
        s.S, s.N, _ = sample_surface(s.mesh, n)
        DE, DS = [], []
        diag = np.linalg.norm(np.ptp(s.mesh["v"], axis=0))
        for (k, d), r in zip(info, R[1:]):
            if r is None:
                continue
            e, m = r
            lim = max(8 * abs(d), diag * .01)
            q = e["p"].astype(float)
            di, i = cKDTree(q).query(s.E)
            t = s.edge["t"].astype(float)
            w = q[i] - s.E
            w -= (w * t).sum(1, keepdims=True) * t
            w[(di > lim)] = 0
            DE.append(w / d)
            qs, qn, _ = sample_surface(m, n * 2, 1)
            di, i = cKDTree(np.c_[qs, qn * lim]).query(np.c_[s.S, s.N * lim])   # 向きの近い面どうしを対応させる
            h = ((qs[i] - s.S) * qn[i]).sum(1)
            h[di > 2 * lim] = 0
            DS.append(h[:, None] * qn[i] / d)
            s.keys.append(k)
        s.DE = np.array(DE).reshape(len(s.keys), -1, 3)
        s.DS = np.array(DS).reshape(len(s.keys), -1, 3)
        s.near = diag * .004
        s.tE, s.tS = cKDTree(s.E), cKDTree(s.S)

    def edge_disp(s, p):
        return s.DE[:, s.tE.query(p)[1]]

    def surf_disp(s, p):
        _, i = s.tS.query(p, k=5)
        return np.median(s.DS[:, i], axis=2)
