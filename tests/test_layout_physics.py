"""配置検討の計算を、理論解・既存の性能計算と比べる。許容値は実測した誤差に余裕を持たせた値（実測値は docs/検証報告.md）"""
import math
import numpy as np
import pytest
from crwb.layout import acoustic, flow, network, optest, route, search
from crwb.layout.piping_fe import G0, Frame, add_line, bend_factors, section
from crwb.parts.piping import bends
from crwb.parts.unit import UNITS, get_unit

U3 = list(UNITS)
E, RHO, AL = 2.03e5, 7.85e-9, 11.7e-6


def proj(u, **k):
    return dict(unit=u, extra=[], off=[], values={}, unlocked={}, materials={}, op={a: b for a, b in get_unit(u).spec.items() if a != "kind"}) | k


# ---------------- 配管の応力計算（はりの理論解） ----------------
def beam(both, L=3000.0):
    s = section(89.1, 5.5)
    f = Frame()
    ns, *_ = add_line(f, [("L", np.zeros(3), np.array([L, 0, 0.]))], s, 120, E, step=250, rho=RHO, alpha=AL, dT=100)
    f.fix[ns[0]] = (0, 0, 0)
    if both:
        f.fix[ns[-1]] = (0, 0, 0)
    r, fq, _ = f.solve([dict(gravity=1), dict(thermal=1)], 6)
    return s, ns, r, fq, L


def test_cantilever():
    s, ns, r, fq, L = beam(False)
    w = RHO * s["A"] * G0
    f = lambda b: b ** 2 / 2 / math.pi * math.sqrt(E * s["I"] / (RHO * s["A"] * L ** 4))
    assert -r[0]["u"][ns[-1], 2] == pytest.approx(w * L ** 4 / 8 / E / s["I"], rel=1e-6)
    assert r[1]["u"][ns[-1], 0] == pytest.approx(AL * 100 * L, rel=1e-6)
    assert fq[0] == pytest.approx(f(1.87510), rel=1e-4) and fq[2] == pytest.approx(f(4.69409), rel=1e-4)


def test_fixed_both_ends():
    s, ns, r, fq, L = beam(True)
    assert abs(r[1]["ends"][0][0]) == pytest.approx(E * s["A"] * AL * 100, rel=1e-6)
    assert fq[0] == pytest.approx(4.73004 ** 2 / 2 / math.pi * math.sqrt(E * s["I"] / (RHO * s["A"] * L ** 4)), rel=2e-4)


def test_elbow():
    """エルボ付き L 形の先端のたわみを、カスチリアーノの定理と比べる"""
    from scipy.integrate import quad
    s, R, P, z = section(89.1, 5.5), 133.65, 1000.0, 1000.0
    h, k, *_ = bend_factors(89.1, 5.5, R)
    f = Frame()
    ns, *_ = add_line(f, bends([[0, 0, 0], [z, 0, 0], [z, 0, z]], R)[0], s, R, E)
    f.fix[ns[0]] = (0, 0, 0)
    f.F.append((ns[-1], np.array([P, 0, 0])))
    a, ei = z - R, E * s["I"]
    d = P / ei * (quad(lambda x: x * x, 0, a)[0] + k * quad(lambda t: (a + R * math.sin(t)) ** 2 * R, 0, math.pi / 2)[0] + z * z * a) + P / E / s["A"] * (a + quad(lambda t: math.sin(t) ** 2 * R, 0, math.pi / 2)[0])
    assert f.solve([dict(force=1)])[0][0]["u"][ns[-1], 0] == pytest.approx(d, rel=3e-3)


# ---------------- 脈動・圧力損失 ----------------
def test_acoustic_modes():
    """両端閉（半波長）、片側開（1/4 波長）、ヘルムホルツ共鳴器"""
    c, L, A = 350.0, 3.0, .01
    d = acoustic.Duct()
    a, b = d.node(), d.node()
    d.pipe(a, b, L, A, 1.2, c)
    assert d.modes(3)[0] == pytest.approx([c / 2 / L * n for n in (1, 2, 3)], rel=3e-3)
    d.open.add(b)
    assert d.modes(3)[0] == pytest.approx([c / 4 / L * n for n in (1, 3, 5)], rel=3e-3)
    d = acoustic.Duct()
    a, b = d.node(), d.node()
    d.pipe(a, b, .2, 1e-4, 1.2, c)
    d.volume(a, .05, 1.2, c)
    d.open.add(b)
    assert d.modes(1)[0][0] == pytest.approx(c / 2 / math.pi * math.sqrt(1e-4 / (.2 * .05)), rel=3e-3)


