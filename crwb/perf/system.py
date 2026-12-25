"""ユニット全体の運転点計算・判定。部品寸法と仕様から性能・配管流速・冷却・許容値チェックをまとめる"""
from __future__ import annotations
import math, re
import numpy as np
from . import gas as G, screw, turbo, recip
from ..parts.compressor import stage_dims
from ..standards import PIPE


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        o = o.item()
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def validate(op):
    need = dict(ps=(.001, 50, "吸込圧力"), pd=(.002, 100, "吐出圧力"), ts=(-200, 200, "吸込温度"), rpm=(10, 200000, "回転数"), q_req=(.001, 1e5, "要求風量"))
    for k, (lo, hi, n) in need.items():
        try:
            x = float(op[k])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"{n}を入力してください")
        if not lo <= x <= hi:
            raise ValueError(f"{n}は {lo:g}〜{hi:g} の範囲で入力してください")
    if op["pd"] <= op["ps"]:
        raise ValueError("吐出圧力は吸込圧力より高くしてください")
    if op["gas"] not in G.GASES:
        raise ValueError("ガス種が不明です")


def core(kind, V, op, detail=True):
    if kind == "screw":
        return screw.simulate(V["male"], op, detail)
    if kind == "turbo":
        return turbo.simulate(turbo_stages(V), op)
    return recip.simulate(recip_stages(V), op, detail)


def turbo_stages(V):
    """[(羽根車, 渦室)]。段数は機種による。圧縮機本体が 1 個の部品（comp）の機種は、その寸法と比率から求める"""
    return stage_dims(V["comp"]) if "comp" in V else [(V["imp1"], V["vol1"]), (V["imp2"], V["vol2"])]


def recip_stages(V):
    return stage_dims(V["comp"]) if "comp" in V else [dict(cyl=V["cyl" + i], rod=V["prod" + i], crank=V["crank"], conrod=V["rod" + i]) for i in "12"]


def coolers(V):
    """ガスの冷却器の iid。k 番目は k 段の後に付く（最後の段の後の物は後部冷却器）"""
    return [k for k in ("cooler", "cooler2", "cooler3", "cooler4") if k in V]


def assumed(kind, V):
    """外形の部品から性能を計算する機種で、計算に使った寸法。仮定を含むことを画面と報告書に示す"""
    if "comp" not in V:
        return []
    if kind == "turbo":
        return [{"段": i, "羽根車の外径": a["D2"], "出口幅": a["b2"], "入口シュラウド径": a["D1s"], "入口ハブ径": a["D1h"], "ディフューザ出口径": b["D3"], "渦室出口内径": b["dv"], "回転数の比": a.get("rr", 1.0)} for i, (a, b) in enumerate(turbo_stages(V), 1)]
    return [{"段": i, "シリンダ内径": q["cyl"]["B"], "行程": q["crank"]["S"], "ピストンロッド径": q["rod"]["d"], "連接棒の長さ": q["conrod"]["L"]} for i, q in enumerate(recip_stages(V), 1)]


def cal(r, op):
    """実測値による補正係数（風量・動力）を掛ける"""
    cq, cp = op.get("cal_q", 1.0) or 1.0, op.get("cal_p", 1.0) or 1.0
    if cq != 1 or cp != 1:
        for k in ("q", "m", "q_n", "q_at_pd"):
            if k in r:
                r[k] *= cq
        r["P"] *= cp
        r["torque"] = r["torque"] * cp
        r["sp"] = r["P"] / r["q"]
        r["eta"] = r["eta"] * cq / cp
    return r


def check(name, val, lim, unit, ok, tip="", warn=None):
    s = "ok" if ok else "ng"
    if ok and warn is not None and warn:
        s = "warn"
    return dict(name=name, val=val, lim=lim, unit=unit, state=s, tip=tip)


