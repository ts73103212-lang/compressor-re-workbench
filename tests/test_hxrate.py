"""追加の熱交換器の能力計算の検証: 有効度の極限と数値積分、熱収支、流路の厳密解、管群の別の式、適用範囲、配置検討・模擬運転・報告書とのつながり"""
import json
import math
import numpy as np
import pytest
from scipy.integrate import solve_ivp
from scipy.optimize import brentq
from crwb.core import REGISTRY
from crwb.perf import gas as G, hxrate as H
import crwb.parts.exchanger  # noqa: F401  部品の型の登録

U, F = REGISTRY["utube"].defaults(), REGISTRY["pfhx"].defaults()


# ---- 有効度 ----
def test_eps_limits():
    for k in ("1-2", "counter", "parallel"):
        for C in (0, .5, 1.0):
            assert H.eps(k, 0, C) == 0 and H.eps(k, 1e-6, C) == pytest.approx(1e-6, rel=1e-4)      # NTU→0 で ε→NTU
        for N in (.3, 1, 3):
            assert H.eps(k, N, 0) == pytest.approx(1 - math.exp(-N), rel=1e-12)      # Cr=0（相変化側）は形式によらない
            assert H.eps(k, N, .7) <= H.eps("counter", N, .7) + 1e-15
    assert H.eps("counter", 2, 1) == pytest.approx(2 / 3) and H.eps("counter", 2, 1) == pytest.approx(H.eps("counter", 2, 1 - 1e-6), rel=1e-5)
    assert H.eps("counter", 200, .5) == pytest.approx(1) and H.eps("parallel", 200, 1) == pytest.approx(.5)
    assert H.eps("1-2", 200, 1) == pytest.approx(2 / (2 + math.sqrt(2)))


def two_pass(N, C):
    """胴 1・管 2 パスを、長さ方向の微分方程式で解く。胴側を Cmin とし、入口 1、管側の入口 0。戻り: 有効度"""
    f = lambda x, y: [-N / 2 * (2 * y[0] - y[1] - y[2]), C * N / 2 * (y[0] - y[1]), -C * N / 2 * (y[0] - y[2])]
    g = lambda e, full=False: (lambda s: s.y[:, -1] if full else s.y[1, -1] - s.y[2, -1])(solve_ivp(f, (0, 1), [1, 0, e], rtol=1e-10, atol=1e-12))
    e = brentq(g, 0, 1)                                                  # 端で折り返すので、2 つのパスの温度が等しい
    return 1 - g(e, True)[0]


@pytest.mark.parametrize("N,C", [(.5, .2), (1, .7), (2, 1), (4, .5)])
def test_eps_two_pass(N, C):
    """1-2 の式と数値積分。差は 0.001% 未満"""
    a, b = H.eps("1-2", N, C), two_pass(N, C)
    print(f"NTU {N} Cr {C}: 式 {a:.6f}、積分 {b:.6f}")
    assert a == pytest.approx(b, rel=1e-5)


# ---- 物性と流路の式 ----
def test_water():
    """水の物性の式と CoolProp。1〜90 ℃ の差は、密度 0.1%、比熱 1%、粘度 2%、熱伝導率 0.5% 以内"""
    if G.PropsSI is None:
        pytest.skip("CoolProp が無い")
    for T in range(5, 91, 5):
        r = [a / G.PropsSI(k, "T", T + 273.15, "P", 4e5, "Water") - 1 for a, k in zip(H.water(T), "DCVL")]
        assert all(abs(e) < m for e, m in zip(r, (.001, .01, .02, .005))), (T, r)


