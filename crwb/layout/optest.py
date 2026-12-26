"""模擬運転。配置から求めた容積・圧力損失・管の長さを使い、起動・定格・負荷変動・吐出弁の急閉・非常停止・冷却水の低下を
時間を追って計算する。容積はガスの質量とエネルギーの収支、圧縮機は定格点に合わせた特性、軸は回転慣性で表す。
図面から決まらない値（安全弁の設定、弁の動作時間など）は ASSUME の仮定値を使い、結果に必ず付ける"""
from __future__ import annotations
import math
import numpy as np
from scipy.integrate import solve_ivp
from ..parts.unit import get_unit
from ..perf import hxrate, gas as G, system, turbo
from . import flow, network, state
from .acoustic import bore, run_length

TESTS = {"start": "起動", "rated": "定格運転", "load": "負荷変動", "slam": "吐出弁の急閉", "trip": "非常停止", "water": "冷却水の低下"}
ASSUME = dict(t_valve=1.0, psv=1.10, psv1=1.15, t_ck=.15, t_bov=2.0, t_ctl=2.0, hdr=5.0, demand=.7, water=.4, trip=1.06, k_start=1.5)
TEXT = {"t_valve": ("吐出弁が閉まる時間", "s"), "psv": ("安全弁の設定圧力（吐出ゲージ圧に対する倍率）", "倍"), "psv1": ("段間の安全弁の設定圧力（同上）", "倍"), "t_ck": ("逆止弁が動く時間", "s"), "t_bov": ("放風弁（ターボ）が全開になる時間", "s"),
        "t_ctl": ("容量制御が動く時間", "s"), "hdr": ("使用側の配管とタンクの容積（定格流量の秒数）", "s"), "demand": ("負荷変動で減る先の流量（定格比）", "倍"), "water": ("冷却水が減る先の流量（定格比）", "倍"), "trip": ("高圧停止の設定（吐出ゲージ圧に対する倍率）", "倍"), "k_start": ("電動機の起動トルク（定格比）", "倍")}
RANGE = dict(t_valve=(.05, 60), psv=(1.02, 1.5), psv1=(1.02, 1.5), t_ck=(.02, 5), t_bov=(.05, 30), t_ctl=(.1, 60), hdr=(.5, 600), demand=(.1, 1.0), water=(0, 1.0), trip=(1.01, 1.4), k_start=(.3, 3))    # 画面で入力できる範囲
PA = .1013
CPO, RHOO = 2.0e3, 870.0                                                 # 油の比熱と密度


# ---- 配置から計算モデルを作る ----
class Seg:
    """配管の一区間: 圧力損失の係数、容積、慣性（長さ/断面積）"""

    def __init__(s):
        s.ids, s.dp, s.V, s.LA, s.L, s.psv = [], 0.0, 0.0, 0.0, 0.0, []


def _trace(net, V, st, n0, drops):
    """圧縮機の口 n0 から主流をたどり、逆止弁と冷却器で区切る。戻り: ([区間...], [区切りの部品...], 終端)"""
    segs, cuts, seen = [Seg()], [], set()
    n, end = net.nodes[n0].mate, None
    dp = {}
    for q in drops:
        dp.setdefault(q["iid"], []).append(q)
    while n:
        i = n[0]
        b, t, v = net.bodies[i], net.types[i], V[i]
        if b.role == "compressor":
            end = n
            break
        if i in seen:
            break
        seen.add(i)
        s = segs[-1]
        s.ids.append(i)
        d = sum(q["dp"] for q in dp.get(i, []) if q["leg"] not in ("油", "冷却水"))
        if b.role == "cooler" and i in state.MAIN:                       # 追加した冷却器は、容積と抵抗だけを見込む
            s.V += b.vol / 2
            s.dp += d
            cuts.append(i)
            segs.append(Seg())
            segs[-1].V += b.vol / 2
        elif t == "valve" and v["form"] == "逆止弁":
            cuts.append(i)
            segs.append(Seg())
            segs[-1].dp += d
        else:
            s.V += b.vol if t != "pipe" else 0
            s.dp += d
            if b.role not in ("vessel", "filter", "cooler"):
                L = run_length(t, v)
                s.L += L
                s.LA += L / (math.pi / 4 * bore(net.nodes[n].port.dn) ** 2)
                if t == "pipe":
                    s.V += L * math.pi / 4 * bore(v["dn"]) ** 2
        for k in b.ports:                                                # 安全弁の付いた枝
            m = net.nodes[(i, k.key)].mate
            if (i, k.key) != n and st.get((i, k.key)) and st[(i, k.key)].dead and m:
                r = _relief(net, m)
                if r:
                    segs[-1].psv.append(r)
        nx = [x for x in net.across(n) if not (st.get(x) and st[x].dead) and (x not in st or st[x].fluid == "ガス")]
        if not nx:
            break
        if not net.nodes[nx[0]].mate:
            end = nx[0]
            break
        n = net.nodes[nx[0]].mate
    return segs, cuts, end


def _relief(net, n, depth=0):
    while n and depth < 8:
        if net.types[n[0]] == "relief":
            return n[0]
        a = net.across(n)
        n = net.nodes[a[0]].mate if a else None
        depth += 1
    return None


