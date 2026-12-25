"""検証の条件（保温・内容物・支持の効き方）と、保温と内容物の質量・重心。
初めの値では何も加えない（保温なし、支持は U ボルトで上下とも止まる）ので、検証の結果は条件を足す前と同じになる"""
from __future__ import annotations
import math
import numpy as np
from ..core import REGISTRY
from ..standards import PIPE
from .shape import inertia
from .state import of_body

PI = math.pi
# 条件: (名称, 単位, 初めの値, 下限, 上限)
COND = {"ins": ("保温の重さを入れる（0=入れない、1=入れる）", "", 0, 0, 1), "t": ("保温の厚さ", "mm", 50.0, 5, 300), "rho": ("保温材の密度", "kg/m³", 120.0, 10, 500), "clad": ("外装板の質量", "kg/m²", 3.2, 0, 20),
        "tmin": ("保温する温度（この温度以上）", "℃", 60.0, 0, 500), "lvl": ("液面計の無い容器の液位（胴の高さに対する比）", "", .3, 0, 1),
        "sup": ("支持は載せるだけ（0=U ボルトで上下とも止める、1=載せるだけ）", "", 0, 0, 1), "mu": ("支持の摩擦係数（載せるだけの時）", "", .3, 0, 1)}
SHELL = ("vessel", "hvessel", "bottle", "hx", "utube")
SKIP = "圧縮機・電動機・ポンプの中の油と冷却水、管束の汚れは含めていません"


def cond(c=None):
    """既定値を補った条件"""
    return {k: q[2] for k, q in COND.items()} | {k: v for k, v in (c or {}).items() if k in COND}


def clean(c):
    """画面から来た条件を検査する。初めの値と同じ物は省く（省いた時は、条件を足す前の版と同じ印になる）"""
    out = {}
    for k, x in (c or {}).items():
        if k not in COND:
            raise ValueError("検証の条件が不明です")
        nm, _, d, lo, hi = COND[k]
        try:
            x = float(x)
        except (TypeError, ValueError):
            raise ValueError(f"{nm}: 数値を入力してください")
        if not lo <= x <= hi:
            raise ValueError(f"{nm}は {lo:g}〜{hi:g} の範囲で入力してください")
        if x != d:
            out[k] = x
    return out


# ---- 保温 ----
def sleeve(od, c):
    """管 1 m あたりの保温の質量 kg/m（保温材 + 外装板）"""
    D = od + 2 * c["t"]
    return PI / 4 * (D ** 2 - od ** 2) * 1e-6 * c["rho"] + PI * D * 1e-3 * c["clad"]


def _head(Do, c):
    """2:1 半だ円鏡板 1 枚分（表面積 1.084 D²。保温材は内外の面の平均で数える）"""
    D = Do + 2 * c["t"]
    return 1.084 * 1e-6 * ((Do ** 2 + D ** 2) / 2 * c["t"] * 1e-3 * c["rho"] + D ** 2 * c["clad"])


def insulation(t, v, c):
    """部品 1 個の保温 (質量 kg, 重心（部品座標）)。保温しない型は None"""
    if t in ("line", "pipe"):
        from .catalog import body
        dn = int(v["dn"])
        od, a, b = PIPE[dn]
        L = body(t, v).vol / (PI / 4 * ((od - 2 * (a if v["sch"] == 40 else b)) / 1000) ** 2)
        return sleeve(od, c) * L, inertia(t, v)[1]
    if t == "tee":
        return sleeve(PIPE[int(v["dn"])][0], c) * v["L"] / 1000 + sleeve(PIPE[int(v["dn2"])][0], c) * (v["h"] - PIPE[int(v["dn"])][0] / 2) / 1000, inertia(t, v)[1]
    if t == "valve":                                                     # 弁箱を、同じ呼び径の管とみなす（ふた・ハンドルは出しておく）
        from ..parts.piping import Valve
        return sleeve(PIPE[int(v["dn"])][0], c) * Valve.ff(v) / 1000, inertia(t, v)[1]
    if t == "vessel":
        Do = v["Di"] + 2 * v["t"]
        return sleeve(Do, c) * v["TL"] / 1000 + 2 * _head(v["Di"] + 2 * v["th"], c), (0.0, 0.0, v["TL"] / 2)
    if t == "hvessel":
        return sleeve(v["Di"] + 2 * v["t"], c) * v["TL"] / 1000 + 2 * _head(v["Di"] + 2 * v["th"], c), (0.0, 0.0, v["hs"])
    if t == "bottle":
        return sleeve(v["Di"] + 2 * v["t"], c) * v["TL"] / 1000 + 2 * _head(v["Di"] + 2 * v["t"], c), (0.0, 0.0, REGISTRY[t].zc(v))
    if t == "hx":                                                        # 胴だけ。水室は保守で開けるので巻かない
        return sleeve(v["Di"] + 2 * v["t"], c) * v["L"] / 1000, (0.0, 0.0, v["L"] / 2)
    if t == "utube":
        g = REGISTRY[t].geo(v)
        return sleeve(v["Di"] + 2 * v["t"], c) * g["L1"] / 1000 + _head(v["Di"] + 2 * v["t"], c), ((g["xs"] + g["xe"]) / 2, 0.0, v["hs"])
    return None


def lagged(net, st, i, c):
    """保温する部品か。True / False / None（温度が決まらない）"""
    if not c["ins"] or net.types.get(i) not in ("line", "pipe", "tee", "valve", *SHELL):
        return False
    s = of_body(st, net, i)
    return None if s is None else s.T >= c["tmin"]


