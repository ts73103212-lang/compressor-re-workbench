"""圧縮機本体の外形の型（増速機一体型の多段ターボ・片持ち 1 軸ターボ・竪型レシプロ）:
閉じた 1 個の立体であること、渦形ケーシングの体積、口の位置と CAD の一致、図面、「判定できない」の表示、配置検討とのつながり"""
import io
import json
import cadquery as cq
import numpy as np
import pypdfium2 as pdfium
import pytest
from crwb.core import REGISTRY, _build_raw
from crwb.draw import export, sheet
from crwb.layout import catalog
from crwb.parts import compressor as K
from crwb.standards import flange

T = ["igturbo", "ohturbo", "vrecip"]


def raw(t, v):
    return _build_raw(t, json.dumps(REGISTRY[t].clean(v)))


def closed(s):
    """有効な、つながった 1 個の立体で、三角形にしても閉じていて、体積が合う"""
    from crwb.geom import tessellate
    assert s.isValid() and len(s.Solids()) == 1 and all(q.Closed() for q in s.Shells())
    m = tessellate(s)
    q = m["v"].astype(float)[m["t"]]
    vol = np.einsum("ij,ij->", q[:, 0], np.cross(q[:, 1], q[:, 2])) / 6
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) / 2
    assert np.linalg.norm(n.sum(0)) < 1e-3 * np.linalg.norm(n, axis=1).sum()      # 閉じた面では、面積ベクトルの和が 0
    assert vol == pytest.approx(s.Volume(), rel=.01)
    return s


@pytest.mark.parametrize("ri,rv", [(60, 20), (336, 144), (336, 40), (180, 170), (900, 300)])
@pytest.mark.parametrize("n,e,u", [((1, 0, 0), (0, 0, 1), (0, 1, 0)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), ((1, 0, 0), (0, 1, 0), (0, 0, 1))])
def test_scroll(ri, rv, n, e, u):
    """渦室の外形: 正しい閉じた立体で、体積が理論値（一般化したパップスの定理）と 0.1% 以内で合う。左右どちら巻きでも同じ"""
    s = K.scroll((10, 20, 30), n, e, u, ri, rv)
    d = s.Volume() / K.scroll_volume(ri, rv) - 1
    print(f"ri {ri} rv {rv}: 差 {d * 100:+.4f}%")
    assert s.isValid() and all(q.Closed() for q in s.Shells()) and abs(d) < .001


def test_scroll_formula():
    """理論値の式の確かめ: 断面が一定の輪なら、ドーナツ形の体積 2π²Rr² の SWEEP 倍になる"""
    r0 = K.R0
    try:
        K.R0 = 1.0
        assert K.scroll_volume(100, 20) == pytest.approx(2 * np.pi ** 2 * (100 + K.OFS * 20) * 400 * K.SWEEP, rel=1e-9)
    finally:
        K.R0 = r0


@pytest.mark.parametrize("t,v", [(t, {}) for t in T] + [("igturbo", dict(n=2)), ("igturbo", dict(n=3, dir="下向き", hc=900)), ("ohturbo", dict(dir="横向き")), ("ohturbo", dict(dir="下向き", hc=900)),
                                 ("vrecip", dict(n=1)), ("vrecip", dict(n=4, cls="10K")), ("ohturbo", dict(D2=1200, dns=600, dnd=400, hc=1500, Lb=1300, Db=800, Lin=900, Ld=1600)), ("ohturbo", dict(D2=200, dns=100, dnd=80, hc=400, Lb=300, Db=180, ds=40, Lin=220, Ld=350))])
def test_shape(t, v):
    """既定値と主な選択肢・大小の寸法で、閉じた立体になり、口の位置が CAD と合う"""
    v = REGISTRY[t].clean(v)
    s = closed(raw(t, v))
    P = catalog.body(t, v).ports
    assert len(P) == dict(igturbo=2 * v.get("n", 0), ohturbo=2, vrecip=2 * v.get("n", 0))[t]
    F = [(f, np.array(f.normalAt().toTuple()), f.BoundingBox()) for f in s.Faces() if f.geomType() == "PLANE"]
    for q in P:
        p, d, fo = np.array(q.p), np.array(q.d), flange(q.dn, q.cls)[0]
        ok = [1 for f, n, b in F if n @ d > .999 and np.linalg.norm(np.array([b.xmax + b.xmin, b.ymax + b.ymin, b.zmax + b.zmin]) / 2 - p) < .5 and abs(max(b.xmax - b.xmin, b.ymax - b.ymin, b.zmax - b.zmin) - fo) < .5]
        assert ok, (q.key, q.p)
        assert not s.isInside(cq.Vector(*(p - 3 * d)), 1e-3), q.key
    b = s.BoundingBox()
    assert abs(b.zmin) < .1 and (t == "igturbo" or b.xmin == pytest.approx(REGISTRY[t].shaft(v)[0], abs=.5))      # 据付面が z=0。軸端は -X の端


