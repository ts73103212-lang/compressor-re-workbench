"""配置の判定。つながり・干渉・すきま・配管の応力・ノズル荷重・振動・脈動・圧力損失・支持・重心・保守空間を調べ、
項目ごとに 問題なし(ok)・注意(warn)・問題あり(ng)・判定できない(na) を返す。目安の値は簡易計算の合否線で、規格の適用を証明するものではない"""
from __future__ import annotations
import math
import numpy as np
from scipy.spatial import cKDTree
from ..core import REGISTRY
from ..parts.unit import base_top, get_unit, world
from ..perf import gas as G, hxrate, system
from ..standards import PIPE
from . import acoustic, flow, mech, network, state, weight
from .route import INNER, SOFT, fault, lines_of
from .shape import cloud, inertia, seg_points, to_world, upkeep

ADDED = ("hvessel", "utube", "pfhx", "boxmotor", "oilpump", "igturbo", "ohturbo", "vrecip")              # 追加で置ける大きな機器
SHAFT = ("motor", "boxmotor", "gearbox", "coupling", "igturbo", "ohturbo", "vrecip", "oilpump", "screw_casing", "crankcase")   # 軸でつなぐ機器どうしは、近くて当たり前
GROUPS = ("つながり", "干渉・すきま", "保守空間", "支持", "応力", "ノズル荷重", "振動", "脈動", "圧力損失", "重心・架台")
SPAN = {15: 2.1, 20: 2.1, 25: 2.1, 32: 2.5, 40: 2.7, 50: 3.0, 65: 3.4, 80: 3.7, 90: 4.0, 100: 4.3, 125: 4.8, 150: 5.2, 200: 5.8, 250: 6.7, 300: 7.0, 350: 7.6, 400: 8.2}    # 水平管の支持間隔の目安 m（水入り・一般値）
SAG = 3.0                                                                # 自重たわみの目安 mm
RANK = {"ok": 0, "na": 1, "warn": 2, "ng": 3}


def _r(x, n=1):
    return None if x is None else round(float(x), n)


class Book:
    def __init__(s, names):
        s.items, s.names = [], names

    def add(s, group, st, name, why, iid=None, val=None, lim=None, unit="", fix="", pos=None, act=None, also=()):
        s.items.append(dict(id=len(s.items), group=group, state=st, name=name, why=why, iid=iid, val=val, lim=lim, unit=unit, fix=fix, pos=None if pos is None else [round(float(x), 1) for x in pos], act=act, also=list(also)))


# ---- 支持を付けられる場所 ----
class Props:
    """追加サポートの候補。水平部で、真下の床・架台まで物が無い所"""

    def __init__(s, U, V, pl):
        f, _ = U._fit(V, U._base(V))
        ty = {q[0]: q[1] for q in U.parts}
        s.path = {i: [np.array(p, float) for p in P] for i, P in f.path.items() if ty.get(i) in ("line", "pipe")}
        s.dn = {i: int(V[i]["dn"]) for i in s.path}
        q = [to_world(pl[i], cloud(t, V[i])) for i, t, *_ in U.parts if t not in INNER and t not in ("base", "gasket", "boltset", "studs", "bundle", "cable", "tubing", "line", "pipe", "gauge", "thermo")]
        s.tree = cKDTree(np.vstack(q)) if q else None
        s.lt = {i: cKDTree(seg_points(P)[0]) for i, P in s.path.items()}
        b = V["base"]
        s.L, s.W, s.zt = b["L"], b["W"], base_top(b)

    def spots(s, i):
        """[(0〜1 の位置, 点)]"""
        P, dn, out = s.path[i], s.dn[i], []
        ln = [float(np.linalg.norm(b - a)) for a, b in zip(P, P[1:])]
        t0, tot = 0.0, sum(ln)
        r = PIPE[dn][0] / 2
        for a, b, l in zip(P, P[1:], ln):
            e = 1.5 * dn + 60
            if abs(b[2] - a[2]) < 1 and l > 2 * e + 20:
                for x in np.linspace(e, l - e, max(2, int((l - 2 * e) / 120) + 1)):
                    c = a + (b - a) * x / l
                    z = s.zt if abs(c[0]) <= s.L / 2 and abs(c[1]) <= s.W / 2 else 0.0
                    if not 60 <= c[2] - z <= 4000:
                        continue
                    if abs(max(abs(c[0]) - s.L / 2, abs(c[1]) - s.W / 2)) < 90:
                        continue                                          # 座板が架台の縁に掛かる
                    col = np.array([(c[0], c[1], q) for q in np.arange(z + 20, c[2] - r - 10, 40)] or [(c[0], c[1], z + 20)])
                    w = max(60, min(110, dn * .7))
                    if s.tree is not None and s.tree.query(col)[0].min() < w:
                        continue
                    if any(j != i and t.query(col)[0].min() < w + PIPE[s.dn[j]][0] / 2 for j, t in s.lt.items()):
                        continue
                    out.append(((t0 + x) / tot, c))
            t0 += l
        return out

    def near(s, i, pos, far=None):
        c = s.spots(i) if i in s.path else []
        if far is not None:
            c = [q for q in c if np.linalg.norm(q[1] - pos) <= far]
        return min(c, key=lambda q: np.linalg.norm(q[1] - pos), default=None)

    def advise(s, ids, pos, far=None):
        """系統 ids の配管のうち、pos に最も近い支持の候補 → (説明, 操作)"""
        c = [(i, q) for i in ids if i in s.path for q in [s.near(i, np.asarray(pos, float), far)] if q]
        if not c:
            return None
        i, (t, p) = min(c, key=lambda q: np.linalg.norm(q[1][1] - pos))
        return i, round(float(t), 3), p


def excite(kind, V, op):
    """加振源の周波数 [(名称, Hz)]"""
    n = op["rpm"] / 60
    if kind == "screw":
        return [("回転数", n), ("回転数の 2 倍", 2 * n)], [("歯のかみ合い", n * V["male"]["z1"]), ("歯のかみ合いの 2 倍", 2 * n * V["male"]["z1"])]
    if kind == "turbo":
        im = [a for a, _ in system.turbo_stages(V)]
        return [("電動機の回転数", 49.5), ("圧縮機の回転数", n), *(("3・4段の軸の回転数", n * r) for r in sorted({a.get("rr", 1.0) for a in im} - {1.0}))], [("翼の通過", n * im[0]["Z"])]
    return [("回転数", n), ("回転数の 2 倍", 2 * n)], [("吐出の脈動（回転数の 2 倍）", 2 * n)]


