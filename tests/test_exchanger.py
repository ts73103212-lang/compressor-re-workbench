"""追加の機器の型（横置き容器・U 字管式・プレートフィン・箱形電動機・油ポンプ）:
形状、口の位置と CAD の一致、質量、図面、強度の対象外の表示、配置検討とのつながり"""
import io
import json
import math
import ezdxf
import numpy as np
import pypdfium2 as pdfium
import pytest
from crwb.core import REGISTRY, _build_raw
from crwb.draw import export, sheet
from crwb.layout import catalog, network, state
from crwb.standards import flange
from crwb.parts.machine import COOL

T = ["hvessel", "utube", "pfhx", "boxmotor", "oilpump"]
FULL = {"hvessel": dict(dn4=40, lg="あり", dn6=300), "boxmotor": dict(cool=COOL[1])}


def raw(t, v):
    return _build_raw(t, json.dumps(REGISTRY[t].clean(v)))


@pytest.mark.parametrize("t", T)
def test_vary(t):
    """各数値を ±20% 変えても、つながった 1 個の形になる（範囲外は範囲の端に丸める）"""
    C, bad = REGISTRY[t], []
    for p in C.params:
        for k in (.8, 1.2) if p.kind in ("float", "int") else ():
            x = min(max(p.default * k, p.lo), p.hi)
            x = round(x) if p.kind == "int" else x
            if x == p.default:
                continue
            try:
                s = raw(t, {p.key: x})
                assert s.isValid() and len(s.Solids()) == 1
            except Exception as e:
                bad.append((p.key, x, repr(e)))
    assert not bad, bad


