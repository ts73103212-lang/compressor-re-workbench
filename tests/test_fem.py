"""応力解析の理論解との照合"""
import math
import cadquery as cq
import numpy as np
import pytest
from crwb.fem import rotor
from crwb.fem.mesh import surface, tet_mesh
from crwb.fem.solid import Model, mises
from crwb.standards import MATERIALS

MAT = dict(E=206.0, nu=.3, rho=7850, sy=300, su=500, sf=200)
REPORT = {}


def near(a, b, tol, name=""):
    e = a / b - 1
    print(f"{name}: 計算 {a:.4g} 理論 {b:.4g} 差 {e * 100:+.2f}%")
    assert abs(e) < tol, (name, a, b)


def quarter(a, b, L, h):
    s = cq.Workplane().circle(b).circle(a).extrude(L).intersect(cq.Workplane().box(4 * b, 4 * b, 4 * L, centered=(False, False, True))).val()
    X, E, _ = tet_mesh(s, h)
    M = Model(X, E, MAT)
    f = np.abs(M.X) < 1e-6
    return M, E, f


def cyl(S, X):
    """円筒座標の周応力"""
    t = np.arctan2(X[:, 1], X[:, 0])
    c, s = np.cos(t), np.sin(t)
    return S[:, 0] * s * s + S[:, 1] * c * c - 2 * S[:, 3] * s * c


def test_lame():
    a, b, p = 50, 80, 10
    M, E, f = quarter(a, b, 20, 7)
    F6 = surface(E)
    r = np.hypot(M.X[F6][:, :3, 0], M.X[F6][:, :3, 1])
    u, _ = M.solve(M.traction(F6[(np.abs(r - a) < .05).all(1)], p=p), f)
    S, _ = M.stress(u)
    R = np.hypot(M.X[:, 0], M.X[:, 1])
    near(cyl(S, M.X)[np.abs(R - a) < .01].mean(), p * (b * b + a * a) / (b * b - a * a), .01, "厚肉円筒 内面の周応力")


def test_disk():
    a, b, w = 25, 150, 10000 * 2 * math.pi / 60
    M, E, f = quarter(a, b, 10, 8)
    f[:, 2] = np.abs(M.X[:, 2]) < 1e-6
    u, _ = M.solve(M.body(omega=w), f)
    S, _ = M.stress(u)
    R = np.hypot(M.X[:, 0], M.X[:, 1])
    nu, rho = .3, 7850e-12
    near(cyl(S, M.X)[np.abs(R - a) < .01].mean(), (3 + nu) / 4 * rho * w * w * (b * b + (1 - nu) / (3 + nu) * a * a), .015, "回転円板 内周の周応力")


def beam():
    X, E, _ = tet_mesh(cq.Workplane().box(400, 20, 30, centered=(False, True, True)).val(), 10)
    M = Model(X, E, MAT)
    return M, E, np.repeat((np.abs(M.X[:, 0]) < 1e-6)[:, None], 3, 1)


def test_beam():
    M, E, f = beam()
    F6 = surface(E)
    e = F6[(np.abs(M.X[F6][:, :3, 0] - 400) < 1e-6).all(1)]
    u, _ = M.solve(M.traction(e, t=(0, 0, -1000 / 600)), f)
    I = 20 * 30 ** 3 / 12
    G = 206e3 / 2.6
    near(-u[np.abs(M.X[:, 0] - 400) < 1e-6, 2].mean(), 1000 * 400 ** 3 / 3 / 206e3 / I + 1000 * 400 * 1.2 / G / 600, .01, "片持ち梁 たわみ")


def test_modes():
    M, E, f = beam()
    q = M.modes(f, 3)[0]
    c = 1.8751 ** 2 / 2 / math.pi / 400 ** 2
    for k, (h, nm) in enumerate(((20, "弱軸"), (30, "強軸"))):
        near(q[k], c * math.sqrt(206e3 / 7850e-12 * h * h / 12), .012, "片持ち梁 固有振動数 " + nm)


def test_shaft_critical():
    L, d, E, rho = 1000, 40, 206e9, 7850
    z, K, M, G = rotor.build([(L, d)], [], [(0, 1e14), (L, 1e14)], E, .3, rho, n_per=20)
    c, _ = rotor.criticals(K, M, G)
    near(c[0], math.pi ** 2 * math.sqrt(E * (.04 ** 2 / 16) / rho) * 60 / 2 / math.pi, .01, "単純支持軸 1次危険速度")


def test_part_cylinder():
    """標準条件の解析が一通り動き、つり合いと判定が得られる"""
    from crwb.core import REGISTRY
    from crwb.fem.run import analyze
    r = analyze("cylinder", REGISTRY["cylinder"].defaults(), dict(ps=.6, pd=3.6, pd_max=3.6), "FCD450", quality="coarse")["summary"]
    assert 5 < r["p99"] <= r["vmax"] < 200 and r["state"] in ("ok", "warn")


def test_no_constraint():
    M, E, f = beam()
    with pytest.raises(ValueError):
        M.solve(np.zeros((M.n, 3)), np.zeros_like(f))


def test_low_memory(monkeypatch):
    """空きメモリが足りない時の反復法が、直接法と同じ答えになる"""
    import psutil
    M, E, f = beam()
    F = M.body(g=(0, 0, -9810))
    a, _ = M.solve(F, f)
    monkeypatch.setattr(psutil, "virtual_memory", lambda: type("A", (), dict(available=1e5)))
    b, _ = M.solve(F, f)
    assert np.abs(a - b).max() < 1e-4 * np.abs(a).max()


def test_excluded_note():
    """評価から除いた高い応力を黙って隠さない"""
    from crwb.fem.run import excluded_note
    assert excluded_note(0, 500, 100, 280) is None
    assert excluded_note(5, 105, 100, 280) is None
    assert "150 MPa" in excluded_note(5, 150, 100, 280)
    assert "必ず確認" in excluded_note(5, 300, 100, 280)
