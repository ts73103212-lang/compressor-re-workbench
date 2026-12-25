"""保温・内容物の質量と重心、検証の条件。手計算と数値積分に比べる"""
import math
import numpy as np
import pytest
from crwb.core import REGISTRY
from crwb.layout import mech, network, search, state, weight
from crwb.layout.piping_fe import Frame, G0, add_line, section
from crwb.parts.unit import get_unit
from crwb.perf import system
from test_layout_physics import AL, E, RHO, proj

C = weight.cond(dict(ins=1))


def grid(f, lo, hi, n=160):
    """箱の中を細かく分けて、f が真の所の体積 m³ と重心 mm を数える"""
    g = [np.linspace(a, b, n + 1)[:-1] + (b - a) / n / 2 for a, b in zip(lo, hi)]
    X = np.stack(np.meshgrid(*g, indexing="ij"), -1).reshape(-1, 3)
    k = f(X)
    return k.sum() * np.prod(np.subtract(hi, lo)) / n ** 3 * 1e-9, X[k].mean(0)


@pytest.mark.parametrize("D,z", [(560, 400), (560, 50), (1200, 2000)])
def test_upright(D, z):
    """立形容器の液。実測の誤差は体積 0.02%、重心 0.1 mm 以下（分割数による）"""
    f = lambda X: ((X[:, 0] ** 2 + X[:, 1] ** 2 <= (D / 2) ** 2) & (X[:, 2] >= 0)) | ((X[:, 2] < 0) & (4 * (X[:, 0] ** 2 + X[:, 1] ** 2) / D ** 2 + (X[:, 2] / (D / 4)) ** 2 <= 1))
    V, c = grid(f, (-D / 2, -D / 2, -D / 4), (D / 2, D / 2, z))
    v, h = weight.upright(D, z)
    assert v == pytest.approx(V, rel=2e-3) and h == pytest.approx(c[2], abs=.002 * D)


@pytest.mark.parametrize("h", (60, 300, 480, 600))
def test_lying(h):
    D, TL = 600, 1800
    e = lambda X: np.maximum(np.abs(X[:, 0]) - TL / 2, 0)
    f = lambda X: (X[:, 2] <= h - D / 2) & (4 * (X[:, 1] ** 2 + X[:, 2] ** 2) / D ** 2 + (e(X) / (D / 4)) ** 2 <= 1)
    V, c = grid(f, (-TL / 2 - D / 4, -D / 2, -D / 2), (TL / 2 + D / 4, D / 2, h - D / 2))
    v, z = weight.lying(D, TL, h)
    assert v == pytest.approx(V, rel=4e-3) and z == pytest.approx(c[2], abs=.8)
    if h == D:
        from crwb.layout.catalog import shell_vol
        assert v == pytest.approx(shell_vol(D, TL), rel=1e-12) and abs(z) < 1e-9


def test_insulation_by_hand():
    """80A の直管 1 m: 保温材 π/4(0.1891²−0.0891²)×120 + 外装 π×0.1891×3.2 = 4.522 kg"""
    assert weight.sleeve(89.1, C) == pytest.approx(math.pi / 4 * (.1891 ** 2 - .0891 ** 2) * 120 + math.pi * .1891 * 3.2, rel=1e-12) == pytest.approx(4.523, abs=2e-3)
    v = REGISTRY["line"].clean(REGISTRY["line"].defaults() | dict(dn=80, path=[[0, 0, 0], [2000, 0, 0]], e1="溶接", e2="溶接"))
    m, c = weight.insulation("line", v, C)
    assert m == pytest.approx(2 * 4.523, rel=1e-3) and c == pytest.approx((1000, 0, 0))


def test_sagging_with_insulation():
    """両端固定のはりの中央のたわみ w L⁴/384EI は、保温の重さの分だけ増える"""
    s, L = section(89.1, 5.5), 6000.0
    out = []
    for w in (0.0, weight.sleeve(89.1, C) * 1e-6):
        f = Frame()
        ns, *_ = add_line(f, [("L", np.zeros(3), np.array([L, 0, 0.]))], s, 120, E, step=250, rho=RHO, w=w, alpha=AL)
        f.fix[ns[0]] = f.fix[ns[-1]] = (0, 0, 0)
        r = f.solve([dict(gravity=1)])[0][0]
        k = min(ns, key=lambda q: abs(f.X[q][0] - L / 2))
        out.append(-r["u"][k, 2])
        assert out[-1] == pytest.approx((RHO * s["A"] + w) * G0 * L ** 4 / 384 / E / s["I"], rel=1e-6)
    assert out[1] / out[0] == pytest.approx(1 + weight.sleeve(89.1, C) / (RHO * s["A"] * 1e6), rel=1e-6)