# ---- 判定の本体 ----
def evaluate(ref, V, op, materials=None, ref0=None, V0=None, clash="exact", prog=lambda f, s: None, cond=None):
    """配置を判定する。cond: 保温・内容物などの条件（weight.COND）。clash: exact=重なりを正確に、fast=概算、False=調べない。ref0, V0: 比べる元の配置（変わった部品を知るため）。戻り: dict(items, count, parts, perf, ...)"""
    materials = materials or {}
    U = get_unit(ref)
    kind = U.spec["kind"]
    pl = U.place(V)
    nm = {q[0]: q[2] for q in U.parts}
    ty = {q[0]: q[1] for q in U.parts}
    B = Book(nm)
    prog(.05, "配管のつながりを調べています")
    net = network.build(U, V, pl, materials)
    r0 = system.run(kind, V, op)
    st = state.assign(net, kind, op, r0, V)
    changed = _changed(U, V, pl, ref0, V0)
    P = Props(U, V, pl)
    _links(B, U, V, net, st)
    _nocalc(B, net, st, V, op, materials)
    prog(.15, "配管の応力と固有振動数を計算しています")
    M = mech.analyze(U, V, pl, net, st, materials, cond=cond)
    _mech(B, M, P, kind, V, op, net)
    _span(B, U, V, pl, net, P, st)
    _rest(B, M, weight.cond(cond))
    prog(.4, "脈動と圧力損失を計算しています")
    puls = _pulse(B, net, V, st, op, kind, r0)
    perf = _loss(B, net, V, st, op, kind, r0)
    prog(.5, "すきまと保守空間を調べています")
    _gap(B, U, V, pl, changed, clash, ref, prog, None if ref0 is None else (get_unit(ref0).place(V0), V0))
    _keep(B, U, V, pl)
    cg = _cog(B, U, V, pl, materials, changed, net, st, op["gas"], weight.cond(cond))
    n = {s: sum(q["state"] == s for q in B.items) for s in ("ok", "warn", "ng", "na")}
    tint = {}
    for q in B.items:
        for i in [q["iid"], *q["also"]]:
            if i and RANK[q["state"]] > RANK.get(tint.get(i), 0) and q["state"] != "na":
                tint[i] = q["state"]
    shape = [dict(iid=i, **s) for m in M if m.get("ok") for i, s in m["shape"].items()]
    return system.clean(dict(items=B.items, count=n, tint=tint, perf=perf, pulse=puls, cog=cg, shape=shape, cond=weight.cond(cond), changed=sorted(changed), groups=GROUPS, length=pipe_length(net, V)))


def pipe_length(net, V):
    return sum(acoustic.run_length(t, V[i]) for i, t in net.types.items() if t in ("line", "pipe"))


def _changed(U, V, pl, ref0, V0):
    """元の配置から、位置か寸法が変わった部品（新しく増えた部品を含む）"""
    if ref0 is None:
        return set()
    p0 = get_unit(ref0).place(V0)
    out = set()
    for i, *_ in U.parts:
        if i not in p0 or V[i] != V0.get(i) or not all(np.allclose(a, b, atol=.05) for a, b in zip(pl[i], p0[i])):
            out.add(i)
    return out


def _links(B, U, V, net, st):
    for f in net.faults:
        if "to" in f:
            w = f"「{f['to_name']}」の口と、軸方向に {f['gap']:.1f} mm、横に {f['off']:.1f} mm、傾き {f['ang']:.1f}° ずれています" + (f"。呼び径も {f['dn']}A と {f['dn2']}A で違います" if f["dn"] != f["dn2"] else "")
            x = f["move"]
            B.add("つながり", "ng", f"{f['name']} の口が外れています", w, f["iid"], _r(math.hypot(f["gap"], f["off"])), network.TOL_P, "mm", f"X {x[0]:+.1f}、Y {x[1]:+.1f}、Z {x[2]:+.1f} mm 動かすとつながります。配管を引き直しても直せます", f["pos"], also=[f["to"]])
        else:
            B.add("つながり", "warn" if f["extra"] else "ng", f"{f['name']} の口に相手がありません", f"口 {f['port']}（{f['dn']}A）の周り {network.NEAR:.0f} mm に、つながる相手の口がありません", f["iid"], fix="配管をつなぐか、閉止フランジを付けてください", pos=f["pos"])
    bad = []
    try:
        for i, (P, dn, e, d) in lines_of(U, V).items():
            w = fault(P, dn, e, d)
            if w:
                bad.append(i)
                B.add("つながり", "ng", f"{B.names[i]} の経路が成り立ちません", w, i, fix="配管の引き直しを実行してください", pos=P[0])
    except (KeyError, ValueError):
        pass
    if not net.faults and not bad:
        k = sum(1 for n in net.nodes.values() if n.mate) // 2
        B.add("つながり", "ok", "配管の口", f"{k} か所の継手がすべて合っています（面のずれ {network.TOL_P:g} mm、傾き {network.TOL_A:g}° 以内）。外部との取合いは {len(net.opens)} か所です")
    cold = [i for i, b in net.bodies.items() if state.of_body(st, net, i) is None and b.role not in ("inst", "motor")]
    if cold:
        B.add("つながり", "na", "圧縮機とつながっていない部品", f"{'、'.join(B.names[i] for i in cold[:6])}{' など' if len(cold) > 6 else ''}。圧力と温度が決まらないため、常温・大気圧として計算しました", cold[0], also=cold[1:], fix="圧縮機までつながる経路にしてください")