class Plant:
    def __init__(s, U, V, op, materials=None, assume=None):
        s.U, s.V, s.op, s.kind = U, V, op, U.spec["kind"]
        s.A = ASSUME | (assume or {})
        pl = U.place(V)
        s.net = net = network.build(U, V, pl, materials)
        s.r0 = system.run(s.kind, V, op)
        s.st = state.assign(net, s.kind, op, s.r0, V)
        s.D = flow.drop(net, V, s.st, op["gas"])
        q, dpi = flow.corrected(s.kind, op, s.D)
        if s.kind != "screw":
            a = flow.gaps(op, s.D, s.r0["stages"])
            q |= {} if a is None else dict(dp_cool=a)
        s.opc = q
        s.r = r = system.run(s.kind, V, q)                               # 圧力損失を含めた定格点
        s.n = 1 if s.kind == "screw" else len(r["stages"])
        nz = lambda k, d: ("casing", d) if s.kind == "screw" else state.nozzle(net, s.kind, k, d)
        s.path = []
        for k in range(1, s.n + 1):
            segs, cuts, end = _trace(net, V, s.st, nz(k, "dis"), s.D)
            last = k == s.n
            if last and (end is None or net.bodies[end[0]].role == "compressor"):
                raise ValueError("吐出側の配管が出口までつながっていません。先に「検証」で外れた口を直してください")
            if not last and (end is None or end != nz(k + 1, "suc")):
                raise ValueError(f"{k} 段の吐出から {k + 1} 段の吸込まで配管がつながっていません。先に「検証」で外れた口を直してください")
            s.path.append((segs, cuts, end))
        suc, _, _ = _trace(net, V, s.st, nz(1, "suc"), s.D)
        s.suc = suc[0]
        if nz(1, "suc") not in s.st or not net.nodes[nz(1, "suc")].mate:
            raise ValueError("吸込側の配管がつながっていません")
        s._machine()
        s._volumes()
        s._thermal()

    # 圧縮機の特性を定格点に合わせる
    def _machine(s):
        op, r, V = s.opc, s.r, s.V
        gas = op["gas"]
        s.w0 = op["rpm"] * 2 * math.pi / 60
        s.m0 = r["m"]
        T1 = op["ts"] + 273.15
        g = G.props(gas, T1, op["ps"])
        s.k, s.cp, s.Rg = g["k"], g["cp"], g["Rg"] * g["Z"]
        s.p1, s.T1 = op["ps"], T1
        s.stg = []
        e = (s.k - 1) / s.k
        if s.kind == "screw":
            L = [dict(p1=op["ps"], p2=op["pd"], T1=T1, T2=r["T2"] + 273.15, P=r["P_ind"], ev=r["ev"])]
        elif s.kind == "turbo":
            a = r["stages"]
            L = [dict(p1=op["ps"] if i == 0 else a[i - 1]["p2"] * (1 - G.dp_gap(op, i - 1)), p2=q["p2"], T1=T1 if i == 0 else op.get("t_cool", 40) + 273.15, T2=q["T2"], P=q["P"]) for i, q in enumerate(a)]
        else:
            L = [dict(p1=q["p1"], p2=q["p2"], T1=T1 if i == 0 else op.get("t_cool", 40) + 273.15, T2=q["T2"] + 273.15, P=q["P"], ev=q["ev"]) for i, q in enumerate(r["stages"])]
        for i, q in enumerate(L):
            g = G.props(gas, round(q["T1"], 1), round(q["p1"], 4))
            q["rho1"], q["R"] = g["rho"], g["Rg"] * g["Z"]
            pr = q["p2"] / q["p1"]
            q["h"] = s.cp * q["T1"] * (pr ** e - 1)                      # 断熱ヘッド
            q["ef"] = s.m0 * q["h"] / (q["P"] * 1000)
            if s.kind == "turbo":
                s._map(i, q)
            else:
                q["n"] = math.log(q["T2"] / q["T1"]) / math.log(pr)      # 見かけの温度指数
                q["disp"] = s.m0 / q["rho1"] / s.w0                      # 有効な押しのけ量 m³/rad
                if s.kind == "screw":
                    q["leak"] = (1 / q["ev"] - 1) * s.m0 / (q["p2"] - q["p1"])
                    q["disp"] /= q["ev"]
                else:
                    c = op.get("cl", .14)
                    q["cl"], q["ev0"] = c, 1 + c - c * pr ** (1 / s.k)
                s.stg.append(q)
        s.Pm = r["P_mech"] * 1000
        m = V["motor"]
        d, l = .5 * m.get("D", .8 * min(m.get("W", 0), 2 * m["hc"])) / 1000, .75 * m["L"] / 1000      # 箱形電動機は、フレームの幅と軸心高さから
        J = math.pi / 32 * 7850 * l * d ** 4                             # 電動機の回転子（外形から推定）
        if s.kind == "screw":
            J = J * (V["motor_rpm"] / op["rpm"] if "motor_rpm" in V else 1) ** 2 + sum(math.pi / 32 * 7850 * V[q]["L"] / 1000 * (V[q]["D"] / 1000 * .8) ** 4 for q in ("male", "female") if q in V)
        elif s.kind == "turbo":
            J = J * (2970 / op["rpm"]) ** 2 * 1.6 + sum(math.pi / 32 * 7850 * q["b2"] / 1000 * 3 * (q["D2"] / 1000 * .8) ** 4 * q.get("rr", 1) ** 2 for q, _ in system.turbo_stages(V))
        elif "comp" in V and "Df" in V["comp"]:
            J += .75 * math.pi / 32 * 7850 * V["comp"]["bf"] / 1000 * (V["comp"]["Df"] / 1000) ** 4      # はずみ車（外周が厚い円板。中実の 0.75 倍と仮定）
        else:
            J *= 4                                                       # はずみ車・クランク軸の分
        s.J = s.op.get("J") or J
        s.Tr = r["P"] * 1000 / s.w0
        s.Trated = (op.get("power_rated") or m["kW"]) * 1000 / s.w0

    def _map(s, i, q):
        """遠心の 1 段の特性を、体積流量/回転数 とヘッド/回転数² の関係にする（相似則）"""
        op, V = s.opc, s.V
        im, vo = system.turbo_stages(V)[i]
        o = dict(gas=op["gas"], p1=q["p1"], T1=q["T1"], clr=op.get("clr", .35))
        cv = s.r["curve"]
        lo, hi = cv[0]["m"], cv[-1]["m"]
        X = []
        for m in np.linspace(lo * .55, hi * 1.12, 40):
            z = turbo.stage(im, vo, o, m, op["rpm"] * im.get("rr", 1))
            if z:
                X.append((m / q["rho1"] / s.w0, s.cp * q["T1"] * (z["pr"] ** ((s.k - 1) / s.k) - 1) / s.w0 ** 2, s.cp * (z["T2"] - q["T1"]) / s.w0 ** 2))
        X = np.array(X)
        j = int(X[:, 1].argmax())
        ph, ps = X[j, 0], X[j, 1]
        a = X[j:]
        # 頂点より小流量は、逆流までつながる 3 次曲線（Greitzer の形）。谷の高さは頂点の 0.72 倍と仮定
        x = np.linspace(0, 1, 9)[:-1]
        lowp = [(ph * u, ps * (.72 + .28 * (3 * u ** 2 - 2 * u ** 3)), X[j, 2] * (1 + .15 * (1 - u))) for u in x]
        neg = [(-ph * u, ps * (.72 + 1.5 * u ** 2), X[j, 2] * 1.15) for u in np.linspace(2, .1, 12)]
        e = a[-1]
        over = [(e[0] * f, e[1] * g, e[2]) for f, g in ((1.02, .55), (1.04, 0), (1.3, -4))]
        s.stg.append(q | dict(tab=np.array(neg + lowp + a.tolist() + over), sg=lo / q["rho1"] / s.w0))
        t = s.stg[-1]["tab"]                                             # 定格点を正確に通るよう高さを合わせる
        x0 = s.m0 / q["rho1"] / s.w0
        t[:, 1] *= q["h"] / s.w0 ** 2 / np.interp(x0, t[:, 0], t[:, 1])
        t[:, 2] *= s.cp * (q["T2"] - q["T1"]) / s.w0 ** 2 / np.interp(x0, t[:, 0], t[:, 2])

    def _volumes(s):
        """容積と抵抗。抵抗は dp = K m|m| / ρ（MPa, kg/s, kg/m³）"""
        op, m0 = s.op, s.m0
        s.K_suc = s.suc.dp / 1000 / m0 ** 2 * s.stg[0]["rho1"]
        s.vol = []                                                       # dict(name, V, p, T, psv)
        s.links = []
        gas = op["gas"]
        for k, (segs, cuts, end) in enumerate(s.path):
            q = s.stg[k]
            rho = lambda p, T: p * 1e6 / (q["R"] * T)
            p2, T2 = q["p2"], q["T2"]
            if k < s.n - 1:
                a, b = segs[0], segs[-1]
                if len(segs) < 2:
                    raise ValueError("段間に冷却器がありません")
                pc, Tc = s.stg[k + 1]["p1"], s.stg[k + 1]["T1"]
                s.vol += [dict(name=f"{k + 1}段吐出", V=a.V, p=p2, T=T2, psv=a.psv, set=s.A["psv1"]), dict(name=f"{k + 2}段吸込", V=b.V, p=pc, T=Tc, psv=b.psv, set=s.A["psv1"])]
                s.links.append(dict(K=(p2 - pc) / m0 ** 2 * rho(p2, T2), cooler=True))
            else:
                ac = cuts[:1] and cuts[0] in state.MAIN and s.kind != "screw"      # 後部冷却器
                a, b = segs[0], segs[-1] if len(segs) > (2 if ac else 1) else None
                pe = op["pd"] if s.kind != "turbo" else s._resist(s.r["q"])
                if b is None:
                    raise ValueError("吐出側に逆止弁がありません。停止した時の逆流を計算できません")
                if ac:
                    pc = max(p2 * (1 - G.dp_gap(s.opc, k)) - a.dp / 1000, pe + .4 * b.dp / 1000 + 1e-5)
                    s.vol.append(dict(name="吐出（後部冷却器の手前）", V=a.V, p=p2, T=T2, psv=a.psv, set=s.A["psv"]))
                    s.links.append(dict(K=(p2 - pc) / m0 ** 2 * rho(p2, T2), cooler=True))
                    a, p2, T2 = segs[1], pc, op.get("t_cool", 40) + 273.15
                Vl = 0.0
                if s.kind == "screw":                                    # 分離器の下 1/3 は油
                    Vl = .33 * sum(s.net.bodies[i].vol for i in a.ids if s.net.types[i] == "vessel")
                s.Voil = Vl
                s.vol += [dict(name="吐出（逆止弁の手前）", V=a.V - Vl, p=p2, T=T2, psv=a.psv, set=s.A["psv"]), dict(name="送出（逆止弁の先）", V=max(b.V, 1e-3), p=pe + .4 * b.dp / 1000, T=T2, psv=b.psv, set=s.A["psv"])]
                s.links.append(dict(K=max(p2 - pe - .4 * b.dp / 1000, 1e-5) / m0 ** 2 * rho(p2, T2), check=True))
                s.links.append(dict(K=max(.4 * b.dp / 1000, 1e-5) / m0 ** 2 * rho(pe, T2), out=True))
                s.pe0 = pe
                s.LA = b.LA
        for v in s.vol:
            v["R"] = v["p"] * 1e6 / (G.props(gas, round(v["T"], 1), round(v["p"], 4))["rho"] * v["T"])
            v["Apsv"] = sum(math.pi / 4 * (.6 * bore(s.V[i]["dn"])) ** 2 for i in v["psv"])
            v["ps"] = (v["p"] - PA) * v["set"] + PA
        for k in range(s.n):                                             # 同じ段の区間は、冷却器を通して 1 つの安全弁で守られる
            g = s.vol[2 * k:2 * k + 2 if k < s.n - 1 else -1]
            a = [v for v in g if v["Apsv"]]
            for v in g:
                v["prot"], v["via"], v["lim"] = bool(a), False, min((x["ps"] for x in a), default=v["ps"])
        # 逆止弁は先へしか流さない。手前の安全弁は、逆止弁の先では圧縮機から来る圧力だけを抑える（via）。先の安全弁は、逆止弁が固着すると手前を守れないので数えない
        b = s.vol[-1]
        c = a + [b] * bool(b["Apsv"])
        b["prot"], b["via"], b["lim"] = bool(c), bool(a) and not b["Apsv"], min((x["ps"] for x in c), default=b["ps"])
        s.LAd = [max(sum(x.LA for x in segs[:1]), 5.0) for segs, *_ in s.path]
        s.Vh = s.A["hdr"] * m0 * s.vol[-1]["R"] * s.vol[-1]["T"] / (s.pe0 * 1e6)

    def _resist(s, q):
        op = s.op
        rl = op.get("r_load", .7)
        return op["ps"] + (op["pd"] - op["ps"]) * ((1 - rl) + rl * (max(q, 0) / op["q_req"]) ** 2)

    def _thermal(s):
        c, r = s.V["cooler"], s.r
        s.mw0 = max(r["cooler"].get("water") or 0, .1) * 995 / 3600
        A = math.pi * c["do"] / 1000 * c["L"] / 1000 * c["nt"]
        s.Mc = A * 1.5e-3 * 8500 * 1.5                                   # 管束と管板の質量 kg（概算）
        s.twi = state.WATER_IN + 273.15
        if s.kind == "screw":
            s.mo = r["m_oil"]
            s.Tinj = r["T2"] + 273.15 - r["P"] * 1000 / (s.mo * CPO + s.m0 * s.cp)      # 定格の給油温度（性能計算と同じ熱収支）
            Ch, Th, Tc = s.mo * CPO, r["T2"] + 273.15, s.Tinj
            s.Mo = RHOO * (s.Voil + sum(math.pi / 4 * bore(s.V[i]["dn"]) ** 2 * run_length(t, s.V[i]) for i, t in s.net.types.items() if t == "line" and (state.of_body(s.st, s.net, i) or s.st[next(iter(s.st))]).fluid == "油"))
        else:
            q = s.stg[0]
            Ch, Th, Tc = s.m0 * s.cp, q["T2"], op_tc(s.op)
        s.Ch0 = Ch
        s.eps0 = min((Th - Tc) / (Th - s.twi), .97)
        s.NTU0 = _ntu(s.eps0 * Ch / min(Ch, s.mw0 * 4186), min(Ch, s.mw0 * 4186) / max(Ch, s.mw0 * 4186))
        s.UA0 = s.NTU0 * min(Ch, s.mw0 * 4186)
        s.hx = [dict(UA0=s.UA0, mw0=s.mw0, Mc=s.Mc)]                     # 冷却器ごとの値。1 台目は上の値
        for k in range(1, sum("cooler" in q for q in s.links)):
            c, q = r["coolers"][k], s.V[r["coolers"][k]["iid"]]
            cw = max(c.get("water") or 0, .1) * 995 / 3600 * 4186
            e = min((s.stg[k]["T2"] - Tc) / (s.stg[k]["T2"] - s.twi), .97)
            s.hx.append(dict(UA0=_ntu(e * Ch / min(Ch, cw), min(Ch, cw) / max(Ch, cw)) * min(Ch, cw), mw0=cw / 4186, Mc=math.pi * q["do"] / 1000 * q["L"] / 1000 * q["nt"] * 1.5e-3 * 8500 * 1.5))

    def eps(s, w, mh=1.0, k=0):
        """冷却器 k の温度効率（高温側基準）。w, mh: 水と高温側の流量の定格比"""
        w, mh, h = max(w, 1e-3), max(mh, 1e-3), s.hx[k]
        UA = h["UA0"] / (.7 * mh ** -.6 + .3 * w ** -.8)                 # 高温側の熱抵抗を 7 割と仮定
        Ch, Cw = s.Ch0 * mh, h["mw0"] * 4186 * w
        lo, hi = min(Ch, Cw), max(Ch, Cw)
        n, c = UA / lo, lo / hi
        e = (1 - math.exp(-n * (1 - c))) / (1 - c * math.exp(-n * (1 - c))) if c < .999 else n / (1 + n)
        return e * lo / Ch

    # ---- 圧縮機 ----
    def comp(s, k, w, p1, T1, p2, m=None, u=1.0):
        """段 k の (流量, 出口温度, 軸トルク)。turbo は流量 m を与える"""
        q = s.stg[k]
        rho = q["rho1"] * p1 / q["p1"] * q["T1"] / T1
        e = (s.k - 1) / s.k
        if s.kind == "turbo":
            W = max(w, 1.0)
            x = m / rho / W
            t = q["tab"]
            wk = np.interp(x, t[:, 0], t[:, 2]) * W * W
            return m, T1 + wk / s.cp, abs(m) * wk / W
        pr = max(p2 / p1, .2)
        h = s.cp * T1 * (pr ** e - 1)
        if s.kind == "screw":
            md = q["disp"] * rho * w * u
            f = q["leak"] * (p2 - p1)
            md_ = md - f if p2 > p1 else md
            tq = q["disp"] * rho * u * h * q["ev"] / q["ef"] if w > 0 else q["disp"] * rho * u * h * .5
            return md_, T1 * pr ** q["n"], tq
        ev = max(1 + q["cl"] - q["cl"] * pr ** (1 / s.k), 0) / q["ev0"] if pr > 1 else 1 / q["ev0"]
        mk = q["disp"] * rho * max(w, 0) * ev * u
        return mk, T1 * max(pr, 1) ** q["n"], (mk / max(w, 1e-3) * max(h, 0) / q["ef"])

    def head(s, k, w, p1, T1, m):
        """遠心の段の出口圧力"""
        q = s.stg[k]
        rho = q["rho1"] * p1 / q["p1"] * q["T1"] / T1
        W = max(w, 1.0)
        t = q["tab"]
        h = np.interp(m / rho / W, t[:, 0], t[:, 1]) * W * W
        return p1 * max(1 + h / (s.cp * T1), .05) ** (s.k / (s.k - 1))

    def margin(s, k, w, p1, T1, m):
        """サージまでの流量の余裕（負なら越えている）"""
        q = s.stg[k]
        rho = q["rho1"] * p1 / q["p1"] * q["T1"] / T1
        x = m / rho / max(w, 1.0)
        return (x - q["sg"]) / max(x, q["sg"])


