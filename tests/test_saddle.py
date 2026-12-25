"""横置き容器のサドルの局部応力（Zick の方法）と管板の式の検証: 係数の独立な別解、つり合い、有限要素解析との差。
有限要素解析は、ノズルの無い容器（鏡・サドル・当て板つき）の 1/4 に、満水の静水圧だけを掛ける"""
import functools
import math
import cadquery as cq
import numpy as np
import pytest
from crwb.core import REGISTRY, cyl_dir
from crwb.fem import formula, zick
from crwb.fem.mesh import surface, tet_mesh
from crwb.fem.solid import T3, Model, shape_t6
from crwb.parts import exchanger as X
from crwb.standards import MATERIALS


@functools.lru_cache(8)
def vessel(Di, t, TL, ls, wb, hs, h):
    """戻り: dict(節点の座標・応力（円筒座標）、サドルの反力、式の値)"""
    ri, a, z = Di / 2, TL / 2, hs
    ro, R = ri + t, ri + t / 2
    w = cyl_dir(ro, TL, (-a, 0, z), X.X).union(X._dish(ri + t, a, 1, z)).union(X._saddle(ro, ls / 2, z, wb, False)).cut(cyl_dir(ri, TL, (-a, 0, z), X.X).union(X._dish(ri, a, 1, z)))
    P, E, h = tet_mesh(w.intersect(cq.Workplane().box(4 * TL, 4 * Di, 4 * hs, centered=(False, False, True))).val(), h, max_nodes=300000)
    M = Model(P, E, MATERIALS["SGV480"])
    P, F6 = M.X, surface(E)
    c = P[F6][:, :3].mean(1)
    n = np.cross(P[F6[:, 1]] - P[F6[:, 0]], P[F6[:, 2]] - P[F6[:, 0]])
    n /= np.linalg.norm(n, axis=1)[:, None]
    q, x, zz = np.hypot(c[:, 1], c[:, 2] - z), c[:, 0] - a, c[:, 2] - z
    wet = (np.abs(q - ri) < .003 * ri + .5) & (x <= 0) | (x > 0) & (np.abs(np.hypot(q / ri, 2 * x / ri) - 1) < .6 * t / ri)
    wet &= n[:, 1] * c[:, 1] + n[:, 2] * zz + n[:, 0] * np.maximum(x, 0) < 0
    F, f = np.zeros((M.n, 3)), F6[wet]
    for r_, s_ in T3:
        N, dN = shape_t6(r_, s_)
        J = np.einsum("eia,ib->eab", P[f], dN)
        p = 9.81e-6 * (z + ri - np.einsum("i,ei->e", N, P[f][:, :, 2]))
        for i in range(6):
            np.add.at(F, f[:, i], -N[i] * p[:, None] * np.cross(J[:, :, 0], J[:, :, 1]) / 6)
    fx = np.zeros((M.n, 3), bool)
    fx[np.abs(P[:, 0]) < 1e-6, 0] = fx[np.abs(P[:, 1]) < 1e-6, 1] = True
    base = np.abs(P[:, 2]) < 1e-6
    fx[base] |= [False, True, True]
    u, re = M.solve(F, fx)
    S, _ = M.stress(u)
    r, th = np.hypot(P[:, 1], P[:, 2] - z), np.arctan2(P[:, 1], z - P[:, 2])      # th: 底からの角
    C, s = np.cos(th), np.sin(th)
    W = 9810 * (math.pi * ri * ri * TL + math.pi * Di ** 3 / 12) * 1e-9
    shell = (r > ri - 1) & (r < ro + 1)
    return dict(x=P[:, 0], r=r, th=th, shell=shell, sx=S[:, 0], sc=S[:, 1] * C * C + S[:, 2] * s * s + 2 * S[:, 4] * C * s, tau=S[:, 3] * C + S[:, 5] * s, Q=2 * re[base, 2].sum(), W=W, R=R, ri=ri, ro=ro, h=h, n=M.n,
                z=zick.saddle(W / 2, TL, Di / 4, a - ls / 2, R, t, t, wb, 0))