@pytest.mark.parametrize("t,part", [(t, k) for t in T for k in (0, 1)])
def test_vary(t, part):
    """各数値を ±20% 変えた時、正しい形になるか、直し方が分かる理由で断る"""
    C, bad, n, ng = REGISTRY[t], [], 0, 0
    for p in C.params[part::2]:
        for k in (.8, 1.2) if p.kind == "float" else ():
            x = min(max(p.default * k, p.lo), p.hi)
            try:
                v = C.clean({p.key: x})
            except ValueError as e:
                assert "以上" in str(e) or "以下" in str(e) or "してください" in str(e) or "すぎます" in str(e)
                ng += 1
                continue
            try:
                s = raw(t, v)
                assert s.isValid() and len(s.Solids()) == 1
                n += 1
            except Exception as e:
                bad.append((p.key, x, repr(e)))
    print(t, "成立", n, "断り", ng)
    assert not bad, bad
    assert n > 1.5 * ng


@pytest.mark.parametrize("t", T)
def test_sheet(t):
    """図面: 紙に収まり、英語だけ。質量は画面と同じ"""
    from crwb.draw.en import JP
    from crwb.geom import mass_of
    C = REGISTRY[t]
    v = C.clean(dict(n=4) if t == "vrecip" else {})
    sh = sheet.part_sheet(t, v, {}, dict(name=C.name, no="T-1"))
    tx = [q["s"] for q in sh.it if q["t"] == "text"]
    assert sh.fit and not [s for s in tx if JP.search(s)]
    nums = [float(s.replace(",", "")) for s in tx if s.replace(",", "").replace(".", "").isdigit()]
    assert any(x == pytest.approx(mass_of(t, v), rel=.01) for x in nums)
    pdf = pdfium.PdfDocument(io.BytesIO(export.pdf(sh)))
    assert len(pdf) == 1 and "T-1" in pdf[0].get_textpage().get_text_range()


@pytest.mark.parametrize("t", T)
def test_beyond_is_unknown(t):
    """圧縮機の吐出を追加の圧縮機の吸込につないでも、その先（追加の圧縮機の吐出）の状態は決めない"""
    from crwb.layout import network, state
    b, c = catalog.body(t, REGISTRY[t].defaults()), catalog.body("screw_casing", REGISTRY["screw_casing"].defaults())
    net = network.Net(bodies=dict(x=b, casing=c), types=dict(x=t, casing="screw_casing"), names={})
    for i, q in (("x", b), ("casing", c)):
        for o in q.ports:
            net.nodes[(i, o.key)] = network.Node(i, net.types[i], o, np.zeros(3), np.array(o.d))
    k = b.ports[0].key
    net.nodes[("x", k)].mate, net.nodes[("casing", "dis")].mate = ("casing", "dis"), ("x", k)
    st = state.assign(net, "screw", dict(pd=.8, ps=.1013, ts=20), dict(m=1.0, T2=90))
    assert st[("x", k)].p == .8 and {q[1] for q in st if q[0] == "x"} == {k}


@pytest.mark.parametrize("t", T)
def test_out_of_scope(t):
    from crwb.fem.run import analyze
    assert "計算していません" in REGISTRY[t].spec()["nocalc"]
    with pytest.raises(ValueError, match="対象外"):
        analyze(t, {}, dict(pd=1.0), REGISTRY[t].material)


# ---- 標準の機種の本体の、外形の作り込み ----
EXTRA = [("unit_screw", "casing"), ("unit_screw", "cover_d"), ("unit_screw", "cover_s"), ("unit_recip", "frame"), ("unit_recip", "cyl1"), ("unit_recip", "cyl2")]


def of(u, i):
    from crwb.parts.unit import UNITS, resolve
    return next(q[1] for q in UNITS[u].parts if q[0] == i), resolve(u + "|core", {})[0][i]