def _nocalc(B, net, st, V, op, materials):
    """追加した機器の強度（公式）と熱交換器の能力。計算しない物は「判定できない」と出す"""
    from ..fem import formula
    for i, b in net.bodies.items():
        c = REGISTRY[net.types[i]]
        if c.nocalc:
            B.add("応力", "na", f"{B.names[i]} の強度（対象外）" if c.type != "utube" else f"{B.names[i]} の強度（計算していない項目）", c.nocalc, i, fix="製造者の資料か、専用の計算で確かめてください")
        s = state.of_body(st, net, i)
        if c.type in ("hvessel", "utube") and s:
            F = formula.check(c.type, V[i], dict(op, pd=s.p), materials.get(i) or c.material)
            bad = [q for q in F if q["state"] != "ok"]
            w = bad or [max((q for q in F if q["lim"] > 0), key=lambda q: q["val"] / q["lim"])]
            B.add("応力", "ng" if any(q["state"] == "ng" for q in F) else "warn" if bad else "ok", f"{B.names[i]} の強度（公式）", f"必要板厚とサドルの局部応力など {len(F)} 項目を、{s.p:.2f} MPa で確かめました。" + ("見直しが要る項目: " if bad else "最も余裕の小さい項目: ") + "、".join(f"{q['name']} {q['val']:.1f}（基準 {q['lim']:.1f}）{q['unit']}" for q in w), i, fix="「強度」の画面で項目ごとの値と式を確かめ、板厚か支持を見直してください" if bad else "")
        h = st.hx.get(i)
        if isinstance(h, dict):
            a = hxrate.advice(h)
            B.add("圧力損失", "warn" if a else "ok", f"{B.names[i]} の冷却能力", hxrate.text(h) + "".join(f"。{x}" for x in h["note"]) + "。性能計算の温度には反映しません", i, _r(h["T2"]), h["target"] if "target" in h else None, "℃", a)
        elif b.role == "cooler" and i not in state.MAIN and (h or (i, "S1") in st):
            B.add("圧力損失", "na", f"{B.names[i]} の冷却能力と水側の圧力損失", f"能力を計算できません（{h or 'ガスが流れていません'}）。ガスの出口温度は運転条件の「冷却後温度」、油は 20 ℃ 下がると仮定し、冷却水量は 0 として扱っています。性能計算と模擬運転の温度には反映されません", i, fix="条件を直すか、熱交換器の伝熱計算で、出口温度と水量を確かめてください")


def _sup(P, ids, pos, far=None):
    a = P.advise(ids, pos, far)
    if not a:
        return "近くに支持を立てられる場所がありません。配管の経路を変えて、下が空いた水平部を作ってください", None
    i, t, c = a
    return f"X {c[0]:.0f}、Y {c[1]:.0f} の位置（色を付けた点の近く）に支持を追加してください", dict(sp=[i, t], pos=[round(float(x), 1) for x in c])


def _mech(B, M, P, kind, V, op, net):
    low, _ = excite(kind, V, op)
    n = op["rpm"] / 60
    good = dict(s=0, n=0, f=0)
    for m in M:
        if not m["lines"] and not m["ok"]:
            continue                                                     # 配管を含まない小さな組（安全弁など）
        i0 = m["lines"][0] if m["lines"] else m["ids"][0]
        if not m["ok"]:
            B.add("応力", "na", f"{m['name']}", m["why"], i0, fix="機器の口まで配管をつないでください", also=m["ids"])
            continue
        # 応力
        bad = False
        for i, q in m["stress"].items():
            for k, lim, r, nm, pos in (("hoop", q["S"], q["r_h"], "内圧による応力", None), ("sl", q["S"], q["r_sl"], "自重と内圧による応力", q.get("psl")), ("se", q["sa"], q["r_se"], "熱膨張による応力の範囲", q.get("pse"))):
                if r <= .8:
                    continue
                bad = True
                if k == "sl":
                    fx, act = _sup(P, m["lines"], pos)
                elif k == "se":
                    fx, act = f"配管のたわみやすさを今の約 {r:.1f} 倍にする必要があります。曲がりを増やして遠回りさせるか、伸縮管を入れてください", None
                else:
                    fx, act = "肉厚の厚い管にしてください", None
                B.add("応力", "ng" if r > 1 else "warn", f"{B.names[i]}: {nm}", f"{q[k]:.0f} MPa で、許容値 {lim:.0f} MPa の {r * 100:.0f}% です", i, _r(q[k]), _r(lim), "MPa", fx, pos, act)
        if not bad and m["stress"]:
            w = max(m["stress"].values(), key=lambda q: max(q["r_sl"], q["r_se"], q["r_h"]))
            B.add("応力", "ok", m["name"], f"最大で許容値の {max(w['r_sl'], w['r_se'], w['r_h']) * 100:.0f}%（{B.names[w['iid']]}）", w["iid"], _r(max(w["r_sl"], w["r_se"], w["r_h"]) * 100, 0), 100, "%")
        # ノズル荷重
        for q in m["nozzle"]:
            if REGISTRY[net.types[q["iid"]]].nozzle_na:
                B.add("ノズル荷重", "na", f"{q['name']}（口 {q['port']}、{q['dn']}A）", f"力 {q['F']:.0f} N、モーメント {q['M']:.0f} N·m が掛かります。{REGISTRY[net.types[q['iid']]].nozzle_na}", q["iid"], _r(q["val"]), None, "", "荷重の値を製造者に示して、許容できるか確かめてください", q["pos"])
                continue
            r = q["val"] / q["lim"]
            comp = q["role"] == "compressor"
            s = "ok" if r <= .8 else "warn" if r <= 1 or not comp else "ng"
            t = q["val"] - q["dead"]
            if r <= .8:
                fx, act = "", None
            elif q["dead"] > .6 * q["val"]:
                fx, act = _sup(P, m["lines"], q["pos"])
                fx = "配管の重さを受けています。" + fx
            else:
                fx, act = f"熱膨張で押されています（機器の口は動かないとした、大きめの見積りです）。配管のたわみやすさを今の約 {r:.1f} 倍以上にするか、伸縮管を入れるか、機器を離して曲がりを増やしてください", None
            B.add("ノズル荷重", s, f"{q['name']}（口 {q['port']}、{q['dn']}A）", f"力 {q['F']:.0f} N、モーメント {q['M']:.0f} N·m。組合せ F＋1.09M = {q['val']:.0f} は目安 {q['lim']:.0f} の {r * 100:.0f}%（熱による分 {max(t, 0) / max(q['val'], 1) * 100:.0f}%）" + ("" if comp else "。圧縮機以外の口なので、許容値はメーカーに確認してください" if r > .8 else ""), q["iid"], _r(q["val"], 0), _r(q["lim"], 0), "N", fx, q["pos"], act)
        # 固有振動数
        if m["modes"] and m["lines"]:                                    # 配管を含まない組は剛体どうしなので、固有振動数に意味がない
            f1 = m["modes"][0]
            hit = [(k, x, e, h) for k, x in enumerate(m["modes"][:3]) for e, h in low if abs(x["f"] / h - 1) < .2]
            lowr = kind == "recip" and f1["f"] < 2.4 * n
            free = [q for q in net.opens if q[0] in m["ids"]]
            note = "。外部の配管につながる側は、支えの無い端として計算しています" if free else ""
            if hit or lowr:
                k, x, e, h = hit[0] if hit else (0, f1, "", 0)
                x = f1 if lowr else x
                need = 2.4 * n if lowr else h * 1.2
                fx, act = _sup(P, m["lines"], x["pos"])
                why = f"固有振動数 {x['f']:.1f} Hz" + (f" は、往復圧縮機で推奨される回転数の 2.4 倍（{2.4 * n:.1f} Hz）より低い値です" if lowr else f" が {e}（{h:.1f} Hz）の ±20% に入り、共振するおそれがあります") + note
                B.add("振動", "ng" if lowr or abs(x["f"] / h - 1) < .1 and e == "回転数" else "warn", m["name"], why, x["iid"] or i0, _r(x["f"]), _r(need), "Hz", f"固有振動数を {need:.1f} Hz 以上にする必要があります（剛性で約 {(need / x['f']) ** 2:.1f} 倍）。" + fx, x["pos"], act, also=[i for i in m["lines"] if i != x["iid"]])
            if not hit and not lowr:
                B.add("振動", "ok", m["name"], f"最低の固有振動数 {f1['f']:.1f} Hz。" + "、".join(f"{e} {h:.1f} Hz" for e, h in low) + " から 20% 以上離れています", f1["iid"] or i0, _r(f1["f"]), None, "Hz", pos=f1["pos"])
        for q in m["thrust"]:
            B.add("ノズル荷重", "warn", f"{B.names[q['iid']]} の圧力による推力", f"内圧で {q['F'] / 1000:.1f} kN の押し広げる力が出ます。ノズル荷重にはこの力を含めています", q["iid"], _r(q["F"], 0), None, "N", "控えボルト付きの形式にするか、両側に固定点を設けてください。ばね定数は概算なので、メーカーの値で確かめてください")
    B.add("ノズル荷重", "na", "圧力容器・熱交換器の胴の局部応力", "ノズル付け根の局部応力は、板厚と補強板の形で決まるため、この計算では求めません", fix="荷重の値をもとに、応力解析か WRC 537 の計算で確かめてください")


