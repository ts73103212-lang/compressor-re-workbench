"""部品構成: 標準の付属品、追加・削除・配置、経路の編集"""
import numpy as np
import pytest
from fastapi.testclient import TestClient
from crwb.core import REGISTRY
from crwb.parts.unit import UNITS, get_unit, resolve


@pytest.fixture(scope="module")
def c():
    from crwb.app import app
    with TestClient(app) as c:
        yield c


def ok(r):
    assert r.status_code < 300, r.text[:400]
    return r.json()


def new(c, u="unit_recip"):
    return "/api/p/" + ok(c.post("/api/projects", json=dict(name="試験", unit=u)))["id"]


@pytest.mark.parametrize("u", list(UNITS))
def test_standard(u):
    """配管・ガスケット・ボルト・弁・計装・ケーブルが標準で付き、全部品の寸法が範囲内"""
    V, _ = resolve(u, {})
    U = get_unit(u)
    ty = [t for _, t, *_ in U.parts]
    assert {"line", "gasket", "boltset", "valve", "gauge", "thermo", "transmitter", "tubing", "cable", "jbox"} <= set(ty)
    for i, t, *_ in U.parts:
        REGISTRY[t].clean(V[i])
    pl = U.place(V)
    assert set(pl) >= {q[0] for q in U.parts}
    for o, z, x in pl.values():
        assert abs(np.dot(z, x)) < 1e-6 and abs(np.linalg.norm(z) - 1) < 1e-6 and abs(np.linalg.norm(x) - 1) < 1e-6


@pytest.mark.parametrize("u", list(UNITS))
def test_follow(u):
    """架台を長くしても、フランジ継手のガスケットは相手の面から離れない（付属品が本体に追従する）"""
    U = get_unit(u)
    V0, _ = resolve(u, {})
    V1, _ = resolve(u, dict(base=dict(L=V0["base"]["L"] + 200)))
    a, b = U.place(V0), U.place(V1)
    d = {i: np.subtract(b[i][0], a[i][0]) for i in b if i.startswith("g_")}
    assert any(np.linalg.norm(x) > 1 for x in d.values())


def test_choice_number():
    """画面から 100 で届いても 100.0 の選択肢と一致する"""
    v = REGISTRY["gauge"].clean({**REGISTRY["gauge"].defaults(), "D": 100})
    assert v["D"] == 100.0 and isinstance(v["D"], float)


def test_add_remove(c):
    u = new(c)
    s0 = ok(c.get(u))
    n = len(s0["parts"])
    P = lambda **k: c.post(u + "/parts", json=k)
    s = ok(P(op="add", type="gauge", place=dict(p=[100, 200, 900], z=[0, -1, 0], rot=30, on="cyl1")))
    q = next(x for x in s["parts"] if x["iid"] == s["iid"])
    assert np.allclose(q["place"]["p"], [100, 200, 900]) and np.allclose(q["place"]["z"], [0, -1, 0]) and q["place"]["on"] == "cyl1"
    x1 = s["iid"]
    # 親を動かすと一緒に動く
    M = lambda s, i: np.array(next(x for x in s["parts"] if x["iid"] == i)["matrix"]).reshape(4, 4).T
    r0 = np.linalg.inv(M(s, "cyl1")) @ M(s, x1)
    s = ok(c.post(u + "/edit", json=dict(values=dict(base=dict(L=s["V"]["base"]["L"] + 100)))))
    assert np.allclose(np.linalg.inv(M(s, "cyl1")) @ M(s, x1), r0, atol=1e-6)
    # 経路部品（表計算から貼り付けた形でも受け取る）
    s = ok(P(op="add", type="tubing", name="追加チューブ", values=dict(path="0,0,1500; 0 0 2000\n500\t0\t2000")))
    assert s["V"][s["iid"]]["path"] == [[0, 0, 1500], [0, 0, 2000], [500, 0, 2000]]
    s = ok(c.post(u + "/edit", json=dict(values={s["iid"]: dict(path=[[0, 0, 1500], [0, 0, 1900]])})))
    # 本体は外せない、付属品は外して戻せる
    assert P(op="remove", iid="cyl1").status_code == 400
    s = ok(P(op="remove", iid="pg1"))
    assert [q["iid"] for q in s["removed"]] == ["pg1"] and len(s["parts"]) == n + 1
    s = ok(P(op="restore", iid="pg1"))
    assert len(s["parts"]) == n + 2 and not s["removed"]
    # 不正な入力
    for b in (dict(op="place", iid=x1, place=dict(p=["a", 0, 0])), dict(op="add", type="zzz"), dict(op="rename", iid="cyl1", name="a"), dict(op="add", type="gauge", place=dict(on=x1)), dict(op="restore", iid="zz"), dict(op="add", type="line", values=dict(path="1,2"))):
        r = P(**b)
        assert r.status_code == 400 and r.json()["error"], b
    # 版の差分に部品の増減が出る。元に戻す
    ok(c.post(u + "/rev", json=dict(note="A")))
    s = ok(P(op="remove", iid=x1))
    assert len(s["parts"]) == n + 1
    d = ok(c.get(u + "/diff?a=A"))
    assert any(q["key"] == "part" and q["b"] == "なし" for q in d)
    assert len(ok(c.post(u + "/undo"))["parts"]) == n + 2


