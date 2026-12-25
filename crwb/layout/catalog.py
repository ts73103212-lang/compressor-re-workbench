"""配置計算で使う部品型ごとの定義: 口（位置・向き・呼び径）、通り道、概算質量、内容積。
口を持つ部品型だけを収めている。新しい型は @body_of で関数を 1 つ足す。
座標は部品座標（mm）。CAD は使わず寸法の式で求める。質量は概算で、CAD の質量との差は tests/test_layout_calc.py で確認する"""
from __future__ import annotations
import functools, json, math
from dataclasses import dataclass, field
import numpy as np
from ..core import REGISTRY
from ..standards import MATERIALS, PIPE, flange
from ..parts import exchanger, machine, static, turbo
from ..parts.piping import Bottle, Valve, bends

PI = math.pi


@dataclass
class Port:
    key: str
    p: tuple
    d: tuple                     # 外向き
    dn: int
    cls: str = "10K"             # 10K / 20K / 溶接 / ""（相手に合わせる）
    use: str = ""                # suc / dis / in / gas / liq / psv / lg / cw / vent / blind


@dataclass
class Body:
    role: str                    # compressor / vessel / cooler / filter / pipe / joint / inst / pump / motor
    ports: list = field(default_factory=list)
    links: list = field(default_factory=list)      # 通り抜けできる口の組
    mass: float = 0.0
    vol: float = 0.0             # ガス側の内容積 m3
    vol2: float = 0.0            # 熱交換器の管側の内容積 m3
    ground: bool = False         # 架台に固定された機器


B = {}


def body_of(*types):
    def f(fn):
        B.update({t: fn for t in types})
        return fn
    return f


def area(dn, t=None):
    od, a, _ = PIPE[int(dn)]
    return PI / 4 * ((od - 2 * (t or a)) / 1000) ** 2


def ring(do, di, L, rho):
    return PI / 4 * (do ** 2 - di ** 2) * L * rho * 1e-9


def flange_mass(dn, cls, rho):
    fo, _, n, h, tf = flange(dn, cls)
    return PI / 4 * (fo ** 2 - PIPE[int(dn)][0] ** 2 - n * h ** 2) * tf * rho * 1e-9


def nozzle_mass(dn, cls, L, rho):
    od, t, _ = PIPE[int(dn)]
    return ring(od, od - 2 * t, L, rho) + flange_mass(dn, cls, rho)


def shell_mass(Di, t, th, TL, rho):
    """胴 + 2:1 半だ円鏡板 2 枚（表面積 1.084 Di²/枚）"""
    return ring(Di + 2 * t, Di, TL, rho) + 2 * 1.084 * (Di + th) ** 2 * th * rho * 1e-9


def shell_vol(Di, TL):
    return (PI / 4 * Di ** 2 * TL + PI / 12 * Di ** 3) * 1e-9


def thru(v, L, cls=None):
    """z=0 と z=L に口がある部品"""
    c = v["cls"] if cls is None else cls
    return [Port("1", (0, 0, 0), (0, 0, -1), int(v["dn"]), c), Port("2", (0, 0, L), (0, 0, 1), int(v["dn"]), c)]


# ---- 配管 ----
def _run(seg, v, ends, rho):
    od, a, b = PIPE[int(v["dn"])]
    t = a if v["sch"] == 40 else b
    L = sum(float(np.linalg.norm(s[2] - s[1])) if s[0] == "L" else s[5] * s[6] for s in seg)
    u = lambda q: tuple(map(float, q / np.linalg.norm(q)))
    a0, a1 = seg[0][1], seg[-1][2] if seg[-1][0] == "L" else seg[-1][3]
    po = [Port(k, tuple(map(float, p)), d, int(v["dn"]), "溶接" if e == "なし" else e) for k, p, d, e in (("1", a0, u(a0 - seg[0][2]), ends[0]), ("2", a1, u(a1 - seg[-1][1 if seg[-1][0] == "L" else 2]), ends[1]))]
    m = ring(od, od - 2 * t, L, rho) + sum(flange_mass(v["dn"], q.cls, rho) for q in po if q.cls != "溶接")
    return Body("pipe", po, [("1", "2")], m, L / 1000 * area(v["dn"], t))