def op_tc(op):
    return op.get("t_cool", 40) + 273.15


def _ntu(e, c):
    e = min(max(e, .01), .995)
    if c > .999:
        return e / (1 - e)
    x = (e - 1) / (e * c - 1)
    return math.log(1 / max(x, 1e-6)) / (1 - c) if x < 1 else .1


def _q(K, rho, d):
    """圧力差 d に対する流量（0 付近は滑らかに）"""
    return math.copysign(math.sqrt(rho / K * (math.sqrt(d * d + 1e-10) - 1e-5)), d)


# ---- 時間積分 ----
def simulate(P, T, sc, y0=None, n=400):
    """sc: dict(motor(t), valve(t), water(t), demand(t) または None, bov(t, 状態), ctl, w0)。戻り: dict(t, w, p[], T[], m[], ...)"""
    nv, N = len(P.vol), P.n
    tb = P.kind == "turbo"
    sw = P.kind == "screw"
    # 状態: [回転角速度/定格, (p, 質量)×容積, 使用側圧力, 逆止弁, 放風弁, 制御, 冷却器出口温度, 油温, (流量)×段, 送出流量]
    nc = 0 if sw else len(P.hx)                                          # 冷却器の台数。2 台目からの出口温度は油温の後に置く
    x2 = max(nc - 1, 0)
    ix = dict(w=0, v=1, hd=1 + 2 * nv, ck=2 + 2 * nv, bv=3 + 2 * nv, ct=4 + 2 * nv, tc=5 + 2 * nv, to=6 + 2 * nv, m=7 + 2 * nv + x2)
    itc = [ix["tc"], *range(7 + 2 * nv, 7 + 2 * nv + x2)]
    ny = 7 + 2 * nv + x2 + (N if tb else 0)
    M0 = [v["p"] * 1e6 * v["V"] / (v["R"] * v["T"]) for v in P.vol]
    A = P.A
    dem = sc.get("demand")

    def init():
        y = np.zeros(ny)
        y[0] = 1.0
        for i, v in enumerate(P.vol):
            y[1 + 2 * i], y[2 + 2 * i] = v["p"], 1.0
        y[ix["hd"]], y[ix["ck"]], y[ix["ct"]] = P.pe0, 1.0, 1.0
        y[itc] = P.Tinj if sw else op_tc(P.op)
        y[ix["to"]] = P.r["T2"] + 273.15 if sw else 300
        if tb:
            y[ix["m"]:] = P.m0
        return y

    def psv(v, p, T):
        if not v["Apsv"] or p <= v["ps"]:
            return 0.0
        x = min((p - v["ps"]) / (.1 * (v["ps"] - PA)), 1.0)
        return x * .8 * v["Apsv"] * p * 1e6 * math.sqrt(P.k / (v["R"] * T)) * (2 / (P.k + 1)) ** ((P.k + 1) / 2 / (P.k - 1))

    cnt = [0]

    def f(t, y, full=False):
        cnt[0] += 1
        if cnt[0] > 150000:
            raise ValueError("圧力の振動が速く、決めた計算量で終わりません")
        d = np.zeros(ny)
        w = y[0] * P.w0
        p = [max(y[1 + 2 * i], 1e-3) for i in range(nv)]
        M = [max(y[2 + 2 * i], 1e-4) * M0[i] for i in range(nv)]
        Tv = [min(max(p[i] * 1e6 * v["V"] / (v["R"] * M[i]), 150.0), 900.0) for i, v in enumerate(P.vol)]
        ct = min(max(y[ix["ct"]], .1), 1.0)
        mi, mo_ = [0.0] * nv, [0.0] * nv                                 # 入る流量×温度, 出る流量
        md = [0.0] * nv                                                  # 質量の収支
        tq, ms, T2s, mg = 0.0, [], [], []

        def move(i, j, m, Ti):
            """容積 i から j へ m kg/s（負なら逆）。None は外部"""
            a, b, m = (i, j, m) if m >= 0 else (j, i, -m)
            Ta = Ti if m >= 0 and a is i else (Tv[a] if a is not None else P.T1)
            if a is not None:
                md[a] -= m
                mi[a] -= m * Tv[a]
            if b is not None:
                md[b] += m
                mi[b] += m * (Ta if a is i else Ta)
        # 圧縮機
        for k in range(N):
            if k == 0:
                src, T1, p1 = None, P.T1, P.op["ps"]
            else:
                src = 2 * k - 1
                T1, p1 = Tv[src], p[src]
            dst = 2 * k
            m = y[ix["m"] + k] if tb else None
            if k == 0:
                for _ in range(1 if tb else 3):                          # 吸込配管の圧力損失
                    q = m if tb else P.comp(0, w, p1, T1, p[0], u=ct)[0]
                    p1 = P.op["ps"] - P.K_suc * q * abs(q) / P.stg[0]["rho1"]
                    p1 = min(max(p1, .3 * P.op["ps"]), 1.5 * P.op["ps"])
            if tb:
                if k == 0:
                    p1 *= .4 + .6 * ct                                   # 吸込調節弁
                m, T2, x = P.comp(k, w, p1, T1, p[dst], m)
                d[ix["m"] + k] = (P.head(k, w, p1, T1, m) - p[dst]) * 1e6 / P.LAd[k]
                mg.append(P.margin(k, w, p1, T1, m))
            else:
                m, T2, x = P.comp(k, w, p1, T1, p[dst], u=ct)
                if sw:                                                   # 油で冷やされる。性能計算と同じ熱収支
                    Tj = y[ix["tc"]]
                    T2 = Tj + max(x * max(w, 0) + P.Pm * max(y[0], 0) ** 2, 0) / (P.mo * max(min(p[0] / P.vol[0]["p"], 1.2), .15) ** .5 * CPO + abs(m) * P.cp) if w > 0 else Tv[0]
            tq += x
            ms.append(m)
            T2s.append(T2)
            move(src, dst, m, T2)
        # 冷却器を通る流れ
        for k in range(nc):
            i, j, c, h = 2 * k, 2 * k + 1, itc[k], P.hx[k]
            m = _q(P.links[k]["K"], p[i] * 1e6 / (P.vol[i]["R"] * Tv[i]), p[i] - p[j])
            move(i, j, m, y[c] if m > 0 else Tv[j])
            tgt = Tv[i] - P.eps(sc["water"](t), abs(m) / P.m0, k) * (Tv[i] - P.twi)
            d[c] = (tgt - y[c]) / (h["Mc"] * 400 / h["UA0"])
        i, j = nv - 2, nv - 1
        ck = min(max(y[ix["ck"]], 0.0), 1.0)
        L1, L2 = P.links[-2], P.links[-1]
        d[ix["ck"]] = ((1.0 if p[i] > p[j] else 0.0) - ck) / (A["t_ck"] / 2.5)
        mc = _q(L1["K"], (p[i] if p[i] > p[j] else p[j]) * 1e6 / (P.vol[i]["R"] * Tv[i]), p[i] - p[j]) * ck
        move(i, j, mc, Tv[i])
        th = max(sc["valve"](t), 0.0)
        hd = y[ix["hd"]]
        me = _q(L2["K"], p[j] * 1e6 / (P.vol[j]["R"] * Tv[j]), p[j] - hd) * th
        move(j, None, me, Tv[j])
        if dem:                                                          # 使用側のタンク。使う量を与える
            use = dem(t) * P.m0
            d[ix["hd"]] = P.vol[j]["R"] * Tv[j] / (P.Vh * 1e6) * (me - use)
            e = (P.pe0 - hd) / (P.pe0 - PA)
            d[ix["ct"]] = (min(max(1.0 + 12 * e - .0, .3), 1.0) - ct) / A["t_ctl"] if e < 0 or ct < 1 else 0.0
        elif tb:
            hp = P._resist(max(me, 0) / P.m0 * P.r["q"] / max(sc.get("res", lambda t: 1.0)(t), 1e-3))
            d[ix["hd"]] = (hp - hd) / .3
        # 放風弁（遠心）と安全弁
        bv = min(max(y[ix["bv"]], 0.0), 1.0)
        if tb:
            d[ix["bv"]] = np.clip((sc["bov"](t, min(mg)) - bv) / .05, -1.0 / 10, 1.0 / A["t_bov"])
            mb = bv * 1.1 * P.m0 * p[i] / P.vol[i]["p"] * math.sqrt(P.vol[i]["T"] / Tv[i]) * math.sqrt(min(max((p[i] - PA) / (.5 * p[i]), 0), 1))
            move(i, None, mb, Tv[i])
        else:
            mb = 0.0
        rel = [psv(v, p[q], Tv[q]) for q, v in enumerate(P.vol)]
        for q, x in enumerate(rel):
            if x:
                move(q, None, x, Tv[q])
        if sc.get("vent"):
            x = sc["vent"](t)
            if x:
                move(i, None, x * P.m0 * max(p[i] - PA, 0) / (P.vol[i]["p"] - PA), Tv[i])
        for q, v in enumerate(P.vol):
            d[2 + 2 * q] = md[q] / M0[q]
            d[1 + 2 * q] = P.k * v["R"] / v["V"] * mi[q] / 1e6
        if sw:                                                           # 油: 分離器の油と冷却器
            fo = max(min(p[0] / P.vol[0]["p"], 1.2), .02) ** .5
            to = y[ix["to"]]
            d[ix["to"]] = P.mo * fo * (T2s[0] - to) / max(P.Mo, 1) if w > .05 * P.w0 else 0
            tgt = to - P.eps(sc["water"](t), fo) * (to - P.twi)
            d[ix["tc"]] = (tgt - y[ix["tc"]]) / (P.Mc * 400 / P.UA0)
        # 軸
        tm = sc["motor"](t, y[0])
        fr = P.Pm / P.w0 * y[0]
        dw = (tm - tq - fr) / P.J / P.w0
        if not sw and y[0] <= 0 and dw < 0:                              # 往復は弁があり逆転しない。遠心は逆流しても軸の逆転を計算しない
            dw = 0.0
        d[0] = dw
        if full:
            return dict(m=ms, T2=T2s, mg=mg, p=p, Tv=Tv, me=me, mc=mc, psv=rel, bov=mb, P=(tq * w + P.Pm * y[0] ** 2) / 1000, tm=tm, hd=hd, tc=y[ix["tc"]], tcs=y[itc], to=y[ix["to"]], ct=ct)
        return d
    ix["tcs"] = itc
    y0 = init() if y0 is None else y0(init(), ix)
    def back(t, y):                                                      # 逆流が始まったら、そこで計算を止める（結果は出ている）
        return float(min(y[ix["m"]:])) + .05 * P.m0 if tb and y[0] > .3 else 1.0
    back.terminal = True
    brk = sorted({0.0, T, *(b for b in sc.get("breaks", ()) if 0 < b < T)})
    ts, ys = [], []
    for a, b in zip(brk, brk[1:]):
        nn = max(20, int(n * (b - a) / T))
        tt = np.unique(np.r_[np.linspace(a, b, nn), a + np.geomspace(1e-3, 1, 40) * min(b - a, 2.0)])
        s = solve_ivp(f, (a, b), y0, method="LSODA", t_eval=tt, rtol=1e-4, atol=1e-6, max_step=max((b - a) / 20, .01), events=back)
        if not s.success or not np.isfinite(s.y).all():
            raise ValueError("計算が発散しました")
        ts.append(s.t); ys.append(s.y.T)
        if not len(s.t):
            break
        y0 = s.y[:, -1]
        if s.status == 1:                                                # 逆流の瞬間も記録に含める
            ts.append(s.t_events[0]); ys.append(s.y_events[0])
            break
    t, y = np.concatenate(ts), np.vstack(ys)
    o = [f(a, b, True) for a, b in zip(t, y)]
    out = dict(t=t, w=y[:, 0], y=y, ix=ix)
    for k in ("me", "mc", "bov", "P", "hd", "tc", "to", "ct", "tm"):
        out[k] = np.array([q[k] for q in o])
    for k in ("m", "T2", "mg", "p", "Tv", "psv", "tcs"):
        out[k] = np.array([q[k] for q in o]) if o[0][k] is not None and len(o[0][k]) else None
    return out


