"""複合ユニット（スクリュ / ターボ / レシプロ）。部品の構成、連動寸法、配置を定義する。
ユニット座標: X=軸方向, Y=幅方向, Z=上。原点は架台下面の中心。"""
from __future__ import annotations
import json, math
from functools import lru_cache
import numpy as np
from ..core import REGISTRY
from ..standards import HBEAM, flange, PIPE
from .profile import rotor_profiles
from . import screw, turbo, recip, static, piping, inst, structure, exchanger, machine, compressor  # noqa: F401 登録

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
mX, mY, mZ = (-1, 0, 0), (0, -1, 0), (0, 0, -1)


def base_top(b):
    return HBEAM[b["sec"]][0] + b["tp"]


def gap(V, k):
    """継手 k のガスケット厚さ（付属品を解決していない時は標準値）"""
    return V.get("g_" + k, {}).get("t", 4.5)


def head_top(v):
    """縦型容器 N2 フランジ面の TL からの高さ"""
    return v["TL"] + v["Di"] / 4 + v["th"] + v["proj"]


class Unit:
    type = name = ""
    desc = ""
    parts: list = []          # (iid, 部品種別, 表示名, 初期値)
    spec: dict = {}

    @classmethod
    def links(cls, V):
        """連動寸法 {iid: {key: 値}}。V は {iid: values}"""
        return {}

    @classmethod
    def place(cls, V):
        """{iid: (原点, z軸方向, x軸方向)}"""
        return {}

    fixed: dict = {}          # {(iid, key): 理由} この機種では変えられない寸法。連動を解除できない
    rotor_na = ""             # 危険速度を計算できない理由
    movable: tuple = ()       # 配置検討で動かせる機器（iid）
    swap: dict = {}           # {機器: [配管]} 機器を動かした時に、自由経路の配管へ置き換える本体配管

    fitout = None             # 標準の付属品を作る関数 (V, 配置, 配置案) → fitout.Fit。None の時は fitout.FIT から選ぶ

    @classmethod
    def reroute(cls, V, pl):
        """置き換えた本体配管の標準経路 {iid: 点列（ユニット座標）}"""
        return {}

    @classmethod
    def flow(cls, V, pl):
        """流れの可視化用経路 [(名称, 点列, 状態)]。状態 s=吸込 / d=吐出 / c=冷却後"""
        return []


def world(pl, p):
    o, z, x = (np.array(k, float) for k in pl)
    y = np.cross(z, x)
    return o + p[0] * x + p[1] * y + p[2] * z


def pipe_points(v):
    """本体配管の折れ線（部品座標）。配管スプールと自由経路の両方に使える"""
    return np.array(v["path"], float) if isinstance(v["path"], (list, tuple)) else static.Pipe.points(v)


def _pipe_flow(name, V, pl, iid, st):
    pts = pipe_points(V[iid])
    return (name, [world(pl[iid], q).tolist() for q in pts], st)


