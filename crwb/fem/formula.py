"""公式による手計算照合。FEM と独立に桁を確かめるためのもの"""
from __future__ import annotations
import math
from ..standards import MATERIALS, PIPE, BOLT_HOLE, BOLT_AREA, allowable


def _r(name, val, lim, unit, formula, hi=True):
    return dict(name=name, val=float(val), lim=float(lim), unit=unit, formula=formula, state="ok" if (val <= lim if hi else val >= lim) else "ng")


def _bolt(dh):
    d = min(BOLT_HOLE, key=lambda k: abs(BOLT_HOLE[k] - dh))
    return d, BOLT_AREA[d]


def check(type_, v, op, material):
    m = MATERIALS[material]
    al = allowable(material)
    p = max(op.get("pd", 1) - .1013, 0)
    out = []
    if type_ in ("vessel", "hvessel"):
        eta = .85
        D = v["Di"]
        out += [_r("胴の必要板厚", p * D / (2 * al * eta - 1.2 * p), v["t"], "mm", f"t = P·Di/(2σa·η−1.2P)  σa={al:.0f} MPa, η={eta}（腐れ代は含まない）"),
                _r("2:1半だ円鏡板の必要板厚", p * D / (2 * al * eta - .2 * p), v["th"], "mm", "t = P·D/(2σa·η−0.2P)"), _r("胴の周方向膜応力", p * (D + v["t"]) / 2 / v["t"], al, "MPa", "σ = P·Dm/2t")]
    elif type_ == "hx":
        D = v["Di"]
        out += [_r("胴の必要板厚", p * D / (2 * al * .85 - 1.2 * p), v["t"], "mm", "t = P·Di/(2σa·η−1.2P)"), _r("管板の必要板厚(概算)", D * math.sqrt(.25 * p / al / .5) * 1.0, v["tt"], "mm", "t = Di·√(C·P/(σa·μ))  C=0.25, 孔効率 μ=0.5。管束の支持は無視")]
    elif type_ == "pipe":
        od, a, b = PIPE[int(v["dn"])]
        t = a if v["sch"] == 40 else b
        out += [_r("必要肉厚", p * od / (2 * al + .8 * p) / .875, t, "mm", "t = P·D/(2σa+0.8P)/0.875（厚さの負の許容差 12.5%）"), _r("周方向応力", p * (od - 2 * t) / 2 / t, al, "MPa", "σ = P·d/2t")]
    elif type_ == "cylinder":
        a, b = v["B"] / 2, v["B"] / 2 + v["t"]
        s = p * (b * b + a * a) / (b * b - a * a)
        F = p * math.pi * a * a
        d, A = _bolt(v["dh"])
        out += [_r("内面の周応力(Lamé)", s, al, "MPa", "σ = P(b²+a²)/(b²−a²)"), _r(f"カバーボルト応力 M{d}×{v['nb']}", 1.5 * F / v["nb"] / A, 150, "MPa", "σ = 1.5·P·πB²/4/(n·As)（締付余裕 1.5、許容 150 MPa は強度区分 8.8 級の目安）")]
    elif type_ == "cyl_head":
        out += [_r("平板の必要板厚", v["pcd"] * math.sqrt(.25 * p / al), v["t"], "mm", "t = G·√(C·P/σa)  C=0.25（リブは無視）")]
    elif type_ == "piston_rod":
        F = op.get("rod_load", 60) * 1000
        d = min(v["d1"], v["d2"])
        I = math.pi * v["d"] ** 4 / 64
        Pc = math.pi ** 2 * m["E"] * 1e3 * I / v["L"] ** 2
        out += [_r("最小断面の応力(谷径 0.85d)", F / (math.pi / 4 * (.85 * d) ** 2), m["sf"] / 4, "MPa", "σ = F/A、許容は疲労限の 1/4（ねじ部の応力集中を見込む）"), _r("座屈安全率", Pc / F, 5, "-", "Euler π²EI/L²（両端ピン）/ F", hi=False)]
    elif type_ == "conrod":
        F = op.get("rod_load", 60) * 1000
        I = v["hs"] * v["ts"] ** 3 / 12
        out += [_r("桿部の圧縮応力", F / (v["hs"] * v["ts"]), m["sf"] / 3, "MPa", "σ = F/(h·t)"), _r("座屈安全率", math.pi ** 2 * m["E"] * 1e3 * I / v["L"] ** 2 / F, 5, "-", "Euler（弱軸・両端ピン）", hi=False)]
    elif type_ == "crankshaft":
        F, T = op.get("rod_load", 60) * 1000, op.get("torque", 1000) * 1000 * 2.5
        M = F * (v["lm"] + v["lp"] + 2 * v["tw"]) / 4
        W = math.pi * v["dp"] ** 3 / 32
        out += [_r("クランクピンの相当応力", math.sqrt((M / W) ** 2 + 3 * (T / 2 / W) ** 2), m["sf"] / 1.8, "MPa", "σ = √(σb²+3τ²)、応力集中は別途。変動トルク係数 2.5"), _r("ピン投影面圧", F / (v["dp"] * v["lp"]), 14, "MPa", "p = F/(d·l)")]
    elif type_ in ("screw_male", "screw_female"):
        F = (op.get("pd", .8) - op.get("ps", .1)) * v["L"] * v["D"] * .55
        Ls = v["L"] + v["lj"]
        I = math.pi * (2 * (v["A"] - v["D"] * .56) * 1.0 if type_ == "screw_female" else 2 * (v["A"] * v["z1"] / (v["z1"] + v["z2"])) * .98) ** 4 / 64
        out += [_r("ロータ中央たわみ", F * Ls ** 3 / (76.8 * m["E"] * 1e3 * I) * 1000, .25 * v["D"], "μm", "δ = 5FL³/384EI（等分布）、目安は歯先すきまの 1/4"), _r("軸受部の面圧", F / 2 / (v["dj"] * v["lj"] * .6), 4, "MPa", "p = F/2/(d·l)（すべり軸受の目安）")]
        if type_ == "screw_male" and v["ld"] > 0:
            out.append(_r("軸端のねじり応力", op.get("torque", 300) * 1000 * 16 / math.pi / v["dd"] ** 3 * 2, m["sy"] / 1.73 / 4, "MPa", "τ = 16T/πd³×2（キー溝）"))
    elif type_ == "impeller":
        w = op.get("rpm", 20000) * 2 * math.pi / 60
        u = w * v["D2"] / 2000
        s = (3 + m["nu"]) / 4 * m["rho"] * u * u * 1e-6 * .95 * 1.15
        out += [_r("ボア部の周応力の上限(等厚円板)", s, m["sy"] / 1.2, "MPa", "σ ≈ (3+ν)/4·ρ·U²×0.95×1.15（羽根 15% 増し）。外周が薄い実形状では、これより低くなる。基準を超えた時は応力解析の値で判断する") | (dict(state="warn") if s > m["sy"] / 1.2 else {}), _r("破裂に対する周速余裕", math.sqrt(.8 * m["su"] / (m["rho"] * u * u / 3 * 1e-6 * 1.15)), 1.25, "-", "√(0.8σu/σ平均)", hi=False)]
    elif type_ == "pinion":
        T = op.get("torque", 200) * 1000
        out += [_r("インペラ取付部のねじり応力", T * 16 / math.pi / v["di"] ** 3, m["sy"] / 1.73 / 3, "MPa", "τ = 16T/πd³"), _r("軸受周速", op.get("rpm", 20000) * math.pi * v["dj"] / 60000, 90, "m/s", "ティルティングパッド軸受の目安")]
    elif type_ == "base":
        from ..standards import HBEAM
        H, B, tw, tf = HBEAM[v["sec"]]
        I = (B * H ** 3 - (B - tw) * (H - 2 * tf) ** 3) / 12
        W = op.get("mass", 4000) * 9.81
        l = v["L"] * .66
        out += [_r("4点吊り時の主桁曲げ応力", 1.5 * W / 2 * l / 8 / (I / (H / 2)), al * 1.5, "MPa", "σ = M/Z、M = 1.5W/2·l/8"), _r("吊り時たわみ", 5 * 1.5 * W / 2 * l ** 3 / 384 / 206e3 / I, l / 1000, "mm", "δ = 5WL³/384EI ≦ L/1000")]
    elif type_ in ("screw_casing", "volute"):
        a = max(v["b1"], v["b2"]) / 2 if type_ == "screw_casing" else v["dv"] / 2
        out += [_r("胴部の周応力(薄肉)", p * a / v["t"], al, "MPa", "σ = P·r/t")]
        if type_ == "screw_casing":
            d, A = _bolt(v["dh"])
            F = p * math.pi / 4 * (v["b1"] ** 2 + v["b2"] ** 2)
            out.append(_r(f"端面ボルト応力 M{d}×{v['nb']}", 1.5 * F / v["nb"] / A, 150, "MPa", "σ = 1.5·P·A/(n·As)"))
    return out
