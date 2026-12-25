"""レシプロ圧縮機: クランク角ごとの室内圧（複動、弁の絞り、すきま容積、壁面加熱）を積分する"""
from __future__ import annotations
import math
import numpy as np
from . import gas as G
try:
    from numba import njit
except ImportError:                                                  # 無くても動く（遅くなる）
    def njit(**_):
        return lambda f: f


@njit(cache=True)
def _march(V, A, P1, P2, Zs, Zd, Rg, T1, Tad, k, dt, Av_s, Av_d, side):
    """クランク 1 回転の時間積分を周期解になるまで繰り返す"""
    n = len(V) - 1
    p = np.empty(n + 1)
    p[0] = P2 if side > 0 else P1
    T = Tad if side > 0 else T1
    dZ = (Zd - Zs) / (P2 - P1)
    z = Zd if side > 0 else Zs
    m = p[0] * V[0] / (z * Rg * T)
    Twall = T1 + .35 * (Tad - T1)
    cv = Rg / (k - 1)
    ms = md = 0.0
    B = math.sqrt(4 * A / math.pi)
    for cyc in range(6):
        ms = md = 0.0
        for i in range(n):
            pi = p[i]
            z = Zs + dZ * (min(max(pi, P1), P2) - P1)
            dms = dmd = 0.0
            if pi < P1:
                dms = min(Av_s * math.sqrt(2 * P1 / (Zs * Rg * T1) * (P1 - pi)), .6 * Av_s * P1 / math.sqrt(Zs * Rg * T1)) * dt
            elif pi > P2:
                dmd = min(Av_d * math.sqrt(2 * pi / (z * Rg * T) * (pi - P2)), .5 * m / dt) * dt
            hA = 180 * (A * 2 + math.pi * B * V[i] / A) * (pi / 1e6) ** .5 * dt
            q = hA * (Twall - T)
            dV = V[i + 1] - V[i]
            U0 = m * cv * T + dms * k * cv * T1 - dmd * k * cv * T + q
            m2 = m + dms - dmd
            # エネルギー式（圧力仕事は前後平均で 1 回修正）
            pn = m2 * z * Rg * (U0 - pi / z * dV) / (m2 * cv) / V[i + 1]
            T = (U0 - (pi + pn) / 2 / z * dV) / (m2 * cv)
            m = m2
            zn = Zs + dZ * (min(max(pn, P1), P2) - P1)
            p[i + 1] = m * zn * Rg * T / V[i + 1]
            ms += dms
            md += dmd
        if abs(p[n] - p[0]) < 1e-3 * P2 and abs(ms - md) < 5e-3 * max(ms, 1e-12):
            break
        p[0] = p[n]
    return p, ms, md


NSTEP = 1440                                                          # 1 回転の分割数（720→1440 の変化は風量 0.4%、動力 0.5% 以内）


def chamber(A, S, lr, cl, gas, p1, p2, T1, N, Av_s, Av_d, side=1, n=720, leak=.01):
    """片側 1 室。A[m2], S,lr[m], cl=すきま比, Av=弁の有効面積[m2]。side=+1 カバー側 / -1 クランク側"""
    g = G.props(gas, T1, p1)
    g2 = G.props(gas, min(T1 * (p2 / p1) ** ((g["k"] - 1) / g["k"]), 700), p2)
    k = (g["k"] + g2["k"]) / 2
    Zs, Zd, Rg = g["Z"], g2["Z"], g["Rg"]
    th = np.linspace(0, 2 * math.pi, n + 1)
    r = S / 2
    x = r * (1 - np.cos(th)) + lr - np.sqrt(lr ** 2 - (r * np.sin(th)) ** 2)      # 上死点からの変位
    V = A * ((x if side > 0 else S - x) + cl * S)
    dt = 1 / N / n
    P1, P2 = p1 * 1e6, p2 * 1e6
    Tad = T1 * (p2 / p1) ** ((k - 1) / k)
    p, ms, md = _march(V, A, P1, P2, Zs, Zd, Rg, T1, Tad, k, dt, Av_s, Av_d, side)
    W = -float(np.trapezoid(p, V))
    m0 = P1 * A * S / (Zs * Rg * T1)
    md_ = (ms + md) / 2 * (1 - leak * (p2 / p1) ** .5)
    return dict(th=th, V=V, p=p / 1e6, W=W, m=md_, ev=md_ / m0, k=k)


def valve_area(A, up, vgas=None, cd=.62):
    """弁すきま面積の目安: ピストン面積×平均ピストン速度/許容弁速度"""
    return cd * A * .10