class ScrewUnit(Unit):
    type, name = "unit_screw", "スクリュ圧縮機ユニット"
    desc = "油冷式スクリュ。電動機直結、油分離器・油クーラ・制御盤を共通架台に搭載"
    movable, swap = ("sep", "cooler", "panel"), {"sep": ("p_dis", "p_out")}
    spec = dict(kind="screw", gas="Air", ps=0.1013, pd=0.80, ts=30.0, q_req=14.5, rpm=2960, power_rated=110, oil=True)
    parts = [
        ("base", "base", "共通架台", dict(L=2900, W=1500)),
        ("male", "screw_male", "雄ロータ", {}), ("female", "screw_female", "雌ロータ", {}),
        ("casing", "screw_casing", "ロータケーシング", dict(ext="あり")), ("cover_d", "screw_cover", "吐出側軸受カバー", dict(ext="あり")), ("cover_s", "screw_cover", "吸込側軸受カバー", dict(ds=80, ext="あり")),
        ("motor", "motor", "主電動機", dict(kW=110)), ("coupling", "coupling", "軸継手", {}), ("ped_m", "pedestal", "電動機座", {}), ("ped_c", "pedestal", "圧縮機座", dict(L=260, W=420)),
        ("sep", "vessel", "油分離器", dict(Di=560, TL=950, z1=700, a1=180, hs=330, dn1=80, dn2=80, dn3=40, a3=90, cls="20K", dn4=40, lg="あり")),
        ("cooler", "hx", "油クーラ", dict(Di=220, L=1300, nt=52, do=19, fin=3.6, dn1=40, dn2=50, hs=390)),
        ("p_suc", "pipe", "吸込配管", dict(dn=150, path="zx", l1=380, l2=-620, ends="10K")),
        ("p_dis", "pipe", "吐出配管", dict(dn=80, path="zxzx", ends="20K")), ("p_out", "pipe", "送出配管", dict(dn=80, path="zx", l1=180, l2=-560, ends="20K")),
        ("panel", "panel", "制御盤", dict(W=560, D=260, H=1200)),
    ]

    @classmethod
    def links(cls, V):
        m, c, b, s = V["male"], V["casing"], V["base"], V["sep"]
        r = rotor_profiles(m["D"], m["A"], m["z1"], m["z2"])
        cl = 0.001 * m["D"]
        shaft = max(base_top(b) + c["hd"] + 1.5 * 80 + 60, base_top(b) + 480)
        x_noz = cls._x0(V) + cls._zd(c)
        x_sep = cls._xs(V)
        z_n1 = base_top(b) + s["hs"] + s["z1"]
        leg = -(c["hd"] and 1.5 * V["p_dis"]["dn"] + flange(V["p_dis"]["dn"], "20K")[4] + 20)
        return {
            "female": {k: m[k] for k in ("D", "A", "L", "z1", "z2", "wrap")},
            "casing": dict(b1=round(m["D"] + 2 * cl, 2), b2=round(2 * r["R2"] + 2 * cl, 2), A=m["A"], L=m["L"]),
            "cover_d": dict(A=m["A"], Ro1=c["b1"] / 2 + c["t"] + c["fw"], Ro2=c["b2"] / 2 + c["t"] + c["fw"], H=max(m["lj"] - c["tw"] + V["cover_d"]["te"] + 10, 95)),
            "cover_s": dict(A=m["A"], Ro1=c["b1"] / 2 + c["t"] + c["fw"], Ro2=c["b2"] / 2 + c["t"] + c["fw"], H=max(m["lj"] + V["cover_s"]["te"] + 5, 95), ds=min(m["dd"] + 10, m["A"] - 30)),
            "coupling": dict(d=max(m["dd"], V["motor"]["ds"]) + 1, D=round(3.1 * m["dd"]), L=max(2 * (m["ld"] - 38), 60)),
            "ped_m": dict(H=shaft - V["motor"]["hc"] - base_top(b), L=V["motor"]["L"] * .9, W=V["motor"]["D"] * 1.05),
            "ped_c": dict(H=shaft - c["b1"] / 2 - c["t"] - c["fw"] - base_top(b), L=60, W=360),
            "p_suc": dict(dn=c["dns"]), "p_out": dict(dn=s["dn2"]),
            "p_dis": dict(dn=c["dnd"], l1=leg, l2=max((x_sep - s["Di"] / 2 - s["t"] - s["proj"] - x_noz) * .5, 260), l3=z_n1 - (shaft - c["hd"] - gap(V, "dis") + leg),
                          l4=max(x_sep - s["Di"] / 2 - s["t"] - s["proj"] - x_noz - max((x_sep - s["Di"] / 2 - s["t"] - s["proj"] - x_noz) * .5, 260), 140) - gap(V, "n1")),
            "sep": dict(dn1=c["dnd"]),
        }

    @classmethod
    def reroute(cls, V, pl):
        s, c, b = V["sep"], V["casing"], V["base"]
        o = cls.parts[[q[0] for q in cls.parts].index("p_out")][3]
        sp = V["p_out"]
        a = np.array(world(pl["sep"], (0, 0, head_top(s) + gap(V, "n2"))))
        q0 = np.array(pl["p_dis"][0], float)
        n1, d1 = static.Vessel.port(s, "N1")
        n = world(pl["sep"], n1)
        d = world(pl["sep"], np.add(n1, d1)) - n
        n = n + d * gap(V, "n1")
        L = cls.links(V)["p_dis"]
        z, x = q0[2] + L["l1"], q0[0] + L["l2"]
        q = [q0, (q0[0], q0[1], z), (x, q0[1], z), (x, q0[1], n[2]), (x, n[1], n[2]), n]
        u = lambda k: sp[k] if isinstance(sp.get("path"), str) else o[k]
        return dict(p_dis=[np.round(k, 3) for k in q], p_out=[a, a + (0, 0, u("l1")), a + (u("l2"), 0, u("l1"))])

    @staticmethod
    def _zd(c):
        do = PIPE[c["dnd"]][0]
        return max(min(c["L"] - do / 2 - 4, c["L"] + c["tw"] - c["ft"] - do / 2 - 8), do / 2 + c["ft"])

    @staticmethod
    def _x0(V):
        """歯部吸込端の X"""
        return -V["base"]["L"] / 2 + V["motor"]["L"] * 1.13 + 40 + V["motor"]["ls"] + 10 + V["male"]["ld"] + V["male"]["lj"]

    @classmethod
    def _xs(cls, V):
        s = V["sep"]
        return max(V["base"]["L"] / 2 - s["Di"] / 2 - 120, cls._x0(V) + cls._zd(V["casing"]) + 640 + s["Di"] / 2 + s["proj"])

    @classmethod
    def place(cls, V):
        b, c, m, s = V["base"], V["casing"], V["male"], V["sep"]
        zt = base_top(b)
        zs = max(zt + c["hd"] + 1.5 * 80 + 60, zt + 480)
        x0, y0 = cls._x0(V), -b["W"] * .12
        A = c["A"]
        xm = A * c["b1"] / (c["b1"] + c["b2"])
        H = c["L"] + c["tw"]
        xf = x0 - m["lj"] - m["ld"]
        so = PIPE[c["dns"]][0]
        zsn = min(max(c["ft"] + so / 2 + 8, c["L"] * .28), H - c["ft"] - so / 2 - 8) if c["L"] > so + 2 * c["ft"] else c["L"] / 2
        xs = cls._xs(V)
        zsep = zt + s["hs"]
        mt = V["motor"]
        xmot = xf - 10 - mt["ls"]
        return {
            "base": ((0, 0, 0), Z, X),
            "male": ((x0, y0, zs), X, Y), "female": ((x0, y0 + A, zs), X, mY if m["z2"] % 2 else Y),
            "casing": ((x0, y0, zs), X, Y), "cover_d": ((x0 + H, y0, zs), X, Y), "cover_s": ((x0, y0, zs), mX, Y),
            "motor": ((xmot, y0, zs), Z, X), "coupling": ((xf - 5 - V["coupling"]["L"] / 2, y0, zs), Z, X),
            "ped_m": ((xmot - mt["L"] / 2, y0, zt), Z, X), "ped_c": ((x0 + c["ft"] / 2 + 15, y0 + A / 2, zt), Z, X),
            "sep": ((xs, y0 + xm, zsep), Z, X),
            "cooler": ((x0 - 420, b["W"] / 2 - 200, zt + V["cooler"]["hs"]), X, Y),
            "p_suc": ((x0 + zsn, y0 + xm, zs + c["hs"] + gap(V, "suc")), Z, X), "p_dis": ((x0 + cls._zd(c), y0 + xm, zs - c["hd"] - gap(V, "dis")), Z, X),
            "p_out": ((xs, y0 + xm, zsep + head_top(s) + gap(V, "n2")), Z, X),
            "panel": ((-b["L"] / 2 + V["panel"]["W"] / 2 + 60, b["W"] / 2 - V["panel"]["D"] / 2 - 30, zt), Z, mX),
        }

    @classmethod
    def flow(cls, V, pl):
        a, d, o = (_pipe_flow(*q) for q in (("吸込", V, pl, "p_suc", "s"), ("吐出", V, pl, "p_dis", "d"), ("送出", V, pl, "p_out", "c")))
        a = (a[0], a[1][::-1], "s")
        x = ("圧縮", [a[1][-1], world(pl["casing"], (V["casing"]["A"] / 2, 0, V["casing"]["L"] * .28)).tolist(), world(pl["casing"], (V["casing"]["A"] / 2, 0, V["casing"]["L"] * .9)).tolist(), d[1][0]], "x")
        s = V["sep"]
        sp = ("油分離", [d[1][-1], world(pl["sep"], (0, 0, s["z1"])).tolist(), o[1][0]], "d")
        return [a, x, d, sp, o]