def net(p, lay=None):
    ref, V = search.solved(p, lay)
    U = get_unit(ref)
    pl = U.place(V)
    n = network.build(U, V, pl)
    return U, V, pl, n, state.assign(n, U.spec["kind"], p["op"], system.run(U.spec["kind"], V, p["op"]), V)


@pytest.mark.parametrize("u", ["unit_screw", "unit_recip"])
def test_support_force(u):
    """条件を渡さない時は、機器の口が受ける重さは条件を足す前と同じ。保温を入れると、両端で受ける重さが保温の質量だけ増える。
    実測の差は 0.4% 以下（曲がりを折れ線で表すため）。ティーのある系は、はりの枝を母管の中心から数えるので 2.0% まで重く出る（安全側）"""
    U, V, pl, n, st = net(proj(u))
    W = lambda c: [sum(q["Fv"][2] for q in m["nozzle"]) if m["ok"] and not m["support"] else None for m in mech.analyze(U, V, pl, n, st, cond=c)]
    a, b, c = W(None), W({}), W(dict(ins=1, tmin=0))
    assert a == b and any(a)
    k = 0
    for g, x, y in zip(mech.groups(n), a, c):
        m = sum(weight.insulation(n.types[i], V[i], C)[0] for i in g if weight.lagged(n, st, i, weight.cond(dict(ins=1, tmin=0))))
        if x is not None and m:
            k += 1
            assert x - y == pytest.approx(m * G0 / 1000, rel=.025 if any(n.types[i] == "tee" for i in g) else 5e-3), g
    assert k >= 5


def test_cog_by_hand():
    """運転時の質量 = 空 + 内容物。重心は 1 次モーメントの釣り合い"""
    p = proj("unit_screw")
    r = search.check(p, {}, False)
    g = r["cog"]
    assert g["run"]["m"] == pytest.approx(g["m"] + g["run"]["con"]) and g["ins"] == 0 and g["run"]["liq"] > 100
    U, V, pl, n, st = net(p)
    q = next(i for i in g["items"] if i["iid"] == "sep" and i["what"] == "油")
    s = V["sep"]
    h = s["z5"] + s["c5"] / 2
    assert q["m"] == pytest.approx(870 * (math.pi / 4 * s["Di"] ** 2 * h + math.pi / 24 * s["Di"] ** 3) * 1e-9)
    T = weight.tally(U, V, pl, n, st, p["op"]["gas"], weight.cond())
    assert np.allclose(np.array(g["p"]) * g["m"] + T["con"][1], np.array(g["run"]["p"]) * g["run"]["m"])
    r2 = search.check(p, dict(cond=dict(ins=1)), False)
    hot = {i["iid"] for i in r2["cog"]["items"] if i["what"] == "保温"}
    assert r2["cog"]["ins"] > 10 and {"sep", "p_dis"} <= hot and not {"p_suc", "l_w1"} & hot
    assert r2["cog"]["m"] == pytest.approx(g["m"] + r2["cog"]["ins"])


def test_unknown_is_not_zero():
    """圧縮機とつながっていない容器の内容物は「判定できない」と出し、0 kg とは扱わない"""
    X = [dict(iid="x1", type="hvessel", name="受槽", place=dict(p=[0, 300, 214], z=[0, 0, 1], x=[1, 0, 0], on="", rot=0))]
    r = search.check(proj("unit_screw", extra=X, values=dict(x1=dict(Di=300.0, TL=700.0, ls=300.0, wb=60.0, hs=420.0, x1=150.0, x2=550.0, x3=350.0, dn1=50, dn2=50, dn3=25))), {}, False)
    q = next(i for i in r["items"] if i["name"] == "内容物の重さが決まらない機器")
    assert q["state"] == "na" and "受槽" in q["why"] and r["cog"]["unknown"] == ["受槽"]


def test_conditions():
    assert weight.clean(dict(ins=1, t=50, rho="80")) == dict(ins=1, rho=80)
    for bad in (dict(t=-1), dict(rho="x"), dict(zzz=1)):
        with pytest.raises(ValueError):
            weight.clean(bad)