@pytest.mark.parametrize("t", T)
def test_choice(t):
    """選択肢の両端と文字の選択肢。成り立たない組合せは理由を示して断る"""
    C, n = REGISTRY[t], 0
    for p in C.params:
        L = p.choices if p.kind == "choice" else ()
        for c in L if L and isinstance(L[-1], str) else L[:1] + L[len(L) // 2:len(L) // 2 + 1] + L[-1:]:
            try:
                v = C.clean({p.key: c})
            except ValueError as e:
                assert len(str(e)) > 10
                continue
            s = raw(t, v)
            assert s.isValid() and len(s.Solids()) == 1, (p.key, c)
            n += 1
    assert n >= 3


@pytest.mark.parametrize("t", T)
def test_ports(t):
    """口の定義が CAD と合う: 口の位置に、外向きの法線とフランジ外径を持つ平面があり、中心は開いている"""
    v = REGISTRY[t].clean(FULL.get(t, {}))
    s = raw(t, v)
    P = catalog.body(t, v).ports
    assert len(P) == dict(hvessel=7, utube=4, pfhx=4, boxmotor=2, oilpump=2)[t]
    for q in P:
        p, d = np.array(q.p), np.array(q.d)
        fo = flange(q.dn, q.cls)[0]
        ok = []
        for f in s.Faces():
            if f.geomType() != "PLANE":
                continue
            n = np.array(f.normalAt().toTuple())
            b = f.BoundingBox()
            e = np.array([b.xmax - b.xmin, b.ymax - b.ymin, b.zmax - b.zmin])
            c = np.array([b.xmax + b.xmin, b.ymax + b.ymin, b.zmax + b.zmin]) / 2
            if n @ d > .999 and np.linalg.norm(c - p) < .5 and abs(e.max() - fo) < .5:
                ok.append(f)
        assert ok, (q.key, q.p)
        import cadquery as cq
        assert s.isInside(cq.Vector(*(p - 3 * d)), 1e-3) == (q.use == "blind"), q.key


@pytest.mark.parametrize("v", [{}, FULL["hvessel"], dict(Di=1200, TL=3000, t=12, th=12, hs=1000, ls=1800, x2=2500, x3=1500)])
def test_vessel_mass(v):
    """横置き容器の概算質量（寸法の式）と CAD の質量の差は 10% 以内"""
    from crwb.geom import mass_of
    v = REGISTRY["hvessel"].clean(v)
    assert catalog.body("hvessel", v).mass == pytest.approx(mass_of("hvessel", v), rel=.10)


def test_volume():
    """内容積: 横置き容器は CAD の空洞の体積と、式の値が 1% 以内で合う"""
    import cadquery as cq
    from crwb.parts.exchanger import X, _dish
    from crwb.core import cyl_dir
    v = REGISTRY["hvessel"].defaults()
    r, a, z = v["Di"] / 2, v["TL"] / 2, v["hs"]
    w = cyl_dir(r, 2 * a, (-a, 0, z), X).union(_dish(r, -a, -1, z)).union(_dish(r, a, 1, z))
    assert catalog.body("hvessel", v).vol == pytest.approx(w.val().Volume() * 1e-9, rel=.01)
    assert isinstance(w, cq.Workplane)


def test_mass_by_hand():
    """描いていない分の質量補正: U 字管は全数、プレートフィンのコアは板とフィンの量になる"""
    from crwb.geom import mass_of
    C, v = REGISTRY["utube"], REGISTRY["utube"].defaults()
    L = [2 * (v["L"] + v["tt"]) + math.pi * r for r in C.rows(v)]
    tubes = v["nt"] * math.pi * (v["do"] - v["tw"]) * v["tw"] * np.mean(L) * 7850e-9
    more = mass_of("utube", C.clean(dict(nt=17)))
    assert mass_of("utube", v) - more == pytest.approx(tubes / 2, rel=.01)
    C, v = REGISTRY["pfhx"], REGISTRY["pfhx"].defaults()
    core = C.metal(v) * 2730e-9
    assert .15 < C.metal(v) / (v["L"] * v["W"] * C.height(v)) < .45
    assert core < mass_of("pfhx", v) < 2 * core


@pytest.mark.parametrize("t", T)
def test_sheet(t, tmp_path):
    """図面: 紙に収まり、英語だけで、DXF と PDF が読める。文字は紙の外へ出ない"""
    from crwb.draw.en import JP
    C = REGISTRY[t]
    sh = sheet.part_sheet(t, C.clean(FULL.get(t, {})), {}, dict(name=C.name, no="T-1"))
    assert sh.fit
    assert not [i["s"] for i in sh.it if i["t"] == "text" and JP.search(i["s"])]
    f = tmp_path / "a.dxf"
    export.dxf(sh, str(f))
    assert not ezdxf.readfile(f).audit().errors
    pdf = pdfium.PdfDocument(io.BytesIO(export.pdf(sh)))
    assert len(pdf) == 1 and "T-1" in pdf[0].get_textpage().get_text_range()


@pytest.mark.parametrize("t", ["utube", "boxmotor", "motor", "generic"])
def test_sheet_mass(t):
    """図面の質量欄は、画面・部品表の質量と同じ（簡略形状の補正を含む）"""
    from crwb.geom import mass_of
    v = REGISTRY[t].defaults()
    i = dict(name="x", no="1")
    sh = sheet.part_sheet(t, v, {}, i)
    m = mass_of(t, v)
    tx = [float(q["s"].replace(",", "")) for q in sh.it if q["t"] == "text" and q["s"].replace(",", "").replace(".", "").isdigit()]
    assert any(x == pytest.approx(m, rel=.01) for x in tx), m


def test_out_of_scope():
    """強度を計算しない型は、理由を付けて断る。横置き容器だけが標準荷重を持つ"""
    from crwb.fem.run import analyze, cases
    for t in T:
        s = REGISTRY[t].spec()
        assert bool(s["nocalc"]) == (t != "hvessel")
        if s["nocalc"]:
            with pytest.raises(ValueError, match="対象外"):
                analyze(t, {}, dict(pd=1.0), REGISTRY[t].material)
    assert len(cases("hvessel", {}, dict(pd=1.0))) == 2
    assert REGISTRY["motor"].spec()["nocalc"] and not REGISTRY["vessel"].spec()["nocalc"]


# ---- 配置検討とのつながり ----
def scene(items):
    """スクリュのユニットに部品を足した構成。items: [(iid, 型, 寸法, 位置)]"""
    from crwb.parts.unit import get_unit, resolve
    x = [dict(iid=i, type=t, name=i, place=dict(p=list(p), z=[0, 0, 1], x=[1, 0, 0], on="", rot=0)) for i, t, v, p in items]
    ref = "unit_screw|" + json.dumps(dict(x=x, off=[]))
    U = get_unit(ref)
    V, _ = resolve(ref, {i: v for i, t, v, p in items})
    return ref, U, V


def test_alone_is_unknown():
    """つながっていない追加機器: 圧力・温度が決まらない物として出し、強度は判定できない。元の判定は悪くならない"""
    from crwb.layout import checks
    items = [("a1", "hvessel", {}, (4000, 3000, 0)), ("a2", "utube", {}, (4000, 5000, 0)), ("a3", "pfhx", {}, (4000, 7000, 0)), ("a4", "boxmotor", {}, (4000, 9500, 500)), ("a5", "oilpump", {}, (4000, 12000, 0))]
    ref, U, V = scene(items)
    r = checks.evaluate(ref, V, {k: x for k, x in U.spec.items() if k != "kind"}, clash=False)
    na = [q for q in r["items"] if q["state"] == "na"]
    assert {q["iid"] for q in na if q["group"] == "応力"} >= {"a2", "a3", "a4", "a5"}
    cold = next(q for q in na if q["name"] == "圧縮機とつながっていない部品")
    assert {cold["iid"], *cold["also"]} >= {"a1", "a2", "a3", "a5"} and "a4" not in {cold["iid"], *cold["also"]}
    assert not [q for q in r["items"] if q["iid"] in ("a1", "a2", "a3", "a4", "a5") and q["state"] == "ok"]


@pytest.mark.parametrize("t", ["utube", "pfhx"])
def test_cooler_state(t):
    """追加した熱交換器をガスの管につなぐと、ガスの圧力・温度が通り、水量は 0（計算していない）になる"""
    net, B = chain(t, "S1")
    st = state.assign(net, "screw", dict(pd=.8, ps=.1013, ts=20, t_cool=40, dp_cool=.02), dict(m=1.0, T2=90, m_oil=5, cooler=dict(water=10)))
    assert st[("x", "S1")].T == 90 and st[("x", "S2")].T == 40 and st[("x", "S2")].p == pytest.approx(.8 * .98)
    assert st[("x", "T1")].fluid == "水" and st[("x", "T1")].m == 0


def chain(t, k):
    """圧縮機の吐出口に、部品 t の口 k をじかにつないだ最小のつながり"""
    b, c = catalog.body(t, REGISTRY[t].defaults()), catalog.body("screw_casing", REGISTRY["screw_casing"].defaults())
    net = network.Net(bodies=dict(x=b, casing=c), types=dict(x=t, casing="screw_casing"), names={})
    for i, q in (("x", b), ("casing", c)):
        for o in q.ports:
            net.nodes[(i, o.key)] = network.Node(i, net.types[i], o, np.zeros(3), np.array(o.d))
    net.nodes[("x", k)].mate, net.nodes[("casing", "dis")].mate = ("casing", "dis"), ("x", k)
    return net, b


def test_pump_state():
    """油ポンプ: 吸込から吐出へ、設定した昇圧の分だけ圧力が上がる"""
    net, _ = chain("oilpump", "suc")
    st = state.assign(net, "screw", dict(pd=.8, ps=.1013, ts=20), dict(m=1.0, T2=90), dict(x=dict(dp=.4)))
    assert st[("x", "dis")].p - st[("x", "suc")].p == pytest.approx(.4)


def test_vessel_fem():
    """横置き容器の応力解析: 胴の中央の相当応力が、内圧を受ける薄肉円筒の理論値と 5% 以内で合う（実測した差は検証報告に記す）"""
    from crwb.fem.run import analyze
    p, v = 1.0, REGISTRY["hvessel"].defaults()
    r = analyze("hvessel", v, dict(pd=p + .1013), "SGV480", quality="coarse")
    X, m = np.asarray(r["X"]), np.asarray(r["vm"])
    y, z = X[:, 1], X[:, 2] - v["hs"]
    rm = v["Di"] / 2 + v["t"] / 2
    s = (np.abs(X[:, 0]) < 200) & (np.abs(np.hypot(y, z) - rm) < v["t"] * .7) & (np.abs(y) > .75 * rm)      # ノズル・サドルから離れた側面
    h = p * rm / v["t"]
    th = h * math.sqrt(1 - .5 + .25)                                      # 周 σ、軸 σ/2 の相当応力
    e = float(np.median(m[s])) / th - 1
    print(f"理論 {th:.2f} MPa、解析 {np.median(m[s]):.2f} MPa、差 {e * 100:+.1f}%（{s.sum()} 節点）")
    assert s.sum() > 50 and abs(e) < .05


@pytest.mark.parametrize("t,v,k,z,x", [("pfhx", dict(dn1=80), "S1", (0, 0, 1), (-1, 0, 0)), ("hvessel", {}, "N1", (1, 0, 0), (0, 1, 0))])
def test_inline(t, v, k, z, x):
    """スクリュの送出弁の先に追加の機器をつなぐ: 口が合い、圧力・温度が通り、検証と模擬運転が最後まで動く"""
    from crwb.layout import checks, optest
    from crwb.parts.unit import get_unit, resolve, world
    _, V0, pl0, n0 = network.load("unit_screw")
    out = n0.nodes[("v_out", "2")]
    q = next(p for p in catalog.body(t, REGISTRY[t].clean(v)).ports if p.key == k)
    e = dict(iid="n1", type=t, name="追加", place=dict(p=list(map(float, out.p - world(((0, 0, 0), z, x), q.p))), z=list(z), x=list(x), on="", rot=0))
    ref = "unit_screw|" + json.dumps(dict(x=[e], off=[]))
    U = get_unit(ref)
    V, _ = resolve(ref, {"n1": v})
    op = {a: b for a, b in U.spec.items() if a != "kind"}
    net = network.build(U, V, U.place(V))
    assert net.nodes[("n1", k)].mate == ("v_out", "2")
    r = checks.evaluate(ref, V, op, clash=False)
    I = [i for i in r["items"] if i["iid"] == "n1"]
    if t == "pfhx":
        assert [i for i in I if i["group"] == "ノズル荷重" and i["state"] == "na" and "アルミニウム" in i["why"]]
        assert [i for i in I if i["group"] == "圧力損失" and "冷却能力" in i["name"] and i["val"]]      # 能力は計算値が出る
        assert not [i for i in I if i["group"] == "ノズル荷重" and i["state"] == "ok"]
    else:
        assert [i for i in I if i["group"] == "ノズル荷重" and i["state"] != "na"]
    P0, P = (optest.Plant(get_unit(a), b, op) for a, b in (("unit_screw", V0), (ref, V)))
    assert P.vol[-1]["V"] - P0.vol[-1]["V"] == pytest.approx(catalog.body(t, V["n1"]).vol, rel=.05)      # 送出側の容積が、足した分だけ増える
    assert optest._one(P, "rated")