def _span(B, U, V, pl, net, P, st):
    """支持から支持までの長さ"""
    sup = [np.array(pl[i][0], float) for i, t, *_ in U.parts if t == "support"]
    n = 0
    for i, Q in P.path.items():
        q, S = seg_points(Q, 20)
        mk = [0.0, S[-1]]
        for p in sup:
            d = np.linalg.norm(q - p, axis=1)
            if d.min() < PIPE[P.dn[i]][0] * .6 + 10:
                mk.append(float(S[d.argmin()]))
        mk.sort()
        k = int(np.argmax(np.diff(mk)))
        L, lim = (mk[k + 1] - mk[k]) / 1000, SPAN.get(P.dn[i], 7.0)
        mid = q[int(np.argmin(abs(S - (mk[k] + mk[k + 1]) / 2)))]
        if L > lim:
            fx, act = _sup(P, [i], mid)
            B.add("支持", "ng" if L > 1.5 * lim else "warn", f"{B.names[i]} の支持間隔", f"支持の無い長さが {L:.1f} m で、{P.dn[i]}A の目安 {lim:.1f} m を超えています", i, _r(L, 2), lim, "m", fx, mid, act)
        else:
            n += 1
    if n:
        B.add("支持", "ok", "支持間隔", f"{n} 本の配管は、支持の無い長さが呼び径ごとの目安以内です")


def _rest(B, M, cd):
    """載せるだけの支持: 運転中に浮く・滑る所（U ボルトで止める時は調べない）"""
    if not cd["sup"]:
        return
    for m in M:
        for q in m.get("support") or [] if m.get("ok") else []:
            nm = B.names[q["iid"]]
            if q["F"] <= 0:
                B.add("支持", "warn", f"{nm} の浮き上がり", f"運転中に管が {q['gap']:.1f} mm 浮き、重さを受けません" + ("（止まっている時は受けています）" if q["cold"] else "（止まっている時も浮いています）") + "。応力・ノズル荷重・固有振動数は、この支持が効かないとして計算しています", q["iid"], _r(q["gap"], 2), 0, "mm", "支持の位置を変えるか、ばね支持にしてください。上から押さえる時は、熱膨張を止めた分の力がノズルに掛かります", q["pos"])
            else:
                B.add("支持", "ok", f"{nm} の荷重", f"運転中 {q['F']:.0f} N を受け、横に {q['move']:.1f} mm " + ("滑ります" if q["slip"] else "動きます（滑りません）") + f"。摩擦の力は {q['T']:.0f} N（摩擦係数 {cd['mu']:g}）です", q["iid"], _r(q["F"]), None, "N", pos=q["pos"])


