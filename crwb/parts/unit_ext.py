"""圧縮機本体を 1 個の部品（comp）で表す機種: 片持ち 1 軸ターボ、竪型レシプロ。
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
        # --- 冷却器 → 安全弁 → 逆止弁 → 送出（逆止弁が閉じたまま固着しても、圧縮機の側を守れる並び） ---
        s1 = f.joint("c2", "冷却器 ガス出口", cp("S1")[0], Z, D, "10K")
        z2 = max(s1[2] + r(D, "10K") + 30, zt + V["panel"]["H"] + PIPE[D][0] / 2 + 160)
        xa = s1[0] - 1.5 * D - 60
        f.line("l_d2", "冷却器出口配管", [s1, (s1[0], s1[1], z2), (xa, s1[1], z2)], D, "10K", "20K", st="c")
        e = f.joint("d3", "ティー 入口", (xa, s1[1], z2), mX, D, "20K")
        e = _psv(f, "psv", "安全弁 PSV-1", "te2b", "吐出ティー", e, mX, D, 80)
        e = f.joint("d4", "逆止弁 入口", e, mX, D, "20K")
        e = f.valve("v_ck", "吐出逆止弁", e, mX, Z, D, "20K", "逆止弁")
        e = f.joint("d5", "逆止弁 出口", e, mX, D, "20K")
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


def _water(f, k, sfx="", nm="", d_=Y):
    """冷却水の入口管（弁付き）と出口管。架台の外（d_ の側: Y か X）へ出す"""
    from .fitout import ax, rise as r
    V = f.V
    b, co = V["base"], V[k]
    cp = lambda q: f.port(k, *static.HeatExchanger.port(co, q))
    d2 = co["dn2"]
    j = 1 if d_ == Y else 0
    yo = max(b["WL"[1 - j]] / 2 + 80, max(cp(q)[0][j] for q in ("T1", "T2")) + r(d2, "10K") + 5)
    out = lambda p, z: (p[0], yo, z) if j else (yo, p[1], z)
    for q, n, i in (("T1", "入口", "1"), ("T2", "出口", "2")):
        p, d = cp(q)
        d = ax(d)
        p = f.joint(f"w{i}{sfx}", f"冷却水{n}{nm}", p, d, d2, "10K")
        z = p[2] + d[2] * r(d2, "10K")
        f.line(f"l_w{i}{sfx}", f"冷却水 {n}管{nm}", [p, (p[0], p[1], z), out(p, z)][:: 1 if i == "2" else -1], d2, st="c")
        if i == "1":
            e = f.joint("w3" + sfx, "冷却水入口弁" + nm, out(p, z), d_, d2, "10K")
            f.valve("v_w" + sfx, "冷却水入口弁" + nm, e, d_, Z, d2, "10K", "仕切弁")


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


class VerticalUnit(Unit):
    """軸端（1 列の側）が -X。吸込は -Y、吐出は +Y。1 段の吐出管は 2 段の吐出管の上を越え、軸端と反対の端に置いた中間冷却器へ下りる"""
    type, name = "unit_vrecip", "竪型レシプロ圧縮機ユニット"
    desc = "竪型 2 列 2 段・無給油レシプロ。低速の電動機で直接駆動し、脈動防止容器 4 個、中間冷却器、後部冷却器を搭載"
    movable = ("cooler", "cooler2", "panel")
    fixed = {("comp", "n"): "1 列を 1 段とする 2 段の構成なので、列数は変えられません"}
    rotor_na = "圧縮機本体は外形の型のため、クランク軸の太さと軸受の位置が決まっていません。危険速度とねじり振動は製造者の計算によります。"
    spec = dict(kind="recip", gas="Air", ps=0.1013, pd=0.80, ts=25.0, q_req=11.0, rpm=590, power_rated=75, t_cool=40.0)
    parts = [
        ("base", "base", "共通架台", dict(L=3500, W=2500, sec="H250x250", nc=6)),
        ("motor", "motor", "主電動機", dict(hc=315, D=620, L=780, ds=85, ls=140, kW=75)), ("coupling", "coupling", "軸継手", dict(D=300, L=260, d=101)), ("ped_m", "pedestal", "電動機座", {}),
        ("comp", "vrecip", "竪型レシプロ圧縮機", dict(n=2, pitch=780, Lg=500, B1=300, B2=176, dns1=150, dnd1=100, dns2=100, dnd2=80, hn=350, cls="10K")), ("ped_c", "pedestal", "圧縮機座", {}),
        ("bs1", "bottle", "1段吸込 脈動防止容器", dict(Di=320, t=9, TL=540, cls="10K", proj=100)), ("bd1", "bottle", "1段吐出 脈動防止容器", dict(Di=370, t=9, TL=560, cls="10K", proj=100, x2=-120)),
        ("bs2", "bottle", "2段吸込 脈動防止容器", dict(Di=320, t=9, TL=540, cls="10K", proj=100)), ("bd2", "bottle", "2段吐出 脈動防止容器", dict(Di=320, t=9, TL=540, cls="10K", proj=100, x2=-120)),
        ("cooler", "hx", "中間冷却器", dict(Di=250, L=1200, nt=48, fin=2.5, dn1=100, dn2=50, hs=520)), ("cooler2", "hx", "後部冷却器", dict(Di=200, L=1100, nt=36, fin=2.5, dn1=80, dn2=50, hs=430, Lc=130)),
        ("panel", "panel", "制御盤", dict(W=560, D=260, H=1300)),
    ]

    @staticmethod
    def _zs(V):
        return base_top(V["base"]) + max(V["comp"]["hc"], V["motor"]["hc"]) + 60

    @classmethod
    def links(cls, V):
        c, m = V["comp"], V["motor"]
        zt, zs = base_top(V["base"]), cls._zs(V)
        q = lambda k, a=None: dict(dn1=c[k], dn2=a or c[k], cls=c["cls"])
        return {"comp": dict(n=2), "coupling": dict(d=max(m["ds"], c["ds"]) + 1, L=round(m["ls"] + GAP + .55 * c["ls"], 1)), "ped_m": dict(H=zs - m["hc"] - zt, L=m["L"] * .9, W=m["D"]),
                "ped_c": dict(H=zs - c["hc"] - zt, L=round(C.VerticalRecip.geo(c)["L"] + 90), W=c["Wf"] + 190), "bs1": q("dns1"), "bd1": q("dnd1"), "bs2": q("dns2", V["cooler"]["dn1"]), "bd2": q("dnd2"),
                "cooler": dict(dn1=c["dnd1"]), "cooler2": dict(dn1=c["dnd2"])}

    @classmethod
    def _yo(cls, V):
        """吐出管が下りる位置（圧縮機の中心から）。脈動防止容器の外側の口の先"""
        from .fitout import rise
        c = V["comp"]
        w = lambda b: 2 * (b["proj"] + b["Di"] / 2 + b["t"])
        return max(c["hn"] + 9 + w(V["bd" + i]) + rise(c["dnd" + i], c["cls"], 20) for i in "12")

    @classmethod
    def place(cls, V):
        from .piping import Bottle
        b, c, m, k1, k2 = (V[k] for k in ("base", "comp", "motor", "cooler", "cooler2"))
        g, zt, zs = C.VerticalRecip.geo(c), base_top(b), cls._zs(V)
        xm = -b["L"] / 2 + 60 + m["L"] * 1.13
        xc = xm + m["ls"] + GAP - C.VerticalRecip.shaft(c)[0]
        pc = ((xc, 0, zs - c["hc"]), Z, X)
        out = {"base": ((0, 0, 0), Z, X), "motor": ((xm, 0, zs), Z, X), "ped_m": ((xm - m["L"] / 2, 0, zt), Z, X), "coupling": ((xm + 8, 0, zs), Z, X), "comp": pc, "ped_c": ((xc, 0, zt), Z, X), "panel": _panel(b, V["panel"], zt)}
        for k, p, d, *_ in C.VerticalRecip.ports(c):                      # 容器はシリンダの口に直付け（すきまはガスケットの厚さ）
            o = world(pc, p) + A(d) * cls.TG
            out["b" + k[0] + k[-1]] = (tuple(o), tuple(d), X)
        xi = xc + max(g["L"] / 2 + 60, g["x"][-1] + V["bd2"]["TL"] / 2 + V["bd2"]["Di"] / 4 + 20) + k1["Di"] / 2 + k1["t"] + 60
        out["cooler"] = ((xi, -k1["L"] / 2, zt + k1["hs"]), Y, mX)
        out["cooler2"] = ((xi - static.HeatExchanger.port(k2, "S2")[0][2], cls._yo(V), zt + k2["hs"]), X, Y)
        return out                                                       # 後部冷却器の入口は中間冷却器の軸の真横。吐出管に横引きを作り、熱伸びを逃がす

    TG = 4.5                                                             # ガスケットの厚さ（初期値）

    @classmethod
    def flow(cls, V, pl):
        c = V["comp"]
        w = lambda *p: world(pl["comp"], p).tolist()
        out = []
        for i, x in enumerate(C.VerticalRecip.geo(c)["x"], 1):
            g = C.VerticalRecip.geo(c)
            z, B = (g["z1"] + g["z2"]) / 2, c[f"B{i}"]
            out += [(f"{i}段吸込", [w(x, -c["hn"], z), w(x, -B / 2, z)], "s" if i == 1 else "c"), (f"{i}段圧縮", [w(x, -B / 2, z), w(x, 0, z + .25 * c["Hc"]), w(x, B / 2, z)], "x"), (f"{i}段吐出", [w(x, B / 2, z), w(x, c["hn"], z)], "d")]
        return out + [_cooler_flow(V, pl, "cooler", "中間冷却"), _cooler_flow(V, pl, "cooler2", "後部冷却")]

    @staticmethod
    def fitout(V, pl, lay=None):
        from .fitout import Fit, _hyd, _power, _psv, rise as r, tp
        from .piping import Bottle, Valve
        f = Fit(V, pl, lay)
        b, c, pn = V["base"], V["comp"], V["panel"]
        zt, cl = base_top(b), c["cls"]
        f.cooler("cooler", "中間冷却器")
        f.cooler("cooler2", "後部冷却器")
        cp = lambda i, k: f.port(i, *static.HeatExchanger.port(V[i], k))[0]
        P = {q[0]: f.port("comp", q[1], q[2])[0] for q in C.VerticalRecip.ports(c)}
        top = lambda i: f.port(i, (V[i]["x2"], 0, 2 * Bottle.zc(V[i])), (0, 0, 1))[0]
        for i, n in (("1", "1段"), ("2", "2段")):
            f.joint("ns" + i, f"{n}吸込口", P["suc" + i], mY, c["dns" + i], cl)
            f.joint("nd" + i, f"{n}吐出口", P["dis" + i], Y, c["dnd" + i], cl)
        yo = pl["cooler2"][0][1] if not f.moved("cooler2") else VerticalUnit._yo(V)

        def sup(k, nm, ln, p, D):
            if ln not in f.lay["rt"]:
                f.add(k, "support", nm, (tp(p), Z, X), {}, on=(ln,), dn=D, H=round(float(p[2] - zt), 1))
        # --- 1 段吸込: フィルタ → 入口弁 → 脈動防止容器 ---
        D = c["dns1"]
        q = f.joint("s1", "1段吸込容器 入口", top("bs1"), mY, D, cl)
        zp, ys, xs = q[2], q[1] - r(D, cl, 20), q[0] - 1.5 * D - 200
        f.line("l_s1", "1段吸込配管", [(xs, ys, zp), (q[0], ys, zp), q], D, "10K", cl, st="s")
        ff = Valve.ff(f.val("v_in", "valve", dict(form="バタフライ弁")))      # 軽い弁にして、張り出しの振動を抑える
        e = f.joint("s2", "入口弁 出口側", (xs, ys, zp), mX, D, "10K", extra=ff + f.val("g_s3", "gasket")["t"])
        e = f.valve("v_in", "入口弁", e, mX, Z, D, "10K", "バタフライ弁")
        e = f.joint("s3", "入口弁 入口側", e, mX, D, "10K", second=True)
        f.add("fil", "filter", "吸込フィルタ", (tp(e), mX, Z), dict(D=400, H=420), dn=D)
        sup("sp1", "吸込配管サポート", "l_s1", (xs + 60, ys, zp), D)
        f.gauge("pg1", "圧力計 PI-1（1段吸込）", (xs + 145, ys, zp), Z, mY, D, .25, ("l_s1",))
        # --- 1 段吐出 → 安全弁 → 中間冷却器 ---
        D = c["dnd1"]
        q = f.joint("d1", "1段吐出容器 出口", top("bd1"), Y, D, cl)
        zh = zp + max(3 * D + 20, PIPE[D][0] / 2 + PIPE[c["dnd2"]][0] / 2 + 60)
        x1 = q[0] + r(D, "20K")
        f.line("l_d1", "1段吐出配管 A", [q, (q[0], yo, zp), (q[0], yo, zh), (x1, yo, zh)], D, cl, "20K", st="d")
        e = f.joint("d2", "1段ティー 入口", (x1, yo, zh), X, D, "20K")
        e = _psv(f, "psv1", "1段安全弁 PSV-1", "te1b", "1段吐出 ティー", e, X, D, 50)
        e = f.joint("d3", "1段ティー 出口", e, X, D, "20K")
        s2 = f.joint("c1", "中間冷却器 ガス入口", cp("cooler", "S2"), Z, D, "10K")
        L1 = [e, (s2[0], yo, zh), (s2[0], s2[1], zh), s2]
        f.line("l_d1b", "1段吐出配管 B", L1, D, "20K", "10K", st="d")
        T = lambda t: (s2[0], yo + (s2[1] - yo) * t, zh)
        f.gauge("pg2", "圧力計 PI-2（1段吐出）", T(.42), Z, X, D, .6, ("l_d1b",))
        te1 = f.thermo("te1", "温度計 TE-1（1段吐出）", (s2[0], s2[1], s2[2] + .45 * (zh - s2[2])), Y, mZ, D, ("l_d1b",))
        # --- 中間冷却器 → 2 段吸込 ---
        s1 = f.joint("c2", "中間冷却器 ガス出口", cp("cooler", "S1"), Z, D, "10K")
        q = f.joint("s4", "2段吸込容器 入口", top("bs2"), mY, D, cl)
        y2 = min(q[1] - r(D, cl, 20), s1[1] - 3 * D - 10)
        f.line("l_s2", "2段吸込配管", [s1, (s1[0], s1[1], zp), (s1[0], y2, zp), (q[0], y2, zp), q], D, "10K", cl, st="c")
        te2 = f.thermo("te2", "温度計 TE-2（2段吸込）", (s1[0], s1[1], (s1[2] + zp) / 2), Y, mZ, D, ("l_s2",))
        # --- 2 段吐出 → 後部冷却器 → 安全弁 → 逆止弁 → 送出 ---
        D = c["dnd2"]
        q = f.joint("d4", "2段吐出容器 出口", top("bd2"), Y, D, cl)
        s2 = f.joint("c3", "後部冷却器 ガス入口", cp("cooler2", "S2"), Z, D, "10K")
        f.line("l_d2", "2段吐出配管", [q, (q[0], s2[1], q[2]), (s2[0], s2[1], q[2]), s2], D, cl, "10K", st="d")
        te3 = f.thermo("te3", "温度計 TE-3（2段吐出）", (s2[0], s2[1], s2[2] + .6 * (q[2] - s2[2])), mY, mZ, D, ("l_d2",))
        s1 = f.joint("c4", "後部冷却器 ガス出口", cp("cooler2", "S1"), Z, D, "10K")
        z2 = s1[2] + r(D, "10K") + 5                                    # 低い所を通し、支えを短くして振動を抑える
        xa = s1[0] - r(D, "20K") - 20
        f.line("l_d2b", "冷却器出口配管", [s1, (s1[0], s1[1], z2), (xa, s1[1], z2)], D, "10K", "20K", st="c")
        e = f.joint("d5", "2段ティー 入口", (xa, s1[1], z2), mX, D, "20K")
        e = _psv(f, "psv2", "2段安全弁 PSV-2", "te2b", "2段吐出 ティー", e, mX, D, 40)
        e = f.joint("d6", "逆止弁 入口", e, mX, D, "20K")
        e = f.valve("v_ck", "吐出逆止弁", e, mX, Z, D, "20K", "逆止弁")
        e = f.joint("d7", "逆止弁 出口", e, mX, D, "20K")
        xo = e[0] - 345
        f.line("l_out", "送出配管", [e, (xo, e[1], z2), (xo, max(b["W"] / 2 + 80, e[1] + r(D, "20K") + 5), z2)], D, "20K", "20K", st="c")
        sup("sp2", "送出配管サポート", "l_out", (e[0] - 160, e[1], z2), D)
        f.gauge("pg3", "圧力計 PI-3（送出）", (e[0] - 90, e[1], z2), Z, Y, D, _hyd(1.0), ("l_out",))
        _water(f, "cooler", d_=X, nm="（中間冷却器）")
        _water(f, "cooler2", "2", "（後部冷却器）")
        _wiring2(f, V, pl, zt, (("TE-1", te1, "te1"), ("TE-2", te2, "te2"), ("TE-3", te3, "te3")), (e[0] - 215, e[1], z2), "l_out", D)
        return f


def _wiring2(f, V, pl, zt, sig, tap, on, dn):
    """竪型レシプロの計装・配線。圧縮機と後部冷却器の間の通路にラックを通し、制御盤と後部冷却器の間に圧力伝送器と中継箱を置く"""
    from .fitout import _power
    b, pn, c = V["base"], V["panel"], V["comp"]
    hs = 120
    xp, yp = pl["panel"][0][0] + pn["W"] / 2, pl["panel"][0][1]
    ytr = (c["Wf"] + 190) / 2 + 110
    xr = pl["comp"][0][0] + C.VerticalRecip.geo(c)["L"] / 2
    p, d, el, ed = f.pt("pt1", "圧力伝送器 PT-1（吐出）", (xp + 470, yp - 90, zt), mX)
    a = f.snap(on, A(tap, float), mY) - A((0, PIPE[dn][0] / 2, 0))
    m = p + A(d, float) * 47
    f.tube("im1", "導圧管（PT-1）", [a, (a[0], m[1], a[2]), (p[0], m[1], a[2]), m, p] if abs(a[1] - m[1]) > 25 else [a, (p[0], a[1], a[2]), m, p], ("pt1", on))
    x0, x1 = xp + 70, xr
    f.add("tray", "tray", "ケーブルラック", (((x0 + x1) / 2, ytr, zt + hs), Z, X), dict(W=150, hs=hs), L=x1 - x0)
    g = f.jbox("jb", "中継端子箱 JB-1", (xp + 250, b["W"] / 2 - 60, zt), mX, 600, len(sig) + 2)
    lv = lambda i: (ytr - 45 + 18 * i, zt + hs + 26 + 14 * i)
    for i, (nm, q, k) in enumerate(sig):
        q, G, (y, zc) = A(q, float), g[i], lv(i)
        xk = q[0] if k == "te3" else xr + 40 + 25 * i                       # 中間冷却器の側の温度計は、圧縮機の端との間を下ろす
        L = [q, (q[0], q[1], zc)] if k == "te3" else [q, (q[0], q[1], q[2] - 110), (xk, q[1], q[2] - 110), (xk, q[1], zc)]
        f.cable(f"cb{i + 1}", f"計装ケーブル（{nm}）", [*L, (xk, y, zc), (G[0], y, zc), (G[0], G[1], zc), G], (k, "jb", "tray"))
    n = len(sig)
    G, (y, zc) = g[n], lv(n)
    a = A(el, float) + A(ed, float) * 40
    f.cable(f"cb{n + 1}", "計装ケーブル（PT-1）", [el, a, (a[0], a[1], zc), (G[0], a[1], zc), (G[0], G[1], zc), G], ("pt1", "jb", "tray"))
    G, zc = g[n + 1], zt + hs + 26 + 14 * n + 32
    f.cable("cb_m", "計装ケーブル（JB-1〜制御盤）", [G, (G[0], G[1], zc), (G[0], ytr + 40, zc), (xp + 70, ytr + 40, zc), (xp + 70, yp, zc), (xp, yp, zc)], ("jb", "panel", "tray"), "計装 CVVS 2sq-10C", 17.0)
    _power(f, V, pl, zt, (min(world(pl["motor"], static.Motor.tbox(V["motor"]))[0], xp - 90), yp - pn["D"] / 2 + 15), None, diag=True)


UNITS.update({u.type: u for u in (OverhungUnit, VerticalUnit)})