@pytest.mark.parametrize("a", [.1, .274, .6, 1.0])
def test_duct_exact(a):
    """矩形流路の層流の摩擦と伝熱（壁温一定）を、差分法で直接解いた値と比べる。差は 1% 以内"""
    from scipy.sparse import diags, identity, kron
    from scipy.sparse.linalg import splu
    n = 90
    lap = lambda n, h: diags([np.full(n - 1, 1.0), np.full(n, -2.0), np.full(n - 1, 1.0)], [-1, 0, 1]) / h ** 2
    hx, hy = 1 / (n + 1), a / (n + 1)                                    # 断面 1×a
    A = -(kron(lap(n, hx), identity(n)) + kron(identity(n), lap(n, hy))).tocsc()
    lu = splu(A)
    w = lu.solve(np.ones(n * n))
    d = hx * hy
    um = w.sum() * d / a
    De = 2 * a / (1 + a)
    fRe = 2 * De * De / um                                               # Darcy: f·Re = 2·De²·(dp/dx)/(μ·um)
    t = np.ones(n * n)                                                   # 温度の形: ∇²θ = -λ・u・θ の最小の固有値を、べき乗法で求める
    for _ in range(60):
        z = lu.solve(w / um * t)
        k = 1 / np.abs(z).max()
        t = z * k
    Nu = k * De * De / 4 * 1.0                                           # 熱収支: h·周長 = λ·um·断面積 → Nu = λ·De²/4
    H0, f0 = H.duct(100, .7, a)
    print(f"縦横比 {a}: fRe 式 {f0 * 100:.2f}、差分 {fRe:.2f}。Nu 式 {H0:.3f}、差分 {Nu:.3f}")
    assert f0 * 100 == pytest.approx(fRe, rel=.01) and H0 == pytest.approx(Nu, rel=.01)


def test_duct_joints():
    """層流から乱流への境目で、値が飛ばない。乱流は Dittus-Boelter の式（それ自体の誤差が 25% 程度）と 20% 以内"""
    for a in (None, .274):
        for R in (2300, 4000):
            x, y = H.duct(R * .9999, 5, a, 100), H.duct(R * 1.0001, 5, a, 100)
            assert x[0] == pytest.approx(y[0], rel=.002) and x[1] == pytest.approx(y[1], rel=.002)
    for Re in (1e4, 3e4, 1e5):
        for Pr in (.7, 5):
            assert H.duct(Re, Pr)[0] == pytest.approx(.023 * Re ** .8 * Pr ** .4, rel=.2)


def test_bank():
    """管群の伝熱を、独立な式（Zukauskas の千鳥配列）と比べる。Re 1000〜10⁵ で差は 20% 以内"""
    r = 1.25
    out = []
    for Re in (1e3, 3e3, 1e4, 3e4, 9e4):
        nu = H.bank(Re, r)[0] * Re * .7 ** (1 / 3)
        zk = .35 * (r / (r * math.sqrt(3) / 2)) ** .2 * Re ** .6 * .7 ** .36
        out.append(nu / zk - 1)
    print("Bell と Zukauskas の差 " + "、".join(f"{e * 100:+.0f}%" for e in out))
    assert max(map(abs, out)) < .2


def test_shell_kern():
    """Bell-Delaware 法の補正の後の熱伝達率は、素通りの少ない管束で、Kern の式（0.36・Re^0.55）の 0.5〜1.2 倍"""
    v = REGISTRY["utube"].clean(dict(nt=58, bp=150))
    b, g = H.bundle(v), H.gprops("Air", 60, .8)
    for m in (.2, .5, 1.0):
        h, dp, o = H.shell(b, m, g)
        De = 4 * (b["P"] ** 2 * math.sqrt(3) / 4 - math.pi * b["d"] ** 2 / 8) / (math.pi * b["d"] / 2)
        G_ = m / (b["D"] * (b["P"] - b["d"]) * b["bp"] / b["P"])
        k = .36 * (De * G_ / g["mu"]) ** .55 * (g["cp"] * g["mu"] / g["lam"]) ** (1 / 3) * g["lam"] / De
        print(f"{m} kg/s: Bell {h:.0f}、Kern {k:.0f} W/m²K、比 {h / k:.2f}。素通り {o['bypass']:.2f}")
        assert .5 < h / k < 1.2


def test_serrated():
    """セレートフィン: 伝熱はプレーンより良く、j/f は 0.5 を超えない（運動量と熱の相似）。範囲の外は断る"""
    for Re in (200, 1000, 5000):
        j, f = H.serrated(Re, 1.8e-3, 6.3e-3, 5e-3, .2e-3)
        a = 1.8 / 6.3
        assert j * Re * .7 ** (1 / 3) > H.duct(Re, .7, a)[0] and j / f < .5 and 4 * f > H.duct(Re, .7, a)[1]
    with pytest.raises(H.NotRated, match="範囲"):
        H.serrated(1000, 1e-3, 6e-3, 5e-3, .3e-3)