@body_of("line")
def _line(v, rho):
    return _run(REGISTRY["line"].seg(v)[0], v, (v["e1"], v["e2"]), rho)


@body_of("pipe")
def _pipe(v, rho):
    return _run(bends(static.Pipe.points(v), 1.5 * v["dn"])[0], v, (v["ends"],) * 2, rho)


@body_of("gasket")
def _gasket(v, rho):
    t = v["t"]
    g, i, (a, b) = REGISTRY["gasket"].dims(v)
    m = ring(g, i, t * .67, rho) + ring(b, a, t * .33, rho) if v["form"] == "うず巻形" else ring(g, i, t, rho)      # 内輪・外輪は薄い
    return Body("joint", thru(v, t, ""), [("1", "2")], m, area(v["dn"]) * t / 1000)


@body_of("valve")
def _valve(v, rho):
    F = Valve.ff(v)
    return Body("pipe", thru(v, F), [("1", "2")], 0.0, area(v["dn"]) * F / 1000)


@body_of("relief")
def _relief(v, rho):
    d = int(v["dn"])
    return Body("pipe", [Port("1", (0, 0, 0), (0, 0, -1), d, v["cls"], "psv"), Port("2", (v["b"], 0, v["a"]), (1, 0, 0), int(v["dn2"]), "10K", "vent")], [("1", "2")], 0.0, area(d) * v["a"] / 1000)


@body_of("bellows")
def _bellows(v, rho):
    return Body("pipe", thru(v, v["L"]), [("1", "2")], 0.0, area(v["dn"]) * v["L"] / 1000)


@body_of("filter")
def _filter(v, rho):
    return Body("filter", thru(v, 0)[:1])


@body_of("tee")
def _tee(v, rho):
    L, h, od = v["L"], v["h"], PIPE[int(v["dn"])][0]
    m = nozzle_mass(v["dn"], v["cls"], L, rho) + flange_mass(v["dn"], v["cls"], rho) + nozzle_mass(v["dn2"], v["cls2"], h - od / 2, rho)
    return Body("pipe", thru(v, L) + [Port("3", (h, 0, L / 2), (1, 0, 0), int(v["dn2"]), v["cls2"])], [("1", "2"), ("1", "3"), ("2", "3")], m, (area(v["dn"]) * L + area(v["dn2"]) * h) / 1000)


# ---- 静機器 ----
@body_of("bottle")
def _bottle(v, rho):
    m = shell_mass(v["Di"], v["t"], v["t"], v["TL"], rho) + sum(nozzle_mass(d, v["cls"], v["proj"], rho) for d in (v["dn1"], v["dn2"]))
    return Body("vessel", [Port("1", (0, 0, 0), (0, 0, -1), int(v["dn1"]), v["cls"]), Port("2", (v["x2"], 0, 2 * Bottle.zc(v)), (0, 0, 1), int(v["dn2"]), v["cls"])], [("1", "2")], m, shell_vol(v["Di"], v["TL"]))


@body_of("vessel")
def _vessel(v, rho):
    N = [("N1", v["dn1"], v["cls"], "in"), ("N2", v["dn2"], v["cls"], "gas"), ("N3", v["dn3"], v["cls"], "liq" if v["z3"] < v["z1"] else "gas")]
    N += [("N4", v["dn4"], v["cls"], "psv")] if v["dn4"] else []
    N += [("LG1", 20, v["cls"], "lg"), ("LG2", 20, v["cls"], "lg")] if v["lg"] == "あり" else []
    N += [("N6", v["dn6"], "10K", "blind")] if v["dn6"] else []
    return Body("vessel", [Port(k, *map(tuple, static.Vessel.port(v, k)), int(d), c, u) for k, d, c, u in N], [("N1", "N2"), ("N1", "N3")], 0.0, shell_vol(v["Di"], v["TL"]), ground=v["sup"] != "なし")