# ---- 試験 ----
def _motor(P, on=lambda t: True):
    """電動機のトルク。定格点で性能計算の軸トルクと釣り合う。滑り 1.2%、最大 2.2 倍"""
    def f(t, w):
        if not on(t):
            return 0.0
        return min(P.Tr * (1 + (1 - w) / .012), max(P.A["k_start"], 1.0) * P.Trated if w < .9 else 2.2 * P.Trated)
    return f


def _base(P):
    return dict(motor=_motor(P), valve=lambda t: 1.0, water=lambda t: 1.0, bov=lambda t, mg: 0.0)


def _ramp(t0, dt, a, b):
    return lambda t: a if t < t0 else b if t > t0 + dt else a + (b - a) * (t - t0) / dt


def _anti(t0):
    """サージ防止: 余裕が 10% を切ると放風弁を開き始め、4% で全開の指令"""
    return lambda t, mg: min(max((.10 - mg) / .06, 0.0), 1.0) if t > t0 else 0.0


class Rep:
    def __init__(s):
        s.items = []

    def add(s, st, name, why, fix="", val=None, lim=None, unit=""):
        s.items.append(dict(state=st, name=name, why=why, fix=fix, val=val, lim=lim, unit=unit))


def _added(P, R, o, a=1.0, i=-1):
    """追加した熱交換器の、時刻 i の流量・温度でのガスの出口温度（その状態で落ち着いたとみなす）。a: 冷却水の定格比。能力を計算できない物は出さない（検証で「判定できない」と出る）"""
    for x, h in P.st.hx.items():
        if not isinstance(h, dict):
            continue
        k, j = next(((k, j) for k, (segs, *_) in enumerate(P.path) for j, s in enumerate(segs) if x in s.ids), (None, 0))
        if k is None:
            continue
        q = 2 * k + min(j, 1)
        nm, m = P.net.names[x], float(o["me"][i] if k == P.n - 1 else o["m"][i, k + 1])
        try:
            r = hxrate.rate(P.net.types[x], P.V[x], P.op["gas"], m, float(o["Tv"][i, q]) - 273.15, float(o["p"][i, q]), h["mw"] * a, h["kind"] == "parallel")
        except hxrate.NotRated as e:
            R.add("na", f"{nm} のガス出口温度", f"計算できません（{e}）", "条件を直すか、熱交換器の伝熱計算で確かめてください")
            continue
        lim = h["target"] if h["T2"] <= h.get("target", 0) else None
        R.add("ok" if lim is None or r["T2"] <= lim + 5 else "warn", f"{nm} のガス出口温度", (f"冷却水が {a * 100:.0f}% に減ると、{h['T2']:.1f} ℃ から {r['T2']:.1f} ℃ になります" if a < 1 else f"{r['T2']:.1f} ℃（冷却水 {r['qw']:.1f} m³/h）") + f"。冷却水の出口は {r['tw2']:.1f} ℃ です。温度が落ち着いた後の値です", "" if lim is None or r["T2"] <= lim + 5 else "使用側で困らない温度か確かめてください", round(r["T2"], 1), None if lim is None else lim + 5, "℃")


