"""機種の追加（圧縮機本体を 1 個の部品で表す機種）と、性能計算の段数の一般化"""
import math
import re
import pytest
from fastapi.testclient import TestClient
from crwb import tasks
from crwb.core import REGISTRY
from crwb.parts.compressor import stage_dims
from crwb.parts.unit import UNITS, get_unit, resolve
from crwb.perf import gas as G, recip, system, turbo

NEW = [u for u in UNITS if "comp" in {q[0] for q in UNITS[u].parts}]
# 段数を一般化する前（6d7c3c7）の計算結果。寸法も運転条件も初期値
OLD = {
    'unit_screw': ({'q': 15.506208813624129, 'P': 93.05959975075447, 'sp': 6.001441156202544, 'T2': 65.77536605950382, 'eta': 0.7918428710674995, 'torque': 300.22085072606524},
        [15.506208813624129, 93.05959975075447, 65.77536605950382, 31.61698846572768, 3.6982717693706757, 91.94869245040982, 0.14854249452323737, 14.526221775374628]),
    'unit_turbo': ({'q': 130.25908255222492, 'P': 522.8871317341224, 'sp': 4.014208617848054, 'T2': 135.22092747400137, 'eta': 0.8154711633336905, 'torque': 220.93824343706717},
        [136.11974555365347, 522.8871317341224, 21.018019612191104, 4.499235590024078, 378.6666345126897, 135.22092747400137, 0.7028518124773927, 0.65949012260924, 67.68875531424568]),
    'unit_recip': ({'q': 5.841978608819825, 'P': 137.72408808863423, 'sp': 23.574904550439076, 'T2': 131.87729770958566, 'eta': 0.8896560047255543, 'torque': 2112.534470300058},
        [5.841978608819825, 137.72408808863423, 131.87729770958566, 3.146666666666667, 40.72676657854467, 1, 9.848892969004002]),
}


@pytest.fixture(scope="module")
def c():
    from crwb.app import app
    with TestClient(app) as c:
        yield c


def ok(r):
    assert r.status_code < 300, r.text[:400]
    return r.json()


def run(u, **op):
    U = get_unit(u)
    V, _ = resolve(u, {})
    return U, V, system.run(U.spec["kind"], V, dict(U.spec) | op)


@pytest.mark.parametrize("u", list(OLD))
def test_old_units_unchanged(u):
    """段数を一般化しても、既存の機種の性能は変わらない"""
    a, k = OLD[u]
    _, _, r = run(u)
    assert {q: r[q] for q in a} == pytest.approx(a, rel=1e-9)
    assert [q["val"] for q in r["checks"]] == pytest.approx(k, rel=1e-9)
    assert "assumed" not in r and "coolers" not in r


OPT = dict(gas="Air", ps=.1013, pd=.185, ts=20, q_req=175, rpm=14500, t_cool=40)


def train(n):
    """同じ質量流量が通るように、密度に合わせて段ごとに小さくした羽根車"""
    a, b = stage_dims(REGISTRY["ohturbo"].clean(dict(D2=420)))[0]
    out, p, T = [], OPT["ps"], OPT["ts"] + 273.15
    r0 = G.props("Air", T, p)["rho"]
    for i in range(n):
        f = (r0 / G.props("Air", T, p)["rho"]) ** (1 / 3)
        im, vo = ({k: (v * f if k in ks else v) for k, v in q.items()} for q, ks in ((a, ("D2", "b2", "D1s", "D1h", "Lz", "tb")), (b, ("D3", "b3", "dv"))))
        out.append((im | dict(rr=1 / f, shaft=i), vo))
        s = turbo.stage(im, vo, dict(gas="Air", p1=p, T1=T, clr=.35), 3.4, OPT["rpm"] / f)
        p, T = s["p2"] * (1 - G.dp_gap(OPT, i)), OPT["t_cool"] + 273.15
    return out


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_turbo_stages(n):
    """N 段: 段の圧力比と段間損失の積が全体の圧力比、動力は段ごとの熱の増加と損失の和"""
    V, m = train(n), 3.4
    r = turbo.machine(V, OPT, m, OPT["rpm"])
    assert len(r["stages"]) == n
    p, T, pr, P = OPT["ps"], OPT["ts"] + 273.15, 1.0, 0.0
    for i, s in enumerate(r["stages"]):
        f = V[i][0]["rr"]
        q = turbo.stage(V[i][0], V[i][1], dict(gas="Air", p1=p, T1=T, clr=.35), m, OPT["rpm"] * f)      # 1 段の式を直に呼んだ値と一致
        assert s["p2"] == pytest.approx(q["p2"], rel=1e-12) and s["P"] == pytest.approx(q["P"], rel=1e-12)
        assert s["P"] == pytest.approx(m * G.props("Air", round(T, 2), round(p, 5))["cp"] * (s["T2"] - T) / 1000, rel=.03)
        pr *= s["p2"] / p * (1 - G.dp_gap(OPT, i) if i < n - 1 else 1)
        P += s["P"]
        p, T = s["p2"] * (1 - G.dp_gap(OPT, i)), OPT["t_cool"] + 273.15
    assert r["pd"] / OPT["ps"] == pytest.approx(pr, rel=1e-12)
    loss = .03 * P + 6e-9 * sum((OPT["rpm"] * a["rr"]) ** 2 for a, _ in V)
    assert r["P"] == pytest.approx(P + loss, rel=1e-12)


