"""配管要素: 自由経路の配管、ガスケット、ボルト組、弁、安全弁、伸縮継手、フィルタ、サポート、管束。
寸法は JIS の代表値。発注・製作の前に規格原本とメーカー図で確認すること"""
from __future__ import annotations
import math
from functools import lru_cache
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, PIPE, FLANGE, flange
from ..draw.view import View, dia, lin, note, path_views, three_views

DNS = tuple(DN)
CLS = ("10K", "20K")
P_DN = P("dn", "呼び径", 80, 15, 600, "A", kind="choice", choices=DNS)


def unit(a):
    a = np.asarray(a, float)
    return a / max(np.linalg.norm(a), 1e-12)


def vec(p):
    return cq.Vector(*map(float, p))


def plane(p, d):
    return cq.Plane(origin=tuple(map(float, p)), xDir=perp(d), normal=tuple(map(float, d)))


def perp(d):
    return (0, 0, 1) if abs(d[2]) < .9 * np.linalg.norm(d) else (1, 0, 0)


def merge(sol):
    """重なり・接触のある立体をまとめる"""
    s = [w.val() if isinstance(w, cq.Workplane) else w for w in sol]
    return cq.Workplane().add(s[0].fuse(*s[1:]) if len(s) > 1 else s[0])


def group(sol):
    """離れた立体をひとまとめにする（ボルト組・管束など）"""
    out = []
    for w in sol:
        for s in (w.vals() if isinstance(w, cq.Workplane) else [w]):
            out += s.Solids()
    return cq.Workplane().add(cq.Compound.makeCompound(out))


def hexa(af, h, p, d):
    """二面幅 af の六角柱"""
    return cq.Workplane(plane(p, d)).polygon(6, af / math.cos(math.pi / 6)).extrude(h)


def flange_at(p, d, dn, cls, hub=True):
    """端面が p、管の中へ向かう方向が d のフランジ（平面座付き）。穴は抜いてある。管の中は抜かない"""
    fo, pcd, n, h, ft = flange(dn, cls)
    od = PIPE[int(dn)][0]
    pl = plane(p, d)
    f = min(2.0, ft * .15)
    g = pcd - h                                                          # 座の外径（ガスケット外径）
    pts = [(pcd / 2 * math.cos(2 * math.pi * (i + .5) / n), pcd / 2 * math.sin(2 * math.pi * (i + .5) / n)) for i in range(n)]
    w = cq.Workplane(pl).circle(g / 2).extrude(f + .5).union(cq.Workplane(pl).workplane(offset=f).circle(fo / 2).extrude(ft - f))
    if hub:
        w = w.union(cq.Workplane(pl).workplane(offset=ft - .5).circle(od / 2 + max(4, od * .06)).extrude(max(5, od * .08)))
    return w.cut(cq.Workplane(pl).pushPoints(pts).circle(h / 2).extrude(ft + 1))


def bends(P, r, tight=False):
    """折れ線と曲げ半径から、直線と円弧の並びを作る。戻り: [(種別, ...)], 実際の半径
    tight: 直線が足りない所は半径を縮める（チューブ・ケーブル）。False は ValueError"""
    P = [np.asarray(p, float) for p in P]
    Q = [P[0]]
    for i in range(1, len(P) - 1):                                       # ほぼ一直線の点は省く
        if np.dot(unit(P[i] - Q[-1]), unit(P[i + 1] - P[i])) < math.cos(math.radians(1.0)):
            Q.append(P[i])
    P = Q + [P[-1]]
    ln = [np.linalg.norm(b - a) for a, b in zip(P, P[1:])]
    T, R = [0.0], []
    for i in range(1, len(P) - 1):
        c = float(np.clip(np.dot(unit(P[i] - P[i - 1]), unit(P[i + 1] - P[i])), -1, 1))
        th = math.acos(c)
        if th > math.radians(150):
            raise ValueError(f"経路点 {i + 1}: 折り返しが急すぎます")
        k = math.tan(th / 2)
        rr = r
        if tight:
            lim = .48 * min(ln[i - 1], ln[i])
            rr = min(r, lim / k)
        T.append(rr * k)
        R.append((rr, th))
    T.append(0.0)
    for i, L in enumerate(ln):
        if L < T[i] + T[i + 1] - 1e-6:
            raise ValueError(f"経路の区間 {i + 1} が短すぎ、曲がりが入りません（{T[i] + T[i + 1]:.0f} mm 以上、現在 {L:.0f} mm）")
    out, cur = [], P[0]
    for i in range(1, len(P)):
        d = unit(P[i] - P[i - 1])
        a = P[i] - d * T[i]
        if np.linalg.norm(a - cur) > 1e-3:
            out.append(("L", cur, a))
        if i < len(P) - 1:
            d2 = unit(P[i + 1] - P[i])
            b = P[i] + d2 * T[i]
            rr, th = R[i - 1]
            c = P[i] + unit(d2 - d) * rr / math.cos(th / 2)
            out.append(("A", a, c + unit(P[i] - c) * rr, b, c, rr, th))
            cur = b
    return out, P


def length(seg):
    return sum(np.linalg.norm(s[2] - s[1]) if s[0] == "L" else s[5] * s[6] for s in seg)


def sweep(seg, r):
    """直線＋円弧に沿う丸棒"""
    e = [cq.Edge.makeLine(vec(s[1]), vec(s[2])) if s[0] == "L" else cq.Edge.makeThreePointArc(vec(s[1]), vec(s[2]), vec(s[3])) for s in seg]
    d = unit(seg[0][2] - seg[0][1])
    path = cq.Workplane().add(cq.Wire.assembleEdges(e))
    return cq.Workplane(plane(seg[0][1], d)).circle(r).sweep(path)