@pytest.mark.parametrize("u,i", EXTRA)
def test_exterior(u, i):
    """作り込みを足しても閉じた 1 個の立体で、元の形をすべて含み、穴（ロータ・シリンダ・軸受・ノズル）をふさがない"""
    t, v = of(u, i)
    assert v["ext"] == "あり" and REGISTRY[t].defaults()["ext"] == "なし"
    a, b = closed(raw(t, v)), raw(t, {**v, "ext": "なし"})
    r = a.Volume() / b.Volume() - 1
    print(t, f"体積 {r * 100:+.1f}%")
    assert 0 < r < .2 and b.cut(a).Volume() < 1e-4 * b.Volume()
    add = a.cut(b)
    if t == "screw_casing":
        bore = [K.cyl(v["b1"] / 2, v["L"]), K.cyl(v["b2"] / 2, v["L"], x=v["A"])]
    elif t == "cylinder":
        bore = [K.cyl(v["B"] / 2, v["H"])]
    elif t == "crankcase":
        bore = [K.cyl_dir(v["db"] / 2, v["L"] + 60, (0, -30, 0), (0, 1, 0))]
    else:
        bore = [K.cyl(v["b1"] / 2, v["H"]), K.cyl(v["b2"] / 2, v["H"] - v["te"], x=v["A"])]
    B = catalog.body(t, v)
    for q in B.ports if B else ():                                       # ノズルの穴の中
        p, d = np.array(q.p), np.array(q.d)
        from crwb.standards import PIPE
        bore.append(K.cyl_dir(PIPE[q.dn][0] / 2 - PIPE[q.dn][1] - .1, .5 * np.linalg.norm(p), tuple(p), tuple(-d)))
    for w in bore:
        assert add.intersect(w.val()).Volume() < 1


@pytest.mark.parametrize("t,keys", [("screw_casing", ("b1", "L", "t", "fw", "ft", "hs", "hd", "dns")), ("screw_cover", ("H", "ft", "te")), ("crankcase", ("W", "H", "hc", "db", "dc", "pitch", "n")), ("cylinder", ("B", "H", "ft", "hn", "tj"))])
def test_exterior_vary(t, keys):
    """寸法を変えても、作り込みを足した形が成り立つ"""
    C = REGISTRY[t]
    P, n = {p.key: p for p in C.params}, 0
    for k in keys:
        L = [.8, 1.2]
        for x in ([80, 200] if P[k].kind == "choice" else [1, 3, 4] if k == "n" else [P[k].default * q for q in L]):
            try:
                v = C.clean({k: x, "ext": "あり"})
            except ValueError:
                continue
            s = raw(t, v)
            assert s.isValid() and len(s.Solids()) == 1, (k, x)
            n += 1
    assert n >= len(keys)


def test_exterior_fem():
    """応力解析は作り込みを外した形で行い、結果は変わらない。注記にそう書く"""
    from crwb.fem.run import analyze
    t, v = of("unit_recip", "cyl2")
    a, b = (analyze(t, {**v, "ext": e}, dict(pd=3.6), "FCD450", quality="coarse")["summary"] for e in ("あり", "なし"))
    assert a["vmax"] == pytest.approx(b["vmax"], rel=1e-6) and a["mass"] == b["mass"]
    assert "計算に含めていない" in a["note"] and "計算に含めていない" not in b["note"]


def test_layout():
    """架台の横に置いても、元の機種の判定は変わらず、追加した圧縮機は「判定できない」に入る。駆動機（箱形電動機）と軸心がそろう"""
    from crwb.layout import checks
    from crwb.parts.unit import get_unit, resolve
    x, V1 = [], {}
    for k, t in enumerate(T):
        C = REGISTRY[t]
        v = C.defaults()
        xs, h = C.shaft(v)
        x += [dict(iid=f"c{k}", type=t, name=t, place=dict(p=[6000.0, 3000.0 * k, 0], z=[0, 0, 1], x=[1, 0, 0], on="", rot=0)), dict(iid=f"m{k}", type="boxmotor", name=f"m{k}", place=dict(p=[6000.0 + xs - 230, 3000.0 * k, h], z=[0, 0, 1], x=[1, 0, 0], on="", rot=0))]
        V1[f"m{k}"] = dict(hc=min(h, 500), hf=2 * min(h, 500))
    ref = "unit_screw|" + json.dumps(dict(x=x, off=[]))
    U = get_unit(ref)
    V, _ = resolve(ref, V1)
    op = {a: b for a, b in U.spec.items() if a != "kind"}
    r = checks.evaluate(ref, V, op, clash=True)
    r0 = checks.evaluate("unit_screw", resolve("unit_screw", {})[0], op, clash=False)
    na = [q for q in r["items"] if q["state"] == "na"]
    assert {q["iid"] for q in na if q["group"] == "応力"} >= {"c0", "c1", "c2"}
    assert not [q for q in r["items"] if q["iid"] in ("c0", "c1", "c2") and q["state"] in ("ok", "ng")]
    ng = lambda z: {(q["group"], q["name"]) for q in z["items"] if q["state"] == "ng"}
    assert ng(r) - ng(r0) == set(), ng(r) - ng(r0)
    g, g0 = (next(q for q in z["items"] if q["name"] == "全体の重心") for z in (r, r0))
    assert "含めていません" in g["why"] and "含めていません" not in g0["why"] and g["val"] == pytest.approx(g0["val"], abs=.1)      # 床に置いた機器は、架台の重心を変えない