class TurboUnit(Unit):
    type, name = "unit_turbo", "ターボ圧縮機ユニット"
    desc = "増速機内蔵型 2 段ターボ。1 本のピニオン軸の両端にインペラ、中間冷却器付き"
    movable = ("cooler", "panel")
    spec = dict(kind="turbo", gas="Air", ps=0.1013, pd=0.50, ts=25.0, q_req=125.0, rpm=22600, power_rated=630, r_load=0.7, t_cool=40.0)
    parts = [
        ("base", "base", "共通架台", dict(L=3200, W=1650, sec="H250x250", nc=6)),
        ("motor", "motor", "主電動機", dict(hc=355, D=680, L=900, ds=95, ls=150, kW=630)), ("coupling", "coupling", "軸継手", dict(D=210, L=480, d=95)), ("ped_m", "pedestal", "電動機座", {}),
        ("gear", "gearbox", "増速機ケーシング", dict(W=800, H=1020, hc=400, e=470)), ("ped_g", "pedestal", "増速機座", {}), ("pinion", "pinion", "ピニオン軸", dict(ls=180)),
        ("imp1", "impeller", "1段インペラ", dict(D2=320, b2=16, D1s=170, D1h=74, Lz=84, beta1=52)), ("imp2", "impeller", "2段インペラ", dict(D2=310, b2=8.5, D1s=134, D1h=70, Lz=62, beta1=52)),
        ("vol1", "volute", "1段スクロール", dict(D3=510, dv=150, dnd=200)), ("vol2", "volute", "2段スクロール", dict(D3=490, dv=105, dnd=150, D1=136)),
        ("cooler", "hx", "中間冷却器", dict(Di=480, L=1500, nt=210, fin=3.6, dn1=200, dn2=100, hs=670, proj=150)),
        ("panel", "panel", "制御盤", dict(W=600, D=280, H=1400)),
    ]

    @classmethod
    def links(cls, V):
        i1, i2, p, g, b = V["imp1"], V["imp2"], V["pinion"], V["gear"], V["base"]
        zs = cls._zs(V)
        zt = base_top(b)
        out = {"pinion": dict(di=i1["bore"], li=round(max(i1["Lz"] + i1["td"] + i1["hb"], i2["Lz"] + i2["td"] + i2["hb"]) + 4)), "imp2": dict(bore=i1["bore"]),
               "gear": dict(L=p["lg"] + 2 * p["lj"] + 60, bp=p["dj"] + 60), "ped_m": dict(H=zs - V["motor"]["hc"] - zt, L=V["motor"]["L"] * .9, W=V["motor"]["D"]),
               "ped_g": dict(H=zs - g["hc"] - zt, L=p["lg"] + 2 * p["lj"] + 140, W=g["W"] + 40), "coupling": dict(d=max(V["motor"]["ds"], g["ds"]) + 1)}
        for k, i in (("vol1", i1), ("vol2", i2)):
            out[k] = dict(D2=i["D2"], b3=round(i["b2"] * 1.05, 1), D1=round(i["D1s"] + 2, 1), Do=round(i["D2"] + 20), Ls=round(i["Lz"] + 2, 1), D3=max(V[k]["D3"], 1.55 * i["D2"]))
        return out

    @staticmethod
    def _zs(V):
        """低速軸心高さ"""
        return base_top(V["base"]) + max(V["gear"]["hc"], V["motor"]["hc"]) + 60

    @classmethod
    def _xg(cls, V):
        return -V["base"]["L"] / 2 + V["motor"]["L"] * 1.13 + 40 + V["motor"]["ls"] + V["coupling"]["L"] - 100 + V["gear"]["L"] / 2

    @classmethod
    def place(cls, V):
        p, g, b, m = V["pinion"], V["gear"], V["base"], V["motor"]
        zt, zs, xg, y0 = base_top(b), cls._zs(V), cls._xg(V), -b["W"] * .14
        zp = zs + g["e"]
        out = {"base": ((0, 0, 0), Z, X), "gear": ((xg, y0, zs), Z, X), "ped_g": ((xg, y0, zt), Z, X), "pinion": ((xg, y0, zp), X, Y)}
        xmot = xg - g["L"] / 2 - V["coupling"]["L"] + 100 - m["ls"]
        out["motor"] = ((xmot, y0, zs), Z, X)
        out["ped_m"] = ((xmot - m["L"] / 2, y0, zt), Z, X)
        out["coupling"] = ((xmot + 12, y0, zs), Z, X)
        s = p["lg"] / 2 + p["lj"] + p["ls"]
        for k, vk, sg in (("imp1", "vol1", 1), ("imp2", "vol2", -1)):
            i = V[k]
            back = i["td"] + i["hb"]
            x = xg + sg * (s + back)
            d = X if sg > 0 else mX
            out[k] = ((x, y0, zp), d, Y)
            out[vk] = ((x, y0, zp), d, cls._xup(V[vk], d))
        out["cooler"] = ((xg - 250, b["W"] / 2 - V["cooler"]["Di"] / 2 - 80, zt + V["cooler"]["hs"]), X, Y)
        out["panel"] = ((-b["L"] / 2 + V["panel"]["W"] / 2 + 60, b["W"] / 2 - V["panel"]["D"] / 2 - 30, zt), Z, mX)
        return out

    @staticmethod
    def _xup(v, d):
        """吐出フランジが真上を向く局所 x 軸"""
        a = -2 * math.pi * turbo.SWP
        s, c = math.sin(a), -math.cos(a)                                # 局所の吐出方向 (s, c)
        z = np.array(d, float)
        up = np.array([0, 0, 1.0])
        x = s * up + c * np.cross(up, z)                                # s*x + c*(z×x) = up
        return tuple(float(round(q, 12)) + 0.0 for q in x)

    @staticmethod
    def _dis(V, pl, k):
        """渦室吐出フランジの中心と向き（ユニット座標）"""
        v = V[k]
        a = -2 * math.pi * turbo.SWP
        c = v["D3"] / 2 + math.sqrt((v["dv"] / 2) ** 2 - (v["b3"] / 2 + 1) ** 2)
        d = np.array([math.sin(a), -math.cos(a), 0])
        p = np.array([c * math.cos(a), c * math.sin(a), v["b3"] / 2]) + d * v["Ld"]
        q = world(pl[k], p)
        return p, q, world(pl[k], p + d) - q

    @classmethod
    def flow(cls, V, pl):
        out = []
        ends = {}
        for k, nm in (("vol1", "1段"), ("vol2", "2段")):
            v = V[k]
            _, q, d = cls._dis(V, pl, k)
            Lz = v["b3"] + v["Lin"]
            inlet = [world(pl[k], (0, 0, Lz + 350)).tolist(), world(pl[k], (0, 0, v["b3"])).tolist()]
            r = v["D3"] / 2 + v["dv"] * .4
            arc = [world(pl[k], (r * math.cos(t), r * math.sin(t), v["b3"] / 2)).tolist() for t in np.linspace(0, -2 * math.pi, 25)]
            out += [(nm + "吸込", inlet, "s" if k == "vol1" else "c"), (nm + "昇圧", [inlet[-1]] + arc + [q.tolist(), (q + d * 200).tolist()], "x")]
            ends[k] = q
        c = V["cooler"]
        a = world(pl["cooler"], (0, c["Di"] / 2 + c["t"] + c["proj"], c["L"] * .12 + c["tt"]))
        b = world(pl["cooler"], (0, c["Di"] / 2 + c["t"] + c["proj"], c["L"] * .88 - c["tt"]))
        a0, b0 = world(pl["cooler"], (0, 0, c["L"] * .12)), world(pl["cooler"], (0, 0, c["L"] * .88))
        out.append(("中間冷却", [x.tolist() for x in (a, a0, b0, b)], "c"))
        return out


