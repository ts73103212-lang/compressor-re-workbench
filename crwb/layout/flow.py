"""配管の圧力損失。直管は Darcy の式（Haaland の摩擦係数）、曲がり・弁・ティー・容器の出入口は損失係数 K"""
from __future__ import annotations
import math
from ..core import REGISTRY
from ..parts.piping import bends
from ..perf import gas as G
from .acoustic import bore, run_length
from .state import MAIN

ROUGH = 4.5e-5                                                           # 内面の粗さ m（鋼管の一般値）
KV = {"仕切弁": .15, "玉形弁": 6.0, "ボール弁": .08, "逆止弁": 2.0, "バタフライ弁": .45}      # 全開時の代表値
K = dict(bend90=.25, tee_run=.2, tee_branch=1.0, inlet=.5, outlet=1.0, bellows=.25, filter=.5)
P_FILTER = 1.0                                                           # 吸込フィルタのエレメントの損失 kPa（仮定。目詰まりを含まない）


def friction(Re, eD):
    if Re < 2300:
        return 64 / max(Re, 1)
    return (-1.8 * math.log10((eD / 3.7) ** 1.11 + 6.9 / Re)) ** -2


def turns(type_, v):
    """曲がり角の合計 rad"""
    if type_ == "line":
        return sum(q[6] for q in REGISTRY["line"].seg(v)[0] if q[0] != "L")
    if type_ == "pipe":
        return sum(q[6] for q in bends(REGISTRY["pipe"].points(v), 1.5 * v["dn"])[0] if q[0] != "L")
    return 0.0


def drop(net, V, st, gas):
    """部品ごとの圧力損失。戻り: [dict(iid, leg, stage, dp[kPa], v[m/s], L[m])]"""
    out = []
    for i, b in net.bodies.items():
        t, v = net.types[i], V[i]
        if b.role in ("compressor", "inst", "pump", "motor") or t == "relief":
            continue
        ps = [(k, st[(i, k.key)]) for k in b.ports if (i, k.key) in st and st[(i, k.key)].m > 0 and not st[(i, k.key)].dead]
        if not ps:
            continue
        if b.role in ("vessel", "cooler"):                               # 口ごとに出入口の損失
            for q, s in ps:
                into = q.key in ("N1", "S2" if s.leg in ("油",) else "S1", "T1") or q.use == "in"
                d = bore(q.dn)
                r = s.rho(gas)
                u = s.m / r / (math.pi / 4 * d * d)
                out.append(dict(iid=i, leg=s.leg, stage=s.stage, dp=K["outlet" if into else "inlet"] * r * u * u / 2000, v=u, L=0.0, part=q.key))
            h = getattr(st, "hx", {}).get(i)
            if isinstance(h, dict):                                      # 追加した熱交換器の中の損失（標準の冷却器は「中間冷却器の圧力損失」で見込む）
                for f, d, u in (("ガス", h["dp"], h["v"]), ("水", h["dpw"], h["vw"])):
                    s = next((s for _, s in ps if s.fluid == f), None)
                    if s:
                        out.append(dict(iid=i, leg=s.leg, stage=s.stage, dp=d, v=u, L=0.0, part="core"))
            continue
        q, s = ps[0]
        d, r = bore(q.dn), s.rho(gas)
        u = s.m / r / (math.pi / 4 * d * d)
        L = run_length(t, v)
        f = friction(r * u * d / s.mu(gas), ROUGH / d)
        k = {"valve": KV.get(v.get("form"), 0), "tee": K["tee_run"], "bellows": K["bellows"], "filter": K["filter"]}.get(t, 0) + K["bend90"] * turns(t, v) / (math.pi / 2)
        out.append(dict(iid=i, leg=s.leg, stage=s.stage, dp=(f * L / d + k) * r * u * u / 2000 + (P_FILTER if t == "filter" else 0), v=u, L=L, part=""))
    return out


def legs(D):
    """系統ごとの合計 {(系統, 段): dict(dp, L)}"""
    out = {}
    for q in D:
        o = out.setdefault((q["leg"], q["stage"]), dict(dp=0.0, L=0.0))
        o["dp"] += q["dp"]
        o["L"] += q["L"]
    return out


def corrected(kind, op, D):
    """配管の圧力損失を含めた圧縮機の運転条件（性能計算へ渡す）"""
    g = legs(D)
    dp = lambda leg, k=None: sum(o["dp"] for (a, b), o in g.items() if a == leg and (k is None or b == k)) / 1000
    q = dict(op, ps=op["ps"] - dp("吸込"), pd=op["pd"] + dp("吐出"))
    a = [MAIN.index(x["iid"]) for x in D if x["leg"] == "吐出" and x["iid"] in MAIN]
    if a:                                                                # 後部冷却器の中の損失
        q["pd"] /= 1 - G.dp_gap(op, a[0])
    if kind != "screw":
        return q, dp("段間")
    return q, 0.0


def gaps(op, D, stages):
    """段間ごとの圧力損失の割合（冷却器の中の損失に配管の分を足す）。段間が 1 つの時は値、2 つ以上は列、無ければ None"""
    n, g = len(stages) - 1, legs(D)
    dp = lambda k: sum(o["dp"] for (a, b), o in g.items() if a == "段間" and (n == 1 or b == k)) / 1000
    L = [G.dp_gap(op, k - 1) + dp(k) / stages[k - 1]["p2"] for k in range(1, n + 1)]
    return None if not L else L[0] if n == 1 else L
