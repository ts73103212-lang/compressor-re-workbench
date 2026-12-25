"""圧縮機本体を 1 個の部品（comp）で表す機種: 片持ち 1 軸ターボ。
性能は、部品の寸法欄と代表比率（compressor.stage_dims）から計算する。本体の強度・軸の振動は計算できない（判定できない）。
冷却器は iid の番号の段の後に付く（cooler=1 段の後、cooler2=2 段の後 …）。最後の段の後の物は後部冷却器"""
from __future__ import annotations
import math
import numpy as np
from ..standards import PIPE
from . import compressor as C, static
from .unit import UNITS, Unit, X, Y, Z, base_top, mX, mY, mZ, world

A = np.array
GAP = 10.0                # 軸継手の中で向かい合う軸端のすきま


def _cooler_flow(V, pl, iid, nm):
    c = V[iid]
    a, b = (world(pl[iid], static.HeatExchanger.port(c, k)[0]) for k in ("S2", "S1"))
    a0, b0 = (world(pl[iid], (0, 0, static.HeatExchanger.port(c, k)[0][2])) for k in ("S2", "S1"))
    return (nm, [x.tolist() for x in (a, a0, b0, b)], "c")


def _stage_flow(pl, iid, g, nm, st):
    """渦室の中の流れ（吸込 → 渦室を 1 周 → 吐出）。g: compressor._Stage"""
    w = lambda p: world(pl[iid], p).tolist()
    ps, pd = g.port("suc")[0], g.port("dis")[0]
    arc = [w(g.c + (g.ri + .5 * g.rv) * (g.u * math.cos(t) - g.e * math.sin(t))) for t in np.linspace(2 * math.pi * C.SWEEP, 0, 25)]
    return [(nm + "吸込", [w(A(ps) + g.n * 350), w(g.c)], st), (nm + "昇圧", [w(g.c), *arc, w(pd), w(A(pd) + g.e * 200)], "x")]


def _panel(b, pn, zt):
    return ((-b["L"] / 2 + pn["W"] / 2 + 60, b["W"] / 2 - pn["D"] / 2 - 30, zt), Z, mX)


