"""ターボ(遠心)圧縮機: インペラ、ピニオン軸、スクロールケーシング"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, PIPE, flange
from ..draw.view import View, dia, lin, rad, note


SWP = 0.93        # 渦室の巻き終わり（1 周に対する割合）。残りが舌部


def blade_lines(v, n=9):
    """翼のハブ線・シュラウド線・翼角から中心線 (θ, r, z) を求める。翼角は半径方向からの角度"""
    r2, b2, r1s, r1h, Lz = v["D2"] / 2, v["b2"], v["D1s"] / 2, v["D1h"] / 2, v["Lz"]
    s = np.linspace(0, 1, n)
    a = s * math.pi / 2
    # 子午面: 1/4 楕円（入口=軸方向、出口=半径方向）
    hub = np.c_[r1h + (r2 - r1h) * (1 - np.cos(a)), Lz * (1 - np.sin(a))]
    shr = np.c_[r1s + (r2 - r1s) * (1 - np.cos(a)), b2 + (Lz - b2) * (1 - np.sin(a))]
    mid = (hub + shr) / 2
    dm = np.r_[0, np.hypot(*np.diff(mid, axis=0).T)]
    beta = np.radians(v["beta1"] + (v["beta2"] - v["beta1"]) * s)
    inc = np.tan((beta[1:] + beta[:-1]) / 2) * dm[1:] / ((mid[1:, 0] + mid[:-1, 0]) / 2)
    return hub, shr, -np.r_[0, np.cumsum(inc)]


@register
class Impeller(Part):
    type, name, category, material, color = "impeller", "インペラ", "ターボ", "SUS630(H1025)", "#4fa3a5"
    params = (
        P("D2", "外径", 320.0, 60, 1500, tip="羽根車出口径"), P("b2", "出口幅", 18.0, 2, 160), P("D1s", "入口シュラウド径", 176.0, 25, 1000),
        P("D1h", "入口ハブ径", 74.0, 12, 600), P("Lz", "軸方向長さ(羽根)", 88.0, 10, 500), P("Z", "羽根枚数", 17, 7, 30, "枚", "羽根", kind="int", snap="int"),
        P("beta2", "出口後退角", 35.0, 0, 65, "°", "羽根", tip="半径方向からの角度。0°=ラジアル羽根"), P("beta1", "入口羽根角", 56.0, 20, 75, "°", "羽根", tip="軸方向からの角度(平均径)"),
        P("tb", "羽根厚", 4.0, 0.8, 20, group="羽根"), P("td", "主板外周厚", 9.0, 2, 80, group="ハブ・主板"), P("bore", "軸穴径", 46.0, 6, 300, group="ハブ・主板", snap="int"),
        P("hb", "背面ボス長さ", 18.0, 0, 150, group="ハブ・主板"), P("cover", "側板(シュラウドカバー)", "なし", kind="choice", choices=("なし", "あり"), group="羽根"),
        P("ts", "側板厚", 6.0, 2, 40, group="羽根"))
    note_lines = ("動釣合い等級 G1.0（JIS B 0905）", "過回転試験: 定格の115%×1分", "浸透探傷検査を全面に行う")

    @classmethod
    def check(cls, v):
        if not v["bore"] + 10 < v["D1h"] < v["D1s"] - 6:
            raise ValueError("軸穴径 < 入口ハブ径 < 入口シュラウド径 の関係が必要です（肉厚 5 mm 以上）")
        if v["D1s"] > .85 * v["D2"]:
            raise ValueError("入口シュラウド径は外径の 85% 以下にしてください")
        if v["Lz"] < v["b2"] * 1.5:
            raise ValueError("羽根の軸方向長さは出口幅の 1.5 倍以上にしてください")

    @classmethod
    def build(cls, v):
        r2, Lz = v["D2"] / 2, v["Lz"]
        hub, shr, th = blade_lines(v)
        rb, r1h = v["bore"] / 2, v["D1h"] / 2
        # ハブ: 回転体（X=r, Y=z）
        h = [(float(r), float(z)) for r, z in hub]
        back = -v["td"]
        rboss = min(r1h * 1.5, r2 * .6)
        w = (cq.Workplane("XZ").moveTo(rb, back - v["hb"]).lineTo(rb, Lz).lineTo(*h[0]).spline(h[1:], includeCurrent=True)
             .lineTo(r2, back).lineTo(rboss, back - v["hb"] * .15).lineTo(rboss, back - v["hb"]).close().revolve(360, (0, 0, 0), (0, 1, 0)))
        # 羽根: 主流方向の四角断面を積層
        secs = []
        for i in range(len(th)):
            (rh, zh), (rs, zs) = hub[i], shr[i]
            dr, dz = rs - rh, zs - zh
            ln = math.hypot(dr, dz)
            e = min(2.5, .4 * v["td"])                # ハブへ食い込ませて一体化
            rh, zh = rh - dr / ln * e, zh - dz / ln * e
            pts = []
            for r, z, sg in ((rh, zh, -1), (rs, zs, -1), (rs, zs, 1), (rh, zh, 1)):
                f = .55 + .45 * min(1, i / 2)          # 前縁を薄く
                beta = math.radians(v["beta1"] + (v["beta2"] - v["beta1"]) * i / (len(th) - 1))
                a = th[i] + sg * v["tb"] * f / 2 / max(math.cos(beta), .35) / r
                pts.append(cq.Vector(r * math.cos(a), r * math.sin(a), z))
            secs.append(cq.Wire.makePolygon(pts, close=True))
        bl = cq.Solid.makeLoft(secs, False)
        cut = cyl(r2, Lz * 2, -Lz * .5)
        bl = cq.Workplane("XY").add(bl).intersect(cut).val()
        blades = [bl.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 360 * k / v["Z"]) for k in range(v["Z"])]
        body = w.val().fuse(*blades)
        if v["cover"] == "あり":
            s = [(float(r), float(z)) for r, z in shr]
            o = [(r, z - .6) for r, z in s]
            ts = v["ts"]
            c = (cq.Workplane("XZ").moveTo(*o[0]).spline(o[1:], includeCurrent=True).lineTo(o[-1][0], o[-1][1] + ts)
                 .spline([(o[i][0] + ts * math.cos(i / 8 * math.pi / 2) * (1 - .0), o[i][1] + ts * math.sin(i / 8 * math.pi / 2)) for i in range(7, -1, -1)], includeCurrent=True)
                 .close().revolve(360, (0, 0, 0), (0, 1, 0)))
            body = body.fuse(c.val())
        return cq.Workplane("XY").add(body)

    @classmethod
    def views(cls, v):
        r2, Lz, b = v["D2"] / 2, v["Lz"], v["td"] + v["hb"]
        return [View("front", "正面図（入口側）", (0, 0, 1), (1, 0, 0), hidden=False, circles=[v["D2"]], dims=[
                    note((r2 * .7, r2 * .7), f"羽根 {v['Z']} 枚  厚さ {v['tb']:g}", at=(r2 * .75, r2 * 1.18), key="Z"),
                    note((r2 * math.cos(-.9), r2 * math.sin(-.9)), f"出口後退角 {v['beta2']:g}°", at=(r2 * .75, -r2 * 1.15), key="beta2")],
                    axis=[((-r2 - 8, 0), (r2 + 8, 0)), ((0, -r2 - 8), (0, r2 + 8))]),
                View("side", "断面 A-A", (0, 1, 0), (0, 0, 1), section=(0, 0, 0), dims=[
                    dia(0, v["D2"], "D2", tol="h7", side="left", level=3), dia(-b, v["bore"], "bore", tol="H6", side="left"), dia(Lz, v["D1h"], "D1h", side="right"),
                    dia(Lz, v["D1s"], "D1s", side="right", level=2), lin((0, r2), (v["b2"], r2), "b2", side="top"),
                    lin((0, -r2), (Lz, 0), "Lz", side="bottom", ref=-r2), lin((-v["td"], -r2), (0, -r2), "td", side="bottom"), lin((-b, 0), (Lz, 0), None, side="bottom", ref=-r2, level=2)],
                    axis=[((-b - 8, 0), (Lz + 8, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        rb = v["bore"] / 2
        g = Group("軸穴面", lambda c, n: (np.hypot(c[:, 0], c[:, 1]) < rb * 1.03) & (np.abs(n[:, 2]) < .5))
        w = op.get("rpm", 30000) * 2 * math.pi / 60
        return [LoadCase("定格回転", fixed=[(g, "tz")], omega=w, note=f"遠心力 {op.get('rpm', 30000):.0f} rpm。軸穴面は周方向と軸方向を拘束し半径方向は自由"),
                LoadCase("過回転 115%", fixed=[(g, "tz")], omega=w * 1.15, note="過回転試験相当")]


@register
class PinionShaft(Part):
    type, name, category, material, color = "pinion", "ピニオン軸", "ターボ", "SCM440(調質)", "#b58a4c"
    params = (P("dg", "歯車部外径", 96.0, 20, 500), P("lg", "歯車部長さ", 120.0, 20, 600), P("dj", "軸受部径", 70.0, 15, 400, snap="int"), P("lj", "軸受部長さ", 60.0, 15, 400),
              P("ls", "シール部長さ", 95.0, 10, 500), P("ds", "シール部径", 62.0, 12, 380), P("di", "インペラ取付部径", 46.0, 6, 300, snap="int"), P("li", "インペラ取付部長さ", 115.0, 10, 500),
              P("ends", "インペラ取付端数", 2, 1, 2, "箇所", kind="int"))
    note_lines = ("歯車諸元は別表による", "動釣合い等級 G1.0（JIS B 0905）", "軸受部の円筒度 0.005")

    @classmethod
    def check(cls, v):
        if not v["di"] <= v["ds"] <= v["dj"] <= v["dg"]:
            raise ValueError("径は 取付部 ≦ シール部 ≦ 軸受部 ≦ 歯車部 の順にしてください")

    @classmethod
    def segments(cls, v):
        """左端からの (長さ, 直径) 列。z=0 は歯車中央"""
        one = [(v["lj"], v["dj"]), (v["ls"], v["ds"]), (v["li"], v["di"])]
        left = one[::-1] if v["ends"] == 2 else [(v["lj"], v["dj"])]
        return left + [(v["lg"], v["dg"])] + one

    @classmethod
    def build(cls, v):
        s = cls.segments(v)
        z = -v["lg"] / 2 - sum(l for l, _ in s[:-4])
        w = None
        for l, d in s:
            c = cyl(d / 2, l, z)
            w = c if w is None else w.union(c)
            z += l
        return w

    @classmethod
    def views(cls, v):
        s = cls.segments(v)
        z0 = z = -v["lg"] / 2 - sum(l for l, _ in s[:-4])
        rg, dims = v["dg"] / 2, []
        names = [("li", "di"), ("ls", "ds"), ("lj", "dj")] if v["ends"] == 2 else [("lj", "dj")]
        names = names + [("lg", "dg"), ("lj", "dj"), ("ls", "ds"), ("li", "di")]
        tol = dict(dj="g6", ds="h6", di="h6", dg="")
        for i, ((l, d), (kl, kd)) in enumerate(zip(s, names)):
            dims.append(lin((z, 0), (z + l, 0), kl, side="bottom", ref=-rg))
            if i >= len(s) - 4:
                dims.append(dia(z + l * .5, d, kd, tol=tol[kd], side="right"))
            z += l
        dims.append(lin((z0, 0), (z, 0), None, side="bottom", ref=-rg, level=2))
        return [View("front", "正面図", (0, 1, 0), (0, 0, 1), dims=dims, hidden=False, axis=[((z0 - 8, 0), (z + 8, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        T = op.get("torque", 9550 * op.get("power", 300) / max(op.get("rpm", 30000), 1)) * 1000  # N·mm
        ft = T / (v["dg"] / 2)
        zj = v["lg"] / 2
        j = Group("軸受部", lambda c, n: (np.abs(np.hypot(c[:, 0], c[:, 1]) - v["dj"] / 2) < .5) & (np.abs(n[:, 2]) < .5) & (np.abs(c[:, 2]) > zj) & (np.abs(c[:, 2]) < zj + v["lj"]))
        g = Group("歯車歯面", lambda c, n: (np.abs(np.hypot(c[:, 0], c[:, 1]) - v["dg"] / 2) < .5) & (np.abs(n[:, 2]) < .5))
        return [LoadCase("歯車荷重＋遠心力", fixed=[(j, "xyz")], force=[(g, (ft, ft * .4, 0))], omega=op.get("rpm", 30000) * 2 * math.pi / 60, note=f"接線力 {ft / 1000:.2f} kN、分離力はその40%")]


@register
class Volute(Part):
    type, name, category, material, color = "volute", "スクロールケーシング", "ターボ", "SCPH2", "#5f86a8"
    params = (P("D2", "インペラ外径", 320.0, 60, 1500), P("D3", "ディフューザ出口径", 510.0, 80, 2600), P("b3", "ディフューザ幅", 19.0, 3, 170), P("dv", "渦室出口内径", 150.0, 15, 700),
              P("t", "渦室板厚", 14.0, 4, 70, snap="plate"), P("D1", "吸込内径", 178.0, 25, 1000), P("dns", "吸込フランジ 呼び径", 200, 25, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("Lin", "吸込短管長さ", 150.0, 20, 800), P("Ls", "シュラウド軸方向長さ", 90.0, 8, 520, tip="インペラ入口端までの軸方向長さ"), P("tb", "側壁厚", 24.0, 6, 100, snap="plate"),
              P("dnd", "吐出フランジ 呼び径", 150, 15, 600, "A", "ノズル", kind="choice", choices=tuple(DN)), P("Ld", "吐出管端までの長さ", 360.0, 80, 2000, group="ノズル"),
              P("Do", "背面開口径", 340.0, 60, 1800), P("nb", "背面ボルト本数", 16, 4, 48, "本", kind="int", snap="int"))
    note_lines = ("鋳造公差 JIS B 0403 CT10", "渦室断面は 45°ごとの断面表による", "耐圧試験: 設計圧力×1.5（適用規格で確認）")

    @classmethod
    def check(cls, v):
        if v["D3"] < 1.2 * v["D2"]:
            raise ValueError("ディフューザ出口径は羽根車外径の 1.2 倍以上にしてください")
        if not v["D2"] < v["Do"] < v["D3"] - 60:
            raise ValueError("背面開口径は 外径より大きく、ディフューザ出口径−60 mm より小さくしてください")
        if v["D1"] > .9 * v["D2"]:
            raise ValueError("吸込内径が大きすぎます")
        if flange(v["dns"], "10K")[1] - flange(v["dns"], "10K")[3] < v["D1"] + 2 * v["t"] + 4:
            raise ValueError("吸込フランジの呼び径が吸込内径に対して小さすぎます")
        if v["Ls"] < v["b3"] + 3 or v["Ls"] > v["b3"] + v["Lin"] - 40:
            raise ValueError("シュラウド軸方向長さは ディフューザ幅＋3 mm 以上、吸込短管の端以内にしてください")

    @staticmethod
    def _scroll(v, grow):
        """面積が角度に比例する円形断面の渦室。grow は外側への肉厚"""
        r3, rv = v["D3"] / 2, v["dv"] / 2
        off = lambda r: r3 + math.sqrt(max(r * r - (v["b3"] / 2 + 1) ** 2, (r * .3) ** 2))      # 内面がディフューザ出口でちょうど開く位置
        ws = []
        N = 13
        for i in range(N):
            f = i / (N - 1)
            r = rv * math.sqrt(.08 + .92 * f)
            a = -2 * math.pi * f * SWP
            c = off(r)
            ctr = cq.Vector(c * math.cos(a), c * math.sin(a), v["b3"] / 2)
            ws.append(cq.Wire.makeCircle(r + grow, ctr, cq.Vector(math.sin(a), -math.cos(a), 0)))
        return cq.Solid.makeLoft(ws, False), rv, off(rv)

    @classmethod
    def build(cls, v):
        t, b3, tb, r3 = v["t"], v["b3"], v["tb"], v["D3"] / 2
        so, rv, c = cls._scroll(v, t)
        si, _, _ = cls._scroll(v, 0)
        zc = b3 / 2
        a = -2 * math.pi * SWP
        d = (math.sin(a), -math.cos(a), 0)
        p = (c * math.cos(a), c * math.sin(a), zc)
        pi = tuple(p[k] - d[k] * 1.5 for k in range(3))
        fo, pcd, n, h, ft = flange(v["dnd"], "20K")
        pe = tuple(p[k] + d[k] * (v["Ld"] - ft) for k in range(3))
        ri = v["D1"] / 2
        r2, Lsh, ze = v["D2"] / 2 + 1, v["Ls"], b3 + v["Lin"]
        # 回転体部（背面板・前面板・シュラウド・吸込短管）は断面を 1 枚で描き、くり抜きを避ける
        q = np.linspace(0, math.pi / 2, 9)
        cur = [(float(ri + (r2 - ri) * (1 - math.cos(x))), float(b3 + (Lsh - b3) * (1 - math.sin(x)))) for x in q]
        tk = max(t, tb)
        out_ = [(x + (t + (tk - t) * y / q[-1]) * math.cos(y), z + (t + (tk - t) * y / q[-1]) * math.sin(y)) for (x, z), y in zip(cur, q)]
        rs, rf, fs = r3 + 3, flange(v["dns"], "10K")[0] / 2, flange(v["dns"], "10K")[4]
        front = (cq.Workplane("XZ").moveTo(rs, b3).lineTo(*cur[-1]).spline(cur[-2::-1], includeCurrent=True).lineTo(ri, ze).lineTo(rf, ze).lineTo(rf, ze - fs).lineTo(ri + t, ze - fs)
                 .lineTo(*out_[0]).spline(out_[1:], includeCurrent=True).lineTo(rs, b3 + tk).close().revolve(360, (0, 0, 0), (0, 1, 0)))
        back = tube(rs, v["Do"] / 2, tb, -tb)
        S = lambda w: w.val()
        shell = so.fuse(S(cyl_dir(rv + t + .6, v["Ld"], pi, d)), S(cyl_dir(max(fo / 2, rv + t + 12), ft, pe, d))).cut(S(cyl(r3, 6 * (rv + t), -3 * (rv + t))))
        body = shell.fuse(S(front), S(back))
        for vo in (si, S(cyl_dir(rv + .4, v["Ld"] + 5, pi, d))):       # 引けたことを体積で確かめる（配管部は接面を避けるため 0.4 mm 太い）
            new = body.cut(vo)
            if not new.isValid() or new.Volume() > body.Volume() - 1:
                raise ValueError("渦室の内部形状を作成できません。渦室出口内径または板厚を少し変えてください")
            body = new
        sol = sorted(body.Solids(), key=lambda x: -x.Volume())
        if len(sol) > 1 and sol[1].Volume() > .01 * sol[0].Volume():
            raise ValueError("渦室が分離した形状になりました。渦室出口内径・ディフューザ幅・側壁厚を見直してください")
        body = cq.Workplane("XY").add(sol[0])
        body = body.cut(bolt_circle(v["Do"] + 40, v["nb"], 17.5, tb * .8 + 1, -tb - 1))
        _, pc, n_, h_, _ = flange(v["dns"], "10K")
        body = body.cut(bolt_circle(pc, n_, h_, 26, ze - 25, .5 + n_ * math.atan2(d[1], d[0]) / (2 * math.pi)))      # 吐出方向を基準に振り分ける
        pl = cq.Plane(origin=tuple(map(float, pe)), xDir=(0, 0, 1), normal=d)
        pts = [(pcd / 2 * math.cos(2 * math.pi * (i + .5) / n), pcd / 2 * math.sin(2 * math.pi * (i + .5) / n)) for i in range(n)]
        return body.cut(cq.Workplane(pl).workplane(offset=-30).pushPoints(pts).circle(h / 2).extrude(ft + 31))

    @classmethod
    def views(cls, v):
        r3, R = v["D3"] / 2, v["D3"] / 2 + v["dv"] * .9 + v["t"]
        b3, Lin = v["b3"], v["Lin"]
        c = r3 + math.sqrt((v["dv"] / 2) ** 2 - (b3 / 2 + 1) ** 2)
        return [View("front", "正面図（吸込側）", (0, 0, 1), (1, 0, 0), hidden=False, circles=[v["D3"], v["D2"]], dims=[
                    lin((0, 0), (c, 0), None, side="bottom", ref=-R), note((v["D1"] / 2, 0), f"吸込 φ{v['D1']:g}", at=(-R, R * 1.12), key="D1")],
                    axis=[((-R - 8, 0), (R + 8, 0)), ((0, -R - 8), (0, R + 8))]),
                View("side", "断面 A-A", (0, 1, 0), (0, 0, 1), section=(0, 0, 0), dims=[
                    dia(b3 + Lin, v["D1"], "D1", side="right"), dia(-v["tb"], v["Do"], "Do", tol="H7", side="left"), dia(b3 / 2, v["D3"], "D3", side="left", level=2),
                    lin((0, 0), (b3, 0), "b3", side="bottom", ref=-R), lin((b3, 0), (b3 + Lin, 0), "Lin", side="bottom", ref=-R), lin((-v["tb"], 0), (0, 0), "tb", side="bottom", ref=-R, level=2), lin((0, 0), (v["Ls"], 0), "Ls", side="top", ref=R)],
                    axis=[((-v["tb"] - 8, 0), (b3 + Lin + 8, 0))])]

    @classmethod
    def load_cases(cls, v, op):
        pd = max(op.get("pd", .3) - .1013, .01)
        r3, b3, ri, t = v["D3"] / 2, v["b3"], v["D1"] / 2, v["t"]
        R = r3 + v["dv"] * .5

        def inner(c, n):
            q = np.hypot(c[:, 0], c[:, 1])
            cz = np.abs(c[:, 2] - b3 / 2)
            # 渦室中心線へ向く法線 = 内面
            ang = np.mod(-np.arctan2(c[:, 1], c[:, 0]), 2 * np.pi) / (2 * np.pi * SWP)
            r = v["dv"] / 2 * np.sqrt(.08 + .92 * np.clip(ang, 0, 1))
            d = np.hypot(q - (r3 + np.sqrt(np.maximum(r * r - (b3 / 2 + 1) ** 2, (r * .3) ** 2))), c[:, 2] - b3 / 2)
            return (d < r + t * .4) & (q > r3) | (cz < b3 / 2 + .5) & (q > v["Do"] / 2) & (q < r3 + 3)
        g = Group("渦室・ディフューザ内面", inner)
        f = Group("背面取付座", lambda c, n: (c[:, 2] < -v["tb"] + .5) & (n[:, 2] < -.9))
        return [LoadCase("運転圧力", fixed=[(f, "xyz")], pressure=[(g, pd)], note=f"内圧 {pd:.3f} MPaG"),
                LoadCase("耐圧試験 1.5倍", fixed=[(f, "xyz")], pressure=[(g, pd * 1.5)], note=f"内圧 {pd * 1.5:.3f} MPaG")]
