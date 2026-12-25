"""載せるだけの支持（浮き上がりと摩擦）。はりの理論解に比べる。相対誤差は下の許容値の中に収まることを確かめてある"""
import numpy as np
import pytest
from crwb.layout import mech, network, search, state
from crwb.layout.piping_fe import Frame, G0, section
from crwb.parts.unit import get_unit
from crwb.perf import system
from test_layout_physics import AL, E, RHO, proj

S = section(89.1, 5.5)
EI, EA = E * S["I"], E * S["A"]
HARD = 1e9


def bar(L, n, at=(), mu=0.0, kh=0.0, kz=HARD, w=False, dT=0.0):
    """左端固定のまっすぐな管。at: 支持の位置"""
    f = Frame()
    N = [f.node((L * i / n, 0, 0)) for i in range(n + 1)]
    for a, b in zip(N, N[1:]):
        f.beam(a, b, S, E, rho=RHO if w else 0.0, alpha=AL, dT=dT)
    f.fix[N[0]] = (0, 0, 0)
    for x in at:
        f.contact.append(dict(a=N[round(x / L * n)], kz=kz, kh=kh, mu=mu))
    return f, N


def test_propped_cantilever():
    """自重を受ける片持ちはりの先端を支える: 反力 3wL/8"""
    L, w = 4000.0, RHO * S["A"] * G0
    f, N = bar(L, 16, [L], w=True)
    r = f.solve([dict(gravity=1)])[0][0]["contact"][0]
    assert r["on"] and r["N"] == pytest.approx(3 * w * L / 8, rel=2e-5)


def test_lift_off():
    """先端を持ち上げる: 支持は引かず、片持ちはりのたわみ PL³/3EI になる（上下とも止める支持なら 0）"""
    L, P = 3000.0, 500.0
    f, N = bar(L, 12, [L])
    f.F.append((N[-1], np.array((0, 0, P))))
    r = f.solve([dict(force=1)])[0][0]
    assert not r["contact"][0]["on"] and r["contact"][0]["N"] == 0
    assert r["u"][N[-1], 2] == pytest.approx(P * L ** 3 / 3 / EI, rel=1e-8) == pytest.approx(r["contact"][0]["gap"], rel=1e-8)


def test_inner_support_lifts():
    """支持 2 つ（a と 2a）、先端 3a に下向きの力 P: 内側は浮き、外側だけが P(1 + 3b/2l)（l=2a, b=a）を受ける。
    上下とも止める支持なら、内側は管を下へ引く"""
    a, P = 1500.0, 800.0
    f, N = bar(3 * a, 18, [a, 2 * a])
    f.F.append((N[-1], np.array((0, 0, -P))))
    c = f.solve([dict(force=1)])[0][0]["contact"]
    assert not c[0]["on"] and c[1]["N"] == pytest.approx(P * (1 + 3 / 4), rel=2e-5)
    g, N = bar(3 * a, 18)
    g.F.append((N[-1], np.array((0, 0, -P))))
    k = np.diag((0, 0, HARD))
    g.spring += [(N[6], k), (N[12], k)]
    u = g.solve([dict(force=1)])[0][0]["u"]
    assert -HARD * u[N[6], 2] < -.1 * P


def test_friction_slides():
    """熱で伸びる管が支持の上を滑る: 固定端の軸力は ΣμN（伸びを止める力 EAαΔT よりずっと小さい）"""
    L, mu, P = 6000.0, .3, 900.0
    f, N = bar(L, 12, [2000, 4000, 6000], mu=mu, kh=1e6, dT=80)
    for k in (4, 8, 12):
        f.F.append((N[k], np.array((0, 0, -P))))                         # 支持の真上に載せるので、反力は P のまま
    r = f.solve([dict(force=1, thermal=1)])[0][0]
    assert all(q["slip"] and q["N"] == pytest.approx(P, rel=1e-4) for q in r["contact"])
    assert abs(r["R"][N[0], 0]) == pytest.approx(3 * mu * P, rel=1e-4) and 3 * mu * P < .01 * EA * AL * 80
    free = AL * 80 * L - mu * P * (2000 + 4000 + 6000) / EA              # 先端の伸び
    assert r["u"][N[-1], 0] == pytest.approx(free, rel=1e-6)


