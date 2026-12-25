"""写真からの経路の復元: 3 機種の配管・チューブ・ケーブルを仮想のカメラに写し、クリック誤差を加えて元の経路に戻るか。
許容値は、この条件（4000×3000 画素、35mm 換算 26 mm、ユニット全体が入る距離、対応点 8 点、誤差 σ=1.5 画素）で
乱数を変えて測った値（2 枚: 平均 6 mm・95% 値 13〜15 mm、1 枚: 平均 6〜7 mm・95% 値 16〜30 mm、1 枚＋終点: 平均 2 mm・95% 値 6〜8 mm）の約 1.5〜2 倍"""
import json, math
import cv2
import numpy as np
import pytest
from crwb.parts.unit import UNITS, get_unit, matrix, resolve
from crwb.render import depth, look_at
from crwb.rev import lens, trace as T

W, H, PX = 4000, 3000, 1.5


def cam(box, az, el, f35=26):
    lo, hi = map(np.array, box)
    c, f = (lo + hi) / 2, f35 / 43.2666 * math.hypot(W, H)
    d = np.linalg.norm(hi - lo) / 2 / math.sin(math.atan(H / 2 / f)) * .95
    a, b = math.radians(az), math.radians(el)
    R, t = look_at(c + d * np.array([math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)]), c)
    return T.Cam(cv2.Rodrigues(R)[0], t, f, W, H)


def unit(u):
    """経路 {iid: 点列} と、対応点に使える場所（架台の角・管の端）、範囲"""
    V, _ = resolve(u, {})
    P = {i: np.array(V[i]["path"], float) for i, t, *_ in get_unit(u).parts if t in T.PATH}
    b = V["base"]
    C = np.array([(x * b["L"] / 2, y * b["W"] / 2, z) for x in (-1, 1) for y in (-1, 1) for z in (0, b["tp"] + 200)] + [q[j] for q in P.values() for j in (0, -1)])
    return P, C, [C.min(0) - 300, C.max(0) + 600]


def shoot(rng, c, C, n=8, f=True):
    """対応点から求めた姿勢"""
    k = rng.choice(len(C), n, replace=False)
    r = T.pose(C[k], c.px(C[k])[0] + rng.normal(0, PX, (n, 2)), W, H, c.f * 1.005 if f else None)
    return T.Cam(r["rvec"], r["tvec"], r["f"], W, H, r["cov"])


@pytest.mark.parametrize("u", list(UNITS))
def test_paths(u):
    rng = np.random.default_rng(3)
    P, C, box = unit(u)
    e2, e1, ee, cover, ok, silent, false = [], [], [], [], {True: [], False: []}, {True: 0, False: 0}, 0
    for i, p in P.items():
        true = ["".join(T.AX[k] for k in range(3) if abs(b[k] - a[k]) > 1) for a, b in zip(p, p[1:])]
        az = rng.uniform(0, 360)
        cs = [cam(box, az, rng.uniform(12, 32)), cam(box, az + rng.uniform(30, 60), rng.uniform(12, 32))]
        es = [shoot(rng, c, C) for c in cs]
        uv = [c.px(p)[0] + rng.normal(0, PX, (len(p), 2)) for c in cs]
        r = T.solve([dict(cam=e, pts=q) for e, q in zip(es, uv)], box=box)
        d = np.linalg.norm(np.array(r["P"]) - p, axis=1)
        e2 += list(d)
        cover += list(d < np.array(r["s95"]))
        for end in (None, dict(p=p[-1], s=.05)):
            r = T.solve([dict(cam=es[0], pts=uv[0])], start=dict(p=p[0], s=.05), end=end, box=box)
            para = all(len(a) == 1 for a in true)
            ok[para].append(r["lab"] == true)
            false += para and any("少し斜め" in w for w in r["warn"])
            if r["lab"] == true:
                (ee if end else e1).extend(np.linalg.norm(np.array(r["P"]) - p, axis=1)[1:])
            elif not r["warn"]:
                silent[para] += 1
                print("  注意なしの誤り", i, "終点あり" if end else "終点なし", true, r["lab"], np.linalg.norm(np.array(r["P"]) - p, axis=1).round())
    q = lambda x: f"平均 {np.mean(x):.1f} 95%値 {np.percentile(x, 95):.1f} 最大 {max(x):.1f}"
    print(f"{u}: 2枚 {q(e2)} / 1枚 {q(e1)} / 1枚+終点 {q(ee)} mm、軸の判定 {sum(ok[True])}/{len(ok[True])}、斜めを含む経路 {sum(ok[False])}/{len(ok[False])}（注意なしの誤り {silent}、斜めの誤報 {false}）、95%幅に入った割合 {np.mean(cover):.2f}")
    assert np.mean(e2) < 12 and np.percentile(e2, 95) < 30
    assert np.mean(e1) < 15 and np.mean(ee) < 5
    assert np.mean(ok[True]) > .9 and silent[True] == 0 and silent[False] <= 1                      # 軸から数度だけ斜めの区間（ケーブルの一部）は 1 枚では軸平行と区別できず、注意を出す
    assert np.mean(cover) > .85


