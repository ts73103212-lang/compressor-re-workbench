"""スクリュ圧縮機の作動室モデル。
歯溝容積曲線 V(φ) に沿って質量・エネルギー収支を回転角で積分し、歯先・接触線・端面のすきま漏れと内部過不足圧縮を扱う。"""
from __future__ import annotations
import math
import numpy as np
from ..parts.profile import rotor_profiles
from . import gas as G


def geometry(v):
    r = rotor_profiles(v["D"], v["A"], v["z1"], v["z2"])
    L, z1 = v["L"] / 1000, v["z1"]
    A1, A2 = r["A1"] * 1e-6, r["A2"] * 1e-6
    # ねじれが大きいと吸込完了前に圧縮が始まる分だけ容積を失う（係数 Cφ）
    cphi = min(1.0, 1 - max(0, v["wrap"] - 300) / 360 * .35)
    Vth = z1 * (A1 + A2) * L * cphi
    lead = v["L"] / 1000 * 360 / v["wrap"]
    R1 = v["D"] / 2000
    helix = math.atan(2 * math.pi * R1 / lead)
    seal = 1.25 * v["L"] / 1000 / math.sin(math.pi / 2 - min(helix, 1.2) * .6)     # 接触線長さの概算
    tip = (v["L"] / 1000) / math.cos(helix) * .8 / z1 * 2.2
    return dict(Vth=Vth, Vc=Vth / z1, r=r, lead=lead, helix=math.degrees(helix), seal=seal, tip=tip, cphi=cphi)


