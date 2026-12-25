"""レシプロ圧縮機: シリンダ、シリンダカバー、ピストン、ロッド、連接棒、クランク軸、クランクケース"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, PIPE, flange
from ..draw.view import View, dia, lin, rad, note


@register
class Cylinder(Part):
    type, name, category, material, color = "cylinder", "シリンダ", "レシプロ", "FCD450", "#5f86a8"
    params = (P("B", "シリンダ内径", 220.0, 20, 900), P("H", "胴長さ", 330.0, 60, 1400), P("t", "胴板厚", 20.0, 5, 120, snap="plate"), P("fo", "端面フランジ外径", 360.0, 60, 1300, group="フランジ"),
              P("ft", "端面フランジ厚", 34.0, 10, 160, group="フランジ", snap="plate"), P("pcd", "ボルト穴中心円径", 312.0, 45, 1200, group="フランジ"), P("nb", "ボルト本数", 16, 4, 36, "本", "フランジ", kind="int", snap="int"),
              P("dh", "ボルト穴径", 24.0, 9, 52, group="フランジ", snap="bolt_hole"), P("dns", "吸込口 呼び径", 125, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)),
              P("dnd", "吐出口 呼び径", 100, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("hn", "ノズル高さ(軸心から)", 270.0, 60, 1200, group="ノズル"),
              P("tj", "水ジャケットすきま", 16.0, 0, 80, group="冷却", tip="0 でジャケットなし"), EXT("弁ふた・ボルト・冷却水座"))
    note_lines = ("内面ホーニング Ra 0.4", "鋳造公差 JIS B 0403 CT10", "耐圧試験: 設計圧力×1.5（適用規格で確認）")

    @classmethod
    def check(cls, v):
        ro = v["B"] / 2 + v["t"]
        if v["pcd"] / 2 - v["dh"] / 2 < ro + 2:
            raise ValueError(f"ボルト穴が胴に食い込みます（中心円径 {2 * ro + v['dh'] + 4:.0f} mm 以上）")
        if v["fo"] < v["pcd"] + v["dh"] + 8:
            raise ValueError(f"フランジ外径が不足しています（{v['pcd'] + v['dh'] + 8:.0f} mm 以上）")
        if v["hn"] < ro + v["tj"] + 40:
            raise ValueError("ノズル高さが低すぎます")

    @classmethod
    def build(cls, v):
        r, ro, H, ft = v["B"] / 2, v["B"] / 2 + v["t"], v["H"], v["ft"]
        w = cyl(ro, H)
        tj = v["tj"]
        L = H - 2 * ft
        if tj > 0 and ro + tj + 10 < v["pcd"] / 2 + v["dh"]:
            w = w.union(cyl(ro + tj + 10, L - 20, ft + 10).cut(cyl(ro + tj, L - 40, ft + 20))).union(cyl(ro + tj + 10, 11, ft + 9)).union(cyl(ro + tj + 10, 11, H - ft - 20))
        w = w.union(cyl(v["fo"] / 2, ft)).union(cyl(v["fo"] / 2, ft, H - ft))
        n1, h1 = nozzle((0, 0, H / 2), (0, 1, 0), v["hn"], v["dns"], through=0)
        n2, h2 = nozzle((0, 0, H / 2), (0, -1, 0), v["hn"], v["dnd"], "20K", through=0)
        w = w.union(n1).union(n2)
        if v["ext"] == "あり":
            for q in cls._ext(v):
                w = w.union(q)
        w = w.cut(h1).cut(h2).cut(cyl(r, H + 2, -1))
        return w.cut(bolt_circle(v["pcd"], v["nb"], v["dh"], ft + 2, -1)).cut(bolt_circle(v["pcd"], v["nb"], v["dh"], ft + 2, H - ft - 1))

    @staticmethod
    def _ext(v):
        """弁ふた（左右の上下 2 組）と冷却水座。中実で足し、シリンダの穴は後で開け直す"""
        ro, L, ft = v["B"] / 2 + v["t"], v["H"] - 2 * v["ft"], v["ft"]
        R, rv = ro + v["tj"] + 10, min(.17 * v["B"], .16 * L)
        S = []
        for s in (-1, 1):
            for k in (.27, .73):
                z = ft + k * L
                S.append(cyl_dir(rv, R - ro + 14, (s * (ro - 4), 0, z), (s, 0, 0)).union(cyl_dir(rv * 1.22, 12, (s * (R + 8), 0, z), (s, 0, 0))))
                for i in range(6):
                    a = math.pi * (i + .5) / 3
                    S.append(cyl_dir(max(3.5, .12 * rv), 9, (s * (R + 18), rv * math.cos(a), z + rv * math.sin(a)), (s, 0, 0)))
            S.append(cyl_dir(max(10, .3 * rv), R - ro + 26, (s * (ro - 4), 0, ft + .5 * L), (s, 0, 0)))
        return S

    @classmethod
    def views(cls, v):
        R, H, ro = v["fo"] / 2, v["H"], v["B"] / 2 + v["t"]
        a = math.pi / v["nb"]
        return [View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, circles=[v["pcd"]], dims=[
                    note((v["pcd"] / 2 * math.cos(a), v["pcd"] / 2 * math.sin(a)), f"{v['nb']}×φ{v['dh']:g}", at=(R * 1.1, v["hn"] * .75), key="dh"),
                    note((v["pcd"] / 2 * math.cos(2.4), v["pcd"] / 2 * math.sin(2.4)), f"PCD {v['pcd']:g}", at=(-R * 1.25, v["hn"] * .8), key="pcd"),
                    lin((-R, 0), (R, 0), "fo", side="bottom", ref=-v["hn"]), lin((R, 0), (R, v["hn"]), "hn", side="right")], axis=[((-R - 8, 0), (R + 8, 0)), ((0, -v["hn"] - 8), (0, v["hn"] + 8))]),
                View("side", "断面 A-A", (-1, 0, 0), (0, 0, 1), section=(0, 0, 0), dims=[lin((0, 0), (H, 0), "H", side="bottom", ref=-v["hn"]), lin((0, 0), (v["ft"], 0), "ft", side="top", ref=R),
                    dia(H, v["B"], "B", tol="H7", side="right"), lin((0, -ro), (0, -ro + v["t"]), "t", side="left"),
                    note((H / 2 + 20, v["hn"]), f"吸込 {v['dns']}A 10K", at=(H * .95, v["hn"] * 1.1), key="dns"), note((H / 2 + 20, -v["hn"] + 5), f"吐出 {v['dnd']}A 20K", at=(H * .95, -v["hn"] * .85), key="dnd")],
                    axis=[((-8, 0), (H + 8, 0)), ((H / 2, -v["hn"] - 8), (H / 2, v["hn"] + 8))])]

    @classmethod
    def load_cases(cls, v, op):
        r, pd = v["B"] / 2, max(op.get("pd", 1.0) - .1013, .01)
        g = Group("シリンダ内面", lambda c, n: (np.abs(np.hypot(c[:, 0], c[:, 1]) - r) < .6 + .01 * r) & (np.abs(n[:, 2]) < .5))
        f = Group("クランク側端面", lambda c, n: (c[:, 2] < .5) & (n[:, 2] < -.9))
        e = Group("カバー側端面", lambda c, n: (c[:, 2] > v["H"] - .5) & (n[:, 2] > .9))
        F = pd * math.pi * r * r
        return [LoadCase("最高圧力", fixed=[(f, "xyz")], pressure=[(g, pd)], force=[(e, (0, 0, F))], note=f"内圧 {pd:.2f} MPaG とカバー端荷重 {F / 1000:.1f} kN"),
                LoadCase("耐圧試験 1.5倍", fixed=[(f, "xyz")], pressure=[(g, pd * 1.5)], force=[(e, (0, 0, F * 1.5))], note=f"内圧 {pd * 1.5:.2f} MPaG")]


@register
class CylHead(Part):
    type, name, category, material, color = "cyl_head", "シリンダカバー", "レシプロ", "FCD450", "#7f9db8"
    params = (P("fo", "外径", 360.0, 60, 1300), P("t", "板厚", 42.0, 10, 200, snap="plate"), P("B", "はめあい径", 220.0, 20, 900), P("hs", "インロー高さ", 12.0, 2, 80),
              P("pcd", "ボルト穴中心円径", 312.0, 45, 1200), P("nb", "ボルト本数", 16, 4, 36, "本", kind="int", snap="int"), P("dh", "ボルト穴径", 24.0, 9, 52, snap="bolt_hole"), P("rib", "リブ高さ", 40.0, 0, 200))

    @classmethod
    def check(cls, v):
        if v["fo"] < v["pcd"] + v["dh"] + 8:
            raise ValueError("外径がボルト穴に対して不足しています")
        if v["pcd"] - v["dh"] < v["B"] + 4:
            raise ValueError("ボルト穴がはめあい部に食い込みます")

    @classmethod
    def build(cls, v):
        w = cyl(v["fo"] / 2, v["t"]).union(cyl(v["B"] / 2 - .05, v["hs"], -v["hs"]))
        if v["rib"] > 0:
            for a in range(0, 180, 45):
                w = w.union(box(v["pcd"] - 2 * v["dh"], 14, v["rib"], z=v["t"]).rotate((0, 0, 0), (0, 0, 1), a))
            w = w.union(cyl(v["B"] * .16, v["rib"], v["t"]))
        return w.cut(bolt_circle(v["pcd"], v["nb"], v["dh"], v["t"] + 2, -1))

    @classmethod
    def views(cls, v):
        R, a = v["fo"] / 2, math.pi / v["nb"]
        return [View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, circles=[v["pcd"]], dims=[note((v["pcd"] / 2 * math.cos(a), v["pcd"] / 2 * math.sin(a)), f"{v['nb']}×φ{v['dh']:g}", at=(R * .9, R * .95), key="dh"),
                     note((v["pcd"] / 2 * math.cos(2.4), v["pcd"] / 2 * math.sin(2.4)), f"PCD {v['pcd']:g}", at=(-R * 1.3, R), key="pcd"), lin((-R, 0), (R, 0), "fo", side="bottom", ref=-R)], axis=[((-R - 8, 0), (R + 8, 0)), ((0, -R - 8), (0, R + 8))]),
                View("side", "断面 A-A", (-1, 0, 0), (0, 0, 1), section=(0, 0, 0), dims=[lin((0, 0), (v["t"], 0), "t", side="bottom", ref=-R), lin((-v["hs"], 0), (0, 0), "hs", side="top", ref=R),
                     dia(-v["hs"], v["B"], "B", tol="g6", side="left"), lin((v["t"], 0), (v["t"] + v["rib"], 0), "rib", side="top", ref=R)], axis=[((-v["hs"] - 8, 0), (v["t"] + v["rib"] + 8, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        pd = max(op.get("pd", 1.0) - .1013, .01)
        g = Group("内面", lambda c, n: (n[:, 2] < -.9) & (np.hypot(c[:, 0], c[:, 1]) < v["B"] / 2))
        h = Group("ボルト穴", lambda c, n: (np.abs(n[:, 2]) < .3) & (np.abs(np.hypot(c[:, 0], c[:, 1]) - v["pcd"] / 2) < v["dh"] * .55) & (c[:, 2] > 0) & (c[:, 2] < v["t"]))
        return [LoadCase("最高圧力", fixed=[(h, "xyz")], pressure=[(g, pd)], note=f"内圧 {pd:.2f} MPaG。ボルト穴を固定")]


@register
class Piston(Part):
    type, name, category, material, color = "piston", "ピストン", "レシプロ", "FCD450", "#c98a3d"
    params = (P("D", "外径", 219.0, 18, 899), P("W", "幅", 110.0, 15, 500), P("dr", "ロッド穴径", 42.0, 6, 250, snap="int"), P("nr", "ピストンリング本数", 3, 1, 8, "本", kind="int", snap="int"),
              P("wr", "リング溝幅", 8.0, 1.5, 30), P("hr", "リング溝深さ", 10.0, 2, 50), P("cav", "軽量化空洞", "あり", kind="choice", choices=("あり", "なし")))

    @classmethod
    def check(cls, v):
        if v["nr"] * v["wr"] * 2 > v["W"] * .9:
            raise ValueError("リング溝が幅に収まりません")
        if v["dr"] > .45 * v["D"]:
            raise ValueError("ロッド穴径が大きすぎます")

    @classmethod
    def build(cls, v):
        r, W = v["D"] / 2, v["W"]
        w = cyl(r, W).cut(cyl(v["dr"] / 2, W + 2, -1))
        p = W / (v["nr"] + 1)
        for i in range(v["nr"]):
            w = w.cut(tube(r + 1, r - v["hr"], v["wr"], p * (i + 1) - v["wr"] / 2))
        rc, ri = r - v["hr"] - .06 * v["D"], v["dr"] / 2 + .08 * v["D"]
        if v["cav"] == "あり" and rc - ri > 10:
            w = w.cut(tube(rc, ri, W * .6, W * .2))
        return w

    @classmethod
    def views(cls, v):
        r, W = v["D"] / 2, v["W"]
        p = W / (v["nr"] + 1)
        return [View("side", "断面 A-A", (-1, 0, 0), (0, 0, 1), section=(0, 0, 0), dims=[dia(W, v["D"], "D", tol="f7", side="right"), dia(0, v["dr"], "dr", tol="H7", side="left"), lin((0, 0), (W, 0), "W", side="bottom", ref=-r),
                     lin((p - v["wr"] / 2, 0), (p + v["wr"] / 2, 0), "wr", side="top", ref=r), note((p, r - v["hr"]), f"溝 {v['nr']} 本 深さ {v['hr']:g}", at=(W * .75, r * 1.35), key="hr")], axis=[((-8, 0), (W + 8, 0))]),
                View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, axis=[((-r - 8, 0), (r + 8, 0)), ((0, -r - 8), (0, r + 8))])]

    @classmethod
    def load_cases(cls, v, op):
        dp = max(op.get("pd", 1.0) - op.get("ps", .1), .01)
        a = Group("加圧面", lambda c, n: (c[:, 2] > v["W"] - .5) & (n[:, 2] > .9))
        f = Group("ロッド穴", lambda c, n: (np.hypot(c[:, 0], c[:, 1]) < v["dr"] / 2 * 1.03) & (np.abs(n[:, 2]) < .5))
        return [LoadCase("最大差圧", fixed=[(f, "xyz")], pressure=[(a, dp)], note=f"差圧 {dp:.2f} MPa")]


@register
class PistonRod(Part):
    type, name, category, material, color = "piston_rod", "ピストンロッド", "レシプロ", "SCM440(調質)", "#b9b9b9"
    params = (P("d", "ロッド径", 55.0, 8, 250, snap="int"), P("L", "胴部長さ", 620.0, 60, 2500), P("d1", "ピストン側はめあい径", 42.0, 6, 240, snap="int"), P("l1", "ピストン側長さ", 150.0, 15, 600),
              P("d2", "クロスヘッド側ねじ外径", 48.0, 6, 240, snap="int"), P("l2", "クロスヘッド側長さ", 100.0, 15, 500))
    note_lines = ("パッキン摺動部 HRC55 以上、Ra 0.2",)

    @classmethod
    def check(cls, v):
        if max(v["d1"], v["d2"]) >= v["d"]:
            raise ValueError("端部の径はロッド径より小さくしてください")

    @classmethod
    def build(cls, v):
        return cyl(v["d2"] / 2, v["l2"], -v["l2"]).union(cyl(v["d"] / 2, v["L"])).union(cyl(v["d1"] / 2, v["l1"], v["L"]))

    @classmethod
    def views(cls, v):
        r, L = v["d"] / 2, v["L"]
        return [View("front", "正面図", (0, 1, 0), (0, 0, 1), hidden=False, dims=[lin((-v["l2"], 0), (0, 0), "l2", side="bottom", ref=-r), lin((0, 0), (L, 0), "L", side="bottom", ref=-r), lin((L, 0), (L + v["l1"], 0), "l1", side="bottom", ref=-r),
                     lin((-v["l2"], 0), (L + v["l1"], 0), None, side="bottom", ref=-r, level=2), dia(L * .5, v["d"], "d", tol="f7"), dia(L + v["l1"] * .5, v["d1"], "d1", tol="h6"), dia(-v["l2"] * .5, v["d2"], "d2", tol="h6", side="left")],
                     axis=[((-v["l2"] - 8, 0), (L + v["l1"] + 8, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        F = op.get("rod_load", 60) * 1000
        a = Group("クロスヘッド側ねじ部", lambda c, n: (c[:, 2] < -.2 * v["l2"]) & (np.abs(n[:, 2]) < .5))
        b = Group("ピストン側端部", lambda c, n: (c[:, 2] > v["L"] + .3 * v["l1"]) & (np.abs(n[:, 2]) < .5))
        return [LoadCase("最大ロッド荷重(引張)", fixed=[(a, "xyz")], force=[(b, (0, 0, F))], note=f"{F / 1000:.1f} kN")]


@register
class ConRod(Part):
    type, name, category, material, color = "conrod", "連接棒", "レシプロ", "SF590A", "#a8743a"
    params = (P("L", "中心間距離", 520.0, 60, 2200), P("db", "大端穴径", 130.0, 15, 500), P("Db", "大端外径", 200.0, 25, 800), P("ds", "小端穴径", 75.0, 10, 400), P("Ds", "小端外径", 125.0, 18, 600),
              P("w", "幅", 80.0, 10, 350), P("hs", "桿部高さ(小端側)", 72.0, 8, 400), P("ts", "桿部厚", 44.0, 5, 300))

    @classmethod
    def check(cls, v):
        if v["Db"] < v["db"] + 10 or v["Ds"] < v["ds"] + 8:
            raise ValueError("端部の肉厚が不足しています")
        if v["L"] < (v["Db"] + v["Ds"]) / 2:
            raise ValueError("中心間距離が短く、大端と小端が重なります")

    @classmethod
    def build(cls, v):
        L, w = v["L"], v["w"]
        k = cq.Workplane("XY").workplane(offset=-v["ts"] / 2).polyline([(0, v["hs"] * .62), (L, v["hs"] / 2), (L, -v["hs"] / 2), (0, -v["hs"] * .62)]).close().extrude(v["ts"])
        b = cyl(v["Db"] / 2, w, -w / 2).union(k).union(cyl(v["Ds"] / 2, w * .9, -w * .45, x=L))
        return b.cut(cyl(v["db"] / 2, w + 2, -w / 2 - 1)).cut(cyl(v["ds"] / 2, w + 2, -w / 2 - 1, x=L))

    @classmethod
    def views(cls, v):
        L, R = v["L"], v["Db"] / 2
        return [View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, dims=[lin((0, 0), (L, 0), "L", side="bottom", ref=-R, tol="±0.05"), note((0, v["db"] / 2), f"φ{v['db']:g} H7", at=(-R * .9, R * 1.5), key="db"), note((L, v["ds"] / 2), f"φ{v['ds']:g} H7", at=(L * .85, R * 1.5), key="ds"),
                     note((R * .71, -R * .71), f"φ{v['Db']:g}", at=(R * 1.2, -R * 1.0), key="Db"), note((L + v["Ds"] * .35, -v["Ds"] * .35), f"φ{v['Ds']:g}", at=(L + v["Ds"] * .55, -R * 1.0), key="Ds")],
                     axis=[((-R - 8, 0), (L + v["Ds"] / 2 + 8, 0)), ((0, -R - 8), (0, R + 8)), ((L, -v["Ds"] / 2 - 8), (L, v["Ds"] / 2 + 8))]),
                View("top", "平面図", (0, 1, 0), (1, 0, 0), dims=[lin((-R, -v["w"] / 2), (-R, v["w"] / 2), "w", side="left"), lin((L * .5, -v["ts"] / 2), (L * .5, v["ts"] / 2), "ts", side="right", ref=L + v["Ds"] / 2)], axis=[((-R - 8, 0), (L + v["Ds"] / 2 + 8, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        F = op.get("rod_load", 60) * 1000
        a = Group("大端穴", lambda c, n: (np.abs(np.hypot(c[:, 0], c[:, 1]) - v["db"] / 2) < 1) & (np.abs(n[:, 2]) < .5))
        b = Group("小端穴(荷重側)", lambda c, n: (np.abs(np.hypot(c[:, 0] - v["L"], c[:, 1]) - v["ds"] / 2) < 1) & (np.abs(n[:, 2]) < .5) & (c[:, 0] > v["L"]))
        return [LoadCase("最大ロッド荷重(引張)", fixed=[(a, "xyz")], force=[(b, (F, 0, 0))], note=f"{F / 1000:.1f} kN")]


@register
class Crankshaft(Part):
    type, name, category, material, color = "crankshaft", "クランク軸", "レシプロ", "SF590A", "#8d6b3f"
    params = (P("S", "ストローク", 160.0, 20, 800), P("n", "クランクピン数", 2, 1, 6, "箇所", kind="int", snap="int"), P("dm", "主軸径", 140.0, 20, 500, snap="int"), P("dp", "クランクピン径", 130.0, 18, 500, snap="int"),
              P("lm", "主軸受部長さ", 95.0, 15, 500), P("lp", "クランクピン長さ", 84.0, 12, 400), P("tw", "ウェブ厚", 46.0, 8, 250), P("bw", "ウェブ幅", 210.0, 30, 800), P("le", "駆動軸端長さ", 200.0, 20, 800), P("de", "駆動軸端径", 120.0, 15, 480, snap="int"))
    note_lines = ("油穴・隅肉は詳細図による（隅肉 R は軸径の5%以上）", "超音波探傷検査を行う")

    @classmethod
    def check(cls, v):
        if v["bw"] < max(v["dm"], v["dp"]) + 6:
            raise ValueError("ウェブ幅は軸径・ピン径より大きくしてください")

    @classmethod
    def stations(cls, v):
        """各クランクピン中央の z と位相角"""
        pitch = v["lm"] + v["lp"] + 2 * v["tw"]
        return [(v["lm"] + v["tw"] + v["lp"] / 2 + i * pitch, 2 * math.pi * i / v["n"]) for i in range(v["n"])]

    @classmethod
    def build(cls, v):
        e, tw, bw = v["S"] / 2, v["tw"], v["bw"]
        z = 0
        w = cyl(v["de"] / 2, v["le"], -v["le"])
        for i in range(v["n"]):
            a = 2 * math.pi * i / v["n"]
            c, s = e * math.cos(a), e * math.sin(a)
            w = w.union(cyl(v["dm"] / 2, v["lm"], z))
            z += v["lm"]
            for zz in (z, z + tw + v["lp"]):
                wb = cyl(bw / 2, tw, zz).union(cyl(bw / 2, tw, zz, x=e)).union(box(e, bw, tw, x=e / 2, z=zz))
                wb = wb.union(cyl(bw / 2 + e * .7, tw, zz).intersect(box(bw + e * 1.4, bw * 1.25, tw, x=-(bw + e * 1.4) / 2, z=zz)))
                w = w.union(wb.rotate((0, 0, 0), (0, 0, 1), math.degrees(a)))
            w = w.union(cyl(v["dp"] / 2, v["lp"], z + tw, x=c, y=s))
            z += 2 * tw + v["lp"]
        return w.union(cyl(v["dm"] / 2, v["lm"], z))

    @classmethod
    def views(cls, v):
        n, e = v["n"], v["S"] / 2
        Lz = v["lm"] * (n + 1) + n * (2 * v["tw"] + v["lp"])
        R = e + v["bw"] / 2
        lm, tw, lp = v["lm"], v["tw"], v["lp"]
        return [View("front", "正面図", (0, -1, 0), (0, 0, 1), hidden=False, dims=[lin((-v["le"], 0), (0, 0), "le", side="bottom", ref=-R), lin((0, 0), (lm, 0), "lm", side="bottom", ref=-R), lin((lm, 0), (lm + tw, 0), "tw", side="bottom", ref=-R),
                     lin((lm + tw, 0), (lm + tw + lp, 0), "lp", side="bottom", ref=-R), lin((-v["le"], 0), (Lz, 0), None, side="bottom", ref=-R, level=2), dia(-v["le"], v["de"], "de", tol="h6", side="left"), dia(Lz, v["dm"], "dm", tol="h6", side="right"),
                     note((lm + tw + lp / 2, -e - v["dp"] / 2), f"ピン φ{v['dp']:g} h6", at=(lm + tw + lp * 2.2, -R * 1.02), key="dp")], axis=[((-v["le"] - 8, 0), (Lz + 8, 0))]),
                View("side", "側面図", (0, 0, 1), (0, 1, 0), hidden=False, dims=[lin((0, -e), (0, 0), None, side="right", ref=R, text=f"{e:g} (S/2)")], axis=[((-R - 8, 0), (R + 8, 0)), ((0, -R - 8), (0, R + 8))])]

    @classmethod
    def load_cases(cls, v, op):
        F = op.get("rod_load", 60) * 1000
        n, e = v["n"], v["S"] / 2
        P0 = v["lm"] + v["lp"] + 2 * v["tw"]
        Lz = P0 * n + v["lm"]
        m = Group("主軸受部", lambda c, nn: (np.abs(np.hypot(c[:, 0], c[:, 1]) - v["dm"] / 2) < 1) & (np.abs(nn[:, 2]) < .5) & (c[:, 2] > 0) & (np.mod(c[:, 2], P0) < v["lm"]))
        z0 = v["lm"] + v["tw"]
        p = Group("第1クランクピン", lambda c, nn: (np.abs(np.hypot(c[:, 0] - e, c[:, 1]) - v["dp"] / 2) < 1) & (np.abs(nn[:, 2]) < .5) & (c[:, 2] > z0) & (c[:, 2] < z0 + v["lp"]))
        return [LoadCase("最大ロッド荷重(第1ピン)", fixed=[(m, "xyz")], force=[(p, (-F * .5, F * .87, 0))], note=f"{F / 1000:.1f} kN、クランク角 60° 相当。主軸受部は完全固定のため、曲げ応力は低めに出る。両端支持とした値は「公式による照合」で確認")]


@register
class Crankcase(Part):
    type, name, category, material, color = "crankcase", "クランクケース", "レシプロ", "FC250", "#6f8f7a"
    params = (P("W", "幅(シリンダ軸方向)", 640.0, 150, 2500), P("L", "長さ(クランク軸方向)", 620.0, 120, 3500), P("H", "高さ", 560.0, 150, 2200), P("hc", "クランク軸心高さ", 330.0, 70, 1400), P("t", "壁厚", 20.0, 6, 80, snap="plate"),
              P("db", "主軸受ハウジング穴径", 200.0, 30, 700), P("dc", "クロスヘッド案内穴径", 230.0, 40, 900), P("n", "シリンダ数", 2, 1, 6, "本", kind="int", snap="int"), P("z1", "第1シリンダ位置", 183.0, 20, 1500), P("pitch", "シリンダ間隔", 271.0, 30, 1500), EXT("点検ふた・リブ・空気抜き・油面計"))

    @classmethod
    def check(cls, v):
        if v["z1"] + (v["n"] - 1) * v["pitch"] + v["dc"] / 2 > v["L"] + 60 or v["dc"] / 2 > v["z1"] + 60:
            raise ValueError("シリンダ配置がケース長さに収まりません")

    @classmethod
    def build(cls, v):
        W, L, H, t = v["W"], v["L"], v["H"], v["t"]
        # クランク軸 = Y 方向(原点は y=0 端・軸心)、シリンダ軸 = X
        z0 = -v["hc"]
        w = box(W, L, H, y=L / 2, z=z0).cut(box(W - 2 * t, L - 2 * t, H - 2 * t, y=L / 2, z=z0 + t))
        w = w.union(box(W + 120, L, t * 1.5, y=L / 2, z=z0))
        for y in (-25, L - t):
            w = w.union(cyl_dir(v["db"] / 2 + 30, t + 25, (0, y, 0), (0, 1, 0)))
        w = w.cut(cyl_dir(v["db"] / 2, L + 100, (0, -50, 0), (0, 1, 0)))
        for i in range(v["n"]):
            s = 1 if i % 2 == 0 else -1
            y = v["z1"] + i * v["pitch"]
            w = w.union(cyl_dir(v["dc"] / 2 + 25, 30, (s * (W / 2 - 1), y, 0), (s, 0, 0))).cut(cyl_dir(v["dc"] / 2, t + 60, (s * (W / 2 - t - 5), y, 0), (s, 0, 0)))
        if v["ext"] == "あり":
            for q in cls._ext(v):
                w = w.union(q)
        return w

    @staticmethod
    def _ext(v):
        """外面に足す物だけ。軸受穴と案内穴には掛からない位置に置く"""
        W, L, H, z0, dc = v["W"], v["L"], v["H"], -v["hc"], v["dc"]
        zt, S = z0 + H, []
        a, b = .7 * W, .8 * L                                            # 上面の点検ふた、空気抜き
        S.append(box(a, b, 16, y=L / 2, z=zt - 1))
        for x in (-.46, -.15, .15, .46):
            for y in (-.46, .46):
                S.append(cyl(8, 11, zt + 14, x=x * a, y=L / 2 + y * b))
        S.append(cyl(.035 * W, 60, zt + 14, x=-.25 * a, y=L / 2).union(cyl(.055 * W, 30, zt + 72, x=-.25 * a, y=L / 2)))
        for s in (-1, 1):
            for y, d in ((-12, 26), (L + 12, 26)):                       # 端面のリブ（主軸受の外側）
                x = max(.4 * W, v["db"] / 2 + 50)
                if x < W / 2 - 14:
                    S.append(box(22, d, .86 * H, x=s * x, y=y, z=z0 + 10))
            for y in (18, L - 18):                                       # 側面のリブ
                S.append(box(22, 20, .86 * H, x=s * (W / 2 + 10), y=y, z=z0 + 10))
        for i in range(v["n"]):                                          # 案内穴の反対側の点検ふた
            s, y = -1 if i % 2 == 0 else 1, v["z1"] + i * v["pitch"]
            near = [abs(y - (v["z1"] + k * v["pitch"])) - dc / 2 - 40 for k in range(v["n"]) if k != i and (k - i) % 2]
            h = min([.42 * dc, y - 40, L - y - 40, *near])
            if h > 35:
                S.append(box(14, 2 * h, .8 * dc, x=s * (W / 2 + 6), y=y, z=-.4 * dc))
                S += [cyl_dir(7, 10, (s * (W / 2 + 12), y + p * .82 * h, q * .33 * dc), (s, 0, 0)) for p in (-1, 1) for q in (-1, 1)]
        S.append(cyl_dir(max(16, .04 * W), 14, (.3 * W, L - 1, z0 + .22 * H), (0, 1, 0)))      # 油面計
        return S

    @classmethod
    def views(cls, v):
        W, L, H, hc = v["W"], v["L"], v["H"], v["hc"]
        return [View("front", "正面図", (0, -1, 0), (1, 0, 0), dims=[lin((-W / 2, 0), (W / 2, 0), "W", side="bottom", ref=-hc), lin((W / 2 + 60, -hc), (W / 2 + 60, 0), "hc", side="right", tol="±0.1"), lin((W / 2 + 60, -hc), (W / 2 + 60, H - hc), "H", side="right", level=2),
                     note((0, v["db"] / 2), f"φ{v['db']:g} H7", at=(-W * .45, (H - hc) * 1.2), key="db")], axis=[((-W / 2 - 60, 0), (W / 2 + 60, 0)), ((0, -hc - 8), (0, H - hc + 8))]),
                View("side", "断面 A-A", (1, 0, 0), (0, 1, 0), section=(0, 0, 0), dims=[lin((0, 0), (L, 0), "L", side="bottom", ref=-hc), lin((0, 0), (v["z1"], 0), "z1", side="top", ref=H - hc)] + ([lin((v["z1"], 0), (v["z1"] + v["pitch"], 0), "pitch", side="top", ref=H - hc)] if v["n"] > 1 else []), axis=[((-30, 0), (L + 30, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        F = op.get("rod_load", 60) * 1000
        b = Group("底面", lambda c, n: (c[:, 2] < -v["hc"] + .5) & (n[:, 2] < -.9))
        h = Group("主軸受穴", lambda c, n: (np.abs(np.hypot(c[:, 0], c[:, 2]) - v["db"] / 2) < 1) & (np.abs(n[:, 1]) < .5))
        return [LoadCase("主軸受反力", fixed=[(b, "xyz")], force=[(h, (F, 0, -F * .2))], note=f"水平 {F / 1000:.1f} kN")]
