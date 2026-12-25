"""写真 → 姿勢合わせ → 経路のクリック → 計算 → 組立への反映、を API で通す。
現物は、標準の 3D から配管 1 本の中ほどを 160 mm（入らない時は 96 mm）ずらしたもの。クリックの誤差は σ=1.5 画素"""
import numpy as np
import pytest
from fastapi.testclient import TestClient
from crwb import app as A
import unit_photos as U


@pytest.fixture(scope="module")
def c():
    with TestClient(A.app) as c:
        yield c


def ok(r):
    assert r.status_code == 200, r.text[:400]
    return r.json()


def bad(r, m):
    assert r.status_code == 400 and m in r.json()["error"], r.text[:400]


def dev(a, b):
    return float(np.linalg.norm(np.array(a) - b, axis=1).max())


@pytest.fixture(scope="module", params=list(U.LINE))
def shot(request):
    return request.param, U.views(request.param)


def setup(c, u, vs, rng):
    pid = ok(c.post("/api/projects", json=dict(name="経路", unit="unit_" + u)))["id"]
    w = f"/api/p/{pid}"
    s = ok(c.post(w + "/photos", data=dict(iid="@unit"), files=[("files", (f"{k}.jpg", v["jpg"], "image/jpeg")) for k, v in enumerate(vs)]))
    for q, v in zip(s["photos"], vs):
        pts = [dict(p3=p.tolist(), p2=(a + rng.normal(0, 1.5, 2)).tolist()) for p, a in zip(v["P"], v["uv"])]
        r = next(x for x in ok(c.post(f"{w}/photo/{q['id']}", json=dict(points=pts, solve=True)))["photos"] if x["id"] == q["id"])
        assert r["pose"]["rms"] < 5 and all(r["pose"]["inl"]) and len(r["pose"]["cov"]) == 7
    return w, [q["id"] for q in s["photos"]]