def run(kind, V, op):
    validate(op)
    r = cal(core(kind, V, op), op)
    q_eff = r.get("q_at_pd", r["q"]) if kind == "turbo" else r["q"]
    a = G.props(op["gas"], op["ts"] + 273.15, op["ps"])
    qr = op["q_req"]
    kW = op.get("power_rated", 0) or V["motor"]["kW"]
    ck = [check("吐出風量(吸込状態)", q_eff, f"≧ {qr:g}", "m³/min", q_eff >= qr, "要求風量に対する余裕。±は製作公差・計算誤差を見込んで 3% 以上を推奨", q_eff < qr * 1.03),
          check("軸動力", r["P"], f"≦ {kW:g}×0.95", "kW", r["P"] <= kW * .95, "電動機定格に対する余裕", r["P"] > kW * .88)]
    if kind == "screw":
        lim = (100, 45) if op.get("oil", True) else (200, 125)
        ck += [check("吐出温度", r["T2"], f"≦ {lim[0]}", "℃", r["T2"] <= lim[0], "油冷は 100℃、無給油は 200℃ を目安にする"), check("歯先周速", r["u"], f"≦ {lim[1]}", "m/s", r["u"] <= lim[1]),
               check("内部圧縮のずれ", abs(r["pi_int"] / op["pd"] - 1) * 100, "≦ 15", "%", abs(r["pi_int"] / op["pd"] - 1) <= .15, f"内部到達圧 {r['pi_int']:.3f} MPa。ずれると過圧縮・不足圧縮の損失が増える"),
               check("体積効率", r["ev"] * 100, "≧ 75", "%", r["ev"] >= .75)]
    elif kind == "turbo":
        ck += [check("サージ余裕", r["surge"] * 100, "≧ 15", "%", r["surge"] >= .15, "運転点からサージ推定点までの流量余裕。推定値のため試運転で確認する", r["surge"] < .2), check("チョーク余裕", r["choke"] * 100, "≧ 3", "%", r["choke"] >= .03),
               check("羽根車周速(最大)", r["u"], "≦ 450", "m/s", r["u"] <= 450, "材料と遠心応力で決まる。応力解析で確認する", r["u"] > 400), check("段吐出温度(最大)", r["T2_max"], "≦ 180", "℃", r["T2_max"] <= 180),
               check("相対マッハ数(最大)", max(s["M1rel"] for s in r["stages"]), "≦ 0.95", "-", max(s["M1rel"] for s in r["stages"]) <= .95),
               check("羽根車内の減速比 W2/W1(最小)", min(s["W2W1"] for s in r["stages"]), "≧ 0.55", "-", min(s["W2W1"] for s in r["stages"]) >= .55, "減速が強すぎると羽根車内の流れがはく離しやすい。後退角を小さくしすぎた時に下がる（目安）", min(s["W2W1"] for s in r["stages"]) < .6)]
    else:
        h2 = op["gas"] in ("Hydrogen", "Helium")
        tl = 135 if h2 else 150
        ck += [check("段吐出温度(最大)", r["T2_max"], f"≦ {tl}", "℃", r["T2_max"] <= tl, "水素リッチガスは 135℃ 以下を推奨する例が多い（API 618 の考え方。適用版で確認）"), check("平均ピストン速度", r["u"], "≦ 4.0", "m/s", r["u"] <= 4.0, "無給油は 3.5 m/s 以下が目安", r["u"] > 3.5),
               check("最大ロッド荷重", r["rod"], f"≦ {op.get('rod_allow', 60):g}", "kN", r["rod"] <= op.get("rod_allow", 60), "ガス荷重＋慣性力の合成"), check("ロッド荷重の反転", min(int(s["reversal"]) for s in r["stages"]), "= 1", "-", all(s["reversal"] for s in r["stages"]), "反転しないとクロスヘッドピンの潤滑が不足する")]
    # 配管・ノズル流速
    vel = []
    m = r["m"]
    cs = coolers(V)
    tag = lambda i: f"（{i}段の後）" if len(cs) > 1 else ""

    def add(nm, dn, p, T, lim):
        od, t, _ = PIPE[int(dn)]
        g = G.props(op["gas"], round(T + 273.15, 1), round(p, 4))
        A = math.pi / 4 * ((od - 2 * t) / 1000) ** 2
        u = m / (g["rho"] * A)
        vel.append(dict(name=nm, dn=int(dn), v=u, lim=lim, state="ok" if u <= lim else "ng", mach=u / g["a"], dp=.02 * 1 / ((od - 2 * t) / 1000) * g["rho"] * u * u / 2 / 1e3))
    if kind == "screw":
        add("吸込", V["casing"]["dns"], op["ps"], op["ts"], 25)
        add("吐出", V["casing"]["dnd"], op["pd"], r["T2"], 25)
        add("分離器出口", V["sep"]["dn2"], op["pd"], r["T2"], 25)
        s = V["sep"]
        g = G.props(op["gas"], round(r["T2"] + 273.15, 1), round(op["pd"], 4))
        vs = m / (g["rho"] * math.pi / 4 * (s["Di"] / 1000) ** 2)
        lim = .107 * math.sqrt(max(870 / g["rho"] - 1, 1))
        ck.append(check("分離器 上昇流速", vs, f"≦ {lim:.2f}", "m/s", vs <= lim, "Souders-Brown 式 K=0.107 m/s による油滴の沈降限界"))
    elif kind == "turbo":
        for i, (s, (_, vo)) in enumerate(zip(r["stages"], turbo_stages(V)), 1):
            add(f"{i}段吐出", vo["dnd"], s["p2"], s["T2"] - 273.15, 40)
            if i <= len(cs):
                add("冷却器入口" + tag(i), V[cs[i - 1]]["dn1"], s["p2"], s["T2"] - 273.15, 40)
    else:
        for i, (s, q) in enumerate(zip(r["stages"], recip_stages(V)), 1):
            lim = 60 if op["gas"] in ("Hydrogen", "Helium") else 30
            add(f"{i}段吸込", q["cyl"]["dns"], s["p1"], op["ts"] if i == 1 else op.get("t_cool", 40), lim)
            add(f"{i}段吐出", q["cyl"]["dnd"], s["p2"], s["T2"], lim)
    # 冷却器
    cl = []
    for i, k in enumerate(cs, 1):
        c = V[k]
        Aht = math.pi * c["do"] / 1000 * c["L"] / 1000 * c["nt"] * c["fin"]
        if kind == "screw":
            Q = r["P"] * .80 if op.get("oil", True) else 0
            dT1, dT2, U = r["T2"] - 42, max(r["T2"] - 20 - 32, 3), 300
        else:
            s = r["stages"][i - 1]
            Ti = s["T2"] - 273.15 if kind == "turbo" else s["T2"]
            tc = op.get("t_cool", 40)
            cp = G.props(op["gas"], 350, round(s["p2"], 3))["cp"]
            Q = m * cp * (Ti - tc) / 1000
            dT1, dT2, U = max(Ti - 42, 5), max(tc - 32, 3), 110 if kind == "turbo" else 260
        lm = (dT1 - dT2) / math.log(dT1 / dT2) if abs(dT1 - dT2) > .1 else dT1
        need = Q * 1000 / (U * max(lm, 1))
        if Q > 0:
            ck.append(check(f"冷却器{tag(i)} 伝熱面積", Aht, f"≧ {need:.1f}", "m²", Aht >= need, f"必要熱量 {Q:.0f} kW、総括伝熱係数の仮定 {U} W/m²K、冷却水 32→42℃", Aht < need * 1.1))
        cl.append(dict(iid=k, stage=i, Q=Q, A=Aht, need=need, U=U, lmtd=lm, water=Q / (4.186 * 10) * 3.6))
    # 換気
    heat = r["P"] * (1 / .955 - 1) + r["P"] * .03
    vent = heat / (1.13 * 1.006 * op.get("dt_room", 7)) * 60
    r.update(checks=ck, velocities=vel, cooler={k: x for k, x in cl[0].items() if k not in ("iid", "stage")}, vent=dict(heat=heat, q=vent, dt=op.get("dt_room", 7)), q_req=qr, margin=q_eff / qr - 1, kind=kind, rho1=a["rho"])
    if len(cl) > 1:
        r["coolers"] = cl
    if "comp" in V:
        r["assumed"] = assumed(kind, V)
    return clean(r)


