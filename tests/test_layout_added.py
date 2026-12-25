"""「＋ 部品を追加」で置いた機器を配置検討で動かす: 付属品の追従、配管の引き直し、採用（部品の位置と経路への書込み）、元に戻す"""
import copy
import numpy as np
import pytest
from crwb.layout import added, network, route, search
from crwb.parts.unit import get_unit, matrix
from test_layout_api import cl, wait  # noqa: F401  API の試験の準備
from test_layout_physics import proj

I = dict(z=[0, 0, 1], x=[1, 0, 0], on="", rot=0.0)
AT = (-1400.0, -1700.0, 0.0)                                             # 横置き容器の位置。N1 は (-2000, -1700, 1049)、N2 は (-1100, -1700, 1049)


def parts():
    """横置き容器、本体の送出弁から容器への配管、容器の出口のガスケット・ボルト・弁、その先の配管"""
    e = lambda i, t, nm, p=(0, 0, 0), **k: dict(iid=i, type=t, name=nm, place=dict(I, p=list(p)) | k)
    X = [e("x1", "hvessel", "受槽", AT), e("x2", "line", "送り管"), e("x3", "gasket", "出口ガスケット", (-1100, -1700, 1049)), e("x4", "boltset", "出口ボルト", (-1100, -1700, 1049)), e("x5", "valve", "出口弁", (-1100, -1700, 1053.5)), e("x6", "line", "出口管")]
    V = dict(x1={}, x2=dict(dn=80, e1="20K", e2="20K", path=[[205.8, -95.1, 1972.5], [-2000, -95.1, 1972.5], [-2000, -1700, 1972.5], [-2000, -1700, 1049]]),
             x3=dict(dn=80, cls="20K", t=4.5), x4=dict(dn=80, cls="20K", cls2="20K", tg=4.5), x5=dict(dn=80, cls="20K"))
    from crwb.core import REGISTRY
    from crwb.parts.piping import Valve
    z = 1053.5 + Valve.ff(REGISTRY["valve"].defaults() | V["x5"])
    V["x6"] = dict(dn=80, e1="20K", e2="20K", path=[[-1100, -1700, z], [-1100, -1700, z + 500], [-1100, -2600, z + 500]])
    return X, V


@pytest.fixture
def p():
    X, V = parts()
    q = proj("unit_screw", extra=X, values=V)
    q["layout"], q["meta"] = {}, {}
    return q


def build(p, lay=None):
    U, V, pl = added.solved(p, lay)
    return U, V, pl, network.build(U, V, pl)


def test_move_and_follow(p):
    """容器を動かすと、ガスケット・ボルト・弁・片端だけの配管は形のまま付いて行き、両端のある配管は端を合わせる"""
    _, V0, pl0, net0 = build(p)
    assert net0.nodes[("x1", "N1")].mate == ("x2", "2") and net0.nodes[("x2", "1")].mate == ("v_out", "2")
    n = len(net0.faults)
    lay, log = route.refresh(p, dict(mv={"x1": [-200, -300, 50, 0]}))
    U, V, pl, net = build(p, lay)
    assert len(net.faults) == n and net.nodes[("x1", "N1")].mate == ("x2", "2") and net.nodes[("x2", "1")].mate == ("v_out", "2")
    d = np.array((-200, -300, 50))
    for i in ("x1", "x3", "x4", "x5"):
        assert np.allclose(np.subtract(pl[i][0], pl0[i][0]), d, atol=1e-3), i
    assert np.allclose(np.subtract(V["x6"]["path"], V0["x6"]["path"]), d, atol=1e-2)      # 片端だけつながる配管
    assert np.allclose(V["x2"]["path"][0], V0["x2"]["path"][0], atol=.01)                 # 本体側の端は動かない
    assert all(np.allclose(pl[i][0], pl0[i][0]) for i in pl0 if i not in p["values"])      # 標準の部品は動かない
    assert {q["iid"] for q in log} == {"x2", "x6"} and all(q["ok"] for q in log)


@pytest.mark.parametrize("a", (90, 180, 270))
def test_turn(p, a):
    lay, log = route.refresh(p, dict(mv={"x1": [-600, -900, 0, a]}))
    U, V, pl, net = build(p, lay)
    assert net.nodes[("x1", "N1")].mate == ("x2", "2") and net.nodes[("x3", "1")].mate == ("x1", "N2") and net.nodes[("x5", "2")].mate == ("x6", "1")
    s = [np.subtract(b, a) / np.linalg.norm(np.subtract(b, a)) for a, b in zip(V["x2"]["path"], V["x2"]["path"][1:])]
    assert all(abs(a @ b) < 1e-3 for a, b in zip(s, s[1:]))


