"""ロータの横振動: Timoshenko 梁 + ジャイロ + 軸受ばね。危険速度とキャンベル線図"""
from __future__ import annotations
import math
import numpy as np
from scipy.linalg import eig, eigh


def _elem(L, d, E, nu, rho):
    A, I = math.pi * d * d / 4, math.pi * d ** 4 / 64
    Gm = E / 2 / (1 + nu)
    ph = 12 * E * I / (Gm * A * .886 * L * L)
    k = E * I / ((1 + ph) * L ** 3) * np.array([[12, 6 * L, -12, 6 * L], [6 * L, (4 + ph) * L * L, -6 * L, (2 - ph) * L * L], [-12, -6 * L, 12, -6 * L], [6 * L, (2 - ph) * L * L, -6 * L, (4 + ph) * L * L]])
    m = rho * A * L / 420 * np.array([[156, 22 * L, 54, -13 * L], [22 * L, 4 * L * L, 13 * L, -3 * L * L], [54, 13 * L, 156, -22 * L], [-13 * L, -3 * L * L, -22 * L, 4 * L * L]])
    r = rho * I / 30 / L * np.array([[36, 3 * L, -36, 3 * L], [3 * L, 4 * L * L, -3 * L, -L * L], [-36, -3 * L, 36, -3 * L], [3 * L, -L * L, -3 * L, 4 * L * L]])
    return k, m, r


def build(segs, discs, brgs, E=206e9, nu=.3, rho=7850, n_per=4):
    """segs: [(長さ, 外径)] mm。discs: [(位置mm, 質量kg, Ip, It kg·m2)]。brgs: [(位置mm, 剛性 N/m)]"""
    z = [0.0]
    ds = []
    pts = sorted({round(p, 4) for p, *_ in list(discs) + list(brgs)})
    cur = 0.0
    for L, d in segs:
        cuts = [cur] + [p for p in pts if cur + 1e-3 < p < cur + L - 1e-3] + [cur + L]
        for a, b in zip(cuts, cuts[1:]):
            m = max(1, min(n_per, int((b - a) / max(d * .4, 5)) + 1))
            for i in range(m):
                z.append(a + (b - a) * (i + 1) / m)
                ds.append(d)
        cur += L
    z = np.array(z) / 1000
    n = len(z)
    K, M, Gy = (np.zeros((2 * n, 2 * n)) for _ in range(3))
    for i, d in enumerate(ds):
        k, m, r = _elem(z[i + 1] - z[i], d / 1000, E, nu, rho)
        s = slice(2 * i, 2 * i + 4)
        K[s, s] += k
        M[s, s] += m + r
        Gy[s, s] += 2 * r                                             # Ip = 2 It（細長要素）
    at = lambda p: int(np.argmin(np.abs(z - p / 1000)))
    for p, m, Ip, It in discs:
        i = at(p)
        M[2 * i, 2 * i] += m
        M[2 * i + 1, 2 * i + 1] += It
        Gy[2 * i + 1, 2 * i + 1] += Ip
    for p, k in brgs:
        K[2 * at(p), 2 * at(p)] += k
    return z, K, M, Gy


def whirl(K, M, Gy, w, n=4):
    """回転速度 w[rad/s] での前向き・後向きふれまわり固有振動数[Hz]。複素表示 M u'' - i w G u' + K u = 0"""
    N = len(K)
    A = np.block([[np.zeros((N, N)), np.eye(N)], [np.linalg.solve(M, K), w * np.linalg.solve(M, Gy)]])   # u = U e^{iλt}: λ²M - λ w G - K = 0
    lam = np.real(np.linalg.eigvals(A))
    f = np.sort(lam[lam > 1]) / 2 / np.pi
    b = np.sort(-lam[lam < -1]) / 2 / np.pi
    return f[:n], b[:n]


def criticals(K, M, Gy, n=4):
    """同期前向き危険速度[rpm]とモード: K φ = ω²(M - G) φ"""
    w, V = eig(K, M - Gy)
    w = np.real(np.where(np.abs(w.imag) < 1e-6 * np.abs(w), w, -1))
    ok = np.nonzero((w > 1) & np.isfinite(w))[0]
    ok = ok[np.argsort(w[ok])][:n]
    return np.sqrt(w[ok]) * 60 / 2 / np.pi, np.real(V[:, ok])[0::2]


