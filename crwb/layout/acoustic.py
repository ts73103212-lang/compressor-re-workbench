"""配管の中の圧力波（脈動）の 1 次元計算。固有振動数と、圧縮機の流量変動に対する応答。
管は波動方程式の有限要素、容器は容積として扱う。単位 SI"""
from __future__ import annotations
import math
import numpy as np
from ..core import REGISTRY
from ..parts.piping import bends, length
from ..perf import gas as G
from ..perf.system import recip_stages
from ..standards import PIPE


class Duct:
    def __init__(s):
        s.n, s.E, s.C, s.open, s.at = 0, [], [], set(), {}

    def node(s, key=None):
        if key is not None and key in s.at:
            return s.at[key]
        s.n += 1
        if key is not None:
            s.at[key] = s.n - 1
        return s.n - 1

    def pipe(s, a, b, L, A, rho, c, fmax=400.0, tag=None):
        """管 1 本。波長に対して十分細かく分ける"""
        n = max(2, math.ceil(L * fmax * 14 / c))
        k = [a, *(s.node() for _ in range(n - 1)), b]
        for i in range(n):
            s.E.append((k[i], k[i + 1], L / n, A, rho, c, tag))

    def volume(s, a, V, rho, c):
        s.C.append((a, V / (rho * c * c)))

    def matrices(s):
        K, M = np.zeros((s.n, s.n)), np.zeros((s.n, s.n))
        for a, b, L, A, rho, c, _ in s.E:
            k, m = A / (rho * L), A * L / (6 * rho * c * c)
            K[a, a] += k; K[b, b] += k; K[a, b] -= k; K[b, a] -= k
            M[a, a] += 2 * m; M[b, b] += 2 * m; M[a, b] += m; M[b, a] += m
        for a, v in s.C:
            M[a, a] += v
        return K, M

    def modes(s, k=8):
        """音響固有振動数 Hz と圧力の分布"""
        import scipy.linalg as la
        K, M = s.matrices()
        f = [i for i in range(s.n) if i not in s.open]
        w, v = la.eigh(K[np.ix_(f, f)], M[np.ix_(f, f)])
        q = np.zeros((s.n, len(w)))
        q[f] = v
        h = np.sqrt(np.maximum(w, 0)) / 2 / math.pi
        j = h > .3
        return h[j][:k], q[:, j][:, :k]

    def respond(s, f, src, zeta=.03):
        """体積流量 src = {節点: 複素振幅 m³/s} に対する圧力の複素振幅 Pa"""
        K, M = s.matrices()
        w = 2 * math.pi * f
        fr = [i for i in range(s.n) if i not in s.open]
        b = np.zeros(s.n, complex)
        for a, q in src.items():
            b[a] += 1j * w * q
        p = np.zeros(s.n, complex)
        p[fr] = np.linalg.solve(K[np.ix_(fr, fr)] * (1 + 2j * zeta) - w * w * M[np.ix_(fr, fr)], b[fr])
        return p


def run_length(type_, v):
    """部品を通る管の長さ m"""
    if type_ == "line":
        return length(REGISTRY["line"].seg(v)[0]) / 1000
    if type_ == "pipe":
        return length(bends(REGISTRY["pipe"].points(v), 1.5 * v["dn"])[0]) / 1000
    if type_ == "valve":
        return REGISTRY["valve"].ff(v) / 1000
    return {"gasket": v.get("t", 0), "bellows": v.get("L", 0), "tee": v.get("L", 0), "relief": v.get("a", 0)}.get(type_, 0) / 1000


def bore(dn):
    od, t, _ = PIPE[int(dn)]
    return (od - 2 * t) / 1000