@register
class Line(Part):
    type, name, category, material, color = "line", "配管（自由経路）", "配管", "STPG370", "#a9b7c0"
    acc, fit = True, False
    params = (P_DN, P("sch", "スケジュール", 40, kind="choice", choices=(40, 80)), P("path", "経路点", [[0, 0, 0], [600, 0, 0], [600, 0, 500]], kind="path", tip="曲がり点の座標。x, y, z を 1 行に 1 点"),
              P("el", "エルボ", "ロング 1.5D", kind="choice", choices=("ロング 1.5D", "ショート 1.0D", "曲げ 3D")), P("e1", "始端", "10K", kind="choice", choices=(*CLS, "溶接")), P("e2", "終端", "10K", kind="choice", choices=(*CLS, "溶接")))

    @classmethod
    def seg(cls, v):
        return bends(v["path"], {"ロ": 1.5, "シ": 1.0, "曲": 3.0}[v["el"][0]] * v["dn"])

    @classmethod
    def check(cls, v):
        s, _ = cls.seg(v)
        for e, k in ((v["e1"], 0), (v["e2"], -1)):
            if e != "溶接" and (s[k][0] != "L" or np.linalg.norm(s[k][2] - s[k][1]) < flange(v["dn"], e)[4] - .01):
                raise ValueError("端部の直線が短く、フランジが入りません")

    @classmethod
    def build(cls, v):
        s, P_ = cls.seg(v)
        od, a, b = PIPE[v["dn"]]
        t = a if v["sch"] == 40 else b
        w = sweep(s, od / 2)
        for e, p, d in ((v["e1"], P_[0], unit(P_[1] - P_[0])), (v["e2"], P_[-1], unit(P_[-2] - P_[-1]))):
            if e != "溶接":
                w = w.union(flange_at(p, d, v["dn"], e))
        return w.cut(sweep(s, od / 2 - t))

    @classmethod
    def notes(cls, v):
        s, P_ = cls.seg(v)
        return (f"展開長 {length(s):.0f} mm、曲がり {sum(q[0] == 'A' for q in s)} か所（{v['el']}）", "寸法は管中心・フランジ面の間隔を示す", "エルボ JIS B 2312、フランジ JIS B 2220", "突合せ溶接部の非破壊試験は適用規格による")

    @classmethod
    def views(cls, v):
        od, a, b = PIPE[v["dn"]]
        m = flange(v["dn"], v["e1"] if v["e1"] in CLS else "10K")[0] / 2
        return path_views(bends(v["path"], 1, True)[1], m, f"{v['dn']}A Sch{v['sch']} φ{od:g}×{a if v['sch'] == 40 else b:g}")

    @classmethod
    def load_cases(cls, v, op):
        s, P_ = cls.seg(v)
        p = max(op.get("pd", 1.0) - .1013, .01)
        od, a, b = PIPE[v["dn"]]
        t = a if v["sch"] == 40 else b
        ri = od / 2 - t

        def dist(c):
            dm = np.full(len(c), 1e9)
            for q in s:
                if q[0] == "L":
                    L = np.linalg.norm(q[2] - q[1])
                    d = (q[2] - q[1]) / L
                    u = np.clip((c - q[1]) @ d, 0, L)
                    dm = np.minimum(dm, np.linalg.norm(c - (q[1] + u[:, None] * d), axis=1))
                else:
                    e1, e2 = unit(q[1] - q[4]), unit(q[3] - q[4])
                    n = unit(np.cross(e1, e2))
                    w = c - q[4]
                    h = w @ n
                    f = w - h[:, None] * n
                    mid = unit(e1 + e2)
                    on = (f @ mid) > np.linalg.norm(f, axis=1) * math.cos(q[6] / 2 + .01)
                    dm = np.where(on, np.minimum(dm, np.hypot(np.linalg.norm(f, axis=1) - q[5], h)), dm)
            return dm
        d0, d1 = unit(P_[1] - P_[0]), unit(P_[-1] - P_[-2])
        g = Group("管内面", lambda c, n: np.abs(dist(c) - ri) < t * .45)
        f = Group("始端面", lambda c, n: (np.abs((c - P_[0]) @ d0) < .5) & (n @ d0 < -.9) & (np.linalg.norm(c - P_[0], axis=1) < 2 * od + 60))
        e = Group("終端面", lambda c, n: (np.abs((c - P_[-1]) @ d1) < .5) & (n @ d1 > .9) & (np.linalg.norm(c - P_[-1], axis=1) < 2 * od + 60))
        F = p * math.pi * ri ** 2
        return [LoadCase("設計圧力(両端固定)", fixed=[(f, "xyz"), (e, "xyz")], pressure=[(g, p)], gravity=(0, 0, -9.81), note=f"内圧 {p:.2f} MPaG"),
                LoadCase("設計圧力(終端自由)", fixed=[(f, "xyz")], pressure=[(g, p)], force=[(e, tuple(F * d1))], gravity=(0, 0, -9.81), note=f"内圧と終端の圧力推力 {F / 1000:.2f} kN")]


class _Acc(Part):
    acc, fit = True, False


@register
class Gasket(_Acc):
    type, name, category, material, color = "gasket", "ガスケット", "配管", "うず巻形(SUS304/黒鉛)", "#d08a2e"
    params = (P_DN, P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=CLS), P("form", "形式", "うず巻形", kind="choice", choices=("うず巻形", "リング形", "全面形")), P("t", "厚さ", 4.5, .5, 12))
    note_lines = ("相手フランジ JIS B 2220", "寸法は代表値。メーカー標準寸法で手配のこと", "使用温度・圧力・流体の適合を確認すること")

    @staticmethod
    def dims(v):
        """(外径, 内径, 金属輪の内径と外径)"""
        fo, pcd, n, h, ft = flange(v["dn"], v["cls"])
        od = PIPE[v["dn"]][0]
        g = fo if v["form"] == "全面形" else pcd - h
        return g, od + 1, (od + 1 + (g - od - 1) * .28, od + 1 + (g - od - 1) * .72)

    @classmethod
    def build(cls, v):
        g, i, (a, b) = cls.dims(v)
        t = v["t"]
        if v["form"] == "うず巻形":                                      # 内輪・外輪は薄く、渦巻部だけ厚い
            tr = t * .67
            return tube(g / 2, i / 2, tr, (t - tr) / 2).union(tube(b / 2, a / 2, t))
        w = tube(g / 2, i / 2, t)
        if v["form"] == "全面形":
            fo, pcd, n, h, ft = flange(v["dn"], v["cls"])
            w = w.cut(bolt_circle(pcd, n, h, t + 2, -1))
        return w

    @classmethod
    def views(cls, v):
        g, i, (a, b) = cls.dims(v)
        d = [note((-g / 2 * .7, g / 2 * .7), f"{v['form']} {v['dn']}A {v['cls']}", at=(-g * .65, g * .62), key="form")]
        c = []
        if v["form"] == "全面形":
            fo, pcd, n, h, ft = flange(v["dn"], v["cls"])
            c = [pcd]
            d.append(note((pcd / 2 * math.cos(math.pi / n), pcd / 2 * math.sin(math.pi / n)), f"{n}×φ{h:g} PCD {pcd:g}", at=(g * .62, g * .55)))
        s = [dia(0, i, None, side="left"), dia(v["t"], g, None, side="right", level=2), lin((0, -g / 2), (v["t"], -g / 2), "t", side="bottom")]
        if v["form"] == "うず巻形":
            s += [dia(0, a, None, side="left", level=2), dia(v["t"], b, None, side="right")]
        return [View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, circles=c, dims=d, axis=[((-g / 2, 0), (g / 2, 0)), ((0, -g / 2), (0, g / 2))]),
                View("side", "断面 A-A", (0, 1, 0), (0, 0, 1), section=(0, 0, 0), dims=s, axis=[((-6, 0), (v["t"] + 6, 0))])]