class RecipUnit(Unit):
    type, name = "unit_recip", "レシプロ圧縮機ユニット"
    desc = "水平対向 2 段複動・無給油レシプロ。脈動防止容器と中間冷却器付き"
    movable = ("cooler", "bot1", "bot2", "panel")
    spec = dict(kind="recip", gas="Hydrogen", ps=0.60, pd=3.6, ts=35.0, q_req=5.6, rpm=590, power_rated=185, t_cool=40.0)
    parts = [
        ("base", "base", "共通架台", dict(L=2700, W=2200, sec="H200x200", nc=5)),
        ("frame", "crankcase", "クランクケース", dict(W=820, ext="あり")), ("crank", "crankshaft", "クランク軸", {}),
        ("rod1", "conrod", "連接棒(1段)", dict(L=400)), ("rod2", "conrod", "連接棒(2段)", dict(L=400)),
        ("prod1", "piston_rod", "ピストンロッド(1段)", dict(L=480)), ("prod2", "piston_rod", "ピストンロッド(2段)", dict(L=480)),
        ("xh1", "crosshead", "クロスヘッド(1段)", {}), ("xh2", "crosshead", "クロスヘッド(2段)", {}),
        ("dp1", "distpiece", "中間筒(1段)", {}), ("dp2", "distpiece", "中間筒(2段)", {}),
        ("cyl1", "cylinder", "1段シリンダ", dict(B=220, ext="あり")), ("cyl2", "cylinder", "2段シリンダ", dict(B=146, t=24, fo=345, pcd=297, nb=12, dh=24, hn=240, dns=80, dnd=65, tj=12, ext="あり")),
        ("head1", "cyl_head", "1段シリンダカバー", {}), ("head2", "cyl_head", "2段シリンダカバー", dict(rib=36, t=45)),
        ("pis1", "piston", "1段ピストン", {}), ("pis2", "piston", "2段ピストン", dict(D=145, wr=7, hr=8)),
        ("motor", "motor", "主電動機", dict(hc=355, D=680, L=900, ds=110, ls=170, kW=185)), ("coupling", "coupling", "軸継手", dict(D=420, L=240, d=110)), ("ped_m", "pedestal", "電動機座", {}),
        ("ped_f", "pedestal", "クランクケース座", {}),
        ("cooler", "hx", "中間冷却器", dict(Di=260, L=1100, nt=60, fin=2.5, dn1=100, dn2=50, hs=460)), ("panel", "panel", "制御盤", dict(W=560, D=260, H=1300)),
    ]

    @classmethod
    def links(cls, V):
        cr, fr = V["crank"], V["frame"]
        st = recip.Crankshaft.stations(cr)
        zt = base_top(V["base"])
        zs = cls._zs(V)
        Lz = cr["lm"] * (cr["n"] + 1) + cr["n"] * (2 * cr["tw"] + cr["lp"])
        out = {"frame": dict(n=cr["n"], z1=round(st[0][0] + 25, 1), pitch=round(cr["lm"] + cr["lp"] + 2 * cr["tw"], 1), L=round(Lz + 50), H=max(fr["H"], fr["hc"] + 230), db=max(fr["db"], cr["dm"] + 50)),
               "coupling": dict(d=cr["de"]), "ped_m": dict(H=max(zs - V["motor"]["hc"] - zt, 6), L=V["motor"]["L"] * .9, W=V["motor"]["D"]), "ped_f": dict(H=max(zs - fr["hc"] - zt, 6), L=round(Lz + 60), W=fr["W"] + 140)}
        for i in ("1", "2"):
            c, p = V["cyl" + i], V["prod" + i]
            gap = round(c["B"] * .004, 2)
            out["pis" + i] = dict(D=round(c["B"] - max(gap, .3), 2), dr=p["d1"], W=round(max(c["H"] - cr["S"] - 60, 60), 1))
            out["head" + i] = dict(fo=c["fo"], pcd=c["pcd"], nb=c["nb"], dh=c["dh"], B=c["B"])
            q = V["rod" + i]
            out["xh" + i] = dict(D=fr["dc"] - 1, w=round(q["w"] * .9 + 6, 1), dp=q["ds"] - .1, d2=p["d2"], L1=q["Ds"] / 2 + 10, L2=q["Ds"] / 2 + 8 + p["l2"])
            out["dp" + i] = dict(L=round(max(cls._ycyl(V, i) - fr["W"] / 2 - 29, 40), 1), Di=fr["dc"] + 2, fo1=fr["dc"] + 50, fo2=c["fo"], pcd=c["pcd"], nb=c["nb"], dh=c["dh"])
            out["rod" + i] = dict(db=cr["dp"], Db=max(V["rod" + i]["Db"], cr["dp"] + 50), w=cr["lp"] - 4)
            out["prod" + i] = dict(l1=round(max(c["H"] - cr["S"] - 60, 60) + 20, 1))
        return out

    @staticmethod
    def _zs(V):
        def need(c):                                                     # 下向き吐出ノズルの下にエルボと配管が入る高さ
            f = flange(c["dnd"], "20K")
            return c["hn"] + 20 + 1.5 * c["dnd"] + f[4] + 10 + f[0] / 2
        return round(base_top(V["base"]) + max(V["motor"]["hc"] + 6, V["frame"]["hc"] + 6, need(V["cyl1"]), need(V["cyl2"])))

    @staticmethod
    def _ycyl(V, i):
        """軸心からシリンダのクランク側端面までの距離"""
        p, q, c = V["prod" + i], V["rod" + i], V["cyl" + i]
        return q["L"] + q["Ds"] / 2 + 8 + p["l2"] + p["L"] + V["pis" + i]["W"] / 2 - c["H"] / 2

    @classmethod
    def place(cls, V):
        b, fr, cr, m = V["base"], V["frame"], V["crank"], V["motor"]
        zt, zs = base_top(b), cls._zs(V)
        xm = -b["L"] / 2 + 60 + m["L"] * 1.12
        xc = xm + 260 + cr["le"] - 30                                 # クランク軸 z=0
        S = cr["S"]
        out = {"base": ((0, 0, 0), Z, X), "motor": ((xm, 0, zs), Z, X), "ped_m": ((xm - m["L"] / 2, 0, zt), Z, X), "coupling": ((xm + 5, 0, zs), Z, X),
               "frame": ((xc - 25, 0, zs), Z, mY), "ped_f": ((xc + fr["L"] / 2 - 25, 0, zt), Z, X), "crank": ((xc, 0, zs), X, Y)}
        st = recip.Crankshaft.stations(cr)
        for i, sg in (("1", -1), ("2", 1)):
            k = int(i) - 1
            z, a = st[k]
            d = (0, sg, 0)
            # ピン位置 y = S/2*cos(a)。クランク角 0 で 1段は下死点側、2段は対向
            ypin = S / 2 * math.cos(a)
            rl = V["rod" + i]["L"]
            out["rod" + i] = ((xc + z, ypin, zs), X, d)
            yx = ypin + sg * rl                                        # クロスヘッドピン
            y0 = yx + sg * (V["rod" + i]["Ds"] / 2 + 8 + V["prod" + i]["l2"])
            out["prod" + i] = ((xc + z, y0, zs), d, X)
            out["xh" + i] = ((xc + z, yx, zs), d, X)
            out["dp" + i] = ((xc + z, sg * (fr["W"] / 2 + 29), zs), d, X)
            yp = y0 + sg * V["prod" + i]["L"]
            out["pis" + i] = ((xc + z, yp, zs), d, X)
            sgn_pin = ypin * sg                                         # +なら上死点側
            # ピストン中央の行程中心がシリンダ中央に来る位置
            c = V["cyl" + i]
            ymid = yp - sg * sgn_pin + sg * V["pis" + i]["W"] / 2
            y1 = sg * cls._ycyl(V, i)
            # シリンダ局所 +Y(吸込) を上向きにする: x = y × z
            xd = tuple(np.cross((0, 0, 1), d).astype(float))
            out["cyl" + i] = ((xc + z, y1, zs), d, xd)
            out["head" + i] = ((xc + z, y1 + sg * c["H"], zs), d, xd)
        out["cooler"] = ((xc + fr["L"] + 215, -V["cooler"]["L"] / 2, zt + V["cooler"]["hs"]), Y, mX)
        out["panel"] = ((-b["L"] / 2 + 360, b["W"] / 2 - 200, zt), Z, mX)
        return out

    @classmethod
    def flow(cls, V, pl):
        out = []
        for i, nm in (("1", "1段"), ("2", "2段")):
            c = V["cyl" + i]
            w = lambda y, z: world(pl["cyl" + i], (0, y, z)).tolist()
            H = c["H"]
            out += [(nm + "吸込", [w(c["hn"] + 350, H / 2), w(c["hn"], H / 2), w(c["B"] / 2, H / 2)], "s" if i == "1" else "c"), (nm + "圧縮", [w(c["B"] / 2, H / 2), w(0, H * .2), w(-c["B"] / 2, H / 2)], "x"), (nm + "吐出", [w(-c["B"] / 2, H / 2), w(-c["hn"], H / 2), w(-c["hn"] - 60, H / 2)], "d")]
        c = V["cooler"]
        q = lambda y, z: world(pl["cooler"], (0, y, z)).tolist()
        t = c["Di"] / 2 + c["t"] + c["proj"]
        out.append(("中間冷却", [q(t, c["L"] * .15), q(0, c["L"] * .15), q(0, c["L"] * .85), q(t, c["L"] * .85)], "c"))
        return out