def test_remove_parent(c):
    """取付先を外しても、付けた部品は今の位置に残る"""
    u = new(c)
    s = ok(c.post(u + "/parts", json=dict(op="add", type="generic", place=dict(p=[10, 20, 1500], z=[1, 0, 0], on="pg1"))))
    i = s["iid"]
    s = ok(c.post(u + "/parts", json=dict(op="remove", iid="pg1")))
    q = next(x for x in s["parts"] if x["iid"] == i)
    assert np.allclose(q["place"]["p"], [10, 20, 1500], atol=.01) and np.allclose(q["place"]["z"], [1, 0, 0], atol=1e-6) and q["place"]["on"] == ""


def test_free(c):
    """標準付属品を、同じ形・同じ位置の動かせる部品に置き換える"""
    u = new(c)
    s0 = ok(c.get(u))
    s = ok(c.post(u + "/parts", json=dict(op="free", iid="pg1")))
    P = lambda s, i: next(q for q in s["parts"] if q["iid"] == i)
    a, b = P(s0, "pg1"), P(s, s["iid"])
    assert b["extra"] and b["name"] == a["name"] and b["key"] == a["key"] and np.allclose(a["matrix"], b["matrix"]) and [q["iid"] for q in s["removed"]] == ["pg1"]
    s = ok(c.post(u + "/parts", json=dict(op="place", iid=b["iid"], place={**b["place"], "p": [1, 2, 3]})))       # 位置だけ変えて、向きと回転は変わらない
    m = P(s, b["iid"])["matrix"]
    assert np.allclose(m[:11], a["matrix"][:11], atol=1e-6) and np.allclose(m[12:15], [1, 2, 3])
    assert c.post(u + "/parts", json=dict(op="free", iid="cyl1")).status_code == 400
    assert c.post(u + "/parts", json=dict(op="add", type="gauge", values=dict(D=100), src="zzz")).status_code == 400


def test_path_text(c):
    """経路点は報告書で「n 点・延長」と書く。外した部品の結果が残っていても報告書を作れる"""
    from crwb import report, store
    u = new(c)
    s = ok(c.post(u + "/parts", json=dict(op="add", type="tubing", values=dict(path="0,0,0;0,0,300;400,0,300"))))
    pid = u.split("/")[-1]
    store.update(pid, lambda p: p["results"].update({"fem:zz:0": dict(stale=True)}))
    d = report.collect(store.view(store.load(pid)), lambda *a: [])
    rows = next(b for b in d["blocks"] if b[0] == "table" and b[1] == "部品寸法")[3]
    assert any(r[2] == "3 点・延長 700 mm" and r[3] == "" for r in rows) and not any("[[" in str(r[2]) for r in rows)
