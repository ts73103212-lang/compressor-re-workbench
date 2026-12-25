"""写真で指した 1 点から、弁・計器の取付位置を求める。合成写真（3000×2250 画素）の真の位置に誤差を加えて指し、元の位置に戻るか。
指す誤差は、付け根など縁のはっきりした所 σ=3.6 画素、弁箱の中心 σ=5.4 画素（目分量）、対応点 σ=3 画素"""
import json
import numpy as np
import pytest
from fastapi.testclient import TestClient
from crwb import app as A, store
from crwb.rev import mount as M, trace as T, unitphoto as W
import unit_photos as U


@pytest.fixture(scope="module")
def c():
    with TestClient(A.app) as c:
        yield c


def ok(r):
    assert r.status_code == 200, r.text[:400]
    return r.json()


@pytest.fixture(scope="module", params=["screw", "turbo", "recip"])
def shot(request, c):
    """プロジェクトと、向きを合わせた写真 2 枚"""
    u = request.param
    iid, std, true, vs = U.views(u)
    pid = ok(c.post("/api/projects", json=dict(name="取付位置", unit="unit_" + u)))["id"]
    w, rng = f"/api/p/{pid}", np.random.default_rng(3)
    F = [q["id"] for q in ok(c.post(w + "/photos", data=dict(iid="@unit"), files=[("files", (f"{k}.jpg", v["jpg"], "image/jpeg")) for k, v in enumerate(vs)]))["photos"]]
    for f, v in zip(F, vs):
        ok(c.post(f"{w}/photo/{f}", json=dict(points=[dict(p3=p.tolist(), p2=(a + rng.normal(0, 3, 2)).tolist()) for p, a in zip(v["P"], v["uv"])], solve=True)))
    return u, w, pid, F, vs, iid


def seen(js, cam, X, own):
    """点 X が写真に写っているか（真のカメラで、最初に当たる面が own か）"""
    q, z = cam.px([X])
    if not (20 < q[0][0] < U.W - 20 and 20 < q[0][1] < U.H - 20):
        return False
    try:
        h = T.hit(js, cam, q[0])
    except ValueError:
        return False
    return h["iid"] == own and np.linalg.norm(np.array(h["p"]) - X) < 40


def test_accuracy(shot):
    """真の位置とのずれを、写真 1 枚と 2 枚で測る"""
    u, w, pid, F, vs, moved = shot
    p = store.load(pid)
    base = M.job(p | dict(mounts=[]), dict(pts={f: [0, 0] for f in F}, applied=None, type="gauge", vals={}, mode=None, dir=None))
    js, rng = base["js"], np.random.default_rng(1)
    cams = [T.Cam(U.cv2.Rodrigues(v["cam"][0])[0], v["cam"][1], v["cam"][2], U.W, U.H) for v in vs]
    res = {}
    for i, L in base["lines"].items():
        P = np.array(L["path"])
        for k in range(len(P) - 1):
            a, d, lo, hi = M._room(L, k)
            if i == moved or hi - lo < 160:
                continue
            w0, od = (lo + hi) / 2 + rng.uniform(-.2, .2) * (hi - lo - 160), M.PIPE[L["dn"]][0]
            for t in ("gauge", "valve"):
                side = M._side(d)[0][1]
                X = a + d * w0 + (side * od / 2 if t == "gauge" else 0)
                on = [n for n, m in enumerate(cams) if seen(js, m, X - side * 2 if t == "gauge" else a + d * w0 + (m.C - X) / np.linalg.norm(m.C - X) * od / 2, i)]
                for use in ([on[:1], on] if len(on) > 1 else [on]):
                    if not use:
                        continue
                    V = [dict(base["views"][n], p=(cams[n].px([X])[0][0] + rng.normal(0, 3.6 if t == "gauge" else 5.4, 2)).tolist(), s=M.click_px(dict(w=U.W, h=U.H), t)) for n in use]
                    try:
                        r = M.solve(base | dict(type=t, views=V, mode="line"))
                    except ValueError as e:                              # 奥行き方向の管・直線部が足りない時は、理由を出して止まる
                        assert "奥行き" in str(e) or "直線部" in str(e), e
                        res.setdefault(("断り", t), []).append(1)
                        continue
                    k_ = (t, len(use))
                    if r["on"] != i or (t == "gauge" and np.dot(r["z"], side) < .9):
                        res.setdefault(("取り違え", *k_), []).append(bool(r["warn"]))
                        continue
                    if any("はみ出し" in q for q in r["warn"]) or any("ずらし" in q for q in r["note"]):
                        continue
                    res.setdefault(k_, []).append((np.linalg.norm(np.array(r["c"]) - X), r["s95"]))
    for k, q in res.items():
        print(u, k, len(q) if isinstance(k[0], str) and k[0] in ("断り", "取り違え") else f"{len(q)} か所 中央値 {np.median([e for e, _ in q]):.1f} 最大 {max(e for e, _ in q):.1f} mm、95% 幅に入った割合 {np.mean([e <= s for e, s in q]):.2f}")
    E = [x for k, q in res.items() if k[0] in ("gauge", "valve") for x in q]
    assert len(E) >= 6 and np.median([e for e, _ in E]) < 15 and np.mean([e <= 1.5 * s + 2 for e, s in E]) > .85
    assert sum(len(q) for k, q in res.items() if k[0] == "取り違え") <= .25 * len(E)


