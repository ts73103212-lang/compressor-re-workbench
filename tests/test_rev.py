"""リバースエンジニアリング: 正解の分かっている合成データで寸法を復元できるか"""
import cv2
import numpy as np
import pytest
from crwb.core import REGISTRY
from crwb.draw import export, sheet
from crwb.geom import fine_mesh, sample_surface
from crwb.rev import cloud, drawing, infer


def test_fuse_standard():
    r = infer.fuse("cylinder", "nb", [dict(src="photo", value=16), dict(src="drawing", value=16)])
    assert r["value"] == 16 and r["status"] == "ok"
    r = infer.fuse("cylinder", "B", [dict(src="photo", value=228.1, sigma=.3), dict(src="drawing", value=220.0, sigma=.1)])
    assert r["status"] == "check" and abs(r["value"] - 228.1) < 1          # 現物を優先し、要確認にする


def test_compare():
    q = infer.compare("cylinder", {}, dict(B=dict(value=220.0)), dict(B=dict(value=228.0, sigma=.2)))
    assert q[0]["state"] == "ng" and q[0]["diff"] == pytest.approx(8)


@pytest.mark.parametrize("ext", ["dxf", "pdf"])
def test_drawing(ext, tmp_path):
    t = "cylinder"
    v = REGISTRY[t].clean(REGISTRY[t].defaults())
    sh = sheet.part_sheet(t, v, {}, dict(name="試験"), marks=False)
    if ext == "dxf":
        f = tmp_path / "a.dxf"
        export.dxf(sh, str(f))
        d = drawing.load_dxf(f.read_bytes())
    else:
        d = drawing.load_pdf(export.pdf(sh))
    near = REGISTRY[t].clean({**v, "B": v["B"] * 1.03})
    m = drawing.match(t, d["dims"], near)[0]
    ok = [k for k, x in m.items() if x["conf"] > .3 and abs(float(x["value"]) - float(v[k])) < .06]
    ng = [(k, x["value"], v[k]) for k, x in m.items() if x["conf"] > .3 and k not in ok]
    print(ext, "一致", ok, "誤り", ng)
    assert "B" in ok and len(ok) >= 6 and not ng


def test_cloud():
    t = "piston"
    b = REGISTRY[t].clean(REGISTRY[t].defaults())
    v = REGISTRY[t].clean({**b, "D": b["D"] * 1.01, "H": b["H"] * 1.03} if "H" in b else {**b, "D": b["D"] * 1.01})
    P, _, _ = sample_surface(fine_mesh(t, v), 20000, 3)
    R = cv2.Rodrigues(np.array([.3, -.5, .9]))[0]
    Q = (P + np.random.default_rng(1).normal(0, .1, P.shape)) @ R.T + [500, -100, 300]
    r = cloud.fit(Q, t, b, ["D"])
    d = r["values"]["D"] if "values" in r else r["dims"]["D"]["value"]
    print("外径 真値", v["D"], "復元", d)
    assert abs(d - v["D"]) < .15


