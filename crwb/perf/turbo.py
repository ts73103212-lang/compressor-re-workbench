"""遠心圧縮機の 1 次元平均流線モデル（すべり係数 Wiesner、損失は入射・摩擦・翼負荷・ディフューザ・漏れ・円板摩擦）"""
from __future__ import annotations
import math
import numpy as np
from . import gas as G


def stage(v, dif, op, m, rpm):
    """1 段。v: インペラ値、dif: dict(D3,b3,dv)、op: gas p1[MPa] T1[K]。戻り None はチョーク"""
    gas, p1, T1 = op["gas"], op["p1"], op["T1"]
    a = G.props(gas, round(T1, 2), round(p1, 5))
    cp, k, Rg = a["cp"], a["k"], a["Rg"] * a["Z"]
    r2, b2 = v["D2"] / 2000, v["b2"] / 1000
    r1s, r1h = v["D1s"] / 2000, v["D1h"] / 2000
    w = rpm * 2 * math.pi / 60
    U2 = w * r2
    A1 = math.pi * (r1s ** 2 - r1h ** 2) * .97
    blk = v["Z"] * v["tb"] / 1000 / math.cos(math.radians(v["beta1"])) * .6
    r1m = math.sqrt((r1s ** 2 + r1h ** 2) / 2)
    # 入口: 密度反復
    rho1 = a["rho"]
    r0 = rho1
    for _ in range(40):
        c1 = m / (rho1 * A1)
        t1 = T1 - c1 * c1 / (2 * cp)
        if t1 < .72 * T1:
            return None
        n = r0 * (t1 / T1) ** (1 / (k - 1))
        if abs(n - rho1) < 1e-6 * r0:
            break
        rho1 = .5 * rho1 + .5 * n
    a1 = math.sqrt(k * Rg * t1)
    if c1 / a1 > .92:
        return None
    U1m, U1s = w * r1m, w * r1s
    W1m = math.hypot(c1, U1m)
    b1f = math.degrees(math.atan2(U1m, c1))
    M1rel = math.hypot(c1, U1s) / a1
    # 喉部チョーク: 翼角方向の流路面積
    Ath = A1 * math.cos(math.radians(v["beta1"])) * (1 - blk / (2 * math.pi * r1m) * .8) * 1.08
    t0r = t1 + W1m ** 2 / (2 * cp)
    p1s = p1 * 1e6 * (t1 / T1) ** (k / (k - 1))
    p0r = p1s * (t0r / t1) ** (k / (k - 1))
    m_ch = Ath * p0r * math.sqrt(k / (Rg * t0r)) * (2 / (k + 1)) ** ((k + 1) / (2 * (k - 1)))
    if m > .995 * m_ch:
        return None
    # 出口
    b2a = math.radians(v["beta2"])
    slip = 1 - math.sqrt(max(math.cos(b2a), .05)) / v["Z"] ** .7
    A2 = math.pi * 2 * r2 * b2 * (1 - v["Z"] * v["tb"] / 1000 / (2 * math.pi * r2 * max(math.cos(b2a), .3)))
    rho2, eta = r0 * 1.6, .85
    for _ in range(60):
        cm2 = m / (rho2 * A2 * .96)
        cu2 = slip * U2 - cm2 * math.tan(b2a)
        dh = U2 * max(cu2, .05 * U2)
        c2 = math.hypot(cm2, cu2)
        W2 = math.hypot(cm2, U2 - cu2)
        T02 = T1 + dh / cp
        t2 = T02 - c2 * c2 / (2 * cp)
        if t2 < .3 * T1:
            return None
        # 損失
        inc = math.radians(b1f - v["beta1"])
        l_inc = .6 * (W1m * math.sin(inc)) ** 2 / 2
        W1s = math.hypot(c1, U1s)
        Df = 1 - W2 / W1s + .75 * dh / U2 ** 2 * W2 / W1s / (v["Z"] / math.pi * (1 - r1s / r2) + 2 * r1s / r2)
        Df = max(Df, 0)
        l_bl = .05 * Df ** 2 * U2 ** 2
        Lb = .5 * (v["Lz"] / 1000 + (r2 - r1m)) * 1.4 / max(math.cos(math.radians((v["beta1"] + v["beta2"]) / 2)), .3)
        Dh = 4 * (A2 * math.cos(b2a) + Ath) / 2 / (2 * v["Z"] * (b2 + (r1s - r1h)) / 2 + math.pi * (r2 + r1m))
        Wm = (W1m + W2) / 2
        Re = max(rho1 * Wm * Dh / a["mu"], 1e4)
        cf = .0412 * Re ** -.1925
        l_sf = 5 * cf * Lb / Dh * Wm ** 2
        cl = op.get("clr", .35) / v["b2"] if v["cover"] == "なし" else 0
        l_cl = .6 * cl * cu2 * U2 * .6
        Reu = rho2 * U2 * r2 / a["mu"]
        l_df = (.0622 / max(Reu, 1e5) ** .2) * (r0 + rho2) / 2 * r2 ** 2 * U2 ** 3 / (4 * m)
        al2 = math.atan2(cu2, cm2)
        l_rc = .02 * math.sqrt(max(math.tan(min(al2, 1.45)), 0)) * Df ** 2 * U2 ** 2
        l_seal = .008 * dh
        # ディフューザ + 渦室
        r3, b3 = dif["D3"] / 2000, dif["b3"] / 1000
        cu3 = cu2 * r2 / r3 * .95
        cm3 = cm2 * (r2 * b2) / (r3 * b3)
        c3 = math.hypot(cu3, cm3)
        cfd = .005 * (1.8e5 / max(rho2 * c2 * 2 * b2 / a["mu"], 1e4)) ** .2
        l_vd = cfd * r2 * (1 - (r2 / r3) ** 1.5) * c2 ** 2 / (1.5 * b2 * max(math.cos(al2), .12)) * 1.0
        Av = math.pi * (dif["dv"] / 2000) ** 2
        c5 = m / (rho2 * 1.12 * Av)
        l_vo = .5 * cm3 ** 2 / 2 + .35 * max(cu3 - c5 * dif["dv"] / dif["dv"], 0) ** 2 / 2 + .15 * c5 ** 2 / 2 + (.5 * (c5 - cu3) ** 2 / 2 if c5 > cu3 else 0)
        wk = min(.15 + .35 * max(Df - .3, 0), .45)                      # 出口の後流が占める割合。減速が強いほど大きい
        l_mx = (wk / (1 - wk)) ** 2 / (1 + math.tan(al2) ** 2) * c2 ** 2 / 2 + .5 * wk ** 2 * c2 ** 2 / 2   # 混合損失（Johnston-Dean 型 + 周方向成分の一部）
        dhe = dh - (l_inc + l_bl + l_sf + l_cl + l_vd + l_vo + l_mx)
        dht = dh + l_df + l_rc + l_seal
        en = max(dhe / dht, .05)
        dhi = max(dh - l_inc - l_bl - l_sf - l_cl, .05 * dh)
        p2 = p1 * 1e6 * (1 + dhi / (cp * T1)) ** (k / (k - 1))
        p2s = p2 * (t2 / T02) ** (k / (k - 1))
        nr = p2s / (Rg * t2)
        if abs(nr - rho2) < 1e-5 * nr and abs(en - eta) < 1e-5:
            break
        rho2, eta = .5 * rho2 + .5 * nr, en
    pr = (1 + max(dhe, 0) / (cp * T1)) ** (k / (k - 1))
    T0 = T1 + dht / cp
    np_ = (k - 1) / k * math.log(pr) / math.log(T0 / T1) if pr > 1.001 else 0
    return dict(pr=pr, p2=p1 * pr, T2=T0, eta=eta, eta_p=np_, P=m * dht / 1000, U2=U2, Mu=U2 / math.sqrt(k * Rg * T1), M1rel=M1rel, inc=math.degrees(inc), Df=Df, W2W1=W2 / W1s, alpha2=math.degrees(al2), c2=c2,
                phi=m / (r0 * math.pi * r2 ** 2 * U2), psi=dht / U2 ** 2, choke=m / m_ch, Ns=w * math.sqrt(m / r0) / max(dhe, 1) ** .75,
                loss=dict(入射=l_inc / dht, 翼負荷=l_bl / dht, 摩擦=l_sf / dht, 先端すきま=l_cl / dht, ディフューザ=l_vd / dht, 渦室=l_vo / dht, 混合=l_mx / dht, 円板摩擦等=(l_df + l_rc + l_seal) / dht), src=a["src"])