BOLT = {15: 12, 19: 16, 23: 20, 25: 22, 27: 24, 33: 30}
AF = {12: 18, 16: 24, 20: 30, 22: 32, 24: 36, 30: 46}


@register
class BoltSet(_Acc):
    type, name, category, material, color = "boltset", "フランジボルト・ナット", "配管", "SCM435(ボルト)", "#5b6470"
    params = (P_DN, P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=CLS), P("cls2", "相手側クラス", "10K", kind="choice", choices=CLS), P("tg", "はさみ厚さ（ガスケット等）", 4.5, 0, 200))
    note_lines = ("六角ボルト JIS B 1180、六角ナット JIS B 1181", "締付は対角順に 3 回以上に分けて行う", "1 組はボルト・ナット全数を示す")

    @classmethod
    def spec_(cls, v):
        """(PCD, 本数, ねじの呼び, 締結厚さ, 呼び長さ)"""
        a, b = flange(v["dn"], v["cls"]), flange(v["dn"], v["cls2"])
        d = BOLT.get(int(a[3]), max(k for k in AF if k < a[3]))
        grip = a[4] + b[4] + v["tg"]
        return a[1], a[2], d, grip, math.ceil((grip + 1.15 * d) / 5) * 5

    @classmethod
    def check(cls, v):
        a, b = flange(v["dn"], v["cls"]), flange(v["dn"], v["cls2"])
        if a[1:3] != b[1:3]:
            raise ValueError(f"{v['cls']} と {v['cls2']} はボルト穴の位置が合いません")

    @classmethod
    def build(cls, v):
        """z=0 が片側フランジ（cls）の座面側。ガスケット面は z=0〜tg、ボルト頭は -cls 側"""
        pcd, n, d, grip, L = cls.spec_(v)
        z0 = -flange(v["dn"], v["cls"])[4]
        one = merge([hexa(AF[d], .64 * d, (0, 0, z0 - .64 * d), (0, 0, 1)), cyl(d / 2, L + .1, z0 - .1), hexa(AF[d], .8 * d, (0, 0, z0 + grip), (0, 0, 1))]).val()
        return group([one.moved(cq.Location(cq.Vector(pcd / 2 * math.cos(a), pcd / 2 * math.sin(a), 0))) for a in (2 * math.pi * (i + .5) / n for i in range(n))])

    @classmethod
    def notes(cls, v):
        pcd, n, d, grip, L = cls.spec_(v)
        return (f"六角ボルト M{d}×{L} … {n} 本、六角ナット M{d} … {n} 個", f"締結厚さ {grip:g} mm", *cls.note_lines)

    @classmethod
    def views(cls, v):
        pcd, n, d, grip, L = cls.spec_(v)
        z0 = -flange(v["dn"], v["cls"])[4]
        a = math.pi / n
        R = pcd / 2 + AF[d]
        return [View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, circles=[pcd], dims=[note((pcd / 2 * math.cos(a), pcd / 2 * math.sin(a)), f"{n}×M{d}×{L}", at=(R * 1.2, R * .8)), lin((-pcd / 2, 0), (pcd / 2, 0), None, side="bottom", ref=-R, text=f"PCD {pcd:g}")], axis=[((-R, 0), (R, 0)), ((0, -R), (0, R))]),
                View("side", "右側面図", (1, 0, 0), (0, 0, -1), hidden=False, dims=[lin((-z0 - grip, 0), (-z0, 0), None, side="bottom", ref=-R), lin((-z0 - L, 0), (-z0, 0), None, side="bottom", ref=-R, level=2)], axis=[((-z0 - L - 10, 0), (-z0 + 20, 0))])]


FF = {"仕切弁": {50: 178, 65: 190, 80: 203, 100: 229, 125: 254, 150: 267, 200: 292, 250: 330, 300: 356}, "玉形弁": {15: 108, 20: 117, 25: 127, 32: 140, 40: 165, 50: 203, 65: 216, 80: 241, 100: 292, 125: 356, 150: 406, 200: 495},
      "ボール弁": {15: 108, 20: 117, 25: 127, 32: 140, 40: 165, 50: 178, 65: 190, 80: 203, 100: 229, 125: 356, 150: 394, 200: 457}, "逆止弁": {15: 108, 20: 117, 25: 127, 40: 165, 50: 203, 65: 216, 80: 241, 100: 292, 125: 330, 150: 356, 200: 495, 250: 622},
      "バタフライ弁": {50: 43, 65: 46, 80: 46, 100: 52, 125: 56, 150: 56, 200: 60, 250: 68, 300: 78, 350: 78, 400: 102}}


def face_to_face(form, dn):
    t = FF[form]
    return t[dn] if dn in t else (t[max(k for k in t if k <= dn)] * dn / max(k for k in t if k <= dn) if dn > min(t) else t[min(t)])


