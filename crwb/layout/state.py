"""配管の各部の運転状態（圧力・温度・流体・流量）。性能計算の結果を圧縮機の口に与え、つながりをたどって割り付ける"""
from __future__ import annotations
import re
from dataclasses import dataclass, replace
from ..perf import gas as G

WATER_IN, WATER_OUT, WATER_P = 32.0, 42.0, .4                             # 冷却水（性能計算と同じ温度。圧力は仮定、MPa abs）
MAIN = ("cooler", "cooler2", "cooler3", "cooler4")                       # 性能計算の対象の冷却器（標準の機器の iid）。k 番目は k 段の後
RHO = {"油": 870.0, "水": 995.0}
MU = {"油": .02, "水": 7.7e-4}


@dataclass(frozen=True)
class State:
    p: float                                                             # MPa abs
    T: float                                                             # ℃
    fluid: str                                                           # ガス / 油 / 水
    m: float                                                             # kg/s
    leg: str                                                             # 系統: 吸込 / 段間 / 吐出 / 油 / 冷却水
    stage: int = 1
    dead: bool = False                                                   # 流れの無い枝（安全弁の入口など）

    def rho(s, gas):
        return RHO[s.fluid] if s.fluid != "ガス" else G.props(gas, round(s.T + 273.15, 1), round(s.p, 4))["rho"]

    def mu(s, gas):
        return MU[s.fluid] if s.fluid != "ガス" else G.props(gas, round(s.T + 273.15, 1), round(s.p, 4))["mu"]


def nozzle(net, kind, k, side):
    """k 段の吸込・吐出の口 (iid, 口)。圧縮機本体が 1 個の部品（comp）の機種は、口の名前に段の番号が付く"""
    if "comp" in net.bodies:
        return ("comp", side if ("comp", side) in net.nodes else f"{side}{k}")
    return ("vol" if kind == "turbo" else "cyl") + str(k), side


def stage_of(n):
    """口 (iid, 口) の段の番号と、吸込 suc・吐出 dis の別"""
    q = re.search(r"\d+$", n[1]) or re.search(r"\d+$", n[0])
    return int(q[0]) if q else 1, n[1][:3]


def sources(kind, op, r, net):
    """圧縮機の口の状態 {(iid, 口): State}"""
    m, ps, ts = r["m"], op["ps"], op["ts"]
    g = lambda p, T, leg, k=1: State(p, T, "ガス", m, leg, k)
    if kind == "screw":
        return {("casing", "dis"): g(op["pd"], r["T2"], "吐出"), ("casing", "suc"): g(ps, ts, "吸込")}
    st = r["stages"]
    K = 273.15 if kind == "turbo" else 0
    out = {}
    for i, s in enumerate(st, 1):
        last = i == len(st)
        out[nozzle(net, kind, i, "dis")] = g(s["p2"], s["T2"] - K, "吐出" if last else "段間", i)
    for i, s in enumerate(st, 1):
        p1 = ps if i == 1 else st[i - 2]["p2"] * (1 - G.dp_gap(op, i - 2))
        out[nozzle(net, kind, i, "suc")] = g(p1, ts if i == 1 else op.get("t_cool", 40), "吸込" if i == 1 else "段間", i)
    return out


def assign(net, kind, op, r, V=None):
    """各部品・各口の状態。戻り: {(iid, 口): State}。つながっていない部品は入らない。
    V: 寸法（油ポンプの昇圧に使う）"""
    out = {}
    if r.get("cooler"):
        more = [i for i, b in net.bodies.items() if b.role == "cooler" and i not in MAIN]
    else:
        more = []
    q = [(n, s) for n, s in sources(kind, op, r, net).items() if n in net.nodes]
    for i, b in net.bodies.items():
        if b.role == "cooler" and i not in more:
            mw = next((c["water"] for c in r.get("coolers", []) if c["iid"] == i), r.get("cooler", {}).get("water")) or 0
            q += [((i, "T1"), State(WATER_P, WATER_IN, "水", mw * 995 / 3600, "冷却水")), ((i, "T2"), State(WATER_P, WATER_OUT, "水", mw * 995 / 3600, "冷却水"))]
    q += [((i, k), None) for i in more for k in ("T1", "T2")]              # 主流をたどり終えてから、追加した冷却器の水側を決める
    for n0, s0 in q:
        if s0 is None:
            if (n0[0], "S1") not in out and (n0[0], "S2") not in out:
                continue                                                 # 圧縮機とつながっていない
            s0 = State(WATER_P, WATER_IN if n0[1] == "T1" else WATER_OUT, "水", 0.0, "冷却水")      # 水量は計算していない
        todo = [(n0, s0)]
        while todo:
            n, s = todo.pop()
            if n in out:
                continue
            out[n] = s
            m = net.nodes[n].mate
            if not m or m in out:
                continue
            out[m] = s
            b = net.bodies[m[0]]
            if b.role in ("compressor", "inst", "motor"):
                continue
            if b.role == "cooler" and m[1][0] == "T":
                continue
            for x in net.across(m):
                t, u = s, next(k.use for k in b.ports if k.key == x[1])
                if b.role == "pump":
                    dp = (V or {}).get(m[0], {}).get("dp", 0.0)
                    t = replace(s, p=max(s.p + (dp if x[1] == "dis" else -dp), .0013))
                elif b.role == "cooler":
                    t = replace(s, T=s.T - 20 if s.fluid == "油" else op.get("t_cool", 40), p=s.p if s.fluid == "油" else s.p * (1 - G.dp_gap(op, MAIN.index(m[0]) if m[0] in MAIN else 0)), leg=s.leg)
                elif net.types[m[0]] in ("vessel", "hvessel") and u == "liq" and kind == "screw":
                    t = State(s.p, s.T, "油", r.get("m_oil") or 0, "油")
                elif u == "vent":
                    t = replace(s, p=.1013, T=20.0, dead=True, m=0)
                elif net.types[m[0]] == "tee" and "3" in (x[1], m[1]):
                    t = replace(s, dead=True, m=0)
                todo.append((x, t))
            # 通り抜けの定義が無い口（安全弁座・液面計座）は、同じ状態で流れなし
            for k in b.ports:
                if b.role == "vessel" and k.use in ("psv", "lg", "blind"):
                    todo.append(((m[0], k.key), replace(s, dead=True, m=0)))
    return out


def of_body(st, net, i):
    """部品の代表の状態。つながっていなければ None"""
    L = [st[(i, k.key)] for k in net.bodies[i].ports if (i, k.key) in st]
    return max(L, key=lambda s: s.T) if L else None