@body_of("hx")
def _hx(v, rho):
    a, L = PI / 4 * v["Di"] ** 2, v["L"]
    po = [Port(k, *map(tuple, static.HeatExchanger.port(v, k)), int(v["dn1" if k[0] == "S" else "dn2"]), "10K", "gas" if k[0] == "S" else "cw") for k in ("S1", "S2", "T1", "T2")]
    vt = v["nt"] * PI / 4 * v["do"] ** 2 * L * 1e-9
    return Body("cooler", po, [("S1", "S2"), ("T1", "T2")], 0.0, a * L * 1e-9 - vt, vt * .7 + 2 * a * v["Lc"] * 1e-9, True)


@body_of("hvessel")
def _hvessel(v, rho):
    C = exchanger.HVessel
    N = C.nozzles(v)
    m = shell_mass(v["Di"], v["t"], v["th"], v["TL"], rho) + sum(nozzle_mass(n[1], n[5], v["proj"], rho) for n in N)
    ro, w = v["Di"] / 2 + v["t"], v["wb"]
    W = 1.74 * (ro + 9)
    web = W * (v["hs"] - ro / 2) - ro ** 2 * (PI / 3 - math.sqrt(3) / 4)      # 立板: 胴に隠れる弓形を除く
    m += 2 * rho * 1e-9 * (web * 12 + (W + 40) * w * 16 + 2 * PI / 3 * ro * (w + 60) * 9 + 10 * w * .85 * (2 * (v["hs"] - ro / 2) + v["hs"] - ro))
    if v["dn6"]:
        fo, *_, tf = flange(v["dn6"], "10K")
        m += PI / 4 * fo ** 2 * tf * rho * 1e-9
    return Body("vessel", [Port(n[0], *C.port(v, n[0]), int(n[1]), n[5], n[6]) for n in N], [("N1", "N2"), ("N1", "N3")], m, shell_vol(v["Di"], v["TL"]), ground=True)


@body_of("utube")
def _utube(v, rho):
    C = exchanger.UTube
    po = [Port(k, *C.port(v, k), int(v["dn1" if k[0] == "S" else "dn2"]), v["cls"], "gas" if k[0] == "S" else "cw") for k in ("S1", "S2", "T1", "T2")]
    a, R = PI / 4 * v["Di"] ** 2, C.rows(v)
    Lt = v["nt"] * (2 * v["L"] + PI * sum(R) / len(R))
    vt = PI / 4 * v["do"] ** 2 * Lt * 1e-9
    return Body("cooler", po, [("S1", "S2"), ("T1", "T2")], 0.0, shell_vol(v["Di"], C.geo(v)["L1"]) - PI / 24 * v["Di"] ** 3 * 1e-9 - vt, vt * (1 - 2 * v["tw"] / v["do"]) ** 2 + a * v["Lc"] * 1e-9, True)


@body_of("pfhx")
def _pfhx(v, rho):
    C = exchanger.PlateFin
    po = [Port(k, *C.port(v, k), int(v["dn1" if k[0] == "S" else "dn2"]), "10K", "gas" if k[0] == "S" else "cw") for k in ("S1", "S2", "T1", "T2")]
    core = v["n"] * v["L"] * (v["W"] - 24) * (v["hf"] - v["tf"] * (1 + v["hf"] / v["pf"])) * 1e-9 / 2      # 層は 2 つの流体で半分ずつとみなす
    H = C.height(v)
    return Body("cooler", po, [("S1", "S2"), ("T1", "T2")], 0.0, core + PI / 4 * (H - 2 * v["th"]) ** 2 * (v["W"] - 2 * v["th"]) * 1e-9, core + PI / 4 * (v["Dh"] - 2 * v["th"]) ** 2 * H * 1e-9, True)


