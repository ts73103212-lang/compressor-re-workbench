"""静機器: 圧力容器、熱交換器、配管、共通架台、補機"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, PIPE, HBEAM, flange, allowable
from ..draw.view import View, dia, lin, rad, note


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
              P("proj", "ノズル突出し", 150.0, 60, 800, group="ノズル"), P("cls", "フランジ圧力クラス", "20K", kind="choice", choices=("10K", "20K"), group="ノズル"))
    note_lines = ("溶接後 放射線透過試験を行う", "フランジ JIS B 2220", "耐圧試験: 適用規格による")

    @classmethod
    def check(cls, v):
        for z, d in ((v["z1"], v["dn1"]), (v["z3"], v["dn3"])):
            if z > v["TL"]:
                raise ValueError("ノズル高さが胴長さを超えています")
        if PIPE[v["dn1"]][0] > .7 * v["Di"] or PIPE[v["dn2"]][0] > .6 * v["Di"]:
            raise ValueError("ノズル径が胴内径に対して大きすぎます")

    @classmethod
    def build(cls, v):
        ri, t, th, TL = v["Di"] / 2, v["t"], v["th"], v["TL"]
        w = cyl(ri + t, TL).union(_head(ri + th, 0, -1)).union(_head(ri + th, TL, 1))
        ns = []
        for dn, z, a in ((v["dn1"], v["z1"], v["a1"]), (v["dn3"], v["z3"], v["a3"])):
            a = math.radians(a)
            ns.append(nozzle((0, 0, z), (math.cos(a), math.sin(a), 0), ri + t + v["proj"], dn, v["cls"]))
        ns.append(nozzle((0, 0, TL), (0, 0, 1), ri / 2 + th + v["proj"], v["dn2"], v["cls"]))
        for b, _ in ns:
            w = w.union(b)
        ro = ri + t
        if v["sup"] == "脚":
            for k in range(4):
                a = 45 + 90 * k
                leg = box(12, 100, v["hs"] + 160, x=ro + 6, z=-v["hs"]).union(box(100, 12, v["hs"] + 160, x=ro + 50, z=-v["hs"])).union(box(160, 160, 16, x=ro + 50, z=-v["hs"]))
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
                View("top", "平面図", (0, 0, 1), (1, 0, 0), hidden=False, dims=[], axis=[((-W, 0), (W, 0)), ((0, -W), (0, W))])]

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
                     note((L / 2, 0), f"伝熱管 φ{v['do']:g}×{v['nt']} 本", at=(L * .55, top * .95), key="nt"), dia(L * .45, v["Di"], "Di", side="right", y0=0, level=1)], axis=[((-e - 10, 0), (L + e + 10, 0))])]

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

    @classmethod
    def build(cls, v):
        r, L = v["D"] / 2, v["L"]
        w = cyl_dir(r, L, (0, 0, 0), (-1, 0, 0)).union(cyl_dir(r * .96, L * .12, (-L * 1.0, 0, 0), (-1, 0, 0)))
        for i in range(12):                                    # 冷却フィン
            w = w.union(box(L * .7, 8, 26, x=-L / 2, z=r - 4).rotate((0, 0, 0), (1, 0, 0), i * 30 + 15))
        w = w.union(cyl_dir(v["ds"] / 2, v["ls"] + 1, (-1, 0, 0), (1, 0, 0)))
        h = v["hc"]
        for s in (-1, 1):
            w = w.union(box(L * .8, r * .35, h - r * .45, x=-L / 2, y=s * r * .78, z=-h))
        return w.union(box(L * .34, r * .7, r * .55, x=-L * .5, y=0, z=r * .75))


@register
class Gearbox(_Aux):
    type, name, color = "gearbox", "増速機ケーシング", "#557799"
    params = (P("L", "軸方向長さ", 300.0, 80, 1500), P("W", "幅", 900.0, 150, 3500), P("H", "高さ", 900.0, 150, 3500), P("hc", "低速軸心高さ", 420.0, 60, 2000), P("bp", "ピニオン軸 貫通径", 130.0, 20, 700), P("e", "軸間距離", 330.0, 40, 1500), P("ds", "低速軸径", 90.0, 15, 400))

    @classmethod
    def build(cls, v):
        L, W, H, hc = v["L"], v["W"], v["H"], v["hc"]
        w = box(L, W, H, z=-hc).edges("|X").fillet(min(W, H) * .12).union(box(L + 90, W + 60, 40, z=-hc)).union(box(L + 60, W + 50, 40, z=-20))
        w = w.cut(box(L - 60, W - 60, H - 60, z=-hc + 30)).cut(cyl_dir(v["bp"] / 2, L + 200, (-L / 2 - 100, 0, v["e"]), (1, 0, 0)))
        return w.union(cyl_dir(v["ds"] / 2, L * .9 + 140, (-L / 2 - 140, 0, 0), (1, 0, 0))).union(cyl_dir(v["e"] * .72, L * .45, (-L * .225, 0, 0), (1, 0, 0)))


@register
class Coupling(_Aux):
    type, name, color = "coupling", "軸継手", "#c0504d"
    params = (P("D", "外径", 220.0, 30, 1500), P("L", "長さ", 200.0, 30, 800), P("d", "軸穴径", 70.0, 8, 400))

    @classmethod
    def build(cls, v):
        D, L = v["D"], v["L"]
        w = cyl_dir(D / 2, L * .18, (L * .28, 0, 0), (1, 0, 0)).union(cyl_dir(D / 2, L * .18, (L * .54, 0, 0), (1, 0, 0))).union(cyl_dir(D * .32, L, (0, 0, 0), (1, 0, 0)))
        return w.cut(cyl_dir(v["d"] / 2, L + 2, (-1, 0, 0), (1, 0, 0)))


@register
class Panel(_Aux):
    type, name, color = "panel", "制御盤", "#d8dcd6"
    params = (P("W", "幅", 600.0, 100, 3000), P("D", "奥行", 300.0, 80, 1500), P("H", "高さ", 1300.0, 100, 2600))

    @classmethod
    def build(cls, v):
        w = box(v["W"], v["D"], v["H"])
        return w.union(box(v["W"] * .5, 8, v["H"] * .2, y=-v["D"] / 2 - 3, z=v["H"] * .65)).union(box(20, 24, 120, x=v["W"] * .4, y=-v["D"] / 2 - 10, z=v["H"] * .45))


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


@register
class DistancePiece(_Aux):
    type, name, color = "distpiece", "中間筒", "#6f8f7a"
    params = (P("L", "長さ", 300.0, 20, 2000), P("Di", "内径", 170.0, 20, 900), P("t", "板厚", 16.0, 4, 80), P("fo1", "クランク側フランジ径", 280.0, 40, 1200), P("fo2", "シリンダ側フランジ径", 360.0, 40, 1300))

    @classmethod
    def build(cls, v):
        r, L = v["Di"] / 2 + v["t"], v["L"]
        w = cyl(r, L).union(cyl(v["fo1"] / 2, 18)).union(cyl(v["fo2"] / 2, 18, L - 18)).cut(cyl(v["Di"] / 2, L + 2, -1))
        return w.cut(box(3 * r, v["Di"] * .7, max(L - 90, 1), z=45)) if L > 150 else w