@register
class Valve(_Acc):
    """流れは +Z、弁棒は +X"""
    type, name, category, material, color = "valve", "弁", "配管", "SCPH2", "#4f7f9f"
    params = (P_DN, P("form", "形式", "玉形弁", kind="choice", choices=tuple(FF)), P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=CLS), P("ff", "面間寸法", 0.0, 0, 1600, tip="0 で形式と呼び径から決める"),
              P("act", "操作", "手動", kind="choice", choices=("手動", "空気作動")))
    note_lines = ("面間寸法 JIS B 2002 の代表値", "外形は概略。メーカー承認図で確認のこと", "流れ方向は本体矢印による")

    @classmethod
    def ff(cls, v):
        return v["ff"] or face_to_face(v["form"], v["dn"])

    @classmethod
    def height(cls, v):
        d = v["dn"]
        return {"仕切弁": 3.6 * d + 130, "玉形弁": 2.5 * d + 120, "ボール弁": 1.2 * d + 55, "逆止弁": 1.0 * d + 45, "バタフライ弁": 1.05 * d + 125}[v["form"]] + (90 + .5 * d if v["act"] == "空気作動" and v["form"] != "逆止弁" else 0)

    @classmethod
    def build(cls, v):
        d, F, H, f = v["dn"], cls.ff(v), cls.height(v), v["form"]
        od, tp, _ = PIPE[d]
        X = (1, 0, 0)
        c = (0, 0, F / 2)
        if f == "バタフライ弁":
            fo, pcd, n, h, ft = flange(d, v["cls"])
            g = pcd - h
            # 弁棒は、両側の通しボルトの間に収まる太さにする
            S = [cyl(g / 2, F), cyl_dir(max(10, min(d * .11, pcd / 2 * math.sin(math.pi / n) - h / 2 - 1)), g / 2 + 70, c, X), cyl_dir(max(14, d * .15), 16, (g / 2 + 55, 0, F / 2), X)]
            w = merge(S).cut(cyl(d / 2, F + 2, -1)).union(cyl(d / 2 - .5, max(6, d * .06), F / 2 - max(3, d * .03)))
            top = g / 2 + 71
        else:
            rb = d * .62 + 10
            S = [cyl(od / 2 + 3, F), flange_at((0, 0, 0), (0, 0, 1), d, v["cls"], False), flange_at((0, 0, F), (0, 0, -1), d, v["cls"], False)]
            if f == "ボール弁":
                S += [cyl(rb, min(F * .62, 2.1 * rb), F / 2 - min(F * .31, 1.05 * rb))]
                top = rb + 14
                S += [cyl_dir(d * .22 + 8, top, c, X)]
            else:
                S += [cq.Workplane().add(cq.Solid.makeSphere(min(rb, F * .46), vec(c), vec((0, 0, 1)), -90, 90, 360)).union(cyl_dir(rb * .72, rb * 1.18, c, X))]
                bt = rb * 1.18
                n = 8 if d >= 65 else 4
                rn = min(rb * 1.08, max(F / 2 - flange(d, v["cls"])[4] - 1.2 * BOLT.get(int(flange(d, v["cls"])[3]), 16) - 12, rb * .8))      # フランジのナットを避ける
                S += [cyl_dir(rn, d * .09 + 10, (bt, 0, F / 2), X), cyl_dir(rn, d * .08 + 8, (bt + d * .09 + 9.9, 0, F / 2), X)]
                top = bt + d * .17 + 17
                for i in range(n):
                    a = 2 * math.pi * (i + .5) / n
                    S.append(hexa(max(13, d * .13), max(7, d * .06), (top - 1, rn * .85 * math.cos(a), F / 2 + rn * .85 * math.sin(a)), X))
                if f != "逆止弁":
                    S += [cyl_dir(rb * .42, max(H - top, 40) * (.42 if f == "仕切弁" else .38), (top - 1, 0, F / 2), X)]
            w = merge(S).cut(cyl(od / 2 - tp, F + 2, -1))
        if f != "逆止弁":
            L = max(H - top, 25)
            q = [cyl_dir(max(5, d * .07), L + 1, (top - 1, 0, F / 2), X)]
            if v["act"] == "空気作動":
                R = .9 * d + 45
                q += [cyl_dir(R, 26, (H - 60, 0, F / 2), X), cyl_dir(R * .82, 62, (H - 78, 0, F / 2), X), cyl_dir(d * .12 + 12, H - 60 - top + 2, (top - 1, 0, F / 2), X)]
            elif f in ("ボール弁", "バタフライ弁"):
                Lh = 1.5 * d + 90
                q += [box(9, 26, Lh, x=H - 6, z=F / 2 - 16), cyl_dir(12, 16, (H - 14, 0, F / 2), X)]
            else:                                                        # 丸ハンドル
                R = .62 * d + 42
                ring = cq.Workplane().add(cq.Solid.makeTorus(R, 7 + d * .02, vec((H - 14, 0, F / 2)), vec(X)))
                q += [ring, cyl_dir(14, 20, (H - 24, 0, F / 2), X)] + [cyl_dir(5, R, (H - 14, 0, F / 2), (0, math.cos(a), math.sin(a))) for a in (0, 2 * math.pi / 3, 4 * math.pi / 3)]
            w = merge([w] + q)
        return w

    @classmethod
    def views(cls, v):
        F = cls.ff(v)
        fo = flange(v["dn"], v["cls"])[0]
        bb = build_shape(cls.type, v).BoundingBox()
        H = bb.xmax
        return [View("front", "正面図", (0, 1, 0), (0, 0, 1), hidden=False, dims=[lin((0, 0), (F, 0), "ff", side="bottom", ref=bb.xmin, text=f"{F:g}"), lin((bb.zmax, 0), (bb.zmax, H), None, side="right"),
                     note((F / 2, H * .3), f"{v['form']} {v['dn']}A {v['cls']}", at=(-F * .3, H * 1.1), key="form")], axis=[((-15, 0), (F + 15, 0)), ((F / 2, bb.xmin - 10), (F / 2, H + 10))]),
                View("top", "平面図", (1, 0, 0), (0, 0, 1), hidden=False, dims=[lin((0, -bb.ymax), (0, -bb.ymin), None, side="left")], axis=[((-15, 0), (F + 15, 0))]),
                View("side", "右側面図", (0, 0, 1), (0, -1, 0), hidden=False, dims=[lin((-fo / 2, 0), (fo / 2, 0), None, side="bottom", ref=bb.xmin, text=f"φ{fo:g}")] if v["form"] != "バタフライ弁" else [], axis=[((-fo / 2 - 8, 0), (fo / 2 + 8, 0)), ((0, bb.xmin - 10), (0, H + 10))])]


