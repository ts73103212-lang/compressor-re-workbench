"""追加した機器の計算結果の一覧（画面の「運転・風量」と報告書で使う）: 熱交換器の能力と、公式による強度"""
from __future__ import annotations
from ..parts.unit import get_unit
from ..perf import hxrate, system
from . import network, state


def coolers(ref, V, op, materials=None):
    """追加した熱交換器の能力。[dict(iid, name, state, why, fix, method, r)]。計算できない物は state="na" と理由"""
    U = get_unit(ref)
    X = [(i, t, nm) for i, t, nm, *_ in U.parts if t in hxrate.TYPES]
    if not X:
        return []
    k = U.spec["kind"]
    net = network.build(U, V, U.place(V), materials)
    st = state.assign(net, k, op, system.run(k, V, op), V)
    out = []
    for i, t, nm in X:
        h = st.hx.get(i) or "ガスの配管につながっていないため、流量と温度が決まりません"
        fix = "圧縮機の吐出側の配管を、口 S1・S2 につないでください" if i not in st.hx else "条件を直すか、製造者の資料か専用の計算で確かめてください"
        o = dict(iid=i, name=nm, type=t, method=hxrate.METHOD[t], r=None)
        if isinstance(h, dict):
            a = hxrate.advice(h)
            out.append(dict(o, state="warn" if a else "ok", why=hxrate.text(h), fix="。".join([*([a] if a else []), *h["note"]]), r=h))
        else:
            out.append(dict(o, state="na", why=h, fix=fix))
    return system.clean(out)


def strength(parts, V, op, material):
    """公式で必要板厚・局部応力を確かめた機器。[(名前, 項目...)]。material(iid) は材質"""
    from ..fem import formula
    out = []
    for q in parts:
        if q["type"] in ("hvessel", "utube"):
            out += [(q["name"], f) for f in formula.check(q["type"], V[q["iid"]], op, material(q["iid"]))]
    return out