@pytest.mark.parametrize("u", list(UNITS))
def test_wrong_pairs(u):
    """対応点 8 点のうち 1 点が別の場所を指していても、外して解ける"""
    rng = np.random.default_rng(1)
    _, C, box = unit(u)
    for _ in range(5):
        c = cam(box, rng.uniform(0, 360), rng.uniform(12, 32))
        k = rng.choice(len(C), 8, replace=False)
        uv = c.px(C[k])[0] + rng.normal(0, PX, (8, 2))
        uv[2] += np.array([math.cos(_), math.sin(_)]) * 300
        r = T.pose(C[k], uv, W, H, c.f)
        e = T.Cam(r["rvec"], r["tvec"], r["f"], W, H)
        assert not r["inl"][2] and any("対応点 3" in w for w in r["warn"]) and sum(r["inl"]) >= 6
        assert np.sqrt((np.linalg.norm(e.px(C)[0] - c.px(C)[0], axis=1) ** 2).mean()) < 12


def test_refuse():
    """決められない入力は、理由を付けて断る"""
    P, C, box = unit("unit_recip")
    a, b = cam(box, 20, 20), cam(box, 60, 25)
    p = P["l_s1"]
    with pytest.raises(ValueError, match="始点"):
        T.solve([dict(cam=a, pts=a.px(p)[0])])
    with pytest.raises(ValueError, match="折れ点の数"):
        T.solve([dict(cam=a, pts=a.px(p)[0]), dict(cam=b, pts=b.px(p[:-1])[0])])
    with pytest.raises(ValueError, match="4 点以上"):
        T.pose(C[:3], a.px(C[:3])[0], W, H)


def test_diameter():
    """描いた円筒の両縁から外径と呼び径を求める（縁は描画画像から読む。誤差 σ=1.5 画素を加える）"""
    rng = np.random.default_rng(0)
    c = T.Cam((0, 0, 0), (0, 0, 0), 3000, 2000, 1500)
    hit = 0
    L = [(d, q[0]) for d, q in T.PIPE.items() if 25 <= d <= 300]
    for dn, od in L:
        A, B = np.array([-600.0, 60, 2600]), np.array([600.0, 160, 3000])
        d = (B - A) / np.linalg.norm(B - A)
        x = np.cross(d, (0, 1, 0))
        x /= np.linalg.norm(x)
        y, n = np.cross(d, x), 180
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        o = od / 2 * (np.cos(t)[:, None] * x + np.sin(t)[:, None] * y)
        i = np.arange(n)
        j = (i + 1) % n
        zb, _ = depth(np.vstack([A + o, B + o]), np.vstack([np.c_[i, j, i + n], np.c_[j, j + n, i + n]]), c.K, c.R, c.t, 2000, 1500)
        v = np.nonzero(np.isfinite(zb[:, 1000]))[0]
        a, b = (1000.5, v[0]), (1000.5, v[-1] + 1)
        assert abs(T.od_from_edges(c, a, b, A, B)[0] - od) < 1.5            # 1 画素は約 0.9 mm
        m, s = T.od_from_edges(c, a + rng.normal(0, PX, 2), b + rng.normal(0, PX, 2), A, B)
        q, key = T.nominal("line", m, s)
        hit += q[0]["v"] == dn
    assert key == "dn" and hit >= len(L) - 1


