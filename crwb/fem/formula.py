"""公式による手計算照合。FEM と独立に桁を確かめるためのもの"""
from __future__ import annotations
import math
from ..core import REGISTRY
from ..standards import MATERIALS, PIPE, BOLT_HOLE, BOLT_AREA, allowable
from . import zick

P_WATER = .3                                                             # 冷却水側の圧力 MPaG（配置検討の仮定と同じ 0.4 MPa abs）


def _r(name, val, lim, unit, formula, hi=True):
    return dict(name=name, val=float(val), lim=float(lim), unit=unit, formula=formula, state="ok" if (val <= lim if hi else val >= lim) else "ng")


def _bolt(dh):
    d = min(BOLT_HOLE, key=lambda k: abs(BOLT_HOLE[k] - dh))
    return d, BOLT_AREA[d]


def _reaction(type_, v, material, ls):
    """満水の時の重い側のサドルの反力 N と、空か満水の時の軽い側の反力 N。重心のずれを見込む"""
    from ..layout import catalog, shape
    m, c, _ = shape.inertia(type_, v, material)
    b = catalog.body(type_, v, material)
    w, W = 1000 * b.vol, 9.81 * m
    Q = 9.81 * w
    M = W * c[0]                                                         # 胴の中の水の重心は中央
    if type_ == "utube":                                                 # 水室と管の中の水
        g, w2 = REGISTRY["utube"].geo(v), 1000 * b.vol2
        lc = 1000 * math.pi / 4 * v["Di"] ** 2 * v["Lc"] * 1e-9
        Q += 9.81 * w2
        M += 9.81 * lc * g["xt"]
    return (W + Q) / 2 + abs(M) / ls, min((W + Q) / 2 - abs(M) / ls, W / 2 - W * abs(c[0]) / ls)


def _saddle(type_, v, op, material, al):
    """サドルの局部応力（Zick の方法）。横置き容器は全項目、U 字管式は胴の片側が管板で形が違うので、サドルの所の円周方向の応力だけ"""
    m, E = MATERIALS[material], MATERIALS[material]["E"] * 1e3
    p = max(op.get("pd", 1) - .1013, 0)
    R, t, H = v["Di"] / 2 + v["t"] / 2, v["t"], v["Di"] / 4
    hv = type_ == "hvessel"
    ls = v["ls"] if hv else REGISTRY[type_].geo(v)["ls"]
    L = v["TL"] if hv else REGISTRY[type_].geo(v)["L1"]
    b = v["wb"] if hv else max(100, .35 * (v["Di"] / 2 + v["t"]))
    Q, q = _reaction(type_, v, material, ls)
    a = (L - ls) / 2
    s = zick.saddle(Q, L, H, a, R, t, v["th"] if hv else t, b, p)
    c = f"Zick の方法。接触角 120°、満水、重い側のサドルの反力 {Q / 1000:.1f} kN、補強リングなし。当て板は胴の肉厚に数えない。"
    out = []
    if hv:
        out += [_r("サドル支持 長手応力（支間中央）", s["mid"], al * .85, "MPa", c + "σ = P·R/2t + M/(πR²t)、許容 σa·η（η=0.85）"),
                _r("サドル支持 長手応力（サドルの上）", s["top"], al * .85, "MPa", c + "σ = P·R/2t + M/(K1·πR²t)"),
                _r("サドル支持 長手の圧縮（無圧）", s["comp"], zick.comp_allow(E, m["sy"], t, R), "MPa", c + "許容は局部座屈の式 E/29·(t/R)·(2−200t/3R) と降伏点の半分の小さい方"),
                _r("サドル支持 胴のせん断", s["shear"], .8 * al, "MPa", c + "τ = K2·Q/(R·t)·(L−2A)/(L+4H/3)、鏡に近い時は K3·Q/(R·t)。許容 0.8σa")]
        if s["head"] is not None:
            out.append(_r("サドル支持 鏡板", s["head"], 1.25 * al, "MPa", c + "σ = K4·Q/(R·th) + P·R/th、許容 1.25σa"))
    else:
        out.append(_r("軽い側のサドルの反力", q / 1000, 0, "kN", "空か満水の小さい方。0 より小さいと、重い水室側へ傾いて浮く。基礎ボルトで押さえるか、サドルの位置を見直す。1 個あたりの平均の 2 割より小さい時は「注意」", hi=False) | (dict(state="warn") if 0 <= q < .1 * (Q + q) else {}))
    return out + [_r("サドル支持 底部の円周圧縮", s["bottom"], al, "MPa", c + "σ = 0.1·K5·Q/(t·b1)（当て板を溶接した場合）"),
                  _r("サドル支持 端部の円周曲げ", s["horn"], 1.25 * al, "MPa", c + ("σ = Q/(4t·b1) + 3K7·Q/(2t²)" if L >= 8 * R else "σ = Q/(4t·b1) + 12K7·Q·R/(L·t²)") + "、許容 1.25σa。胴とサドルの角の応力。形を変えた 3 例の有限要素解析では、角の最大が式の 0.6〜1.4 倍だった")]


def _utube(v, op, al):
    """U 字管式: 胴・鏡・管板・伝熱管"""
    from ..perf.hxrate import bundle
    p = max(op.get("pd", 1) - .1013, 0)
    D, P, b = v["Di"], max(p, P_WATER), bundle(v)
    G_, mu = D + v["t"] + 17, zick.ligament(1, 1.25)                      # ガスケットの反力円: 胴内径とボルト穴の内側の中間
    c = f"P は胴側 {p:.2f} と水側 {P_WATER:g} MPa（仮定）の大きい方だけが掛かるとする。伝熱管が支える分は数えない。腐れ代と仕切りの溝を含まない。適用規格での確認が必要"
    Dc = b["Dc"] * 1000
    return [_r("胴の必要板厚", p * D / (2 * al * .85 - 1.2 * p), v["t"], "mm", f"t = P·Di/(2σa·η−1.2P)  σa={al:.0f} MPa, η=0.85（腐れ代は含まない）"), _r("2:1半だ円鏡板の必要板厚", p * D / (2 * al * .85 - .2 * p), v["t"], "mm", "t = P·D/(2σa·η−0.2P)"),
            _r("管板の必要板厚（曲げ）", zick.plate(P, G_, al, mu), v["tt"], "mm", f"周辺を単純支持した円板 T = G·√(3(3+ν)/32·P/(1.5σa·μ))  G={G_:.0f} mm（ガスケットの反力円）、μ={mu:.2f}（孔効率 1−0.907(do/p)²）。" + c),
            _r("管板の必要板厚（せん断）", zick.punch(P, math.pi / 4 * Dc ** 2, math.pi * Dc, al, 1 / 1.25), v["tt"], "mm", "管群の外周のせん断 T = P·A/(C·(1−do/p)·0.8σa)。" + c),
            _r("伝熱管の周方向応力（内圧）", P_WATER * (v["do"] - v["tw"]) / 2 / v["tw"], al, "MPa", "σ = P·dm/2t。外圧による座屈は計算していない")]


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
        if type_ == "hvessel":
            out += _saddle(type_, v, op, material, al)
    elif type_ == "utube":
        out += _utube(v, op, al) + _saddle(type_, v, op, material, al)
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