def simulate(stages, op, detail=True):
    """stages: [dict(cyl, rod, crank, conrod, n=1)]。各段のガス量が釣り合うまで中間圧を調整"""
    N, gas, T1 = op["rpm"] / 60, op["gas"], op["ts"] + 273.15
    n = len(stages)
    ps, pd = op["ps"], op["pd"]
    tc = op.get("t_cool", 40) + 273.15
    pm = [ps * (pd / ps) ** (i / n) for i in range(n + 1)]

    def one(i, p1, p2, full=False):
        s = stages[i]
        A = math.pi / 4 * (s["cyl"]["B"] / 1000) ** 2
        Ar = math.pi / 4 * (s["rod"]["d"] / 1000) ** 2
        S, lr = s["crank"]["S"] / 1000, s["conrod"]["L"] / 1000
        cl = op.get("cl", .14)
        T = T1 if i == 0 else tc
        p1, p2 = p1 * (1 - op.get("dp_line", .015)), p2 * (1 + op.get("dp_line", .015) * 1.3)   # 弁箱・通路の圧力損失
        a = chamber(A, S, lr, cl, gas, p1, p2, T, N, valve_area(A, 0), valve_area(A, 0), 1, NSTEP)
        b = chamber(A - Ar, S, lr, cl, gas, p1, p2, T, N, valve_area(A - Ar, 0), valve_area(A - Ar, 0), -1, NSTEP)
        return a, b, A, Ar, S, T
    dpc = [1.0] + [1 - G.dp_gap(op, i) for i in range(n - 1)]          # 段間の圧力損失
    if n > 1:                                                       # 中間圧: 段ごとの質量流量を一致させる
        for it in range(20 * (n - 1)):                               # 段が増えると収束が遅い
            q = []
            for i in range(n):
                a, b, *_ = one(i, pm[i] * dpc[i], pm[i + 1])
                q.append(a["m"] + b["m"])
            e = [math.log(q[i] / q[i + 1]) for i in range(n - 1)]
            if max(map(abs, e)) < 1e-3:
                break
            for i in range(n - 1):
                pm[i + 1] = min(max(pm[i + 1] * math.exp(.8 * e[i]), pm[i] * 1.05), pd * .98)
    out, P, mm, wave, rod_all = [], 0, None, [], []
    torque = None
    for i in range(n):
        p1, p2 = pm[i] * dpc[i], pm[i + 1]
        a, b, A, Ar, S, T = one(i, p1, p2, True)
        m = (a["m"] + b["m"]) * N
        Pi = (a["W"] + b["W"]) * N / 1000
        Fg = ((a["p"] * A - b["p"] * (A - Ar)) * 1e3 - .1013e3 * Ar)   # kN（圧縮正）
        up = 2 * S * N
        dhs, T2s = G.isentropic(gas, T, p1, p2)
        T2 = G.enthalpy_T(gas, T, p1, p2, Pi * 1000 / m * .93)
        mrec = op.get("m_rec", 60.0) * (stages[i]["cyl"]["B"] / 200) ** 2
        th = a["th"]
        lam = S / 2 / (stages[i]["conrod"]["L"] / 1000)
        w = 2 * math.pi * N
        Fi = -mrec * w * w * S / 2 * (np.cos(th) + lam * np.cos(2 * th)) / 1000
        F = Fg + Fi
        tq = -F * 1000 * S / 2 * (np.sin(th) + lam / 2 * np.sin(2 * th) / np.sqrt(1 - (lam * np.sin(th)) ** 2))
        ph = math.pi * i * 2 / max(n, 1)
        sh = int(round(ph / (2 * math.pi) * NSTEP)) % NSTEP
        tq = np.roll(tq[:-1], sh)
        torque = tq if torque is None else torque + tq
        out.append(dict(p1=p1, p2=p2, ratio=p2 / p1, ev=(a["m"] + b["m"]) / ((2 * A - Ar) * S * p1 * 1e6 / (G.props(gas, T, p1)["Z"] * G.props(gas, T, p1)["Rg"] * T)), P=Pi, T2=T2 - 273.15, up=up, rod_max=float(F.max()), rod_min=float(F.min()), gas_max=float(np.abs(Fg).max()), eta=m * dhs / 1000 / Pi, m=m, reversal=bool(F.min() < 0 < F.max())))
        if detail:
            st = slice(0, None, 8)
            wave.append(dict(th=np.degrees(th[st]).round(1).tolist(), p_he=a["p"][st].round(4).tolist(), p_ce=b["p"][st].round(4).tolist(), V=(a["V"][st] * 1e6).round(1).tolist(), V_ce=(b["V"][st] * 1e6).round(1).tolist(), F=F[st].round(2).tolist(), Fg=Fg[st].round(2).tolist()))
        P += Pi
        mm = m if mm is None else min(mm, m)
    g = G.props(gas, T1, ps)
    P_mech = .055 * P + .004 * op["rpm"] / 100
    q = mm / g["rho"] * 60
    r = dict(q=q, m=mm, q_n=G.normal_flow(gas, mm), P=P + P_mech, P_ind=P, P_mech=P_mech, eta=sum(s["eta"] * s["P"] for s in out) / (P + P_mech), sp=(P + P_mech) / q, stages=out, T2=out[-1]["T2"], T2_max=max(s["T2"] for s in out), u=max(s["up"] for s in out),
             rod=max(max(abs(s["rod_max"]), abs(s["rod_min"])) for s in out), torque=float(torque.mean()), torque_ratio=float(torque.max() / torque.mean()), gas_src=g["src"], pm=pm)
    if detail:
        r["wave"] = wave
        r["tq"] = dict(th=list(range(0, 720 // 2, 2)), t=torque[::8].round(1).tolist())
    return r
