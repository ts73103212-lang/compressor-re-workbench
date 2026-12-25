"""追加の熱交換器（U 字管式 utube・プレートフィン pfhx）の能力計算。寸法・流量・入口温度から、出口温度・熱量・水量・圧力損失を求める。
有効度-NTU 法。胴側は Bell-Delaware 法（Taborek の整理）、管内は Gnielinski と Petukhov の式、フィンは矩形流路の厳密解か Manglik-Bergles の式。
ガスは S1・S2、冷却水は T1（入口）・T2（出口）。式の範囲を外れる時は NotRated で理由を返し、値は出さない"""
from __future__ import annotations
import functools
import json
import math
from scipy.optimize import brentq
from ..core import REGISTRY
from . import gas as G

K_TUBE, K_FIN = 45.0, 160.0                                              # 熱伝導率 W/mK（炭素鋼管、アルミ合金。仮定）
FOUL = {"utube": (1.8e-4, 1.8e-4), "pfhx": (0.0, .9e-4)}                  # 汚れ係数 m²K/W（ガス側、水側。一般的な目安の仮定値）
RISE = 10.0                                                              # 水量を決めていない時の水の温度上昇 K（標準の冷却器と同じ）
V_LOW, V_MAX = .5, 3.0                                                   # 水の流速の目安 m/s（遅いと汚れ、速いと壊食）
TYPES = ("utube", "pfhx")


class NotRated(ValueError):
    """適用範囲の外なので、能力を判定できない"""


def water(T):
    """水の物性（T ℃、1〜95 ℃）: (密度, 比熱, 粘度, 熱伝導率)。Kell・Vogel の式と 2 次式。CoolProp との差は試験で確かめる"""
    a = (T + 273.15) / 298.15
    rho = 999.974 * (1 - (T - 3.983035) ** 2 * (T + 301.797) / (522528.9 * (T + 69.34881)))
    return rho, 4180.0, 2.414e-5 * 10 ** (247.8 / (T + 273.15 - 140)), .6065 * (-1.48445 + 4.12292 * a - 1.63866 * a * a)


def gprops(gas, T, p):
    """ガスの物性（T ℃、p MPa）。液になる条件は断る"""
    g = G.props(gas, round(T + 273.15, 1), round(p, 4))
    if G.PropsSI is not None and g["src"] != "CoolProp":
        raise NotRated(f"{G.GASES[gas][0]}は {T:.0f} ℃、{p:.2f} MPa で液になるおそれがあり、凝縮を伴う伝熱は計算できません")
    k = None
    if G.PropsSI is not None:
        try:
            k = G.PropsSI("L", "T", T + 273.15, "P", p * 1e6, G.GASES[gas][3])
        except Exception:
            pass
    return dict(g, lam=k or g["mu"] * (g["cp"] + 1.25 * g["Rg"]))          # 熱伝導率が無いガスは Eucken の式


def cp_mean(gas, T1, T2, p):
    """T1 と T2 の間の平均比熱 J/kgK（エンタルピの差から求めるので、熱収支が合う）"""
    if G.PropsSI is not None and abs(T1 - T2) > .5:
        try:
            h = [G.PropsSI("H", "T", t + 273.15, "P", p * 1e6, G.GASES[gas][3]) for t in (T1, T2)]
            return (h[0] - h[1]) / (T1 - T2)
        except Exception:
            pass
    return gprops(gas, (T1 + T2) / 2, p)["cp"]


# ---- 有効度 ----
def eps(kind, N, C):
    """有効度。N=UA/Cmin、C=Cmin/Cmax。1-2: 胴 1 パス・管 2 パス（胴側は混合）、counter: 向流、parallel: 並流"""
    if N <= 0:
        return 0.0
    if kind == "counter":
        return N / (1 + N) if C > 1 - 1e-9 else -math.expm1(-N * (1 - C)) / (1 - C * math.exp(-N * (1 - C)))
    if kind == "parallel":
        return -math.expm1(-N * (1 + C)) / (1 + C)
    s = math.sqrt(1 + C * C)
    return 2 / (1 + C + s / math.tanh(N * s / 2))