UNITS = {u.type: u for u in (ScrewUnit, TurboUnit, RecipUnit)}


@lru_cache(256)
def get_unit(ref: str):
    """構成を表す文字列から組立を作る。
    "unit_recip"            本体＋標準の配管・計装
    "unit_recip|core"       本体だけ（性能計算・最適化用）
    "unit_recip|{json}"     x=追加部品の一覧、off=外した標準付属品の iid"""
    t, _, c = ref.partition("|")
    if t not in UNITS:
        raise ValueError("機種が不明です")
    o = {} if c in ("", "core") else json.loads(c)
    return Assembly(UNITS[t], c == "core", o.get("x", []), o.get("off", []), o.get("lay"))


def core_ref(ref):
    return ref.partition("|")[0] + "|core"


def make_ref(unit, extra=(), off=(), lay=None):
    lay = {k: v for k, v in (lay or {}).items() if v}
    if not extra and not off and not lay:
        return unit
    return unit + "|" + json.dumps(dict(x=[{k: e[k] for k in ("iid", "type", "name", "place")} for e in extra], off=sorted(off), **({"lay": lay} if lay else {})), sort_keys=True, ensure_ascii=False)


def shift(pl, m, c=(0, 0, 0)):
    """配置 pl を m = [dx, dy, dz, 回転角（度、鉛直軸まわり）] だけ動かす。c: 回転の中心（部品座標）"""
    o, z, x = (np.array(k, float) for k in pl)
    a = math.radians(m[3] if len(m) > 3 else 0)
    R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    p = world(pl, c)
    f = lambda q: tuple(float(round(k, 9)) + 0.0 for k in q)
    return f(p + R @ (o - p) + np.array(m[:3], float)), f(R @ z), f(R @ x)


