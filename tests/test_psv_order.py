"""安全弁と逆止弁の並び。逆止弁が閉じたまま固着しても、圧縮機と冷却器の側が安全弁で守られること"""
import numpy as np
import pytest
from crwb.layout import network, optest, search, state
from crwb.parts.unit import UNITS, get_unit
from crwb.perf import system

RECIP = [u for u in UNITS if UNITS[u].spec["kind"] == "recip"]


def load(u):
    op = {a: b for a, b in get_unit(u).spec.items() if a != "kind"}
    ref, V = search.solved(dict(unit=u, extra=[], off=[], values={}, unlocked={}, materials={}, op=op))
    return get_unit(ref), V, op


def plant(u, **assume):
    U, V, op = load(u)
    return optest.Plant(U, V, op, {}, assume)


def discharge(u):
    """最終段の吐出口から、部品のつながりだけで着ける物。戻り: (逆止弁を通らずに着く部品, そこで行き当たる逆止弁, 部品の種別)"""
    U, V, op = load(u)
    net = network.build(U, V, U.place(V))
    kind = U.spec["kind"]
    n0 = ("casing", "dis") if kind == "screw" else state.nozzle(net, kind, len(system.run(kind, V, op)["stages"]), "dis")
    seen, stop, todo = set(), set(), [n0]
    while todo:
        m = net.nodes[todo.pop()].mate
        if not m or m[0] in seen:
            continue
        i = m[0]
        if net.types[i] == "valve" and V[i]["form"] == "逆止弁":
            stop.add(i)
            continue
        seen.add(i)
        b = net.bodies[i]
        if b.role != "compressor":
            todo += [(i, k.key) for k in b.ports if k.key != m[1]] if b.role == "vessel" else net.across(m)
    return seen, stop, net.types


@pytest.mark.parametrize("u", list(UNITS))
def test_relief_before_check_valve(u):
    seen, stop, ty = discharge(u)
    assert stop == {"v_ck"}
    assert [i for i in seen if ty[i] == "relief"], "逆止弁より手前に安全弁が無い"


@pytest.mark.parametrize("u", list(UNITS))
def test_model_puts_relief_before_check_valve(u):
    """模擬運転の区間分けでも、逆止弁のすぐ手前の区間が安全弁で直接守られる"""
    P = plant(u)
    assert P.vol[-2]["name"] == "吐出（逆止弁の手前）" and P.vol[-2]["psv"] and not P.vol[-1]["psv"]


@pytest.mark.parametrize("u", RECIP)
def test_stuck_check_valve(u):
    """逆止弁が閉じたまま固着しても、手前の圧力は安全弁の設定の 1.1 倍以内に収まる"""
    P = plant(u, t_ck=1e9)

    def y0(y, ix):
        y[ix["ck"]] = 0.0
        return y
    o = optest.simulate(P, 10.0, optest._base(P), y0)
    v = P.vol[-2]
    p = o["p"][:, -2]
    assert o["mc"].max() < 1e-3 * P.m0                                   # 逆止弁は開いていない
    assert p.max() > v["ps"]                                             # 安全弁が要る状態になっている
    assert p.max() <= (v["ps"] - optest.PA) * 1.1 + optest.PA


def swap(P, *Q):
    """安全弁を、最終段の区間 Q（0 は圧縮機のすぐ後、-1 は逆止弁の先）に置き直したモデル"""
    segs = P.path[-1][0]
    k = [i for s in segs for i in s.psv]
    for s in segs:
        s.psv = []
    for q in Q:
        segs[q].psv = k
    P._volumes()
    return P


def test_relief_after_check_valve_does_not_protect_compressor():
    """安全弁が逆止弁の先にだけある時は、手前の区間を「守られている」とみなさない"""
    P = swap(plant("unit_vrecip"), -1)
    assert [v["prot"] for v in P.vol[-3:]] == [False, False, True]
    r = optest._one(P, "slam")
    q = {i["name"]: i for i in r["items"]}
    assert q["吐出（逆止弁の手前）の圧力"]["state"] == "ng" and "逆止弁の先" in q["吐出（逆止弁の手前）の圧力"]["why"]
    assert "逆止弁の先" in q["吐出（後部冷却器の手前）の圧力"]["why"]
    assert q["安全弁の吹出し量"]["state"] == "ng" and "倍以上" not in q["安全弁の吹出し量"]["fix"]


def test_relief_before_check_valve_limits_compressor_side_only():
    """手前の安全弁は、冷却器を通して手前の全区間を守る。逆止弁の先は、圧縮機から来る圧力だけを抑える"""
    P = plant("unit_vrecip")
    assert [(v["prot"], v["via"]) for v in P.vol[-3:]] == [(True, False), (True, False), (True, True)]
    r = optest._one(P, "slam")
    q = {i["name"]: i for i in r["items"]}
    assert "送出側から入る圧力" in q["送出（逆止弁の先）の圧力"]["why"]
    P = swap(P, 0)                                                       # 後部冷却器の手前に置いても、吹出し量に数える
    q = {i["name"]: i for i in optest._one(P, "slam")["items"]}
    assert q["安全弁の吹出し量"]["val"] > 0
    P = swap(P)
    assert not any(v["prot"] for v in P.vol[-3:])
    P = swap(plant("unit_vrecip"), 1, -1)
    assert [(v["prot"], v["via"]) for v in P.vol[-3:]] == [(True, False), (True, False), (True, False)]


@pytest.mark.parametrize("u", [u for u in UNITS if u != "unit_screw"])
def test_joint_labels(u):
    """継手の名前が並びと合う（ガスケットとボルトは、名前で部品表と図面に出る）"""
    U, V, _ = load(u)
    pl, nm = U.place(V), {q[0]: q[2] for q in U.parts}
    net = network.build(U, V, pl)
    for k, side in (("1", "入口"), ("2", "出口")):
        g = net.nodes[("v_ck", k)].mate[0]
        assert nm[g] == f"ガスケット（逆止弁 {side}）" and nm["b" + g[1:]] == f"ボルト・ナット（逆止弁 {side}）"
    g = net.nodes[("te2b", "1")].mate[0]
    assert nm[g].endswith("ティー 入口）")
    a, b = (np.array(pl[i][0]) for i in ("te2b", "v_ck"))
    assert np.linalg.norm(a - b) > V["te2b"]["L"]                        # ガスケットの分だけ離れて、重ならない


@pytest.mark.parametrize("u", ["unit_screw", "unit_turbo", "unit_recip"])
def test_no_overlap_around_check_valve(u):
    """安全弁・ティー・逆止弁・送出配管と、まわりの部品が重ならない（残りの機種は test_units_new.py が全部品で調べる）"""
    from crwb import tasks
    from crwb.parts.unit import matrix
    U, V, _ = load(u)
    pl, ty = U.place(V), {q[0]: q[1] for q in U.parts}
    own = [i for i in ty if i in ("v_ck", "te2b", "l_out", "p_out", "v_out") or ty[i] == "relief"]
    bb = {i: tasks._bbox(ty[i], V[i], matrix(pl[i])) for i in ty}
    jn = U.joined(V)                                                     # つながる相手（ガスケット・ボルト・取付座）は除く
    c = [(a, b) for a in own for b in ty if b != a and (b not in own or a < b) and frozenset((a, b)) not in jn and np.all(bb[a][0] <= bb[b][1]) and np.all(bb[b][0] <= bb[a][1])]
    assert not [q for q in tasks._pairs(u, V, c) if q[2] > 1]