def harmonic(q, x0, y, f):
    """断面 x0 の周上の分布 y のうち、f(θ) の成分（板厚の平均。角度の等しい幅で重み付け）"""
    k = q["shell"] & (np.abs(q["x"] - x0) < .7 * q["h"])
    b = (q["th"][k] / math.pi * 12).astype(int).clip(0, 11)
    m = np.array([y[k][b == i].mean() for i in range(12)])
    t = (np.arange(12) + .5) * math.pi / 12
    return 2 * float((m * f(t)).mean())


LONG = (1000, 10, 10000, 6500, 250, 800, 45)                              # 胴の長さが半径の 20 倍
SHORT = (600, 9, 1800, 1000, 150, 620, 18)                                # 横置き容器の既定の寸法


@pytest.mark.parametrize("a", [LONG, SHORT], ids=["長い容器", "既定の寸法"])
def test_equilibrium(a):
    """つり合い: 反力は水の重さ、支間中央の曲げとせん断は、有限要素解析の断面力と合う"""
    q = vessel(*map(float, a))
    Di, t, TL, ls, wb, *_ = a
    Z = math.pi * q["R"] ** 2 * t
    assert q["Q"] == pytest.approx(q["W"] / 2, rel=.005)
    M = harmonic(q, 0.0, q["sx"], np.cos) * Z
    T = abs(harmonic(q, ls / 4, q["tau"], np.sin)) * math.pi * q["R"] * t      # せん断流 τ=V·sinθ/(πRt)
    V = q["W"] / 2 * ls / 2 / (TL + Di / 3)                               # 支間の 1/4 のせん断力（重さは L+4H/3 に一様）
    print(f"支間中央の曲げ 式 {q['z']['M2'] / 1e6:.3f}、解析 {M / 1e6:.3f} kN·m。せん断力 式 {V:.0f}、解析 {T:.0f} N（節点 {q['n']}）")
    assert abs(M - q["z"]["M2"]) < .06 * q["W"] / 2 * TL / 8 and T == pytest.approx(V, rel=.08)


@pytest.mark.parametrize("a", [LONG, SHORT, (1200, 9, 3000, 1800, 200, 900, 38)], ids=["長い容器", "既定の寸法", "薄く太い容器"])
def test_horn(a):
    """サドルの端部の円周応力。式は最大値の目安で、有限要素解析との比は 0.5〜1.4 倍（実測）"""
    q = vessel(*map(float, a))
    Di, t, TL, ls, wb, *_ = a
    k = (np.abs(q["x"] - ls / 2) < wb) & (np.abs(q["r"] - q["ro"]) < .6) & (np.abs(np.degrees(q["th"]) - 75) < 16)
    s = float(np.abs(q["sc"][k]).max())
    print(f"端部の円周応力 式 {q['z']['horn']:.2f}、解析の最大 {s:.2f} MPa、比 {s / q['z']['horn']:.2f}（節点 {q['n']}）")
    assert .4 < s / q["z"]["horn"] < 1.45


def test_ring_factor():
    """K6・K5 の別解: サドルの角で固定した円弧に、せん断流 Q・sinφ/(πR) を掛けて解いた時の、角の曲げモーメントと底の圧縮力"""
    for deg, k6 in ((120, .0529), (150, .0317)):                          # 公表されている係数の表の値
        b = math.pi - math.radians(deg) / 2
        f = np.linspace(0, b, 20001)
        # 頂部の軸力 N0 と曲げ M0 を未知とし、両端固定（頂部で回転と水平のずれが無い）で決める。R=Q=1
        ms = (1 - np.cos(f) - f * np.sin(f) / 2) / math.pi               # 0〜φ のせん断流が φ の断面に作る曲げ
        y = 1 - np.cos(f)
        A = np.array([[np.trapezoid(np.ones_like(f), f), np.trapezoid(y, f)], [np.trapezoid(y, f), np.trapezoid(y * y, f)]])
        m0, n0 = np.linalg.solve(A, -np.array([np.trapezoid(ms, f), np.trapezoid(ms * y, f)]))
        M = m0 + n0 * y[-1] + ms[-1]
        K = zick.factors(1.0, deg)["K6"]
        print(f"接触角 {deg}°: K6 式 {K:.4f}、円弧の別解 {abs(M):.4f}")
        assert K == pytest.approx(k6, abs=1e-4) and abs(M) == pytest.approx(K, rel=.01)