OPR = dict(gas="Air", ps=.1013, ts=20, rpm=590, t_cool=40)


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_recip_stages(n):
    """N 段の往復: 段ごとの質量流量がそろい、圧力比の積が全体に合い、動力は等温動力より大きい"""
    pd = OPR["ps"] * 2.8 ** n
    st = [dict(cyl=dict(B=300 * 2.7 ** (-i / 2), dns=100, dnd=100), rod=dict(d=40), crank=dict(S=200), conrod=dict(L=460)) for i in range(n)]
    r = recip.simulate(st, OPR | dict(pd=pd))
    assert len(r["stages"]) == n and len(r["pm"]) == n + 1
    A = lambda s: (2 * s["cyl"]["B"] ** 2 - s["rod"]["d"] ** 2) * math.pi / 4e6
    ms = []
    for i, s in enumerate(r["stages"]):
        a = G.props("Air", (20 if i == 0 else 40) + 273.15, s["p1"])
        ms.append(s["ev"] * A(st[i]) * .2 * s["p1"] * 1e6 / (a["Z"] * a["Rg"] * ((20 if i == 0 else 40) + 273.15)) * 590 / 60)
    assert max(ms) / min(ms) < 1.003 and r["m"] == pytest.approx(min(ms), rel=1e-6)
    pr = math.prod(s["ratio"] for s in r["stages"]) * math.prod(r["stages"][i + 1]["p1"] / r["stages"][i]["p2"] for i in range(n - 1))
    assert pr == pytest.approx(pd / OPR["ps"], rel=1e-9)
    iso = sum(r["m"] * 287 * ((20 if i == 0 else 40) + 273.15) * math.log(s["ratio"]) for i, s in enumerate(r["stages"])) / 1000
    assert iso < r["P_ind"] < 1.6 * iso


@pytest.mark.parametrize("u", NEW)
def test_new_unit(u):
    """初期値で、部品の寸法・性能・干渉のすべてが成り立つ"""
    U, V, r = run(u)
    for i, t, *_ in U.parts:
        REGISTRY[t].check(V[i])
    assert not [q["name"] for q in r["checks"] + r["velocities"] if q["state"] == "ng"]
    assert r["q_at_pd" if U.spec["kind"] == "turbo" else "q"] > U.spec["q_req"] and r["P"] < U.spec["power_rated"]
    assert len(r["assumed"]) == len(r["stages"])
    assert tasks.interference(lambda *a: None, u, V)["items"] == []


@pytest.mark.parametrize("u", NEW)
def test_energy(u):
    """別解: 圧縮の仕事は気体の比エンタルピーの増加（CoolProp の実在気体）と 2% 以内で合う"""
    CP = pytest.importorskip("CoolProp.CoolProp")
    U, V, r = run(u)
    H = lambda T, p: CP.PropsSI("H", "T", T, "P", p * 1e6, "Air")
    if U.spec["kind"] == "recip":                                        # 往復は、図示仕事の 93% がガスに入り、残りは冷却水へ逃げると置いている
        for i, s in enumerate(r["stages"]):
            assert .93 * s["P"] == pytest.approx(r["m"] * (H(s["T2"] + 273.15, s["p2"]) - H((U.spec["t_cool"] if i else U.spec["ts"]) + 273.15, s["p1"])) / 1000, rel=.02)
        return
    T = U.spec["ts"] + 273.15
    for s in r["stages"]:
        dh = CP.PropsSI("H", "T", s["T2"], "P", s["p2"] * 1e6, "Air") - CP.PropsSI("H", "T", T, "P", U.spec["ps"] * 1e6, "Air")
        assert s["P"] == pytest.approx(r["m"] * dh / 1000, rel=.02)
        break


@pytest.mark.parametrize("u", NEW)
def test_linked(u):
    """圧縮機の軸心と羽根車の大きさを変えると、駆動側と台座がついてくる。羽根車を大きくすると風量が増える"""
    V0, _ = resolve(u, {})
    k = "B1" if "B1" in V0["comp"] else "D2"
    V, _ = resolve(u, dict(comp={k: V0["comp"][k] * 1.03}))
    U = get_unit(u)
    f = lambda v: system.run(U.spec["kind"], v, dict(U.spec))["q"]
    assert f(V) > 1.02 * f(V0)
    for i, t, *_ in U.parts:
        REGISTRY[t].check(V[i])