def simulate(v, op, detail=True):
    """v: 雄ロータ値。op: gas ps pd ts(℃) rpm vi oil, clearances(mm)"""
    g = geometry(v)
    gas, ps, pd, T1, N = op["gas"], op["ps"], op["pd"], op["ts"] + 273.15, op["rpm"] / 60
    a = G.props(gas, T1, ps)
    k, Rg, Zs = a["k"], a["Rg"], a["Z"]
    oil = op.get("oil", True)
    vi = op.get("vi") or max(1.4, min(6.0, (pd / ps) ** (1 / (1.33 if oil else k))))
    D, z1 = v["D"] / 1000, v["z1"]
    c_tip = op.get("c_tip", .0006 * v["D"] if oil else .0009 * v["D"]) / 1000
    c_rot = op.get("c_rot", .0003 * v["D"] if oil else .0006 * v["D"]) / 1000
    c_end = op.get("c_end", .0004 * v["D"] if oil else .0007 * v["D"]) / 1000
    Cd = .8 * (1.6 if oil else 2.4)                                  # 油膜による密封効果
    n = 240
    wr = math.radians(v["wrap"])
    ph = np.linspace(0, 1, n)                                        # 圧縮開始 0 → 吐出完了 1
    Vc = g["Vc"]
    # 閉じ込み後の容積曲線（余弦と直線の合成）
    V = Vc * np.maximum(1e-4, 1 - ph ** 1.15)
    ph_vi = (1 - 1 / vi) ** (1 / 1.15)
    dt = (wr + 2 * math.pi / z1) / (2 * math.pi * N) / n
    pitch = 1 / (1 + wr / (2 * math.pi / z1)) * 1.0                   # 1 歯遅れの位相差
    lag = max(1, int(n * pitch))
    Rz = Rg * Zs
    nex = (1.0 + (k - 1) * .88) if oil else k + .04                         # 油への伝熱を含む見かけの指数
    cr = lambda pr: pr if pr > .528 else .528

    def slot(p_h, T_h, p_l, A):
        if p_h <= p_l:
            return 0.0
        x = cr(p_l / p_h)
        return Cd * A * p_h * 1e6 / math.sqrt(Rz * T_h) * math.sqrt(2 * k / (k - 1) * (x ** (2 / k) - x ** ((k + 1) / k)))
    m0 = ps * 1e6 * Vc / (Rz * T1)
    p = np.minimum(ps * (V[0] / V) ** nex, pd)
    T = np.full(n, T1)
    leak_s = 0.0
    m_in = m0
    for it in range(6):
        pn, Tn, ms = p.copy(), T.copy(), np.empty(n)
        m = m_in
        ls = 0.0
        for i in range(n):
            Ti = T1 * (max(pn[i - 1] if i else ps, ps) / ps) ** ((nex - 1) / nex)
            if ph[i] < ph_vi:
                pi = max(m * Rz * Ti / V[i] / 1e6, ps * .9)
            else:                                                      # 吐出ポート開: 絞りを介して吐出圧へ
                pi0 = m0 * Rz * Ti / V[i] / 1e6
                f = min(1, (ph[i] - ph_vi) / .06)
                pi = pn[i - 1] + (pd * 1.02 - pn[i - 1]) * max(f, .15)
            pn[i], Tn[i], ms[i] = pi, T1 * (max(pi, ps) / ps) ** ((nex - 1) / nex), m
            fr = (V[i] / Vc)
            pl = pn[i - lag] if i >= lag else ps                       # 後続（低圧側）室
            phg = p[i + lag] if i + lag < n else pd                    # 先行（高圧側）室
            Tl = T[i + lag] if i + lag < n else Tn[i]
            At = g["tip"] * c_tip * (.3 + .7 * fr)
            Ae = .35 * D * c_end * (1 if ph[i] > .5 else .2)
            out = slot(pi, Tn[i], pl, At + Ae)
            inn = slot(phg, Tl, pi, At + Ae)
            As = g["seal"] / z1 * c_rot * (.2 + .8 * ph[i])             # 接触線: 吸込側へ直接漏れる
            o2 = slot(pi, Tn[i], ps, As)
            ls += (o2 + (out if i < lag else 0)) * dt
            if ph[i] < ph_vi:
                m += (inn - out - o2) * dt
        p, T = pn, Tn
        # 吸込へ戻った漏れは次の吸込量を減らす（加熱を含む）
        x = ls * (1.0 if oil else 1.15)
        loss_in = .012 + .5 * (math.pi * D * N) ** 2 / (2 * Rz * T1) * .35
        new = m0 * (1 - loss_in) - x
        if abs(new - m_in) < 1e-4 * m0:
            m_in = new
            break
        m_in = max(new, .02 * m0)
    m_net = max(m_in, .02 * m0)
    ev = m_net / m0
    W = -float(np.trapezoid(np.maximum(p, ps) * 1e6, V)) - ps * 1e6 * (V[0] - V[-1])  # 1 室あたり（吸込仕事を差し引く）
    u1 = math.pi * D * N
    # 吸込・吐出ポートの流動損失（油冷は気液二相の分だけ吐出側を重く見る）
    rho_s = a["rho"]
    dps, dpd = .8 * .5 * rho_s * u1 ** 2, 1.2 * .5 * rho_s * vi * u1 ** 2 * (3.0 if oil else 1.0)
    P_port = (dps * Vc + dpd * Vc / vi) * z1 * N
    P_ind = W * z1 * N + P_port
    q_m = m_net * z1 * N
    P_mech = (.025 if oil else .04) * P_ind                              # 軸受・軸封
    P_oil = (190 if oil else 16) * D * v["L"] / 1000 * u1 ** 2            # 油・ガスのせん断
    P = P_ind + P_mech + P_oil
    dhs, T2s = G.isentropic(gas, T1, ps, pd)
    P_s = q_m * dhs
    q_vol = q_m * Rz * T1 / (ps * 1e6) * 60                           # 吸込状態 m3/min
    if oil:
        cp_oil = 2.0e3
        m_oil = op.get("oil_ratio", 6.0) * q_m if a["M"] > .01 else op.get("oil_ratio", 6.0) * q_m * 6
        T2 = T1 + 12 + P / (m_oil * cp_oil + q_m * a["cp"])
    else:
        T2 = T1 + P_ind / (q_m * a["cp"])
        m_oil = 0
    res = dict(q=q_vol, q_n=G.normal_flow(gas, q_m), m=q_m, P=P / 1000, P_ind=P_ind / 1000, P_mech=(P_mech + P_oil) / 1000, ev=ev, eta=P_s / P, T2=T2 - 273.15, u=u1, Vth=g["Vth"] * 1000, q_th=g["Vth"] * N * 60 * 1000 / 1000,
               torque=P / (2 * math.pi * N), sp=P / 1000 / q_vol, vi=vi, pi_int=float(ps * vi ** nex), m_oil=m_oil, gas_src=a["src"], Z=Zs, helix=g["helix"], F_rad=(pd - ps) * v["L"] * v["D"] * .55 / 1000)
    if detail:
        res["pv"] = dict(V=(V * 1e6).round(2).tolist(), p=np.round(p, 4).tolist(), phi=(ph * 100).round(2).tolist())
    return res