def test_photo():
    """写真 2 枚から連接棒の寸法を逆算する（合成写真、焦点距離は既知）"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import os
    keep = os.environ["CRWB_DATA"]
    from make_samples import photo
    os.environ["CRWB_DATA"] = keep
    from crwb.rev import photo as F
    from crwb.rev.fit import Photo, refine
    t = "conrod"
    b = REGISTRY[t].clean(REGISTRY[t].defaults())
    v = REGISTRY[t].clean({**b, "L": b["L"] * 1.02})
    ph = []
    for i, e in enumerate([(1.0, -1.1, .8), (-.9, -1.0, 1.0)]):
        j, R, tt, f = photo(t, v, e, i)
        img = F.load(j)[0]
        ph.append(Photo(img, f, np.asarray(R).ravel() + .003, np.asarray(tt).ravel() * 1.002, f_sigma=.02))
    ref = "D1" if "D1" in v else None
    r = refine(t, b, ph, ["L"], prior={ref: (v[ref], .05)} if ref else None)
    x = r["dims"]["L"]["value"] if "dims" in r else r["values"]["L"]
    print("中心間距離 真値", v["L"], "復元", x)
    assert abs(x / v["L"] - 1) < .01


def test_photo_with_lens():
    """スマホの広角のゆがみを付けた写真でも、ゆがみを補正してシリンダの内径と高さを逆算する。ゆがみの無い写真では、補正の計算を入れても結果が変わらない。
    測った誤差（内径 / 高さ）: 補正なし +0.8 / +1.1 mm、補正あり 0.0 / -0.1 mm（隅で約 4% のゆがみ）"""
    import os
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    keep = os.environ["CRWB_DATA"]
    from make_samples import photo
    os.environ["CRWB_DATA"] = keep
    from crwb.rev import photo as F
    from crwb.rev.fit import Photo, refine
    t, K = "cylinder", (-.06, .01)
    b = REGISTRY[t].clean({**REGISTRY[t].defaults(), "ext": "あり"})
    v = REGISTRY[t].clean({**b, "B": b["B"] + 8, "H": b["H"] + 6})
    A = []
    for i, e in enumerate([(1.0, -1.1, .8), (-.9, -1.0, 1.0)]):
        j, R, tt, f = photo(t, v, np.array(e) * .72, i, f35=26)
        A.append((F.load(j)[0], f, np.asarray(R).ravel() + .003, np.asarray(tt).ravel() * 1.002))
    out = {}
    for name, use, ln in (("元のまま", A, False), ("元＋推定", A, True), ("ゆがみ＋推定", [(_warp(im, f, K), f, r, x) for im, f, r, x in A], True)):
        out[name] = r = refine(t, b, [Photo(*p, f_sigma=.02) for p in use], ["B", "H"], prior=dict(fo=(v["fo"], .05)), lens_=ln)
        print(name, {k: round(d["value"] - v[k], 2) for k, d in r["dims"].items()}, [(q["lens"]["state"], round(q["lens"].get("k1", 0), 3)) for q in r["photos"]])
    assert all(q["lens"]["state"] == "none" for q in out["元＋推定"]["photos"])
    assert out["元＋推定"]["dims"]["B"]["value"] == pytest.approx(out["元のまま"]["dims"]["B"]["value"], abs=1e-6)
    r = out["ゆがみ＋推定"]
    assert all(q["lens"]["state"] == "fit" and .03 < q["k"][0] < .06 for q in r["photos"])
    assert all(abs(d["value"] - v[k]) < .5 for k, d in r["dims"].items())


def _warp(im, f, K):
    """ゆがみの無い写真に、一般的な式のゆがみを付ける"""
    from crwb.render import intrinsics
    h, w = im.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype("f8")
    A = intrinsics(f, w, h)
    m = cv2.undistortPoints(np.stack([x + .5, y + .5], -1).reshape(-1, 1, 2), A, np.array([*K, 0, 0.0]), P=A).reshape(h, w, 2).astype("f4") - .5
    return cv2.remap(im, m, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def test_photo_with_exterior_detail():
    """外形の作り込み（弁ふた・ボルト）が写っていても、シリンダ内径を正しく逆算する。設計の「あり」は変えない"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import os
    keep = os.environ["CRWB_DATA"]
    from make_samples import photo
    os.environ["CRWB_DATA"] = keep
    from crwb.rev import photo as F
    from crwb.rev.fit import Photo, refine
    t = "cylinder"
    b = REGISTRY[t].clean({**REGISTRY[t].defaults(), "ext": "あり"})
    v = REGISTRY[t].clean({**b, "B": b["B"] + 8})
    ph = []
    for i, e in enumerate([(1.0, -1.1, .8), (-.9, -1.0, 1.0)]):
        j, R, tt, f = photo(t, v, e, i)
        ph.append(Photo(F.load(j)[0], f, np.asarray(R).ravel() + .003, np.asarray(tt).ravel() * 1.002, f_sigma=.02))
    r = refine(t, b, ph, ["B"])
    d = r["dims"]["B"]
    assert abs(d["value"] - v["B"]) < 2 * d["sigma"] and abs(d["value"] - v["B"]) < .5, d
    assert r["values"]["ext"] == "あり"