def pivot(type_, v):
    """回転の中心（部品座標）"""
    return (0, 0, v["L"] / 2) if type_ == "hx" else (0, 0, 0)


class Assembly:
    """機種の本体に、標準の付属品（配管・弁・ガスケット・計装）と、利用者が追加した部品を合わせたもの。
    lay: 配置案 {mv: {機器: [dx,dy,dz,回転]}, rt: {配管: 途中の点列}, sp: [[配管, 位置 0〜1], ...]（追加する支持）,
    fo: {追加部品: {place, path}}（動かした機器に合わせた追加部品の位置と経路。layout/added.py が決める）}"""

    def __init__(s, base, core, extra, off, lay=None):
        s.lay = {"mv": {}, "rt": {}, "sp": [], "fo": {}} | (lay or {})
        s.mv = {i: m for i, m in s.lay["mv"].items() if any(m)}
        s.base, s.off = base, frozenset(off)
        s.type, s.name, s.desc, s.spec = base.type, base.name, base.desc, base.spec
        s.core, s.fixed = [q[0] for q in base.parts], base.fixed
        s.swapped = [q for i, L in base.swap.items() if i in s.mv or any(k in s.lay["rt"] for k in L) for q in L]
        s.parts = [(i, "line", nm, {k: v for k, v in dict(dn=ov.get("dn", 80), e1=ov.get("ends", "10K"), e2=ov.get("ends", "10K")).items()}) if i in s.swapped else (i, t, nm, ov) for i, t, nm, ov in base.parts]
        s.fit, s.extra = None, {e["iid"]: e for e in extra}
        s.std = []                                                       # 標準付属品 (iid, 種別, 名称)
        if not core:
            from .fitout import FIT
            V, _ = _solve(s, {}, {})                                     # 本体だけで一度解いて、付属品の一覧を得る
            s.fit = base.fitout or FIT[base.type]
            it = s._items(V, s._base(V)).items
            s.std = [q[:3] for q in it]
            s.parts += [q[:4] for q in it if q[0] not in s.off]
        s.parts += [(e["iid"], e["type"], e["name"], {}) for e in extra]

    def _base(s, V):
        """本体の配置。配置案の移動を反映する"""
        pl = s.base.place(V)
        for i, m in s.mv.items():
            if i in pl:
                pl[i] = shift(pl[i], m, pivot(next(q[1] for q in s.base.parts if q[0] == i), V[i]))
        for i in s.swapped:
            pl[i] = pl[i] if not isinstance(V[i]["path"], (list, tuple)) else ((0.0, 0.0, 0.0), Z, X)
        return pl

    def _items(s, V, pl):
        f = s.fit(V, pl, s.lay)
        f.supports(s.lay["sp"], base_top(V["base"]), s.xlines(V, pl | {q[0]: q[5] for q in f.items}, {i for i, _ in s.lay["sp"]}))
        return f

    def xlines(s, V, pl, only=None):
        """追加した自由経路の配管 {iid: (名称, 呼び径, ユニット座標の点列)}"""
        ids = [i for i, e in s.extra.items() if e["type"] == "line" and (only is None or i in only)]
        if not ids:
            return {}
        W = {i: V.get(i) or REGISTRY["line"].defaults() for i in ids}    # 構成を作る時は、まだ寸法が無い
        q = s._extra({i: V.get(i) or REGISTRY[e["type"]].defaults() for i, e in s.extra.items()}, pl)
        return {i: (s.extra[i]["name"], int(W[i]["dn"]), [world(q[i], a) for a in W[i]["path"]]) for i in ids}

    def _fit(s, V, pl):
        f = s._items(V, pl)
        return f, [q for q in f.items if q[0] not in s.off]

    def links(s, V):
        L = s.base.links(V)
        if s.swapped:
            pl = s.base.place(V)
            pl.update({i: shift(pl[i], m) for i, m in s.mv.items() if i in pl and i in s.base.swap})
            P = s.base.reroute(V, pl)
            for i in s.swapped:
                q = P[i]
                if i in s.lay["rt"]:
                    q = [q[0], *s.lay["rt"][i], q[-1]]
                L[i] = dict(dn=L[i]["dn"], path=[[float(round(a, 3)) + 0.0 for a in p] for p in q])
        if s.fit:
            for q in s._fit(V, s._base(V))[1]:
                L[q[0]] = q[4]
        for i, q in s.lay["fo"].items():
            if i in V and i in s.extra and "path" in q:
                L[i] = dict(path=q["path"])
        return L

    def place(s, V):
        pl = s._base(V)
        if s.fit:
            for q in s._fit(V, dict(pl))[1]:
                pl[q[0]] = q[5]
        return pl | s._extra(V, pl)

    def _extra(s, V, pl):
        """追加した部品の配置。取付先と一緒に動き、その上で自分の移動量を足す"""
        out = {}
        for i, e in s.extra.items():
            o = e["place"]
            q = (o["p"], o["z"], o["x"])
            if o.get("on") in pl and o["on"] not in s.extra:             # 親部品と一緒に動く
                P = pl[o["on"]]
                r = world(P, (0, 0, 0))
                q = (world(P, o["p"]), world(P, o["z"]) - r, world(P, o["x"]) - r)
            q = tuple(tuple(float(a) for a in k) for k in q)
            if i in s.lay["fo"]:
                q = tuple(tuple(float(a) for a in k) for k in s.lay["fo"][i]["place"])
            elif i in s.mv:
                q = shift(q, s.mv[i], pivot(e["type"], V[i]))
            out[i] = q
        return out

    def flow(s, V, pl):
        out = s.base.flow(V, pl)
        return out + (s._fit(V, pl)[0].flows if s.fit else [])

    def joined(s, V):
        """ねじ込み・溶接・差込みでつながる組（干渉確認で少しの重なりを許す）"""
        return {frozenset(q) for q in s._fit(V, s._base(V))[0].on} if s.fit else set()