def machine(V, op, m, rpm):
    """多段（段数は V の長さ）。V: [(インペラ値, 渦室値)], 段間は冷却器で t_cool へ。
    インペラ値の rr は rpm に対する回転数の比、shaft は軸の番号（無ければ 1 本の軸に全段が付く）"""
    p, T = op["ps"], op["ts"] + 273.15
    st = []
    for i, (im, vo) in enumerate(V):
        s = stage(im, dict(D3=vo["D3"], b3=vo["b3"], dv=vo["dv"]), dict(gas=op["gas"], p1=p, T1=T, clr=op.get("clr", .35)), m, rpm * im.get("rr", 1))
        if s is None:
            return None
        st.append(s)
        p = s["p2"]
        T = s["T2"]
        if i < len(V) - 1:
            p *= 1 - G.dp_gap(op, i)
            T = op.get("t_cool", 40) + 273.15
    P = sum(s["P"] for s in st)
    pm = P * .03 + 6.0e-9 * sum((rpm * r) ** 2 for r in {im.get("shaft", 0): im.get("rr", 1) for im, _ in V}.values()) * 1.0      # 軸受・歯車の損失は小歯車軸ごとに加える
    return dict(stages=st, pd=p, T2=T - 273.15, P=P + pm, P_mech=pm, eta=sum(s["eta"] * s["P"] for s in st) / (P + pm))