def _first(t, c):
    i = np.nonzero(c)[0]
    return float(t[i[0]]) if len(i) else None


def _tlim(P):
    if P.kind == "screw":
        return 100 if P.op.get("oil", True) else 200
    return 180 if P.kind == "turbo" else 135 if P.op["gas"] in ("Hydrogen", "Helium") else 150


def _common(P, R, o, what):
    """どの試験でも見る項目: 圧力の上限"""
    for i, v in enumerate(P.vol):
        x = float(o["p"][:, i].max())
        lim = (v["lim"] - PA) * 1.1 + PA
        if x > v["lim"] * 1.002:
            op = v["prot"]
            far = not op and i >= 2 * P.n - 2 and P.vol[-1]["Apsv"]     # 安全弁が逆止弁の先にだけある
            R.add("ng" if x > lim or not op else "warn", f"{v['name']}の圧力", f"最高 {x:.3f} MPa まで上がり、安全弁の設定 {v['lim']:.3f} MPa を超えます" + ("。安全弁が吹いて、上限の 1.1 倍以内に収まります" if op and x <= lim else "。安全弁が逆止弁の先にだけあります。逆止弁が閉じたまま固着すると、この区間を守れません" if far else "。この区間に安全弁がありません" if not op else "。安全弁が吹いても上限の 1.1 倍を超えます") + ("。逆止弁の手前の安全弁で抑えられるのは、圧縮機から来る圧力だけです。送出側から入る圧力は、使用側の安全弁で守ってください" if v["via"] else ""), "" if x <= lim and op else ("安全弁を逆止弁の手前へ移してください" if far else "安全弁を付けてください" if not op else f"安全弁の口径を {math.sqrt(max((x - PA) / (lim - PA), 1.05)):.2f} 倍以上にするか、容積を増やしてください"), round(x, 4), round(lim, 4), "MPa")