# ---- 補機 ----
@body_of("boxmotor")
def _boxmotor(v, rho):
    C = machine.BoxMotor
    return Body("motor", [Port(k, *C.port(v, k), int(v["dn"]), "10K", "cw") for k in ("T1", "T2")] if v["cool"] == machine.COOL[1] else [], [], 0.0, ground=True)


@body_of("oilpump")
def _oilpump(v, rho):
    C = machine.OilPump
    return Body("pump", [Port("suc", *C.port(v, "suc"), int(v["dns"]), v["cls"], "liq"), Port("dis", *C.port(v, "dis"), int(v["dnd"]), v["cls"], "liq")], [("suc", "dis")], 0.0, ground=True)


@body_of("levelgauge")
def _lg(v, rho):
    return Body("inst", [Port(k, (0, 0, z), (-1, 0, 0), int(v["dn"]), v["cls"], "lg") for k, z in (("1", 0), ("2", v["C"]))], [("1", "2")])


# ---- 圧縮機 ----
def _stage(s, d, dn, vol):
    return Body("compressor", [Port("suc", *s, int(dn[0]), "10K", "suc"), Port("dis", *d, int(dn[1]), "20K", "dis")], [], 0.0, vol, ground=True)


@body_of("cylinder")
def _cylinder(v, rho):
    h, z = v["hn"], v["H"] / 2
    return _stage(((0, h, z), (0, 1, 0)), ((0, -h, z), (0, -1, 0)), (v["dns"], v["dnd"]), PI / 8 * v["B"] ** 2 * v["H"] * 1e-9)


@body_of("volute")
def _volute(v, rho):
    a, rv = -2 * PI * turbo.SWP, v["dv"] / 2
    c = v["D3"] / 2 + math.sqrt(rv ** 2 - (v["b3"] / 2 + 1) ** 2)
    d = np.array([math.sin(a), -math.cos(a), 0])
    p = np.array([c * math.cos(a), c * math.sin(a), v["b3"] / 2]) + d * v["Ld"]
    return _stage(((0, 0, v["b3"] + v["Lin"]), (0, 0, 1)), (tuple(map(float, p)), tuple(map(float, d))), (v["dns"], v["dnd"]), PI * v["D3"] * PI * rv ** 2 * .54 * 1e-9)


@body_of("screw_casing")
def _casing(v, rho):
    A, L, F, H = v["A"], v["L"], v["ft"], v["L"] + v["tw"]
    x = A * v["b1"] / (v["b1"] + v["b2"])
    so, do_ = PIPE[int(v["dns"])][0], PIPE[int(v["dnd"])][0]
    zs = min(max(F + so / 2 + 8, L * .28), H - F - so / 2 - 8) if L > so + 2 * F else L / 2
    zd = max(min(L - do_ / 2 - 4, H - F - do_ / 2 - 8), do_ / 2 + F)
    return _stage(((x, v["hs"], zs), (0, 1, 0)), ((x, -v["hd"], zd), (0, -1, 0)), (v["dns"], v["dnd"]), 0.0)


@body_of("igturbo", "ohturbo", "vrecip")
def _machine(v, rho):
    """追加で置く圧縮機。性能を計算しないので、口どうしの通り抜けは定義しない（先の圧力・温度は「判定できない」になる）"""
    C = REGISTRY["igturbo" if "Tg" in v else "vrecip" if "Hf" in v else "ohturbo"]
    return Body("compressor", [Port(k, p, d, dn, c, u) for k, p, d, dn, c, u in C.ports(v)], [], 0.0, 0.0, ground=True)


@functools.lru_cache(4096)
def _body(type_, js, mat):
    b = B[type_](json.loads(js), MATERIALS[mat]["rho"])
    if not b.mass:
        b.mass = None                                                    # 概算式が無い型は「不明」。0 kg とは扱わない
    return b


def body(type_, v, mat=None):
    """部品 1 個の定義。口を持たない型は None"""
    return _body(type_, json.dumps(v, sort_keys=True, default=float), mat or REGISTRY[type_].material) if type_ in B else None