# ---- 流路の中の伝熱と摩擦 ----
def duct(Re, Pr, a=None, L=None):
    """(ヌセルト数, Darcy の摩擦係数)。a: 矩形流路の短辺/長辺（None は円管）、L: 長さ/水力直径（円管の層流の助走区間に使う）。
    層流は十分に発達した流れの厳密解（壁温一定）、乱流は Gnielinski と Petukhov の式。Re 2300〜4000 は直線でつなぐ"""
    if a is None:
        q = Re * Pr / L if L else 0
        nl, fl = 3.66 + .0668 * q / (1 + .04 * q ** (2 / 3)), 64.0       # Hausen の式
    else:                                                                # Shah・London の近似式
        nl = 7.541 * (1 - 2.610 * a + 4.970 * a ** 2 - 5.119 * a ** 3 + 2.702 * a ** 4 - .548 * a ** 5)
        fl = 96 * (1 - 1.3553 * a + 1.9467 * a ** 2 - 1.7012 * a ** 3 + .9564 * a ** 4 - .2537 * a ** 5)
    if Re <= 2300:
        return nl, fl / max(Re, 1e-6)
    if Re > 5e6:
        raise NotRated(f"レイノルズ数 {Re:.2g} が、管内の式の範囲（5×10⁶ まで）を超えます")

    def turb(R):
        f = (.79 * math.log(R) - 1.64) ** -2
        return f / 8 * (R - 1000) * Pr / (1 + 12.7 * math.sqrt(f / 8) * (Pr ** (2 / 3) - 1)), f
    w = min((Re - 2300) / 1700, 1.0)
    n, f = turb(max(Re, 4000))
    return (1 - w) * nl + w * n, (1 - w) * fl / 2300 + w * f


def serrated(Re, s, h, l, t):
    """セレート（オフセット）フィンの (j, Fanning の f)。Manglik・Bergles (1995) の式"""
    a, d, g = s / h, t / l, t / s
    for x, lo, hi, nm in ((Re, 120, 1e4, "レイノルズ数"), (a, .134, .997, "すき間/高さ"), (d, .012, .048, "板厚/セレート長さ"), (g, .041, .121, "板厚/すき間")):
        if not lo <= x <= hi:
            raise NotRated(f"セレートフィンの{nm} {x:.3g} が、式の範囲 {lo:g}〜{hi:g} の外です")
    j = .6522 * Re ** -.5403 * a ** -.1541 * d ** .1499 * g ** -.0678 * (1 + 5.269e-5 * Re ** 1.340 * a ** .504 * d ** .456 * g ** -1.055) ** .1
    f = 9.6243 * Re ** -.7422 * a ** -.1856 * d ** .3053 * g ** -.2659 * (1 + 7.669e-8 * Re ** 4.429 * a ** .920 * d ** 3.767 * g ** .236) ** .1
    return j, f


# ---- 管群の外側（Bell-Delaware 法） ----
_J = ((1e4, .321, -.388), (1e3, .321, -.388), (1e2, .593, -.477), (10, 1.360, -.657), (0, 1.400, -.667))      # 正三角配列 30° の係数
_F = ((1e4, .372, -.123), (1e3, .486, -.152), (1e2, 4.570, -.476), (10, 45.1, -.973), (0, 48.0, -1.0))


def bank(Re, r=1.25):
    """理想的な管群の (j, f)。r=ピッチ/外径"""
    pick = lambda T: next(q for q in T if Re >= q[0])
    _, a1, a2 = pick(_J)
    _, b1, b2 = pick(_F)
    a, b = 1.450 / (1 + .14 * Re ** .519), 7.00 / (1 + .14 * Re ** .500)
    return a1 * (1.33 / r) ** a * Re ** a2, b1 * (1.33 / r) ** b * Re ** b2


def bundle(v):
    """U 字管の管束の寸法（m）。管は 1.25 倍ピッチの正三角配列で、本数の分だけ中心に集めて並べるとみなす"""
    C = REGISTRY["utube"]
    g = C.geo(v)
    d, D, N = v["do"] / 1000, v["Di"] / 1000, 2 * int(v["nt"])
    P = 1.25 * d
    A, w = N * math.sqrt(3) / 2 * P * P, 3.2 * d - P                       # w: 中央（曲げの最小半径の内側）の管の無い帯
    Da = 2 / math.pi * (w + math.sqrt(w * w + math.pi * A))                # π/4・Da² − w・Da = A
    Do = min(Da, D - 2 * max(.006, .02 * D))
    # バッフル: 口より外側の物は流れが通らないので数えない
    L, bp, a = v["L"] / 1000, v["bp"] / 1000, g["xs"]
    X, x = [], bp
    while x < L - .02:
        X.append(x)
        x += bp
    n1, n2 = (g["x1"] - a) / 1000, (g["x2"] - a) / 1000
    M = [q for q in X if n1 < q < n2]
    x0, x1 = max([0.0] + [q for q in X if q <= n1]), min([L] + [q for q in X if q >= n2])
    return dict(D=D, d=d, P=P, N=N, Do=Do, Dc=Do - d, bp=bp, Nb=len(M), Li=M[0] - x0 if M else 0, Lo=x1 - M[-1] if M else 0, Le=x1 - x0)