def analyze(segs, discs, brgs, rpm, mat):
    z, K, M, G = build(segs, discs, brgs, mat["E"] * 1e9, mat["nu"], mat["rho"])
    cr, md = criticals(K, M, G)
    ws = np.linspace(0, rpm * 1.5, 13)
    f, b = zip(*(whirl(K, M, G, w * 2 * np.pi / 60, 3) for w in ws))
    md = md / np.maximum(np.abs(md).max(0), 1e-12)
    ks = np.geomspace(1e7, 1e10, 13)                                    # 軸受剛性を変えた危険速度マップ
    cm = []
    for k in ks:
        _, K2, M2, G2 = build(segs, discs, [(p, k) for p, _ in brgs], mat["E"] * 1e9, mat["nu"], mat["rho"])
        c, _ = criticals(K2, M2, G2, 3)
        cm.append((list(map(float, c)) + [None] * 3)[:3])
    sep = [abs(c / rpm - 1) for c in cr]
    s = min(sep) if sep else 1
    return dict(z=(z * 1000).tolist(), modes=md.T.tolist(), criticals=[float(c) for c in cr], rpm=rpm, sep=float(s), state="ok" if s >= .2 else ("warn" if s >= .1 else "ng"), campbell=dict(rpm=ws.tolist(), f=[list(map(float, q)) for q in f], b=[list(map(float, q)) for q in b]), cmap=dict(k=ks.tolist(), n=cm), segs=segs, discs=[list(d) for d in discs], brgs=[list(q) for q in brgs])


def from_unit(kind, V, op, k_brg=None):
    from ..core import build_shape, REGISTRY
    from ..standards import MATERIALS
    st = MATERIALS["SCM440(調質)"]
    if "comp" in V:
        raise ValueError("圧縮機本体の軸の寸法が部品に無いため、危険速度は判定できません")
    if kind == "screw":
        from ..parts.profile import rotor_profiles
        m = V["male"]
        r = rotor_profiles(m["D"], m["A"], m["z1"], m["z2"])
        dl = 2 * r["rroot1"] * 1.06                                      # 歯部の等価曲げ径
        rho_extra = max((math.pi * r["R1"] ** 2 - r["A1"] * m["z1"]) - math.pi * dl ** 2 / 4, 0) * m["L"] * 7.85e-6
        segs = ([(m["ld"], m["dd"])] if m["ld"] > 0 else []) + [(m["lj"], m["dj"]), (m["L"], dl), (m["lj"], m["dj"])]
        z0 = m["ld"] + m["lj"]
        discs = [(z0 + m["L"] * f, rho_extra / 4, rho_extra / 4 * (m["D"] / 2000) ** 2 * .6, rho_extra / 4 * (m["D"] / 2000) ** 2 * .35) for f in (.125, .375, .625, .875)]
        if m["ld"] > 0:
            mc = V["coupling"]["D"] ** 2 * V["coupling"]["L"] * 7.85e-6 * .25
            discs.append((m["ld"] * .3, mc / 2, mc / 2 * (V["coupling"]["D"] / 2000) ** 2 * .5, mc / 2 * (V["coupling"]["D"] / 2000) ** 2 * .25))
        k = k_brg or 5e8
        brgs = [(z0 - m["lj"] * .5, k), (z0 + m["L"] + m["lj"] * .5, k)]
        return analyze(segs, discs, brgs, op["rpm"], st)
    if kind == "turbo":
        from ..parts.turbo import PinionShaft
        p = V["pinion"]
        segs = [tuple(s) for s in PinionShaft.segments(p)]
        discs = []
        Ltot = sum(s[0] for s in segs)
        for iid, left in (("imp2", True), ("imp1", False)):
            if left and p["ends"] == 1:
                continue
            i = V[iid]
            rho = MATERIALS["SUS630(H1025)"]["rho"] * 1e-9
            s = build_shape("impeller", {q.key: i[q.key] for q in REGISTRY["impeller"].params})
            I = np.array(s.matrixOfInertia(s) if hasattr(s, "matrixOfInertia") else np.zeros((3, 3)))
            ms = s.Volume() * rho
            cz = s.Center().z + i["td"] + i["hb"]
            pos = p["li"] - cz if left else Ltot - p["li"] + cz
            discs.append((min(max(pos, 1), Ltot - 1), ms, I[2, 2] * rho * 1e-6, I[0, 0] * rho * 1e-6))
        g0 = sum(s[0] for s in segs[:-4]) if p["ends"] == 2 else p["lj"]
        k = k_brg or 1.2e8
        brgs = [(g0 - p["lj"] / 2, k), (g0 + p["lg"] + p["lj"] / 2, k)]
        return analyze(segs, discs, brgs, op["rpm"], st)
    raise ValueError("レシプロ圧縮機ではロータ危険速度の代わりにクランク軸の応力解析・トルク変動を使ってください")