# ---- 全体 ----
@pytest.mark.parametrize("t,v", [("utube", U), ("pfhx", F), ("pfhx", dict(F, fin="セレート", tf=.2, lf=5.0)), ("utube", dict(U, cwq=5.0))])
def test_balance(t, v):
    """熱収支: ガスのエンタルピの減少、水の温度上昇、交換熱量が合う。水量を決めない時は 10 K 上がる"""
    v = REGISTRY[t].clean(v)
    r = H.rate(t, v, "Air", .4, 100, .8)
    dh = .4 * (G.PropsSI("H", "T", 373.15, "P", 8e5, "Air") - G.PropsSI("H", "T", r["T2"] + 273.15, "P", 8e5, "Air")) / 1000 if G.PropsSI else r["Q"]
    assert r["Q"] == pytest.approx(dh, rel=1e-4) and r["Q"] == pytest.approx(r["mw"] * 4.18 * (r["tw2"] - r["tw1"]), rel=1e-6)
    assert v["cwq"] or r["tw2"] - r["tw1"] == pytest.approx(10, abs=1e-3)
    assert v["cwt"] < r["T2"] < 100 and r["dp"] > 0 and r["dpw"] > 0


@pytest.mark.parametrize("m", [.4, 1.5])
def test_pfhx_cells(m):
    """プレートフィンを長さ方向に積分し、場所ごとの物性で熱伝達率を求め直して解く（向流）。平均温度の物性で解いた出口温度との差は、84 K 冷やす例で 0.5 ℃ 以内（実測 0.39 ℃）"""
    v = F
    r = H.rate("pfhx", v, "Air", m, 120, .8, mw=.5 * m)

    def f(x, y):
        g, w = H.gprops("Air", y[0], .8), H.water(y[1])
        q = (y[0] - y[1]) / H._pfhx(v, m, .5 * m, g, w, False)[0]
        return [-q / m / g["cp"], -q / (.5 * m) / w[1]]
    run = lambda t: solve_ivp(f, (0, 1), [120, t], method="LSODA", rtol=1e-6, atol=1e-6).y[:, -1]
    T2 = run(brentq(lambda t: run(t)[1] - v["cwt"], r["tw2"] - 4, r["tw2"] + 4, xtol=1e-5))[0]
    print(f"{m} kg/s: ガス出口 有効度 {r['T2']:.2f}、積分 {T2:.2f} ℃")
    assert r["T2"] == pytest.approx(T2, abs=.5)


def test_utube_cells():
    """U 字管式を長さ方向に積分（胴 1・管 2 パス、ガスの比熱と熱伝達率は場所ごと）。出口温度の差は 0.5 ℃ 以内"""
    v, m, mw = U, .3, .6
    r = H.rate("utube", v, "Air", m, 150, .8, mw=mw)

    def f(x, y):
        g = H.gprops("Air", y[0], .8)
        k = 1 / H._utube(v, m, mw, g, H.water((y[1] + y[2]) / 2))[0] / 2      # 1 パスあたり
        a, b = k * (y[0] - y[1]), k * (y[0] - y[2])
        return [-(a + b) / m / g["cp"], a / mw / 4180, -b / mw / 4180]
    run = lambda e: solve_ivp(f, (0, 1), [150, 32, e], rtol=1e-7).y[:, -1]
    e = brentq(lambda e: (lambda y: y[1] - y[2])(run(e)), 32.1, r["tw2"] + 8)
    T2 = run(e)[0]
    print(f"ガス出口 有効度 {r['T2']:.2f}、積分 {T2:.2f} ℃")
    assert r["T2"] == pytest.approx(T2, abs=.5)


def test_need():
    """目標の温度に要る水量: その水量で計算し直すと、目標の温度になる。届かない時は届く温度を示す"""
    v = REGISTRY["pfhx"].clean(dict(cwq=1.0))
    r = H.rate("pfhx", v, "Air", .8, 110, .8, target=40)
    assert r["T2"] > 40 and r["need"] > 1
    assert H.rate("pfhx", dict(v, cwq=r["need"]), "Air", .8, 110, .8)["T2"] == pytest.approx(40, abs=.05)
    assert "m³/h 以上" in H.advice(r)
    r = H.rate("utube", U, "Air", .8, 110, .8, target=40)
    assert r["need"] is None and r["best"] > 40 and "伝熱面積" in H.advice(r)