def test_flow(c, shot):
    u, (iid, std, true, vs) = shot
    rng = np.random.default_rng(5)
    w, F = setup(c, u, vs, rng)
    clk = {f: (v["path"] + rng.normal(0, 1.5, (len(true), 2))).tolist() for f, v in zip(F, vs)}
    s0 = ok(c.get(w))
    # 今の 3D を写真に重ねる線
    r = c.get(f"{w}/photo/{F[0]}/scene")
    assert r.status_code == 200 and len(r.content) > 16 * 2000
    # 既にある配管の経路を写真に合わせる（2 枚。1 枚は逆向きになぞる）
    s = ok(c.post(w + "/routes", json=dict(op="add", target=iid)))
    a = s["rid"]
    assert s["routes"][0]["start"]["p"] == pytest.approx(std[0].tolist(), abs=.1)
    ok(c.post(w + "/routes", json=dict(op="set", id=a, pts={F[0]: clk[F[0]], F[1]: clk[F[1]][::-1]})))
    r = ok(c.post(f"{w}/routes/{a}/solve"))["routes"][0]["res"]
    e2 = dev(r["path"], true)
    assert r["n"] == 2 and not r["err"] and e2 < 25 and abs(r["gap"] - U_gap(std, true)) < 25
    assert np.max(np.linalg.norm(np.array(r["P"]) - true, axis=1) - r["s95"]) < 12
    s = ok(c.post(f"{w}/routes/{a}/apply"))
    assert s["iid"] == iid and dev(s["V"][iid]["path"], true) == pytest.approx(e2, abs=.2) and "path" not in s["linked"].get(iid, [])
    assert s["meta"][iid]["path"]["src"] == "photo" and s["meta"][iid]["path"]["sigma"] > 0
    s = ok(c.post(w + "/undo"))
    assert s["V"] == s0["V"] and s["routes"][0]["res"]                      # 設計だけが戻り、なぞった経路は残る
    # 同じ配管が 3D に無い時: 外してから、ノズルを始点・終点に指定して 1 枚の写真から新しい部品にする
    ok(c.post(w + "/parts", json=dict(op="remove", iid=iid)))
    s = ok(c.post(w + "/routes", json=dict(op="add", type="line", name="写真の配管")))
    b = s["rid"]
    v = s0["V"][iid]
    ends = [dict(p=true[k].tolist(), fix=True, dn=v["dn"], cls=v[e]) for k, e in ((0, "e1"), (-1, "e2"))]
    ok(c.post(w + "/routes", json=dict(op="set", id=b, pts={F[0]: clk[F[0]]}, start=ends[0], end=ends[1], vals=dict(dn=v["dn"]))))
    r = next(q for q in ok(c.post(f"{w}/routes/{b}/solve"))["routes"] if q["id"] == b)["res"]
    e1 = dev(r["path"], true)
    assert r["n"] == 1 and not r["err"] and e1 < 25, (e1, r["warn"])
    # 太さを両縁の 2 点から求める
    m = ok(c.post(f"{w}/routes/{b}/od", json=dict(fid=F[0], **edges(vs[0], r["path"], r["od"]))))
    assert m["key"] == "dn" and v["dn"] in [q["v"] for q in m["cand"]]
    s = ok(c.post(f"{w}/routes/{b}/apply"))
    n = s["iid"]
    q = next(q for q in s["parts"] if q["iid"] == n)
    assert q["extra"] and q["name"] == "写真の配管" and s["V"][n]["dn"] == v["dn"] and dev(s["V"][n]["path"], true) == pytest.approx(e1, abs=.2)
    assert s["meta"][n]["path"]["src"] == "photo" and s["meta"][n]["sch"]["src"] == "assumed"
    # もう一度計算して反映すると、部品は増えずに置き換わる
    ok(c.post(w + "/routes", json=dict(op="set", id=b, pts=clk)))
    ok(c.post(f"{w}/routes/{b}/solve"))
    t = ok(c.post(f"{w}/routes/{b}/apply"))
    assert t["iid"] == n and len(t["parts"]) == len(s["parts"]) and dev(t["V"][n]["path"], true) < 25
    assert c.get(f"{w}/sheet/{n}.svg").status_code == 200                # 部品図になる
    print(f"{u}: 真値との最大のずれ 2 枚 {e2:.1f} mm、1 枚＋両端 {e1:.1f} mm、3D との離れ {U_gap(std, true):.0f} mm")


def U_gap(a, b):
    from crwb.rev.unitphoto import gap
    return gap(a, b)


def edges(v, path, od):
    """最も長く写っている区間の中央の、管の両縁"""
    P = np.array(path)
    p2 = U.px(v["cam"], P)[0]
    k = int(np.linalg.norm(np.diff(p2, axis=0), axis=1).argmax())
    X, d = (P[k] + P[k + 1]) / 2, (P[k + 1] - P[k]) / np.linalg.norm(P[k + 1] - P[k])
    R, t, _ = v["cam"]
    n = np.cross(X + R.T @ t, d)
    n /= np.linalg.norm(n)
    q = U.px(v["cam"], np.array([X - n * od / 2, X + n * od / 2]))[0]
    return dict(a=q[0].tolist(), b=q[1].tolist())