def test_standard_machine_moves(p):
    """標準の機器を動かしても、追加した配管の端が付いて行く"""
    lay, _ = route.refresh(p, dict(mv={"sep": [40, 0, 0, 0]}))
    *_, net0 = build(p)
    *_, net = build(p, lay)
    assert net.nodes[("x2", "1")].mate == ("v_out", "2") and net.nodes[("x2", "2")].mate == ("x1", "N1") and len(net.faults) == len(net0.faults)


def test_rigid_link_is_reported(p):
    """間に自由経路の配管が無い組は引き直せない。黙って外さず、どこが外れるかを知らせる"""
    p["extra"] = [e for e in p["extra"] if e["iid"] not in ("x2",)]
    U, V, pl, net = build(p)
    n = net.nodes[("v_out", "2")]
    v = dict(p["values"], x9=dict(dn=80, cls="20K"))
    p = dict(p, extra=p["extra"] + [dict(iid="x9", type="valve", name="直付け弁", place=dict(I, p=n.p.tolist(), z=[-1, 0, 0], x=[0, 0, 1]))], values=v)
    assert build(p)[3].nodes[("x9", "1")].mate == ("v_out", "2")
    lay, log = route.refresh(p, dict(mv={"x9": [0, 100, 0, 0]}))
    assert any(q["iid"] == "x9" and not q["ok"] and "外れます" in q["why"] for q in log)
    assert any(f["iid"] == "x9" for f in build(p, lay)[3].faults)


def test_parent(p):
    """取付先のある部品は、取付先と一緒に動き、その上で自分の移動量を足す"""
    U, V, pl, _ = build(p)
    M = np.linalg.inv(matrix(pl["cooler"])) @ matrix(((0, 1500, 900), (0, 0, 1), (1, 0, 0)))
    p["extra"].append(dict(iid="x7", type="generic", name="箱", place=dict(p=M[:3, 3].tolist(), z=M[:3, 2].tolist(), x=M[:3, 0].tolist(), on="cooler", rot=0)))
    lay, _ = route.refresh(p, dict(mv={"cooler": [100, 0, 0, 0], "x7": [0, 50, 0, 0]}))
    a = build(p, lay)[2]["x7"]
    assert np.allclose(a[0], (100, 1550, 900), atol=.01)
    q = copy.deepcopy(p)
    q["layout"] = lay
    added.bake(q)
    assert q["extra"][-1]["place"]["on"] == "cooler" and set(q["layout"]["mv"]) == {"cooler"}
    assert np.allclose(build(q, q["layout"])[2]["x7"][0], a[0], atol=.01)


def test_bake_keeps_shape(p):
    """採用の前後で、全部品の位置と経路が同じ。採用後は移動量 0 が今の位置になる"""
    lay, _ = route.refresh(p, dict(mv={"x1": [-300, -400, 0, 90], "cooler": [100, 0, 0, 0]}, sp=[["x2", .4]]))
    assert lay["sp"]
    U, V, pl, _ = build(p, lay)
    q = copy.deepcopy(p)
    q["layout"] = copy.deepcopy(lay)
    added.bake(q)
    assert set(q["layout"]["mv"]) == {"cooler"} and "fo" not in q["layout"]
    U2, V2, pl2, net = build(q, q["layout"])
    assert set(pl2) == set(pl) and "sp_1_x2" in pl
    for i in pl:
        assert np.allclose(matrix(pl[i]), matrix(pl2[i]), atol=2e-3), i
    again, log = route.refresh(q, copy.deepcopy(q["layout"]))
    assert not again["fo"] and not [r for r in log if r["iid"][0] == "x"]
    back, _ = route.refresh(q, dict(mv={}))                               # 標準の機器を戻すと、追加した配管も付いて行く
    assert not back["mv"]


def test_support_and_own_route(p):
    """追加した配管にも、支持と利用者の経路を使える。支持を付けられない所は理由を添えて断る"""
    lay, log = route.refresh(p, dict(sp=[["x2", .4], ["x2", .97]]))
    assert lay["sp"] == [["x2", .4]] and any("支持を付けられません" in q["why"] for q in log)
    o = route.options(p, lay, "x2")
    assert len(o) >= 2
    lay, log = route.refresh(p, dict(mv={"x1": [0, -200, 0, 0]}, fx={"x2": o[-1]["mid"]}))
    *_, net = build(p, lay)
    assert net.nodes[("x2", "2")].mate == ("x1", "N1") and next(q for q in log if q["iid"] == "x2")["fixed"]