@pytest.mark.parametrize("t,v,gas,m,T,p,w", [
    ("utube", U, "Air", .4, 30, .8, "冷却器として働きません"), ("utube", U, "Air", .4, 40, .8, "水量を入力"), ("utube", dict(U, nt=8), "Air", .4, 90, .8, "素通り"),
    ("utube", dict(U, bp=1400.0), "Air", .4, 90, .8, "バッフル"), ("utube", U, "Air", 9.0, 90, .8, "範囲"), ("pfhx", F, "Air", 6.0, 90, .12, "範囲"), ("pfhx", F, "Propane", .4, 60, 1.6, "凝縮"),
    ("pfhx", F, "Air", .0, 90, .8, "流れ"), ("pfhx", dict(F, cwq=.05), "Air", .8, 150, .8, "沸騰"), ("hvessel", {}, "Air", 1, 90, .8, "計算式がありません")])
def test_refuse(t, v, gas, m, T, p, w):
    """適用範囲の外は、値を出さず理由を返す"""
    if gas == "Propane" and G.PropsSI is None:
        pytest.skip("CoolProp が無い")
    with pytest.raises(H.NotRated, match=w):
        H.rate(t, v, gas, m, T, p)


def test_direction():
    """プレートフィンでガスを逆から入れると並流になり、冷えにくい。U 字管式は向きによらない"""
    a, b = (H.rate("pfhx", F, "Air", .8, 110, .8, mw=.4, rev=q) for q in (False, True))
    assert b["T2"] > a["T2"] + 1 and "S1 から" in "".join(b["note"])
    a, b = (H.rate("utube", U, "Air", .4, 110, .8, rev=q)["T2"] for q in (False, True))
    assert a == b


# ---- 配置検討・模擬運転・一覧 ----
OP = dict(pd=.8, ps=.1013, ts=20, t_cool=40, dp_cool=.02, gas="Air")


@pytest.mark.parametrize("t,k", [("utube", "S1"), ("utube", "S2"), ("pfhx", "S1"), ("pfhx", "S2")])
def test_state(t, k):
    """追加した熱交換器の出口の状態と水側の状態が、能力の計算と同じになる。冷却水量と圧力損失が 0 でなくなる"""
    from test_exchanger import chain
    from crwb.layout import flow, state
    net, _ = chain(t, k)
    V = dict(x=REGISTRY[t].defaults(), casing=REGISTRY["screw_casing"].defaults())
    st = state.assign(net, "screw", OP, dict(m=.4, T2=90, m_oil=5, cooler=dict(water=10)), V)
    r = H.rate(t, V["x"], "Air", .4, 90, .8, rev=k == "S2")
    o = {"S1": "S2", "S2": "S1"}[k]
    assert st[("x", o)].T == pytest.approx(r["T2"]) and st[("x", o)].p == pytest.approx(.8 - r["dp"] / 1000)
    assert st[("x", "T1")].T == 32 and st[("x", "T2")].T == pytest.approx(42, abs=.01) and st[("x", "T1")].m == pytest.approx(r["mw"])
    D = [d for d in flow.drop(net, V, st, "Air") if d["iid"] == "x" and d["part"] == "core"]
    assert sorted(d["dp"] for d in D) == pytest.approx(sorted((r["dp"], r["dpw"])))


@pytest.mark.parametrize("k,why", [("T1", "S1・S2 に流す"), ("suc", "吸込側")])
def test_state_na(k, why):
    """計算できないつなぎ方は、理由を残し、これまでの仮定（冷却後温度、水量 0）で続ける"""
    from test_exchanger import chain
    from crwb.layout import state
    net, _ = chain("utube", "S1" if k == "suc" else k)
    if k == "suc":
        net.nodes[("casing", "dis")].mate, net.nodes[("casing", "suc")].mate, net.nodes[("x", "S1")].mate = None, ("x", "S1"), ("casing", "suc")
    st = state.assign(net, "screw", OP, dict(m=.4, T2=90, m_oil=5, cooler=dict(water=10)), dict(x=U))
    assert why in st.hx["x"]
    if k == "suc":
        assert st[("x", "S2")].T == 40 and st[("x", "T1")].m == 0