def test_plate_fem():
    """管板の式の元: 周辺を単純支持した円板の中央の曲げ応力（穴なし）。有限要素解析と比べる"""
    G, T, P = 400, 20, 1.0
    X_, E, _ = tet_mesh(cq.Workplane().circle(G / 2).extrude(T).intersect(cq.Workplane().box(2 * G, 2 * G, 4 * T, centered=(False, False, True))).val(), 13)
    M = Model(X_, E, MATERIALS["SGV480"])
    X_, F6 = M.X, surface(E)
    fx = np.zeros((M.n, 3), bool)
    fx[np.abs(X_[:, 0]) < 1e-6, 0] = fx[np.abs(X_[:, 1]) < 1e-6, 1] = True
    fx[(np.abs(np.hypot(X_[:, 0], X_[:, 1]) - G / 2) < .01) & (np.abs(X_[:, 2] - T / 2) < 3.5), 2] = True
    u, _ = M.solve(M.traction(F6[(np.abs(X_[F6][:, :3, 2] - T) < 1e-6).all(1)], p=P), fx)
    S, _ = M.stress(u)
    k = (np.hypot(X_[:, 0], X_[:, 1]) < 25) & (X_[:, 2] < 1e-6)
    s, th = float(S[k, 0].mean()), 3 * 3.3 / 32 * P * (G / T) ** 2
    print(f"円板の中央の曲げ応力 式 {th:.1f}、解析 {s:.1f} MPa、差 {(s / th - 1) * 100:+.1f}%")
    assert s == pytest.approx(th, rel=.03)
    assert zick.plate(P, G, th / 1.5, 1.0) == pytest.approx(T, rel=1e-9)      # 逆算が合う


@pytest.mark.parametrize("t", ["hvessel", "utube"])
def test_items(t):
    """公式の項目: 既定の寸法で全部の値が出る。圧力を上げると必要板厚が増え、板を薄くすると不適合になる"""
    C = REGISTRY[t]
    v = C.defaults()
    a, b = ({q["name"]: q for q in formula.check(t, v, dict(pd=p), "SGV480")} for p in (.8, 3.0))
    nm = "管板の必要板厚（曲げ）" if t == "utube" else "胴の必要板厚"
    assert a[nm]["state"] == "ok" and b[nm]["val"] > 1.5 * a[nm]["val"]
    assert "サドル支持 端部の円周曲げ" in a and all(math.isfinite(q["val"]) for q in a.values())
    if t == "utube":
        assert "適用規格での確認" in a[nm]["formula"]
        z = {q["name"]: q for q in formula.check(t, C.clean(dict(tt=12)), dict(pd=3.0), "SGV480")}
        assert z[nm]["state"] == "ng"


def test_uplift():
    """U 字管式: 水室が重く重心が片寄るので、軽い側の反力は半分より小さい。2 つの反力の和は重さに等しい"""
    C, v = REGISTRY["utube"], REGISTRY["utube"].defaults()
    from crwb.layout import shape
    m, c, _ = shape.inertia("utube", v, "SGV480")
    Q, q = formula._reaction("utube", v, "SGV480", C.geo(v)["ls"])
    W = 9.81 * m
    assert q == pytest.approx(W / 2 - W * abs(c[0]) / C.geo(v)["ls"], abs=1) and q < .1 * W and Q > .9 * W
    assert next(r for r in formula.check("utube", v, dict(pd=.8), "SGV480") if "軽い側" in r["name"])["state"] == "warn"      # 既定の寸法は、浮く寸前
