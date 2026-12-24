"""配置検討の API: 移動 → 引き直し → 検証 → 模擬運転 → 保存 → 採用 → 図面への反映 → 元に戻す"""
import time
import numpy as np
import pytest


@pytest.fixture(scope="module")
def cl(tmp_path_factory):
    import os
    from fastapi.testclient import TestClient
    from crwb import store
    d = tmp_path_factory.mktemp("data")
    old = store.ROOT, store.PROJ
    store.ROOT, store.PROJ = d, d / "projects"
    from crwb.app import app
    with TestClient(app) as c:
        yield c
    store.ROOT, store.PROJ = old


def wait(c, r, sec=170):
    assert r.status_code == 200, r.text
    j, t = r.json(), time.time()
    while time.time() - t < sec:
        q = c.get("/api/jobs/" + j["id"]).json()
        if q["state"] not in ("queued", "running"):
            assert q["state"] == "done", q
            return q
        time.sleep(.2)
    raise AssertionError("時間切れ")


def test_round_trip(cl):
    pid = cl.post("/api/projects", json=dict(name="配置", unit="unit_screw")).json()["id"]
    u = f"/api/p/{pid}/layout"
    g = cl.get(u).json()
    assert g["same"] and not g["lay"]["mv"] and {m["iid"] for m in g["movable"]} == {"sep", "cooler", "panel"}
    M0 = {q["iid"]: np.array(q["matrix"]) for q in g["view"]["parts"]}
    assert cl.post(u + "/plan", json=dict(mv={"casing": [10, 0, 0, 0]})).status_code == 400          # 圧縮機本体は動かせない
    assert cl.post(u + "/plan", json=dict(mv={"cooler": [10, 0, 0, 30]})).status_code == 400
    assert cl.post(u + "/plan", json=dict(mv={"cooler": ["x", 0, 0, 0]})).status_code == 400
    r = cl.post(u + "/plan", json=dict(mv={"cooler": [100, 0, 0, 0]})).json()
    assert not r["same"] and r["lay"]["mv"] == {"cooler": [100, 0, 0, 0]}
    M1 = {q["iid"]: np.array(q["matrix"]) for q in r["view"]["parts"]}
    assert abs(M1["cooler"][12] - M0["cooler"][12] - 100) < .1
    assert all(np.allclose(M1[i], M0[i]) for i in ("casing", "sep", "motor"))
    assert len(cl.get(f"/api/p/{pid}").json()["layout"]) == 0                                          # 検討中は設計に入らない
    wait(cl, cl.post(u + "/check"))
    wait(cl, cl.post(u + "/test", json=dict(tests=["rated", "slam"], assume=dict(t_valve=2))))
    g = cl.get(u).json()
    assert not g["check"]["stale"] and not g["test"]["stale"] and len(g["test"]["tests"]) == 2
    assert next(a["val"] for a in g["test"]["info"]["assume"] if a["key"] == "t_valve") == 2
    assert cl.post(u + "/test", json=dict(assume=dict(t_valve=-1))).status_code == 400
    s = cl.post(u + "/save", json=dict(name="案1")).json()["saved"]
    assert s[0]["brief"]["count"] and len(s[0]["tests"]) == 2
    before = cl.get(f"/api/p/{pid}/sheet/unit.svg").text
    p = cl.post(u + "/adopt").json()
    assert p["layout"]["mv"]["cooler"][0] == 100
    after = cl.get(f"/api/p/{pid}/sheet/unit.svg").text
    assert before != after                                                                             # 全体図に反映される
    # 採用した後に寸法を変えても、配管はつながったまま
    q = cl.post(f"/api/p/{pid}/edit", json=dict(values=dict(cooler=dict(L=p["V"]["cooler"]["L"] + 60))))
    assert q.status_code == 200, q.text
    from crwb import store
    from crwb.layout import network
    x = store.load(pid)
    U, V = store.unit_of(x), store.solve(x)[0]
    assert not network.build(U, V, U.place(V)).faults
    cl.post(f"/api/p/{pid}/undo")
    p = cl.post(f"/api/p/{pid}/undo").json()
    assert not p["layout"]
    assert cl.delete(u + "/save/" + s[0]["id"]).json()["saved"] == []


def test_route_edit(cl):
    """配管の別経路を選んで固定し、機器を動かしても端が追従する"""
    pid = cl.post("/api/projects", json=dict(name="経路", unit="unit_screw")).json()["id"]
    u = f"/api/p/{pid}/layout"
    o = cl.get(u + "/options/l_o1").json()
    assert len(o) >= 2 and o[0]["L"] <= o[-1]["L"]
    r = cl.post(u + "/plan", json=dict(fx={"l_o1": o[-1]["mid"]})).json()
    assert r["lay"]["rt"]["l_o1"] == r["lay"]["fx"]["l_o1"]
    r = cl.post(u + "/plan", json=dict(r["lay"], mv={"cooler": [50, 0, 0, 0]})).json()
    assert r["log"][0]["iid"] == "l_o1" and r["log"][0]["fixed"]
    assert cl.get(u + "/options/casing").status_code == 400