@register
class SafetyValve(_Acc):
    """入口は z=0 の下向きフランジ面、出口は +X"""
    type, name, category, material, color = "relief", "安全弁", "配管", "SCPH2", "#b5534b"
    params = (P("dn", "入口呼び径", 40, 15, 200, "A", kind="choice", choices=tuple(k for k in DNS if k <= 200)), P("dn2", "出口呼び径", 50, 15, 300, "A", kind="choice", choices=tuple(k for k in DNS if k <= 300)), P("cls", "入口クラス", "20K", kind="choice", choices=CLS),
              P("a", "入口面〜出口中心", 105.0, 60, 400), P("b", "軸心〜出口面", 115.0, 60, 400), P("H", "全高", 420.0, 150, 1400), P("lever", "レバー", "あり", kind="choice", choices=("あり", "なし")))
    note_lines = ("吹出し圧力・吹出し量は仕様書による", "外形は概略。メーカー承認図で確認のこと", "出口管は安全な場所へ導くこと")

    @classmethod
    def build(cls, v):
        d, a, b, H = v["dn"], v["a"], v["b"], v["H"]
        o1, o2 = PIPE[d][0], PIPE[v["dn2"]][0]
        rb = max(o1, o2) * .62 + 6
        z1 = a + rb * .95
        bn = max(rb * .62, 20)
        S = [cyl(o1 / 2 + 4, a), flange_at((0, 0, 0), (0, 0, 1), d, v["cls"], False), cyl(rb, 1.9 * rb, a - .95 * rb), cyl_dir(o2 / 2 + 3, b, (0, 0, a), (1, 0, 0)), flange_at((b, 0, a), (-1, 0, 0), v["dn2"], "10K", False),
             cyl(rb * 1.12, 26, z1 - 13), cyl(bn, max(H - z1 - 50, 20), z1), cyl(bn * .72, H - z1, z1)]
        S += [hexa(16, 9, (rb * .98 * math.cos(t), rb * .98 * math.sin(t), z1 + 12), (0, 0, 1)) for t in (math.pi / 4 * k for k in (1, 3, 5, 7))]
        if v["lever"] == "あり":
            S += [box(bn * 2.6, 12, 16, x=-bn * 1.3, z=H - 40), box(12, 12, 90, x=-bn * 2.5, z=H - 114)]
        return merge(S).cut(cyl(o1 / 2 - 4, a, -1)).cut(cyl_dir(o2 / 2 - 4, b + 1, (0, 0, a), (1, 0, 0)))

    @classmethod
    def views(cls, v):
        bb = build_shape(cls.type, v).BoundingBox()
        w = three_views(bb, front=[lin((bb.xmin, 0), (bb.xmin, v["a"]), "a", side="left"), lin((0, 0), (v["b"], 0), "b", side="bottom"), note((v["b"] - 5, v["a"] + 20), f"出口 {v['dn2']}A 10K", at=(v["b"] * 1.2, v["a"] * 1.9), key="dn2"), note((0, 5), f"入口 {v['dn']}A {v['cls']}", at=(bb.xmin * 1.2, -40), key="dn")],
                        axis={"front": [((0, -15), (0, v["H"] + 15)), ((0, v["a"]), (v["b"] + 15, v["a"]))], "top": [((bb.xmin, 0), (v["b"] + 15, 0))], "side": [((0, -15), (0, v["H"] + 15))]})
        return w


@register
class Bellows(_Acc):
    type, name, category, material, color = "bellows", "伸縮継手", "配管", "SUS304", "#c3cad0"
    params = (P("dn", "呼び径", 150, 25, 600, "A", kind="choice", choices=tuple(k for k in DNS if k >= 25)), P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=CLS), P("L", "面間寸法", 220.0, 80, 900), P("nc", "山数", 6, 2, 24, "山", kind="int", snap="int"))
    note_lines = ("ベローズの板厚・層数はメーカー設計による", "配管のねじれを与えないこと", "据付時に輸送用ボルトを外すこと")

    @classmethod
    def build(cls, v):
        od, _, _ = PIPE[v["dn"]]
        ft = flange(v["dn"], v["cls"])[4]
        L, n, r = v["L"], v["nc"], od / 2
        h = min(14 + .05 * od, 40)
        z0, z1 = ft + 12, L - ft - 12
        if z1 - z0 < 8 * n:
            raise ValueError("山数が多く、面間に入りません")
        p = (z1 - z0) / n
        pt = [(r - 1.5, 0), (r - 1.5, L), (r + 1, L), (r + 1, z1)]
        for i in range(n):
            z = z1 - i * p
            pt += [(r + h, z - p * .2), (r + h, z - p * .5), (r + 1, z - p * .7), (r + 1, z - p)]
        w = cq.Workplane("XZ").polyline(pt + [(r + 1, 0)]).close().revolve(360, (0, 0, 0), (0, 1, 0))
        return w.union(flange_at((0, 0, 0), (0, 0, 1), v["dn"], v["cls"]).union(flange_at((0, 0, L), (0, 0, -1), v["dn"], v["cls"])).cut(cyl(r - 1, L + 2, -1)))

    @classmethod
    def views(cls, v):
        R = flange(v["dn"], v["cls"])[0] / 2
        return [View("front", "正面図", (0, -1, 0), (0, 0, 1), hidden=False, dims=[lin((0, 0), (v["L"], 0), "L", side="bottom", ref=-R), dia(v["L"], 2 * R, None, side="right"), note((v["L"] / 2, R * .7), f"{v['nc']} 山", at=(v["L"] * .7, R * 1.4), key="nc")], axis=[((-10, 0), (v["L"] + 10, 0))]),
                View("side", "右側面図", (0, 0, 1), (0, 1, 0), hidden=False, circles=[flange(v["dn"], v["cls"])[1]], axis=[((-R, 0), (R, 0)), ((0, -R), (0, R))])]


@register
class SuctionFilter(_Acc):
    """接続フランジ面 z=0、+Z へ伸びる"""
    type, name, category, material, color = "filter", "吸込フィルタ・サイレンサ", "配管", "SS400", "#8d99a3"
    params = (P("dn", "呼び径", 150, 25, 600, "A", kind="choice", choices=tuple(k for k in DNS if k >= 25)), P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=CLS), P("D", "胴径", 380.0, 100, 1800), P("H", "胴長さ", 380.0, 100, 2500), P("h", "フランジ〜胴", 90.0, 40, 500))
    note_lines = ("エレメント交換スペースを確保すること", "外形は概略。メーカー図で確認のこと")

    @classmethod
    def build(cls, v):
        od, t, _ = PIPE[v["dn"]]
        R, H, h = v["D"] / 2, v["H"], v["h"]
        S = [cyl(od / 2, h + 5), flange_at((0, 0, 0), (0, 0, 1), v["dn"], v["cls"]), cyl(R, 14, h), cyl(R * .9, H - 26, h + 13), cyl(R, 14, h + H - 14), cyl(R * .3, 26, h + H - 1), cyl(14, 44, h + H)]
        n = 20
        S += [box(6, 6, H - 26, x=R * .925 * math.cos(a), y=R * .925 * math.sin(a), z=h + 13) for a in (2 * math.pi * k / n for k in range(n))]
        return merge(S).cut(cyl(od / 2 - t, h + H * .85, -1))

    @classmethod
    def views(cls, v):
        bb = build_shape(cls.type, v).BoundingBox()
        return three_views(bb, front=[lin((bb.xmax, 0), (bb.xmax, v["h"]), "h", side="right"), lin((bb.xmax, v["h"]), (bb.xmax, v["h"] + v["H"]), "H", side="right"), note((PIPE[v["dn"]][0] / 2, 6), f"{v['dn']}A {v['cls']}", at=(v["D"] * .55, -v["D"] * .15), key="dn")], axis={"front": [((0, -10), (0, bb.zmax + 10))], "top": [((bb.xmin, 0), (bb.xmax, 0)), ((0, bb.ymin), (0, bb.ymax))], "side": [((0, -10), (0, bb.zmax + 10))]})