def _surge(P, R, o, fix):
    if P.kind != "turbo":
        return
    m = o["mg"]
    run = o["w"] > .3
    q = o["m"]
    if (q[run] < -.01 * P.m0).any():
        t = _first(o["t"], (q < 0).any(1) & run)
        R.add("ng", "サージ（逆流）", f"{t:.2f} 秒後に、圧縮機の中のガスが逆流します。軸受と羽根車を傷めます（逆流が始まった所で計算を止めました）", fix)
    elif (m[run] < 0).any():
        t = _first(o["t"], (m < 0).any(1) & run)
        R.add("warn", "サージ", f"{t:.2f} 秒後に、サージが始まる流量を最大 {-m[run].min() * 100:.0f}% 下回ります", fix, round(float(m[run].min() * 100), 1), 0, "%")
    else:
        R.add("ok" if m[run].min() > .05 else "warn", "サージまでの余裕", f"流量の余裕は最小 {m[run].min() * 100:.0f}% です", "" if m[run].min() > .05 else fix, round(float(m[run].min() * 100), 1), 5, "%")


def t_rated(P):
    o = simulate(P, 30.0, _base(P))
    R = Rep()
    k = -1
    last = P.vol[-2]
    e = dict(流量=o["me"][k] / P.m0 - 1, 軸動力=o["P"][k] / P.r["P"] - 1, 吐出圧力=o["p"][k, -2] / last["p"] - 1)
    w = max(map(abs, e.values()))
    d = float(np.abs(np.diff(o["me"][-40:])).max() / P.m0)
    R.add("ok" if w < .03 and d < 1e-3 else "warn", "安定して運転できるか", f"30 秒後の変動は {d * 100:.3f}%。性能計算（圧力損失込み）との差は、" + "、".join(f"{a} {b * 100:+.2f}%" for a, b in e.items()) + " です", "" if w < .03 else "性能計算と差があります。仕様の値を確かめてください", round(w * 100, 2), 3, "%")
    T = float(max(o["T2"][k])) - 273.15
    R.add("ok" if T <= _tlim(P) else "ng", "吐出温度", f"{T:.1f} ℃（上限 {_tlim(P)} ℃）", "" if T <= _tlim(P) else "冷却を強めるか、圧力比を下げてください", round(T, 1), _tlim(P), "℃")
    kW = P.op.get("power_rated") or P.V["motor"]["kW"]
    R.add("ok" if o["P"][k] <= kW * .95 else "ng", "電動機の余裕", f"{o['P'][k]:.1f} kW（定格 {kW:g} kW の {o['P'][k] / kW * 100:.0f}%）", "", round(float(o["P"][k]), 1), kW, "kW")
    _added(P, R, o)
    _surge(P, R, o, "運転する流量を増やすか、吐出圧力を下げてください")
    _common(P, R, o, "")
    return o, R, e


def t_start(P):
    b = _base(P)
    tb = P.kind == "turbo"

    def y0(y, ix):
        """止まった状態: 逆止弁の手前は吸込圧力、先は使用側の圧力"""
        y[0] = .01
        n = len(P.vol)
        for i, v in enumerate(P.vol[:-1]):
            y[1 + 2 * i] = P.op["ps"]
            y[2 + 2 * i] = P.op["ps"] / v["p"] * v["T"] / P.T1
        y[1 + 2 * (n - 1)] = P.pe0
        y[ix["ck"]] = 0
        y[ix["tcs"]] = P.T1 if P.kind != "screw" else P.T1 + 5
        y[ix["to"]] = P.T1 + 5
        if tb:
            y[ix["m"]:] = .3 * P.m0 * .01
            y[ix["bv"]] = 1.0
            y[ix["ct"]] = 1.0
            y[ix["hd"]] = P.pe0 * .98
        return y
    if tb:
        b["bov"] = lambda t, mg: 1.0 if t < 12 else 0.0
        b["breaks"] = (12.0,)
    if P.kind == "recip":                                                # 無負荷で起動: 吐出側を逃がし、回転が上がってから昇圧
        b["vent"] = _ramp(6.0, 2.0, 3.0, 0.0)
        b["breaks"] = (6.0, 8.0)
    o = simulate(P, 40.0, b, y0)
    R = Rep()
    ta = _first(o["t"], o["w"] > .95)
    if ta is None:
        R.add("ng", "回転の上昇", f"40 秒たっても {o['w'].max() * 100:.0f}% までしか上がりません。起動トルクが足りません", "起動トルクの大きい電動機にするか、負荷を抜いて起動してください")
    else:
        R.add("ok" if ta < 10 else "warn", "回転の上昇", f"{ta:.1f} 秒で定格の 95% に達します（回転部の慣性は {P.J:.2f} kg·m² と推定）", "" if ta < 10 else "電動機の起動時間の許容値をメーカーに確かめてください", round(ta, 1), 10, "s")
    q = o["mc"] > .5 * P.m0
    td = _first(o["t"], q)
    V = sum(v["V"] for v in P.vol[:-1])
    if td is None:
        R.add("ng", "送気の開始", "40 秒以内に吐出圧力が使用側の圧力に達せず、送気できません", "使用側の圧力を下げるか、起動の手順を見直してください")
    else:
        R.add("ok", "送気の開始", f"{td:.1f} 秒で逆止弁が開き、送気が始まります。圧力をためる容積（圧縮機から逆止弁まで）は {V * 1000:.0f} L です", "", round(td, 1), None, "s")
    pk = float((o["tm"] * np.maximum(o["w"], 0) * P.w0).max() / 1000)
    x = float(o["tm"].max() / P.Trated)
    kW = P.op.get("power_rated") or P.V["motor"]["kW"]
    late = o["t"] > ((ta or 0) + 3)
    ov = float(o["P"][late].max() / kW) if late.any() else 0
    R.add("ok" if ov <= 1.0 else "warn", "加速後の電動機の負荷", f"最大で定格出力の {ov * 100:.0f}%（起動中のトルクは最大 {x:.1f} 倍、出力は最大 {pk:.0f} kW）", "" if ov <= 1 else "昇圧をゆるやかにするか、電動機を大きくしてください", round(ov * 100, 0), 100, "%")
    _surge(P, R, o, "放風弁を開けておく時間を延ばすか、放風弁を大きくしてください")
    _common(P, R, o, "")
    return o, R, {}