def shell(b, m, g):
    """胴側の熱伝達率 W/m²K と圧力損失 Pa。b: bundle()、g: 平均温度の物性"""
    D, d, P, N, Dc, B = b["D"], b["d"], b["P"], b["N"], b["Dc"], b["bp"]
    Bc, Lsb, Ltb = .25, .004, .0004                                      # 切欠き（図のとおり）、胴とバッフル・管と穴の直径すき間
    if not b["Nb"]:
        raise NotRated("胴側の口の間にバッフルがありません。バッフル間隔を狭くしてください")
    if not .2 <= B / D <= 1.0:
        raise NotRated(f"バッフル間隔が胴内径の {B / D:.2f} 倍で、式の範囲（0.2〜1.0 倍）の外です")
    Lp = P * math.sqrt(3) / 2
    Sm = B * (D - b["Do"] + Dc / P * (P - d))
    G_ = m / Sm
    Re, Pr = G_ * d / g["mu"], g["cp"] * g["mu"] / g["lam"]
    if not 10 <= Re <= 1e5:
        raise NotRated(f"胴側のレイノルズ数 {Re:.3g} が、式の範囲（10〜100000）の外です")
    if G_ / g["rho"] / g["a"] > .3:
        raise NotRated(f"管の間のガスの速さがマッハ {G_ / g['rho'] / g['a']:.2f} で、圧縮性を無視した計算の範囲（0.3 まで）を超えます")
    ds = 2 * math.acos(1 - 2 * Bc)
    c = D / Dc * (1 - 2 * Bc)
    dc = 2 * math.acos(c) if c < 1 else 0.0
    Fw = (dc - math.sin(dc)) / 2 / math.pi                               # 窓にある管の割合
    Ssb = math.pi * D * Lsb / 2 * (1 - ds / 2 / math.pi)
    Stb = math.pi / 4 * ((d + Ltb) ** 2 - d * d) * N * (1 - Fw)
    rs, rl, Fb = Ssb / (Ssb + Stb), (Ssb + Stb) / Sm, B * (D - b["Do"]) / Sm
    if rl > .8 or Fb > .7:
        raise NotRated(f"管束のまわりのすき間を抜ける流れの割合が大きく（漏れ {rl:.2f}、素通り {Fb:.2f}）、式の範囲（0.8、0.7 まで）の外です。管の本数を増やしてください")
    lam = Re < 100
    Jc = .55 + .72 * (1 - 2 * Fw)
    Jl = .44 * (1 - rs) + (1 - .44 * (1 - rs)) * math.exp(-2.2 * rl)
    Rl = math.exp(-1.33 * (1 + rs) * rl ** (.8 - .15 * (1 + rs)))
    Jb, Rb = math.exp(-(1.35 if lam else 1.25) * Fb), math.exp(-(4.5 if lam else 3.7) * Fb)      # シールストリップなし
    Nb, i, o = b["Nb"], b["Li"] / B, b["Lo"] / B
    e = 1 / 3 if lam else .6
    Js = (Nb - 1 + i ** (1 - e) + o ** (1 - e)) / (Nb - 1 + i + o)
    q = 1.0 if lam else .2
    Rs = (1 / i) ** (2 - q) + (1 / o) ** (2 - q)
    Nc = min(D * (1 - 2 * Bc), Dc) / Lp                                  # バッフルの縁の間で横切る管の列数
    Ncw = max(.8 / Lp * (D * Bc - (D - Dc) / 2), 0.0)
    Jr = 1.0
    if lam:
        j20 = (10 / max((Nc + Ncw) * (Nb + 1), 1)) ** .18
        Jr = min(1.0, j20 if Re <= 20 else j20 + (20 - Re) / 80 * (j20 - 1))
    j, f = bank(Re, P / d)
    h = j * g["cp"] * G_ * Pr ** (-2 / 3) * Jc * Jl * Jb * Js * Jr
    dpi = 2 * f * Nc * G_ * G_ / g["rho"]
    Sw = math.pi / 4 * D * D * (ds - math.sin(ds)) / 2 / math.pi - N * Fw * math.pi / 4 * d * d
    mw = m / math.sqrt(Sm * Sw)
    win = (2 + .6 * Ncw) * mw * mw / 2 / g["rho"]
    if lam:
        Dw = 4 * Sw / (math.pi * d * N * Fw + D * ds / 2)
        win = 26 * mw * g["mu"] / g["rho"] * (Ncw / (P - d) + B / Dw ** 2) + mw * mw / g["rho"]
    dp = dpi * ((Nb - 1) * Rb * Rl + (1 + Ncw / Nc) * Rb * Rs) + Nb * win * Rl
    return h, dp, dict(Re=Re, v=G_ / g["rho"], bypass=Fb, leak=rl, J=Jc * Jl * Jb * Js * Jr)


