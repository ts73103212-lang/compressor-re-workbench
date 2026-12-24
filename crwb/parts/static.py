"""静機器: 圧力容器、熱交換器、配管、共通架台、補機"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, PIPE, HBEAM, flange, allowable
from ..draw.view import View, dia, lin, rad, note, three_views


def _head(ro, z, sgn, solid_r=None):
    """2:1 半だ円鏡板（中実）。z から sgn 方向へ高さ r/2"""
    r = solid_r or ro
    n = 24
    pts = [(r * math.cos(a), z + sgn * r / 2 * math.sin(a)) for a in np.linspace(0, math.pi / 2, n)]
    pts[-1] = (0, z + sgn * r / 2)
    return cq.Workplane("XZ").moveTo(0, z).lineTo(*pts[0]).spline(pts[1:], tangents=[(0, sgn), (-1, 0)], includeCurrent=True).close().revolve(360, (0, 0, 0), (0, 1, 0))


@register
class Vessel(Part):
    type, name, category, material, color = "vessel", "圧力容器", "静機器", "SGV480", "#9aa7ad"
    params = (P("Di", "胴内径", 600.0, 80, 3000), P("TL", "胴長さ(TL-TL)", 1000.0, 100, 9000), P("t", "胴板厚", 9.0, 3.2, 80, snap="plate"), P("th", "鏡板厚", 9.0, 3.2, 80, snap="plate"),
              P("sup", "支持方式", "脚", kind="choice", choices=("脚", "スカート", "サドル", "なし"), group="支持"), P("hs", "支持高さ(TLから)", 420.0, 100, 2500, group="支持"),
              P("dn1", "N1 入口 呼び径", 80, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("z1", "N1 高さ", 700.0, 0, 9000, group="ノズル"), P("a1", "N1 方位", 180.0, -360, 360, "°", "ノズル"),
              P("dn2", "N2 上部出口 呼び径", 80, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)),
              P("dn3", "N3 側面 呼び径", 40, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("z3", "N3 高さ", 150.0, 0, 9000, group="ノズル"), P("a3", "N3 方位", 90.0, -360, 360, "°", "ノズル"),
              P("proj", "ノズル突出し", 150.0, 60, 800, group="ノズル"), P("cls", "フランジ圧力クラス", "20K", kind="choice", choices=("10K", "20K"), group="ノズル"),
              P("dn4", "N4 安全弁座 呼び径", 0, kind="choice", choices=(0, 25, 40, 50, 65, 80), unit="A", group="付属", tip="0 でなし。上鏡に取り付く"), P("lg", "液面計座", "なし", kind="choice", choices=("なし", "あり"), group="付属"),
              P("z5", "液面計座 下側高さ", 150.0, 0, 8000, group="付属"), P("c5", "液面計座 中心間", 500.0, 150, 3000, group="付属"), P("a5", "液面計座 方位", 45.0, -360, 360, "°", "付属"),
              P("dn6", "点検口 呼び径", 0, kind="choice", choices=(0, 100, 150, 200, 300, 400, 450, 500), unit="A", group="付属", tip="0 でなし。ふた板・ボルト付き"), P("z6", "点検口 高さ", 400.0, 0, 9000, group="付属"), P("a6", "点検口 方位", 0.0, -360, 360, "°", "付属"))
    note_lines = ("溶接後 放射線透過試験を行う", "フランジ JIS B 2220", "耐圧試験: 適用規格による")

    @classmethod
    def check(cls, v):
        for z, d in ((v["z1"], v["dn1"]), (v["z3"], v["dn3"])):
            if z > v["TL"]:
                raise ValueError("ノズル高さが胴長さを超えています")
        if PIPE[v["dn1"]][0] > .7 * v["Di"] or PIPE[v["dn2"]][0] > .6 * v["Di"]:
            raise ValueError("ノズル径が胴内径に対して大きすぎます")
        if v["lg"] == "あり" and v["z5"] + v["c5"] > v["TL"]:
            raise ValueError("液面計座が胴長さを超えています")
        if v["dn4"] and PIPE[v["dn4"]][0] / 2 + PIPE[v["dn2"]][0] / 2 + 60 > .55 * v["Di"] / 2 + 40:
            raise ValueError("安全弁座を置く場所がありません。N2 か N4 の呼び径を小さくしてください")

    @classmethod
    def port(cls, v, k):
        """ノズル面の中心と外向きの方向（部品座標）"""
        ro, top = v["Di"] / 2 + v["t"] + v["proj"], v["TL"] + v["Di"] / 4 + v["th"] + v["proj"]
        if k == "N2":
            return (0, 0, top), (0, 0, 1)
        if k == "N4":
            return (0, -max(.62 * v["Di"] / 2, 0), top - 20), (0, 0, 1)
        z, a = {"N1": (v["z1"], v["a1"]), "N3": (v["z3"], v["a3"]), "LG1": (v["z5"], v["a5"]), "LG2": (v["z5"] + v["c5"], v["a5"]), "N6": (v["z6"], v["a6"])}[k]
        a = math.radians(a)
        return (ro * math.cos(a), ro * math.sin(a), z), (math.cos(a), math.sin(a), 0)

    @classmethod
    def build(cls, v):
        ri, t, th, TL = v["Di"] / 2, v["t"], v["th"], v["TL"]
        w = cyl(ri + t, TL).union(_head(ri + th, 0, -1)).union(_head(ri + th, TL, 1))
        ns = []
        for dn, z, a in ((v["dn1"], v["z1"], v["a1"]), (v["dn3"], v["z3"], v["a3"])):
            a = math.radians(a)
            ns.append(nozzle((0, 0, z), (math.cos(a), math.sin(a), 0), ri + t + v["proj"], dn, v["cls"]))
        ns.append(nozzle((0, 0, TL), (0, 0, 1), ri / 2 + th + v["proj"], v["dn2"], v["cls"]))
        sd = []
        if v["lg"] == "あり":
            sd += [(20, z) for z in (v["z5"], v["z5"] + v["c5"])]
        for dn, z in sd:
            a = math.radians(v["a5"])
            ns.append(nozzle((0, 0, z), (math.cos(a), math.sin(a), 0), ri + t + v["proj"], dn, v["cls"]))
        if v["dn4"]:
            (x, y, z), d = cls.port(v, "N4")
            ns.append(nozzle((x, y, TL), d, z - TL, v["dn4"], v["cls"]))
        if v["dn6"]:
            a = math.radians(v["a6"])
            d = (math.cos(a), math.sin(a), 0)
            R = ri + t + v["proj"]
            ns.append(nozzle((0, 0, v["z6"]), d, R, v["dn6"], "10K"))
        for b, _ in ns:
            w = w.union(b)
        ro = ri + t
        w = w.union(box(6, 150, 90, x=ro + 13, z=TL * .55).rotate((0, 0, 0), (0, 0, 1), v["a1"] + 45)).union(box(16, 60, 40, x=ro + 3, z=TL * .55 + 25).rotate((0, 0, 0), (0, 0, 1), v["a1"] + 45))      # 銘板
        for a in (0, 180):                                              # 吊り金具
            lug = box(70, 14, 90, x=ro + 22, z=TL - 95).edges("|Y and >Z").fillet(25).cut(cyl_dir(15, 40, (ro + 34, -20, TL - 32), (0, 1, 0)))
            w = w.union(lug.rotate((0, 0, 0), (0, 0, 1), v["a1"] + 22 + a))
        if v["sup"] == "脚":
            for k in range(4):
                a = 45 + 90 * k
                leg = box(12, 100, v["hs"] + 160, x=ro + 6, z=-v["hs"]).union(box(100, 12, v["hs"] + 160, x=ro + 50, z=-v["hs"])).union(box(160, 160, 16, x=ro + 50, z=-v["hs"]).cut(cyl(11, 20, -v["hs"] - 2, x=ro + 105, y=45)).cut(cyl(11, 20, -v["hs"] - 2, x=ro + 105, y=-45))).union(box(12, 200, 220, x=ro + 1, z=-40))
                w = w.union(leg.translate((-5, 0, 0)).rotate((0, 0, 0), (0, 0, 1), a))
        elif v["sup"] == "スカート":
            w = w.union(tube(ro, ro - 8, v["hs"], -v["hs"])).union(tube(ro + 60, ro - 60, 16, -v["hs"]))
        elif v["sup"] == "サドル":
            for z in (TL * .2, TL * .8):
                s = box(v["hs"] - ro * .3, 2 * ro * .87, 14, x=-(v["hs"] + ro * .3) / 2, z=z - 7).union(box(16, 2 * ro * .95, 160, x=-v["hs"] + 8, z=z - 80)).union(
                    tube(ro + 10, ro - 1, 180, z - 90).intersect(box(ro * 1.2, 2 * ro * .87, 200, x=-ro * .95, z=z - 100)))
                w = w.union(s)
        inner = cyl(ri, TL).union(_head(ri, 0, -1)).union(_head(ri, TL, 1))
        w = w.cut(inner)
        for _, h in ns:
            w = w.cut(h)
        return w

    @classmethod
    def views(cls, v):
        ri, t, TL = v["Di"] / 2, v["t"], v["TL"]
        ro, hh = ri + t, ri / 2 + v["th"]
        bot = -v["hs"] if v["sup"] in ("脚", "スカート") else -hh
        top = TL + hh + v["proj"]
        W = ro + v["proj"]
        return [View("front", "正面図", (0, -1, 0), (1, 0, 0), hidden=False, dims=[lin((W, 0), (W, TL), "TL", side="right"), lin((W, 0), (W, v["z1"]), "z1", side="left", ref=-W),
                     *([lin((W, bot), (W, 0), "hs", side="right")] if v["sup"] in ("脚", "スカート") else []), lin((W, bot), (W, top), None, side="right", level=2),
                     lin((-ro, 0), (ro, 0), None, side="bottom", ref=bot, text=f"φ{2 * ro:g}")], axis=[((0, bot - 20), (0, top + 20))]),
                View("side", "断面 A-A", (0, -1, 0), (1, 0, 0), section=(0, 0, 0), dims=[lin((-ri, 0), (ri, 0), "Di", side="bottom", ref=bot, text=f"φ{v['Di']:g} 内径"), note((ro - t / 2, TL * .35), f"胴 t{t:g}", at=(W * 1.15, TL * .45), key="t"),
                     note((ro * .7, TL + ri * .36), f"鏡 2:1 半だ円 t{v['th']:g}", at=(W * .9, TL + ri * .8), key="th"), note((ro, v["z3"]), f"N3 {v['dn3']}A 高さ {v['z3']:g}", at=(W * 1.15, v["z3"] * .5), key="z3")], axis=[((0, bot - 20), (0, top + 20))]),
                View("top", "平面図", (0, 0, 1), (1, 0, 0), hidden=False, dims=cls._az(v, W), axis=[((-W, 0), (W, 0)), ((0, -W), (0, W))]),
                View("side_r", "右側面図", (1, 0, 0), (0, 1, 0), hidden=False, axis=[((0, bot - 20), (0, top + 20))])]

    @classmethod
    def _az(cls, v, W):
        """ノズル方位の引出し"""
        L = [("N1", v["dn1"], v["a1"]), ("N3", v["dn3"], v["a3"])] + ([("液面計座", 20, v["a5"])] if v["lg"] == "あり" else []) + ([("点検口", v["dn6"], v["a6"])] if v["dn6"] else [])
        out = []
        for n, dn, a in L:
            c, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
            out.append(note((W * c, W * s_), f"{n} {dn}A {a:g}°", at=(W * 1.15 * (1 if c > -.01 else -1), W * 1.1 * s_)))
        return out

    @classmethod
    def load_cases(cls, v, op):
        p = max(op.get("pd", 1.0) - .1013, .01)
        ri, TL = v["Di"] / 2, v["TL"]

        def inner(c, n):
            q = np.hypot(c[:, 0], c[:, 1])
            m = n[:, 0] * c[:, 0] + n[:, 1] * c[:, 1]
            shell = (np.abs(q - ri) < .8 + .004 * ri) & (c[:, 2] >= 0) & (c[:, 2] <= TL) & (m < 0)
            dz = np.where(c[:, 2] < 0, -c[:, 2], c[:, 2] - TL)
            e = np.sqrt((q / ri) ** 2 + (dz / (ri / 2)) ** 2)
            return shell | (dz > 0) & (np.abs(e - 1) < .012 + .2 * v["th"] / ri * .5) & (m + n[:, 2] * np.sign(c[:, 2] - TL / 2) * dz < 0)
        g = Group("内面", inner)
        lo = {"脚": -v["hs"], "スカート": -v["hs"]}.get(v["sup"])
        if lo is not None:
            f = Group("支持底面", lambda c, n: (c[:, 2] < lo + 1) & (n[:, 2] < -.9))
        elif v["sup"] == "サドル":
            f = Group("サドル底面", lambda c, n: (c[:, 0] < -v["hs"] + 1) & (n[:, 0] < -.9))
        else:
            f = Group("N2 フランジ面", lambda c, n: (c[:, 2] > TL + ri / 2 + v["th"] + v["proj"] - 1) & (n[:, 2] > .9))
        gd = (-9.81, 0, 0) if v["sup"] == "サドル" else (0, 0, -9.81)
        return [LoadCase("設計圧力＋自重", fixed=[(f, "xyz")], pressure=[(g, p)], gravity=gd, note=f"内圧 {p:.2f} MPaG"),
                LoadCase("耐圧試験 1.5倍", fixed=[(f, "xyz")], pressure=[(g, p * 1.5)], gravity=gd, note=f"内圧 {p * 1.5:.2f} MPaG")]


@register
class HeatExchanger(Part):
    type, name, category, material, color = "hx", "多管式熱交換器", "静機器", "SGV480", "#8aa39b"
    params = (P("Di", "胴内径", 260.0, 60, 2000), P("L", "伝熱管長さ", 1400.0, 200, 6000), P("t", "胴板厚", 8.0, 3, 60, snap="plate"), P("Lc", "水室長さ", 170.0, 40, 900), P("tt", "管板厚", 32.0, 10, 200, snap="plate"),
              P("do", "伝熱管外径", 19.0, 8, 51, group="管束"), P("nt", "伝熱管本数", 61, 3, 2000, "本", "管束", kind="int", snap="int"), P("fin", "フィン面積比", 1.0, 1, 25, "-", "管束", tip="裸管=1、ローフィン管=2.5〜4、ハイフィン管=10〜20"), P("dn1", "胴側ノズル 呼び径", 80, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)),
              P("dn2", "管側ノズル 呼び径", 50, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("proj", "ノズル突出し", 120.0, 50, 600, group="ノズル"), P("hs", "サドル高さ(軸心から)", 260.0, 60, 1600, group="支持"))
    note_lines = ("管束は員数・外径のみ指示し、図では省略する", "管端は拡管＋シール溶接", "フランジ JIS B 2220 10K")

    @classmethod
    def check(cls, v):
        if v["nt"] * v["do"] ** 2 * 1.25 ** 2 * .87 / (math.pi / 4) > v["Di"] ** 2:
            raise ValueError(f"伝熱管が胴に収まりません（最大 {int(v['Di'] ** 2 * math.pi / 4 / (v['do'] ** 2 * 1.5625 * .87))} 本程度）")
        if v["hs"] < v["Di"] / 2 + v["t"] + 20:
            raise ValueError("サドル高さが胴外面より低くなっています")

    @classmethod
    def port(cls, v, k):
        ro, tt, L, Lc = v["Di"] / 2 + v["t"] + v["proj"], v["tt"], v["L"], v["Lc"]
        return {"S1": ((0, ro, L * .12 + tt), (0, 1, 0)), "S2": ((0, ro, L * .88 - tt), (0, 1, 0)), "T1": ((0, -ro, -tt - Lc / 2 - tt / 2), (0, -1, 0)), "T2": ((0, ro, L + tt + Lc / 2 + tt / 2), (0, 1, 0))}[k]

    @staticmethod
    def bolts(v):
        """水室フランジのボルト: (PCD, 本数, ねじの呼び, 穴径)"""
        pcd = v["Di"] + 2 * v["t"] + 52
        return pcd, max(8, int(math.pi * pcd / 75 / 4) * 4), 16, 18

    @classmethod
    def build(cls, v):
        ri, t, L, Lc, tt = v["Di"] / 2, v["t"], v["L"], v["Lc"], v["tt"]
        ro, fr = ri + t, ri + t + 45
        w = cyl(ro, L)
        for z0, z1 in ((-tt - Lc, -tt), (L + tt, L + tt + Lc)):
            w = w.union(cyl(ro, Lc, z0))
        w = w.union(cyl(fr, tt * 3 , -tt * 2)).union(cyl(fr, tt * 3, L - tt))
        for z in (-tt - Lc - 20, L + tt + Lc):
            w = w.union(cyl(ro, 20, z))
        n = [nozzle((0, 0, L * .12 + tt), (0, 1, 0), ro + v["proj"], v["dn1"]), nozzle((0, 0, L * .88 - tt), (0, 1, 0), ro + v["proj"], v["dn1"]),
             nozzle((0, 0, -tt - Lc / 2 - tt / 2), (0, -1, 0), ro + v["proj"], v["dn2"]), nozzle((0, 0, L + tt + Lc / 2 + tt / 2), (0, 1, 0), ro + v["proj"], v["dn2"])]
        for b, _ in n:
            w = w.union(b)
        for z in (L * .22, L * .78):
            w = w.union(box(2 * ro * .87, v["hs"] - ro * .3, 12, y=-(v["hs"] + ro * .3) / 2, z=z - 6)).union(box(2 * ro * .95, 14, 120, y=-v["hs"] + 7, z=z - 60))
        w = w.cut(cyl(ri, L)).cut(cyl(ri, Lc, -tt - Lc)).cut(cyl(ri, Lc, L + tt))
        pcd, n_, _, dh = cls.bolts(v)
        for z0 in (-tt * 2, L - tt):                                    # 胴フランジ・管板・水室フランジの合わせ目とボルト穴
            w = w.cut(bolt_circle(pcd, n_, dh, tt * 3 + 4, z0 - 2))
            for z in (z0 + tt, z0 + 2 * tt):
                w = w.cut(tube(fr + 1, fr - 9, 2.4, z - 1.2))
        for _, h in n:
            w = w.cut(h)
        return w

    @classmethod
    def views(cls, v):
        ro, L, e = v["Di"] / 2 + v["t"], v["L"], v["tt"] + v["Lc"] + 20
        top = ro + v["proj"]
        return [View("front", "正面図", (-1, 0, 0), (0, 0, 1), hidden=False, dims=[lin((-e, 0), (L + e, 0), None, side="bottom", ref=-v["hs"], level=2), lin((0, 0), (L, 0), "L", side="bottom", ref=-v["hs"]), lin((L + e, -v["hs"]), (L + e, 0), "hs", side="right"),
                     note((L * .12 + v["tt"], top), f"胴側 {v['dn1']}A", at=(L * .3, top * 1.25), key="dn1")], axis=[((-e - 10, 0), (L + e + 10, 0))]),
                View("side", "断面 A-A", (-1, 0, 0), (0, 0, 1), section=(0, 0, 0), dims=[lin((-v["tt"] - v["Lc"], 0), (-v["tt"], 0), "Lc", side="top", ref=top), lin((-v["tt"], 0), (0, 0), "tt", side="bottom", ref=-top),
                     note((L / 2, 0), f"伝熱管 φ{v['do']:g}×{v['nt']} 本", at=(L * .55, top * .95), key="nt"), dia(L * .45, v["Di"], "Di", side="right", y0=0, level=1)], axis=[((-e - 10, 0), (L + e + 10, 0))]),
                View("end", "右側面図", (0, 0, 1), (1, 0, 0), hidden=False, dims=[lin((-ro - 45, 0), (ro + 45, 0), None, side="bottom", ref=-v["hs"], text=f"φ{2 * ro + 90:g}")], axis=[((-ro - 55, 0), (ro + 55, 0)), ((0, -v["hs"] - 8), (0, top + 10))]),
                View("top", "平面図", (0, 1, 0), (0, 0, 1), hidden=False, axis=[((-e - 10, 0), (L + e + 10, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        p, ri, L = max(op.get("pd", 1.0) - .1013, .01), v["Di"] / 2, v["L"]
        g = Group("胴側内面", lambda c, n: (np.abs(np.hypot(c[:, 0], c[:, 1]) - ri) < .8) & (c[:, 2] > 0) & (c[:, 2] < L) & (n[:, 0] * c[:, 0] + n[:, 1] * c[:, 1] < 0) | (np.hypot(c[:, 0], c[:, 1]) < ri) & ((np.abs(c[:, 2]) < .5) & (n[:, 2] > .9) | (np.abs(c[:, 2] - L) < .5) & (n[:, 2] < -.9)))
        f = Group("サドル底面", lambda c, n: (c[:, 1] < -v["hs"] + .5) & (n[:, 1] < -.9))
        return [LoadCase("胴側設計圧力", fixed=[(f, "xyz")], pressure=[(g, p)], gravity=(0, -9.81, 0), note=f"胴側 {p:.2f} MPaG。伝熱管の支持効果は無視（管板は安全側の評価）")]


@register
class Pipe(Part):
    type, name, category, material, color = "pipe", "配管スプール", "静機器", "STPG370", "#a9b7c0"
    params = (P("dn", "呼び径", 80, 15, 600, "A", kind="choice", choices=tuple(DN)), P("sch", "スケジュール", 40, kind="choice", choices=(40, 80)),
              P("path", "経路(軸の順)", "xzx", kind="choice", choices=("x", "xz", "xzx", "zx", "zxz", "xyz", "zyx", "zxy", "zxzx", "zxyz", "zyzx", "zyxz", "xyxz", "yzy", "yz", "zy", "zyz", "zxzy", "yzx", "yzxz", "yxz")),
              P("l1", "区間1", 400.0, -6000, 6000), P("l2", "区間2", 500.0, -6000, 6000), P("l3", "区間3", 400.0, -6000, 6000), P("l4", "区間4", 300.0, -6000, 6000),
              P("ends", "端フランジ", "10K", kind="choice", choices=("10K", "20K", "なし")))
    note_lines = ("エルボ: ロング(1.5D) JIS B 2312", "フランジ JIS B 2220", "突合せ溶接部は放射線透過試験")

    @classmethod
    def points(cls, v):
        p, out = np.zeros(3), [np.zeros(3)]
        for i, ax in enumerate(v["path"]):
            p = p.copy()
            p["xyz".index(ax)] += v[f"l{i + 1}"]
            out.append(p)
        return np.array(out)

    @classmethod
    def check(cls, v):
        P_ = cls.points(v)
        ln = np.linalg.norm(np.diff(P_, axis=0), axis=1)
        r = 1.5 * v["dn"]
        for i, l in enumerate(ln):
            need = r * ((i > 0) + (i < len(ln) - 1)) + 5
            if l < need:
                raise ValueError(f"区間{i + 1} が短すぎ、エルボが入りません（{need:.0f} mm 以上）")

    @classmethod
    def build(cls, v):
        P_ = cls.points(v)
        od, t40, t80 = PIPE[v["dn"]]
        t = t40 if v["sch"] == 40 else t80
        r = 1.5 * v["dn"]
        edges, cur = [], P_[0]
        V = lambda q: cq.Vector(*map(float, q))
        for i in range(1, len(P_)):
            d = (P_[i] - P_[i - 1]) / np.linalg.norm(P_[i] - P_[i - 1])
            if i < len(P_) - 1:
                d2 = (P_[i + 1] - P_[i]) / np.linalg.norm(P_[i + 1] - P_[i])
                a, b = P_[i] - d * r, P_[i] + d2 * r
                mid = P_[i] + (d2 - d) * r - (d2 - d) / math.sqrt(2) * r
                edges += [cq.Edge.makeLine(V(cur), V(a)), cq.Edge.makeThreePointArc(V(a), V(mid), V(b))]
                cur = b
            else:
                edges.append(cq.Edge.makeLine(V(cur), V(P_[i])))
        path = cq.Workplane("XY").add(cq.Wire.assembleEdges(edges))
        d0 = P_[1] - P_[0]
        pl = cq.Plane(origin=(0, 0, 0), xDir=_p(d0), normal=tuple(d0 / np.linalg.norm(d0)))
        solid = lambda R: cq.Workplane(pl).circle(R).sweep(path)
        w = solid(od / 2)
        if v["ends"] != "なし":
            fo, pcd, n, h, ft = flange(v["dn"], v["ends"])
            for p0, dd in ((P_[0], d0), (P_[-1], P_[-2] - P_[-1])):
                dd = dd / np.linalg.norm(dd)
                q = cq.Plane(origin=tuple(map(float, p0)), xDir=_p(dd), normal=tuple(dd))
                pts = [(pcd / 2 * math.cos(2 * math.pi * (i + .5) / n), pcd / 2 * math.sin(2 * math.pi * (i + .5) / n)) for i in range(n)]
                w = w.union(cq.Workplane(q).circle(fo / 2).extrude(ft).cut(cq.Workplane(q).pushPoints(pts).circle(h / 2).extrude(ft)))
        return w.cut(solid(od / 2 - t))

    @classmethod
    def views(cls, v):
        P_ = cls.points(v)
        lo, hi = P_.min(0), P_.max(0)
        m = flange(v["dn"])[0] / 2
        od, a, b = PIPE[v["dn"]]
        out = []
        for id_, title, nrm, xd, ix, iy, s in (("front", "正面図", (0, -1, 0), (1, 0, 0), 0, 2, 1), ("top", "平面図", (0, 0, 1), (1, 0, 0), 0, 1, 1), ("side", "右側面図", (1, 0, 0), (0, 1, 0), 1, 2, 1)):
            if hi[ix] - lo[ix] < 1 and hi[iy] - lo[iy] < 1:
                continue
            if id_ != "front" and hi[1] - lo[1] < 1:
                continue
            d = []
            seen = set()
            for i, ax in enumerate(v["path"]):
                k = f"l{i + 1}"
                a_, b_ = P_[i], P_[i + 1]
                if "xyz".index(ax) == ix:
                    d.append(lin((a_[ix], a_[iy]), (b_[ix], b_[iy]), k, side="bottom", ref=lo[iy] - m, level=1 + (ax in seen), text=f"{abs(v[k]):g}"))
                elif "xyz".index(ax) == iy:
                    d.append(lin((a_[ix], a_[iy]), (b_[ix], b_[iy]), k, side="right" if ax not in seen else "left", ref=(hi[ix] + m) if ax not in seen else lo[ix] - m, text=f"{abs(v[k]):g}"))
                else:
                    continue
                seen.add(ax)
            if id_ == "front":
                q = (P_[0] + P_[1]) / 2
                d.append(note((q[ix], q[iy]), f"{v['dn']}A Sch{v['sch']} (φ{od:g}×{a if v['sch'] == 40 else b:g})", at=(hi[ix] + m * .2, hi[iy] + m * 1.9), key="dn"))
            out.append(View(id_, title, nrm, xd, hidden=False, dims=d, axis=[((P_[i][ix], P_[i][iy]), (P_[i + 1][ix], P_[i + 1][iy])) for i in range(len(P_) - 1) if abs(P_[i][ix] - P_[i + 1][ix]) + abs(P_[i][iy] - P_[i + 1][iy]) > 1]))
        return out

    @classmethod
    def load_cases(cls, v, op):
        P_, p = cls.points(v), max(op.get("pd", 1.0) - .1013, .01)
        od, a, b = PIPE[v["dn"]]
        ri = od / 2 - (a if v["sch"] == 40 else b)
        seg = [(P_[i], P_[i + 1]) for i in range(len(P_) - 1)]

        def dist(c):
            dm = np.full(len(c), 1e9)
            r = 1.5 * v["dn"]
            for A, B in seg:
                L = np.linalg.norm(B - A)
                s = np.clip((c - A) @ (B - A) / L ** 2, 0, 1)
                dm = np.minimum(dm, np.linalg.norm(c - (A + s[:, None] * (B - A)), axis=1))
            for i in range(1, len(P_) - 1):       # エルボ部
                d1, d2 = (P_[i - 1] - P_[i]) / np.linalg.norm(P_[i - 1] - P_[i]), (P_[i + 1] - P_[i]) / np.linalg.norm(P_[i + 1] - P_[i])
                O = P_[i] + (d1 + d2) * r
                w = c - O
                nn = np.cross(d1, d2)
                h = w @ nn
                rad_ = np.hypot(w @ d1, w @ d2)
                m = ((w @ d1) < 0) & ((w @ d2) < 0)
                dm = np.where(m, np.hypot(rad_ - r, h), dm)
            return dm
        g = Group("管内面", lambda c, n: np.abs(dist(c) - ri) < (od / 2 - ri) * .45)
        d0 = (P_[1] - P_[0]) / np.linalg.norm(P_[1] - P_[0])
        d1 = (P_[-1] - P_[-2]) / np.linalg.norm(P_[-1] - P_[-2])
        f = Group("始端フランジ面", lambda c, n: ((c - P_[0]) @ d0 < .5) & (n @ d0 < -.9) & (np.linalg.norm(c - P_[0], axis=1) < 2 * od + 60))
        e = Group("終端フランジ面", lambda c, n: ((c - P_[-1]) @ d1 > -.5) & (n @ d1 > .9) & (np.linalg.norm(c - P_[-1], axis=1) < 2 * od + 60))
        F = p * math.pi * ri ** 2
        return [LoadCase("設計圧力(両端固定)", fixed=[(f, "xyz"), (e, "xyz")], pressure=[(g, p)], gravity=(0, 0, -9.81), note=f"内圧 {p:.2f} MPaG"),
                LoadCase("設計圧力(終端自由)", fixed=[(f, "xyz")], pressure=[(g, p)], force=[(e, tuple(F * d1))], gravity=(0, 0, -9.81), note=f"内圧と終端の圧力推力 {F / 1000:.2f} kN")]


def _p(d):
    return (0, 0, 1) if abs(d[2]) < .9 * np.linalg.norm(d) else (1, 0, 0)


def _hbeam(name, L, axis="x"):
    H, B, tw, tf = HBEAM[name]
    w = box(L, B, tf).union(box(L, B, tf, z=H - tf)).union(box(L, tw, H))
    return w if axis == "x" else w.rotate((0, 0, 0), (0, 0, 1), 90)


@register
class BaseFrame(Part):
    type, name, category, material, color = "base", "共通架台", "静機器", "SS400", "#4d5b66"
    params = (P("L", "全長", 2900.0, 400, 14000), P("W", "全幅", 1500.0, 300, 6000), P("sec", "主桁 H形鋼", "H200x200", kind="choice", choices=tuple(HBEAM)), P("nc", "横桁本数", 5, 2, 20, "本", kind="int", snap="int"),
              P("tp", "上板厚", 9.0, 0, 50, snap="plate", tip="0 で上板なし"), P("lug", "吊り金具", "あり", kind="choice", choices=("あり", "なし")))
    note_lines = ("溶接は連続すみ肉 脚長 6", "上面平面度 2 mm 以内", "塗装は塗装仕様書による")

    @classmethod
    def build(cls, v):
        H, B, tw, tf = HBEAM[v["sec"]]
        L, W = v["L"], v["W"]
        w = _hbeam(v["sec"], L).translate((0, W / 2 - B / 2, 0)).union(_hbeam(v["sec"], L).translate((0, -W / 2 + B / 2, 0)))
        for i in range(v["nc"]):
            x = -L / 2 + B / 2 + (L - B) * i / (v["nc"] - 1)
            w = w.union(_hbeam(v["sec"], W - B - tw + 1, "y").translate((x, 0, 0)))
        if v["tp"] > 0:
            w = w.union(box(L, W, v["tp"], z=H - .01))
        if v["lug"] == "あり":
            for sx in (-1, 1):
                for sy in (-1, 1):
                    lug = box(130, 25, H, x=sx * L * .33, y=sy * (W / 2 + 12)).cut(cyl_dir(24, 28, (sx * L * .33, sy * (W / 2 + 26), H / 2), (0, -sy, 0)))
                    w = w.union(lug)
        return w

    @classmethod
    def views(cls, v):
        H, B, tw, tf = HBEAM[v["sec"]]
        L, W = v["L"], v["W"]
        p = (L - B) / (v["nc"] - 1)
        x0 = -L / 2 + B / 2
        return [View("front", "正面図", (0, -1, 0), (1, 0, 0), hidden=False, dims=[lin((L / 2, 0), (L / 2, H + v["tp"]), None, side="right"), note((-L * .1, H * .5), v["sec"], at=(-L * .05, H * 2.2), key="sec")]),
                View("top", "平面図（下面側から見た骨組）", (0, 0, -1), (1, 0, 0), hidden=False, dims=[lin((-L / 2, 0), (L / 2, 0), "L", side="bottom", ref=-W / 2, level=2), lin((x0, 0), (x0 + p, 0), None, side="bottom", ref=-W / 2, text=f"{p:.0f} ×{v['nc'] - 1}"), lin((L / 2, -W / 2), (L / 2, W / 2), "W", side="right")], axis=[((-L / 2 - 30, 0), (L / 2 + 30, 0))]),
                View("side", "右側面図", (1, 0, 0), (0, 1, 0), hidden=False)]

    @classmethod
    def load_cases(cls, v, op):
        H = HBEAM[v["sec"]][0]
        M = op.get("mass", 4000) * 9.81
        top = Group("上面", lambda c, n: (n[:, 2] > .9) & (c[:, 2] > H - 1) & (np.abs(c[:, 1]) < v["W"] / 2))
        bot = Group("下面", lambda c, n: (n[:, 2] < -.9) & (c[:, 2] < .5))
        lug = Group("吊り金具穴", lambda c, n: (np.abs(c[:, 1]) > v["W"] / 2 + 1) & (np.abs(n[:, 1]) < .3) & (np.hypot(np.abs(c[:, 0]) - v["L"] * .33, c[:, 2] - H / 2) < 25))
        end = Group("下面(四隅)", lambda c, n: (n[:, 2] < -.9) & (c[:, 2] < .5) & (np.abs(c[:, 0]) > v["L"] * .38))
        out = [LoadCase("据付(四隅支持)", fixed=[(end, "xyz")], force=[(top, (0, 0, -M))], gravity=(0, 0, -9.81), note=f"搭載質量 {M / 9.81:.0f} kg を上面に等分布")]
        if v["lug"] == "あり":
            out.append(LoadCase("4点吊り 1.5倍", fixed=[(lug, "xyz")], force=[(top, (0, 0, -1.5 * M))], gravity=(0, 0, -14.7), note=f"動荷係数 1.5、搭載質量 {M / 9.81:.0f} kg"))
        return out


class _Aux(Part):
    category, aux = "補機", True


@register
class Motor(_Aux):
    type, name, color = "motor", "主電動機", "#3f7f5f"
    params = (P("hc", "軸心高さ", 280.0, 50, 900), P("D", "フレーム外径", 520.0, 80, 1700), P("L", "フレーム長さ", 780.0, 100, 3000), P("ds", "軸端径", 75.0, 10, 300), P("ls", "軸端長さ", 140.0, 20, 400), P("kW", "定格出力", 160.0, 1, 20000, "kW"))

    note_lines = ("外形は概略。メーカー外形図で確認のこと", "全閉外扇形。端子箱の向きは配線側に合わせる")

    @staticmethod
    def tbox(v):
        """端子箱の電線口（部品座標）"""
        return np.array([-v["L"] * .42, v["D"] / 2 + v["D"] * .17, v["D"] * .02])

    @classmethod
    def build(cls, v):
        r, L, h, X = v["D"] / 2, v["L"], v["hc"], (1, 0, 0)
        rb = r * .88
        S = [cyl_dir(rb, L * .76, (-L * .88, 0, 0), X), cyl_dir(r * .97, L * .06, (-L * .13, 0, 0), X), cyl_dir(r * .9, L * .08, (-L * .08, 0, 0), X), cyl_dir(r * .34, L * .05 + 3, (-L * .05, 0, 0), X),
             cyl_dir(r * .97, L * .05, (-L * .9, 0, 0), X), cyl_dir(r * .94, L * .2, (-L * 1.1, 0, 0), X).edges("<X").fillet(r * .12)]
        n = 44
        fin = cq.Compound.makeCompound([box(L * .72, max(3.5, r * .014), r * .13, x=-L * .5, z=rb - 2).rotate((0, 0, 0), X, 360 * (i + .5) / n).val() for i in range(n) if not 150 < 360 * (i + .5) / n < 210])
        S.append(cq.Workplane().add(fin))
        for s_ in (-1, 1):                                              # 脚
            S.append(box(L * .7, r * .5, max(14, h * .07), x=-L * .5, y=s_ * r * .74, z=-h).cut(cyl(max(7, r * .035), h * .2, -h - 2, x=-L * .2, y=s_ * r * .84)).cut(cyl(max(7, r * .035), h * .2, -h - 2, x=-L * .8, y=s_ * r * .84)))
            for x in (.22, .5, .78):
                S.append(box(L * .035, r * .42, h - r * .45, x=-L * x, y=s_ * r * .7, z=-h + 2))
            S.append(box(L * .66, L * .03, h - r * .5, x=-L * .5, y=s_ * r * .56, z=-h + 2))
        tb = cls.tbox(v)
        S += [box(L * .3, r * .5, r * .62, x=tb[0], y=r * 1.08, z=tb[2] + 1).edges("|Y").fillet(r * .05), box(L * .32, r * .06, r * .66, x=tb[0], y=r * 1.34, z=tb[2] - r * .02), cyl(r * .08, 16, tb[2] - 14, x=tb[0], y=tb[1])]
        S += [cq.Workplane().add(cq.Solid.makeTorus(r * .09, r * .025, cq.Vector(-L * .5, 0, r + r * .12), cq.Vector(0, 1, 0))), cyl(r * .06, r * .16, r * .88, x=-L * .5)]
        w = S[0]
        for q in S[1:]:
            w = w.union(q)
        for i in range(5):                                              # 外扇カバーの通風溝
            w = w.cut(cyl_dir(r * (.24 + .13 * i) + r * .035, 8, (-L * 1.1 - 1, 0, 0), X).cut(cyl_dir(r * (.24 + .13 * i), 8, (-L * 1.1 - 1, 0, 0), X)))
        sh = cyl_dir(v["ds"] / 2, v["ls"] + 1, (-1, 0, 0), X).cut(box(v["ls"] * .8, v["ds"] * .27, v["ds"], x=v["ls"] * .58, z=v["ds"] * .36))
        return w.union(sh)

    @classmethod
    def views(cls, v):
        L, h, r = v["L"], v["hc"], v["D"] / 2
        return three_views(build_shape(cls.type, v).BoundingBox(), front=[lin((0, 0), (v["ls"], 0), "ls", side="bottom", ref=-h), lin((-L * .8, -h), (-L * .2, -h), None, side="bottom"), lin((v["ls"], -h), (v["ls"], 0), "hc", side="right"), note((v["ls"] * .8, v["ds"] / 2), f"軸端 φ{v['ds']:g}", at=(v["ls"] * 1.5, r * .8), key="ds")],
                           side=[lin((-r * .84, -h), (r * .84, -h), None, side="bottom")], axis={"front": [((-L * 1.15, 0), (v["ls"] + 20, 0))], "side": [((-r - 10, 0), (r + 10, 0)), ((0, -h - 10), (0, r + 20))], "top": [((-L * 1.15, 0), (v["ls"] + 20, 0))]})


@register
class Gearbox(_Aux):
    type, name, color = "gearbox", "増速機ケーシング", "#557799"
    params = (P("L", "軸方向長さ", 300.0, 80, 1500), P("W", "幅", 900.0, 150, 3500), P("H", "高さ", 900.0, 150, 3500), P("hc", "低速軸心高さ", 420.0, 60, 2000), P("bp", "ピニオン軸 貫通径", 130.0, 20, 700), P("e", "軸間距離", 330.0, 40, 1500), P("ds", "低速軸径", 90.0, 15, 400))

    @classmethod
    def build(cls, v):
        L, W, H, hc = v["L"], v["W"], v["H"], v["hc"]
        w = box(L, W, H, z=-hc).edges("|X").fillet(min(W, H) * .12).union(box(L + 90, W + 60, 40, z=-hc)).union(box(L + 60, W + 50, 40, z=-20))
        w = w.cut(box(L - 60, W - 60, H - 60, z=-hc + 30)).cut(cyl_dir(v["bp"] / 2, L + 200, (-L / 2 - 100, 0, v["e"]), (1, 0, 0)))
        X = (1, 0, 0)
        ro = max(v["ds"] * 1.05, 40)
        for x, d in ((-L / 2 - 16, X), (L / 2 - 1, X)):                 # 低速軸の軸受ふた
            w = w.union(cyl_dir(ro, 17, (x, 0, 0), d))
            for k in range(8):
                a = 2 * math.pi * k / 8
                w = w.union(cyl_dir(8, 26, (x - 9 if x < 0 else x + 1, ro * .82 * math.cos(a), ro * .82 * math.sin(a)), d))
        nb = max(4, int(W // 160))
        for k in range(nb):                                             # 合わせ面の締付ボルト
            for sx in (-1, 1):
                w = w.union(cyl(9, 66, -34, x=sx * (L / 2 + 15), y=(W + 10) * ((k + .5) / nb - .5)))
        w = w.union(box(L * .5, W * .3, 14, z=H - hc - 1)).union(cyl(14, 60, H - hc, y=W * .3))
        return w.union(cyl_dir(v["ds"] / 2, L * .9 + 140, (-L / 2 - 140, 0, 0), X)).union(cyl_dir(v["e"] * .72, L * .45, (-L * .225, 0, 0), X))

    @classmethod
    def views(cls, v):
        L, W, hc = v["L"], v["W"], v["hc"]
        return three_views(build_shape(cls.type, v).BoundingBox(), side=[lin((W / 2 + 30, -hc), (W / 2 + 30, 0), "hc", side="right"), lin((W / 2 + 30, 0), (W / 2 + 30, v["e"]), "e", side="right"), note((v["bp"] * .35, v["e"] + v["bp"] * .35), f"φ{v['bp']:g}", at=(W * .62, v["H"] - hc), key="bp")],
                           axis={"side": [((-W / 2 - 40, 0), (W / 2 + 40, 0)), ((0, -hc - 10), (0, v["H"] - hc + 20)), ((-v["bp"], v["e"]), (v["bp"], v["e"]))], "front": [((-L / 2 - 150, 0), (L / 2 + 40, 0)), ((-L / 2 - 20, v["e"]), (L / 2 + 20, v["e"]))]})


@register
class Coupling(_Aux):
    type, name, color = "coupling", "軸継手", "#c0504d"
    params = (P("D", "外径", 220.0, 30, 1500), P("L", "長さ", 200.0, 30, 800), P("d", "軸穴径", 70.0, 8, 400))

    @classmethod
    def build(cls, v):
        D, L = v["D"], v["L"]
        w = cyl_dir(D / 2, L * .18, (L * .28, 0, 0), (1, 0, 0)).union(cyl_dir(D / 2, L * .18, (L * .54, 0, 0), (1, 0, 0))).union(cyl_dir(D * .32, L, (0, 0, 0), (1, 0, 0)))
        pc = D * .84
        w = w.union(cyl_dir(D * .30, L * .12, (L * .44, 0, 0), (1, 0, 0)))
        for k in range(8):
            a = 2 * math.pi * k / 8
            w = w.union(cyl_dir(max(4, D * .032), L * .56, (L * .22, pc / 2 * math.cos(a), pc / 2 * math.sin(a)), (1, 0, 0)))
        return w.cut(cyl_dir(v["d"] / 2, L + 2, (-1, 0, 0), (1, 0, 0)))

    @classmethod
    def views(cls, v):
        D, L = v["D"], v["L"]
        return [View("front", "正面図", (0, -1, 0), (1, 0, 0), hidden=False, dims=[lin((0, 0), (L, 0), "L", side="bottom", ref=-D / 2)], axis=[((-10, 0), (L + 10, 0))]),
                View("sec", "断面 A-A", (0, -1, 0), (1, 0, 0), section=(0, 0, 0), dims=[dia(L, v["d"], "d", tol="H7", side="right"), dia(L, D, "D", side="right", level=2)], axis=[((-10, 0), (L + 10, 0))]),
                View("side", "右側面図", (1, 0, 0), (0, 1, 0), hidden=False, circles=[D * .84], axis=[((-D / 2 - 8, 0), (D / 2 + 8, 0)), ((0, -D / 2 - 8), (0, D / 2 + 8))])]


@register
class Panel(_Aux):
    type, name, color = "panel", "制御盤", "#d8dcd6"
    params = (P("W", "幅", 600.0, 100, 3000), P("D", "奥行", 300.0, 80, 1500), P("H", "高さ", 1300.0, 100, 2600))

    note_lines = ("外形は概略。盤図による", "扉の開き勝手・保守空間を確保すること", "ケーブルは下面から引き込む")

    @classmethod
    def build(cls, v):
        W, D, H = v["W"], v["D"], v["H"]
        y = -D / 2
        w = box(W - 30, D - 30, 60).union(box(W, D, H - 60, z=60)).union(box(W + 20, D + 30, 14, y=-6, z=H - 14))
        n = 2 if W > 700 else 1
        dw = (W - 24) / n
        for k in range(n):                                              # 扉、取っ手、蝶番
            x = -W / 2 + 12 + dw * (k + .5)
            w = w.union(box(dw - 6, 18, H - 120, x=x, y=y - 8, z=82).edges("|Y").fillet(6)).union(box(22, 26, 130, x=x + dw * .4, y=y - 24, z=H * .45))
            for q in (.2, .5, .8):
                w = w.union(cyl(6, 60, H * q, x=x - dw / 2 + 4, y=y - 16))
        x = -W / 2 + 12 + dw / 2
        w = w.union(box(dw * .5, 8, H * .15, x=x, y=y - 19, z=H * .7))
        for k in range(4):                                              # 表示灯・押しボタン
            w = w.union(cyl_dir(11, 14, (x + dw * (.14 * k - .21), y - 16, H * .64), (0, -1, 0))).union(cyl_dir(13, 10, (x + dw * (.14 * k - .21), y - 16, H * .58), (0, -1, 0)))
        for k in range(7):                                              # 通風口
            w = w.cut(box(dw * .42, 6, 7, x=x, y=y - 16.5, z=H * .16 + 16 * k))
        for s_ in (-1, 1):
            w = w.union(cq.Workplane().add(cq.Solid.makeTorus(16, 5, cq.Vector(s_ * W * .4, 0, H + 18), cq.Vector(0, 1, 0))))
        return w


@register
class Pedestal(_Aux):
    type, name, color = "pedestal", "機器座", "#4d5b66"
    params = (P("L", "長さ", 700.0, 50, 4000), P("W", "幅", 500.0, 50, 4000), P("H", "高さ", 300.0, 5, 2500), P("t", "板厚", 16.0, 5, 60))

    @classmethod
    def build(cls, v):
        L, W, H, t = v["L"], v["W"], v["H"], v["t"]
        if H < 4 * t:
            return box(L, W, H)
        w = box(L, W, t).union(box(L, W, t, z=H - t))
        for s in (-1, 1):
            w = w.union(box(L * .96, t, H, y=s * (W / 2 - 1.5 * t)))
        for x in (-.4, 0, .4):
            w = w.union(box(t, W * .9, H, x=x * L))
        return w


@register
class Crosshead(_Aux):
    type, name, color = "crosshead", "クロスヘッド", "#b7a27a"
    params = (P("D", "外径", 229.0, 30, 900), P("L1", "クランク側長さ", 72.0, 10, 500), P("L2", "ロッド側長さ", 170.0, 15, 900), P("w", "連接棒溝幅", 78.0, 8, 400), P("dp", "ピン径", 75.0, 8, 400), P("d2", "ロッドねじ径", 48.0, 5, 250))

    @classmethod
    def build(cls, v):
        r, L1, L2 = v["D"] / 2, v["L1"], v["L2"]
        w = cyl(r, L1 + L2, -L1).cut(box(v["w"], 2 * r + 2, 2 * L1 - 6, z=-L1 - .01)).cut(cyl(v["d2"] / 2 + .5, L2, L1 - 10))
        for s in (-1, 1):                                       # 側面の肉抜き
            w = w.cut(box(2 * r, r * .5, L2 * .6, y=s * r, z=L1 * .9))
        return w

    @classmethod
    def views(cls, v):
        r, a, b = v["D"] / 2, v["L1"], v["L2"]
        ax = [((-a - 10, 0), (b + 10, 0))]
        return [View("front", "正面図", (0, -1, 0), (0, 0, 1), hidden=False, dims=[lin((-a, 0), (0, 0), "L1", side="bottom", ref=-r), lin((0, 0), (b, 0), "L2", side="bottom", ref=-r), lin((-a, 0), (b, 0), None, side="bottom", ref=-r, level=2)], axis=ax),
                View("sec", "断面 A-A", (1, 0, 0), (0, 0, 1), section=(0, 0, 0), dims=[dia(b, v["D"], "D", tol="g6", side="right", level=2), dia(b, v["d2"] + 1, "d2", side="right"), lin((-a, -v["w"] / 2), (-a, v["w"] / 2), "w", side="left")], axis=ax),
                View("side", "右側面図", (0, 0, 1), (0, 1, 0), hidden=False, axis=[((-r - 8, 0), (r + 8, 0)), ((0, -r - 8), (0, r + 8))])]


@register
class DistancePiece(_Aux):
    type, name, color = "distpiece", "中間筒", "#6f8f7a"
    params = (P("L", "長さ", 300.0, 20, 2000), P("Di", "内径", 170.0, 20, 900), P("t", "板厚", 16.0, 4, 80), P("fo1", "クランク側フランジ径", 280.0, 40, 1200), P("fo2", "シリンダ側フランジ径", 360.0, 40, 1300),
              P("pcd", "シリンダ側 ボルト穴中心円径", 312.0, 30, 1250), P("nb", "シリンダ側 ボルト本数", 16, 4, 36, "本", kind="int", snap="int"), P("dh", "シリンダ側 ボルト穴径", 24.0, 9, 52, snap="bolt_hole"))

    @classmethod
    def build(cls, v):
        r, L = v["Di"] / 2 + v["t"], v["L"]
        w = cyl(r, L).union(cyl(v["fo1"] / 2, 18)).union(cyl(v["fo2"] / 2, 18, L - 18)).cut(cyl(v["Di"] / 2, L + 2, -1))
        w = w.cut(bolt_circle(v["pcd"], v["nb"], v["dh"], 20, L - 19)).cut(bolt_circle(v["fo1"] - 24 if v["fo1"] - 24 > 2 * r + 18 else (v["fo1"] / 2 + r), 8, 12, 20, -1))
        return w.cut(box(3 * r, v["Di"] * .7, max(L - 90, 1), z=45)) if L > 150 else w

    @classmethod
    def views(cls, v):
        L, r = v["L"], max(v["fo1"], v["fo2"]) / 2
        ax = [((-10, 0), (L + 10, 0))]
        return [View("front", "正面図", (0, -1, 0), (0, 0, 1), hidden=False, dims=[lin((0, 0), (L, 0), "L", side="bottom", ref=-r), dia(0, v["fo1"], "fo1", side="left"), dia(L, v["fo2"], "fo2", side="right")], axis=ax),
                View("sec", "断面 A-A", (0, -1, 0), (0, 0, 1), section=(0, 0, 0), dims=[dia(L, v["Di"], "Di", side="right")], axis=ax),
                View("side", "右側面図", (0, 0, 1), (0, 1, 0), hidden=False, axis=[((-r - 8, 0), (r + 8, 0)), ((0, -r - 8), (0, r + 8))]),
                View("top", "平面図", (1, 0, 0), (0, 0, 1), hidden=False, axis=ax)]