def build(net, V, st, op):
    """ガス系統の音響モデル。圧縮機の口は閉、外部との取合いは圧力一定（開）とみなす。戻り: {系統の始点: (Duct, 始点の節点, 部品の一覧)}"""
    out, seen = {}, set()
    for n0, nd in net.nodes.items():
        if net.bodies[n0[0]].role != "compressor" or not nd.mate or n0 in seen or n0 not in st:
            continue
        D, todo, ids, ends = Duct(), [n0], [], [n0]
        done = set()
        base = lambda k: min(k, net.nodes[k].mate) if net.nodes[k].mate else k
        while todo:
            k = todo.pop()
            m = net.nodes[k].mate
            if not m:
                if not (st[k].dead if k in st else True) and net.bodies[k[0]].role != "filter":
                    D.open.add(D.node(base(k)))
                continue
            i = m[0]
            b = net.bodies[i]
            if b.role == "compressor":
                seen.add(m)
                ends.append(m)
                continue
            if i in done or m not in st or st[m].fluid != "ガス" or b.role == "inst":
                continue
            done.add(i)
            ids.append(i)
            s = st[m]
            g = G.props(op["gas"], round(s.T + 273.15, 1), round(s.p, 4))
            t, v = net.types[i], V[i]
            if b.role in ("vessel", "cooler"):
                ps = [q for q in b.ports if (i, q.key) in st and st[(i, q.key)].fluid == "ガス"]
                c = D.node(("v", i))
                D.volume(c, max(b.vol, 1e-4), g["rho"], g["a"])
                for q in ps:                                              # ノズルの首
                    D.pipe(D.node(base((i, q.key))), c, max(v.get("proj", 100) / 1000 + bore(q.dn) * .6, .05), math.pi / 4 * bore(q.dn) ** 2, g["rho"], g["a"], tag=i)
                    todo.append((i, q.key))
            elif b.role == "filter":
                D.open.add(D.node(base(m)))                               # 吸込フィルタの先は大気
            elif t == "tee":
                c = D.node(("t", i))
                for q in b.ports:
                    L = v["h"] if q.key == "3" else v["L"] / 2
                    D.pipe(D.node(base((i, q.key))), c, L / 1000, math.pi / 4 * bore(q.dn) ** 2, g["rho"], g["a"], tag=i)
                    todo.append((i, q.key))
            elif t == "relief":
                continue
            else:
                for x in net.across(m):
                    D.pipe(D.node(base(m)), D.node(base(x)), max(run_length(t, v), .004), math.pi / 4 * bore(net.nodes[m].port.dn) ** 2, g["rho"], g["a"], tag=i)
                    todo.append(x)
        seen.add(n0)
        out[n0] = dict(duct=D, src={e: D.node(base(e)) for e in ends}, ids=ids)
    return out


def recip_flow(V, op, r, stage, side, n=720):
    """1 シリンダ（複動）の弁を通る体積流量の時間変化 m³/s と、その回転次数成分 {次数: 複素振幅}。
    弁は理想（圧力差なしで開く）とし、すきま容積の膨張・圧縮の間は閉じる"""
    c, rod, cr, con = (recip_stages(V)[stage - 1][k] for k in ("cyl", "rod", "crank", "conrod"))
    A = math.pi / 4 * (c["B"] / 1000) ** 2
    Ar = math.pi / 4 * (rod["d"] / 1000) ** 2
    S, lr, cl, N = cr["S"] / 1000, con["L"] / 1000, op.get("cl", .14), op["rpm"] / 60
    s = r["stages"][stage - 1]
    pr = s["p2"] / s["p1"]
    k = G.GASES[op["gas"]][2]
    th = np.arange(n) * 2 * math.pi / n
    x = S / 2 * (1 - np.cos(th)) + lr - np.sqrt(lr ** 2 - (S / 2 * np.sin(th)) ** 2)
    vx = np.gradient(np.r_[x, x[0]], 2 * math.pi / n)[:-1] * 2 * math.pi * N
    vx[0] = 0
    q = np.zeros(n)
    for a, y, w in ((A, x, vx), (A - Ar, S - x, -vx)):                    # カバー側 / クランク側
        v = y + cl * S
        if side == "suc":                                                 # 膨張で吸込圧まで下がった後に開く
            q += np.where((w > 0) & (v >= cl * S * pr ** (1 / k)), a * w, 0)
        else:
            q += np.where((w < 0) & (v <= (1 + cl) * S * pr ** (-1 / k)), -a * w, 0)
    F = np.fft.rfft(q) / n * 2
    return th, q, {h: complex(F[h]) for h in range(1, 25)}


def api618_limit(p, dn, f, a):
    """配管系の許容脈動 %（両振幅／平均圧力）。API 618 の設計法 2・3 の式の形。p: MPa abs、a: 音速 m/s"""
    return math.sqrt(a / 350) * 400 / math.sqrt(p * 10 * bore(dn) * 1000 * f)
