"""報告書に載せる、配置の検証と模擬運転の節。判定は画面と同じ言葉で書き、古い結果や未実施はそのとおりに書く"""
from __future__ import annotations
from .search import brief

ST = {"ok": "適合", "warn": "注意", "ng": "不適合", "na": "判定できない"}
OF = {"old": "【注意】この結果を出した後に、設計か配置が変更されています。下の数値と判定は変更前のものです。「配置検討」で計算し直してください。",
      "draft": "【注意】この結果は、まだ採用していない検討中の案のものです。図面・性能・応力など、報告書のほかの内容は採用済みの配置によるもので、この節とは配置が違います。"}


def _n(x, d=1):
    return "—" if x is None else f"{x:,.{d}f}"


def _lim(q):
    return "—" if q["lim"] is None else f"{q['lim']:g}"


def _val(q):
    return "—" if q["val"] is None else f"{q['val']:,g}"


def moves(s):
    """採用済みの配置の説明"""
    L, nm = s.get("layout") or {}, {q["iid"]: q["name"] for q in s["parts"]}
    out = [f"{nm.get(i, i)}: " + "、".join([f"{a} {v:+g} mm" for a, v in zip("XYZ", m) if v] + ([f"{m[3]:g}° 回転"] if m[3] else [])) for i, m in (L.get("mv") or {}).items()]
    if L.get("rt"):
        out.append(f"引き直した配管 {len(L['rt'])} 本")
    if L.get("sp"):
        out.append(f"追加した支持 {len(L['sp'])} か所")
    return "採用済みの配置は、標準の位置からの変更があります（" + "。".join(out) + "）。" if out else "採用済みの配置は、機種の標準の位置です。"