def t_load(P):
    b = _base(P)
    a = P.A["demand"]
    g1, g2 = _ramp(3, 1, 1, a), _ramp(40, 1, 0, 1 - a)
    if P.kind == "turbo":                                                # 使用側が弁を絞る: 抵抗曲線が立つ
        b["res"] = lambda t: g1(t) + g2(t)
        b["bov"] = _anti(.5)
    else:
        b["demand"] = lambda t: g1(t) + g2(t)
    b["breaks"] = (3, 4, 40, 41)
    o = simulate(P, 80.0, b)
    R = Rep()
    hp = o["p"][:, -2]
    p0 = P.vol[-2]["p"]
    up, dn = float(hp.max() / p0 - 1) * 100, float(hp.min() / p0 - 1) * 100
    s = "ok" if up < 5 and dn > -5 else "warn" if up < 10 and dn > -10 else "ng"
    R.add(s, "吐出圧力の変動", f"使用量が 1 秒で {a * 100:.0f}% に減り、40 秒後に戻ると、吐出圧力は {dn:+.1f}〜{up:+.1f}% 変動します", "" if s == "ok" else "使用側のタンクを大きくするか、容量制御を速くしてください", round(max(up, -dn), 1), 5, "%")
    if P.kind == "turbo":
        fr = float((o["bov"] > .02 * P.m0).mean())
        _surge(P, R, o, f"放風弁を {P.A['t_bov']:g} 秒より速く開くか、サージ防止の制御を早めに働かせてください")
        if fr > .02:
            R.add("warn", "放風弁の作動", f"試験の間の {fr * 100:.0f}% で放風し、その分の動力がむだになります", "吸込調節弁か回転数で流量を絞れるようにしてください")
    T = float(o["T2"].max()) - 273.15
    R.add("ok" if T <= _tlim(P) else "warn" if T < _tlim(P) + 5 else "ng", "吐出温度", f"最高 {T:.1f} ℃（上限 {_tlim(P)} ℃）", "" if T <= _tlim(P) else "容量制御の下限を上げてください", round(T, 1), _tlim(P), "℃")
    _common(P, R, o, "")
    return o, R, {}


def t_slam(P):
    b = _base(P)
    tv = P.A["t_valve"]
    b["valve"] = _ramp(1.0, tv, 1.0, 0.0)
    if P.kind == "turbo":
        b["bov"] = _anti(1.0)
    b["breaks"] = (1.0, 1.0 + tv)
    o = simulate(P, 15.0, b)
    R = Rep()
    i = -2
    lim = (P.vol[i]["p"] - PA) * P.A["trip"] + PA
    tt = _first(o["t"], o["p"][:, i] > lim)
    tp = _first(o["t"], o["p"][:, i] > P.vol[i]["ps"])
    V = sum(v["V"] for v in P.vol[2 * P.n - 2:])
    if tt is not None:
        dt = (tp or 15) - tt
        R.add("ok" if tp is None or dt > 1.0 else "warn", "高圧停止が間に合うか", f"閉め始めから {tt - 1:.2f} 秒で高圧停止の設定 {lim:.3f} MPa に達し、" + (f"その {dt:.2f} 秒後に安全弁の設定に達します" if tp else "安全弁の設定には達しません") + f"（吐出側の容積 {V * 1000:.0f} L）", "" if tp is None or dt > 1.0 else f"停止信号から圧力の上昇が止まるまで 1 秒かかると、安全弁が吹きます。吐出側の容積を今の約 {1 / max(dt, .05):.1f} 倍にするか、高圧停止の設定を下げてください", round(dt, 2), 1.0, "s")
    else:
        R.add("ok", "吐出圧力の上昇", f"最高 {o['p'][:, i].max():.3f} MPa で、高圧停止の設定 {lim:.3f} MPa に達しません", "", round(float(o["p"][:, i].max()), 3), round(lim, 3), "MPa")
    _surge(P, R, o, "")
    if P.kind == "turbo" and R.items[-1]["state"] != "ok":
        need = None
        for x in (1.0, .5, .25, .12):
            if x >= P.A["t_bov"]:
                continue
            Q = P.A["t_bov"]
            P.A["t_bov"] = x
            try:
                z = simulate(P, 6.0, b, n=150)
            finally:
                P.A["t_bov"] = Q
            if z["mg"][z["w"] > .3].min() >= 0:
                need = x
                break
        R.items[-1]["fix"] = (f"放風弁を約 {need:g} 秒以内に全開にできれば、サージを避けられます。" if need else "放風弁を速くするだけでは避けられません。") + "吐出弁を閉める時間を延ばすのも有効です"
    cap = sum(v["Apsv"] for v in P.vol[2 * P.n - 2:-1])                  # 逆止弁の先の安全弁は、固着すると使えないので数えない
    if P.kind != "turbo":
        v = P.vol[-2]
        mx = .8 * cap * ((v["ps"] - PA) * 1.1 + PA) * 1e6 * math.sqrt(P.k / (v["R"] * v["T"])) * (2 / (P.k + 1)) ** ((P.k + 1) / 2 / (P.k - 1))
        R.add("ok" if mx > P.m0 else "ng", "安全弁の吹出し量", f"安全弁は全開で {mx:.3f} kg/s を逃がせます。圧縮機の流量は {P.m0:.3f} kg/s です（のど径を呼び径の 0.6 倍と仮定）", "" if mx > P.m0 else f"安全弁の口径を {math.sqrt(P.m0 / mx):.2f} 倍以上にしてください" if mx else "逆止弁の手前に安全弁を付けてください", round(mx, 3), round(P.m0, 3), "kg/s")
    # 弁を閉めた時の圧力波（Joukowsky）
    q = P.path[-1][0][-1]
    s = next((x for x in P.D if x["leg"] == "吐出" and x["iid"] in q.ids and x["L"] > 0), None)
    if s:
        g = G.props(P.op["gas"], round(P.vol[-1]["T"], 1), round(P.pe0, 4))
        Lp = sum(x.L for x in P.path[-1][0])
        dp = g["rho"] * g["a"] * s["v"] / 1e6 * min(1.0, 2 * Lp / g["a"] / tv)
        R.add("ok" if dp < .05 * P.pe0 else "warn", "弁を閉めた時の圧力波（ガス）", f"{dp * 1000:.2f} kPa（配管 {Lp:.1f} m、往復 {2 * Lp / g['a'] * 1000:.0f} ms、弁が閉まる時間 {tv:g} 秒）", "" if dp < .05 * P.pe0 else "弁を閉める時間を延ばしてください", round(dp * 1000, 2), round(50 * P.pe0, 1), "kPa")
    w = next((x for x in P.D if x["leg"] == "冷却水" and x["L"] > 0), None)
    if w:
        Lw = sum(x["L"] for x in P.D if x["leg"] == "冷却水" and x["stage"] == w["stage"])
        dp = 995 * 1350 * w["v"] / 1e6 * min(1.0, 2 * Lw / 1350 / tv)
        R.add("ok" if dp < .2 else "warn", "弁を閉めた時の圧力波（冷却水）", f"ユニット内の配管 {Lw:.1f} m では {dp * 1000:.1f} kPa です。外部の配管が長いと大きくなり、瞬時に閉めた場合の上限は {995 * 1350 * w['v'] / 1e6:.2f} MPa です", "" if dp < .2 else "弁を閉める時間を延ばしてください", round(dp * 1000, 1), 200, "kPa")
    _common(P, R, o, "")
    return o, R, {}