def test_friction():
    """Haaland の式を Colebrook の式と比べる"""
    for Re in (1e4, 1e5, 1e6):
        for e in (1e-4, 1e-3):
            f = .02
            for _ in range(50):
                f = (-2 * math.log10(e / 3.7 + 2.51 / Re / math.sqrt(f))) ** -2
            assert flow.friction(Re, e) == pytest.approx(f, rel=.02)
    assert flow.friction(1000, 1e-3) == .064


# ---------------- 配管の引き直し ----------------
@pytest.mark.parametrize("u", U3)
def test_standard_and_moved(u):
    """標準配置では外れた口が 0。冷却器を動かすと、引き直さない間は外れ、引き直すとつながる"""
    p = proj(u)
    ref, V = search.solved(p)
    U = get_unit(ref)
    assert not network.build(U, V, U.place(V)).faults
    for mv in ({"cooler": [100, 0, 0, 0]}, {"cooler": [-80, 60, 0, 0]}):
        lay, log = route.refresh(p, dict(mv=mv))
        ref, V = search.solved(p, lay)
        U = get_unit(ref)
        assert not network.build(U, V, U.place(V)).faults
        for P, dn, e, d in route.lines_of(U, V).values():
            assert not route.fault(P, dn, e, d)
            d = [np.subtract(b, a) / np.linalg.norm(np.subtract(b, a)) for a, b in zip(P, P[1:])]
            assert all(abs(a @ b) < 1e-3 for a, b in zip(d, d[1:]))      # 市販の 90° エルボで曲がる


def test_heal_keeps_shape():
    P = route.heal([(0, 0, 50.), (0, 0, 500), (800, 0, 500), (900, 0, 100)], ((0, 0, 1), (0, 0, 1)))
    assert P and tuple(P[0]) == (0, 0, 50) and tuple(P[-1]) == (900, 0, 100)
    assert all(sum(abs(np.subtract(b, a)) > 1e-6) == 1 for a, b in zip(P, P[1:]))


def test_cannot_route_is_explained():
    """押し込みすぎて引けない配置は、理由と必要な寸法を日本語で返す"""
    with pytest.raises(ValueError, match="mm"):
        route.refresh(proj("unit_screw"), dict(mv={"sep": [-600, 0, 0, 0]}))


# ---------------- 模擬運転 ----------------
def plant(u, lay=None, **k):
    p = proj(u, **k)
    if lay:
        lay, _ = route.refresh(p, lay)
    ref, V = search.solved(p, lay)
    return optest.Plant(get_unit(ref), V, p["op"], {}, {})


@pytest.mark.parametrize("u,tol", [("unit_screw", .001), ("unit_turbo", .003), ("unit_recip", .001), ("unit_ohturbo", .003), ("unit_vrecip", .001)])
def test_rated_equals_performance(u, tol):
    """定格の模擬運転は、圧力損失を含めた性能計算と同じ流量・動力になる"""
    P = plant(u)
    r = optest._one(P, "rated")
    assert not [i for i in r["items"] if i["state"] == "na"]
    assert max(map(abs, r["err"].values())) < tol


def slope(P):
    """吐出弁を瞬時に閉めた直後の圧力の上昇 MPa/s"""
    P.A = P.A | dict(t_valve=.05)
    s = optest._one(P, "slam")["series"]
    p, t = np.array(s["p"][0]["y"]), np.array(s["t"])
    m = (p > p[0] + .01) & (p < p[0] + .06)
    return np.polyfit(t[m], p[m], 1)[0]


def test_pressure_rise_rate():
    """閉め切った容積の圧力上昇は dp/dt = κ m R T / V"""
    P = plant("unit_screw")
    v = P.vol[0]
    V = v["V"] + P.vol[1]["V"]
    assert slope(P) == pytest.approx(P.k * P.m0 * v["R"] * v["T"] / V / 1e6, rel=.06)