def _utube(v, m, mw, g, w):
    """(1/UA, ガス側の抵抗の割合, ガスの損失 Pa, 水の損失 Pa, 諸元)"""
    b = bundle(v)
    h, dp, o = shell(b, m, g)
    rho, cp, mu, lam = w
    d, di = b["d"], b["d"] - 2 * v["tw"] / 1000
    u = mw / rho / (v["nt"] * math.pi / 4 * di * di)
    Re = rho * u * di / mu
    R = REGISTRY["utube"].rows(v)
    Lt = (2 * (v["L"] + v["tt"]) + math.pi * sum(R) / len(R)) / 1000
    Nu, f = duct(Re, cp * mu / lam, None, Lt / di)
    A = b["N"] * math.pi * d * b["Le"]
    Fg, Fc = FOUL["utube"]
    rg, rw = 1 / h + Fg, d * math.log(d / di) / 2 / K_TUBE + d / di * (Fc + di / (Nu * lam))
    dpw = (f * Lt / di + 3.0) * rho * u * u / 2                          # 管の出入口 1.5、U 字の曲がり 1.5（速度ヘッドの倍数。仮定）
    return (rg + rw) / A, rg / (rg + rw), dp, dpw, dict(o, A=A, hg=h, hw=Nu * lam / di, vw=u, Rew=Re, kind="1-2")


def fin(v, m, L, rho, cp, mu, lam, n, Ld, kind="プレーン"):
    """フィン層 n 枚の流れ。L: 伝熱に効く長さ、Ld: 流れの長さ m。戻り: (hA·フィン効率 W/K, 圧力損失 Pa, 諸元)"""
    s, h, t = (v["pf"] - v["tf"]) / 1000, (v["hf"] - v["tf"]) / 1000, v["tf"] / 1000
    if s <= 0 or h <= 0:
        raise NotRated("フィンの板厚がピッチか高さより厚く、流れる所がありません")
    k = n * (v["W"] - 24) / v["pf"]                                      # 流路の数（両側の封止材 12 mm ずつを除く）
    G_ = m / (k * s * h)
    if kind == "セレート":
        l = v["lf"] / 1000
        De = 4 * s * h * l / (2 * (s * l + h * l + t * h) + t * s)
        Re = G_ * De / mu
        j, f = serrated(Re, s, h, l, t)
        hc, f = j * G_ * cp * (cp * mu / lam) ** (-2 / 3), 4 * f
    else:
        De = 2 * s * h / (s + h)
        Re = G_ * De / mu
        Nu, f = duct(Re, cp * mu / lam, min(s, h) / max(s, h))
        hc = Nu * lam / De
    x = math.sqrt(2 * hc / K_FIN / t) * h / 2
    e = math.tanh(x) / x
    return hc * k * 2 * (s + e * h) * L, (f * Ld / De + 1.5) * G_ * G_ / 2 / rho, dict(Re=Re, v=G_ / rho, h=hc, A=k * 2 * (s + h) * L, eta=e)