def t_trip(P):
    b = _base(P)
    b["motor"] = _motor(P, lambda t: t < 1.0)
    if P.kind == "turbo":
        b["bov"] = lambda t, mg: 1.0 if t >= 1.0 else 0.0
    b["breaks"] = (1.0,)
    o = simulate(P, 60.0, b)
    R = Rep()
    ts = _first(o["t"], o["w"] < .02)
    if P.kind == "screw":
        rev = float(o["w"].min())
        n = -rev * P.op["rpm"]
        V = P.vol[0]["V"]
        if n > .02 * P.op["rpm"]:
            t0 = _first(o["t"], o["w"] < 0)
            R.add("ng" if n > .1 * P.op["rpm"] else "warn", "停止後の逆転", f"停止から {t0 - 1:.1f} 秒後に、分離器にたまったガス（{V * 1000:.0f} L、{P.vol[0]['p']:.2f} MPa）が戻り、ロータが最大 {n:.0f} rpm で逆転します", "吸込側に逆止弁を付けるか、停止と同時に分離器の圧力を抜く弁を付けてください。標準の構成にはどちらもありません", round(n, 0), round(.02 * P.op["rpm"]), "rpm")
        else:
            R.add("ok", "停止後の逆転", "逆転しません")
    else:
        R.add("ok" if ts else "warn", "停止までの時間", f"{ts - 1:.1f} 秒で止まります" if ts else f"60 秒後も定格の {o['w'][-1] * 100:.0f}% で回っています", "" if ts else "止まるまで軸受へ給油を続けられるようにしてください", round(ts - 1, 1) if ts else None, None, "s")
    back = float(-min(o["mc"].min(), 0) / P.m0)
    g = float(np.trapezoid(-np.minimum(o["mc"], 0), o["t"]))
    R.add("ok" if back < .3 else "warn", "使用側からの逆流", f"逆止弁が閉まるまでに最大で定格流量の {back * 100:.0f}%、合計 {g * 1000:.0f} g が戻ります", "" if back < .3 else f"逆止弁を {P.A['t_ck']:g} 秒より速く閉まる形式にしてください", round(back * 100, 0), 30, "%")
    _surge(P, R, o, "逆止弁の手前の容積を減らすか、放風弁を停止と同時に速く開いてください。圧縮機の近くへ逆止弁を移すのも有効です")
    _common(P, R, o, "")
    return o, R, {}


def t_water(P):
    b = _base(P)
    a = P.A["water"]
    b["water"] = _ramp(10, 5, 1.0, a)
    b["breaks"] = (10, 15)
    o = simulate(P, 900.0, b)
    R = Rep()
    lim = _tlim(P)
    T = o["T2"].max(1) - 273.15
    t = _first(o["t"], T > lim)
    i = -1
    R.add("ng" if t is not None and t < 120 else "warn" if t is not None else "ok", "吐出温度", f"冷却水が {a * 100:.0f}% に減ると、15 分後に {T[i]:.1f} ℃ になります（上限 {lim} ℃）" + (f"。{t - 10:.0f} 秒後に上限を超えます" if t is not None else ""), "" if t is None else "冷却水の流量低下で警報を出し、温度高で停止するようにしてください。冷却器を大きくするのも有効です", round(float(T[i]), 1), lim, "℃")
    nc = 1 if P.kind == "screw" else len(P.hx)
    for k in range(nc):
        tc = float(o["tcs"][i, k]) - 273.15
        R.add("ok", "冷却器の出口温度" + (f"（{k + 1}段の後）" if nc > 1 else ""), ("給油" if P.kind == "screw" else f"{k + 2} 段の吸込" if k + 1 < P.n else "送出ガスの") + f"温度は {o['tcs'][0, k] - 273.15:.1f} ℃ から {tc:.1f} ℃ に上がります", "", round(tc, 1), None, "℃")
    j = max(int(np.searchsorted(o["t"], 9.5)) - 1, 0)
    dP, dm = o["P"][i] / o["P"][j] - 1, o["mc"][i] / o["mc"][j] - 1
    kW = P.op.get("power_rated") or P.V["motor"]["kW"]
    R.add("ok" if o["P"].max() <= kW else "ng", "流量と軸動力", f"流量 {dm * 100:+.1f}%、軸動力 {dP * 100:+.1f}%（{o['P'][i]:.1f} kW）", "" if o["P"].max() <= kW else "電動機の定格を超えます", round(float(o["P"].max()), 1), kW, "kW")
    for k in range(P.n - 1):
        p, v = o["p"][:, 2 * k], P.vol[2 * k]
        R.add("ok" if p.max() < v["ps"] else "warn", "段間の圧力" + (f"（{k + 1}〜{k + 2} 段）" if P.n > 2 else ""), f"{p[0]:.3f} MPa から {p[i]:.3f} MPa になります", "", round(float(p.max()), 3), round(v["ps"], 3), "MPa")
    if P.kind == "screw":
        R.add("na", "油の劣化と粘度", "温度による粘度の変化と、それによる漏れ・摩擦の変化は含めていません", "温度が上がる時は、油の銘柄の使用温度範囲を確かめてください")
    _added(P, R, o, a)
    _surge(P, R, o, "冷却水を戻すまで、流量を増やすか回転数を下げてください")
    _common(P, R, o, "")
    return o, R, {}


RUN = dict(start=t_start, rated=t_rated, load=t_load, slam=t_slam, trip=t_trip, water=t_water)


def series(P, o, n=360):
    """画面のグラフ用"""
    k = np.unique(np.linspace(0, len(o["t"]) - 1, n).astype(int))
    t = o["t"][k]
    f = lambda a, d=4: [round(float(x), d) for x in np.asarray(a)[k]]
    p = [dict(name=v["name"], y=f(o["p"][:, i])) for i, v in enumerate(P.vol)]
    out = dict(t=f(o["t"], 3), p=p, w=f(o["w"] * P.op["rpm"], 1), P=f(o["P"], 2), T=[dict(name=f"{i + 1}段吐出" if P.n > 1 else "吐出", y=f(o["T2"][:, i] - 273.15, 2)) for i in range(P.n)],
               m=[dict(name="圧縮機" if P.n == 1 else f"{i + 1}段", y=f(o["m"][:, i])) for i in range(P.n)] + [dict(name="送出", y=f(o["mc"]))])
    if P.kind == "turbo":
        out["m"].append(dict(name="放風弁", y=f(o["bov"])))
        out["mg"] = [dict(name=f"{i + 1}段", y=f(np.clip(o["mg"][:, i] * 100, -100, 200), 1)) for i in range(P.n)]
    if o["psv"].max() > 0:
        out["m"].append(dict(name="安全弁", y=f(o["psv"].sum(1))))
    nc = 1 if P.kind == "screw" else len(P.hx)
    out["T"] += [dict(name="給油" if P.kind == "screw" else "冷却器出口" + (f"（{k + 1}段の後）" if nc > 1 else ""), y=f(o["tcs"][:, k] - 273.15, 2)) for k in range(nc)]
    return out


def one(ref, V, op, name, materials=None, assume=None):
    P = Plant(get_unit(ref), V, op, materials, assume)
    return _one(P, name)


def _one(P, name):
    try:
        o, R, err = RUN[name](P)
        r = dict(key=name, name=TESTS[name], items=R.items, series=series(P, o), err=err)
    except (ValueError, ArithmeticError, IndexError) as e:
        r = dict(key=name, name=TESTS[name], items=[dict(state="na", name="判定できません", why=f"計算を最後まで進められませんでした（{e}）", fix="仕様と配置を確かめてください", val=None, lim=None, unit="")], series=None, err={})
    k = [i["state"] for i in r["items"]]
    r["state"] = next(s for s in ("ng", "warn", "na", "ok") if s in k)
    return system.clean(r)


def info(P):
    return system.clean(dict(vol=[dict(name=v["name"], V=v["V"], p=v["p"], psv=len(v["psv"]), set=v["ps"]) for v in P.vol], J=P.J, m0=P.m0, P0=P.r["P"], assume=[dict(key=k, name=TEXT[k][0], unit=TEXT[k][1], val=P.A[k]) for k in ASSUME if k in TEXT and (k != "t_bov" or P.kind == "turbo") and (k not in ("hdr", "t_ctl") or P.kind != "turbo") and (k != "psv1" or P.n > 1)],
                             dp=dict(suc=P.suc.dp, out=sum(s.dp for s in P.path[-1][0]))))