def test_flow(c, shot):
    """指す → 計算 → 置く → 元に戻す。弁は配管を切って入れ、計器は配管の上に立てる"""
    u, w, pid, F, vs, moved = shot
    if u != "screw":
        pytest.skip("1 機種で確かめる")
    s0 = ok(c.get(w))
    p = store.load(pid)
    L = M.job(p, dict(pts={F[0]: [0, 0]}, applied=None, type="gauge", vals={}, mode=None, dir=None))["lines"]
    cam = T.Cam(U.cv2.Rodrigues(vs[0]["cam"][0])[0], vs[0]["cam"][1], vs[0]["cam"][2], U.W, U.H)
    i = max(L, key=lambda i: max(np.subtract(*M._room(L[i], k)[:1:-1]) for k in range(len(L[i]["path"]) - 1)) if i != moved else 0)      # 直線部が最も長い配管
    k = max(range(len(L[i]["path"]) - 1), key=lambda k: np.subtract(*M._room(L[i], k)[:1:-1]))
    a, d, lo, hi = M._room(L[i], k)
    X = a + d * (lo + hi) / 2
    m = ok(c.post(w + "/mounts", json=dict(op="add", type="valve")))["mid"]
    assert c.post(f"{w}/mounts/{m}/solve").status_code == 400
    ok(c.post(w + "/mounts", json=dict(op="set", id=m, pts={F[0]: cam.px([X])[0][0].tolist()}, mode="line", vals=dict(form="ボール弁"))))
    r = ok(c.post(f"{w}/mounts/{m}/solve"))["mounts"][0]["res"]
    assert r["on"] == i and np.linalg.norm(np.array(r["c"]) - X) < 40 and r["vals"]["dn"] == s0["V"][i]["dn"]
    s = ok(c.post(f"{w}/mounts/{m}/apply"))
    n, tail = s["iid"], next(q["iid"] for q in s["parts"] if "の先" in q["name"])
    q = next(q for q in s["parts"] if q["iid"] == n)
    assert q["place"]["src"]["src"] == "photo" and q["place"]["src"]["sigma"] == pytest.approx(r["s95"] / 2)
    ff = M.REGISTRY["valve"].ff(s["V"][n])
    e, b = np.array(s["V"][i]["path"][-1]), np.array(s["V"][tail]["path"][0])
    assert np.linalg.norm(b - e) == pytest.approx(ff, abs=.1)            # 切った間に、弁の面間がちょうど入る
    assert np.allclose(s["V"][tail]["path"][-1], s0["V"][i]["path"][-1]) and s["V"][i]["e2"] == s["V"][n]["cls"] == s["V"][tail]["e1"]
    assert c.get(f"{w}/sheet/{tail}.svg").status_code == 200
    assert "反映済み" in c.post(f"{w}/mounts/{m}/apply").json()["error"]
    s = ok(c.post(w + "/undo"))
    assert s["V"] == s0["V"] and s["mounts"][0]["res"]                    # 設計だけが戻り、指した点は残る
    assert c.post(w + "/mounts", json=dict(op="add", type="line")).status_code == 400
    # 面: 盤の正面に中継箱を付ける
    pan = next(q for q in s["parts"] if q["type"] == "panel")
    js, hit = W.scene(store.load(pid)), None
    G = np.array(pan["matrix"]).reshape(4, 4).T
    for fx in np.linspace(-.3, .3, 5):
        for z in (500, 800, 1100):
            for sy in (-1, 1):
                Y = G[:3, :3] @ np.array([fx * 600, sy * 200, z]) + G[:3, 3]
                try:
                    h = T.hit(js, cam, cam.px([Y])[0][0])
                except ValueError:
                    continue
                if h["iid"] == pan["iid"] and abs(h["n"][2]) < .1:
                    hit = h
    if hit:
        m = ok(c.post(w + "/mounts", json=dict(op="add", type="jbox")))["mid"]
        ok(c.post(w + "/mounts", json=dict(op="set", id=m, pts={F[0]: cam.px([hit["p"]])[0][0].tolist()})))
        r = next(q for q in ok(c.post(f"{w}/mounts/{m}/solve"))["mounts"] if q["id"] == m)["res"]
        assert r["on"] == pan["iid"] and r["z"] == [0, 0, 1] and np.linalg.norm(np.array(r["p"]) - hit["p"]) < 40, r
        assert np.dot(np.cross(r["z"], r["x"]), hit["n"]) < -.99          # 背面（+Y）が壁に向く
        print("盤の面", np.linalg.norm(np.array(r["p"]) - hit["p"]).round(1), "mm、幅", round(r["s95"], 1))
    ok(c.delete(f"{w}/photo/{F[0]}"))


def test_locate():
    """理論どおりの位置: 1 枚は on_line・on_plane と同じ、2 枚は誤差が小さくなる。視線と平行な線は断る"""
    from test_trace import cam
    a, b = (cam([(-500, -500, 0), (500, 500, 800)], z, 25) for z in (-60, -10))
    X = np.array([120.0, -80, 400])
    u = [k.px([X])[0][0] for k in (a, b)]
    for B in (np.eye(3)[:, :1], np.eye(3)[:, :2]):
        assert np.allclose(T.locate([a], u[:1], X - B @ np.full(B.shape[1], 70), B)[0], X, atol=1e-3)
    p, s, _, _ = T.locate([a, b], u, np.zeros(3), np.eye(3))
    assert np.allclose(p, X, atol=1e-3) and 0 < s < 10
    q = u[0] + (3, -4)
    assert np.allclose(T.locate([a], [q], X - (50, 0, 0), np.eye(3)[:, 0])[0], T.on_line(a, q, X, X + (1, 0, 0))[0], atol=2)
    with pytest.raises(ValueError, match="奥行き"):
        T.locate([a], u[:1], X, a.ray(u[0]))