def test_click_error(shot):
    """クリックが粗い時（対応点 σ=3 画素、経路 σ=6 画素。3000×2250 画素の写真）の誤差。大きく外れた時は必ず注意が出る。
    40 回ずつ測った「最大のずれ」の中央値は、2 枚＋両端 6〜8 mm、2 枚だけ 23〜25 mm、1 枚＋両端 6〜14 mm、1 枚＋始点 39〜45 mm（軸の取り違えが 3〜4 割）"""
    from crwb.parts.unit import resolve
    from crwb.rev import unitphoto as W
    u, (iid, std, true, vs) = shot
    v0, rng = resolve("unit_" + u, {})[0][iid], np.random.default_rng(2)
    box = [(true.min(0) - 1500).tolist(), (true.max(0) + 1500).tolist()]
    E = [dict(p=true[k].tolist(), fix=True) for k in (0, -1)]
    res = {}
    for name, n, st, en in (("2+", 2, *E), ("1+", 1, *E), ("1s", 1, E[0], None)):
        d, cover, silent = [], [], 0
        for _ in range(10):
            V = []
            for k, v in enumerate(vs[:n]):
                q = dict(w=U.W, h=U.H, f=v["cam"][2], f_known=True, points=[dict(p3=p.tolist(), p2=(a + rng.normal(0, 3, 2)).tolist()) for p, a in zip(v["P"], v["uv"])])
                V.append(dict(fid=str(k), pts=(v["path"] + rng.normal(0, 6, (len(true), 2))).tolist(), pose=W.pose(q), w=U.W, h=U.H, s=W.spx(q)))
            r = W.solve(dict(views=V, start=st, end=en, axes=None, type="line", vals=v0, box=box, target=None))
            e = np.linalg.norm(np.array(r["P"]) - true, axis=1)
            d.append(e.max())
            cover += list(e <= np.array(r["s95"]) + 1e-6)
            silent += e.max() > 60 and not r["warn"]
        res[name] = (float(np.median(d)), float(np.mean(cover)), silent)
    print(u, {k: tuple(round(x, 2) for x in v) for k, v in res.items()})
    assert res["2+"][0] < 16 and res["1+"][0] < 30 and res["2+"][1] > .8 and not any(q[2] for q in res.values())


def test_guard(c):
    """入力が足りない・誤っている時は、理由を付けて断る。写真や姿勢を変えたら前の結果を残さない"""
    iid, std, true, vs = U.views("screw")
    rng = np.random.default_rng(1)
    w, F = setup(c, "screw", vs, rng)
    bad(c.post(w + "/routes", json=dict(op="add", type="valve")), "配管・チューブ・ケーブル")
    a = ok(c.post(w + "/routes", json=dict(op="add", type="cable")))["rid"]
    bad(c.post(f"{w}/routes/{a}/solve"), "写真の上で")
    bad(c.post(f"{w}/routes/{a}/apply"), "先に経路を計算")
    ok(c.post(w + "/routes", json=dict(op="set", id=a, pts={F[0]: vs[0]["path"].tolist()})))
    bad(c.post(f"{w}/routes/{a}/solve"), "始点")
    ok(c.post(w + "/routes", json=dict(op="set", id=a, pts={F[1]: vs[1]["path"][:-1].tolist()})))
    bad(c.post(f"{w}/routes/{a}/solve"), "折れ点の数")
    bad(c.post(w + "/routes", json=dict(op="set", id=a, pts={F[1]: [["x", 1]]})), "数値")
    ok(c.post(w + "/routes", json=dict(op="set", id=a, pts={F[1]: vs[1]["path"].tolist()}, vals=dict(od=20))))
    s = ok(c.post(f"{w}/routes/{a}/solve"))
    assert s["routes"][0]["res"]["od"] == 20 and dev(s["routes"][0]["res"]["P"], true) < 25
    s = ok(c.post(f"{w}/routes/{a}/apply"))
    assert next(q for q in s["parts"] if q["iid"] == s["iid"])["type"] == "cable"
    bad(c.post(f"{w}/photo/{F[0]}", json=dict(iid="casing")), "入れ替えられません")
    s = ok(c.post(f"{w}/photo/{F[0]}", json=dict(clear_pose=True)))
    assert s["routes"][0]["res"] is None
    s = ok(c.delete(f"{w}/photo/{F[0]}"))
    assert list(s["routes"][0]["pts"]) == [F[1]] and len(s["photos"]) == 1
    p = [dict(p3=q.tolist(), p2=v.tolist()) for q, v in zip(vs[1]["P"][:3], vs[1]["uv"])]
    bad(c.post(f"{w}/photo/{F[1]}", json=dict(points=p, solve=True)), "4 点以上")
    # 3D のクリックを、近くの口の中心に寄せる
    M = np.array(next(q for q in s["parts"] if q["iid"] == iid)["matrix"]).reshape(4, 4).T
    r = ok(c.post(w + "/anchor", json=dict(iid=iid, p=(std[0] + (5, 0, 5)).tolist())))
    assert np.allclose(r[0]["p"], std[0], atol=.2) and r[0]["dn"] == s["V"][iid]["dn"] and np.allclose(M, np.eye(4))
    assert ok(c.post(w + "/routes", json=dict(op="del", id=a)))["routes"] == []