class OverhungUnit(Unit):
    type, name = "unit_ohturbo", "片持ち 1 軸ターボ圧縮機ユニット"
    desc = "片持ち 1 段ターボ。別置きの増速機を軸継手でつなぎ、後部冷却器を共通架台に搭載"
    movable = ("cooler", "panel")
    fixed = {("comp", "dir"): "吐出配管を上へ出す構成なので、吐出口の向きは変えられません"}
    rotor_na = "圧縮機本体は外形の型のため、片持ち軸の太さと軸受の位置が決まっていません。危険速度は製造者の計算によります。"
    spec = dict(kind="turbo", gas="Air", ps=0.1013, pd=0.185, ts=25.0, q_req=175.0, rpm=14500, power_rated=315, r_load=0.7, t_cool=40.0)
    parts = [
        ("base", "base", "共通架台", dict(L=3500, W=2000, sec="H250x250", nc=6)),
        ("motor", "motor", "主電動機", dict(hc=315, D=620, L=830, ds=80, ls=140, kW=315)), ("coupling", "coupling", "軸継手（電動機〜増速機）", dict(D=230, L=250, d=81)), ("ped_m", "pedestal", "電動機座", {}),
        ("gear", "gearbox", "増速機ケーシング", dict(W=640, H=780, hc=340, e=300, ds=75)), ("ped_g", "pedestal", "増速機座", {}), ("pinion", "pinion", "ピニオン軸", dict(dg=102, lg=110, dj=66, lj=55, ls=70, ds=62, di=58, li=80, ends=1)),
        ("coupling2", "coupling", "高速軸継手（増速機〜圧縮機）", dict(D=150, L=190, d=61)),
        ("comp", "ohturbo", "片持ち 1 軸ターボ圧縮機", dict(hc=680, D2=420, Lb=560, Db=320, ds=60, ls=120, dns=350, dnd=300, Lin=380, Ld=640, D1r=.54, beta2=38)), ("ped_c", "pedestal", "圧縮機座", {}),
        ("cooler", "hx", "後部冷却器", dict(Di=480, L=1700, nt=230, fin=3.6, dn1=300, dn2=100, hs=680, proj=150)),
        ("panel", "panel", "制御盤", dict(W=600, D=280, H=1400)),
    ]

    @staticmethod
    def _zp(V):
        """圧縮機と小歯車軸の軸心高さ。圧縮機・増速機・電動機のどれも、架台との間に座が入る高さにする"""
        g = V["gear"]
        return base_top(V["base"]) + max(V["comp"]["hc"], g["e"] + max(g["hc"], V["motor"]["hc"])) + 60

    @classmethod
    def links(cls, V):
        c, g, p, m = V["comp"], V["gear"], V["pinion"], V["motor"]
        zt, zp = base_top(V["base"]), cls._zp(V)
        zs = zp - g["e"]
        return {"comp": dict(dir=C.UP), "gear": dict(L=p["lg"] + 2 * p["lj"] + 60, bp=p["dj"] + 60),
                "coupling": dict(d=max(m["ds"], g["ds"]) + 1, L=round(m["ls"] + GAP + 100, 1)), "coupling2": dict(d=max(p["di"], c["ds"]) + 1, L=round(p["li"] + GAP + c["ls"] - 16, 1)),
                "ped_m": dict(H=zs - m["hc"] - zt, L=m["L"] * .9, W=m["D"]), "ped_g": dict(H=zs - g["hc"] - zt, L=p["lg"] + 2 * p["lj"] + 140, W=g["W"] + 40),
                "ped_c": dict(H=zp - c["hc"] - zt, L=round(.84 * c["Lb"]), W=round(max(1.5 * c["Db"], 1.1 * C.ri_of(c["D2"])) + 110)), "cooler": dict(dn1=c["dnd"])}

    @classmethod
    def place(cls, V):
        b, c, g, p, m, co = (V[k] for k in ("base", "comp", "gear", "pinion", "motor", "cooler"))
        zt, zp, y0 = base_top(b), cls._zp(V), -b["W"] * .15
        zs = zp - g["e"]
        xm = -b["L"] / 2 + 60 + m["L"] * 1.13                             # 電動機の軸端の段付き部
        xg = xm + m["ls"] + GAP + 140 + g["L"] / 2
        xe = xg + p["lg"] / 2 + p["lj"] + p["ls"] + p["li"]               # 小歯車軸の軸端
        xc = xe + GAP + c["ls"] + c["Lb"] / 2
        xh = xc + C.OverhungTurbo.stage(c).c[0] - static.HeatExchanger.port(co, "S2")[0][2]      # 冷却器の入口を、吐出口の真横に置く
        return {"base": ((0, 0, 0), Z, X), "motor": ((xm, y0, zs), Z, X), "ped_m": ((xm - m["L"] / 2, y0, zt), Z, X), "coupling": ((xm + 8, y0, zs), Z, X),
                "gear": ((xg, y0, zs), Z, X), "ped_g": ((xg, y0, zt), Z, X), "pinion": ((xg, y0, zp), X, Y), "coupling2": ((xe - p["li"] + 8, y0, zp), Z, X),
                "comp": ((xc, y0, zp - c["hc"]), Z, X), "ped_c": ((xc - .05 * c["Lb"], y0, zt), Z, X),
                "cooler": ((xh, b["W"] / 2 - co["Di"] / 2 - co["t"] - 90, zt + co["hs"]), X, Y), "panel": _panel(b, V["panel"], zt)}

    @classmethod
    def flow(cls, V, pl):
        return _stage_flow(pl, "comp", C.OverhungTurbo.stage(V["comp"]), "", "s") + [_cooler_flow(V, pl, "cooler", "後部冷却")]

    @staticmethod
    def fitout(V, pl, lay=None):
        from .fitout import Fit, _hyd, _power, _psv, rise as r, tp
        from .piping import Valve
        f = Fit(V, pl, lay)
        b, co, c = V["base"], V["cooler"], V["comp"]
        zt = base_top(b)
        f.cooler("cooler", "後部冷却器")
        cp = lambda k: f.port("cooler", *static.HeatExchanger.port(co, k))
        P = {q[0]: f.port("comp", q[1], q[2])[0] for q in C.OverhungTurbo.ports(c)}
        # --- 吸込: フィルタ → 吸込調節弁 → 圧縮機 ---
        D = c["dns"]
        ff = Valve.ff(f.val("v_in", "valve", dict(form="バタフライ弁", act="空気作動")))
        q = f.joint("s1", "吸込調節弁 出口側", P["suc"], X, D, "10K", extra=ff + f.val("g_s2", "gasket")["t"])
        q = f.valve("v_in", "吸込調節弁", q, X, Z, D, "10K", "バタフライ弁", "空気作動")
        q = f.joint("s2", "吸込調節弁 入口側", q, X, D, "10K", second=True)
        f.add("fil", "filter", "吸込フィルタ", (tp(q), X, Z), dict(D=max(560, 1.5 * D), H=600, h=110), dn=D)
        # --- 吐出 → 伸縮継手 → 後部冷却器 ---
        D = c["dnd"]
        q = f.joint("d1", "吐出口", P["dis"], Z, D, "20K")
        vb = f.val("bel", "bellows", dict(L=240))
        f.add("bel", "bellows", "伸縮継手", (tp(q), Z, X), dict(L=240), dn=D, cls="20K")
        q = f.joint("d2", "伸縮継手 出口", q + A((0, 0, vb["L"])), Z, D, "20K")
        s2 = f.joint("c1", "冷却器 ガス入口", cp("S2")[0], Z, D, "10K")
        z1 = max(q[2], s2[2]) + r(D, "20K") + 30
        P1 = _over(q, s2, z1, D)
        f.line("l_d1", "吐出配管", P1, D, "20K", "10K", st="d")
        # --- 冷却器 → 逆止弁 → 安全弁 → 送出 ---
        s1 = f.joint("c2", "冷却器 ガス出口", cp("S1")[0], Z, D, "10K")
        z2 = max(s1[2] + r(D, "10K") + 30, zt + V["panel"]["H"] + PIPE[D][0] / 2 + 160)
        xa = s1[0] - 1.5 * D - 60
        f.line("l_d2", "冷却器出口配管", [s1, (s1[0], s1[1], z2), (xa, s1[1], z2)], D, "10K", "20K", st="c")
        e = f.joint("d3", "逆止弁 入口", (xa, s1[1], z2), mX, D, "20K")
        e = f.valve("v_ck", "吐出逆止弁", e, mX, Z, D, "20K", "逆止弁")
        e = f.joint("d4", "逆止弁 出口", e, mX, D, "20K")
        e = _psv(f, "psv", "安全弁 PSV-1", "te2b", "吐出ティー", e, mX, D, 80)
        e = f.joint("d5", "ティー 出口", e, mX, D, "20K")
        f.line("l_out", "送出配管", [e, (e[0] - 420, e[1], z2)], D, "20K", "20K", st="c")
        _water(f, "cooler")
        # --- 計装・配線 ---
        T = lambda t: P1[1] + (P1[2] - P1[1]) * t                         # 上の水平な区間の点
        f.gauge("pg1", "圧力計 PI-1（吐出）", T(.35), Z, X, D, _hyd(.2), ("l_d1",))
        te1 = f.thermo("te1", "温度計 TE-1（吐出）", T(.5), X, mZ, D, ("l_d1",))
        te2 = f.thermo("te2", "温度計 TE-2（冷却器出口）", (s1[0], s1[1], (s1[2] + z2 - D) / 2), mY, mZ, D, ("l_d2",))
        f.gauge("pg2", "圧力計 PI-2（送出）", (e[0] - 210, e[1], z2), mY, Z, D, _hyd(.2), ("l_out",))
        _wiring(f, V, pl, zt, (("TE-1", te1, "te1"), ("TE-2", te2, "te2")), T(.75), "l_d1", D, "吐出")
        _power(f, V, pl, zt, (min(world(pl["motor"], static.Motor.tbox(V["motor"]))[0], pl["panel"][0][0] + V["panel"]["W"] / 2 - 90), pl["panel"][0][1] - V["panel"]["D"] / 2 + 15), None, diag=True)
        return f