@register
class PipeSupport(_Acc):
    """管中心が原点、管軸は X、床は z=-H"""
    type, name, category, material, color = "support", "配管サポート", "配管", "SS400", "#4d5b66"
    params = (P_DN, P("H", "管中心高さ", 500.0, 60, 4000), P("B", "ベース幅", 160.0, 60, 600))
    note_lines = ("Uボルトは締めすぎず、熱伸びを拘束しないこと", "ベースはすみ肉溶接 脚長 6")

    @classmethod
    def build(cls, v):
        od = PIPE[v["dn"]][0]
        r, H, B = od / 2, v["H"], v["B"]
        s = max(50, min(100, od * .7))
        zt = -r - 8
        w = max(od + 60, B * .8)
        S = [box(B, B, 9, z=-H), box(s, 6, H + zt, z=-H), box(6, s, H + zt, z=-H), box(s + 10, w, 8, z=zt)]
        d = 10 if od < 120 else 12
        u = cq.Workplane("YZ").center(0, 0).moveTo(-(r + d / 2 + 1), zt - 14).lineTo(-(r + d / 2 + 1), 0).threePointArc((0, r + d / 2 + 1), (r + d / 2 + 1, 0)).lineTo(r + d / 2 + 1, zt - 14)
        ub = cq.Workplane(cq.Plane(origin=(0, -(r + d / 2 + 1), zt - 14), xDir=(1, 0, 0), normal=(0, 0, 1))).circle(d / 2).sweep(u)
        S += [ub] + [hexa(1.6 * d, .8 * d, (0, sy * (r + d / 2 + 1), zt - .8 * d), (0, 0, 1)) for sy in (-1, 1)]
        return merge(S)

    @classmethod
    def views(cls, v):
        bb = build_shape(cls.type, v).BoundingBox()
        r = PIPE[v["dn"]][0] / 2
        return three_views(bb, side=[lin((bb.ymax, -v["H"]), (bb.ymax, 0), "H", side="right"), note((r * .7, r * .7), f"{v['dn']}A 用 Uボルト", at=(bb.ymax * 1.2, r * 2), key="dn")], axis={"side": [((-r - 15, 0), (r + 15, 0))]})


@register
class Bundle(_Acc):
    """伝熱管束。z=0 が左側管板の内面。熱交換器の胴の中に入る"""
    type, name, category, material, color, poly = "bundle", "伝熱管束", "静機器", "STPG370", "#c79a5b", True
    params = (P("Di", "胴内径", 260.0, 60, 2000), P("L", "伝熱管長さ(管板内面間)", 1100.0, 200, 6000), P("do", "伝熱管外径", 19.0, 8, 51), P("ti", "伝熱管厚さ", 1.6, .5, 6), P("nt", "伝熱管本数", 60, 3, 2000, "本", kind="int", snap="int"), P("pt", "管ピッチ比", 1.25, 1.15, 2, "-"),
              P("nb", "邪魔板枚数", 5, 0, 60, "枚", "邪魔板", kind="int", snap="int"), P("cut", "邪魔板 切欠き率", 25.0, 15, 45, "%", "邪魔板"), P("tb", "邪魔板 板厚", 6.0, 2, 30, group="邪魔板", snap="plate"))

    @classmethod
    def layout(cls, v):
        """正三角形配列で中心から近い順に nt 本"""
        return cls._layout(v["do"] * v["pt"], v["Di"] / 2 - v["do"] / 2 - 3)

    @staticmethod
    @lru_cache(256)
    def _layout(p, R):
        q = []
        n = int(R / p * 1.2) + 2
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                x, y = p * (i + .5 * (j % 2)), p * j * math.sqrt(3) / 2
                if math.hypot(x, y) <= R:
                    q.append((round(math.hypot(x, y), 3), round(math.atan2(y, x), 4), x, y))
        return [a[2:] for a in sorted(q)]

    @classmethod
    def check(cls, v):
        n = len(cls.layout(v))
        if v["nt"] > n:
            raise ValueError(f"この管径・ピッチでは {n} 本までしか入りません")

    @classmethod
    def build(cls, v):
        q = cls.layout(v)[:v["nt"]]
        r, L, R = v["do"] / 2, v["L"], v["Di"] / 2 - 1.5
        S = [cq.Workplane().pushPoints(q).circle(r).extrude(L)]
        if v["nb"]:
            pit = L / (v["nb"] + 1)
            h = 2 * R * v["cut"] / 100
            for i in range(v["nb"]):
                s = 1 if i % 2 else -1
                b = cyl(R, v["tb"], pit * (i + 1) - v["tb"] / 2).cut(box(2 * R + 2, h, v["tb"] + 4, y=s * (R - h / 2 + .01), z=pit * (i + 1) - v["tb"] / 2 - 2))
                S.append(b.cut(cq.Workplane().workplane(offset=pit * (i + 1) - v["tb"]).pushPoints(q).circle(r + .3).extrude(2 * v["tb"])))
        return group(S)

    @classmethod
    def mass_factor(cls, v):
        return 1 - (1 - 2 * v["ti"] / v["do"]) ** 2

    @classmethod
    def notes(cls, v):
        a = math.pi * v["do"] * v["L"] * v["nt"] * 1e-6
        return (f"伝熱管 φ{v['do']:g}×t{v['ti']:g}×{v['nt']} 本、正三角形配列 ピッチ {v['do'] * v['pt']:.1f}", f"伝熱面積（外面・裸管）{a:.1f} m²", f"邪魔板 {v['nb']} 枚、切欠き {v['cut']:g}%", "管は中実で表示。質量は管厚から計算した概略値", "管端は拡管＋シール溶接")

    @classmethod
    def views(cls, v):
        L, R = v["L"], v["Di"] / 2 - 1.5
        p = L / (v["nb"] + 1)
        d = [lin((0, 0), (L, 0), "L", side="bottom", ref=-R, level=2)]
        if v["nb"]:
            d.append(lin((0, 0), (p, 0), "nb", side="bottom", ref=-R, text=f"{p:.0f}×{v['nb'] + 1}"))
        return [View("front", "正面図", (-1, 0, 0), (0, 0, 1), hidden=False, dims=d, axis=[((-10, 0), (L + 10, 0))]),
                View("side", "右側面図（管配列）", (0, 0, 1), (1, 0, 0), hidden=False, dims=[lin((-R, 0), (R, 0), None, side="bottom", ref=-R, text=f"φ{2 * R:g}"), note((R * .5, R * .6), f"{v['nt']}×φ{v['do']:g}", at=(R * 1.2, R * 1.1), key="nt")], axis=[((-R - 8, 0), (R + 8, 0)), ((0, -R - 8), (0, R + 8))]),
                View("top", "平面図", (0, 1, 0), (0, 0, 1), hidden=False, axis=[((-10, 0), (L + 10, 0))])]