def test_friction_sticks():
    """滑らない時は横ばね kh と管の伸びの釣り合い: 力 = αΔTL / (L/EA + 1/kh)"""
    L, kh, P = 3000.0, 2000.0, 5e4
    f, N = bar(L, 6, [L], mu=.3, kh=kh, dT=40)
    f.F.append((N[-1], np.array((0, 0, -P))))
    r = f.solve([dict(force=1, thermal=1)])[0][0]
    T = AL * 40 * L / (L / EA + 1 / kh)
    assert T < .3 * P and not r["contact"][0]["slip"] and r["contact"][0]["T"] == pytest.approx(T, rel=1e-6)


def test_sideways_direction():
    """斜めに押した時、摩擦は動く向きと逆を向く（x と y の比は軸と曲げのたわみやすさで決まる釣り合いを満たす）"""
    L, P, mu = 2000.0, 1000.0, .3
    f, N = bar(L, 8, [L], mu=mu, kh=1e7)
    f.F.append((N[-1], np.array((3e5, 900.0, -P))))
    r = f.solve([dict(force=1)])[0][0]
    u, c = r["u"][N[-1]], r["contact"][0]
    d = u[:2] / np.hypot(*u[:2])
    assert c["slip"] and c["T"] == pytest.approx(mu * P, rel=1e-5)
    assert u[0] * EA / L == pytest.approx(3e5 - mu * P * d[0], rel=1e-6) and u[1] * 3 * EI / L ** 3 == pytest.approx(900 - mu * P * d[1], rel=1e-5)


def test_modes_follow_contact():
    """浮いた支持は固有振動数に効かない。接していれば効く"""
    L = 3000.0
    q = []
    for P in (0.0, 5000.0):
        f, N = bar(L, 12, [L], w=True)
        f.F.append((N[-1], np.array((0, 0, P))))
        q.append(f.solve([dict(gravity=1, force=1, state=1)], 4)[1][0])
    f, N = bar(L, 12, w=True)
    free = f.solve([dict(gravity=1)], 4)[1][0]
    assert q[1] == pytest.approx(free, rel=1e-9) and q[0] == pytest.approx(free, rel=1e-6)          # 横の振れは止めないので、最低次は同じ
    f, N = bar(L, 12, [L], w=True)
    up = f.solve([dict(gravity=1, state=1)], 4)[1]
    assert any(abs(x / free - 4.385) < .02 for x in up)                   # 先端支持の縦の 1 次 (3.9266/1.8751)² = 4.385


def test_unit():
    """3 機種: 初めの条件では結果が変わらず、載せるだけにすると支持の判定が出る。支持の無い系は同じ値"""
    seen = 0
    for u in ("unit_recip", "unit_turbo"):
        p = proj(u)
        ref, V = search.solved(p, None)
        U = get_unit(ref)
        pl = U.place(V)
        n = network.build(U, V, pl)
        st = state.assign(n, U.spec["kind"], p["op"], system.run(U.spec["kind"], V, p["op"]), V)
        a, b, c = (mech.analyze(U, V, pl, n, st, cond=q) for q in (None, dict(sup=0), dict(sup=1)))
        assert a == b
        for x, y in zip(a, c):
            if not x["ok"]:
                continue
            if not x["support"]:
                assert x["nozzle"] == y["nozzle"] and [m["f"] for m in x["modes"]] == [m["f"] for m in y["modes"]]
            for q in y["support"]:
                seen += 1
                assert q["F"] >= 0 and (q["F"] > 0) != (q["gap"] > 0) and q["T"] <= .3 * q["F"] * (1 + 1e-6)
        r = search.check(p, dict(cond=dict(sup=1)), False)
        k = [i for i in r["items"] if i["group"] == "支持" and ("浮き上がり" in i["name"] or i["name"].endswith("の荷重"))]
        assert len(k) == sum(len(m["support"]) for m in c if m["ok"])
    assert seen