@pytest.fixture(scope="module")
def inline():
    """スクリュの送出弁の先にプレートフィンをつないだ構成"""
    from crwb.layout import catalog, network
    from crwb.parts.unit import get_unit, resolve, world
    _, V0, _, n0 = network.load("unit_screw")
    out, v = n0.nodes[("v_out", "2")], REGISTRY["pfhx"].clean(dict(dn1=80))
    q = next(p for p in catalog.body("pfhx", v).ports if p.key == "S1")
    z, x = (0, 0, 1), (-1, 0, 0)
    e = dict(iid="n1", type="pfhx", name="追加冷却器", place=dict(p=list(map(float, out.p - world(((0, 0, 0), z, x), q.p))), z=list(z), x=list(x), on="", rot=0))
    ref = "unit_screw|" + json.dumps(dict(x=[e], off=[]))
    Uu = get_unit(ref)
    V, _ = resolve(ref, {"n1": v})
    return ref, V, {a: b for a, b in Uu.spec.items() if a != "kind"}


def test_views(inline):
    """検証・模擬運転・一覧が、同じ計算値を出す。計算できる項目は「判定できない」から消え、残りは対象外のまま"""
    from crwb.layout import addhx, checks, optest
    from crwb.parts.unit import get_unit
    ref, V, op = inline
    L = addhx.coolers(ref, V, op)
    assert len(L) == 1 and L[0]["r"] and L[0]["state"] in ("ok", "warn")
    I = [q for q in checks.evaluate(ref, V, op, clash=False)["items"] if q["iid"] == "n1"]
    c = next(q for q in I if "冷却能力" in q["name"])
    assert c["state"] == L[0]["state"] and c["val"] == pytest.approx(L[0]["r"]["T2"], abs=.06)
    assert [q for q in I if q["state"] == "na" and "強度" in q["name"]]
    P = optest.Plant(get_unit(ref), V, op)
    a, b = (next(q for q in optest._one(P, k)["items"] if "追加冷却器" in q["name"]) for k in ("rated", "water"))
    assert a["val"] == pytest.approx(c["val"], abs=1.0) and b["val"] > a["val"]


def test_none_for_standard():
    """標準の 3 機種には追加の熱交換器が無く、一覧は空"""
    from crwb.layout import addhx
    from crwb.parts.unit import get_unit, resolve
    for u in ("unit_screw", "unit_turbo", "unit_recip"):
        assert addhx.coolers(u, resolve(u, {})[0], {k: x for k, x in get_unit(u).spec.items() if k != "kind"}) == []


def test_report():
    """画面の一覧と報告書に、つないだ熱交換器の能力、つながっていない物の理由、公式の強度（管板・サドル）が載る"""
    from fastapi.testclient import TestClient
    from crwb import report, store
    from crwb.app import app
    with TestClient(app) as c:
        pid = c.post("/api/projects", json=dict(name="試験", unit="unit_screw")).json()["id"]
        for t, nm, v, pl in (("pfhx", "後置冷却器", dict(dn1=80), dict(p=[-500.7, -95.1, 1472.5], rot=180)), ("utube", "予備冷却器", {}, dict(p=[0, 3200, 0]))):
            assert c.post(f"/api/p/{pid}/parts", json=dict(op="add", type=t, name=nm, values=v, place=pl)).status_code == 200
        L = {q["name"]: q for q in c.get(f"/api/p/{pid}/hx").json()["items"]}
    assert L["後置冷却器"]["r"]["T2"] > 32 and L["予備冷却器"]["state"] == "na"
    B = report.collect(store.view(store.load(pid)), lambda *a: [])["blocks"]
    T = {b[1]: b[3] for b in B if b[0] == "table"}
    assert T["熱交換器の能力"][0][0] == "後置冷却器"
    assert any(b[0] == "p" and "予備冷却器" in b[1] and "判定できません" in b[1] and "つながっていない" in b[1] for b in B)
    assert {"管板の必要板厚（曲げ）", "サドル支持 端部の円周曲げ"} <= {r[1] for r in T["公式による強度"]}
    assert {r[0] for r in T["対象外の機器"]} >= {"後置冷却器", "予備冷却器"}


def test_loads_extra():
    """追加した部品の番号 x1・x2 を、1 段・2 段の圧力と取り違えない"""
    from crwb.perf import system
    r = dict(P=100, torque=1, rod=50, stages=[dict(p1=.1, p2=.3, rod_max=30, rod_min=-30), dict(p1=.3, p2=.9, rod_max=40, rod_min=-40)])
    for k in ("turbo", "recip"):
        assert {system.loads_for(k, r, dict(ps=.1, pd=1.0, rpm=100), i)["pd"] for i in ("x1", "x2", "x3")} == {1.0}
        assert system.loads_for(k, r, dict(ps=.1, pd=1.0, rpm=100), "vol1")["pd"] == .3
