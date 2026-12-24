"""計装品と電気品: 導圧管・チューブ、ケーブル、ケーブルラック、圧力計、温度計、伝送器、液面計、中継箱、電磁弁、汎用機器"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..draw.view import View, dia, lin, note, path_views, three_views
from .piping import _Acc, bends, flange_at, group, hexa, length, merge, plane, sweep, unit


def _nuts(P_, od, hexw, L=None):
    """両端の継手（袋ナット＋本体）"""
    S = []
    for p, d in ((P_[0], unit(P_[1] - P_[0])), (P_[-1], unit(P_[-2] - P_[-1]))):
        S += [hexa(hexw, od * .9 + 5, p, d), hexa(hexw * 1.12, od * .8 + 6, p + d * (od * .9 + 6), d), cq.Workplane(plane(p, d)).circle(od / 2 + 1.2).extrude(od * 1.9 + 14)]
    return S


@register
class Tubing(_Acc):
    type, name, category, material, color = "tubing", "導圧管・チューブ", "計装", "SUS316", "#c9d1d6"
    params = (P("od", "外径", 10.0, kind="choice", choices=(6.0, 8.0, 10.0, 12.0, 15.0, 18.0, 22.0)), P("t", "肉厚", 1.0, kind="choice", choices=(1.0, 1.2, 1.5, 2.0)), P("path", "経路点", [[0, 0, 0], [0, 0, 150], [300, 0, 150], [300, 200, 150]], kind="path", tip="曲がり点の座標。x, y, z を 1 行に 1 点"),
              P("R", "曲げ半径", 30.0, 10, 200), P("fit", "端部継手", "くい込み継手", kind="choice", choices=("くい込み継手", "なし")))

    @classmethod
    def build(cls, v):
        s, P_ = bends(v["path"], v["R"], True)
        w = sweep(s, v["od"] / 2)
        if v["fit"] != "なし":
            w = merge([w] + _nuts(P_, v["od"], v["od"] + 6))
        return w.cut(sweep(s, v["od"] / 2 - v["t"]))

    @classmethod
    def notes(cls, v):
        s, P_ = bends(v["path"], v["R"], True)
        n = sum(q[0] == "A" for q in s)
        return (f"切断長さ {length(s):.0f} mm、曲げ {n} か所 R{v['R']:g}", "曲げ部のつぶれ・しわのないこと", "支持間隔 1 m 以下。導圧管は 1/10 以上のこう配を付ける", "気密試験を行うこと")

    @classmethod
    def views(cls, v):
        return path_views(bends(v["path"], 1, True)[1], v["od"] + 6, f"φ{v['od']:g}×{v['t']:g} R{v['R']:g}")


@register
class Cable(_Acc):
    type, name, category, material, color = "cable", "ケーブル", "計装", "CV ケーブル", "#2f3437"
    params = (P("kind", "種類", "計装 CVVS 2sq-2C", kind="choice", choices=("計装 CVVS 2sq-2C", "計装 CVVS 2sq-10C", "熱電対 補償導線", "電力 CV 3C", "電線管 G22")), P("od", "仕上り外径", 11.0, 3, 90), P("path", "経路点", [[0, 0, 0], [0, 0, -300], [600, 0, -300], [600, 0, 0]], kind="path", tip="曲がり点の座標。x, y, z を 1 行に 1 点"),
              P("k", "許容曲げ半径 / 外径", 6.0, 2, 20, "倍"), P("n", "条数", 1, 1, 12, "本", kind="int", snap="int"))

    @classmethod
    def build(cls, v):
        r = v["od"] / 2
        s, P_ = bends(v["path"], v["k"] * v["od"], True)
        S = [sweep(s, r)]
        for p, d in ((P_[0], unit(P_[1] - P_[0])), (P_[-1], unit(P_[-2] - P_[-1]))):      # ケーブルグランド
            S += [hexa(2.4 * r + 8, r + 7, p, d), cq.Workplane(plane(p + d * (r + 6.5), d)).circle(r + 4).extrude(r + 6)]
        w = merge(S)
        if v["n"] == 1:
            return w
        d0 = unit(P_[1] - P_[0])
        q = unit(np.cross(d0, (0, 0, 1) if abs(d0[2]) < .9 else (0, 1, 0)))
        g = 3.0 * v["od"] + 6
        return group([w.translate(tuple(q * g * (i - (v["n"] - 1) / 2))) for i in range(v["n"])])

    @classmethod
    def notes(cls, v):
        s, P_ = bends(v["path"], v["k"] * v["od"], True)
        R = min([q[5] for q in s if q[0] == "A"] or [1e9])
        a = [f"{v['kind']}、経路長 {length(s) / 1000:.2f} m × {v['n']} 本（余長を別に見込む）", "端末処理・線番は配線図による", "支持間隔 0.5 m 以下。高温部・動く部分から離すこと"]
        if R < v["k"] * v["od"] - .5:
            a.append(f"最小曲げ半径 {R:.0f} mm が許容 {v['k'] * v['od']:.0f} mm を下回る。経路の見直しが必要")
        return tuple(a)

    @classmethod
    def views(cls, v):
        return path_views(bends(v["path"], 1, True)[1], v["od"] * (1 + 1.5 * (v["n"] - 1)) + 8, f"{v['kind']} φ{v['od']:g}×{v['n']}")


@register
class Tray(_Acc):
    """X 方向に L。底面中心が原点"""
    type, name, category, material, color, poly = "tray", "ケーブルラック", "計装", "SS400", "#aab2b8", True
    params = (P("L", "長さ", 1500.0, 100, 12000), P("W", "幅", 200.0, 50, 1000), P("H", "親桁高さ", 60.0, 25, 150), P("p", "子桁間隔", 300.0, 100, 600), P("hs", "支持脚高さ", 120.0, 0, 3000, tip="0 で脚なし"))
    note_lines = ("接続部はボンド線を取り付けること", "溶融亜鉛めっき仕上げ", "支持間隔 1.5 m 以下")

    @classmethod
    def build(cls, v):
        L, W, H = v["L"], v["W"], v["H"]
        S = []
        for s in (-1, 1):
            S += [box(L, 2.3, H, y=s * (W / 2 - 1.15)), box(L, 14, 2.3, y=s * (W / 2 - 7)), box(L, 14, 2.3, y=s * (W / 2 - 7), z=H - 2.3)]
        n = max(2, int(L // v["p"]) + 1)
        S += [box(30, W - 2, 12, x=-L / 2 + 40 + (L - 80) * i / (n - 1), z=3) for i in range(n)]
        if v["hs"] > 0:
            m = max(2, math.ceil(L / 1500) + 1)
            for i in range(m):
                x = -L / 2 + 60 + (L - 120) * i / (m - 1)
                S += [box(40, W + 20, 5, x=x, z=-4.9)] + [box(40, 5, v["hs"], x=x, y=s * (W / 2 + 5), z=-v["hs"]) for s in (-1, 1)]
        return merge(S)


@register
class Gauge(_Acc):
    """接続ねじの付け根が原点、+Z へ立ち上がる。文字板は +X 向き"""
    type, name, category, material, color = "gauge", "圧力計", "計装", "SUS316", "#dfe5e8"
    params = (P("D", "目盛板 外径", 100.0, kind="choice", choices=(60.0, 75.0, 100.0, 150.0)), P("sy", "サイホン・ダンパ", "ゲージ弁", kind="choice", choices=("なし", "ゲージ弁", "サイホン管")), P("con", "接続ねじ", "G1/2", kind="choice", choices=("G1/4", "G3/8", "G1/2")), P("range", "目盛上限", 1.6, .01, 100, "MPa"), P("boss", "取付ボス 長さ", 25.0, 0, 200, tip="配管・容器に溶接する取付座。0 でなし"))

    @classmethod
    def zc(cls, v):
        return {"なし": 0, "ゲージ弁": 75, "サイホン管": 130}[v["sy"]] + 46 + v["D"] / 2

    @classmethod
    def build(cls, v):
        R, z = v["D"] / 2, cls.zc(v)
        d = {"G1/4": 6.6, "G3/8": 8.3, "G1/2": 10.5}[v["con"]]
        z0 = z - R - 46
        S = [cyl(d, z - R + 8, -16), hexa(22, 16, (0, 0, z - R - 24), (0, 0, 1)), cyl_dir(R, 42, (-26, 0, z), (1, 0, 0)), cyl_dir(R + 5, 9, (12, 0, z), (1, 0, 0)), cyl_dir(9, 12, (-37, 0, z), (1, 0, 0))]
        if v["sy"] == "ゲージ弁":
            S += [hexa(30, 44, (0, 0, 12), (0, 0, 1)), cyl_dir(9, 48, (0, 0, 34), (0, 1, 0)), cyl_dir(4, 66, (0, 0, 34), (0, 1, 0)), box(10, 7, 60, y=66, z=4), hexa(24, 14, (0, 0, 58), (0, 0, 1))]
        elif v["sy"] == "サイホン管":
            S += [cq.Workplane().add(cq.Solid.makeTorus(34, d, cq.Vector(0, 34, 66), cq.Vector(1, 0, 0))), hexa(26, 14, (0, 0, 4), (0, 0, 1)), hexa(26, 14, (0, 0, z0 - 16), (0, 0, 1))]
        if v["boss"]:
            S.append(cyl(d + 6, v["boss"] + 4, -v["boss"] - 4))
        w = merge(S).cut(cyl_dir(R - 3, 6, (16, 0, z), (1, 0, 0)))
        a = math.radians(40)
        ndl = box(1.6, 3, R * .72, z=0).rotate((0, 0, 0), (1, 0, 0), 40).translate((17, 0, z))
        tick = [box(1.2, 2 if i % 5 else 3, R * (.1 if i % 5 else .17), x=16, z=R * .72).rotate((0, 0, 0), (1, 0, 0), -135 + 13.5 * i).translate((0, 0, z)) for i in range(21)]
        return merge([w, cyl_dir(5, 4, (15.5, 0, z), (1, 0, 0)), ndl] + tick)

    @classmethod
    def notes(cls, v):
        return (f"目盛範囲 0〜{v['range']:g} MPa、接続 {v['con']}、A 形", "普通形ブルドン管圧力計 JIS B 7505-1", "常用圧力は最大目盛の 1/3〜2/3 で使用", "外形は概略。メーカー図で確認のこと")

    @classmethod
    def views(cls, v):
        bb = build_shape(cls.type, v).BoundingBox()
        z = cls.zc(v)
        n = [note((0, z + v["D"] * .3), f"φ{v['D']:g} 0〜{v['range']:g} MPa", at=(v["D"], z + v["D"] * .5), key="D")]
        w = three_views(bb, axis={"front": [((0, -20), (0, z + v["D"] * .6))], "side": [((0, -20), (0, z + v["D"] * .6)), ((-v["D"] * .6, z), (v["D"] * .6, z))]}, side=[lin((v["D"] / 2 + 5, 0), (v["D"] / 2 + 5, z), None, side="right")] + n)
        return [View("front", "正面図", (1, 0, 0), (0, 1, 0), hidden=False, dims=w[2].dims + [d for d in w[0].dims if 0], axis=w[2].axis), View("side", "右側面図", (0, 1, 0), (-1, 0, 0), hidden=False, dims=[lin((-bb.xmax, bb.zmin), (-bb.xmin, bb.zmin), None, side="bottom"), lin((-bb.xmin, bb.zmin), (-bb.xmin, bb.zmax), None, side="right")], axis=[((0, -20), (0, z + v["D"] * .6))]),
                View("top", "平面図", (0, 0, 1), (0, 1, 0), hidden=False)]


@register
class Thermo(_Acc):
    """取付面が原点、+Z が外側。挿入部は -Z"""
    type, name, category, material, color = "thermo", "温度計・測温抵抗体", "計装", "SUS316", "#c6ccd1"
    params = (P("form", "形式", "測温抵抗体 Pt100", kind="choice", choices=("測温抵抗体 Pt100", "熱電対 K", "バイメタル式")), P("L", "挿入長さ", 100.0, 20, 1500), P("n", "取付部〜端子箱", 110.0, 40, 600), P("dw", "保護管外径", 16.0, 6, 40), P("con", "取付", "R3/4", kind="choice", choices=("R1/2", "R3/4", "フランジ 25A 20K")), P("boss", "取付ボス 長さ", 25.0, 0, 200, tip="配管・容器に溶接する取付座。0 でなし"))

    @classmethod
    def build(cls, v):
        L, n, r = v["L"], v["n"], v["dw"] / 2
        S = [cyl(r, L + 6, -L), cyl(8, n, 0)]
        if v["con"].startswith("フ"):
            S.append(flange_at((0, 0, 0), (0, 0, 1), 25, "20K", False).union(cyl(20, 14)))
        else:
            q = 10.5 if v["con"] == "R1/2" else 13.2
            S += [cyl(q, 20, -18), hexa(2 * q + 9, 18, (0, 0, 0), (0, 0, 1))]
        S.append(hexa(24, 14, (0, 0, n - 14), (0, 0, 1)))
        if v["boss"] and not v["con"].startswith("フ"):
            S.append(cyl(20, v["boss"] + 4, -v["boss"] - 4))
        if v["form"] == "バイメタル式":
            S += [cyl(50, 26, n), cyl(54, 8, n + 20)]
            return merge(S).cut(cyl(47, 5, n + 24)).union(box(3, 38, 2, y=15, z=n + 23.5))
        S += [cyl_dir(38, 62, (-31, 0, n + 38), (1, 0, 0)), cyl_dir(41, 14, (31, 0, n + 38), (1, 0, 0)), cyl(16, 12, n - 4), cyl_dir(13, 26, (0, 34, n + 30), (0, 1, 0)), hexa(30, 12, (0, 50, n + 30), (0, 1, 0))]
        return merge(S)

    @classmethod
    def elec(cls, v):
        """配線口（計器座標）"""
        return np.array([0, 62, v["n"] + 30.0])

    @classmethod
    def notes(cls, v):
        return (f"{v['form']}、保護管 φ{v['dw']:g} 挿入 {v['L']:g} mm、取付 {v['con']}", "保護管は流速による振動強度を確認すること", "外形は概略。メーカー図で確認のこと")

    @classmethod
    def views(cls, v):
        bb = build_shape(cls.type, v).BoundingBox()
        return three_views(bb, side=[lin((bb.ymax, -v["L"]), (bb.ymax, 0), "L", side="right"), lin((bb.ymax, 0), (bb.ymax, v["n"]), "n", side="right"), note((v["dw"] / 2, -v["L"] * .6), f"φ{v['dw']:g}", at=(bb.ymax * 1.1, -v["L"] * .8), key="dw")], axis={k: [((0, bb.zmin - 8), (0, bb.zmax + 8))] for k in ("front", "side")})


@register
class Transmitter(_Acc):
    """床置きスタンション形。原点は脚の底面。導圧口は -Y 側"""
    type, name, category, material, color = "transmitter", "圧力・差圧伝送器", "計装", "ADC12", "#3f6fb0"
    params = (P("form", "形式", "圧力", kind="choice", choices=("圧力", "差圧", "圧力スイッチ")), P("H", "計器中心高さ", 900.0, 150, 2500), P("st", "取付", "スタンション 50A", kind="choice", choices=("スタンション 50A", "壁・架台取付")), P("mv", "マニホールド弁", "あり", kind="choice", choices=("あり", "なし")))

    @classmethod
    def ports(cls, v):
        """導圧口（部品座標）"""
        y = -128 if v["mv"] == "あり" else -78
        return [np.array([x, y, v["H"] - 70.0]) for x in ((-27, 27) if v["form"] == "差圧" else (0,))]

    @classmethod
    def elec(cls, v):
        return np.array([-74.0, -45, v["H"] + 32])

    @classmethod
    def build(cls, v):
        H, S = v["H"], []
        if v["st"].startswith("ス"):
            S += [cyl(30, H + 40), box(180, 180, 9), box(6, 120, 90, z=8), box(120, 6, 90, z=8), box(74, 26, 60, y=-16, z=H - 100)]
        else:
            S += [box(110, 8, 150, y=4, z=H - 140), box(70, 24, 60, y=-12, z=H - 100)]
        y = -45
        c = (0, y, H + 32)
        S += [cyl_dir(41, 116, (-58, y, H + 32), (1, 0, 0)), cyl_dir(45, 16, (-68, y, H + 32), (1, 0, 0)), cyl_dir(45, 16, (52, y, H + 32), (1, 0, 0)), cyl(20, 60, H - 40, y=y), box(92, 56, 62, y=y, z=H - 101)]
        S += [hexa(12, 92, (sx * 34, y - 46, H - 70 + sz * 20), (0, 1, 0)) for sx in (-1, 1) for sz in (-1, 1)]
        S += [cyl_dir(12, 18, (-68, y, H + 32), (-1, 0, 0))]
        if v["mv"] == "あり":
            S += [box(92, 52, 54, y=y - 52, z=H - 97)]
            for x in ((-28, 0, 28) if v["form"] == "差圧" else (-20, 20)):
                S += [cyl(8, 40, H - 44, x=x, y=y - 54), box(34, 6, 6, x=x, y=y - 54, z=H - 6)]
        for p in cls.ports(v):
            S += [hexa(24, 16, p + np.array([0, 14, 0]), (0, -1, 0)), cyl_dir(6, 14, tuple(p + np.array([0, 13, 0])), (0, -1, 0))]
        return merge(S)

    @classmethod
    def notes(cls, v):
        return (f"{v['form']}伝送器、導圧口 {len(cls.ports(v))} 口、電線口 G1/2", "導圧管は計器に荷重を掛けないよう支持すること", "外形は概略。メーカー図で確認のこと")

    @classmethod
    def views(cls, v):
        bb = build_shape(cls.type, v).BoundingBox()
        p = cls.ports(v)[0]
        return three_views(bb, side=[lin((bb.ymin, 0), (bb.ymin, p[2]), None, side="left", text=f"{p[2]:g} 導圧口"), note((-20, v["H"] - 70), v["st"], at=(bb.ymax * 1.6, v["H"] * .6), key="st")], axis={"side": [((0, -10), (0, v["H"] + 50))], "front": [((0, -10), (0, v["H"] + 50))]})


@register
class LevelGauge(_Acc):
    """上下フランジ中心を結ぶ線が Z、下側フランジ中心が原点、フランジ面は x=0（計器は +X 側）"""
    type, name, category, material, color = "levelgauge", "液面計", "計装", "SUS316", "#b9c6cc"
    params = (P("C", "取付中心間", 500.0, 150, 3000), P("dn", "接続 呼び径", 20, 15, 50, "A", kind="choice", choices=(15, 20, 25, 40, 50)), P("cls", "フランジ圧力クラス", "20K", kind="choice", choices=("10K", "20K")), P("e", "フランジ面〜計器中心", 140.0, 80, 400))
    note_lines = ("反射式ガラス液面計。ボールチェック弁付き", "ガラスの保護カバーを取り付けること", "外形は概略。メーカー図で確認のこと")

    @classmethod
    def build(cls, v):
        C, e = v["C"], v["e"]
        S = []
        for z in (0, C):
            S += [flange_at((0, 0, z), (1, 0, 0), v["dn"], v["cls"]), cyl_dir(12, e, (0, 0, z), (1, 0, 0)), box(52, 40, 52, x=e, z=z - 26), cyl_dir(9, 50, (e, 0, z), (0, 1, 0)), cyl_dir(26, 8, (e, 48, z), (0, 1, 0))]
        S += [cyl(9, C, 0, x=e), box(38, 60, C - 130, x=e, z=65), cyl(8, 60, -80, x=e), cyl(8, 40, C + 24, x=e)]
        n = max(2, int((C - 130) / 70))
        S += [hexa(14, 50, (e - 25, s * 24, 65 + (C - 130) * (i + .5) / n), (1, 0, 0)) for i in range(n) for s in (-1, 1)]
        return merge(S).cut(box(8, 16, C - 180, x=e + 19, z=90))

    @classmethod
    def views(cls, v):
        bb = build_shape(cls.type, v).BoundingBox()
        return three_views(bb, front=[lin((bb.xmax, 0), (bb.xmax, v["C"]), "C", side="right"), lin((0, 0), (v["e"], 0), "e", side="bottom"), note((5, v["C"]), f"{v['dn']}A {v['cls']}", at=(-v["e"] * .5, v["C"] + 90), key="dn")], axis={"front": [((-10, 0), (v["e"] + 30, 0)), ((-10, v["C"]), (v["e"] + 30, v["C"])), ((v["e"], -60), (v["e"], v["C"] + 60))]})


@register
class JBox(_Acc):
    """背面が y=0、正面は -Y。原点は背面下端中央"""
    type, name, category, material, color = "jbox", "中継端子箱", "計装", "SUS304", "#cfd6d9"
    params = (P("W", "幅", 300.0, 60, 1200), P("H", "高さ", 300.0, 60, 1600), P("D", "奥行", 150.0, 40, 500), P("ng", "ケーブルグランド数", 5, 0, 30, "個", kind="int", snap="int"), P("dg", "グランド外径", 28.0, 12, 80), P("hs", "脚の高さ", 0.0, 0, 2000, tip="0 で壁・架台に直接取付"))
    note_lines = ("保護等級 IP55 以上", "予備端子 20% 以上を設けること", "接地端子を設けること")

    @classmethod
    def gland(cls, v, i):
        return np.array([(-v["W"] / 2 + v["W"] * (i + .5) / max(v["ng"], 1)), -v["D"] / 2, -26.0])

    @classmethod
    def build(cls, v):
        W, H, D = v["W"], v["H"], v["D"]
        S = [box(W, D, H, y=-D / 2), box(W + 14, 5, H + 14, y=-D - 2.4, z=-7), box(24, 4, H + 60, x=-W * .3, y=-2, z=-30), box(24, 4, H + 60, x=W * .3, y=-2, z=-30), box(W * .45, 1.5, H * .16, y=-D - 5.4, z=H * .7)]
        S += [cyl_dir(6, 9, (W * .43, -D - 4, H * q), (0, -1, 0)) for q in (.2, .8)]
        for i in range(v["ng"]):
            g = cls.gland(v, i)
            S += [hexa(v["dg"], 12, (g[0], g[1], -11.9), (0, 0, 1)), cyl(v["dg"] * .4, 27, -26, x=g[0], y=g[1])]
        if v["hs"]:
            for x in (-W * .3, W * .3):
                S += [box(40, 40, v["hs"] + H + 20, x=x, y=19.5, z=-v["hs"]), box(110, 110, 9, x=x, y=19.5, z=-v["hs"])]
        return merge(S)


@register
class Solenoid(_Acc):
    """底面が原点、コイルは +Z"""
    type, name, category, material, color = "solenoid", "電磁弁", "計装", "黄銅 C3604", "#a98d4c"
    params = (P("L", "本体長さ", 70.0, 25, 300), P("W", "本体幅", 50.0, 20, 250), P("h", "本体高さ", 40.0, 15, 200), P("hc", "コイル高さ", 65.0, 20, 250), P("dc", "コイル幅", 42.0, 15, 200))
    note_lines = ("流れ方向は本体矢印による", "コイルを上向きに取り付けること", "外形は概略。メーカー図で確認のこと")

    @classmethod
    def build(cls, v):
        L, W, h = v["L"], v["W"], v["h"]
        S = [box(L, W, h), cyl(v["dc"] * .4, 8, h - .5), box(v["dc"], v["dc"] * 1.1, v["hc"], z=h + 7), cyl(7, v["hc"] + 18, h), box(30, 30, 30, y=v["dc"] * .55 + 15, z=h + 14)]
        S += [hexa(min(h * .8, W * .8), 7, (s * L / 2, 0, h / 2), (s, 0, 0)) for s in (-1, 1)]
        return merge(S).cut(cyl_dir(h * .22, L + 40, (-L / 2 - 20, 0, h / 2), (1, 0, 0)))


@register
class Generic(_Acc):
    """型のない機器を外形寸法で置く。底面中心が原点"""
    type, name, category, material, color = "generic", "汎用機器（外形）", "その他", "SS400", "#93a3a8"
    params = (P("form", "形", "箱形", kind="choice", choices=("箱形", "縦円筒", "横円筒")), P("L", "長さ / 直径(縦円筒)", 400.0, 5, 8000), P("W", "幅 / 直径(横円筒)", 300.0, 5, 8000), P("H", "高さ", 300.0, 5, 8000), P("m", "質量", 100.0, .01, 200000, "kg", "その他"))

    @classmethod
    def build(cls, v):
        L, W, H = v["L"], v["W"], v["H"]
        if v["form"] == "縦円筒":
            return cyl(L / 2, H)
        if v["form"] == "横円筒":
            r = min(W, H) / 2
            return cyl_dir(r, L, (-L / 2, 0, H - r), (1, 0, 0)).union(box(L * .1, W * .8, H - r, x=-L * .3)).union(box(L * .1, W * .8, H - r, x=L * .3))
        return box(L, W, H)

    @classmethod
    def mass_factor(cls, v):
        return v["m"] / (build_shape(cls.type, v).Volume() * 7850e-9)

    @classmethod
    def notes(cls, v):
        return (f"質量 {v['m']:g} kg（入力値）", "外形寸法だけを示す。内部構造は表していない")
