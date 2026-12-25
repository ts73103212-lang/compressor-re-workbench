"""スクリュ圧縮機: 雄雌ロータ、ケーシング、吐出側カバー"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, flange, PIPE
from .profile import rotor_profiles
from ..draw.view import View, dia, lin, rad, note

ROT = (
    P("D", "雄ロータ外径", 204.0, 80, 700, tip="歯先円直径"),
    P("A", "軸間距離", 160.0, 60, 560),
    P("L", "歯部長さ", 336.0, 80, 1300, tip="L/D は 1.2〜2.0 が一般的"),
    P("z1", "雄歯数", 5, 3, 6, "枚", kind="int", snap="int"),
    P("z2", "雌歯数", 6, 4, 8, "枚", kind="int", snap="int"),
    P("wrap", "雄ねじれ角", 300.0, 150, 360, "°"),
)


def _twist(pts, L, deg):
    """1 周点列をねじり押出し。点を間引いてスプライン化する"""
    n = max(60, min(140, len(pts) // 12))
    idx = np.linspace(0, len(pts), n, endpoint=False).astype(int)
    p = [tuple(map(float, q)) for q in pts[idx]]
    return cq.Workplane("XY").spline(p, periodic=True).close().twistExtrude(L, deg)


def _shaft(w, L, dj, lj, dd, ld, rroot):
    """両端の軸受部と駆動軸端"""
    ds = min(dj * 1.12, 2 * rroot * 0.98)
    w = w.union(cyl(ds / 2, 0.15 * lj, -0.15 * lj)).union(cyl(ds / 2, 0.15 * lj, L))
    w = w.union(cyl(dj / 2, lj, -lj)).union(cyl(dj / 2, lj, L))
    if ld > 0:
        w = w.union(cyl(dd / 2, ld, -lj - ld))
    return w


class _Rotor(Part):
    category = "スクリュ"
    material = "SCM440(調質)"
    male = True

    @classmethod
    def check(cls, v):
        r = rotor_profiles(v["D"], v["A"], v["z1"], v["z2"])
        if v["dj"] > 2 * r["rroot1" if cls.male else "rroot2"]:
            raise ValueError(f"軸受部径が歯底円径（{2 * r['rroot1' if cls.male else 'rroot2']:.1f} mm）より大きくなっています")

    @classmethod
    def build(cls, v):
        r = rotor_profiles(v["D"], v["A"], v["z1"], v["z2"])
        if cls.male:
            w = _twist(r["male"], v["L"], v["wrap"])
            return _shaft(w, v["L"], v["dj"], v["lj"], v["dd"], v["ld"], r["rroot1"])
        w = _twist(r["female"], v["L"], -v["wrap"] * v["z1"] / v["z2"])
        return _shaft(w, v["L"], v["dj"], v["lj"], v["dj"], 0, r["rroot2"])

    @classmethod
    def views(cls, v):
        r = rotor_profiles(v["D"], v["A"], v["z1"], v["z2"])
        do, dr = (v["D"], 2 * r["rroot1"]) if cls.male else (2 * r["R2"], 2 * r["rroot2"])
        L, lj, ld = v["L"], v["lj"], v.get("ld", 0) if cls.male else 0
        z = v["z1"] if cls.male else v["z2"]
        lead = L * 360 / v["wrap"] * (1 if cls.male else v["z2"] / v["z1"])
        dims = [lin((0, 0), (L, 0), "L", side="bottom", ref=-do / 2), lin((-lj, 0), (0, 0), "lj", side="bottom", ref=-do / 2),
                lin((L, 0), (L + lj, 0), "lj", side="bottom", ref=-do / 2),
                lin((-lj - ld, 0), (L + lj, 0), None, side="bottom", ref=-do / 2, level=2),
                dia(L * .5, do, "D" if cls.male else None, tol="h7", side="right"), dia(L + lj * .7, v["dj"], "dj", tol="k5", side="right"),
                dia(-lj * .6, v["dj"], "dj", tol="k5", side="left")]
        if ld:
            dims += [lin((-lj - ld, 0), (-lj, 0), "ld", side="bottom", ref=-do / 2), dia(-lj - ld * .6, v["dd"], "dd", tol="h6", side="left")]
        return [View("front", "正面図", (0, 1, 0), (0, 0, 1), dims=dims, hidden=False, axis=[((-lj - ld, 0), (L + lj, 0))]),
                View("side", "歯形（軸直角断面）", (0, 0, 1), (1, 0, 0), section=(0, 0, L / 2), dims=[
                    note((0, -do / 2), f"歯数 {z}  リード {lead:.1f}  歯先円 φ{do:.2f}  歯底円 φ{dr:.2f}")], circles=[do, dr])]

    @classmethod
    def load_cases(cls, v, op):
        r = rotor_profiles(v["D"], v["A"], v["z1"], v["z2"])
        n = op.get("rpm", 3000) * (1 if cls.male else v["z1"] / v["z2"])
        dp = max(op.get("pd", 0.8) - op.get("ps", 0.1), 0.01)
        F = dp * v["L"] * v["D"] * (0.55 if cls.male else 0.50)
        dz, L, lj = v["dj"] / 2, v["L"], v["lj"]
        brg = Group("軸受部(両端)", lambda c, n: (np.hypot(c[:, 0], c[:, 1]) < dz * 1.02) & (np.hypot(c[:, 0], c[:, 1]) > dz * .97) & ((c[:, 2] < -.3 * lj) & (c[:, 2] > -lj) | (c[:, 2] > L + .3 * lj)))
        lobe = Group("歯面", lambda c, n: (c[:, 2] > 0) & (c[:, 2] < L) & (np.abs(n[:, 2]) < .7))
        return [LoadCase("ガス荷重＋遠心力", fixed=[(brg, "xyz")], force=[(lobe, (-F, 0, 0))], omega=n * 2 * math.pi / 60,
                         note=f"差圧 {dp:.2f} MPa の半径方向ガス荷重 {F / 1000:.1f} kN（投影面積×係数の概算）、{n:.0f} rpm")]


@register
class MaleRotor(_Rotor):
    type, name, color = "screw_male", "雄ロータ", "#c98a3d"
    params = ROT + (
        P("dj", "軸受部径", 90.0, 25, 400, group="軸", snap="int"), P("lj", "軸受部長さ", 130.0, 30, 600, group="軸"),
        P("dd", "駆動軸端径", 70.0, 20, 380, group="軸", snap="int"), P("ld", "駆動軸端長さ", 110.0, 0, 500, group="軸"))
    note_lines = ("歯面は歯形データに従う", "指示なき角部は C1", "動釣合い等級 G2.5（JIS B 0905）")


@register
class FemaleRotor(_Rotor):
    type, name, color, male = "screw_female", "雌ロータ", "#d9b46a", False
    params = ROT + (P("dj", "軸受部径", 80.0, 25, 400, group="軸", snap="int"), P("lj", "軸受部長さ", 130.0, 30, 600, group="軸"))
    note_lines = MaleRotor.note_lines


@register
class ScrewCasing(Part):
    type, name, category, material, color = "screw_casing", "ロータケーシング", "スクリュ", "FCD450", "#5f86a8"
    params = (
        P("b1", "雄側ボア径", 204.2, 80, 710, tip="雄ロータ外径＋歯先すきま×2"), P("b2", "雌側ボア径", 180.0, 60, 710),
        P("A", "軸間距離", 160.0, 60, 560), P("L", "ボア長さ", 336.0, 80, 1300),
        P("t", "胴板厚", 22.0, 6, 90, snap="plate"), P("fw", "端面フランジ幅", 42.0, 15, 150, group="フランジ"),
        P("ft", "端面フランジ厚", 34.0, 10, 120, group="フランジ", snap="plate"),
        P("nb", "締付ボルト本数", 16, 6, 48, "本", "フランジ", kind="int", snap="int"),
        P("dh", "ボルト穴径", 22.0, 9, 52, group="フランジ", snap="bolt_hole"),
        P("dns", "吸込口 呼び径", 150, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)),
        P("dnd", "吐出口 呼び径", 80, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)),
        P("hs", "吸込口 高さ(軸心から)", 260.0, 80, 1000, group="ノズル"), P("hd", "吐出口 高さ(軸心から)", 250.0, 80, 1000, group="ノズル"),
        P("tw", "吐出端壁厚", 40.0, 10, 150), P("ds", "端壁 軸穴径", 105.0, 25, 420), EXT("外周リブ・すべり弁の胴・計器座・つり耳"))
    note_lines = ("鋳造公差 JIS B 0403 CT10", "耐圧試験: 設計圧力×1.5（適用規格で確認）", "ボアの同軸度・平行度は組立図による")

    @classmethod
    def check(cls, v):
        if v["A"] >= (v["b1"] + v["b2"]) / 2:
            raise ValueError("軸間距離が大きく、2 つのボアが交わりません")
        for k, b in (("hs", max(v["b1"], v["b2"]) / 2), ("hd", max(v["b1"], v["b2"]) / 2)):
            if v[k] < b + v["t"] + 25:
                raise ValueError(f"ノズル高さが胴外面より低すぎます（{b + v['t'] + 25:.0f} mm 以上）")

    @staticmethod
    def _ring(v):
        """ボルト位置: 2 円の外周オフセット線上に等間隔"""
        R1, R2, A = v["b1"] / 2 + v["t"] + v["fw"] * .5, v["b2"] / 2 + v["t"] + v["fw"] * .5, v["A"]
        x = (A * A + R1 * R1 - R2 * R2) / (2 * A)
        h = math.sqrt(max(R1 * R1 - x * x, 1))
        a1, a2 = math.atan2(h, x), math.atan2(h, A - x)
        s1, s2 = R1 * (2 * math.pi - 2 * a1), R2 * (2 * math.pi - 2 * a2)
        out = []
        for i in range(v["nb"]):
            s = (i + .5) / v["nb"] * (s1 + s2)
            if s < s1:
                a = a1 + s / R1
                out.append((R1 * math.cos(a), R1 * math.sin(a)))
            else:
                a = math.pi + a2 + (s - s1) / R2
                out.append((A + R2 * math.cos(a), R2 * math.sin(a)))
        return out

    @classmethod
    def build(cls, v):
        A, L, t, ft, tw = v["A"], v["L"], v["t"], v["ft"], v["tw"]
        r1, r2, fw = v["b1"] / 2, v["b2"] / 2, v["fw"]
        H = L + tw
        w = cyl(r1 + t, H).union(cyl(r2 + t, H, x=A))
        for z in (0, H - ft):
            w = w.union(cyl(r1 + t + fw, ft, z)).union(cyl(r2 + t + fw, ft, z, x=A))
        # ノズル中心は 2 軸の中間。吸込 +Y、吐出 -Y
        xm = A * r1 / (r1 + r2)
        so, do_ = PIPE[v["dns"]][0], PIPE[v["dnd"]][0]
        zs = min(max(ft + so / 2 + 8, L * .28), H - ft - so / 2 - 8) if L > so + 2 * ft else L / 2
        zd = max(min(L - do_ / 2 - 4, H - ft - do_ / 2 - 8), do_ / 2 + ft)
        n1, h1 = nozzle((xm, 0, zs), (0, 1, 0), v["hs"], v["dns"])
        n2, h2 = nozzle((xm, 0, zd), (0, -1, 0), v["hd"], v["dnd"], "20K")
        w = w.union(n1).union(n2)
        if v["ext"] == "あり":
            for q in cls._ext(v, xm, zd):
                w = w.union(q)
        bore = cyl(r1, L + 1, -1).union(cyl(r2, L + 1, -1, x=A))
        w = w.cut(bore).cut(h1).cut(h2)
        for x in (0, A):
            w = w.cut(cyl(min(v["ds"], 2 * min(r1, r2) - 20, A - 12) / 2, tw + 2, L - 1, x=x))
        pts = cls._ring(v)
        hol = [cq.Solid.makeCylinder(v["dh"] / 2, ft + 2, cq.Vector(x, y, z - 1)) for z in (0, H - ft) for x, y in pts]
        return w.cut(cq.Workplane("XY").add(cq.Compound.makeCompound(hol)))

    @staticmethod
    def _ext(v, xm, zd):
        """外形の作り込み。ロータの穴とノズルの穴は、この後で開け直す"""
        A, R1, R2, fw, ft, H = v["A"], v["b1"] / 2 + v["t"], v["b2"] / 2 + v["t"], v["fw"], v["ft"], v["L"] + v["tw"]
        S, s = [], H - 2 * ft
        for k in (.38, .66):                                             # 外周リブ
            S.append(cyl(R1 + .4 * fw, max(8, .04 * s), ft + k * s).union(cyl(R2 + .4 * fw, max(8, .04 * s), ft + k * s, x=A)))
        x = (A * A + R1 * R1 - R2 * R2) / (2 * A)
        rs = .2 * v["b1"]
        z0 = ft + .22 * s
        if zd - z0 > 20:                                                 # すべり弁の胴（2 つの胴の谷、吐出口の手前まで）
            S.append(cyl(rs, zd - z0, z0, x=xm, y=-math.sqrt(max(R1 * R1 - x * x, 1)) - .25 * rs))
        for k in (.2, .52, .84):                                         # 計器座（雄側の側面）
            S.append(cyl_dir(max(9, .06 * v["b1"]), 14, (-R1 + 2, 0, ft + k * s), (-1, 0, 0)).union(cyl_dir(max(6, .04 * v["b1"]), 24, (-R1 + 2, 0, ft + k * s), (-1, 0, 0))))
        a = max(16, .1 * v["b1"])
        for z in (0, H - ft):                                            # つり耳（両端のフランジの上）
            S.append(box(2 * a, 2 * a + 8, .6 * ft, y=R1 + fw + a - 4, z=z + .2 * ft).cut(cyl(.45 * a, ft, z, y=R1 + fw + .9 * a)))
        return S

    @classmethod
    def views(cls, v):
        A, L, H = v["A"], v["L"], v["L"] + v["tw"]
        Ro1, Ro2 = v["b1"] / 2 + v["t"] + v["fw"], v["b2"] / 2 + v["t"] + v["fw"]
        return [
            View("front", "正面図（吸込側）", (0, 0, 1), (1, 0, 0), hidden=False, dims=[
                lin((0, 0), (A, 0), "A", side="bottom", tol="±0.02", ref=-v["hd"]), lin((-Ro1, 0), (A + Ro2, 0), None, side="bottom", ref=-v["hd"], level=2),
                lin((A + Ro2, 0), (A + Ro2, v["hs"]), "hs", side="right"), lin((A + Ro2, -v["hd"]), (A + Ro2, 0), "hd", side="right"),
                note((0, v["b1"] / 2), f"φ{v['b1']:.2f} H7", at=(-Ro1 - 30, v["hs"] * .8), key="b1"), note((A, v["b2"] / 2), f"φ{v['b2']:.2f} H7", at=(A + Ro2 + 10, v["hs"] * 1.1), key="b2"),
                note(cls._ring(v)[2], f"{v['nb']}×φ{v['dh']:g}", at=(-Ro1 - 60, -v["hd"] * .8), key="dh")],
                axis=[((-Ro1 - 10, 0), (A + Ro2 + 10, 0)), ((0, -Ro1 - 10), (0, Ro1 + 10)), ((A, -Ro2 - 10), (A, Ro2 + 10))]),
            View("side", "断面 A-A（雄ロータ軸心）", (-1, 0, 0), (0, 0, 1), section=(0, 0, 0), dims=[
                lin((0, 0), (L, 0), "L", side="bottom", ref=-v["hd"]), lin((L, 0), (H, 0), "tw", side="bottom", ref=-v["hd"]), lin((0, 0), (H, 0), None, side="bottom", ref=-v["hd"], level=2),
                lin((0, 0), (v["ft"], 0), "ft", side="top", ref=Ro1), lin((H, v["b1"] / 2), (H, v["b1"] / 2 + v["t"]), "t", side="right"),
                dia(H * .5, v["b1"], "b1", tol="H7", side="left")], axis=[((-10, 0), (H + 10, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        A, L, r1, r2, t = v["A"], v["L"], v["b1"] / 2, v["b2"] / 2, v["t"]
        ps, pd = op.get("ps", 0.1) - .1013, op.get("pd", 0.8) - .1013

        def bore(c, n):
            d1, d2 = np.hypot(c[:, 0], c[:, 1]), np.hypot(c[:, 0] - A, c[:, 1])
            return (np.abs(d1 - r1) < .6 + .01 * r1) & (d2 > r2 - 1) | (np.abs(d2 - r2) < .6 + .01 * r2) & (d1 > r1 - 1)
        hi = Group("ボア内面(吐出側半分)", lambda c, n: bore(c, n) & (c[:, 2] > L * .5) & (c[:, 2] < L))
        lo = Group("ボア内面(吸込側半分)", lambda c, n: bore(c, n) & (c[:, 2] <= L * .5))
        wall = Group("吐出端壁", lambda c, n: (np.abs(c[:, 2] - L) < .5) & (n[:, 2] < -.9))
        fix = Group("吸込側端面", lambda c, n: (c[:, 2] < .5) & (n[:, 2] < -.9))
        hy = 1.5
        return [LoadCase("運転圧力", fixed=[(fix, "xyz")], pressure=[(hi, pd), (lo, max((ps + pd) / 2, ps)), (wall, pd)],
                         note=f"吐出側 {pd:.2f} MPaG、吸込側は平均圧 {max((ps + pd) / 2, ps):.2f} MPaG"),
                LoadCase("耐圧試験 1.5倍", fixed=[(fix, "xyz")], pressure=[(hi, pd * hy), (lo, pd * hy), (wall, pd * hy)], note=f"全内面 {pd * hy:.2f} MPaG")]


@register
class BearingCover(Part):
    type, name, category, material, color = "screw_cover", "軸受カバー", "スクリュ", "FCD450", "#7f9db8"
    params = (P("b1", "雄側軸受穴径", 150.0, 40, 600), P("b2", "雌側軸受穴径", 140.0, 40, 600), P("A", "軸間距離", 160.0, 60, 560),
              P("H", "全長", 150.0, 40, 600), P("t", "板厚", 18.0, 6, 80, snap="plate"), P("Ro1", "雄側フランジ外半径", 166.0, 50, 600, group="フランジ"),
              P("Ro2", "雌側フランジ外半径", 154.0, 50, 600, group="フランジ"), P("ft", "フランジ厚", 30.0, 10, 120, group="フランジ", snap="plate"),
              P("ds", "軸貫通穴径", 75.0, 20, 400), P("te", "端板厚", 25.0, 8, 100, snap="plate"), EXT("放射リブ・軸受押さえ・ボルト"))
    note_lines = ("鋳造公差 JIS B 0403 CT10",)

    @classmethod
    def check(cls, v):
        if v["b1"] / 2 + v["b2"] / 2 > v["A"] - 4:
            raise ValueError("軸受穴どうしが干渉しています（穴径を小さく、または軸間距離を大きく）")
        if v["H"] < v["ft"] + v["te"]:
            raise ValueError("全長がフランジ厚＋端板厚より短くなっています")

    @classmethod
    def build(cls, v):
        A, H, t = v["A"], v["H"], v["t"]
        w = cyl(v["b1"] / 2 + t, H).union(cyl(v["b2"] / 2 + t, H, x=A)).union(box(A, min(v["b1"], v["b2"]) * .8, H, x=A / 2))
        w = w.union(cyl(v["Ro1"], v["ft"])).union(cyl(v["Ro2"], v["ft"], x=A))
        if v["ext"] == "あり":
            h = .55 * (H - v["ft"])
            for x, r, Ro, s in ((0, v["b1"] / 2 + t, v["Ro1"], -1), (A, v["b2"] / 2 + t, v["Ro2"], 1)):      # 外側に向けた放射リブ
                e = r + .38 * (Ro - r)
                for a in (-70, 0, 70) if e > r + 3 else ():
                    w = w.union(box(e - r + 6, max(8, .6 * t), h + 1, x=s * (r + e - 6) / 2, z=v["ft"] - 1).rotate((0, 0, 0), (0, 0, 1), a).translate((x, 0, 0)))
            r = v["b2"] / 2                                              # 雌側の軸受押さえ（軸が出ない側）
            w = w.union(cyl(r + .5 * t, 10, H - 1, x=A))
            for k in range(6):
                w = w.union(cyl(max(5, .07 * r), 8, H + 8, x=A + .86 * r * math.cos(math.pi * (k + .5) / 3), y=.86 * r * math.sin(math.pi * (k + .5) / 3)))
        w = w.cut(cyl(v["b1"] / 2, H - v["te"] + 1, -1)).cut(cyl(v["b2"] / 2, H - v["te"] + 1, -1, x=A))
        return w.cut(cyl(v["ds"] / 2, v["te"] + 2, H - v["te"] - 1))

    @classmethod
    def views(cls, v):
        A, H = v["A"], v["H"]
        return [View("front", "正面図", (0, 0, 1), (1, 0, 0), hidden=False, dims=[lin((0, 0), (A, 0), "A", side="bottom", ref=-v["Ro1"], tol="±0.02"),
                     lin((-v["Ro1"], 0), (A + v["Ro2"], 0), None, side="bottom", ref=-v["Ro1"], level=2),
                     note((0, v["b1"] / 2), f"φ{v['b1']:g} H7", at=(-v["Ro1"], v["Ro1"] * 1.15), key="b1"), note((A, v["b2"] / 2), f"φ{v['b2']:g} H7", at=(A, v["Ro1"] * 1.15), key="b2")],
                     axis=[((-v["Ro1"] - 8, 0), (A + v["Ro2"] + 8, 0)), ((0, -v["Ro1"] - 8), (0, v["Ro1"] + 8)), ((A, -v["Ro2"] - 8), (A, v["Ro2"] + 8))]),
                View("side", "断面 A-A", (-1, 0, 0), (0, 0, 1), section=(0, 0, 0), dims=[lin((0, 0), (H, 0), "H", side="bottom", ref=-v["Ro1"], level=2),
                     lin((0, 0), (v["ft"], 0), "ft", side="bottom", ref=-v["Ro1"]), lin((H - v["te"], 0), (H, 0), "te", side="bottom", ref=-v["Ro1"]),
                     dia(H * .4, v["b1"], "b1", tol="H7", side="left"), dia(H, v["ds"], "ds", side="right")], axis=[((-8, 0), (H + 8, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        r1, r2, A = v["b1"] / 2, v["b2"] / 2, v["A"]
        dp = max(op.get("pd", .8) - op.get("ps", .1), .01)
        F = dp * 1.5 * A * A                                      # 歯部長さ ≒ 2.1A、投影係数 0.55、軸受 2 個で分担
        a = Group("雄側軸受穴", lambda c, n: (np.abs(np.hypot(c[:, 0], c[:, 1]) - r1) < .5) & (np.abs(n[:, 2]) < .5))
        b = Group("雌側軸受穴", lambda c, n: (np.abs(np.hypot(c[:, 0] - A, c[:, 1]) - r2) < .5) & (np.abs(n[:, 2]) < .5))
        f = Group("取付フランジ面", lambda c, n: (c[:, 2] < .5) & (n[:, 2] < -.9))
        return [LoadCase("軸受反力", fixed=[(f, "xyz")], force=[(a, (-F * .55, 0, 0)), (b, (F * .5, 0, 0))], note=f"差圧 {dp:.2f} MPa からの概算 雄 {F * .55 / 1000:.1f} kN / 雌 {F * .5 / 1000:.1f} kN")]