def _pulse(B, net, V, st, op, kind, r):
    """音響の固有振動数と脈動"""
    low, ex = excite(kind, V, op)
    A = acoustic.build(net, V, st, op)
    out = []
    n = op["rpm"] / 60
    if kind == "turbo":
        B.add("脈動", "na", "翼の通過による圧力変動", f"{ex[0][1]:.0f} Hz と高く、配管の長さに沿った 1 次元の計算では求められません", fix="騒音が問題になる場合は、メーカーの計算か実測で確かめてください")
    for n0, a in A.items():
        D = a["duct"]
        stg, side = state.stage_of(n0)
        nm = f"{B.names[n0[0]]} の{f'{stg}段 ' if n0[1] != side else ''}{'吸込' if side == 'suc' else '吐出'}側"
        f, _ = D.modes(12)
        rec = dict(iid=n0[0], port=n0[1], name=nm, modes=[round(float(x), 1) for x in f], ids=a["ids"])
        if kind == "recip":
            src = {}
            for e, k in a["src"].items():
                src[k] = acoustic.recip_flow(V, op, r, *state.stage_of(e))[2]
            s = st[n0]
            c = G.props(op["gas"], round(s.T + 273.15, 1), round(s.p, 4))["a"]
            dn = net.nodes[n0].port.dn
            pk, cyl = [], []
            for h in range(1, 13):
                p = np.abs(D.respond(h * n, {k: q[h] * (1 if e[1][:3] == "dis" else -1) for (e, k), q in zip(a["src"].items(), src.values())}))
                ln = sorted({k for q in D.E if net.types.get(q[6]) in ("line", "pipe") for k in q[:2]}) or range(D.n)
                x = 2 * float(p[ln].max()) / (s.p * 1e6) * 100
                pk.append(dict(h=h, f=h * n, pp=x, lim=acoustic.api618_limit(s.p, dn, h * n, c)))
                cyl.append(2 * float(p[a["src"][n0]]) / (s.p * 1e6) * 100)
            w = max(pk, key=lambda q: q["pp"] / q["lim"])
            q = w["pp"] / w["lim"]
            rec.update(pk=pk, stage=stg, cyl=cyl)
            near = min(f, key=lambda x: abs(x / w["f"] - 1), default=None)
            B.add("脈動", "ok" if q <= .8 else "warn" if q <= 1.3 else "ng", f"{nm}の脈動", f"{w['f']:.1f} Hz（回転数の {w['h']} 倍）で、配管の圧力が平均の {w['pp']:.1f}% 変動します。許容の目安は {w['lim']:.1f}% です" + (f"。ガスの固有振動数 {near:.1f} Hz に近く、共鳴しています" if near and abs(near / w["f"] - 1) < .1 and q > .8 else ""), n0[0], _r(w["pp"], 2), _r(w["lim"], 2), "%", "" if q <= .8 else f"目安の内側ですが、余裕が 2 割より小さい値です。余裕を取るには、脈動ボトルの容積を約 {q / .8:.1f} 倍にするか、配管の長さを変えて共鳴を外すか、オリフィスを入れてください" if q <= 1 else f"脈動を今の約 {1 / q:.2f} 倍に下げる必要があります。脈動ボトルの容積を約 {q:.1f} 倍にするか、配管の長さを変えて共鳴を外すか、オリフィスを入れてください", net.nodes[n0].p, also=[i for i in a["ids"] if net.types[i] in ("line", "pipe", "bottle")] if q > .8 else ())
        elif kind == "screw" and n0[1] == "dis":
            h = [(x, e, y) for x in f for e, y in ex if abs(x / y - 1) < .1]
            B.add("脈動", "warn" if h else "ok", f"{nm}の共鳴", (f"ガスの固有振動数 {h[0][0]:.1f} Hz が、{h[0][1]}（{h[0][2]:.1f} Hz）の ±10% に入っています" if h else f"ガスの固有振動数（{'、'.join(f'{x:.0f}' for x in f[:5])} Hz）は、" + "、".join(f"{e} {y:.0f} Hz" for e, y in ex) + " から 10% 以上離れています"), "p_dis" if "p_dis" in net.types else n0[0], _r(h[0][0]) if h else None, None, "Hz", f"吐出配管の長さを約 {abs(1 - h[0][0] / h[0][2] / .88) * 100:.0f}% 以上変えて、固有振動数をずらしてください" if h else "", net.nodes[n0].p)
        out.append(rec)
    return out


def _loss(B, net, V, st, op, kind, r0):
    """圧力損失と、風量・動力への影響"""
    D = flow.drop(net, V, st, op["gas"])
    g = flow.legs(D)
    q, dpi = flow.corrected(kind, op, D)
    if dpi and kind != "screw":                                          # 段間: 冷却器の損失に配管の分を足す
        q["dp_cool"] = flow.gaps(op, D, r0["stages"])
    try:
        r = system.run(kind, V, q)
        dm, dP = r["m"] / r0["m"] - 1, r["P"] / r0["P"] - 1
        if kind == "turbo" and "交点" not in r.get("state", "交点"):
            raise ValueError(r["state"])
    except ValueError as e:
        r = None
        B.add("圧力損失", "ng", "圧力損失を含めた運転点", f"配管の圧力損失を含めると運転点が決まりません（{e}）", fix="配管を短くするか、太くしてください")
    tot = 0.0
    for (leg, k), o in sorted(g.items()):
        if o["dp"] < 1e-3:
            continue
        base = {"吸込": op["ps"] * 1000, "吐出": op["pd"] * 1000, "段間": (r0["stages"][min(k, max(len(r0["stages"]) - 1, 1)) - 1]["p2"] if r0.get("stages") else 1) * 1000, "油": (op["pd"] - op["ps"]) * 1000, "冷却水": state.WATER_P * 1000 - 101.3}[leg]
        x = o["dp"] / base * 100
        lim = {"吸込": 1.5, "吐出": 2.0, "段間": 2.0, "油": 25.0, "冷却水": 15.0}[leg]
        w = max((d for d in D if (d["leg"], d["stage"]) == (leg, k)), key=lambda d: d["dp"])
        s = "ok" if x <= lim else "warn" if x <= 2 * lim else "ng"
        nm = {"油": "油の循環に使える差圧", "冷却水": "冷却水の圧力（ゲージ）"}.get(leg, f"{leg}圧力")
        B.add("圧力損失", s, f"{leg}系統" + (f"（{k} 段）" if kind != "screw" and leg in ("段間", "吐出") else "") + ("（追加した冷却器）" if leg == "冷却水" and k >= 10 else ""), f"配管 {o['L']:.1f} m で {o['dp']:.2f} kPa 下がります。{nm}の {x:.2f}% です。最も大きいのは「{B.names[w['iid']]}」の {w['dp']:.2f} kPa です", w["iid"], _r(o["dp"], 2), _r(lim * base / 100, 2), "kPa", "" if s == "ok" else f"「{B.names[w['iid']]}」を大きくしてください" if w["part"] == "core" else f"「{B.names[w['iid']]}」を 1 つ太い管にするか、曲がりを減らしてください", None)
        if leg in ("吸込", "吐出", "段間"):
            tot += o["dp"]
    if r:
        s = "ok" if dm > -.03 and dP < .03 else "warn" if dm > -.06 and dP < .06 else "ng"
        q_ok = r["m"] / r0["m"] * r0["q"] >= op["q_req"]
        s = "ng" if not q_ok and r0["q"] >= op["q_req"] else s
        B.add("圧力損失", s, "風量と動力への影響", f"ガス系統の圧力損失 合計 {tot:.1f} kPa を含めると、風量は {dm * 100:+.2f}%、軸動力は {dP * 100:+.2f}% 変わります（{r['P']:.1f} kW）", None, _r(dm * 100, 2), -3.0, "%", "" if s == "ok" else "ガス系統の配管を短くするか、太くしてください")
        return dict(m0=r0["m"], m=r["m"], P0=r0["P"], P=r["P"], dm=dm, dP=dP, legs=[dict(leg=a, stage=b, **o) for (a, b), o in g.items()], drops=[d for d in D if d["dp"] > .005])
    return dict(m0=r0["m"], P0=r0["P"], m=None, P=None, dm=None, dP=None, legs=[dict(leg=a, stage=b, **o) for (a, b), o in g.items()], drops=[])


def _able(U):
    """位置を変えられる機器。標準の機種の可動機器と、追加した機器"""
    from .added import movable
    return [*U.base.movable, *(q[0] for q in movable(U.extra.values()) if q[3])]