def _solve(U, values, unlocked):
    V = {}
    for iid, t, _, ov in U.parts:
        c = REGISTRY[t]
        V[iid] = {**c.defaults(), **ov, **{k: x for k, x in values.get(iid, {}).items() if k in c.keys()}}
        for p in c.params:
            V[iid][p.key] = p.coerce(V[iid][p.key]) if p.kind != "float" else float(V[iid][p.key])
    linked = {}
    for _ in range(5 if U.mv or U.swapped else 3):
        L = U.links(V)
        for iid, d in L.items():
            for k, x in d.items():
                if k in unlocked.get(iid, []) and (iid, k) not in U.fixed:
                    continue
                V[iid][k] = x
                linked.setdefault(iid, set()).add(k)
    return V, {k: sorted(v) for k, v in linked.items()}


def resolve(ref: str, values: dict, unlocked: dict | None = None):
    """連動寸法を反映した {iid: values} と、連動している {iid: [key]} を返す。
    unlocked[iid] に含まれるキーは連動させない。連動が連鎖するため 3 回繰り返す"""
    return _solve(get_unit(ref), values, unlocked or {})


from . import unit_ext  # noqa: E402,F401 本体を 1 個の部品で表す機種を UNITS に加える


def matrix(pl):
    o, z, x = (np.array(k, float) for k in pl)
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = x, np.cross(z, x), z, o
    return M