@register
class Studs(_Acc):
    """円周上のスタッドボルト・両ナット。z=0 が締結部の片面、+Z へ grip"""
    type, name, category, material, color = "studs", "スタッドボルト・ナット", "静機器", "SCM435(ボルト)", "#5b6470"
    params = (P("pcd", "ボルト中心円径", 312.0, 30, 4000), P("n", "本数", 12, 2, 80, "本", kind="int", snap="int"), P("d", "ねじの呼び", 20, kind="choice", choices=(12, 16, 20, 22, 24, 30)), P("grip", "締結厚さ", 70.0, 5, 800),
              P("two", "ナット", "両側", kind="choice", choices=("両側", "片側")), P("ph", "位相", .5, 0, 1, "ピッチ"))
    note_lines = ("スタッドボルト JIS B 1173、六角ナット JIS B 1181", "締付は対角順に 3 回以上に分け、規定トルクで行う")

    @classmethod
    def build(cls, v):
        d, g = v["d"], v["grip"]
        S = [cyl(d / 2, g + 1.1 * d + (1.1 * d if v["two"] == "両側" else 0), -1.1 * d if v["two"] == "両側" else 0), hexa(AF[d], .8 * d, (0, 0, g), (0, 0, 1))]
        if v["two"] == "両側":
            S.append(hexa(AF[d], .8 * d, (0, 0, -.8 * d), (0, 0, 1)))
        one = merge(S).val()
        return group([one.moved(cq.Location(cq.Vector(v["pcd"] / 2 * math.cos(a), v["pcd"] / 2 * math.sin(a), 0))) for a in (2 * math.pi * (i + v["ph"]) / v["n"] for i in range(v["n"]))])

    @classmethod
    def notes(cls, v):
        return (f"M{v['d']} スタッドボルト {v['n']} 本、六角ナット {v['n'] * (2 if v['two'] == '両側' else 1)} 個", *cls.note_lines)

    @classmethod
    def views(cls, v):
        R = v["pcd"] / 2 + AF[v["d"]]
        z0, z1 = (-1.1 * v["d"] if v["two"] == "両側" else 0), v["grip"] + 1.1 * v["d"]
        a = 2 * math.pi * v["ph"] / v["n"]
        return [View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, circles=[v["pcd"]], dims=[note((v["pcd"] / 2 * math.cos(a), v["pcd"] / 2 * math.sin(a)), f"{v['n']}×M{v['d']}", at=(R * 1.2, R * .8), key="n"), lin((-v["pcd"] / 2, 0), (v["pcd"] / 2, 0), "pcd", side="bottom", ref=-R)], axis=[((-R, 0), (R, 0)), ((0, -R), (0, R))]),
                View("side", "右側面図", (1, 0, 0), (0, 0, -1), hidden=False, dims=[lin((-v["grip"], 0), (0, 0), "grip", side="bottom", ref=-R), lin((-z1, 0), (-z0, 0), None, side="bottom", ref=-R, level=2)], axis=[((-z1 - 8, 0), (-z0 + 8, 0))])]


@register
class Tee(_Acc):
    """流れは +Z（0〜L）、枝管は中央から +X"""
    type, name, category, material, color = "tee", "枝管付き短管（ティー）", "配管", "STPG370", "#a9b7c0"
    params = (P_DN, P("dn2", "枝管 呼び径", 40, 15, 600, "A", kind="choice", choices=DNS), P("cls", "主管 フランジ", "20K", kind="choice", choices=CLS), P("cls2", "枝管 フランジ", "20K", kind="choice", choices=CLS),
              P("L", "面間寸法", 260.0, 60, 2000), P("h", "軸心〜枝管フランジ面", 150.0, 40, 1000))
    note_lines = ("フランジ JIS B 2220", "枝管の付け根は完全溶込み溶接", "突合せ溶接部の非破壊試験は適用規格による")

    @classmethod
    def check(cls, v):
        f1, f2 = flange(v["dn"], v["cls"]), flange(v["dn2"], v["cls2"])
        if v["dn2"] > v["dn"]:
            raise ValueError("枝管は主管以下の呼び径にしてください")
        if v["L"] < f2[0] * .5 + 2 * f1[4] + 60:
            raise ValueError("面間が短く、枝管が入りません")
        if v["h"] < f1[0] / 2 + f2[4] + 8:
            raise ValueError(f"枝管が短く、フランジどうしが当たります（{f1[0] / 2 + f2[4] + 8:.0f} mm 以上）")

    @classmethod
    def build(cls, v):
        a, b = PIPE[v["dn"]], PIPE[v["dn2"]]
        c = (0, 0, v["L"] / 2)
        S = [cyl(a[0] / 2, v["L"]), cyl_dir(b[0] / 2, v["h"], c, (1, 0, 0)), cyl_dir(b[0] / 2 + 6, a[0] / 2 + 5, c, (1, 0, 0)), flange_at((0, 0, 0), (0, 0, 1), v["dn"], v["cls"]), flange_at((0, 0, v["L"]), (0, 0, -1), v["dn"], v["cls"]), flange_at((v["h"], 0, v["L"] / 2), (-1, 0, 0), v["dn2"], v["cls2"])]
        return merge(S).cut(cyl(a[0] / 2 - a[1], v["L"] + 2, -1)).cut(cyl_dir(b[0] / 2 - b[1], v["h"] + 1, c, (1, 0, 0)))

    @classmethod
    def views(cls, v):
        L, h, r = v["L"], v["h"], flange(v["dn"], v["cls"])[0] / 2
        return [View("front", "正面図", (0, 1, 0), (0, 0, 1), hidden=False, dims=[lin((0, -r), (L, -r), "L", side="bottom"), lin((0, 0), (L / 2, 0), None, side="bottom", ref=-r, level=2), lin((L, 0), (L, h), "h", side="right"), note((L * .2, 0), f"{v['dn']}A {v['cls']}", at=(-L * .4, h * .8), key="dn"), note((L / 2, h - 5), f"{v['dn2']}A {v['cls2']}", at=(L * .9, h * 1.35), key="dn2")], axis=[((-10, 0), (L + 10, 0)), ((L / 2, -r - 8), (L / 2, h + 10))]),
                View("top", "平面図", (1, 0, 0), (0, 0, 1), hidden=False, axis=[((-10, 0), (L + 10, 0))]),
                View("side", "右側面図", (0, 0, 1), (0, -1, 0), hidden=False, circles=[flange(v["dn"], v["cls"])[1]], axis=[((-r - 8, 0), (r + 8, 0)), ((0, -r - 8), (0, h + 10))])]