def test_single_point():
    """弁・計器の位置: 面との交点、管の線との交点、部品の表面、丸い端面の中心"""
    c = cam([(-500, -500, 0), (500, 500, 800)], -60, 25)
    X = np.array([120.0, -80, 400])
    p, s = T.on_plane(c, c.px([X])[0][0], X, (0, 0, 1))
    assert np.allclose(p, X, atol=1e-6) and 0 < s < 10
    p, s, _ = T.on_line(c, c.px([X])[0][0], X - (300, 0, 0), X + (200, 0, 0))
    assert np.allclose(p, X, atol=1e-6)
    js = json.dumps([["a", "generic", dict(L=400, W=300, H=400), matrix(((0, 0, 0), (0, 0, 1), (1, 0, 0))).T.ravel().tolist()]])
    r = T.hit(js, c, c.px([X])[0][0])
    assert r["iid"] == "a" and np.allclose(r["p"], X, atol=.1) and np.allclose(r["n"], (0, 0, 1), atol=1e-6)
    assert len(T.unit_edges(js, c)) >= 9                                 # 直方体で見える稜線
    M = matrix(((100, 0, 50), (0, 0, 1), (1, 0, 0)))
    v = dict(dn=80, path=[[0, 0, 0], [500, 0, 0], [500, 0, 500]])
    a = T.anchor("line", v, M, (101, 60, 50))[0]                         # 始端フランジの端面をクリック
    assert np.allclose(a["p"], (100, 0, 50), atol=.1) and np.allclose(a["n"], (-1, 0, 0), atol=1e-6) and (a["dn"], a["cls"]) == (80, "10K")


def test_elbows():
    """曲がりが入らない経路は、エルボを替えるか、わずかに延ばす。無理なら理由を返す"""
    P = [[0, 0, 0], [0, 0, 400], [235, 0, 400], [235, 0, 900]]
    r = T.elbows(P, 80)
    assert r["err"] is None and r["path"][0] == P[0] and math.dist(r["path"][1], r["path"][2]) >= 240
    assert T.elbows([[0, 0, 0], [0, 0, 400], [170, 0, 400], [170, 0, 900]], 80)["el"][0] == "シ"
    assert T.elbows([[0, 0, 0], [0, 0, 400], [60, 0, 400], [60, 0, 900]], 80)["err"]
    assert T.simplify([[0, 0, 0], [100, 1, 0], [200, 0, 0], [200, 200, 0]]) == [0, 2, 3]


# ---------------- レンズのゆがみ ----------------
def test_lens_inverse():
    """補正と逆変換が元に戻る。別の式（Brown）で付けたゆがみを、1 係数で 3 画素以内に戻せる（画面 4000×3000、隅で約 6%）"""
    rng = np.random.default_rng(0)
    q = rng.uniform((0, 0), (W, H), (500, 2))
    for k in ((.06, 0), (-.05, 0), (.08, -.02)):
        assert np.abs(lens.redo(lens.undo(q, k, W, H), k, W, H) - q).max() < 1e-3
    assert lens.none(None) and lens.undo(q, None, W, H) is q
    f = 26 / 43.2666 * math.hypot(W, H)
    u = (W / 2, H / 2) + np.linspace(0, .97, 200)[:, None] * (W / 2, H / 2)
    d = lens.distort(u, (-.10, .03), f, W, H)
    r, r0 = np.linalg.norm(d - (W / 2, H / 2), axis=1), np.linalg.norm(u - (W / 2, H / 2), axis=1)
    x = np.linalg.lstsq(np.c_[r, r ** 3], r0, rcond=None)[0]              # 焦点距離の分（1 次）と k1（3 次）
    assert np.abs(np.c_[r, r ** 3] @ x - r0).max() < 3 and np.abs(r - r0).max() > 80