def test_rebase(p):
    """保存した案は、採用で部品の位置が変わった後でも、同じ場所を指す"""
    lay, _ = route.refresh(p, dict(mv={"x1": [-300, 100, 0, 90]}))
    want = build(p, lay)[2]["x1"]
    q = copy.deepcopy(p)
    q["layout"] = route.refresh(p, dict(mv={"x1": [500, 0, 0, 180]}))[0]
    added.bake(q)
    r = added.rebase(q, copy.deepcopy(lay))
    assert r["mv"]["x1"] != lay["mv"]["x1"] and np.allclose(matrix(build(q, dict(mv=r["mv"]))[2]["x1"]), matrix(want), atol=.06)
    assert added.valid(p, lay) == (lay, False)
    cut, was = added.valid(q, lay)
    assert was and not cut["mv"] and not cut["fo"]


def test_checks(p):
    """追加した機器の重なり・据付面を調べ、直し方を操作で示す"""
    lay, _ = route.refresh(p, dict(mv={"x1": [0, 0, 300, 0]}))
    r = search.check(p, lay, "fast")
    q = next(i for i in r["items"] if i["iid"] == "x1" and "据付面" in i["name"])
    assert q["state"] == "warn" and q["act"]["mv"] == ["x1", 0, 0, -300.0]
    r = search.check(p, route.refresh(p, dict(mv={"x1": [1500, 1500, 0, 0]}), False)[0], "fast")
    assert any(i["group"] == "干渉・すきま" and i["state"] == "ng" and "受槽" in i["name"] for i in r["items"])


def test_api(cl):  # noqa: F811
    """画面と同じ道筋: 追加 → 移動 → 検証 → 保存 → 採用 → 案を開く → 元に戻す"""
    pid = cl.post("/api/projects", json=dict(name="追加機器", unit="unit_screw")).json()["id"]
    X, V = parts()
    ids = {}
    for e in X[:2]:
        r = cl.post(f"/api/p/{pid}/parts", json=dict(op="add", type=e["type"], name=e["name"], values=V[e["iid"]], place=dict(p=e["place"]["p"], z=[0, 0, 1], rot=0)))
        assert r.status_code == 200, r.text
        ids[e["iid"]] = r.json()["parts"][-1]["iid"]
    a, b = ids["x1"], ids["x2"]
    u = f"/api/p/{pid}/layout"
    g = cl.get(u).json()
    m = next(q for q in g["movable"] if q["iid"] == a)
    assert m["extra"] and m["main"] and b not in {q["iid"] for q in g["movable"]} and b in g["lines"]
    g = cl.post(u + "/plan", json=dict(mv={a: [-200, 0, 0, 0]})).json()
    assert g["lay"]["mv"][a][0] == -200 and [q["iid"] for q in g["log"]] == [b] and not g["same"]
    wait(cl, cl.post(u + "/check"))
    g = cl.get(u).json()
    assert not g["check"]["stale"] and a in g["check"]["changed"]
    cl.post(u + "/save", json=dict(name="案"))
    s0 = cl.get(f"/api/p/{pid}/sheet/unit.svg").text
    q = cl.post(u + "/adopt").json()
    assert next(x for x in q["parts"] if x["iid"] == a)["place"]["p"] == [-1600, -1700, 0] and q["V"][b]["path"][-1] == [-2200, -1700, 1049]
    assert cl.get(f"/api/p/{pid}/sheet/unit.svg").text != s0              # 図面に反映される
    g = cl.get(u).json()
    assert g["same"] and not g["lay"]["mv"] and not g["check"]["stale"]    # 形は同じなので、検証の結果は有効のまま
    assert not cl.get(u + "/save/" + g["saved"][0]["id"]).json()["lay"]["mv"]      # 案の場所 = 今の場所
    q = cl.post(f"/api/p/{pid}/undo").json()
    assert next(x for x in q["parts"] if x["iid"] == a)["place"]["p"] == [-1400, -1700, 0] and q["V"][b]["path"][-1] == [-2000, -1700, 1049]
    assert cl.get(u).json()["check"]["stale"]
    cl.post(u + "/plan", json=dict(mv={a: [-100, 0, 0, 0]}))
    cl.post(f"/api/p/{pid}/parts", json=dict(op="remove", iid=a))         # 案の途中で部品を外しても壊れない
    g = cl.get(u)
    assert g.status_code == 200 and not g.json()["lay"]["mv"] and g.json()["log"]