@pytest.mark.parametrize("u", ["screw"])
def test_lens(u):
    """スマホの広角のゆがみを付けた合成写真: 補正の有無で、経路の最大のずれを比べる（対応点 8 点、誤差 1.5 画素、2 枚）。
    12 回ずつ測った中央値は、ゆがみあり 補正なし 13.7 mm → 補正あり 4.0 mm、ゆがみなし 3.8 mm → 3.8 mm（tools/route_accuracy.py --lens）"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    from route_accuracy import lens_table
    r = lens_table(u, 6, clicks=((1.5, 1.5),), modes=("2",))
    m = {(any(k), a): float(np.median(e)) for (k, _, _, a), e in r.items()}
    assert m[True, "auto"] < .5 * m[True, "off"] and m[True, "auto"] < 8     # ゆがみのある写真
    assert m[False, "auto"] <= m[False, "off"] + .5                       # ゆがみの無い写真


def test_lens_pool(c):
    """画面と同じ手順。同じカメラの写真でゆがみが分かると、先に合わせた写真も合わせ直す"""
    u = "screw"
    iid, std, true, vs = U.views(u, K=U.WIDE, near=.62)
    pid = ok(c.post("/api/projects", json=dict(name="ゆがみ", unit="unit_" + u)))["id"]
    w, rng = f"/api/p/{pid}", np.random.default_rng(0)
    F = [q["id"] for q in ok(c.post(w + "/photos", data=dict(iid="@unit"), files=[("files", (f"{k}.jpg", v["jpg"], "image/jpeg")) for k, v in enumerate(vs)]))["photos"]]
    P = [[dict(p3=p.tolist(), p2=(a + rng.normal(0, 1.5, 2)).tolist()) for p, a in zip(v["P"], v["uv"])] for v in vs]
    s = ok(c.post(f"{w}/photo/{F[0]}", json=dict(points=P[0][:6], solve=True)))
    z = s["photos"][0]["pose"]
    assert z["lens"]["state"] == "few" and "対応点" in z["lens"]["why"] and not z["k"]
    s = ok(c.post(f"{w}/photo/{F[1]}", json=dict(points=P[1], solve=True)))
    a, b = (q["pose"] for q in s["photos"])
    assert b["lens"]["state"] in ("fit", "shared") and b["k"][0] > .04 and a["lens"]["state"] == "shared" and a["k"] and s["reposed"] == ["0.jpg"]
    assert c.get(f"{w}/photo/{F[0]}/scene").status_code == 200
    s = ok(c.post(w + "/routes", json=dict(op="add", target=iid)))
    ok(c.post(w + "/routes", json=dict(op="set", id=s["rid"], pts={f: (v["path"] + rng.normal(0, 1.5, (len(true), 2))).tolist() for f, v in zip(F, vs)})))
    r = ok(c.post(f"{w}/routes/{s['rid']}/solve"))["routes"][0]["res"]
    assert not r["err"] and dev(r["path"], true) < 25
    o = np.array(r["over"][F[0]])                                        # 写真に重ねる輪郭は、ゆがんだ写真の管の両脇を通る
    d = min(np.linalg.norm(o[:, :2] - (vs[0]["path"][1] + vs[0]["path"][2]) / 2, axis=1))
    assert d < 60, d
    s = ok(c.post(f"{w}/photo/{F[0]}", json=dict(lens="off", solve=True, points=P[0])))
    assert s["photos"][0]["pose"]["lens"]["state"] == "off" and not s["photos"][0]["pose"]["k"]