SMALL = {"cable", "tubing", "gauge", "thermo"}


def _within(P, v, t):
    """点 P のうち、閉じたメッシュの内側にある物（+X 方向の交差回数）"""
    q = v[t]
    k = (q[:, :, 0].max(1) > P[:, 0].min()) & np.all(q[:, :, 1:].min(1) <= P[:, 1:].max(0), axis=1) & np.all(q[:, :, 1:].max(1) >= P[:, 1:].min(0), axis=1)
    q = q[k]
    if not len(q):
        return np.zeros(len(P), bool)
    a, b, c = q[:, 0], q[:, 1], q[:, 2]
    n = np.zeros(len(P), int)
    for i in range(0, len(P), 128):
        y, z = P[i:i + 128, 1][:, None], P[i:i + 128, 2][:, None]
        f = lambda u, w: (u[:, 1] - y) * (w[:, 2] - z) - (u[:, 2] - z) * (w[:, 1] - y)
        A, B_, C = f(b, c), f(c, a), f(a, b)
        S = A + B_ + C
        h = ((A > 0) & (B_ > 0) & (C > 0)) | ((A < 0) & (B_ < 0) & (C < 0))
        with np.errstate(divide="ignore", invalid="ignore"):
            x = (a[:, 0] * A + b[:, 0] * B_ + c[:, 0] * C) / S
        n[i:i + 128] = (h & (x > P[i:i + 128, 0][:, None])).sum(1)
    return n % 2 == 1


def rough(A, B, n=9):
    """2 つのメッシュの重なり体積の概算 cm³（重なった箱の中に点を並べて数える）"""
    lo, hi = np.maximum(A[0].min(0), B[0].min(0)), np.minimum(A[0].max(0), B[0].max(0))
    if np.any(hi - lo <= 0):
        return 0.0
    g = (np.stack(np.meshgrid(*[np.arange(n)] * 3, indexing="ij"), -1).reshape(-1, 3) + .5) / n + 1e-4 * np.array((1, 1.7, 2.3))
    P = lo + g * (hi - lo)
    k = _within(P, *A)
    if not k.any():
        return 0.0
    k[k] = _within(P[k], *B)
    return float(k.mean() * np.prod(hi - lo) / 1000)


def pairs(ref, U, V, pl, c, jn, exact=True):
    """重なりのある組 [(a, b, cm³, 概算か)]。大きな重なりは点で数え、小さい物だけ形状どうしの共通部分を計算する"""
    from ..geom import mesh_of
    from ..tasks import _inside, _pairs, _touch
    ty = {q[0]: q[1] for q in U.parts}
    M, out, fine = {}, [], []

    def mesh(i):
        if i not in M:
            q = mesh_of(ty[i], V[i])
            M[i] = to_world(pl[i], q["v"]), q["t"]
        return M[i]
    for a, b in c:
        A, D = mesh(a), mesh(b)
        j = frozenset((a, b)) in jn
        box = np.maximum(A[0].min(0), D[0].min(0)), np.minimum(A[0].max(0), D[0].max(0))
        if j and np.prod(np.maximum(box[1] - box[0], 0)) < 6e4:           # 継手どうしの食い込みは 60 cm³ まで正常
            continue
        if not _touch(A, D, box) and not _inside(D[0][0], *A) and not _inside(A[0][0], *D):
            continue
        v = rough(A, D)
        if v > (60 if j else 5):
            out.append((a, b, v, True))
        elif not j:
            fine.append((a, b)) if exact else v > 1 and out.append((a, b, v, True))
    return out + [(a, b, v, False) for a, b, v in (_pairs(ref, V, fine) if fine else []) if v > 1]


def _part(ty, V, pl, m, o, mv):
    """部品 m を軸方向にずらして o から離す最小の量 → (軸, mm)。5 mm 以上の余裕を含む"""
    from ..geom import mesh_of
    from ..tasks import _inside, _touch
    A, C = ((to_world(pl[i], q["v"]), q["t"]) for i in (m, o) for q in [mesh_of(ty[i], V[i])])
    best = None

    def free(k, d):
        W = A[0] + d * np.eye(3)[k]
        box = np.maximum(W.min(0), C[0].min(0)) - 5, np.minimum(W.max(0), C[0].max(0)) + 5
        return np.any(box[0] > box[1]) or not _touch((W, A[1]), C, box) and not _inside(C[0][0], W, A[1]) and not _inside(W[0], *C)
    for k in range(2 if m in mv else 3):
        for sg in (1, -1):
            lo, hi = 0, 20
            while hi <= 640 and (not best or lo < abs(best[1])) and not free(k, sg * hi):
                lo, hi = hi, hi * 2
            if hi > 640 or best and lo >= abs(best[1]):
                continue
            while hi - lo > 10:                                          # 2 分して 10 mm 刻みまで詰める
                c = (lo + hi) // 20 * 10
                if c in (lo, hi):
                    break
                lo, hi = (lo, c) if free(k, sg * c) else (c, hi)
            if not best or hi < abs(best[1]):
                best = (k, sg * hi)
    return best