def _over(a, b, z, D):
    """上を向いた口 a から、高さ z を通って、上を向いた口 b へ下りる経路。横のずれが小さく直角に曲げられない時は、斜めに渡す"""
    a, b = A(a, float), A(b, float)
    p, q = A((a[0], a[1], z)), A((b[0], b[1], z))
    m = [] if min(abs(q - p)[:2]) < 3 * D + 10 else [A((a[0], b[1], z))]
    return [a, p, *m, q, b]


def _water(f, k, sfx="", nm=""):
    """冷却水の入口管（弁付き）と出口管。架台の +Y 側へ出す"""
    from .fitout import ax, rise as r
    V = f.V
    b, co = V["base"], V[k]
    cp = lambda q: f.port(k, *static.HeatExchanger.port(co, q))
    d2 = co["dn2"]
    yo = max(b["W"] / 2 + 80, max(cp(q)[0][1] for q in ("T1", "T2")) + r(d2, "10K") + 5)
    for q, n, i in (("T1", "入口", "1"), ("T2", "出口", "2")):
        p, d = cp(q)
        d = ax(d)
        p = f.joint(f"w{i}{sfx}", f"冷却水{n}{nm}", p, d, d2, "10K")
        z = p[2] + d[2] * r(d2, "10K")
        f.line(f"l_w{i}{sfx}", f"冷却水 {n}管{nm}", [p, (p[0], p[1], z), (p[0], yo, z)][:: 1 if i == "2" else -1], d2, st="c")
        if i == "1":
            e = f.joint("w3" + sfx, "冷却水入口弁" + nm, (p[0], yo, z), Y, d2, "10K")
            f.valve("v_w" + sfx, "冷却水入口弁" + nm, e, Y, Z, d2, "10K", "仕切弁")


