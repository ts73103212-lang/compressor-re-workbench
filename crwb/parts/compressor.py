"""圧縮機本体の外形の型: 増速機一体型の多段ターボ、片持ち 1 軸ターボ、竪型レシプロ。
外形・口の位置・質量の目安だけを表す。寸法は一般的な比率から決めた仮定値で、特定の製品の寸法ではない。
機種（unit.py）の圧縮機本体に使った時だけ、stage_dims の寸法で性能を計算する。
座標は 3 つとも、据付面の中央が原点、X が駆動軸の方向（軸端は -X 側）、Z が上"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import DN, PIPE, flange
from ..draw.view import lin, note, three_views
from .static import _Aux

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
UP, SIDE, DOWN = "上向き", "横向き", "下向き"
SWEEP = .93               # 渦室の巻き終わり（1 周に対する割合）
R0 = .08                  # 巻き始めの断面積の割合（巻き終わりを 1 とする）
OFS = .6                  # 断面の中心を、巻き込みの内径から外へずらす量（断面半径に対する割合）
NDN = tuple(d for d in DN if 25 <= d <= 600)
DDN = tuple(d for d in DN if 25 <= d <= 400)                             # 20K の寸法表がある範囲


# ---- 渦形ケーシング ----
def scroll_r(rv, f):
    """巻き終わりを 0、巻き始めを 1 とする位置 f での断面の半径。断面積が角度に比例して減る"""
    return rv * math.sqrt(R0 + (1 - R0) * (1 - f))


def scroll(o, n, e, u, ri, rv, N=16):
    """渦室の外形（中実）。o: 軸心と渦室中央面の交点、n: 軸方向、e: 吐出の向き、u: 軸心から巻き終わりへの向き、ri: 巻き込みの内径の半径、rv: 巻き終わりの断面の半径。
    断面をすべて「軸を含む面」に置くので、体積は ∫（断面積×中心の半径）dφ に一致する（scroll_volume）"""
    o, n, e, u = (np.array(k, float) for k in (o, n, e, u))
    W = []
    for i in range(N + 1):
        f = i / N
        a, r = 2 * math.pi * SWEEP * f, scroll_r(rv, f)
        p = o + (ri + OFS * r) * (u * math.cos(a) - e * math.sin(a))
        t = e * math.cos(a) + u * math.sin(a)
        W.append(cq.Wire.makeCircle(r, cq.Vector(*p), cq.Vector(*t)))
    s = cq.Solid.makeLoft(W, False)
    if s.Volume() < 0:
        s = cq.Solid(s.wrapped.Reversed())
    return s


def scroll_volume(ri, rv):
    """渦室の外形の体積の理論値（一般化したパップスの定理）"""
    f = np.linspace(0, 1, 2001)
    r = rv * np.sqrt(R0 + (1 - R0) * (1 - f))
    y = math.pi * r ** 2 * (ri + OFS * r)
    return float(((y[1:] + y[:-1]) / 2).sum() / 2000 * 2 * math.pi * SWEEP)


def _rev(o, n, pts):
    """軸を通る半断面 [(軸方向, 半径)] を、点 o・向き n の軸まわりに回した立体"""
    pl = cq.Plane(origin=tuple(map(float, o)), xDir=tuple(map(float, _perp3(n))), normal=tuple(map(float, n)))
    w = cq.Workplane("XZ").polyline([(r, a) for a, r in pts]).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()
    return w.moved(pl.location)


def _perp3(d):
    return (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0)


def _val(q):
    return q.val() if isinstance(q, cq.Workplane) else q


def _fuse(S, cut=()):
    """まとめて一体化し、穴を引く。1 個のつながった立体にならない時は理由を示して断る"""
    S = [_val(q) for q in S]
    s = S[0].fuse(*S[1:])
    if cut:
        s = s.cut(*[_val(q) for q in cut])
    L = s.Solids()
    if len(L) != 1 or not L[0].isValid():
        raise ValueError("この寸法の組合せでは、つながった 1 個の形になりません。寸法を少し変えてください")
    return cq.Workplane("XY").add(L[0])


def _bolts(o, n, pcd, k, d, h, ph=.5):
    """軸 n まわりに並べたボルト頭（六角は円柱で代える）"""
    n = np.array(n, float)
    a = np.array(_perp3(n), float)
    b = np.cross(n, a)
    return [cyl_dir(d / 2, h, tuple(np.array(o, float) + pcd / 2 * (a * math.cos(q) + b * math.sin(q))), tuple(n)) for q in (2 * math.pi * (i + ph) / k for i in range(int(k)))]


class _Stage:
    """羽根車 1 段分の外形: 背面の円筒・渦室・吸込口・吐出口。D2: 羽根車の外径（寸法の基準）"""

    def __init__(s, o, n, e, u, D2, dns, dnd, Lin, Ld):
        s.n, s.e, s.u = (np.array(k, float) for k in (n, e, u))
        s.D2, s.dns, s.dnd = D2, int(dns), int(dnd)
        s.o = np.array(o, float)                                         # 取付面と軸の交点
        s.ri, s.rv = ri_of(D2), rv_of(dnd)
        s.off = s.rv + 25                                                # 取付面から渦室中央面まで
        s.c = s.o + s.n * s.off
        s.rc = s.ri + OFS * s.rv
        s.Ls, s.Ld = s.off + Lin, Ld

    @property
    def outer(s):
        """軸心から渦室の外側までの最大の距離"""
        return s.rc + s.rv

    @property
    def inboard(s):
        """軸心から、巻き終わりと反対の側へ渦室が張り出す距離"""
        f = np.linspace(0, 1, 361)
        r, a = s.rv * np.sqrt(R0 + (1 - R0) * (1 - f)), 2 * math.pi * SWEEP * f
        return float((-(s.ri + OFS * r + r) * np.cos(a)).max())

    def port(s, k):
        p, d = (s.o + s.n * s.Ls, s.n) if k == "suc" else (s.c + s.u * s.rc + s.e * s.Ld, s.e)
        return tuple(map(float, p)), tuple(float(q) + 0.0 for q in d)

    def solids(s, vane=False):
        ri, rv, L = s.ri, s.rv, s.off
        rs = PIPE[s.dns][0] / 2
        a1 = L + .42 * rv                                                # 前面板の面
        a2 = a1 + max(.32 * s.D2, .5 * rs)                               # シュラウド部の終わり
        a3 = s.Ls - 40
        a2 = min(a2, a3 - 5)
        rk = max(rs * 1.12, rs + 8)
        P = [(-3, 0), (-3, .72 * ri), (L - .42 * rv, .72 * ri), (L - .42 * rv, ri), (a1, ri), (a1, max(.8 * ri, rk + 6)), (a2, rk), (a3, rk), (a3, 0)]
        out = [scroll(s.c, s.n, s.e, s.u, ri, rv), _rev(s.o, s.n, P)]
        k = 8 if s.D2 < 300 else 12
        out += _bolts(s.o + s.n * (a1 - 2), s.n, 1.86 * ri, k, max(12, ri * .07), 2 + max(9, ri * .05))
        cut = []
        q = s.o + s.n * (a3 - 25)
        b, h = nozzle(tuple(q), tuple(s.n), s.Ls - a3 + 25, s.dns, "10K")
        out.append(b)
        cut.append(h)
        if vane:                                                         # 入口案内羽根（流量調整）の輪と操作レバー
            m = (a2 + a3) / 2
            w = min(46.0, (a3 - a2) * .6)
            v = np.cross(s.n, (0, 0, 1.0))
            out += [cyl_dir(rk + 26, w, tuple(s.o + s.n * (m - w / 2)), tuple(s.n)), cyl_dir(max(9, rk * .09), rk + 110, tuple(s.o + s.n * m), tuple(-v * np.sign(v @ s.u or 1)))]
        q = s.c + s.u * s.rc - s.e * .3 * rv
        b, h = nozzle(tuple(q), tuple(s.e), s.Ld + .3 * rv, s.dnd, "20K")
        return out + [b], cut + [h]


def ri_of(D2):
    """渦室の巻き込みの内径の半径。羽根車の外径の 1.6 倍を直径とする（羽根なしディフューザの代表比率）"""
    return .8 * D2


def rv_of(dnd):
    od = PIPE[int(dnd)][0]
    return od / 2 + max(6.0, .04 * od)


def _dn(key, label, d, ch, group):
    return P(key, label, d, ch[0], ch[-1], "A", group, kind="choice", choices=ch)


def _foot(bx, by, t, holes, d=22.0):
    w = box(bx, by, t)
    return w.cut(cq.Workplane("XY").add(cq.Compound.makeCompound([cq.Solid.makeCylinder(d / 2, t + 4, cq.Vector(x, y, -2)) for x, y in holes])))


# ---- 性能計算に渡す寸法 ----
# 外形から決まらない寸法は、部品の「性能」の欄の比率と、次の代表比率から決める（どれも仮定値）
D3_D2 = 1.6               # ディフューザ出口径 / 羽根車の外径（ri_of と同じ）
HUB = .45                 # 入口ハブ径 / 入口シュラウド径
LZ = .27                  # 羽根の軸方向長さ / 羽根車の外径
TB = .0125                # 羽根厚 / 羽根車の外径
B3 = 1.05                 # ディフューザ幅 / 出口幅
ONLY = "この部品を、機種の圧縮機本体として選んだ時だけ使う。外形には表れないので、銘板か図面で確かめる"


def _ratio(key, label, d, lo, hi, group="性能"):
    return P(key, label, d, lo, hi, "-", group, tip="仮定の比率。" + ONLY)


def _blade(v, i, g):
    """羽根車と渦室の寸法（既存の部品 impeller・volute と同じ項目名）。i: 段の番号（単段は空）、g: _Stage"""
    D, D1 = g.D2, g.D2 * v[f"D1r{i}"]
    b2 = D * v[f"b2r{i}"]
    od, t, _ = PIPE[g.dnd]
    return (dict(D2=D, b2=b2, D1s=D1, D1h=HUB * D1, Lz=max(LZ * D, 1.5 * b2), beta1=v[f"beta1{i}"], beta2=v["beta2"], Z=v["Z"], tb=TB * D, cover="なし"),
            dict(D3=D3_D2 * D, b3=B3 * b2, dv=od - 2 * t, dns=g.dns, dnd=g.dnd))


def stage_dims(v):
    """性能計算に使う各段の寸法。ターボは [(羽根車, 渦室)]、往復は [dict(cyl, rod, crank, conrod)]。圧縮機本体の部品でなければ空"""
    if "Tg" in v:
        out = []
        for i, g in enumerate(GearedTurbo.stages(v), 1):
            a, b = _blade(v, i, g)
            out.append((dict(a, shaft=(i - 1) // 2, rr=1.0 if i <= 2 else v["nr"]), b))
        return out
    if "Hf" in v:
        S = v["Hc"] * v["Sr"]
        return [dict(cyl=dict(B=v[f"B{i}"], dns=int(v[f"dns{i}"]), dnd=int(v[f"dnd{i}"])), rod=dict(d=v["Dg"] * v["dr"]), crank=dict(S=S), conrod=dict(L=S * v["lr"])) for i in range(1, int(v["n"]) + 1)]
    return [_blade(v, "", OverhungTurbo.stage(v))] if "Lb" in v else []


NOTES = ("外形は概略。メーカー外形図で確認のこと", "据付後に軸継手の心出しを行うこと")
NOZ = "圧縮機の口の許容荷重は製造者が決めるため、一般の目安では判定できません"


class _Machine(_Aux):
    category, material = "圧縮機の外形", "FC250"
    deps = ("static",)
    note_lines = NOTES
    nozzle_na = NOZ
    poly = True

    @classmethod
    def ports(cls, v):
        """[(口, 位置, 向き, 呼び径, 圧力クラス, 用途)]"""
        raise NotImplementedError


@register
class GearedTurbo(_Machine):
    """大歯車の左右に小歯車軸を置き、その両端に羽根車を付ける形。1・2 段が -Y 側、3・4 段が +Y 側。奇数段は +X 側、偶数段は -X 側（軸端の側）"""
    type, name, color = "igturbo", "増速機一体型 多段ターボ圧縮機", "#6f93b3"
    params = (P("n", "段数", 4, 2, 4, "段", kind="int", snap="int"), P("hc", "軸心高さ(底面から)", 760.0, 250, 2500), P("e", "大歯車軸〜小歯車軸の距離", 530.0, 180, 1800), P("Tg", "増速機ケーシングの厚さ(軸方向)", 520.0, 180, 1800), P("ds", "軸端径", 90.0, 20, 350), P("ls", "軸端長さ", 170.0, 30, 600),
              P("Lin", "渦室中央〜吸込口の面", 330.0, 120, 1200, group="口"), P("Ld", "段の軸心〜吐出口の面", 640.0, 150, 2500, group="口"), P("dir", "吐出口の向き", UP, kind="choice", choices=(UP, DOWN), group="口"),
              *(q for i, (D, a, b) in enumerate(((420.0, 300, 250), (360.0, 250, 200), (270.0, 200, 150), (230.0, 150, 100)), 1) for q in (P(f"D{i}", f"{i}段 羽根車の外径", D, 80, 1200, group=f"{i}段"), _dn(f"dns{i}", f"{i}段 吸込口 呼び径", a, NDN, f"{i}段"), _dn(f"dnd{i}", f"{i}段 吐出口 呼び径", b, DDN, f"{i}段"))),
              *(q for i, b in enumerate((.055, .042, .040, .032), 1) for q in (_ratio(f"b2r{i}", f"{i}段 出口幅 / 外径", b, .01, .15), _ratio(f"D1r{i}", f"{i}段 入口シュラウド径 / 外径", (.53, .47, .48, .44)[i - 1], .25, .75), P(f"beta1{i}", f"{i}段 入口羽根角", 54.0, 20, 75, "°", "性能", tip="軸方向からの角度（平均径）。仮定値。" + ONLY))),
              P("beta2", "出口後退角", 35.0, 0, 65, "°", "性能", tip="半径方向からの角度。仮定値。" + ONLY), P("Z", "羽根枚数", 17, 7, 30, "枚", "性能", kind="int", snap="int", tip="仮定値。" + ONLY), _ratio("nr", "3・4段の軸 / 1・2段の軸の回転数", 1.5, .5, 4))
    nocalc = "外形と質量の目安だけを表す簡略形状です。羽根車とケーシングの強度・歯車・軸の振動は計算していません。性能は、この圧縮機を機種として選んだ時だけ計算します。"

    @classmethod
    def stages(cls, v):
        out = []
        for i in range(1, int(v["n"]) + 1):
            sx, sy = 1 if i % 2 else -1, -1 if i <= 2 else 1
            out.append(_Stage((sx * (v["Tg"] / 2 + 34), sy * v["e"], v["hc"]), (sx, 0, 0), (0, 0, 1 if v["dir"] == UP else -1), (0, sy, 0), v[f"D{i}"], v[f"dns{i}"], v[f"dnd{i}"], v["Lin"], v["Ld"]))
        return out

    @classmethod
    def ports(cls, v):
        out = []
        for i, s in enumerate(cls.stages(v), 1):
            out += [(f"suc{i}", *s.port("suc"), s.dns, "10K", "suc"), (f"dis{i}", *s.port("dis"), s.dnd, "20K", "dis")]
        return out

    @classmethod
    def geo(cls, v):
        e = v["e"]
        return dict(hw=1.28 * e, Ru=.86 * e + 55, rb=.2 * e)              # 半幅、上半分の高さ、軸受台の半径

    @classmethod
    def check(cls, v):
        S = cls.stages(v)
        for i, s in enumerate(S, 1):
            if v["Lin"] < .42 * s.rv + max(.32 * s.D2, .25 * PIPE[s.dns][0]) + 45:
                raise ValueError(f"「渦室中央〜吸込口の面」が短すぎます（{i}段には {.42 * s.rv + max(.32 * s.D2, .25 * PIPE[s.dns][0]) + 45:.0f} mm 以上）")
            if PIPE[s.dns][0] * .56 + 14 > .8 * s.ri or PIPE[s.dnd][0] > 1.0 * s.D2:
                raise ValueError(f"{i}段の口の呼び径が、羽根車の外径に対して大きすぎます")
            if v["Ld"] < s.rv * 1.2 + 60:
                raise ValueError(f"「段の軸心〜吐出口の面」が短すぎます（{i}段には {s.rv * 1.2 + 60:.0f} mm 以上）")
            if s.outer + 20 > v["hc"] or v["dir"] == DOWN and v["Ld"] + 20 > v["hc"]:
                raise ValueError(f"{i}段の渦室か吐出口が据付面に当たります。軸心高さを {max(s.outer, v['Ld'] if v['dir'] == DOWN else 0) + 20:.0f} mm 以上にしてください")
        for a, b in ((0, 2), (1, 3)):
            if len(S) > b and (S[a].inboard + S[b].inboard) + 20 > 2 * v["e"]:
                raise ValueError(f"{a + 1}段と {b + 1}段の渦室が重なります。大歯車軸〜小歯車軸の距離を {(S[a].inboard + S[b].inboard) / 2 + 10:.0f} mm 以上にしてください")
        if len(S) > 1 and max(s.inboard for s in S[1::2]) + v["ds"] * .9 + 20 > v["e"]:
            raise ValueError("軸端の側の渦室が駆動軸に当たります。大歯車軸〜小歯車軸の距離を大きくしてください")

    @classmethod
    def build(cls, v):
        hc, e, T, g = v["hc"], v["e"], v["Tg"], cls.geo(v)
        hw, Ru, rb = g["hw"], g["Ru"], g["rb"]
        pl = cq.Plane(origin=(-T / 2, 0, hc), xDir=Y, normal=X)
        up = cq.Workplane(pl).polyline([(-hw, -5), (hw, -5), (hw, .38 * Ru), (.52 * hw, Ru), (-.52 * hw, Ru), (-hw, .38 * Ru)]).close().extrude(T)
        S = [box(T, 2 * hw, hc - 20, z=20), up, box(T + 56, 2 * hw + 70, 56, z=hc - 28)]
        hx, hy = T / 2 + 32, hw + 38
        S.append(_foot(T + 130, 2 * hw + 140, 34, [(sx * hx, k * hy) for sx in (-1, 1) for k in (-.93, -.31, .31, .93)] + [(0, s * (hw + 38)) for s in (-1, 1)]))
        for sx in (-1, 1):                                               # 側面の補強リブ（渦室の取付座を避けて置く）
            for k in (-.42, .42):
                S.append(box(24, 22, hc - 50, x=sx * (T / 2 + 10), y=k * e, z=30))
        for sy in (-1, 1):
            for k in (-.3, .3):
                S.append(box(22, 30, hc - 50, x=k * T, y=sy * (hw + 13), z=30))
        k = max(3, int(T // 130))
        for i in range(k):                                               # 上下の合わせ面のボルト
            for sy in (-1, 1):
                S.append(cyl(13, 24, hc + 27, x=T * ((i + .5) / k - .5), y=sy * (hw + 17)))
        S += [box(T * .5, .5 * hw, 22, z=hc + Ru - 2), cyl(.05 * hw, 90, hc + Ru + 10, x=T * .12, y=.12 * hw)]      # 点検ふた、空気抜き
        for i in (-1, 1):
            for j in (-1, 1):
                S.append(cyl(7, 12, hc + Ru + 18, x=i * T * .21, y=j * .21 * hw))
        # 大歯車の軸受台と軸端
        S += [cyl_dir(rb, T + 150, (-T / 2 - 75, 0, hc), X), cyl_dir(rb * 1.3, T + 90, (-T / 2 - 45, 0, hc), X)]
        S += _bolts((T / 2 + 43, 0, hc), X, 2.32 * rb, 8, max(10, .12 * rb), 14) + _bolts((-T / 2 - 43, 0, hc), (-1, 0, 0), 2.32 * rb, 8, max(10, .12 * rb), 14)
        x0 = -T / 2 - 75
        S.append(cyl_dir(v["ds"] / 2, v["ls"] + 5, (x0 + 5, 0, hc), (-1, 0, 0)))
        cut = [box(v["ls"] * .8, v["ds"] * .25, v["ds"], x=x0 - v["ls"] * .58, z=hc + v["ds"] * .38)]
        L = cls.stages(v)
        n = int(v["n"])
        for i in range(1, 5):                                            # 小歯車軸の軸受台（使わない端はふた）
            sx, sy = 1 if i % 2 else -1, -1 if i <= 2 else 1
            r = (.72 * L[i - 1].ri + 16) if i <= n else .16 * e
            S.append(cyl_dir(min(r, .62 * e), 36 + (0 if i <= n else 16), (sx * (T / 2 - 2), sy * e, hc), (sx, 0, 0)))
        for i, s in enumerate(L):
            a, b = s.solids(vane=i == 0)
            S += a
            cut += b
        return _fuse(S, cut)

    @classmethod
    def mass_factor(cls, v):
        """中実の外形に対する質量の割合。増速機ケーシング（歯車・軸を含む）0.45 と、中空の渦室 0.3 前後の間の代表値（仮定）"""
        return .40

    @classmethod
    def shaft(cls, v):
        return -v["Tg"] / 2 - 75 - v["ls"], v["hc"]

    @classmethod
    def views(cls, v):
        e, hc, g, S = v["e"], v["hc"], cls.geo(v), cls.stages(v)
        xe = cls.shaft(v)[0]
        bb = build_shape(cls.type, v).BoundingBox()
        q = S[0].port("dis")[0]
        T = [note((s.port("suc")[0][0], s.o[1]), f"{i}段 {s.dns}A/{s.dnd}A", at=(s.port("suc")[0][0] + (1 if s.n[0] > 0 else -1) * .22 * (bb.xmax - bb.xmin), s.o[1] + np.sign(s.o[1]) * 1.0 * S[0].outer), key=f"D{i}") for i, s in enumerate(S, 1)]
        return three_views(bb, front=[lin((xe, 0), (xe, hc), "hc", side="left"), lin((-v["Tg"] / 2, 0), (v["Tg"] / 2, 0), "Tg", side="bottom"), lin((S[0].c[0], 0), (S[0].port("suc")[0][0], 0), "Lin", side="bottom"), lin((xe, 0), (0, 0), None, side="bottom", level=2), lin((0, 0), (S[0].port("suc")[0][0], 0), None, side="bottom", level=2)],
                           top=T, side=[lin((-e, 0), (0, 0), "e", side="bottom"), lin((0, 0), (e, 0), "e", side="bottom"), lin((q[1], hc), (q[1], q[2]), "Ld", side="left", ref=bb.ymin)],
                           axis={"front": [((bb.xmin - 20, hc), (bb.xmax + 20, hc))], "top": [((bb.xmin - 20, s * e), (bb.xmax + 20, s * e)) for s in (-1, 0, 1)], "side": [((bb.ymin - 20, hc), (bb.ymax + 20, hc))] + [((s * e, hc - .5 * e), (s * e, hc + .5 * e)) for s in (-1, 0, 1)]})


@register
class OverhungTurbo(_Machine):
    """軸受箱から片側へ張り出した軸の先に、羽根車を 1 個付ける形。吸込口は +X を向く"""
    type, name, color = "ohturbo", "片持ち 1 軸ターボ圧縮機", "#7d9bb8"
    params = (P("hc", "軸心高さ(底面から)", 800.0, 200, 2500), P("D2", "羽根車の外径", 560.0, 100, 1600), P("Lb", "軸受箱の長さ", 620.0, 150, 2500), P("Db", "軸受箱の外径", 380.0, 90, 1500), P("ds", "軸端径", 85.0, 15, 350), P("ls", "軸端長さ", 160.0, 30, 600),
              _dn("dns", "吸込口 呼び径", 350, NDN, "口"), _dn("dnd", "吐出口 呼び径", 250, DDN, "口"), P("Lin", "渦室中央〜吸込口の面", 460.0, 120, 1500, group="口"), P("Ld", "軸心〜吐出口の面", 820.0, 150, 2500, group="口"), P("dir", "吐出口の向き", UP, kind="choice", choices=(UP, SIDE, DOWN), group="口"),
              _ratio("b2r", "出口幅 / 外径", .055, .01, .15), _ratio("D1r", "入口シュラウド径 / 外径", .52, .25, .75), P("beta1", "入口羽根角", 54.0, 20, 75, "°", "性能", tip="軸方向からの角度（平均径）。仮定値。" + ONLY),
              P("beta2", "出口後退角", 35.0, 0, 65, "°", "性能", tip="半径方向からの角度。仮定値。" + ONLY), P("Z", "羽根枚数", 17, 7, 30, "枚", "性能", kind="int", snap="int", tip="仮定値。" + ONLY))
    nocalc = "外形と質量の目安だけを表す簡略形状です。羽根車とケーシングの強度・片持ち軸の振動は計算していません。性能は、この圧縮機を機種として選んだ時だけ計算します。"

    @classmethod
    def stage(cls, v):
        e, u = {UP: ((0, 0, 1), (0, -1, 0)), SIDE: ((0, 1, 0), (0, 0, 1)), DOWN: ((0, 0, -1), (0, 1, 0))}[v["dir"]]
        return _Stage((v["Lb"] / 2, 0, v["hc"]), X, e, u, v["D2"], v["dns"], v["dnd"], v["Lin"], v["Ld"])

    @classmethod
    def ports(cls, v):
        s = cls.stage(v)
        return [("suc", *s.port("suc"), s.dns, "10K", "suc"), ("dis", *s.port("dis"), s.dnd, "20K", "dis")]

    @classmethod
    def check(cls, v):
        s = cls.stage(v)
        need = .42 * s.rv + max(.32 * s.D2, .25 * PIPE[s.dns][0]) + 45
        if v["Lin"] < need:
            raise ValueError(f"「渦室中央〜吸込口の面」が短すぎます（{need:.0f} mm 以上）")
        if PIPE[s.dns][0] * .56 + 14 > .8 * s.ri or PIPE[s.dnd][0] > s.D2:
            raise ValueError("口の呼び径が、羽根車の外径に対して大きすぎます")
        if v["Ld"] < s.rv * 1.2 + 60:
            raise ValueError(f"「軸心〜吐出口の面」が短すぎます（{s.rv * 1.2 + 60:.0f} mm 以上）")
        lo = max(s.outer, v["Ld"] if v["dir"] == DOWN else 0, .75 * v["Db"]) + 40
        if v["hc"] < lo:
            raise ValueError(f"渦室か吐出口が据付面に当たります。軸心高さを {lo:.0f} mm 以上にしてください")
        if v["Db"] > 1.9 * s.ri or v["ds"] > .45 * v["Db"]:
            raise ValueError("軸受箱の外径は、軸端径の 2.3 倍以上、羽根車の外径の 1.5 倍以下にしてください")

    @classmethod
    def build(cls, v):
        hc, L, D, s = v["hc"], v["Lb"], v["Db"], cls.stage(v)
        r, tb = D / 2, 32
        W = max(1.5 * D, 1.1 * s.ri)
        xs = -L * .05
        S, cut = s.solids(vane=True)
        P_ = [(-L / 2, 0), (-L / 2, .62 * r), (-L / 2 + .06 * L, .62 * r), (-L / 2 + .06 * L, r * 1.12), (-L / 2 + .12 * L, r * 1.12), (-L / 2 + .12 * L, r), (L * .28, r), (L * .28, r * 1.12), (L * .34, r * 1.12), (L * .34, .86 * r), (L / 2 - 26, .86 * r), (L / 2 - 26, .9 * s.ri), (L / 2 + 4, .9 * s.ri), (L / 2 + 4, 0)]
        S.append(_rev((0, 0, hc), X, P_))
        S += _bolts((L / 2 - 24, 0, hc), (-1, 0, 0), 1.68 * s.ri, 12, max(12, .05 * s.ri), 16)
        pl = cq.Plane(origin=(xs - L * .36, 0, 0), xDir=Y, normal=X)      # 据付の台（下が広い台形の板 3 枚と上の受け）
        for k in range(3):
            q = cq.Workplane(cq.Plane(origin=(xs - L * .33 + k * L * .29, 0, 0), xDir=Y, normal=X))
            S.append(q.polyline([(-W / 2, tb - 4), (W / 2, tb - 4), (.8 * r, hc - .35 * r), (-.8 * r, hc - .35 * r)]).close().extrude(max(18.0, .05 * L)))
        S.append(cq.Workplane(pl).polyline([(-W * .32, tb - 4), (W * .32, tb - 4), (.5 * r, hc - .5 * r), (-.5 * r, hc - .5 * r)]).close().extrude(.68 * L))
        hx, hy = L * .36, W / 2 + 32
        S.append(_foot(.86 * L, W + 130, tb, [(xs + a * hx, b * hy) for a in (-1, 0, 1) for b in (-1, 1)]).translate((0, 0, 0)))
        S += [cyl(.13 * r + 12, .3 * r, hc + .92 * r, x=-L * .2), cyl(.13 * r + 12, .3 * r, hc + .92 * r, x=L * .16), box(L * .3, .7 * r, .2 * r + 20, x=-L * .02, z=hc + .9 * r)]      # 空気抜きと上部のふた
        S.append(cyl_dir(max(17, .1 * r), r * .5 + 40, (-L * .02, .8 * r, hc - .3 * r), Y))                    # 油の戻り口（配管はつながない）
        x0 = -L / 2
        S.append(cyl_dir(v["ds"] / 2, v["ls"] + 5, (x0 + 5, 0, hc), (-1, 0, 0)))
        cut.append(box(v["ls"] * .8, v["ds"] * .25, v["ds"], x=x0 - v["ls"] * .58, z=hc + v["ds"] * .38))
        return _fuse(S, cut)

    @classmethod
    def mass_factor(cls, v):
        """中実の外形に対する質量の割合（中空の渦室と、軸・軸受の入った箱。代表値からの仮定）"""
        return .40

    @classmethod
    def shaft(cls, v):
        return -v["Lb"] / 2 - v["ls"], v["hc"]

    @classmethod
    def views(cls, v):
        s, hc, L = cls.stage(v), v["hc"], v["Lb"]
        xe, bb = cls.shaft(v)[0], build_shape(cls.type, v).BoundingBox()
        ps, pd = s.port("suc")[0], s.port("dis")[0]
        T = [note((ps[0], 0), f"吸込 {s.dns}A", at=(ps[0] + 60, bb.ymin - .06 * (bb.xmax - bb.xmin)), key="dns")]
        Ld = lin((pd[1], hc), (pd[1], pd[2]), "Ld", side="left", ref=bb.ymin) if v["dir"] != SIDE else lin((0, pd[2]), (pd[1], pd[2]), "Ld", side="top", ref=bb.zmax)
        return three_views(bb, front=[lin((xe, 0), (xe, hc), "hc", side="left"), lin((-L / 2, 0), (L / 2, 0), "Lb", side="bottom"), lin((s.c[0], 0), (ps[0], 0), "Lin", side="bottom"), lin((xe, 0), (-L / 2, 0), "ls", side="bottom")], top=T,
                           side=[Ld, note((pd[1], pd[2]), f"吐出 {s.dnd}A", at=(bb.ymax, bb.zmax + .08 * (bb.zmax - bb.zmin)), key="dnd")],
                           axis={"front": [((bb.xmin - 20, hc), (bb.xmax + 20, hc))], "top": [((bb.xmin - 20, 0), (bb.xmax + 20, 0))], "side": [((bb.ymin - 20, hc), (bb.ymax + 20, hc)), ((0, -10), (0, bb.zmax + 20))]})


@register
class VerticalRecip(_Machine):
    """クランクケースの上に、クロスヘッド案内筒とシリンダを立てる形。吸込口は -Y、吐出口は +Y を向く"""
    type, name, color = "vrecip", "竪型レシプロ圧縮機", "#86a08a"
    params = (P("n", "シリンダ列数", 2, 1, 4, "列", kind="int", snap="int"), P("pitch", "シリンダの間隔", 560.0, 150, 1600), P("Wf", "クランクケースの幅", 700.0, 200, 2200), P("Hf", "クランクケースの高さ", 720.0, 200, 2200), P("hc", "軸心高さ(底面から)", 380.0, 90, 1200), P("Dg", "案内筒の外径", 330.0, 80, 1200), P("Lg", "案内筒の長さ", 560.0, 80, 2000),
              P("Hc", "シリンダの高さ", 420.0, 100, 1500, group="シリンダ"), P("hn", "シリンダ中心〜口の面", 400.0, 120, 1500, group="シリンダ"), P("cls", "口の圧力クラス", "20K", kind="choice", choices=("10K", "20K"), group="シリンダ"),
              P("Df", "はずみ車の外径", 700.0, 100, 2400, group="軸"), P("bf", "はずみ車の幅", 120.0, 20, 500, group="軸"), P("ds", "軸端径", 100.0, 20, 350, group="軸"), P("ls", "軸端長さ", 170.0, 30, 600, group="軸"),
              *(q for i, (B, a, b) in enumerate(((300.0, 150, 125), (200.0, 100, 80), (150.0, 80, 65), (120.0, 65, 50)), 1) for q in (P(f"B{i}", f"{i}列 シリンダ内径", B, 40, 900, group=f"{i}列"), _dn(f"dns{i}", f"{i}列 吸込口 呼び径", a, DDN, f"{i}列"), _dn(f"dnd{i}", f"{i}列 吐出口 呼び径", b, DDN, f"{i}列"))),
              _ratio("Sr", "行程 / シリンダの高さ", .45, .1, .7), _ratio("dr", "ピストンロッド径 / 案内筒の外径", .15, .05, .4), _ratio("lr", "連接棒の長さ / 行程", 2.3, 1.5, 5))
    nocalc = "外形と質量の目安だけを表す簡略形状です。クランク軸とシリンダの強度・不つりあい力は計算していません。性能とロッド荷重は、この圧縮機を機種として選んだ時だけ計算します。"

    @classmethod
    def geo(cls, v):
        n, p = int(v["n"]), v["pitch"]
        L = (n - 1) * p + 1.32 * v["Dg"] + 160                            # クランクケースの長さ
        z1 = v["Hf"] + v["Lg"]
        return dict(L=L, x=[-(n - 1) * p / 2 + i * p for i in range(n)], z1=z1, z2=z1 + v["Hc"], xf=-L / 2 - 80 - v["bf"])

    @staticmethod
    def Do(v, i):
        """シリンダ胴の外径（水ジャケットを含む代表比率）"""
        return 1.42 * v[f"B{i}"] + 50

    @classmethod
    def ports(cls, v):
        g, out = cls.geo(v), []
        z = g["z1"] + v["Hc"] / 2
        for i, x in enumerate(g["x"], 1):
            out += [(f"suc{i}", (x, -v["hn"], z), (0, -1.0, 0), int(v[f"dns{i}"]), v["cls"], "suc"), (f"dis{i}", (x, v["hn"], z), (0, 1.0, 0), int(v[f"dnd{i}"]), v["cls"], "dis")]
        return out

    @classmethod
    def check(cls, v):
        n = int(v["n"])
        w = [max(cls.Do(v, i) + 56, *(flange(v[k + str(i)], v["cls"])[0] for k in ("dns", "dnd"))) for i in range(1, n + 1)]
        need = max([1.32 * v["Dg"], *((a + b) / 2 for a, b in zip(w, w[1:]))]) + 20
        if n > 1 and v["pitch"] < need:
            raise ValueError(f"隣のシリンダか案内筒に当たります。シリンダの間隔を {need:.0f} mm 以上にしてください")
        if v["hc"] < v["Df"] / 2 + 20:
            raise ValueError(f"はずみ車が据付面に当たります。軸心高さを {v['Df'] / 2 + 20:.0f} mm 以上にしてください")
        if v["Hf"] < v["hc"] + .3 * v["Dg"] or v["Wf"] < 1.32 * v["Dg"] + 20:
            raise ValueError(f"クランクケースが小さすぎます（高さ {v['hc'] + .3 * v['Dg']:.0f} mm 以上、幅 {1.32 * v['Dg'] + 20:.0f} mm 以上）")
        if v["ds"] > .5 * min(v["Df"], v["hc"]):
            raise ValueError("軸端径が、はずみ車か軸心高さに対して太すぎます")
        for i in range(1, n + 1):
            od = max(PIPE[int(v[k + str(i)])][0] for k in ("dns", "dnd"))
            if od > min(.75 * cls.Do(v, i), .62 * v["Hc"]):
                raise ValueError(f"{i}列の口の呼び径が、シリンダに対して大きすぎます")
            if v["hn"] < cls.Do(v, i) / 2 + 100:
                raise ValueError(f"「シリンダ中心〜口の面」が短すぎます（{i}列には {cls.Do(v, i) / 2 + 100:.0f} mm 以上）")

    @classmethod
    def build(cls, v):
        g, hc, Hf, W, Dg, Lg, H = cls.geo(v), v["hc"], v["Hf"], v["Wf"], v["Dg"], v["Lg"], v["Hc"]
        L, z1, z2 = g["L"], g["z1"], g["z2"]
        nx = max(2, int(L // 400) + 1)
        S = [box(L, W, Hf - 20, z=20), _foot(L + 60, W + 160, 36, [(-L / 2 + 40 + k * (L - 80) / (nx - 1), s * (W / 2 + 45)) for k in range(nx) for s in (-1, 1)]), box(L + 30, W + 30, 30, z=Hf - 30)]
        cut = []
        for x in g["x"]:
            for s in (-1, 1):                                            # クランク室の点検ふた
                S.append(box(.95 * Dg, 22, .5 * Hf, x=x, y=s * (W / 2 + 9), z=.2 * Hf))
                for a in (-1, 1):
                    for b in (.06, .25, .44):
                        S.append(cyl_dir(8, 14, (x + a * .43 * Dg, s * (W / 2 + 18), (.2 + b) * Hf), (0, s, 0)))
        for s, h in ((-1, 60), (1, 42)):                                 # 主軸受のふた
            S += [cyl_dir(.24 * Dg + v["ds"] * .55, h + 5, (s * (L / 2 - 5), 0, hc), (s, 0, 0))] + _bolts((s * (L / 2 + h - 2), 0, hc), (s, 0, 0), .36 * Dg + v["ds"] * .85, 6, 14, 12)
        xf, bf, rf = g["xf"], v["bf"], v["Df"] / 2                       # はずみ車（外周が厚い円板）と軸端
        rh = v["ds"] * .95
        rr = max(.84 * rf, rh + 5)
        S.append(_rev((xf, 0, hc), X, [(-12, 0), (-12, rh), (.34 * bf, rh), (.34 * bf, rr), (0, rr), (0, rf), (bf, rf), (bf, rr), (.66 * bf, rr), (.66 * bf, rh), (bf + 25, rh), (bf + 25, 0)]))
        S.append(cyl_dir(v["ds"] / 2, -xf - L / 2 + v["ls"] + 17, (-L / 2 + 5, 0, hc), (-1, 0, 0)))
        cut.append(box(v["ls"] * .8, v["ds"] * .25, v["ds"], x=xf - 12 - v["ls"] * .58, z=hc + v["ds"] * .38))
        for i, x in enumerate(g["x"], 1):
            Do, B = cls.Do(v, i), v[f"B{i}"]
            r = Dg / 2
            hw = .42 * Lg
            S += [cyl(r, Lg + 4, Hf - 2, x=x), cyl(.64 * Dg, 28, Hf - 2, x=x), cyl(max(.6 * Dg, Do / 2), 30, z1 - 28, x=x)]      # 案内筒と両端の座
            cut.append(box(.56 * Dg, 2 * Dg, hw, x=x, z=Hf + .3 * Lg).cut(box(.6 * Dg, 1.52 * r, hw + 4, x=x, z=Hf + .3 * Lg - 2)))      # 点検窓（両面の浅いくぼみ）
            S += [q.translate((x, 0, 0)) for q in (cyl(9, 16, Hf + 25, x=.57 * Dg * math.cos(a), y=.57 * Dg * math.sin(a)) for a in (2 * math.pi * (k + .5) / 8 for k in range(8)))]
            S += [cyl(Do / 2, H + 2, z1 - 1, x=x), cyl(Do / 2 + 24, 34, z1 + 2, x=x), cyl(Do / 2 + 24, 34, z2 - 34, x=x), cyl(Do / 2 + 20, 40, z2 - 1, x=x), cyl(.36 * Do, 26 + .1 * B, z2 + 38, x=x)]      # シリンダと上ぶた
            for k in range(12):
                a = 2 * math.pi * (k + .5) / 12
                S.append(cyl(10, 20, z2 + 38, x=x + (Do / 2 + 6) * math.cos(a), y=(Do / 2 + 6) * math.sin(a)))
            for s, key in ((-1, "dns"), (1, "dnd")):
                dn = int(v[f"{key}{i}"])
                od = PIPE[dn][0]
                b, h = nozzle((x, s * .3 * Do, z1 + H / 2), (0, s, 0), v["hn"] - .3 * Do, dn, v["cls"])
                S += [b, box(min(od * 1.35, .92 * Do), .32 * Do + 14, H - 70, x=x, y=s * (.34 * Do + 7), z=z1 + 35)]            # 弁室の張出し
                cut.append(h)
        for x in g["x"]:
            for sx in (-1, 1):                                           # 弁のふた（上下 2 組）
                i = g["x"].index(x) + 1
                Do = cls.Do(v, i)
                rv = min(.2 * v[f"B{i}"], .13 * H)
                for q in (.27, .73):
                    S.append(cyl_dir(rv, .5 * Do + 22, (x, 0, z1 + q * H), (sx, 0, 0)))
        return _fuse(S, cut)

    @classmethod
    def mass_factor(cls, v):
        """中実の外形に対する質量の割合（中空のクランクケースと、水ジャケット付きのシリンダ。代表値からの仮定）"""
        return .42

    @classmethod
    def shaft(cls, v):
        return cls.geo(v)["xf"] - 12 - v["ls"], v["hc"]

    @classmethod
    def views(cls, v):
        g, hc, hn = cls.geo(v), v["hc"], v["hn"]
        bb, xe = build_shape(cls.type, v).BoundingBox(), cls.shaft(v)[0]
        x, z = g["x"], g["z1"] + v["Hc"] / 2
        P2 = [lin((x[0], 0), (x[1], 0), "pitch", side="bottom")] if len(x) > 1 else []
        w, m = bb.xmax - bb.xmin, len(x)
        side = lambda i: -1 if i <= m / 2 else 1                          # 引出しは、左半分の列は左へ、右半分は右へ
        T = [note((q, sg * hn), f"{i}列 {nm} {v[f'{k}{i}']}A", at=(q + side(i) * .1 * w, sg * (hn + (.1 + .09 * (i % 2 if i <= m / 2 else (m - i + 1) % 2)) * w)), key=f"{k}{i}") for sg, nm, k in ((-1, "吸込", "dns"), (1, "吐出", "dnd")) for i, q in enumerate(x, 1)]
        return three_views(bb, front=[*P2, lin((xe, 0), (x[0], 0), None, side="bottom"), lin((xe, 0), (xe, hc), "hc", side="left"), lin((g["L"] / 2, 0), (g["L"] / 2, v["Hf"]), "Hf", side="right"), lin((g["L"] / 2, v["Hf"]), (g["L"] / 2, g["z1"]), "Lg", side="right"), lin((g["L"] / 2, g["z1"]), (g["L"] / 2, g["z2"]), "Hc", side="right")],
                           top=T, side=[lin((-hn, z), (0, z), "hn", side="bottom", ref=0), lin((0, z), (hn, z), "hn", side="bottom", ref=0), lin((-hn, 0), (-hn, z), None, side="left")],
                           axis={"front": [((bb.xmin - 20, hc), (bb.xmax + 20, hc))] + [((q, -10), (q, bb.zmax + 20)) for q in x], "top": [((bb.xmin - 20, 0), (bb.xmax + 20, 0))] + [((q, -hn - 15), (q, hn + 15)) for q in x], "side": [((0, -10), (0, bb.zmax + 20)), ((-hn - 15, z), (hn + 15, z))]})