def _gap(B, U, V, pl, changed, clash, ref, prog, old=None):
    """動いた物どうし・動いた物と他の部品の重なり"""
    nm, ty = B.names, {q[0]: q[1] for q in U.parts}
    if not changed:
        B.add("干渉・すきま", "na", "部品どうしの重なり", "元の配置から動かした物がないため、ここでは調べていません", fix="全部品の重なりは「モデル」の画面の「干渉を調べる」で調べられます")
        return
    from ..tasks import _bbox
    from ..parts.unit import matrix
    bb = {i: _bbox(t, V[i], matrix(pl[i])) for i, t, *_ in U.parts}
    ids = [q[0] for q in U.parts]
    jn = U.joined(V)
    big = lambda i: ty[i] not in ("base",)
    c = [(a, b) for k, a in enumerate(ids) for b in ids[k + 1:] if (a in changed or b in changed) and np.all(bb[a][0] <= bb[b][1]) and np.all(bb[b][0] <= bb[a][1])]
    n0 = len(c)
    if old:                                                              # 一緒に動いただけの組は、元の配置と同じ関係なので省く
        p0, v0 = old
        kin = lambda i: i in p0 and V[i] == v0.get(i)
        M = {i: matrix(pl[i]) for i, *_ in U.parts}
        M0 = {i: matrix(q) for i, q in p0.items()}
        rel = lambda Q, a, b: np.linalg.solve(Q[a], Q[b])
        c = [(a, b) for a, b in c if not (kin(a) and kin(b) and np.allclose(rel(M, a, b), rel(M0, a, b), atol=.02))]
    if not clash:                                                        # 探索の途中: 動かした機器と大きな物だけを見る
        h = ("vessel", "hx", *ADDED, "panel", "motor", "gearbox", "screw_casing", "volute", "cylinder", "crankcase", "frame", "coupling", "bottle", "distpiece", "jbox", "tray", "valve")
        c = [q for q in c if (q[0] in U.mv or q[1] in U.mv) and ty[q[0]] in h and ty[q[1]] in h]
    prog(.6, f"部品どうしの重なりを調べています（{len(c)} 組）")
    hit = pairs(ref, U, V, pl, c, jn, clash == "exact")
    nq, able = 0, _able(U)
    for a, b, v, est in sorted(hit, key=lambda q: -q[2])[:40]:
        lo, hi = np.maximum(bb[a][0], bb[b][0]), np.minimum(bb[a][1], bb[b][1])
        e = hi - lo
        soft = ty[a] in SMALL or ty[b] in SMALL
        act = None
        if soft:
            fx = "計器の導圧管と電線は、据付の時に現物に合わせて通し直せます"
        else:
            m = next((x for x in (a, b) if x in U.mv), None) or next((x for x in (a, b) if x in able), None) or (a if a in changed else b)
            q = _part(ty, V, pl, m, b if m == a else a, U.mv) if nq < (8 if clash == "exact" else 3) else None
            act = {"mv": [m, *(q[1] if k == q[0] else 0 for k in range(3))]} if q and m in able else None
            nq += 1
            fx = f"「{nm[m]}」を {'XYZ'[q[0]]} 方向へ {q[1]:+.0f} mm ずらすと離れます" if q else f"「{nm[m]}」か「{nm[b if m == a else a]}」の位置を変えてください"
        B.add("干渉・すきま", "warn" if soft else "ng", f"{nm[a]} と {nm[b]} の重なり", ("約 " if est else "") + f"{v:.0f} cm³ 重なっています", a if a in changed else b, _r(v), 1 if frozenset((a, b)) not in jn else 60, "cm³", fx, (lo + hi) / 2, also=[b if a in changed else a], act=act)
    if not hit:
        B.add("干渉・すきま", "ok", "部品どうしの重なり", f"動いた部品 {len([i for i in changed if big(i)])} 点を含む {len(c)} 組を調べ、重なりはありません" + (f"。位置の関係が元と同じ {n0 - len(c)} 組は省きました" if n0 > len(c) else ""))
    # 機器どうしの通路
    tr = {}
    solid = [i for i in ids if ty[i] in ("vessel", "hx", *ADDED, "panel", "motor", "gearbox", "screw_casing", "volute", "cylinder", "crankcase", "frame", "stairs", "steelframe", "enclosure")]
    mv = [i for i in solid if i in U.mv or i in U.extra]
    for a in mv:
        for b in solid:
            if a == b or (b in mv and b < a) or ty[a] in SHAFT and ty[b] in SHAFT:
                continue
            for i in (a, b):
                tr.setdefault(i, to_world(pl[i], cloud(ty[i], V[i])))
            d, k = cKDTree(tr[a]).query(tr[b])
            j = int(d.argmin())
            if d[j] < 100:
                B.add("干渉・すきま", "warn", f"{nm[a]} と {nm[b]} のすきま", f"最も近い所で {d[j]:.0f} mm しかなく、保温や工具が入りません", a, _r(d[j], 0), 100, "mm", f"あと {100 - d[j]:.0f} mm 離してください", tr[b][j], also=[b])


def _keep(B, U, V, pl):
    """保守の空間"""
    ty, nm = {q[0]: q[1] for q in U.parts}, B.names
    pts = {i: to_world(pl[i], cloud(t, V[i])) for i, t, *_ in U.parts if t not in INNER and t not in ("base", "gasket", "boltset", "studs", "bundle", "cable", "tubing")}
    alt = {}
    for q in upkeep(U, V, pl):
        bad = []
        for i, p in pts.items():
            if i == q["iid"]:
                continue
            k = np.all((p > q["lo"] + 5) & (p < q["hi"] - 5), axis=1)
            if k.any():
                bad.append((i, p[k]))
        hard = [x for x in bad if not (ty[x[0]] in SOFT or ty[x[0]] in ("valve", "tee", "bellows", "levelgauge", "relief", "filter"))]
        alt.setdefault((q["iid"], q["what"]), []).append((q, bad, hard))
    n = 0
    for (i, what), L in alt.items():
        q, bad, hard = min(L, key=lambda x: (len(x[2]), len(x[1])))
        if not bad:
            n += 1
            continue
        s = "ng" if hard else "warn"
        x = (hard or bad)[0]
        e = np.minimum(x[1].max(0) - q["lo"], q["hi"] - x[1].min(0))
        k = int(np.argmin(e[:2]))
        B.add("保守空間", s if ty[i] != "panel" or hard else "warn", f"{nm[i]}: {what}", ("両側とも" if len(L) > 1 else "") + f"「{'」「'.join(nm[a] for a, _ in (hard or bad)[:4])}」が入っています", i, fix=f"「{nm[x[0]]}」か「{nm[i]}」を {'XY'[k]} 方向へ約 {e[k] + 20:.0f} mm 離してください" if hard else "取り外せる配管・計器だけなので、保守の時に外せば作業できます。外さずに済ませるには経路を変えてください", pos=x[1].mean(0), also=[a for a, _ in (hard or bad)])
    if n:
        B.add("保守空間", "ok", "保守に使う空間", f"{n} か所（管束の引抜き、扉、エレメント、安全弁の取外し）は空いています")