def curve(V, op, rpm, n=22, m_hint=None):
    """回転数一定の性能曲線。サージ推定点（圧力比最大点の少し大流量側）からチョークまで"""
    a = G.props(op["gas"], op["ts"] + 273.15, op["ps"])
    r1 = V[0][0]["D1s"] / 2000
    m_max = a["rho"] * math.pi * r1 ** 2 * a["a"] * .8
    ms = np.geomspace(m_max * .06, m_max, 70)
    pts = [(m, machine(V, op, m, rpm)) for m in ms]
    pts = [(m, r) for m, r in pts if r]
    if len(pts) < 4:
        return []
    lo, hi = pts[0][0], pts[-1][0]
    ms = np.linspace(max(lo, hi * .3), hi, n * 2)
    pts = [(m, machine(V, op, m, rpm)) for m in ms]
    pts = [(m, r) for m, r in pts if r]
    i = int(np.argmax([r["pd"] for _, r in pts]))
    sm = [j for j, (m, r) in enumerate(pts) if r["stages"][0]["alpha2"] < 74 and max(s["W2W1"] for s in r["stages"]) > 0]
    j = max(i, sm[0] if sm else 0)
    pts = pts[min(j, len(pts) - 3):]
    v1 = 60 / a["rho"]
    return [dict(m=m, q=m * v1, pd=r["pd"], P=r["P"], eta=r["eta"], T2=r["T2"]) for m, r in pts]


def simulate(V, op, rpm=None):
    rpm = rpm or op["rpm"]
    a = G.props(op["gas"], op["ts"] + 273.15, op["ps"])
    v1 = 60 / a["rho"]
    main = curve(V, op, rpm)
    if not main:
        raise ValueError("この回転数・寸法では性能曲線を計算できません（全域でチョーク）")
    q, pd = np.array([c["q"] for c in main]), np.array([c["pd"] for c in main])
    # 抵抗曲線: 静圧分 + 流量 2 乗分。要求点を通す
    rl, qr, pr_ = op.get("r_load", .7), op["q_req"], op["pd"]
    res = lambda x: op["ps"] + (pr_ - op["ps"]) * ((1 - rl) + rl * (x / qr) ** 2)
    d = pd - res(q)
    ix = np.nonzero(np.diff(np.sign(d)) < 0)[0]
    if len(ix):
        i = ix[-1]
        q0 = q[i] + (q[i + 1] - q[i]) * d[i] / (d[i] - d[i + 1])
        state = "交点あり"
    else:
        q0, state = (q[-1], "チョーク運転") if d[-1] > 0 else (q[0], "昇圧不足")
    r = machine(V, op, q0 / v1, rpm) or machine(V, op, q0 / v1 * .995, rpm)
    m = q0 / v1
    out = dict(q=float(q0), m=m, q_n=G.normal_flow(op["gas"], m), pd=r["pd"], P=r["P"], T2=r["T2"], eta=r["eta"], stages=r["stages"], state=state, surge=float((q0 - q[0]) / q0), choke=float((q[-1] - q0) / q0), sp=r["P"] / q0, u=max(s["U2"] for s in r["stages"]),
               torque=r["P"] * 1000 / (rpm * 2 * math.pi / 60), gas_src=a["src"], P_mech=r["P_mech"], T2_max=max(s["T2"] for s in r["stages"]) - 273.15)
    out["curve"], out["resist"] = main, [dict(q=float(x), pd=float(res(x))) for x in np.linspace(0, q[-1] * 1.05, 30)]
    # 要求圧力での吐出可能風量
    j = np.nonzero(pd >= pr_)[0]
    out["q_at_pd"] = float(np.interp(-pr_, -pd[j[0]:], q[j[0]:])) if len(j) else 0.0
    return out


def map_(V, op, rpm, fr=(.8, .9, 1.0, 1.05)):
    return [dict(speed=f, pts=curve(V, op, rpm * f, n=12)) for f in fr]