def close(box, az, el, C):
    """対応点が画面いっぱいに写るまで近づいたカメラ"""
    a = cam(box, az, el)
    for _ in range(12):
        uv = a.px(C)[0] - (W / 2, H / 2)
        m = max(np.abs(uv[:, 0]).max() / (W / 2), np.abs(uv[:, 1]).max() / (H / 2)) / .94
        c = np.mean(box, axis=0)
        a = T.Cam(a.r, a.t + np.array([0, 0, (a.R @ c + a.t)[2]]) * (m - 1) * .8, a.f, W, H)
    return a


def test_lens_estimate():
    """対応点 12 点・誤差 1.5 画素、画面いっぱいの写真 12 枚: ゆがみのある写真は補正で位置のずれが半分以下になり、無い写真では結果が変わらない。
    点が少ない時は推定せず、まっすぐな縁をなぞれば推定できる"""
    _, C, box = unit("unit_screw")
    base = np.array([(x, y, z) for x in (C[:8, 0].min(), C[:8, 0].max()) for y in (C[:8, 1].min(), C[:8, 1].max()) for z in (C[:8, 2].min(), C[:8, 2].max())])
    for K in ((0, 0), (-.10, .03)):
        rng, e0, e1, st, few, bow = np.random.default_rng(4), [], [], [], [], []
        for i in range(12):
            c = close(box, rng.uniform(0, 360), rng.uniform(15, 30), C)
            shot = lambda X, s=PX: lens.distort(c.px(X)[0], K, c.f, W, H) + rng.normal(0, s, (len(X), 2))
            k = rng.choice(len(C), 12, replace=False)
            q = shot(C[k])
            a, b = T.pose(C[k], q, W, H, c.f, spx=2.4, k=(0, 0)), T.pose(C[k], q, W, H, c.f, spx=2.4)
            st.append(b["lens"]["state"])
            if st[-1] != "fit":
                assert a["rvec"] == b["rvec"] and "k" not in b            # 補正しない時は、今までと同じ計算になる
            for r, e in ((a, e0), (b, e1)):
                m = T.Cam(r["rvec"], r["tvec"], r["f"], W, H)
                e.append(np.linalg.norm(m.C - c.C))
            r = T.pose(C[k[:6]], q[:6], W, H, c.f, spx=2.4)["lens"]
            few.append(r["state"] == "few" and "対応点" in r["why"])
            L = [shot(base[j] + (base[n] - base[j]) * np.linspace(0, 1, 6)[:, None]) for j, n in ((0, 4), (2, 6), (1, 5), (0, 2), (4, 6), (3, 7))]
            bow.append(T.pose(C[k[:6]], q[:6], W, H, c.f, spx=2.4, bows=L)["lens"]["state"])
        print(f"ゆがみ {K}: カメラ位置のずれ 中央値 補正なし {np.median(e0):.1f} → あり {np.median(e1):.1f} mm、{st.count('fit')}/12 枚で補正。6 点＋縁 6 本では {bow.count('fit')}/12 枚")
        assert all(few)
        if any(K):
            assert st.count("fit") >= 9 and np.median(e1) < .5 * np.median(e0) and bow.count("fit") >= 5
        else:
            assert st.count("fit") <= 1 and bow.count("fit") <= 1 and np.median(e1) < 1.05 * np.median(e0)


def test_covariance_scale():
    """桁が大きく違う未知数（確定とみなしたゆがみ 1e14 と、姿勢の並進 1e-3）が混ざっても、誤差の幅を狭く出さない。
    逆行列で小さい成分が捨てられ、±43 mm が ±16 mm と出て「幅が大きい」の注意が消えた不具合の再発防止"""
    J = np.array([[.5, 1.0, 0], [0, .03, 0], [0, .2, 1e7]])               # 位置、並進（σ 33 mm）、ゆがみ（σ 1e-7）
    C = T._cov(J)
    assert np.isclose(C[1, 1], 1 / .03 ** 2, rtol=1e-6) and np.isclose(C[0, 0], (1 + 1 / .03 ** 2) / .5 ** 2, rtol=1e-6) and np.isclose(C[2, 2], 1e-14, rtol=1e-3)