def _pfhx(v, m, mw, g, w, rev):
    n = int(v["n"])
    L = 2 * REGISTRY["pfhx"].xw(v) / 1000                                # 冷却側ヘッダの中心の間だけを伝熱に数える
    ua, dp, a = fin(v, m, L, g["rho"], g["cp"], g["mu"], g["lam"], n // 2, v["L"] / 1000, v["fin"])
    if a["v"] / g["a"] > .3:
        raise NotRated(f"フィンの間のガスの速さがマッハ {a['v'] / g['a']:.2f} で、圧縮性を無視した計算の範囲（0.3 まで）を超えます")
    uw, dpw, c = fin(v, mw, L, w[0], w[1], w[2], w[3], n - n // 2, L + v["W"] / 1000)      # 水はヘッダから幅方向へ分かれる
    rg = 1 / ua
    rw = v["tp"] / 1000 / (K_FIN * (n - 1) * (v["W"] - 24) / 1000 * L) + FOUL["pfhx"][1] / c["A"] + 1 / uw
    return rg + rw, rg / (rg + rw), dp, dpw, dict(Re=a["Re"], v=a["v"], A=a["A"], hg=a["h"], hw=c["h"], vw=c["v"], Rew=c["Re"], eta=a["eta"], kind="parallel" if rev else "counter")


# ---- 全体 ----
def _solve(t, v, gas, m, T, p, mw, rev):
    """水量 mw kg/s を決めた時の出口の状態"""
    tw, T2 = v["cwt"], T - .6 * (T - v["cwt"])
    for _ in range(60):
        cp = cp_mean(gas, T, T2, p)
        g = dict(gprops(gas, (T + T2) / 2, p), cp=cp)
        Q = m * cp * (T - T2)
        tc = min(tw + Q / (mw * 4180) / 2, 95.0)
        w = water(tc)
        R, sg, dp, dpw, o = _utube(v, m, mw, g, w) if t == "utube" else _pfhx(v, m, mw, g, w, rev)
        Cg, Cw = m * cp, mw * w[1]
        lo, hi = min(Cg, Cw), max(Cg, Cw)
        N, C = 1 / R / lo, lo / hi
        e = eps(o["kind"], N, C)
        n = T - e * lo * (T - tw) / Cg
        if abs(n - T2) < 1e-6:
            break
        T2 = n
    Q = e * lo * (T - tw)
    return dict(o, T1=T, T2=n, p=p, m=m, Q=Q / 1000, mw=mw, qw=mw / water(tw)[0] * 3600, tw1=tw, tw2=tw + Q / Cw, dp=dp / 1000, dpw=dpw / 1000, U=1 / R / o["A"], eps=e, ntu=N, cr=C, cp=cp, wall=tw + Q / Cw * (o["kind"] == "parallel") + (n - tw - Q / Cw * (o["kind"] == "parallel")) * (1 - sg))


def _check(r, gas):
    if r["tw2"] > 90:
        raise NotRated(f"冷却水の出口が {r['tw2']:.0f} ℃ になり、沸騰に近いので計算の範囲の外です。水量を増やしてください")
    if r["dp"] / 1000 > .1 * r["p"]:
        raise NotRated(f"ガスの圧力損失が {r['dp']:.0f} kPa で入口圧力の 1 割を超え、密度を一定とした計算の範囲の外です。大きい機器にしてください")
    gprops(gas, min(r["wall"], r["T2"]), r["p"])                          # 壁の温度で凝縮しないか
    return r


@functools.lru_cache(4096)
def _rate(t, js, gas, m, T, p, mw, rev, target):
    v = json.loads(js)
    if m <= 0:
        raise NotRated("ガスの流れがありません")
    tw = v["cwt"]
    if T <= tw + 1:
        raise NotRated(f"ガスの入口温度 {T:.0f} ℃ が冷却水の入口温度 {tw:.0f} ℃ 以下で、冷却器として働きません")
    top = V_MAX * _area(t, v) * water(tw)[0]
    mode = "given"
    if mw is None and v["cwq"] > 0:
        mw = v["cwq"] / 3600 * water(tw)[0]
    if mw is None:                                                       # 水の温度上昇が決めた値になる水量
        mode = "auto"
        if T < tw + RISE + 2:
            raise NotRated(f"ガスの入口温度が {T:.0f} ℃ と低く、冷却水の温度上昇 {RISE:g} K の水量を決められません。冷却水量を入力してください")
        f = lambda x: (lambda r: r["tw2"] - tw - RISE)(_solve(t, v, gas, m, T, p, math.exp(x), rev))
        a = math.log(m * cp_mean(gas, T, tw, p) / 4180 * .02)
        b = math.log(m * cp_mean(gas, T, tw, p) * (T - tw) / 4180 / RISE * 1.001)
        try:
            mw = math.exp(brentq(f, a, b, xtol=1e-7))
        except NotRated:
            raise
        except ValueError:
            raise NotRated("冷却水の温度上昇を満たす水量が見つかりません。冷却水量を入力してください")
    r = _check(_solve(t, v, gas, m, T, p, mw, rev), gas)
    r["mode"] = mode
    if target is not None and T > target:                                # 目標の出口温度に必要な水量
        z = _solve(t, v, gas, m, T, p, top, rev)["T2"]
        need = None
        if z <= target:
            lo = m * cp_mean(gas, T, target, p) * (T - target) / 4180 / max(T - tw, 1) * .5
            g = lambda x: _solve(t, v, gas, m, T, p, math.exp(x), rev)["T2"] - target
            need = lo if g(math.log(lo)) <= 0 else math.exp(brentq(g, math.log(lo), math.log(top), xtol=1e-6))
        r.update(target=target, need=None if need is None else need / water(tw)[0] * 3600, best=z)
    r["note"] = _notes(r, gas)
    return r


def _area(t, v):
    """水の流れる断面積 m²"""
    if t == "utube":
        return v["nt"] * math.pi / 4 * ((v["do"] - 2 * v["tw"]) / 1000) ** 2
    n = int(v["n"])
    return (n - n // 2) * (v["W"] - 24) / v["pf"] * (v["pf"] - v["tf"]) * (v["hf"] - v["tf"]) * 1e-6


def _notes(r, gas):
    out = []
    if r["vw"] > V_MAX:
        out.append(f"冷却水の流速 {r['vw']:.1f} m/s が速く、壊食のおそれがあります（目安 {V_MAX:g} m/s まで）")
    elif r["kind"] == "1-2" and r["vw"] < V_LOW:
        out.append(f"冷却水の流速 {r['vw']:.2f} m/s が遅く、管の中が汚れやすくなります（目安 {V_LOW:g} m/s 以上）")
    if gas == "Air":
        out.append("空気に含まれる水蒸気の凝縮（潜熱とドレン）は含めていません")
    if r["kind"] != "1-2" and r["eps"] > .95:
        out.append("有効度が 0.95 を超えています。実機では流れの偏りで、これより下がることがあります")
    if r["kind"] == "parallel":
        out.append("ガスが S2 から入る向きなので、水と同じ向きに流れます。S1 から入れると、よく冷えます")
    return out


def rate(t, v, gas, m, T, p, mw=None, rev=False, target=None):
    """能力。t: 型、v: 寸法、m: ガス kg/s、T: 入口 ℃、p: 入口 MPa abs、mw: 水 kg/s（None は部品の寸法欄の水量）、
    rev: ガスが S2 から入る、target: 冷やしたい温度 ℃（要る水量を求める）。戻り: dict。計算できない時は NotRated"""
    if t not in TYPES:
        raise NotRated("能力の計算式がありません")
    if gas not in G.GASES:
        raise NotRated("ガスの種類が分かりません")
    return dict(_rate(t, json.dumps(v, sort_keys=True, default=float), gas, float(m), float(T), float(p), None if mw is None else float(mw), bool(rev), target))


METHOD = {"utube": "有効度-NTU 法（胴 1・管 2 パス）。胴側は Bell-Delaware 法、管内は Gnielinski の式。管は 1.25 倍ピッチの正三角配列、鋼管 45 W/mK、汚れ係数は両側とも 0.00018 m²K/W、シールストリップなしと仮定",
          "pfhx": "有効度-NTU 法。フィンの中は矩形流路の層流の解と Gnielinski の式（ガス側をセレートにした時は Manglik-Bergles の式）。水側はプレーン。層はガスと水で半分ずつ、アルミ 160 W/mK、水側の汚れ係数 0.00009 m²K/W と仮定。流れの偏りと分配部の損失は含まない"}


def text(r):
    """結果の説明 1 段落"""
    s = f"ガス {r['T1']:.0f} → {r['T2']:.1f} ℃、交換熱量 {r['Q']:.1f} kW。冷却水 {r['qw']:.1f} m³/h（{r['tw1']:.0f} → {r['tw2']:.1f} ℃" + ("、温度上昇を決めて求めた水量）" if r["mode"] == "auto" else "、入力した水量）")
    s += f"。圧力損失はガス側 {r['dp']:.2f} kPa、水側 {r['dpw']:.2f} kPa。総括伝熱係数 {r['U']:.0f} W/m²K、伝熱面積 {r['A']:.1f} m²、有効度 {r['eps']:.2f}"
    return s


def advice(r):
    """目標の温度に届かない時の直し方"""
    if r.get("target") is None or r["T2"] <= r["target"] + .05:
        return ""
    if r.get("need"):
        return f"冷却水量を {r['need']:.1f} m³/h 以上にすると、{r['target']:g} ℃ まで冷えます"
    return f"水量を増やしても {r['best']:.1f} ℃ までしか冷えません。伝熱面積を増やしてください"