def _wiring(f, V, pl, zt, sig, tap, on, dn, what):
    """圧縮機と冷却器の間の通路に沿うラックと、+X 側の端に置く圧力伝送器・中継箱、制御盤までの配線。
    sig: [(名称, 下を向いた電線口, iid)]、tap: 圧力を取る配管上の点（+X 側へ取り出す）"""
    b, pn, co = V["base"], V["panel"], V["cooler"]
    hs = 120
    xp, yp = pl["panel"][0][0] + pn["W"] / 2, pl["panel"][0][1]
    ytr = b["W"] / 2 - co["Di"] - 2 * co["t"] - 90 - 45 - 125             # 標準の位置の冷却器の手前
    xe = b["L"] / 2
    p, d, el, ed = f.pt("pt1", f"圧力伝送器 PT-1（{what}）", (xe - 85, ytr, zt), X)
    a = f.snap(on, A(tap, float), X) + A((PIPE[dn][0] / 2, 0, 0))
    m = p + A(d, float) * 47
    f.tube("im1", "導圧管（PT-1）", [a, (p[0], a[1], a[2]), (p[0], m[1], a[2]), m, p], ("pt1", on))
    x0, x1 = xp + 70, xe - 250
    f.add("tray", "tray", "ケーブルラック", (((x0 + x1) / 2, ytr, zt + hs), Z, X), dict(W=150, hs=hs), L=x1 - x0)
    g = f.jbox("jb", "中継端子箱 JB-1", (xe - 300, 50 - b["W"] / 2, zt), X, 600, len(sig) + 2)
    for i, (nm, q, k) in enumerate(sig):                                  # 温度計: いったん下げて、通路の上からラックへ下ろす
        q, G, y, zc = A(q, float), g[i], ytr - 15 + 18 * i, zt + hs + 26 + 14 * i
        zh, xl = q[2] - 130, max(q[0], pl["comp"][0][0]) + 420 + 25 * i if q[2] > 1.4 * pl["cooler"][0][2] and q[1] < ytr else q[0]
        L = [q, (q[0], q[1], zh), (xl, q[1], zh), (xl, y, zh), (xl, y, zc), (G[0], y, zc), (G[0], G[1], zc), G]
        f.cable(f"cb{i + 1}", f"計装ケーブル（{nm}）", [p for p, n in zip(L, [*L[1:], None]) if n is None or np.abs(np.subtract(p, n)).max() > 1], (k, "jb", "tray"))
    n = len(sig)
    G, zc = g[n], zt + hs + 26 + 14 * n
    a = A(el, float) + A(ed, float) * 40
    f.cable(f"cb{n + 1}", "計装ケーブル（PT-1）", [el, a, (a[0], a[1], zc), (G[0], a[1], zc), (G[0], G[1], zc), G], ("pt1", "jb", "tray"))
    G, zc = g[n + 1], zt + hs + 26 + 14 * n + 32
    f.cable("cb_m", "計装ケーブル（JB-1〜制御盤）", [G, (G[0], G[1], zc), (G[0], ytr + 40, zc), (xp + 70, ytr + 40, zc), (xp + 70, yp, zc), (xp, yp, zc)], ("jb", "panel", "tray"), "計装 CVVS 2sq-10C", 17.0)


UNITS.update({u.type: u for u in (OverhungUnit,)})