@register
class Bottle(_Acc):
    """横置きの脈動防止容器。原点は下側ノズルのフランジ面、胴は +Z 側で軸は X。もう一方のノズルは上"""
    type, name, category, material, color = "bottle", "脈動防止容器", "静機器", "SGV480", "#7f9c94"
    params = (P("Di", "内径", 300.0, 60, 2000), P("t", "胴板厚", 9.0, 3, 80, snap="plate"), P("TL", "胴長さ(TL-TL)", 520.0, 100, 6000), P("dn1", "下側ノズル 呼び径", 125, 15, 600, "A", "ノズル", kind="choice", choices=DNS), P("dn2", "上側ノズル 呼び径", 125, 15, 600, "A", "ノズル", kind="choice", choices=DNS),
              P("cls", "フランジ圧力クラス", "10K", kind="choice", choices=CLS, group="ノズル"), P("proj", "ノズル突出し", 110.0, 40, 600, group="ノズル"), P("x2", "上側ノズルのずれ", 0.0, -4000, 4000, group="ノズル"))
    note_lines = ("溶接後 放射線透過試験（適用規格による）", "耐圧試験は設計圧力の 1.5 倍", "内部のバッフル・オリフィスは脈動解析の結果による", "フランジ JIS B 2220")

    @classmethod
    def zc(cls, v):
        return v["proj"] + v["Di"] / 2 + v["t"]

    @classmethod
    def check(cls, v):
        if abs(v["x2"]) + PIPE[v["dn2"]][0] / 2 + 20 > v["TL"] / 2:
            raise ValueError("上側ノズルが胴から外れています")
        if max(PIPE[v["dn1"]][0], PIPE[v["dn2"]][0]) > v["Di"] * .75:
            raise ValueError("ノズル径が胴内径に対して大きすぎます")

    @classmethod
    def build(cls, v):
        ri, t, z, a = v["Di"] / 2, v["t"], cls.zc(v), v["TL"] / 2

        def body(r, k):                                                  # 2:1 半だ円鏡板付きの胴
            n = 14
            pt = [(a + (r - ri + ri / 2 if k else ri / 2) * math.sin(u), r * math.cos(u)) for u in np.linspace(0, math.pi / 2, n)]
            pt[-1] = (pt[-1][0], 0)
            q = cq.Workplane("XZ", origin=(0, 0, z)).moveTo(-a, r).lineTo(*pt[0]).spline(pt[1:], includeCurrent=True).lineTo(-pt[-1][0], 0).spline([(-x, y) for x, y in pt[::-1][1:]], includeCurrent=True).close()
            return q.revolve(360, (0, 0, 0), (1, 0, 0))
        w = body(ri + t, True)
        top = 2 * z
        for dn, x, zf, d in ((v["dn1"], 0, 0, 1), (v["dn2"], v["x2"], top, -1)):
            r = PIPE[dn][0] / 2
            w = w.union(cyl(r, z, 0 if d > 0 else z, x=x)).union(cyl(r * 1.6, 8 + t, v["proj"] - 6 if d > 0 else top - v["proj"] - 2 - t, x=x)).union(flange_at((x, 0, zf), (0, 0, d), dn, v["cls"]))
        w = w.cut(body(ri, False))
        for dn, x, z0 in ((v["dn1"], 0, -1), (v["dn2"], v["x2"], z)):
            w = w.cut(cyl(PIPE[dn][0] / 2 - PIPE[dn][1], z + 1, z0, x=x))
        return w

    @classmethod
    def views(cls, v):
        z, a, ro = cls.zc(v), v["TL"] / 2, v["Di"] / 2 + v["t"]
        e = a + v["Di"] / 4 + v["t"]
        cl = [((-e - 12, z), (e + 12, z)), ((0, -8), (0, z)), ((v["x2"], z), (v["x2"], 2 * z + 8))]
        return [View("front", "正面図", (0, -1, 0), (1, 0, 0), hidden=False, dims=[lin((-a, z - ro), (a, z - ro), "TL", side="bottom", ref=0), lin((-e, z), (e, z), None, side="bottom", ref=0, level=2), lin((e, 0), (e, z), None, side="right"), lin((e, 0), (e, 2 * z), None, side="right", level=2), note((0, 5), f"{v['dn1']}A {v['cls']}", at=(-e, z * .2), key="dn1"), note((v["x2"], 2 * z - 5), f"{v['dn2']}A {v['cls']}", at=(e * .8, 2.15 * z), key="dn2")], axis=cl),
                View("sec", "断面 A-A", (0, -1, 0), (1, 0, 0), section=(0, 0, 0), dims=[lin((a * .8, z - ro + v["t"]), (a * .8, z + ro - v["t"]), "Di", side="right", ref=e, text=f"φ{v['Di']:g}"), note((-a * .7, z + ro), f"t{v['t']:g}", at=(-e, 2 * z), key="t")], axis=cl),
                View("top", "平面図", (0, 0, 1), (1, 0, 0), hidden=False, axis=[((-e - 12, 0), (e + 12, 0))]),
                View("side", "右側面図", (1, 0, 0), (0, 1, 0), hidden=False, dims=[lin((-ro, z), (ro, z), None, side="bottom", ref=0, text=f"φ{2 * ro:g}")], axis=[((0, -8), (0, 2 * z + 8)), ((-ro - 8, z), (ro + 8, z))])]

    @classmethod
    def load_cases(cls, v, op):
        p = max(op.get("pd", 1.0) - .1013, .01)
        z, ri, a = cls.zc(v), v["Di"] / 2, v["TL"] / 2
        r1 = PIPE[v["dn1"]][0] / 2 - PIPE[v["dn1"]][1]
        r2 = PIPE[v["dn2"]][0] / 2 - PIPE[v["dn2"]][1]

        def inner(c, n):
            r = np.hypot(c[:, 1], c[:, 2] - z)
            ex = np.maximum(np.abs(c[:, 0]) - a, 0)
            b = np.hypot(r / ri, ex / (ri / 2))
            q1 = (np.abs(np.hypot(c[:, 0], c[:, 1]) - r1) < 1) & (c[:, 2] < z)
            q2 = (np.abs(np.hypot(c[:, 0] - v["x2"], c[:, 1]) - r2) < 1) & (c[:, 2] > z)
            return (np.abs(b - 1) < .012) | q1 | q2
        f = Group("下側ノズル面", lambda c, n: (c[:, 2] < .5) & (n[:, 2] < -.9))
        g = Group("上側ノズル面", lambda c, n: (c[:, 2] > 2 * z - .5) & (n[:, 2] > .9))
        return [LoadCase("設計圧力", fixed=[(f, "xyz")], pressure=[(Group("内面", inner), p)], force=[(g, (0, 0, p * math.pi * r2 ** 2))], gravity=(0, 0, -9.81), note=f"内圧 {p:.2f} MPaG、上側ノズルの圧力推力")]