def _cog(B, U, V, pl, materials, changed, net, st, gas, cd):
    m, c = 0.0, np.zeros(3)
    b = V["base"]
    o = np.array(pl["base"][0], float)
    away = []
    out = []                                                             # 架台の外の床に置いた、追加の機器（配管などの付属品は架台側に数える）
    for i, t, *_ in U.parts:
        a, g, _ = inertia(t, V[i], materials.get(i))
        w = world(pl[i], g)
        if i in getattr(U, "extra", {}) and not REGISTRY[t].acc and (abs(w - o)[:2] > np.array((b["L"], b["W"])) / 2).any():
            out.append(a)
            away.append(i)
            continue
        m += a
        c += a * w
    W = weight.tally(U, V, pl, net, st, gas, cd, away)
    m, c = m + W["ins"][0], c + W["ins"][1]                              # 保温を入れる時だけ増える
    run = m + W["con"][0]
    cr = (c + W["con"][1]) / run
    c = c / m
    x, y = (c - o)[:2]
    r = max(abs(x) / b["L"], abs(y) / b["W"])
    s = "ok" if r <= .1 else "warn" if r <= 1 / 6 else "ng"
    k = 0 if abs(x) / b["L"] > abs(y) / b["W"] else 1
    B.add("重心・架台", s, "全体の重心", f"全体 {m:.0f} kg、重心は架台の中心から X {x:+.0f}、Y {y:+.0f} mm、高さ {c[2]:.0f} mm です" + (f"。架台の外に置いた {len(out)} 台（{sum(out):.0f} kg）は含めていません" if out else ""), "base", _r(r * 100), 10, "%", "" if s == "ok" else f"重い機器を {'XY'[k]} 方向へ寄せて、重心を {(r - .1) * (b['L'], b['W'])[k]:.0f} mm 戻してください（中央の 1/3 を外れると、片側の基礎ボルトに引抜きの力が出ます）", c)
    lag = f"。保温 {W['ins'][0]:.0f} kg を含みます" if W["ins"][0] else ""
    B.items[-1]["why"] += lag
    a, b_ = (cr - o)[:2]
    r2 = max(abs(a) / b["L"], abs(b_) / b["W"])
    s = "ok" if r2 <= .1 else "warn" if r2 <= 1 / 6 else "ng"
    k = 0 if abs(a) / b["L"] > abs(b_) / b["W"] else 1
    B.add("重心・架台", s, "運転時の重心（内容物を入れた時）", f"全体 {run:.0f} kg（内容物 {W['con'][0]:.0f} kg、うち液 {W['liq']:.0f} kg）、重心は架台の中心から X {a:+.0f}、Y {b_:+.0f} mm、高さ {cr[2]:.0f} mm です{lag}。{weight.SKIP}", "base", _r(r2 * 100), 10, "%", "" if s == "ok" else f"重い機器を {'XY'[k]} 方向へ寄せて、重心を {(r2 - .1) * (b['L'], b['W'])[k]:.0f} mm 戻してください", cr)
    if W["unknown"] or W["cold"]:
        q = [*dict.fromkeys(W["unknown"] + W["cold"])]
        B.add("重心・架台", "na", "内容物の重さが決まらない機器", f"{'、'.join(B.names[i] for i in q[:6])}{' など' if len(q) > 6 else ''}。圧縮機とつながっていないため、中の流体と温度が決まりません。運転時の質量には" + ("、内容物と保温を" if W["cold"] else "、内容物を") + "含めていません", q[0], fix="圧縮機までつなぐか、内容物の重さを別に見込んでください", also=q[1:])
    for i in U.base.movable:
        t = U_t(U, i)
        q = to_world(pl[i], cloud(t, V[i]))
        z0 = q[:, 2].min()
        f = q[q[:, 2] < z0 + 40]                                         # 脚の付近
        ov = np.maximum(np.abs(f - o)[:, :2].max(0) - np.array((b["L"], b["W"])) / 2, 0)
        zt = base_top(b)
        if t in ("bottle",):
            continue
        if ov.max() > 5 and z0 > 40:
            k = int(ov.argmax())
            w = f[:, k].max() - f[:, k].min()
            B.add("重心・架台", "ng" if ov[k] > w / 3 else "warn", f"{B.names[i]} が架台からはみ出しています", f"脚（幅 {w:.0f} mm）が架台の {'XY'[k]} 方向の端から {ov[k]:.0f} mm 出ています", i, _r(ov[k], 0), 0, "mm", f"{'XY'[k]} 方向へ {ov[k]:.0f} mm 戻すか、架台を広げてください", f.mean(0))
        elif z0 > zt + 8 or z0 < zt - 8 and ov.max() <= 5:
            B.add("重心・架台", "warn", f"{B.names[i]} の据付面", f"架台の上面から {z0 - zt:+.0f} mm の高さにあります", i, _r(z0 - zt, 0), 0, "mm", "高さに合わせた台か脚を用意してください" if z0 > zt else "架台に食い込んでいます。上へ動かしてください", f.mean(0))
    _floor(B, U, V, pl, o)
    B.add("重心・架台", "na", "地震・風・輸送時の荷重", "設置場所の条件が決まらないため計算していません", fix="設置場所の設計震度をもとに、基礎ボルトの計算をしてください")
    return dict(m=float(m), p=[float(q) for q in c], ins=W["ins"][0], run=dict(m=float(run), p=[float(q) for q in cr], con=W["con"][0], liq=W["liq"]), items=sorted(W["items"], key=lambda q: -q["m"]), unknown=[B.names[i] for i in W["unknown"]])


def _floor(B, U, V, pl, o):
    """追加した機器の据付面。架台の上か、床に載っているか"""
    b = V["base"]
    zt, h = base_top(b), np.array((b["L"], b["W"])) / 2
    for i in _able(U):
        t = U_t(U, i)
        if i not in U.extra or t in ("coupling", "bundle") or pl[i][1][2] < .9 and t not in ("hx",):
            continue                                                     # 横倒しの物は脚の位置が分からない
        q = to_world(pl[i], cloud(t, V[i]))
        z0 = q[:, 2].min()
        f = q[q[:, 2] < z0 + 40]
        d = np.abs(f - o)[:, :2] - h
        k = (d < 0).all(1)
        if k.any() and not k.all() and z0 > 40:
            j = int(np.maximum(d, 0).max(0).argmax())
            B.add("重心・架台", "ng", f"{B.names[i]} が架台の縁に掛かっています", "脚の一部だけが架台に載っています", i, fix=f"{'XY'[j]} 方向へ動かして、架台の上か、架台の外の床に全部の脚を載せてください", pos=f.mean(0))
            continue
        z = zt if k.all() else 0.0
        if abs(z0 - z) > 8:
            nm = "架台の上面" if k.all() else "床"
            up = z0 > z
            m = [i, 0, 0, round(float(z - z0), 1)]
            B.add("重心・架台", "warn", f"{B.names[i]} の据付面", f"{nm}から {z0 - z:+.0f} mm の高さにあります", i, _r(z0 - z, 0), 0, "mm", (f"{nm}に下ろすか、高さに合わせた台を用意してください" if up else f"{nm}に食い込んでいます。上へ動かしてください"), f.mean(0), dict(mv=m))


def U_t(U, i):
    return next(q[1] for q in U.parts if q[0] == i)


__all__ = ["evaluate", "Props", "GROUPS", "REGISTRY"]