@pytest.mark.parametrize("u", NEW)
def test_workflow(c, u):
    """案件を作り、性能・危険速度・連動の固定・報告書まで落ちない"""
    b = "/api/p/" + ok(c.post("/api/projects", json=dict(name="試験", unit=u)))["id"]
    s = ok(c.get(b))
    assert s["rotor_na"]
    r = c.post(b + "/rotor", json={})
    assert r.status_code >= 400 and "判定できません" in r.text and UNITS[u].rotor_na in r.text
    for i, q in s["fixed"].items():
        for k, why in q.items():
            r = c.post(b + "/edit", json=dict(unlock={i: [k]}))
            assert r.status_code >= 400 and why in r.text


def test_vrecip_pulsation():
    """竪型レシプロの脈動: 既存のレシプロと同じ道筋で、2 段の吸込・吐出の 4 か所を判定する。容器を小さくすると悪くなる"""
    from crwb.layout import acoustic, checks, state
    from crwb.layout.network import build
    U, V, r = run("unit_vrecip")
    op = dict(U.spec)
    net = build(U, V, U.place(V))
    for i in (1, 2):
        for k in ("suc", "dis"):
            assert state.nozzle(net, "recip", i, k) == ("comp", f"{k}{i}")
            t = acoustic.recip_flow(V, op, r, i, k)
            assert len(t) >= 3

    def worst(vals):
        q = [i for i in checks.evaluate("unit_vrecip", resolve("unit_vrecip", vals)[0], op, clash=False)["items"] if i["group"] == "脈動"]
        assert not [i for i in q if i["state"] == "na"]
        return max(float(re.search(r"平均の ([\d.]+)%", i["why"])[1]) for i in q if "平均の" in i["why"]), q
    a, q = worst({})
    assert not [i for i in q if i["state"] == "ng"]
    b, _ = worst(dict(bd1=dict(Di=260, TL=460)))
    assert b > 1.5 * a


def test_optimize():
    """設計変数は機種ごと。最適化した寸法は範囲内で、比率は 4 桁に丸める"""
    from crwb.opt.engine import PERF_VARS, perf, perf_vars
    for u in NEW:
        U = get_unit(u)
        assert perf_vars(U) is PERF_VARS[u]
        ty = {q[0]: q[1] for q in U.parts}
        for a, k, lo, hi in perf_vars(U):
            assert lo < 1 < hi and (a == "op" or k in {p.key for p in REGISTRY[ty[a]].params})
        r = perf(u, {}, dict(U.spec), {}, gens=3, pop=8)
        assert r["feasible"] and r["best"]["sp"] <= r["base"]["sp"] * 1.0001
        for q in r["changes"]:
            if 0 < q["new"] < 1:
                assert round(q["new"], 4) == q["new"]


def test_rotor_reason():
    from crwb.fem.rotor import from_unit
    for u in NEW:
        V, _ = resolve(u, {})
        with pytest.raises(ValueError, match="判定できません"):
            from_unit(UNITS[u].spec["kind"], V, dict(UNITS[u].spec))


def test_multistage_parts():
    """多段ターボの部品型からも、段ごとの寸法を取り出して計算できる（機種としての組立はまだ無い）。竪型レシプロは部品の初期値で確かめる"""
    v = REGISTRY["igturbo"].clean(dict(n=3))
    V = dict(comp=v)
    st = system.turbo_stages(V)
    assert [a["D2"] for a, _ in st] == [v["D1"], v["D2"], v["D3"]] and [a["shaft"] for a, _ in st] == [0, 0, 1] and st[2][0]["rr"] == 1.5
    r = turbo.machine(st, OPT, 3.0, 15000)
    assert r and len(r["stages"]) == 3 and r["pd"] > r["stages"][0]["p2"]
    v = REGISTRY["vrecip"].clean(dict(n=2))
    r = system.core("recip", dict(comp=v), dict(OPR, pd=.8))
    assert len(r["stages"]) == 2 and r["stages"][1]["p2"] == pytest.approx(.8, rel=1e-9) and r["P"] > r["P_ind"] > 0


def test_pulsation_advice():
    """脈動が目安の内側（注意）の時に「1 倍より大きく下げる」「容積を 1 倍より小さくする」という逆の対策を出さない"""
    from crwb.layout import checks
    u = "unit_vrecip"
    V, op = resolve(u, {})[0], {k: x for k, x in get_unit(u).spec.items() if k != "kind"}
    I = [q for q in checks.evaluate(u, V, op, clash=False)["items"] if q["name"].endswith("の脈動") and q["state"] != "ok"]
    assert I
    for q in I:
        t = q["fix"]
        assert all(float(x) < 1 for x in re.findall(r"今の約 ([\d.]+) 倍", t)) and all(float(x) >= 1 for x in re.findall(r"容積を約 ([\d.]+) 倍", t)), t
        assert ("目安の内側" in t) == (q["val"] <= q["lim"])