# ---- 内容物 ----
def upright(D, z):
    """立形容器（2:1 半だ円の底）に、胴の下端から高さ z まで入れた液 (体積 m³, 胴の下端からの重心高さ mm)"""
    a, b = PI / 4 * D ** 2 * z, PI / 24 * D ** 3
    return (a + b) * 1e-9, (a * z / 2 - b * 3 / 32 * D) / (a + b)


def lying(D, TL, h):
    """横形容器（両端 2:1 半だ円）に、底から高さ h まで入れた液 (体積 m³, 軸心からの重心高さ mm)"""
    r, z = D / 2, min(max(h, 0.0), D) - D / 2
    s = math.sqrt(max(r * r - z * z, 0))
    A = r * r * math.acos(min(max(-z / r, -1), 1)) + z * s               # 円の下側の弓形
    M = -2 / 3 * s ** 3                                                  # 弓形の 1 次モーメント（軸心まわり）
    f = lambda q: PI * D / 4 * r * (q - q ** 3 / 3 / r ** 2)
    g = lambda q: PI * D / 4 * r * (q ** 2 / 2 - q ** 4 / 4 / r ** 2)
    V = A * TL + f(z) - f(-r)
    return V * 1e-9, (M * TL + g(z) - g(-r)) / V if V > 1e-6 else -r


def contents(net, V, st, i, gas, c):
    """部品 1 個の内容物 [(質量 kg, 重心（部品座標）, 流体, 説明)]。決まらない時は None。数えない部品は []"""
    b, t, v = net.bodies[i], net.types[i], V[i]
    if b.role in ("compressor", "motor", "pump", "inst") or not b.vol and not b.vol2:
        return []
    s = of_body(st, net, i)
    if s is None:
        return None
    g0 = lambda: tuple(inertia(t, v)[1])
    if b.role == "cooler":
        out = []
        S = [st[(i, k)] for k in ("S1", "S2") if (i, k) in st]
        W = [st[(i, k)] for k in ("T1", "T2") if (i, k) in st]
        if not S or not W:
            return None
        c0 = (0.0, 0.0, v["L"] / 2) if t == "hx" else g0()
        out.append((sum(q.rho(gas) for q in S) / len(S) * b.vol, c0, S[0].fluid, "胴側" if t != "pfhx" else "ガス側"))
        out.append((sum(q.rho(gas) for q in W) / len(W) * b.vol2, c0, W[0].fluid, "管側" if t != "pfhx" else "水側"))
        return out
    if t in ("vessel", "hvessel", "bottle"):
        L = next((st[(i, k.key)] for k in b.ports if k.use == "liq" and (i, k.key) in st and st[(i, k.key)].fluid != "ガス"), None)
        G = next((q for (a, _), q in st.items() if a == i and q.fluid == "ガス"), None)
        ax = (0.0, 0.0, v["TL"] / 2) if t == "vessel" else (0.0, 0.0, v["hs"] if t == "hvessel" else REGISTRY[t].zc(v))
        out, vl = [], 0.0
        if L:
            lg = v.get("lg") == "あり"
            if t == "vessel":
                h = min(v["z5"] + v["c5"] / 2 if lg else c["lvl"] * v["TL"], v["TL"])
                vl, z = upright(v["Di"], h)
                p = (0.0, 0.0, z)
            else:
                h = v["Di"] / 2 if lg else c["lvl"] * v["Di"]
                vl, z = lying(v["Di"], v["TL"], h)
                p = (0.0, 0.0, v["hs"] + z)
            out.append((L.rho(gas) * vl, p, L.fluid, f"液位 {h:.0f} mm（{'液面計の中央' if lg else '仮定'}）"))
        if G:                                                            # 液の上のガスの重心は、残りの体積から求める
            w = max(b.vol - vl, 0)
            q = tuple((a * b.vol - (out[0][1][k] * vl if out else 0)) / w if w > 1e-9 else a for k, a in enumerate(ax))
            out.append((G.rho(gas) * w, q, G.fluid, ""))
        return out
    return [(s.rho(gas) * b.vol, g0(), s.fluid, "")]


def tally(U, V, pl, net, st, gas, c, skip=()):
    """保温と内容物の合計。戻り: dict(ins=(kg, 1 次モーメント), con=(…), liq=液だけの kg, items=[...], unknown=[iid])"""
    from ..parts.unit import world
    A = dict(ins=[0.0, np.zeros(3)], con=[0.0, np.zeros(3)], liq=0.0, items=[], unknown=[], cold=[])
    for i in net.bodies:
        if i in skip:
            continue
        k = lagged(net, st, i, c)
        if k:
            m, p = insulation(net.types[i], V[i], c)
            A["ins"][0] += m
            A["ins"][1] += m * world(pl[i], p)
            A["items"].append(dict(iid=i, what="保温", m=m))
        elif k is None:
            A["cold"].append(i)
        q = contents(net, V, st, i, gas, c)
        if q is None:
            A["unknown"].append(i)
            continue
        for m, p, fl, note in q:
            A["con"][0] += m
            A["con"][1] += m * world(pl[i], p)
            if fl != "ガス":
                A["liq"] += m
            if m > .05:
                A["items"].append(dict(iid=i, what=fl, m=m, note=note))
    return A


__all__ = ["COND", "clean", "cond", "contents", "insulation", "sleeve", "tally"]