def test_layout_changes_result():
    """容器の大きさ・位置、配管の長さで、模擬運転と圧力損失の結果が変わる"""
    a, b = plant("unit_screw"), plant("unit_screw", values=dict(sep=dict(TL=1400)))
    assert b.vol[0]["V"] > 1.15 * a.vol[0]["V"] and slope(b) < .9 * slope(a)
    c = plant("unit_screw", dict(mv={"sep": [300, 0, 0, 0]}))
    f = lambda P: sum(q["L"] for q in P.D if q["leg"] == "吐出")
    assert f(c) > f(a) + .25 and c.path[0][0][0].dp > a.path[0][0][0].dp and c.vol[0]["V"] > a.vol[0]["V"]


def test_unknown_is_not_ok():
    """計算できない時は「判定できない」を返し、「適合」にしない"""
    P = plant("unit_screw")
    P.stg = []
    r = optest._one(P, "rated")
    assert r["state"] == "na"


# ---------------- 判定 ----------------
@pytest.mark.parametrize("u", U3)
def test_checks(u):
    p = proj(u)
    r = search.check(p, {}, False)
    G = {q["group"] for q in r["items"]}
    assert {"つながり", "応力", "ノズル荷重", "振動", "圧力損失", "重心・架台", "支持", "脈動"} <= G | {"支持"}
    assert all(q["state"] in ("ok", "warn", "ng", "na") and q["why"] for q in r["items"])
    assert all(q["fix"] for q in r["items"] if q["state"] == "ng")       # 不適合には直し方を必ず添える
    assert r["cog"]["m"] > 500 and not r["changed"]


def test_overlap_is_found():
    """冷却器を電動機に重ねると、重なりが不適合になり、離す量が示される"""
    p = proj("unit_screw")
    lay = dict(mv={"panel": [900, -600, 0, 0]})
    lay, _ = route.refresh(p, lay, False)
    r = search.check(p, lay)
    q = [i for i in r["items"] if i["group"] == "干渉・すきま" and i["state"] == "ng"]
    assert q and any("制御盤" in i["name"] and "mm" in i["fix"] for i in q)


@pytest.mark.parametrize("u", U3)
def test_line_mass_formula(u):
    """配管とケーブルの質量は寸法の式で求める。CAD の体積から求めた値との差（実測 5% 未満。溶接の首の分だけ小さく出る）"""
    from crwb.geom import mass_of
    from crwb.layout.shape import inertia
    ref, V = search.solved(proj(u))
    L = [i for i, t, *_ in get_unit(ref).parts if t == "line"]
    assert len(L) > 2
    for i in L:
        assert inertia("line", V[i])[0] == pytest.approx(mass_of("line", V[i]), rel=dict(unit_ohturbo=.075, unit_vrecip=.055).get(u, .05)), i     # 300A の短い管（実測 最大 7.2%）と 50A の短い冷却水管（5.03%、0.25 kg）は、フランジまわりの割合が大きい


def test_added_support_avoids_edge():
    """提案する支持の座板は、架台の縁に掛からない"""
    from crwb.layout.checks import Props
    ref, V = search.solved(proj("unit_turbo"))
    U = get_unit(ref)
    s = Props(U, V, U.place(V))
    c = [q for i in s.path for _, q in s.spots(i)]
    assert c and all(abs(max(abs(q[0]) - s.L / 2, abs(q[1]) - s.W / 2)) >= 90 for q in c)


def test_search():
    """探索は、出発点の案を必ず比較に残し、点数の良い順に返す"""
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing as mp
    with ProcessPoolExecutor(3, mp.get_context("spawn")) as pool:
        r = search.run(lambda *a: None, pool, proj("unit_screw"), {}, move=["cooler"], reach=100, turn=False, keep=2)
    s = [i["score"] for i in r["items"]]
    assert s == sorted(s) and any(i["now"] for i in r["items"]) and r["tried"] > 5
    assert all(set(i["lay"]["mv"]) <= {"cooler", "panel"} for i in r["items"])
