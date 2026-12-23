"""スクリュロータ歯形。
雄歯形は非対称楕円弧で定義し、雌歯形は雄を創成運動させた包絡で数値的に求める
（メーカ固有の歯形ではない。実機歯形の座標がある場合は点列で差し替える）。"""
from __future__ import annotations
import functools, math
import numpy as np


def _poly_area(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


@functools.lru_cache(maxsize=64)
def rotor_profiles(D1: float, A: float, z1: int, z2: int, asym: float = 0.7, clr: float = 0.0, n: int = 48):
    """戻り: dict(male, female: 1 周の点列(N,2), r1p, r2p, R1, R2, A1, A2: 歯溝面積)"""
    r1p, r2p = A * z1 / (z1 + z2), A * z2 / (z1 + z2)
    R1 = D1 / 2
    add = R1 - r1p
    if add <= 0.05 * R1:
        raise ValueError("雄ロータ外径に対して軸間距離が大きすぎ、歯がかみ合いません")
    if A - R1 < 0.18 * D1:
        raise ValueError("軸間距離が小さすぎ、雌ロータの歯底が軸より細くなります")
    fa = 0.10 * add                      # 雌歯先の余盛
    R2 = r2p + fa
    pitch = 2 * math.pi / z1
    b1 = min(add, 0.60 * pitch / 2 * r1p * 1.15)           # 前進側の接線方向半軸
    b2 = b1 * asym
    # 雄 1 歯: ピッチ円上中心の楕円弧 -> 極座標 r(θ)
    t = np.linspace(-math.pi / 2, math.pi / 2, 4 * n)
    ex = r1p + add * np.cos(t)
    ey = np.where(t < 0, b2, b1) * np.sin(t)
    th, r = np.arctan2(ey, ex), np.hypot(ex, ey)
    rr1 = A - R2 - 0.002 * D1
    # 歯元: ピッチ円から歯底円へ滑らかに落とす
    tw = 0.10 * pitch
    grid = np.linspace(-pitch / 2, pitch / 2, 6 * n, endpoint=False)
    rm = np.empty_like(grid)
    lo, hi = th[0], th[-1]
    for i, g in enumerate(grid):
        if lo <= g <= hi:
            rm[i] = np.interp(g, th, r)
        else:
            s = min(1.0, (lo - g if g < lo else g - hi) / tw)
            e = r[0] if g < lo else r[-1]
            rm[i] = e + (rr1 - e) * (s * s * (3 - 2 * s))
    ang = np.concatenate([grid + k * pitch for k in range(z1)])
    rad = np.tile(rm, z1)
    male = np.c_[rad * np.cos(ang), rad * np.sin(ang)]
    # 雌: 雄 1 歯を創成運動させ、各極角での最小半径を取る
    p2 = 2 * math.pi / z2
    nb = 6 * n
    g2 = np.linspace(-p2 / 2, p2 / 2, nb, endpoint=False)
    rf = np.full(nb, R2)
    fine = np.linspace(-pitch / 2, pitch / 2, 1200)
    rfine = np.interp(fine, grid, rm, period=pitch)
    phis = np.linspace(-1.3 * pitch, 1.3 * pitch, 900)
    for ph in phis:
        x = rfine * np.cos(fine + ph) - A
        y = rfine * np.sin(fine + ph)
        # 雌座標: 中心 A、逆回転 ph*z1/z2。基準方向は -x
        q = np.arctan2(-y, -x) + ph * z1 / z2
        rq = np.hypot(x, y)
        m = (rq < R2) & (q > -p2 / 2) & (q < p2 / 2)
        if m.any():
            idx = np.clip(((q[m] + p2 / 2) / p2 * nb).astype(int), 0, nb - 1)
            np.minimum.at(rf, idx, rq[m])
    # ビン量子化の凹凸をならす
    k = np.ones(5) / 5
    rf = np.minimum(R2, np.convolve(np.r_[rf[-2:], rf, rf[:2]], k, "valid"))
    rf = np.minimum(R2, rf - clr)
    ang2 = np.concatenate([g2 + j * p2 for j in range(z2)])
    rad2 = np.tile(rf, z2)
    female = np.c_[rad2 * np.cos(ang2), rad2 * np.sin(ang2)]
    A1 = (math.pi * R1 ** 2 - _poly_area(male)) / z1
    A2 = (math.pi * R2 ** 2 - _poly_area(female)) / z2
    return dict(male=male, female=female, r1p=r1p, r2p=r2p, R1=R1, R2=R2, A1=A1, A2=A2, rroot1=float(rm.min()),
                rroot2=float(rf.min()))
