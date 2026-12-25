"""静機器の追加の型: 横置き容器、U 字管式熱交換器、プレートフィン熱交換器。
座標は X が長手、Z が上。原点は支持の底面の中央なので、床や架台の上面にそのまま置ける。
既定の寸法は規格（JIS B 2220、板厚の標準）と一般的な比率から決めた仮定値で、特定の製品の寸法ではない"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, PIPE, flange
from ..draw.view import View, dia, lin, note

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
CL = ("10K", "20K")


def _dish(r, x, s, z):
    """2:1 半だ円の鏡（中実）。x から s（±1）の向きへ高さ r/2"""
    V = cq.Vector
    p = [V(x, 0, z + r), V(x + s * r / 2, 0, z), V(x, 0, z)]
    el = cq.Edge.makeEllipse(r, r / 2, p[2], V(0, s, 0), V(0, 0, 1), 0, 90)
    w = cq.Wire.assembleEdges([el, cq.Edge.makeLine(p[1], p[2]), cq.Edge.makeLine(p[2], p[0])])
    return cq.Workplane().add(cq.Solid.revolve(cq.Face.makeFromWires(w), 360, V(0, 0, z), V(1, 0, z)))


def _wedge(r, x, w, z, half=60):
    """軸心から真下を中心に ±half° の扇形（当て板の切り出し用）"""
    q = 2.2 * r
    P = [(0, z)] + [(q * math.sin(math.radians(a)), z - q * math.cos(math.radians(a))) for a in (-half, -half / 2, half / 2, half)]
    return cq.Workplane(cq.Plane(origin=(x - w / 2, 0, 0), xDir=Y, normal=X)).polyline(P).close().extrude(w)


def _saddle(ro, x, z, w, slot):
    """サドル: 底板・立板・リブ・当て板。接触角 120°。slot=True は熱伸びを逃がす長穴"""
    tp, W = 9.0, 1.74 * (ro + 9)
    top = z - (ro + tp) / 2
    s = box(12, W, top - 1, x=x).union(box(w, W + 40, 16, x=x))
    for y in (-.5, 0, .5):
        s = s.union(box(w * .85, 10, (z - ro * .8) if y == 0 else top - 1, x=x, y=y * (W - 10)))
    s = s.cut(cyl_dir(ro + tp - .5, w * 2, (x - w, 0, z), X))
    s = s.union(cyl_dir(ro + tp, w + 60, (x - w / 2 - 30, 0, z), X).cut(cyl_dir(ro - 1, w + 62, (x - w / 2 - 31, 0, z), X)).intersect(_wedge(ro + tp, x, w + 61, z)))
    for y in (-1, 1):
        p = (x, y * W * .3)
        h = cyl(11, 20, -2, x=p[0], y=p[1])
        if slot:
            h = h.union(cyl(11, 20, -2, x=p[0] - 12, y=p[1])).union(cyl(11, 20, -2, x=p[0] + 12, y=p[1])).union(box(24, 22, 20, x=p[0], y=p[1], z=-2))
        s = s.cut(h)
    return s


def _join(w, L):
    for q in L:
        w = w.union(q)
    return w


@register
class HVessel(Part):
    type, name, category, material, color = "hvessel", "横置き容器", "静機器", "SGV480", "#93a5a0"
    params = (P("Di", "胴内径", 600.0, 150, 3000), P("TL", "胴長さ(TL-TL)", 1800.0, 400, 12000, tip="鏡板との溶接線の間の長さ"), P("t", "胴板厚", 9.0, 3.2, 80, snap="plate"), P("th", "鏡板厚", 9.0, 3.2, 80, snap="plate"),
              P("hs", "軸心高さ(底面から)", 620.0, 120, 3500, group="支持"), P("ls", "サドル間隔", 1000.0, 200, 9000, group="支持"), P("wb", "サドル幅", 150.0, 60, 500, group="支持"),
              P("dn1", "N1 入口 呼び径", 80, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("x1", "N1 位置(左 TL から)", 300.0, 0, 12000, group="ノズル"),
              P("dn2", "N2 出口 呼び径", 80, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("x2", "N2 位置(左 TL から)", 1200.0, 0, 12000, group="ノズル"),
              P("dn3", "N3 底部 呼び径", 40, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("x3", "N3 位置(左 TL から)", 900.0, 0, 12000, group="ノズル"),
              P("proj", "ノズル突出し", 120.0, 60, 800, group="ノズル"), P("cls", "フランジ圧力クラス", "20K", kind="choice", choices=CL, group="ノズル"),
              P("dn4", "N4 安全弁座 呼び径", 0, kind="choice", choices=(0, 25, 40, 50, 65, 80), unit="A", group="付属", tip="0 でなし。胴の上に取り付く"), P("x4", "N4 位置(左 TL から)", 750.0, 0, 12000, group="付属"),
              P("lg", "液面計座", "なし", kind="choice", choices=("なし", "あり"), group="付属"), P("c5", "液面計座 中心間", 350.0, 100, 2500, group="付属"), P("x5", "液面計座 位置(左 TL から)", 750.0, 0, 12000, group="付属"),
              P("dn6", "点検口 呼び径", 0, kind="choice", choices=(0, 100, 150, 200, 300, 400, 450, 500), unit="A", group="付属", tip="0 でなし。左の鏡板の中心に取り付く"))
    note_lines = ("溶接後 放射線透過試験を行う", "フランジ JIS B 2220", "耐圧試験: 適用規格による", "サドルの片側は長穴とし、熱伸びを拘束しないこと")

    @classmethod
    def nozzles(cls, v):
        """[(記号, 呼び径, 胴の軸上の x, 高さのずれ, 向き, 圧力クラス, 用途)]"""
        x = lambda k: v[k] - v["TL"] / 2
        N = [("N1", v["dn1"], x("x1"), 0, Z, v["cls"], "in"), ("N2", v["dn2"], x("x2"), 0, Z, v["cls"], "gas"), ("N3", v["dn3"], x("x3"), 0, (0, 0, -1), v["cls"], "liq")]
        if v["dn4"]:
            N.append(("N4", v["dn4"], x("x4"), 0, Z, v["cls"], "psv"))
        if v["lg"] == "あり":
            N += [(k, 20, x("x5"), s * v["c5"] / 2, (0, -1, 0), v["cls"], "lg") for k, s in (("LG1", -1), ("LG2", 1))]
        if v["dn6"]:
            N.append(("N6", v["dn6"], -v["TL"] / 2, 0, (-1, 0, 0), "10K", "blind"))
        return N

    @classmethod
    def reach(cls, v, n):
        """軸心からフランジ面までの距離"""
        return v["proj"] + (v["Di"] / 4 + v["th"] if n[0] == "N6" else v["Di"] / 2 + v["t"])

    @classmethod
    def port(cls, v, k):
        n = next(q for q in cls.nozzles(v) if q[0] == k)
        r, d = cls.reach(v, n), n[4]
        return (n[2] + r * d[0], r * d[1], v["hs"] + n[3] + r * d[2]), tuple(map(float, d))

    @classmethod
    def check(cls, v):
        ro, TL = v["Di"] / 2 + v["t"], v["TL"]
        N = cls.nozzles(v)
        for n in N:
            if PIPE[n[1]][0] > .7 * v["Di"]:
                raise ValueError(f"{n[0]} の呼び径が胴内径に対して大きすぎます")
            if n[0] != "N6" and abs(n[2]) + PIPE[n[1]][0] / 2 + 15 > TL / 2:
                raise ValueError(f"{n[0]} の位置が胴の端に近すぎるか、胴長さを超えています")
        up = sorted((n for n in N if n[4] == Z), key=lambda n: n[2])
        for a, b in zip(up, up[1:]):
            need = (flange(a[1], a[5])[0] + flange(b[1], b[5])[0]) / 2 + 10
            if b[2] - a[2] < need:
                raise ValueError(f"{a[0]} と {b[0]} のフランジが重なります。中心の間隔を {need:.0f} mm 以上にしてください")
        if v["ls"] + v["wb"] + 60 > TL:
            raise ValueError("サドル間隔が胴長さに対して広すぎます")
        if v["hs"] < ro + 45:
            raise ValueError(f"軸心高さが低く、胴が底面に当たります（{ro + 45:.0f} mm 以上）")
        if v["hs"] - ro - v["proj"] < 0:
            raise ValueError(f"底部ノズルが底面より下に出ます。軸心高さを {ro + v['proj']:.0f} mm 以上にしてください")
        if abs(abs(N[2][2]) - v["ls"] / 2) < v["wb"] / 2 + 30 + flange(v["dn3"], v["cls"])[0] / 2:
            raise ValueError("底部ノズル N3 がサドルに当たります。位置をずらしてください")
        if v["lg"] == "あり" and v["c5"] > 1.6 * v["Di"] / 2:
            raise ValueError(f"液面計座の中心間が胴に対して広すぎます（{.8 * v['Di']:.0f} mm 以下）")

    @classmethod
    def build(cls, v):
        ri, t, th, TL, z = v["Di"] / 2, v["t"], v["th"], v["TL"], v["hs"]
        ro, a = ri + t, TL / 2
        w = cyl_dir(ro, TL, (-a, 0, z), X).union(_dish(ri + th, -a, -1, z)).union(_dish(ri + th, a, 1, z))
        w = _join(w, [_saddle(ro, s * v["ls"] / 2, z, v["wb"], s > 0) for s in (-1, 1)])
        lid = flange(v["dn6"], "10K")[4] if v["dn6"] else 0               # 点検口はふた板の厚さだけ手前で止める
        ns = [nozzle((n[2], 0, z + n[3]), n[4], cls.reach(v, n) - (lid if n[0] == "N6" else 0), n[1], n[5]) for n in cls.nozzles(v)]
        w = _join(w, [b for b, _ in ns])
        x = -v["ls"] / 2 + v["wb"] / 2 + 130                               # 銘板
        w = w.union(box(40, 16, 40, x=x, y=-ro - 3, z=z - 20)).union(box(150, 5, 90, x=x, y=-ro - 12, z=z - 45))
        for s in (-1, 1):                                                 # 吊り金具
            w = w.union(box(90, 14, 70, x=s * (a - 60), z=z + ro - 8).edges("|Y and >Z").fillet(24).cut(cyl_dir(14, 40, (s * (a - 60), -20, z + ro + 34), Y)))
        w = w.cut(cyl_dir(ri, TL, (-a, 0, z), X).union(_dish(ri, -a, -1, z)).union(_dish(ri, a, 1, z)))
        for _, h in ns:
            w = w.cut(h)
        if v["dn6"]:                                                      # 点検口のふた板
            (px, _, _), _ = cls.port(v, "N6")
            fo, pcd, nb, _, ft = flange(v["dn6"], "10K")
            w = w.union(cyl_dir(fo / 2, ft, (px, 0, z), X)).cut(cyl_dir(fo, 2, (px + ft - 1, 0, z), X).cut(cyl_dir(pcd / 2 - 20, 4, (px + ft - 2, 0, z), X)))
            for k in range(nb):
                q = 2 * math.pi * (k + .5) / nb
                w = w.union(cyl_dir(10, 2 * ft + 28, (px - 14, pcd / 2 * math.cos(q), z + pcd / 2 * math.sin(q)), X))
        return w

    @classmethod
    def views(cls, v):
        ri, t, TL, z = v["Di"] / 2, v["t"], v["TL"], v["hs"]
        ro, a = ri + t, TL / 2
        e, top = a + ri / 2 + v["th"], z + ro + v["proj"]
        p = lambda k: v[k] - a
        ax = [((-e - 15, z), (e + 15, z))]
        f = [lin((-a, z), (a, z), "TL", side="bottom", ref=0, level=2), lin((-v["ls"] / 2, 0), (v["ls"] / 2, 0), "ls", side="bottom", ref=0), lin((e, 0), (e, z), "hs", side="right"), lin((e, 0), (e, top), None, side="right", level=2),
             lin((-a, z), (p("x1"), top), "x1", side="top", ref=top), lin((-a, z), (p("x2"), top), "x2", side="top", ref=top, level=2)]
        return [View("front", "正面図", (0, -1, 0), X, hidden=False, dims=f, axis=ax + [((p(k), top - v["proj"] - 20), (p(k), top + 8)) for k in ("x1", "x2")]),
                View("side", "断面 A-A", (0, -1, 0), X, section=(0, 0, 0), dims=[note((0, z + ri + t / 2), f"胴 t{t:g}", at=(a * .2, top + 40), key="t"), note((a + ri * .36, z + ri * .7), f"鏡 2:1 半だ円 t{v['th']:g}", at=(e * .9, top + 40), key="th"),
                     lin((-a, z), (p("x3"), 0), "x3", side="bottom", ref=0), dia(-a * .55, v["Di"], "Di", side="left", y0=z)], axis=ax),
                View("end", "右側面図", X, Y, hidden=False, dims=[lin((-ro, z), (ro, z), None, side="bottom", ref=0, text=f"φ{2 * ro:g}")], axis=[((-ro - 10, z), (ro + 10, z)), ((0, -8), (0, top + 10))]),
                View("top", "平面図", Z, X, hidden=False, dims=[note((n[2] if n[0] != "N6" else cls.port(v, "N6")[0][0], 0 if n[4] != (0, -1, 0) else -ro - v["proj"]), f"{n[0]} {n[1]}A", at=(n[2] + 40, (ro + 70) * (1 if n[4] == Z else -1.25))) for n in cls.nozzles(v) if n[0] in ("N1", "N2", "N4", "N6", "LG1")], axis=[((-e - 15, 0), (e + 15, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        p, ri, a, z = max(op.get("pd", 1.0) - .1013, .01), v["Di"] / 2, v["TL"] / 2, v["hs"]

        def inner(c, n):
            y, h, x = c[:, 1], c[:, 2] - z, np.abs(c[:, 0]) - a
            q, m = np.hypot(y, h), n[:, 1] * y + n[:, 2] * h
            shell = (np.abs(q - ri) < .8 + .004 * ri) & (x <= 0) & (m < 0)
            e = np.hypot(q / ri, x / (ri / 2))
            return shell | (x > 0) & (np.abs(e - 1) < .012 + .1 * v["th"] / ri) & (m + n[:, 0] * np.sign(c[:, 0]) * x < 0)
        g = Group("内面", inner)
        f = [(Group(nm, lambda c, n, s=s: (c[:, 2] < .5) & (n[:, 2] < -.9) & (c[:, 0] * s > 0)), d) for nm, s, d in (("固定側サドル底面", -1, "xyz"), ("スライド側サドル底面", 1, "yz"))]
        return [LoadCase(nm, fixed=f, pressure=[(g, p * k)], gravity=(0, 0, -9.81), note=f"内圧 {p * k:.2f} MPaG。内容物の重さは含まない") for nm, k in (("設計圧力＋自重", 1.0), ("耐圧試験 1.5倍", 1.5))]


@register
class UTube(Part):
    type, name, category, material, color = "utube", "U字管式熱交換器", "静機器", "SGV480", "#87a08f"
    params = (P("Di", "胴内径", 300.0, 100, 2000), P("L", "伝熱管 直管長さ", 1500.0, 300, 6000), P("t", "胴板厚", 8.0, 3, 60, snap="plate"), P("Lc", "水室長さ", 320.0, 80, 1200), P("tt", "管板厚", 40.0, 12, 250, snap="plate"),
              P("do", "伝熱管外径", 19.0, 8, 51, group="管束"), P("tw", "伝熱管肉厚", 2.0, .5, 6, group="管束"), P("nt", "U 字管本数", 34, 2, 1500, "本", "管束", kind="int", snap="int", tip="U 字 1 本を 1 と数える（管板の穴は 2 倍）"), P("bp", "バッフル間隔", 300.0, 50, 1500, group="管束"),
              P("dn1", "胴側ノズル 呼び径", 80, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("dn2", "管側ノズル 呼び径", 50, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)),
              P("proj", "ノズル突出し", 120.0, 60, 600, group="ノズル"), P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=CL, group="ノズル"), P("hs", "軸心高さ(底面から)", 420.0, 100, 2500, group="支持"),
              P("cwt", "冷却水 入口温度", 32.0, 1, 60, "℃", "冷却水"), P("cwq", "冷却水量", 0.0, 0, 5000, "m³/h", "冷却水", tip="0 なら、水の温度上昇が 10 K になる水量を自動で求める"))
    note_lines = ("伝熱管は中心断面の列だけを図示し、質量は全数で計算", "管端は拡管＋シール溶接", "フランジ JIS B 2220", "管束を引き抜く空間を水室側に確保すること")
    nocalc = "応力解析の対象外です。胴・鏡・管板の必要板厚とサドルの局部応力は、公式だけで確かめています。伝熱管の外圧座屈と振動、管と管板の継手、フランジ・ボルト・ふた、ノズル付け根は計算していません。熱交換器の強度計算で確認してください。"

    @classmethod
    def rows(cls, v):
        """中心断面に並ぶ U 字管の曲げ半径"""
        p, r0, r1 = 1.25 * v["do"], 1.6 * v["do"], v["Di"] / 2 - v["do"] / 2 - max(6, .02 * v["Di"])
        return [r0 + p * k for k in range(max(0, int((r1 - r0) // p) + 1))]

    @classmethod
    def geo(cls, v):
        """長手の位置: 管板の胴側の面 xs、胴の直管部の終わり xe、水室ふたの端 xc、胴側ノズル x1・x2、管側ノズル xt"""
        L1 = 20 * math.ceil((v["L"] + (cls.rows(v) or [0])[-1] + v["do"] + 25) / 20)
        xs, f1 = -L1 / 2, flange(v["dn1"], v["cls"])[0] / 2
        xn = xs - v["tt"] - v["Lc"]
        return dict(L1=L1, xs=xs, xe=xs + L1, xc=xn - v["tt"], x1=xs + v["tt"] + f1 + 25, x2=xs + v["L"] - f1 - 10, xt=xn + v["Lc"] / 2, ls=20 * round(L1 * .028), fr=v["Di"] / 2 + v["t"] + 48)

    @classmethod
    def limit(cls, v):
        return int(math.pi / 4 * v["Di"] ** 2 * .82 / (.866 * (1.25 * v["do"]) ** 2) / 2)

    @classmethod
    def check(cls, v):
        ro, g = v["Di"] / 2 + v["t"], cls.geo(v)
        if len(cls.rows(v)) < 1 or v["nt"] > cls.limit(v):
            raise ValueError(f"U 字管が胴に収まりません（最大 {cls.limit(v)} 本程度）")
        if 2 * v["tw"] >= v["do"] * .8:
            raise ValueError("伝熱管の肉厚が外径に対して厚すぎます")
        for d, s in ((v["dn1"], "胴側"), (v["dn2"], "管側")):
            if PIPE[d][0] > .7 * v["Di"]:
                raise ValueError(f"{s}ノズルの呼び径が胴内径に対して大きすぎます")
        need = flange(v["dn2"], v["cls"])[0] + 2 * v["tt"] + 10
        if v["Lc"] < need:
            raise ValueError(f"水室が短く、管側ノズルが入りません（{need:.0f} mm 以上）")
        if g["x2"] - g["x1"] < flange(v["dn1"], v["cls"])[0] + 10:
            raise ValueError("伝熱管が短く、胴側ノズル 2 個が重なります")
        if v["hs"] < max(ro + v["proj"], g["fr"] + 10):
            raise ValueError(f"軸心高さが低く、下側の管側ノズルかフランジが底面より下に出ます（{max(ro + v['proj'], g['fr'] + 10):.0f} mm 以上）")

    @classmethod
    def port(cls, v, k):
        g, r = cls.geo(v), v["Di"] / 2 + v["t"] + v["proj"]
        s = -1 if k == "T1" else 1
        return (g[{"S1": "x1", "S2": "x2"}.get(k, "xt")], 0, v["hs"] + s * r), (0, 0, float(s))

    @classmethod
    def build(cls, v):
        ri, t, tt, z, g = v["Di"] / 2, v["t"], v["tt"], v["hs"], cls.geo(v)
        ro, fr, xs, xe, xc, L1 = ri + t, g["fr"], g["xs"], g["xe"], g["xc"], g["L1"]
        c = lambda r, a, b: cyl_dir(r, b - a, (a, 0, z), X)
        w = _join(c(ro, xc + 1, xe), [_dish(ro, xe, 1, z), c(fr, xs, xs + tt), c(fr, xs - 2 * tt, xs), c(fr, xc, xc + 2 * tt)])      # 胴・鏡・胴フランジ・管板と水室フランジ・ふた
        w = _join(w, [_saddle(ro, s * g["ls"] / 2, z, max(100, .35 * ro), s > 0) for s in (-1, 1)])
        ns = [nozzle((cls.port(v, k)[0][0], 0, z), cls.port(v, k)[1], ro + v["proj"], v["dn1" if k[0] == "S" else "dn2"], v["cls"]) for k in ("S1", "S2", "T1", "T2")]
        w = _join(w, [b for b, _ in ns])
        w = w.cut(c(ri, xs, xe).union(_dish(ri, xe, 1, z))).cut(c(ri, xc + tt, xs - tt))
        for _, h in ns:
            w = w.cut(h)
        pcd = 2 * fr - 44
        n = max(8, int(math.pi * pcd / 80 / 4) * 4)
        B = []                                                            # フランジのボルトと合わせ目
        for a, b in ((xs - 2 * tt, xs + tt), (xc, xc + 2 * tt)):
            for k in range(n):
                q = 2 * math.pi * (k + .5) / n
                B.append(cq.Solid.makeCylinder(8, b - a + 44, cq.Vector(a - 22, pcd / 2 * math.cos(q), z + pcd / 2 * math.sin(q)), cq.Vector(*X)))
        for x in (xs, xs - tt, xc + tt):
            w = w.cut(c(fr + 1, x - 1.2, x + 1.2).cut(c(fr - 8, x - 2, x + 2)))
        w = w.union(cq.Workplane().add(cq.Compound.makeCompound(B)))
        w = w.union(box(v["Lc"], 2 * ri + 2, 10, x=xc + tt + v["Lc"] / 2, z=z - 5))      # 水室の仕切板
        k, x = 0, xs + v["bp"]
        while x < xs + v["L"] - 20:                                       # バッフル（25% 切欠き、上下交互）
            w = w.union(c(ri - 2, x - 3, x + 3).cut(box(8, 2 * ri, ri, x=x, z=z + ri * .5 if k % 2 else z - ri * 1.5)))
            k, x = k + 1, x + v["bp"]
        for R in cls.rows(v):
            x1, r = xs + v["L"], v["do"] / 2
            pa = cq.Workplane("XZ").moveTo(xs - 5, z + R).lineTo(x1, z + R).threePointArc((x1 + R, z), (x1, z - R)).lineTo(xs - 5, z - R)
            w = w.union(cq.Workplane(cq.Plane(origin=(xs - 5, 0, z + R), xDir=Y, normal=X)).circle(r).sweep(pa))
        return w

    @classmethod
    def metal(cls, v):
        """伝熱管の金属の体積 mm³: (全数・管として, 図に描いた分・中実として)"""
        R = cls.rows(v)
        o = math.pi / 4 * v["do"] ** 2
        s = math.pi / 4 * (v["do"] ** 2 - (v["do"] - 2 * v["tw"]) ** 2)
        m = sum(R) / len(R)
        return v["nt"] * s * (2 * (v["L"] + v["tt"]) + math.pi * m), sum(o * (2 * v["L"] + math.pi * r) for r in R)

    @classmethod
    def mass_factor(cls, v):
        a, b = cls.metal(v)
        V = build_shape(cls.type, v).Volume()
        return (V - b + a) / V

    @classmethod
    def views(cls, v):
        ro, z, g = v["Di"] / 2 + v["t"], v["hs"], cls.geo(v)
        top, xs, xe, xc, fr = z + ro + v["proj"], g["xs"], g["xe"], g["xc"], g["fr"]
        e = xe + ro / 2
        ax = [((xc - 40, z), (e + 15, z))]
        return [View("front", "正面図", (0, -1, 0), X, hidden=False, dims=[lin((-g["ls"] / 2, 0), (g["ls"] / 2, 0), None, side="bottom", ref=0), lin((xc - 22, z), (e, z), None, side="bottom", ref=0, level=2), lin((e, 0), (e, z), "hs", side="right"), lin((e, 0), (e, top), None, side="right", level=2),
                     lin((g["x1"], top), (g["x2"], top), None, side="top", ref=top), note((g["x2"], top), f"胴側 {v['dn1']}A", at=(g["x2"] - 60, top + 170), key="dn1"), note((g["xt"], top), f"管側 {v['dn2']}A", at=(g["xt"] - 20, top + 170), key="dn2")], axis=ax),
                View("side", "断面 A-A", (0, -1, 0), X, section=(0, 0, 0), dims=[lin((xs, z), (xs + v["L"], z), "L", side="bottom", ref=0), lin((xc + v["tt"], z), (xs - v["tt"], z), "Lc", side="bottom", ref=0), lin((xs - v["tt"], z), (xs, z), "tt", side="top", ref=top),
                     note((xs + v["L"] * .6, z + cls.rows(v)[-1]), f"U字管 φ{v['do']:g}×{v['tw']:g} {v['nt']} 本", at=(xs + v["L"] * .45, top + 60), key="nt"), dia(xe - 20, v["Di"], "Di", side="right", y0=z)], axis=ax),
                View("end", "右側面図", X, Y, hidden=False, dims=[lin((-fr, z), (fr, z), None, side="bottom", ref=0, text=f"φ{2 * fr:g}")], axis=[((-fr - 10, z), (fr + 10, z)), ((0, -8), (0, top + 10))]),
                View("top", "平面図", Z, X, hidden=False, axis=[((xc - 40, 0), (e + 15, 0))])]


@register
class PlateFin(Part):
    type, name, category, material, color = "pfhx", "プレートフィン熱交換器", "静機器", "A3003", "#b4bcc4"
    params = (P("L", "コア長さ", 900.0, 200, 6000), P("W", "コア幅", 400.0, 100, 1500), P("n", "層数(両流体の合計)", 40, 6, 200, "層", "コア", kind="int", snap="int"), P("hf", "フィン高さ", 6.5, 2, 15, group="コア"), P("pf", "フィンピッチ", 2.0, .8, 6, group="コア"), P("tf", "フィン板厚", .3, .1, 1, group="コア"),
              P("tp", "仕切板厚", 1.0, .5, 4, group="コア"), P("ts", "コア側板厚", 6.0, 3, 20, group="コア", snap="plate"), P("th", "ヘッダ板厚", 8.0, 3, 30, group="ヘッダ", snap="plate"), P("Dh", "冷却側ヘッダ直径", 140.0, 50, 600, group="ヘッダ"),
              P("dn1", "ガス側ノズル 呼び径", 100, 15, 400, "A", "ノズル", kind="choice", choices=tuple(d for d in DN if d <= 400)), P("dn2", "冷却側ノズル 呼び径", 50, 15, 300, "A", "ノズル", kind="choice", choices=tuple(d for d in DN if d <= 300)),
              P("proj", "ノズル突出し", 100.0, 50, 500, group="ノズル"), P("hs", "コア中心高さ(底面から)", 500.0, 120, 2500, group="支持"),
              P("fin", "ガス側フィン形式", "プレーン", kind="choice", choices=("プレーン", "セレート"), group="コア", tip="伝熱の計算に使う。形状には表さない。冷却水側はプレーンとする"), P("lf", "セレート長さ", 6.5, 1, 30, group="コア", tip="ガス側フィン形式がセレートの時だけ使う"),
              P("cwt", "冷却水 入口温度", 32.0, 1, 60, "℃", "冷却水"), P("cwq", "冷却水量", 0.0, 0, 5000, "m³/h", "冷却水", tip="0 なら、水の温度上昇が 10 K になる水量を自動で求める"))
    note_lines = ("アルミニウム合金製、真空ろう付け", "コアは中実で図示し、質量はフィン・仕切板から計算", "フランジ JIS B 2220 10K（ルーズフランジとし、異種金属の絶縁を行う）", "ノズルに配管荷重を掛けないこと")
    nocalc = "ろう付けコア・ヘッダの強度とノズルの許容荷重は、製造者の設計と試験によるため計算していません（伝熱能力は、ガスの配管につなぐと「運転・風量」に計算値が出ます）。"

    nozzle_na = "アルミニウム合金のノズルは鋼製より許容値が大幅に低く、製造者ごとに違うため、鋼製機器の目安では判定できません"

    @staticmethod
    def height(v):
        return v["n"] * (v["hf"] + v["tp"]) + v["tp"] + 2 * v["ts"]

    @classmethod
    def xw(cls, v):
        """冷却側ヘッダの中心の位置（±）"""
        return v["L"] / 2 - v["Dh"] / 2 - 20

    @classmethod
    def port(cls, v, k):
        """S1→S2 がガス（-X→+X）、T1→T2 が冷却側（向流）"""
        s = 1.0 if k in ("S2", "T1") else -1.0
        if k[0] == "S":
            return (s * (v["L"] / 2 + cls.height(v) / 2 + v["proj"]), 0, v["hs"]), (s, 0, 0)
        return (s * cls.xw(v), v["W"] / 2 + v["Dh"] / 2 + v["proj"], v["hs"]), (0, 1.0, 0)

    @classmethod
    def check(cls, v):
        H = cls.height(v)
        if PIPE[v["dn1"]][0] > .9 * min(H, v["W"]):
            raise ValueError(f"ガス側ノズルの呼び径が、ヘッダの大きさ {min(H, v['W']):.0f} mm に対して大きすぎます")
        if PIPE[v["dn2"]][0] > min(.95 * v["Dh"], .9 * H):
            raise ValueError("冷却側ノズルの呼び径が、冷却側ヘッダに対して大きすぎます")
        if v["th"] > .35 * min(H, v["Dh"]) / 2:
            raise ValueError("ヘッダの板厚が、ヘッダの直径に対して厚すぎます")
        fo = max(v["Dh"], flange(v["dn2"])[0])
        if 2 * cls.xw(v) < fo + 10:
            raise ValueError(f"コアが短く、冷却側ヘッダ 2 個が重なります（{fo + 50 + v['Dh']:.0f} mm 以上）")
        lo = max(H / 2 + 60, flange(v["dn1"])[0] / 2 + 5)
        if v["hs"] < lo:
            raise ValueError(f"コア中心高さが低すぎます（{lo:.0f} mm 以上）")

    @classmethod
    def build(cls, v):
        L, W, H, z, th = v["L"], v["W"], cls.height(v), v["hs"], v["th"]
        w = box(L, W, H, z=z - H / 2)
        m = min(v["n"], 12)                                               # 側面の層の目地（多い時は間引く）
        G = [cq.Solid.makeBox(L * 1.1, 3, 1.4, cq.Vector(-L * .55, y, z - H / 2 + v["ts"] + (H - 2 * v["ts"]) * k / m - .7)) for k in range(m + 1) for y in (-W / 2 - 1.5, W / 2 - 1.5)]
        w = w.cut(cq.Workplane().add(cq.Compound.makeCompound(G)))
        ns = []
        for s in (-1, 1):                                                 # ガス側ヘッダ（半円筒）
            half = box(H / 2 + 2, W, H, x=s * (L / 2 + H / 4), z=z - H / 2)
            w = w.union(cyl_dir(H / 2, W, (s * L / 2, -W / 2, z), Y).intersect(half))
            w = w.cut(cyl_dir(H / 2 - th, W - 2 * th, (s * L / 2, -W / 2 + th, z), Y).intersect(half.translate((s * 1, 0, 0))))
            ns.append((nozzle((s * (L / 2 + H / 2 - th / 2), 0, z), (s, 0, 0), v["proj"] + th / 2, v["dn1"], "10K"), PIPE[v["dn1"]][0]))
            x, r, h = s * cls.xw(v), v["Dh"] / 2, H - 2 * v["ts"]         # 冷却側ヘッダ（コアの側面）
            half = box(2 * r, r + 2, h, x=x, y=W / 2 + r / 2, z=z - h / 2)
            w = w.union(cyl(r, h, z - h / 2, x=x, y=W / 2).intersect(half))
            w = w.cut(cyl(r - th, h - 2 * th, z - h / 2 + th, x=x, y=W / 2).intersect(half.translate((0, 1, 0))))
            ns.append((nozzle((x, W / 2 + r - th / 2, z), Y, v["proj"] + th / 2, v["dn2"], "10K"), PIPE[v["dn2"]][0]))
        for ((b, _), od), k in zip(ns, ("S1", "T2", "S2", "T1")):
            p, d = cls.port(v, k)
            R = H / 2 if k[0] == "S" else v["Dh"] / 2                     # 円筒のヘッダへ食い込む長さ
            dep = R - math.sqrt(max(R * R - od * od / 4, 0)) + th
            q = tuple(p[i] - d[i] * (v["proj"] + dep) for i in range(3))
            core_ = box(L, W, H, z=z - H / 2)
            hollow = cyl_dir(R - th, W - 2 * th, (d[0] * L / 2, -W / 2 + th, z), Y) if k[0] == "S" else cyl(R - th, H - 2 * v["ts"] - 2 * th, z - H / 2 + v["ts"] + th, x=p[0], y=W / 2)
            nb, bore = nozzle(q, d, v["proj"] + dep, v["dn1" if k[0] == "S" else "dn2"], "10K")
            w = w.union(nb.cut(hollow).cut(core_)).cut(bore.cut(core_))
        zb = z - H / 2                                                    # 支持: 受けはり 2 本と脚 4 本
        for x in (-L * .3, L * .3):
            w = w.union(box(60, W + 40, 40, x=x, z=zb - 40))
            for y in (-1, 1):
                w = w.union(box(60, 40, zb - 39, x=x, y=y * W / 2)).union(box(130, 110, 12, x=x, y=y * W / 2).cut(cyl(9, 20, -2, x=x - 48, y=y * W / 2)).cut(cyl(9, 20, -2, x=x + 48, y=y * W / 2)))
        return w

    @classmethod
    def metal(cls, v):
        """コアの金属の体積 mm³: フィン・仕切板・側板・両側の封止材（幅 12 mm と仮定）"""
        A = v["L"] * v["W"]
        fin = v["n"] * v["tf"] * (1 + v["hf"] / v["pf"])
        bar = v["n"] * v["hf"] * 24 / v["W"]
        return A * (fin + bar + (v["n"] + 1) * v["tp"] + 2 * v["ts"])

    @classmethod
    def mass_factor(cls, v):
        V = build_shape(cls.type, v).Volume()
        return (V - v["L"] * v["W"] * cls.height(v) + cls.metal(v)) / V

    @classmethod
    def views(cls, v):
        L, W, H, z = v["L"], v["W"], cls.height(v), v["hs"]
        e, yw, xw = L / 2 + H / 2 + v["proj"], W / 2 + v["Dh"] / 2 + v["proj"], cls.xw(v)
        ax = [((-e - 15, z), (e + 15, z))]
        return [View("front", "正面図", (0, -1, 0), X, hidden=False, dims=[lin((-L / 2, 0), (L / 2, 0), "L", side="bottom", ref=0), lin((-e, z), (e, z), None, side="bottom", ref=0, level=2), lin((e, 0), (e, z), "hs", side="right"), lin((-L / 2, z - H / 2), (-L / 2, z + H / 2), None, side="left", ref=-e),
                     note((L * .1, z + H * .2), f"層数 {v['n']}、フィン 高さ {v['hf']:g}×ピッチ {v['pf']:g}×板厚 {v['tf']:g}", at=(-L * .1, z + H / 2 + 60), key="n")], axis=ax),
                View("top", "平面図", Z, X, hidden=False, dims=[lin((L / 2, -W / 2), (L / 2, W / 2), "W", side="right", ref=e), lin((-xw, yw), (xw, yw), None, side="top", ref=yw), lin((e, 0), (e, yw), None, side="right", ref=e, level=2)], axis=[((-e - 15, 0), (e + 15, 0)), ((-xw, W / 2 - 10), (-xw, yw + 10)), ((xw, W / 2 - 10), (xw, yw + 10))]),
                View("side", "断面 A-A", (0, -1, 0), X, section=(0, 0, 0), dims=[note((-L / 2 - H * .47, z + H * .15), f"ガス側 {v['dn1']}A、ヘッダ t{v['th']:g}", at=(-L * .45, z + H / 2 + 60), key="th")], axis=ax),
                View("end", "右側面図", X, Y, hidden=False, dims=[note((yw, z), f"冷却側 {v['dn2']}A", at=(W * .35, z + H / 2 + 60), key="dn2")], axis=[((-W / 2 - 15, z), (yw + 15, z)), ((0, z - H / 2 - 15), (0, z + H / 2 + 15))])]