def blocks(s, lay, h1, p_, tb, chart):
    """lay: dict(check, test)。それぞれ配置検討の結果に、of（now=今の設計 / draft=検討中の案 / old=変更前）を付けた物。無ければ None"""
    lay = lay or {}
    nm = {q["iid"]: q["name"] for q in s["parts"]}
    h1("配置の検証")
    p_(moves(s))
    c = lay.get("check")
    if not c:
        p_("配置の検証はまだ行っていません。つながり、重なり、配管の応力とノズル荷重、振動、脈動、圧力損失、保守の空間、重心は、この報告書では確かめられていません。")
    else:
        if c["of"] in OF:
            p_(OF[c["of"]])
        p_(f"検証の日時は {c.get('at', '—')} です。簡易計算による目安との比較で、規格への適合を証明するものではありません。「判定できない」は、計算に必要な情報が無い項目で、問題がないという意味ではありません。")
        I = c["items"]
        tb("判定のまとめ（件数）", ("区分", "不適合", "注意", "判定できない", "適合"), [(g, *(str(sum(q["group"] == g and q["state"] == k for q in I)) for k in ("ng", "warn", "na", "ok"))) for g in c["groups"] if any(q["group"] == g for q in I)] + [("合計", *(str(c["count"][k]) for k in ("ng", "warn", "na", "ok")))], (2, 1, 1, 1.2, 1))
        b, f, g = brief(c), c["perf"], c.get("cog") or {}
        rows = [("配管の延長", _n(c["length"], 2), "m"), ("圧縮機と機器の口に掛かる力（目安に対する最大の割合）", _n(b["nozzle"] and b["nozzle"] * 100, 0), "%"), ("配管の最低の固有振動数", _n(b["freq"]), "Hz"),
                ("圧力損失で変わる風量", _n(None if f["dm"] is None else f["dm"] * 100, 2), "%"), ("圧力損失を含めた軸動力", _n(f["P"]), "kW")]
        if g:
            pos = lambda p: "X {:.0f}、Y {:.0f}、Z {:.0f}".format(*p)
            rows += [("質量（空の時）", _n(g["m"], 0), "kg"), ("重心（空の時。架台の中心・下面から）", pos(g["p"]), "mm")]
            if g.get("run"):
                rows += [("質量（運転時。内容物を含む）", _n(g["run"]["m"], 0), "kg"), ("　うち液の質量", _n(g["run"]["liq"], 0), "kg"), ("　うち保温の質量", _n(g["ins"], 0), "kg"), ("重心（運転時）", pos(g["run"]["p"]), "mm")]
        tb("主な数値", ("項目", "値", "単位"), rows, (4, 1.2, .8))
        if g.get("items"):
            tb("内容物と保温の質量（大きい順に 12 点まで）", ("部品", "種類", "質量 kg", "備考"), [(nm.get(q["iid"], q["iid"]), q["what"], _n(q["m"]), q.get("note") or "—") for q in g["items"][:12]], (3, 1.2, 1, 3))
        if c.get("cond"):
            from .weight import COND
            tb("検証の条件（仮定値）", ("条件", "値", "単位"), [(COND[k][0], f"{v:g}", COND[k][1] or "—") for k, v in c["cond"].items() if k in COND], (4, 1, 1))
        for t, ks in (("不適合と注意", ("ng", "warn")), ("判定できない項目", ("na",))):
            L = [q for k in ks for q in I if q["state"] == k]
            if L:
                tb(t, ("判定", "区分", "対象", "内容", "対策"), [(ST[q["state"]], q["group"], q["name"], q["why"], q["fix"] or "—") for q in L], (1.4, 1.2, 2, 3.3, 3.3))
            elif "ng" in ks:
                p_("不適合と注意はありません。")
        L = [q for q in I if q["state"] == "ok" and q["val"] is not None]
        if L:
            tb("適合した項目の値", ("区分", "対象", "値", "目安", "単位"), [(q["group"], q["name"], _val(q), _lim(q), q["unit"] or "—") for q in L], (1.2, 4, 1, 1, .7))
        if f.get("legs"):
            tb("配管の圧力損失", ("系統", "段", "延長 m", "損失 kPa"), [(q["leg"], str(q["stage"]), _n(q["L"]), _n(q["dp"], 2)) for q in f["legs"]])
    h1("模擬運転")
    t = lay.get("test")
    if not t:
        return p_("模擬運転はまだ行っていません。起動、負荷変動、弁の急閉、非常停止、冷却水の低下の時の圧力・温度・サージ・逆回転は、この報告書では確かめられていません。")
    if t["of"] in OF:
        p_(OF[t["of"]])
    p_(f"計算の日時は {t.get('at', '—')} です。容器と配管の容積、弁、回転体の慣性、冷却器の熱容量を使って、時間の経過を計算したものです。実機の試験の代わりにはなりません。")
    from .optest import TESTS
    tb("試験の結果", ("試験", "判定", "不適合", "注意", "判定できない", "適合"), [(q["name"], ST[q["state"]], *(str(sum(x["state"] == k for x in q["items"])) for k in ("ng", "warn", "na", "ok"))) for q in t["tests"]], (2, 1.2, 1, 1, 1.2, 1))
    no = [v for k, v in TESTS.items() if k not in {q["key"] for q in t["tests"]}]
    if no:
        p_(f"行っていない試験: {'、'.join(no)}。")
    for tt, ks in (("不適合・注意・判定できない", ("ng", "warn", "na")), ("適合した項目", ("ok",))):
        L = [(q["name"], x) for k in ks for q in t["tests"] for x in q["items"] if x["state"] == k]
        if L:
            tb(tt, ("判定", "試験", "項目", "内容", "対策") if ks[0] == "ng" else ("判定", "試験", "項目", "内容"), [(ST[x["state"]], a, x["name"], x["why"], *((x["fix"] or "—",) if ks[0] == "ng" else ())) for a, x in L], (1.4, 1.2, 2, 3.3, 3.3) if ks[0] == "ng" else (1, 1.3, 2.2, 6))
        elif ks[0] == "ng":
            p_("不適合・注意・判定できない項目はありません。")
    i = t.get("info") or {}
    if i.get("assume"):
        tb("試験の条件（仮定値）", ("条件", "値", "単位"), [(a["name"], f"{a['val']:g}", a["unit"]) for a in i["assume"]], (4, 1, 1))
    if i.get("vol"):
        tb("計算に使った容積", ("区間", "容積 L", "運転圧力 MPa(abs)", "安全弁の設定 MPa(abs)"), [(v["name"], _n(v["V"] * 1000), _n(v["p"], 3), _n(v["set"], 3) if v["psv"] else "なし") for v in i["vol"]], (2.4, 1, 1.3, 1.5))
        p_(f"回転体の慣性モーメントは {i['J']:.2f} kg·m²（寸法からの推定値）、圧力損失は吸込 {i['dp']['suc']:.2f} kPa、吐出 {i['dp']['out']:.2f} kPa です。")
    for q in t["tests"]:
        z = q.get("series")
        if not z:
            continue
        S = lambda L: [(x["name"], x["y"]) for x in L]
        g = [("圧力 MPa(abs)", S(z["p"]), None), ("流量 kg/s", S(z["m"]), None), ("温度 ℃", S(z["T"]), None),
             ("サージまでの余裕 %", S(z["mg"]), (0, "サージ限界")) if z.get("mg") else ("回転数 rpm", [("回転数", z["w"])], None)]
        chart(f"{q['name']}の時間変化", "時間 s", z["t"], g)


__all__ = ["blocks"]