def sweep(kind, V, op):
    """性能線図: 横軸 風量、縦軸 圧力・動力"""
    validate(op)
    if kind == "turbo":
        return clean(dict(type="turbo", lines=turbo.map_(turbo_stages(V), op, op["rpm"])))
    out = []
    for f in (.5, .75, 1.0, 1.1):
        pts = []
        for x in np.linspace(.45, 1.35, 7):
            pd = max(op["ps"] * 1.3, op["ps"] + (op["pd"] - op["ps"]) * x)
            try:
                r = cal(core(kind, V, {**op, "pd": pd, "rpm": op["rpm"] * f}, False), op)
            except Exception:
                continue
            pts.append(dict(q=r["q"], pd=pd, P=r["P"], eta=r["eta"], T2=r["T2"]))
        out.append(dict(speed=f, pts=pts))
    return clean(dict(type=kind, lines=out))


def loads_for(kind, r, op, iid):
    """応力解析へ渡す運転条件"""
    d = dict(ps=op["ps"], pd=op["pd"], rpm=op["rpm"], power=r["P"], torque=r["torque"])
    if iid[0] == "x" and iid[1:].isdigit():                              # 利用者が追加した部品の番号は、段の番号ではない
        return d
    st = r.get("stages") or []
    k = int(iid[-1]) if iid[-1:].isdigit() else 0
    if kind == "turbo" and 1 <= k <= len(st):
        d["pd"] = st[k - 1]["p2"]
        d["ps"] = op["ps"] if k == 1 else st[k - 2]["p2"]
    if kind == "recip":
        d["rod_load"] = r["rod"]
        if 1 <= k <= len(st):
            s = st[k - 1]
            d.update(ps=s["p1"], pd=s["p2"], rod_load=max(abs(s["rod_max"]), abs(s["rod_min"])))
    if kind != "screw" and re.fullmatch(r"cooler[2-4]?", iid) and max(k, 1) <= len(st):
        d["pd"] = st[max(k, 1) - 1]["p2"]
    return d
