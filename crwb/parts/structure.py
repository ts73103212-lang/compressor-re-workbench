"""架構系: 鉄骨架構（階層・筋かい・手すり・はしご付き）、はしご、階段、手すり、防音カバー。
鉄骨は規格断面の部材を 1 本ずつ作り、重ねずに接して並べる（溶かして 1 体にはしない）。
寸法は規格・慣用値による代表値。強度計算と法規の確認は別に行うこと"""
from __future__ import annotations
import math
from functools import lru_cache
from types import SimpleNamespace
import numpy as np
import cadquery as cq
from ..core import *
from ..standards import PIPE, HBEAM
from ..draw.view import lin, note, three_views
from .piping import AF, bends, group, hexa, merge, plane, unit, vec

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
ROOT = {175: 13, 200: 13, 250: 13, 300: 13}                              # H 形鋼のフィレット半径（JIS G 3192、既定 8）
ANGLE = {"L50x50x6": (50, 6), "L65x65x6": (65, 6), "L75x75x6": (75, 6), "L75x75x9": (75, 9), "L90x90x7": (90, 7), "L90x90x10": (90, 10), "L100x100x10": (100, 10), "L130x130x12": (130, 12)}
POST = {20: 25, 25: 32, 32: 40}                                          # 手すり管に合わせる支柱の呼び径
STK = 2.3                                                                # 手すり用鋼管の厚さ（JIS G 3444）


# ---- 部材 ----
def rounded(bb):
    """図面に入れる全体寸法を 1 mm 単位にする"""
    return SimpleNamespace(**{k: float(round(getattr(bb, k))) for k in ("xmin", "ymin", "zmin", "xmax", "ymax", "zmax")})


def put(s, p, z=Z, x=X):
    """原点に作った立体を、位置 p・向き z・x へ置く"""
    return s.moved(cq.Plane(origin=tuple(map(float, p)), xDir=tuple(map(float, x)), normal=tuple(map(float, z))).location)


def bar(a, b, w, t, up=Z):
    """a から b へ伸びる角材・平鋼。w は up 方向の高さ、t は厚さ"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = float(np.linalg.norm(b - a))
    return put(cq.Solid.makeBox(w, t, L, cq.Vector(-w / 2, -t / 2, 0)), a, (b - a) / L, up)


def plate(pts, t, holes=()):
    """XY 平面の多角形（穴の輪郭つき）を +Z へ厚さ t に押し出す"""
    W = lambda q: cq.Wire.makePolygon([cq.Vector(*map(float, p), 0) for p in q], close=True)
    return cq.Solid.extrudeLinear(W(pts), [W(h) for h in holes], cq.Vector(0, 0, float(t)))


@lru_cache(64)
def _hwire(name):
    H, B, tw, tf = HBEAM[name]
    r = min(ROOT.get(max(H, B), 8), (B - tw) / 2 - 2)
    a, b, c, d = H / 2, B / 2, tw / 2, H / 2 - tf
    E, k = [], r * (1 - math.sqrt(.5))
    L = lambda p, q: E.append(cq.Edge.makeLine(cq.Vector(*p, 0), cq.Vector(*q, 0)))
    A = lambda p, m, q: E.append(cq.Edge.makeThreePointArc(*(cq.Vector(*i, 0) for i in (p, m, q))))
    L((-a, -b), (-d, -b)), L((-d, -b), (-d, -c - r)), A((-d, -c - r), (-d + k, -c - k), (-d + r, -c)), L((-d + r, -c), (d - r, -c)), A((d - r, -c), (d - k, -c - k), (d, -c - r)), L((d, -c - r), (d, -b)), L((d, -b), (a, -b)), L((a, -b), (a, b))
    L((a, b), (d, b)), L((d, b), (d, c + r)), A((d, c + r), (d - k, c + k), (d - r, c)), L((d - r, c), (-d + r, c)), A((-d + r, c), (-d + k, c + k), (-d, c + r)), L((-d, c + r), (-d, b)), L((-d, b), (-a, b)), L((-a, b), (-a, -b))
    return cq.Wire.assembleEdges(E)


def hbar(name, p, q, up=Z):
    """p から q への H 形鋼（図心線）。up がせいの方向"""
    p, q = np.asarray(p, float), np.asarray(q, float)
    L = float(np.linalg.norm(q - p))
    return put(cq.Solid.extrudeLinear(_hwire(name), [], cq.Vector(0, 0, L)), p, (q - p) / L, up)


def anglebar(a, t, L):
    """等辺山形鋼。幅の中央が原点で、片脚は XZ 面に沿い、もう片脚は +Y へ立つ"""
    h = a / 2
    return plate([(-h, 0), (h, 0), (h, a), (h - t, a), (h - t, t), (-h, t)], L)


@lru_cache(64)
def bolt(d, grip, tail=.5):
    """六角ボルトの頭とナット（締結部の中の軸は省く）。頭の座面が z=0、締結部は +Z へ grip"""
    af = AF.get(d, 1.6 * d)
    nut = hexa(af, .8 * d, (0, 0, grip), Z).union(cq.Workplane(plane((0, 0, grip + .8 * d - .1), Z)).polygon(10, d).extrude(tail * d))
    return cq.Compound.makeCompound([hexa(af, .64 * d, (0, 0, -.64 * d), Z).val(), nut.val()])


@lru_cache(64)
def head(d):
    """六角ボルトの頭と座金だけ（裏側が見えない所）。座面 z=0 から +Z"""
    return merge([cyl(d * .98, d * .15), hexa(AF.get(d, 1.6 * d), .64 * d, (0, 0, d * .14), Z)]).val()


def heads(d, pts, z):
    """点の並びにボルト頭を置く。z は頭が立つ方向"""
    return [put(head(d), p, z, (0, 0, 1) if abs(z[2]) < .9 else X) for p in pts]


def tube_path(P, od, r, closed=False):
    """角を丸めた折れ線に沿う丸棒。閉じる時は最初の辺の途中から始める"""
    P = [np.asarray(p, float) for p in P]
    if closed:
        m = (P[0] + P[1]) / 2
        P = [m, *P[1:], P[0], m]
    seg, _ = bends(P, r, True)
    e = [cq.Edge.makeLine(vec(s[1]), vec(s[2])) if s[0] == "L" else cq.Edge.makeThreePointArc(vec(s[1]), vec(s[2]), vec(s[3])) for s in seg]
    pl = plane(seg[0][1], unit(np.subtract(seg[0][2], seg[0][1])))
    return cq.Workplane(pl).circle(od / 2).sweep(cq.Workplane().add(cq.Wire.assembleEdges(e))).val()


# ---- 手すり ----
def rail_void(pts, closed=False, dr=25, h=1100, zb=0.0, sp=1200):
    """手すりの管の中空部の体積（形は中実で作るため、質量の補正に使う）"""
    q = [np.asarray(p, float) for p in (list(pts) + list(pts[:1]) if closed else pts)]
    ln = [float(np.linalg.norm(b - a)) for a, b in zip(q, q[1:])]
    n = sum(max(1, math.ceil(k / sp)) + 1 for k in ln)
    return math.pi * ((PIPE[dr][0] / 2 - STK) ** 2 * (2 * sum(ln) + 1000) + (PIPE[POST[dr]][0] / 2 - STK) ** 2 * n * (h - zb))


def rail(pts, dr=25, h=1100, hm=600, zb=0.0, posts=None, sp=1200, toe=100, side=1, closed=False, foot=None):
    """床の縁の折れ線 pts に沿う手すり。上段と中段は端で丸めてつなぐ。
    posts: [(点, 進行方向)]（省くと sp 以下で割り付け）、zb: 支柱の下端（床から）、side: つま先板の側（+1 = 進行方向の左）、foot: 支柱の足元に付ける立体を返す関数"""
    P_ = [np.asarray(p, float) for p in pts]
    od, ro = PIPE[dr][0], PIPE[POST[dr]][0] / 2
    up = np.array([0, 0, 1.0])
    R = 90.0
    S = [tube_path([p + up * k for p in P_], od, R, True) for k in (h, hm)] if closed else [tube_path([P_[0] + up * (h + hm) / 2, *(p + up * h for p in P_), *(p + up * hm for p in P_[::-1]), P_[0] + up * (h + hm) / 2], od, R)]
    seg = list(zip(P_, P_[1:] + P_[:1])) if closed else list(zip(P_, P_[1:]))
    if posts is None:
        posts = []
        for a, b in seg:
            L, d = np.linalg.norm(b - a), unit(b - a)
            m = min(130.0, L * .25)
            k = max(1, math.ceil((L - 2 * m) / sp))
            posts += [(a + d * (m + (L - 2 * m) * i / k), d) for i in range(k + 1)]
    made = {}
    for p, d in posts:
        key = tuple(np.round(d, 4))
        if key not in made:
            w = cq.Workplane().add(cq.Solid.makeCylinder(ro, h - zb, cq.Vector(0, 0, zb)))
            for z in (h, hm):
                w = w.cut(cyl_dir(od / 2, 400, tuple(np.array([0, 0, z]) - d * 200), tuple(d)))
            made[key] = [s for s in w.solids().vals() if s.Center().z < h - .5 and s.Volume() > 500] + (foot(d) if foot else [])
        S += [s.moved(cq.Location(vec(p))) for s in made[key]]
    if toe:
        for a, b in seg:
            d = unit(b - a)
            if abs(d[2]) > .02:
                continue
            n = np.cross(up, d) * side
            g = 30 if len(seg) > 1 or closed else 0
            S.append(bar(a + d * g + n * (ro + 3) + up * (toe / 2 + 8), b - d * g + n * (ro + 3) + up * (toe / 2 + 8), toe, 6))
    return S


# ---- はしご ----
def ladder(H, W=450, cage=True, gap=200.0, top=1100, levels=(), z0=2300.0):
    """垂直はしご。原点は床上・踏ざんの中央。昇る人は -Y 側、建物の縁は y=gap。H: 降りる床の高さ"""
    a, t, b = W / 2 + 4.5, 9.0, 65.0
    zt, r = H + top, 110.0
    q = r - r * math.sqrt(.5)
    # 縦材: 上端は建物側へ曲げて手掛かりにする
    pts = [(-b / 2, 0), (b / 2, 0), (b / 2, zt - r)]
    w = cq.Workplane("YZ").moveTo(-b / 2, 0).lineTo(b / 2, 0).lineTo(b / 2, zt - b - 40).threePointArc((b / 2 + 40 * (1 - math.sqrt(.5)), zt - b - 40 + 40 * math.sqrt(.5)), (b / 2 + 40, zt - b)).lineTo(gap, zt - b).lineTo(gap, zt).lineTo(b / 2 + 40, zt)
    w = w.threePointArc((b / 2 + 40 - (40 + b) * math.sqrt(.5), zt - b - 40 + (40 + b) * math.sqrt(.5)), (-b / 2, zt - b - 40)).close().extrude(t / 2, both=True).val()
    S = [w.moved(cq.Location(cq.Vector(s * a, 0, 0))) for s in (-1, 1)]
    n = int((H - 60) // 300)
    rung = cq.Solid.makeCylinder(11, W, cq.Vector(-W / 2, 0, 0), cq.Vector(1, 0, 0))
    S += [rung.moved(cq.Location(cq.Vector(0, 0, H - 300 * i))) for i in range(n + 1)]
    for s in (-1, 1):                                                    # 足元の山形金具と固定ボルト
        S += [put(cq.Solid.makeBox(75, 75, 9, cq.Vector(0 if s > 0 else -75, -37.5, 0)), (s * (a + t / 2), 0, 0)), put(cq.Solid.makeBox(9, 75, 66, cq.Vector(0 if s > 0 else -9, -37.5, 9)), (s * (a + t / 2), 0, 0)), head(16).moved(cq.Location(cq.Vector(s * (a + t / 2 + 46), 0, 9)))]
        for z in levels:                                                 # 壁つなぎ
            S += [cq.Solid.makeBox(9, gap + 11, 75, cq.Vector(s * (a + t) - 4.5, -20, z - 150)), cq.Solid.makeBox(90, 9, 110, cq.Vector(s * (a + t + 4.5) - (0 if s > 0 else 90), gap - 9, z - 167))]
            S += heads(12, [(s * (a + t + 4.5), y, z - 112) for y in (-12, 12)], (s, 0, 0)) + heads(16, [(s * (a + t + 55), gap - 9, z - 112)], (0, -1, 0))
    if cage and zt - z0 > 600:
        c, R = 370.0, 350.0
        o = lambda e: (a + t / 2 + e, R + e)
        def ring(e, z, k):
            (x0, x1) = o(e)
            return cq.Workplane("XY", origin=(0, 0, z)).moveTo(x0, -10).lineTo(x1, -c).threePointArc((0, -c - R - e), (-x1, -c)).lineTo(-x0, -10)
        hoop = ring(6, 0, 50).lineTo(-o(0)[0], -10).lineTo(-o(0)[1], -c).threePointArc((0, -c - R), (o(0)[1], -c)).lineTo(o(0)[0], -10).close().extrude(50).val()
        nh = max(1, math.ceil((zt - 50 - z0) / 900))
        S += [hoop.moved(cq.Location(cq.Vector(0, 0, z0 + (zt - 50 - z0) * i / nh))) for i in range(nh + 1)]
        for k in range(7):                                               # 縦さん
            u = math.radians(180 + 30 * k)
            S.append(put(cq.Solid.makeBox(6, 40, zt - z0, cq.Vector(R - 6.05, -20, 0)), (0, -c, z0), Z, (math.cos(u), math.sin(u), 0)))
    return S


# ---- 筋かい ----
def brace(P0, P1, n, sec, ends, sg=1, tg=9.0):
    """面 n の中の筋かい 1 本（山形鋼＋両端のガセット）。ends: [(角の点, 柱に沿う向き, はりに沿う向き)] を始端・終端の順に。
    sg: ガセットのどちらの面に付けるか。戻り: (部材とボルト, ガセットの板)"""
    a, t = ANGLE[sec]
    P0, P1, n = (np.asarray(q, float) for q in (P0, P1, n))
    u = unit(P1 - P0)
    w = np.cross(n, u)
    lap, bt = 60.0 * 2 + 70, 16
    s, out, gs = [], [], []
    for (C, e1, e2), P, d in zip(ends, (P0, P1), (u, -u)):
        C, e = np.asarray(C, float), [np.asarray(q, float) for q in (e1, e2)]
        k = max((15 + (C - P) @ q + a / 2 * abs(w @ q)) / max(d @ q, .05) for q in e if abs(d @ q) > .05)
        s.append(k)
        E, b = P + d * (k + lap + 12), a / 2 + 18
        A, B = E + w * b, E - w * b
        if (A - B) @ e[0] < 0:
            A, B = B, A
        q = [C, C + e[0] * ((A - C) @ e[0]), A, B, C + e[1] * ((B - C) @ e[1])]
        x = e[1]
        y = np.cross(n, x)
        gs.append(put(plate([((p - C) @ x, (p - C) @ y) for p in q], tg), C - n * tg / 2, n, x))
        for i in range(3):
            c = P + d * (k + 35 + 60 * i) + n * sg * (tg / 2 + t)
            out.append(put(bolt(bt, tg + t), c, -n * sg, u))
    q = P0 + u * s[0] + n * sg * tg / 2
    L = float(np.linalg.norm(P1 - P0)) - s[0] - s[1]
    if L < 300:
        raise ValueError("柱間が狭く、筋かいが入りません。筋かいを「なし」にするか、柱間・階高を広げてください")
    out.append(put(anglebar(a, t, L), q, u, np.cross(n * sg, u)))
    return out, gs


YN = ("あり", "なし")
BR = ("なし", "X形", "片流れ", "K形", "方づえ")
SIDES = ("前(-Y)", "右(+X)", "後(+Y)", "左(-X)")


@register
class SteelFrame(Part):
    """原点は柱脚ベース下面の中央。X が長手、Y が幅、Z が上。柱のせいは Y 方向"""
    type, name, category, material, color, fit, poly = "steelframe", "鉄骨架構（床・筋かい・手すり・はしご）", "架構", "SS400", "#3f659b", False, True
    params = (P("L", "長手 柱心間", 5400.0, 800, 16000), P("W", "幅 柱心間", 2200.0, 700, 8000), P("nx", "長手の柱間数", 2, 1, 8, "間", kind="int", snap="int"), P("ny", "幅の柱間数", 1, 1, 4, "間", kind="int", snap="int"),
              P("ns", "床の段数", 2, 1, 4, "段", "階層", kind="int", snap="int"), P("h1", "1 段目の床高さ", 2400.0, 600, 6000, group="階層"), P("h2", "2 段目以上の階高", 2200.0, 600, 6000, group="階層"),
              P("col", "柱 H形鋼", "H200x200", kind="choice", choices=tuple(HBEAM), group="部材"), P("bm", "大ばり H形鋼", "H200x100", kind="choice", choices=tuple(HBEAM), group="部材"), P("sb", "小ばり H形鋼", "H150x150", kind="choice", choices=tuple(HBEAM), group="部材"),
              P("sp", "小ばり間隔（上限）", 1100.0, 400, 3000, group="部材"), P("floor", "床", "グレーチング", kind="choice", choices=("グレーチング", "しま鋼板", "なし"), group="部材"), P("tb", "柱脚ベース板厚", 25.0, 9, 80, group="部材", snap="plate"),
              P("bx", "長手の筋かい", "X形", kind="choice", choices=BR, group="筋かい"), P("bf", "長手の筋かい 面", "後面だけ", kind="choice", choices=("後面だけ", "前後両面"), group="筋かい"), P("by", "幅方向の筋かい", "方づえ", kind="choice", choices=BR, group="筋かい"),
              P("br", "筋かい 山形鋼", "L75x75x6", kind="choice", choices=tuple(ANGLE), group="筋かい"),
              P("r0", "手すり 前(-Y)", "あり", kind="choice", choices=YN, group="手すり"), P("r1", "手すり 右(+X)", "あり", kind="choice", choices=YN, group="手すり"), P("r2", "手すり 後(+Y)", "あり", kind="choice", choices=YN, group="手すり"), P("r3", "手すり 左(-X)", "あり", kind="choice", choices=YN, group="手すり"),
              P("rf", "手すりを付ける床", "全部の床", kind="choice", choices=("全部の床", "最上段だけ"), group="手すり"), P("hr", "手すり高さ", 1100.0, 800, 1500, group="手すり"),
              P("lad", "はしご", "背かご付き", kind="choice", choices=("なし", "背かごなし", "背かご付き"), group="はしご"), P("ls", "はしごの面", "左(-X)", kind="choice", choices=SIDES, group="はしご"), P("lo", "はしごの位置（面の中央から）", 0.0, -8000, 8000, group="はしご"))

    @staticmethod
    def grid(v):
        xs = [-v["L"] / 2 + v["L"] * i / v["nx"] for i in range(v["nx"] + 1)]
        ys = [-v["W"] / 2 + v["W"] * i / v["ny"] for i in range(v["ny"] + 1)]
        return xs, ys

    @staticmethod
    def levels(v):
        """床の上面高さ"""
        return [v["h1"] + v["h2"] * i for i in range(v["ns"])]

    @staticmethod
    def deck(v):
        return {"グレーチング": 32.0, "しま鋼板": 6.0, "なし": 0.0}[v["floor"]]

    @classmethod
    def edge(cls, v):
        """床の縁（柱の外面）と、手すりの心の座標 (床x, 床y, 手すりx, 手すりy)"""
        Hc, Bc = HBEAM[v["col"]][:2]
        r = PIPE[POST[25]][0] / 2
        b = HBEAM[v["bm"]][1]
        ex, ey = v["L"] / 2 + max(Bc, b) / 2, v["W"] / 2 + max(Hc, b) / 2
        return ex, ey, ex + 6 + r, ey + 6 + r

    @classmethod
    def check(cls, v):
        px, py = v["L"] / v["nx"], v["W"] / v["ny"]
        if min(px, py) < 600:
            raise ValueError("柱間が 600 mm より狭くなっています。柱間数を減らしてください")
        if HBEAM[v["sb"]][0] > HBEAM[v["bm"]][0]:
            raise ValueError("小ばりのせいが大ばりより高くなっています")
        if min(v["h1"], v["h2"] if v["ns"] > 1 else 1e9) < HBEAM[v["bm"]][0] + 400:
            raise ValueError("階高が低く、はりの下に空間がありません")
        if v["lad"] != "なし":
            i = SIDES.index(v["ls"])
            g, lim = cls.grid(v)[i % 2], (v["L"], v["W"])[i % 2] / 2
            if abs(v["lo"]) + 330 > lim:
                raise ValueError("はしごが架構の端からはみ出しています")

    @classmethod
    def build(cls, v):
        xs, ys = cls.grid(v)
        lv, td = cls.levels(v), cls.deck(v)
        Hc, Bc, cw, cf = HBEAM[v["col"]]
        Hb, Bb, bw, bf = HBEAM[v["bm"]]
        Hs, Bs, sw, sf = HBEAM[v["sb"]]
        S, gus = [], []
        # 柱と柱脚
        top = lv[-1] - td
        tb = v["tb"]
        bx, by = Bc + 160, Hc + 160
        db = 24 if Hc >= 200 else 20
        base = merge([box(bx, by, tb)]).cut(cq.Workplane().add(cq.Compound.makeCompound([cyl(db / 2 + 2, tb + 2, -1, x=i * (bx / 2 - 42), y=j * (by / 2 - 42)).val() for i in (-1, 1) for j in (-1, 1)]))).val()
        rib = [put(plate([(0, 0), (72, 0), (72, 20), (20, 150), (0, 150)], 9), (i * Bc * .3 - sy * 4.5, sy * Hc / 2, tb), (sy, 0, 0), (0, sy, 0)) for i in (-1, 1) for sy in (-1, 1)]
        anc = merge([cyl(db / 2, tb + 2 * db + 12), hexa(AF[db], .8 * db, (0, 0, tb), Z), hexa(AF[db], .6 * db, (0, 0, tb + .8 * db + 1), Z)]).val()
        for x in xs:
            for y in ys:
                T = cq.Location(cq.Vector(x, y, 0))
                S.append(hbar(v["col"], (x, y, tb), (x, y, top), Y))
                S.append(base.moved(T))
                S += [r.moved(T) for r in rib]
                S += [anc.moved(cq.Location(cq.Vector(x + i * (bx / 2 - 42), y + j * (by / 2 - 42), 0))) for i in (-1, 1) for j in (-1, 1)]
        # はり。X 方向は柱ウェブへ、Y 方向は柱フランジへ取り付く
        thin = Bb < Hc - 2 * cf - 20
        gx = (cw / 2 if thin else Bc / 2) + 10
        for z in lv:
            zc = z - td - Hb / 2
            for y in ys:
                for x0, x1 in zip(xs, xs[1:]):
                    S.append(hbar(v["bm"], (x0 + gx, y, zc), (x1 - gx, y, zc)))
                    for x, d in ((x0, 1), (x1, -1)):                     # せん断板
                        q = x + d * cw / 2
                        h = Hb - 2 * bf - 26
                        S.append(bar((q, y + bw / 2 + 4.5, zc), (q + d * (gx - cw / 2 + 85), y + bw / 2 + 4.5, zc), h, 9))
                        nb = 2 if h < 150 else 3
                        S += [put(bolt(16, 9 + bw), (x + d * (gx + 40), y + bw / 2 + 9, zc + (i - (nb - 1) / 2) * min(70, h / nb)), (0, -1, 0), X) for i in range(nb)]
            for x in xs:
                for y0, y1 in zip(ys, ys[1:]):
                    a, b = y0 + Hc / 2, y1 - Hc / 2
                    S.append(hbar(v["bm"], (x, a + 14, zc), (x, b - 14, zc)))
                    we = max(Bb, min(Bc, Bb + 40))
                    for y, d in ((a, 1), (b, -1)):                       # 端板と高力ボルト
                        S.append(bar((x, y, zc), (x, y + d * 14, zc), Hb, we))
                        for i in (-1, 1):
                            for j in (-1, 0, 1):
                                S.append(put(bolt(16, 14 + cf), (x + i * max(we * .3, bw / 2 + 20), y + d * 14, zc + j * (Hb / 2 - bf - 28)), (0, -d, 0), X))
            # 小ばり
            zs = z - td - Hs / 2
            sx = []
            for x0, x1 in zip(xs, xs[1:]):
                n = math.ceil((x1 - x0) / v["sp"])
                sx += [x0 + (x1 - x0) * i / n for i in range(1, n)]
            for x in sx:
                for y0, y1 in zip(ys, ys[1:]):
                    S.append(hbar(v["sb"], (x, y0 + Bb / 2 + 6, zs), (x, y1 - Bb / 2 - 6, zs)))
                    for y, d in ((y0, 1), (y1, -1)):
                        q, h = y + d * bw / 2, Hs - 2 * sf - 12
                        S.append(bar((x + sw / 2 + 4.5, q, zs), (x + sw / 2 + 4.5, y + d * (Bb / 2 + 76), zs), h, 9))
                        S += [put(bolt(16, 9 + sw), (x + sw / 2 + 9, y + d * (Bb / 2 + 42), zs + i * min(30, h / 4)), (-1, 0, 0), Y) for i in (-1, 1)]
            S += cls._floor(v, z, td, sorted(xs + sx), z < lv[-1])
        # 筋かい
        tgn = [("bx", [ys[-1]] + ([ys[0]] if v["bf"] == "前後両面" else [])), ("by", [xs[0], xs[-1]])]
        for key, pos in tgn:
            if v[key] == "なし":
                continue
            ax = 0 if key == "bx" else 1
            g = xs if ax == 0 else ys
            off = cw / 2 if ax == 0 else Hc / 2
            e, nrm = np.eye(3)[ax], np.array([0, 1.0, 0]) if ax == 0 else np.array([1.0, 0, 0])
            for c in pos:
                bays = list(zip(g, g[1:]))
                if ax == 0 and v[key] != "方づえ" and len(bays) > 2:
                    bays = [bays[0], bays[-1]]                           # 両端の柱間
                for a, b in bays:
                    for k, z in enumerate(lv):
                        zb, zt = (tb if k == 0 else lv[k - 1]), z - td - Hb
                        T = lambda q, h: e * q + (np.array([0, c, 0]) if ax == 0 else np.array([c, 0, 0])) + np.array([0, 0, h])
                        dn_, up_ = np.array([0, 0, -1.0]), np.array([0, 0, 1.0])
                        bl, br = (T(a + off, zb), up_, e), (T(b - off, zb), up_, -e)
                        tl, tr = (T(a + off, zt), dn_, e), (T(b - off, zt), dn_, -e)
                        zm = zt + Hb / 2
                        zl = zb if k == 0 else zb - Hb / 2
                        m = (a + b) / 2
                        J = []
                        if v[key] == "X形":
                            J = [(T(a, zl), T(b, zm), (bl, tr), 1), (T(b, zl), T(a, zm), (br, tl), -1)]
                        elif v[key] == "片流れ":
                            J = [(T(a, zl), T(b, zm), (bl, tr), -1)]
                        elif v[key] == "K形":
                            J = [(T(a, zl), T(m, zt), (bl, (T(m - 2, zt), dn_, -e)), -1), (T(b, zl), T(m, zt), (br, (T(m + 2, zt), dn_, e)), -1)]
                        else:
                            q = min(.34 * (b - a), .42 * (zt - zb), 900)
                            if q > 300:
                                S += cls._knee(T(a + off, zt), e, nrm, q) + cls._knee(T(b - off, zt), -e, nrm, q)
                        for p0, p1, en, sg in J:
                            m_, gg = brace(p0, p1, nrm, v["br"], en, sg)
                            S += m_
                            gus += gg
        S += gus
        # 手すりとはしご
        S += cls._rails(v, lv)
        if v["lad"] != "なし":
            i = SIDES.index(v["ls"])
            ex, ey, _, _ = cls.edge(v)
            H = lv[-1]
            o, x = {0: ((v["lo"], -ey - 200, 0), X), 1: ((ex + 200, v["lo"], 0), Y), 2: ((-v["lo"], ey + 200, 0), (-1, 0, 0)), 3: ((-ex - 200, -v["lo"], 0), (0, -1, 0))}[i]
            S += [put(s, o, Z, x) for s in ladder(H, 450, v["lad"] == "背かご付き", 200.0, v["hr"], [z for z in lv]) + [cq.Solid.makeBox(620, 130, 6, cq.Vector(-310, 70, z - 6)) for z in lv]]
        return group(S)

    @staticmethod
    def _knee(C, e, n, q):
        """方づえ: 柱面とはり下面の角 C から、e の向きへ 45° に入る T 形断面の溶接材"""
        z = np.cross(e, [0, 0, 1.0])
        h, t = 71.0, 12.8
        return [put(plate([(0, -q - h), (q + h, 0), (q - h, 0), (0, -q + h)], 9), C - z * 4.5, z, e),
                put(plate([(0, -q - h - t), (q + h + t, 0), (q + h, 0), (0, -q - h)], 90), C - z * 45, z, e)]

    @classmethod
    def _floor(cls, v, z, td, xj, mid):
        """床 1 段。グレーチングは縦材を 100 mm 間隔にまとめ、質量が等価になる幅で表す"""
        if not td:
            return []
        ex, ey, _, _ = cls.edge(v)
        xs, ys = cls.grid(v)
        Hc, Bc = HBEAM[v["col"]][:2]
        xj = [-ex, *xj[1:-1], ex]
        ny = math.ceil(2 * ey / 1000) if v["floor"] == "グレーチング" else 1
        w = 2 * ey / ny
        out = []
        for a, b in zip(xj, xj[1:]):
            for j in range(ny):
                y0, y1, a_, b_ = -ey + w * j + 1.5, -ey + w * (j + 1) - 1.5, a + 1.5, b - 1.5
                R = lambda p, q, r, s: [(p, q), (r, q), (r, s), (p, s)]
                hs = []
                if v["floor"] == "グレーチング":
                    n = max(2, round((y1 - y0) / 100))
                    p = (y1 - y0 - 15) / n
                    hs = [R(a_ + 6, y0 + 15 + p * i, b_ - 6, y0 + p * (i + 1)) for i in range(n)]
                s = plate(R(a_, y0, b_, y1), td, hs).moved(cq.Location(cq.Vector(0, 0, z - td)))
                if mid:                                                  # 柱を通す切欠き
                    c = [cq.Solid.makeBox(Bc + 20, Hc + 20, td + 2, cq.Vector(x - Bc / 2 - 10, y - Hc / 2 - 10, z - td - 1)) for x in xs for y in ys if x + Bc / 2 + 10 > a_ and x - Bc / 2 - 10 < b_ and y + Hc / 2 + 10 > y0 and y - Hc / 2 - 10 < y1]
                    if c:
                        out += [q for q in s.cut(*c).Solids() if q.Volume() > 2e4]
                        continue
                out.append(s)
        return out

    @classmethod
    def runs(cls, v):
        """手すりの折れ線（床の座標）の並び。戻り: [(点列, 閉じているか)]"""
        _, _, rx, ry = cls.edge(v)
        C = [(-rx, -ry), (rx, -ry), (rx, ry), (-rx, ry)]
        seg = []
        for i in range(4):
            if v[f"r{i}"] != "あり":
                continue
            a, b = np.array(C[i], float), np.array(C[(i + 1) % 4], float)
            if v["lad"] != "なし" and SIDES.index(v["ls"]) == i:         # はしごの降り口をあける
                d = unit(b - a)
                m = (a + b) / 2 + d * v["lo"]
                p, q = m - d * 330, m + d * 330
                seg += [[a, p, i, None]] if (p - a) @ d > 250 else []
                seg += [[q, b, None, (i + 1) % 4]] if (b - q) @ d > 250 else []
            else:
                seg.append([a, b, i, (i + 1) % 4])
        out = []
        for a, b, i, j in seg:
            if out and out[-1][2] is not None and out[-1][2] == i:
                out[-1][0].append(b)
                out[-1][2] = j
            else:
                out.append([[a, b], i, j])
        if len(out) > 1 and out[-1][2] is not None and out[-1][2] == out[0][1]:
            out[0] = [out[-1][0] + out[0][0][1:], out[-1][1], out[0][2]]
            out.pop()
        return [(p[:-1], True) if i is not None and i == j and len(p) == 5 else (p, False) for p, i, j in out]

    @classmethod
    def mass_factor(cls, v):
        n = len(cls.levels(v)) if v["rf"] == "全部の床" else 1
        d = sum(rail_void(p, c, h=v["hr"], zb=-150) for p, c in cls.runs(v)) * n
        return 1 - d / build_shape(cls.type, v).Volume()

    @classmethod
    def _rails(cls, v, lv):
        td = cls.deck(v)
        Hb, Bb, bw, bf = HBEAM[v["bm"]]
        xs, ys = cls.grid(v)
        _, _, rx, ry = cls.edge(v)
        r = PIPE[POST[25]][0] / 2
        hk = Hb - 2 * bf - 4
        zb = -td - bf - 2 - min(hk, 150)
        S = []
        for pts, closed in cls.runs(v):
            q = pts + pts[:1] if closed else pts
            ps = []
            for k, (a, b) in enumerate(zip(q, q[1:])):
                d = unit(b - a)
                i = 0 if abs(d[0]) > .5 else 1
                g = (xs, ys)[i]
                c = []
                if not closed and k == 0:
                    c.append(a[i] + d[i] * 110)
                if not closed and k == len(q) - 2:
                    c.append(b[i] - d[i] * 110)
                for s, t in zip(g, g[1:]):
                    n = math.ceil((t - s) / 1200)
                    c += [x for x in (s + (t - s) * (j + .5) / n for j in range(n)) if min(a[i], b[i]) + 150 < x < max(a[i], b[i]) - 150 and all(abs(x - y) > 260 for y in c)]
                for x in c:
                    p = np.array([*a, 0.0])
                    p[i] = x
                    ps.append((p, np.array([*d, 0.0])))
            far = lambda d: (ry if abs(d[0]) > .5 else rx) - (v["W"] if abs(d[0]) > .5 else v["L"]) / 2

            def foot(d):                                                 # はりのウェブから出す持出し板
                n = np.cross([0, 0, 1], d)                               # 内側
                e, h = far(d), min(hk, 150)
                z = -td - bf - 2 - h / 2
                return [bar(n * r + [0, 0, z], n * (e - bw / 2) + [0, 0, z], h, 9), cq.Solid.makeCylinder(r, 5, cq.Vector(0, 0, zb - 5))]
            for z in lv if v["rf"] == "全部の床" else lv[-1:]:
                S += [s.moved(cq.Location(cq.Vector(0, 0, z))) for s in rail([(*p, 0) for p in pts], 25, v["hr"], v["hr"] - 500, zb, ps, side=1, closed=closed, foot=foot)]
        return S

    @classmethod
    def notes(cls, v):
        xs, ys = cls.grid(v)
        d = {"グレーチング": "グレーチング I-32×5@30（図は縦材を 100 mm 間隔にまとめ、等価な質量で表示）", "しま鋼板": "しま鋼板 t6", "なし": "床板なし"}[v["floor"]]
        return (f"柱 {v['col']}、大ばり {v['bm']}、小ばり {v['sb']}、筋かい {v['br']}（JIS G 3192）", f"床 {d}", f"手すり 高さ {v['hr']:g}、中段・つま先板 100 付き（JIS B 9713-3）、はしご（JIS B 9713-4）", "接合 高力ボルト M16、柱脚 アンカーボルト。部材・接合部・柱脚は構造計算で決めること", "床高さは床上面、柱間は柱心の寸法")

    @classmethod
    def views(cls, v):
        xs, ys = cls.grid(v)
        lv = cls.levels(v)
        bb = rounded(build_shape(cls.type, v).BoundingBox())
        px, py = v["L"] / v["nx"], v["W"] / v["ny"]
        zt = lv[-1] + v["hr"]
        zs = [0, *lv]
        f = [lin((xs[i], 0), (xs[i + 1], 0), None, text=f"{px:g}") for i in range(v["nx"])] if v["nx"] > 1 else []
        f.append(lin((xs[0], 0), (xs[-1], 0), "L", level=2))
        f += [lin((bb.xmax, zs[i]), (bb.xmax, zs[i + 1]), "h1" if i == 0 else "h2", side="right") for i in range(len(lv))]
        f.append(lin((bb.xmax, lv[-1]), (bb.xmax, zt), "hr", side="right"))
        s = [lin((ys[0], 0), (ys[-1], 0), "W", level=2)] + ([lin((ys[i], 0), (ys[i + 1], 0), None, text=f"{py:g}") for i in range(v["ny"])] if v["ny"] > 1 else [])
        m = 80
        ax = {"front": [((x, -m), (x, lv[-1])) for x in xs], "side": [((y, -m), (y, lv[-1])) for y in ys], "top": [((x, ys[0] - 3 * m), (x, ys[-1] + 3 * m)) for x in xs] + [((xs[0] - 3 * m, y), (xs[-1] + 3 * m, y)) for y in ys]}
        return three_views(bb, front=f, side=s, axis=ax)


class _Steel(Part):
    category, material, color, fit, acc, poly = "架構", "SS400", "#5a7896", False, True, True


@register
class Ladder(_Steel):
    """原点は床上・踏ざんの中央。昇る人は -Y 側、降り口の床の縁は y = 建物側の空き"""
    type, name = "ladder", "垂直はしご"
    params = (P("H", "降り口の床高さ", 4000.0, 600, 10000), P("W", "踏ざんの幅", 450.0, 300, 600), P("gap", "踏ざん〜床の縁", 200.0, 150, 400), P("top", "手掛かり高さ（床から）", 1100.0, 800, 1500),
              P("cage", "背かご", "あり", kind="choice", choices=YN), P("z0", "背かごの下端", 2300.0, 2000, 3000, group="背かご"), P("nk", "壁つなぎの段数", 2, 1, 8, "段", kind="int", snap="int"))
    note_lines = ("踏ざん φ22、間隔 300（JIS B 9713-4）", "背かご 平鋼 50×6、縦さん 40×6×7 本", "壁つなぎは建物側のはりへ固定する", "昇降高さ 3 m 超は背かごか墜落制止用器具の設備を設けること")

    @classmethod
    def build(cls, v):
        lv = [v["H"] * (i + 1) / v["nk"] for i in range(v["nk"])]
        return group(ladder(v["H"], v["W"], v["cage"] == "あり", v["gap"], v["top"], lv, v["z0"]))

    @classmethod
    def views(cls, v):
        bb = rounded(build_shape(cls.type, v).BoundingBox())
        a, H = v["W"] / 2, v["H"]
        c = v["cage"] == "あり" and H + v["top"] - v["z0"] > 600
        n = int((H - 60) // 300)
        z1 = H - 300 * n
        return three_views(bb, front=[lin((-a, 0), (a, 0), "W"), lin((bb.xmax, 0), (bb.xmax, H), "H", side="right"), lin((bb.xmax, H), (bb.xmax, H + v["top"]), "top", side="right"), lin((bb.xmin, 0), (bb.xmin, z1), None, side="left"), lin((bb.xmin, z1), (bb.xmin, H), None, side="left", text=f"300×{n}={300 * n}")],
                           side=[lin((0, 0), (v["gap"], 0), "gap")] + ([lin((bb.ymin, 0), (bb.ymin, v["z0"]), "z0", side="left")] if c else []), top=[lin((0, bb.ymin), (0, 0), None, side="left")] if c else [], axis={"front": [((0, -60), (0, bb.zmax + 60))]})


@register
class Stairs(_Steel):
    """原点は最下段の踏み面先端の真下（床上・幅の中央）。+X へ昇る"""
    type, name = "stairs", "鉄骨階段"
    params = (P("H", "昇り高さ", 2400.0, 400, 6000), P("ang", "傾き", 38.0, 28, 48, "°"), P("W", "踏板の幅", 800.0, 500, 1600), P("rs", "蹴上げ（目標）", 200.0, 150, 240), P("hs", "側板のせい", 250.0, 180, 350), P("ts", "側板厚", 12.0, 6, 25, snap="plate"),
              P("hr", "手すり", "両側", kind="choice", choices=("両側", "右だけ", "左だけ", "なし"), group="手すり"), P("hh", "手すり高さ（段鼻から）", 1000.0, 900, 1200, group="手すり"))

    @staticmethod
    def dims(v):
        """(段数, 蹴上げ, 踏み面, 水平長さ)"""
        n = max(2, round(v["H"] / v["rs"]))
        h = v["H"] / n
        g = h / math.tan(math.radians(v["ang"]))
        return n, h, g, g * n

    @classmethod
    def build(cls, v):
        n, h, g, R = cls.dims(v)
        H, a, t = v["H"], v["W"] / 2, v["ts"]
        k, c = h / g, math.cos(math.radians(v["ang"]))
        cu, cl_ = 45 / c, (v["hs"] - 45) / c
        S = []
        side = [(-cu / k, 0), (cl_ / k, 0), (R, H - cl_), (R, H), ((H - cu) / k, H)]
        for s in (-1, 1):
            S.append(put(plate(side, t), (0, s * a + (t if s > 0 else 0), 0), (0, -1, 0), X))
            y = s * (a + t / 2)
            foot = merge([box(cl_ / k + cu / k + 60, 110, 12, x=(cl_ / k - cu / k) / 2, y=0)]).val()
            S[-1] = S[-1].cut(cq.Solid.makeBox(2 * R, 4 * a, 12, cq.Vector(-R, -2 * a, 0)))
            S.append(foot.moved(cq.Location(cq.Vector(0, y, 0))))
            S += [head(16).moved(cq.Location(cq.Vector(x, y + s * 36, 12))) for x in (-cu / k + 20, cl_ / k - 20)]
            S.append(cq.Solid.makeBox(12, 110, 200, cq.Vector(R, y - 55, H - 230)))          # 上端の取付板
            S += heads(16, [(R - .01, y - s * 32, z) for z in (H - 190, H - 80)], (-1, 0, 0))
        d = g + 30
        nb = max(4, round((d - 40) / 30))
        q = (d - 38 - 5) / nb
        Rr = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        tr = plate(Rr(0, -a + 6, d, a - 6), 25, [Rr(38 + q * i, -a + 12, 38 + q * (i + 1) - 5, a - 12) for i in range(nb)])
        end = cq.Solid.makeBox(d, 6, 70, cq.Vector(0, -3, -45))
        for i in range(1, n):
            p = cq.Location(cq.Vector(g * i - 30, 0, h * i - 25))
            S.append(tr.moved(p))
            for s in (-1, 1):
                S.append(end.moved(p * cq.Location(cq.Vector(0, s * (a - 3), 0))))
                S += [put(head(12), (g * i - 30 + x, s * (a + t), h * i - 45), (0, s, 0), X) for x in (d * .28, d * .78)]
        S.append(cq.Solid.makeBox(150, 2 * a, 6, cq.Vector(R - 30, -a, H - 6)).cut(cq.Solid.makeBox(200, 4 * a, 20, cq.Vector(R, -2 * a, H - 21))))
        S += cls._rails(v)
        return group(S)

    @classmethod
    def _rails(cls, v, void=False):
        n, h, g, R = cls.dims(v)
        a, t, r = v["W"] / 2, v["ts"], PIPE[32][0] / 2
        S, w = [], 0
        c = math.cos(math.radians(v["ang"]))
        for s, f in ((-1, "右"), (1, "左")):
            if v["hr"] in ("なし", f"{'左' if f == '右' else '右'}だけ"):
                continue
            y = s * (a + t + r)
            pts = [(g * .35, y, h * .35), (R, y, v["H"]), (R + 420, y, v["H"])]
            w += rail_void(pts, zb=-120)
            d = unit(np.subtract(pts[1], pts[0]))
            m = max(1, math.ceil((R - g) / 1100))
            ps = [(np.array([x, y, x * h / g]), d) for x in (g * 1.1 + (R - g * 1.6) * i / m for i in range(m + 1))]
            S += rail(pts, 25, v["hh"], v["hh"] - 480, -120 / c, ps, toe=0)
            for p, _ in ps:
                S += [put(head(12), (p[0], y + s * r, p[2] - z), (0, s, 0), X) for z in (30, 90)]
        return w if void else S

    @classmethod
    def mass_factor(cls, v):
        return 1 - cls._rails(v, True) / build_shape(cls.type, v).Volume()

    @classmethod
    def notes(cls, v):
        n, h, g, R = cls.dims(v)
        s = g + 2 * h
        return (f"蹴上げ {h:.1f}×{n} 段、踏み面 {g:.1f}（踏み面＋2×蹴上げ = {s:.0f} mm。JIS B 9713-3 の目安 600〜660{'' if 600 <= s <= 660 else ' を外れています'}）", f"側板 平鋼 {v['hs']:g}×{v['ts']:g}、踏板 グレーチング 25×5@30、段鼻 しま鋼板", "手すり 支柱 32A、上段・中段 25A", "上端は床ばりへ M16、足元は M16 アンカーで固定")

    @classmethod
    def views(cls, v):
        n, h, g, R = cls.dims(v)
        bb = rounded(build_shape(cls.type, v).BoundingBox())
        a = v["W"] / 2
        i = max(1, n // 2)
        return three_views(bb, front=[lin((0, 0), (R, 0), None, text=f"{R:.0f}（{g:.1f}×{n}）"), lin((bb.xmax, 0), (bb.xmax, v["H"]), "H", side="right"), lin((bb.xmin, h * i), (bb.xmin, h * (i + 1)), None, side="left", text=f"{h:.1f}×{n} 段"), note((g * i, h * i), f"傾き {v['ang']:g}°", at=(bb.xmin - 100, v["H"] * .9), key="ang")],
                           side=[lin((-a, 0), (a, 0), "W")] + ([lin((bb.ymax, v["H"]), (bb.ymax, v["H"] + v["hh"]), "hh", side="right")] if v["hr"] != "なし" else []), axis={"top": [((-60, 0), (bb.xmax + 60, 0))], "side": [((0, -60), (0, bb.zmax + 60))]})


@register
class Handrail(_Steel):
    """床の縁に沿う手すり。経路点は床上面の支柱の心"""
    type, name, color = "handrail", "手すり（自由経路）", "#c9a227"
    params = (P("path", "経路点", [[0, 0, 0], [3000, 0, 0], [3000, 1500, 0]], kind="path", tip="床上面での支柱の心。x, y, z を 1 行に 1 点。傾けると階段用になる"), P("h", "高さ", 1100.0, 800, 1500), P("sp", "支柱間隔（上限）", 1200.0, 400, 1500),
              P("dr", "手すり管 呼び径", 25, kind="choice", choices=(20, 25, 32), unit="A"), P("toe", "つま先板の高さ", 100.0, 0, 200, tip="0 でなし"), P("sd", "つま先板の側", "左", kind="choice", choices=("左", "右"), tip="経路の進む向きに見て"))

    @classmethod
    def build(cls, v):
        r = PIPE[POST[v["dr"]]][0] / 2
        b = merge([box(110, 110, 9)]).val()
        ft = [b] + [head(12).moved(cq.Location(cq.Vector(i * 38, j * 38, 9))) for i in (-1, 1) for j in (-1, 1)]
        foot = lambda d: [s.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), math.degrees(math.atan2(d[1], d[0]))) for s in ft]
        if any(abs(unit(np.subtract(b_, a_))[2]) > .95 for a_, b_ in zip(v["path"], v["path"][1:])):
            raise ValueError("手すりの経路に鉛直な区間は使えません")
        return group(rail(v["path"], v["dr"], v["h"], v["h"] - 500, 9, sp=v["sp"], toe=v["toe"], side=1 if v["sd"] == "左" else -1, foot=foot))

    @classmethod
    def mass_factor(cls, v):
        return 1 - rail_void(v["path"], False, v["dr"], v["h"], 0, v["sp"]) / build_shape(cls.type, v).Volume()

    @classmethod
    def notes(cls, v):
        L = sum(math.dist(a, b) for a, b in zip(v["path"], v["path"][1:]))
        return (f"延長 {L:.0f} mm、支柱間隔 {v['sp']:g} mm 以下", f"支柱 {POST[v['dr']]}A、上段・中段 {v['dr']}A（一般構造用鋼管 t{STK}）", "上段・中段・つま先板の間は 500 mm 以下（JIS B 9713-3）", "支柱ベースは M12×4 本、または溶接で固定")

    @classmethod
    def views(cls, v):
        bb = rounded(build_shape(cls.type, v).BoundingBox())
        q = v["path"]
        z = min(p[2] for p in q)
        t = [lin((a[0], a[1]), (b[0], b[1]), "path", text=f"{abs(a[0] - b[0]):.0f}") for a, b in zip(q, q[1:]) if abs(a[0] - b[0]) > 1] + [lin((bb.xmax, a[1]), (bb.xmax, b[1]), "path", side="right", text=f"{abs(a[1] - b[1]):.0f}") for a, b in zip(q, q[1:]) if abs(a[1] - b[1]) > 1]
        return three_views(bb, front=[lin((bb.xmax, z), (bb.xmax, z + v["h"]), "h", side="right")], top=t)


def louver(w, h, t=40.0, p=70.0):
    """通風ルーバ。XZ 面に幅 w・高さ h、-Y へ t 出る"""
    S = [cq.Solid.makeBox(w, t, 20, cq.Vector(-w / 2, -t, z)) for z in (0, h - 20)] + [cq.Solid.makeBox(20, t, h - 40, cq.Vector(x, -t, 20)) for x in (-w / 2, w / 2 - 20)]
    n = max(1, int((h - 50) / p))
    q = (h - 40) / n
    b = put(plate([(-t + 2, 2), (-t + 6, 2), (-2, q * .75), (-6, q * .75)], w - 40), (-w / 2 + 20, 0, 0), X, Y)
    return S + [b.moved(cq.Location(cq.Vector(0, 0, 20 + q * i))) for i in range(n)]


@register
class Enclosure(Part):
    """原点は底面の中央。正面は -Y"""
    type, name, category, material, color, fit, poly = "enclosure", "防音カバー", "架構", "SS400", "#c5ccd0", False, True
    params = (P("L", "長さ", 4200.0, 800, 14000), P("W", "幅", 2200.0, 600, 6000), P("H", "高さ（屋根上面）", 2500.0, 700, 5000), P("tp", "パネル厚", 75.0, 30, 150, tip="鋼板＋吸音材の合計"), P("hb", "土台みぞ形鋼の高さ", 125.0, 50, 300, group="骨組"), P("pw", "パネル幅（上限）", 1000.0, 400, 1500, group="骨組"),
              P("nd", "正面の扉", 2, 0, 6, "枚", "開口", kind="int", snap="int"), P("dw", "扉の幅", 850.0, 450, 1200, group="開口"), P("win", "扉ののぞき窓", "あり", kind="choice", choices=YN, group="開口"), P("lv", "給気ルーバ", "左右", kind="choice", choices=("左右", "左だけ", "右だけ", "なし"), group="開口"),
              P("nf", "屋根の排気フード", 1, 0, 4, "台", "開口", kind="int", snap="int"), P("dp", "配管貫通口 径", 220.0, 0, 900, group="開口", tip="0 でなし。背面の右寄り"))

    @classmethod
    def check(cls, v):
        if v["nd"] and v["nd"] * (v["dw"] + 120) > v["L"] - 160:
            raise ValueError("扉が正面の長さに収まりません。枚数か幅を減らしてください")
        if v["dp"] and v["dp"] + 240 > min(v["L"], v["H"] - v["hb"]) * .8:
            raise ValueError("配管貫通口が大きすぎます")

    @classmethod
    def build(cls, v):
        L, W, H, t, hb = v["L"], v["W"], v["H"], v["tp"], v["hb"]
        c, zr = max(t, 60.0), H - 60
        S = []
        B = lambda lx, ly, lz, x, y, z: cq.Solid.makeBox(lx, ly, lz, cq.Vector(x - lx / 2, y - ly / 2, z))
        ch = lambda L_: plate([(0, 0), (60, 0), (60, 8), (6, 8), (6, hb - 8), (60, hb - 8), (60, hb), (0, hb)], L_)
        for s in (-1, 1):                                                # 土台（みぞ形鋼）
            S.append(put(ch(L), (-L / 2 * s, -s * W / 2, 0), (s, 0, 0), (0, s, 0)))
            S.append(put(ch(W - 120), (s * L / 2, -s * (W / 2 - 60), 0), (0, s, 0), (-s, 0, 0)))
        S += [B(c, c, zr - hb, i * (L - c) / 2, j * (W - c) / 2, hb) for i in (-1, 1) for j in (-1, 1)]          # 隅柱
        def wall(n, o, w, fix=()):
            """面 1 つ。o: 面の中央（外面）、n: 外向き。fix: [(中心, 幅, 種類)] の開口を先に割り付ける"""
            u = np.cross([0, 0, 1.0], n)
            T = lambda q, d, z: tuple(np.asarray(o) + u * q + np.asarray(n) * d + np.array([0, 0, z]))
            P_ = lambda s, q, d, z: put(s, T(q, d, z), Z, tuple(u))      # 局所: X=u, Y=-n... 面に平行
            h = zr - hb
            cuts, pan = sorted(fix), []
            x = -w / 2
            for q, dw, _ in cuts + [(w / 2, 0, None)]:
                a, b = x, q - dw / 2
                if b - a > 60:
                    k = max(1, math.ceil((b - a) / v["pw"]))
                    pan += [(a + (b - a) * (i + .5) / k, (b - a) / k) for i in range(k)]
                elif b - a > 1:
                    S.append(P_(cq.Solid.makeBox(b - a, t, h, cq.Vector(-(b - a) / 2, 0, 0)), (a + b) / 2, -t, hb))
                x = q + dw / 2
            for q, pwid in pan:                                          # 固定パネルと、目地の押え・ボルト
                e = pwid - 6
                S.append(P_(cq.Solid.makeBox(e, t, h - 6, cq.Vector(-e / 2, 0, 0)), q, -t, hb + 3))
                if e > 260:
                    S.append(P_(cq.Solid.makeBox(e - 120, 4, h - 126, cq.Vector(-(e - 120) / 2, 0, 0)), q, 0, hb + 63))
                m = max(2, round(h / 600))
                S.extend(put(head(10), T(q + i * (e / 2 - 28), 0, hb + 60 + (h - 120) * j / m), n, Z) for i in (-1, 1) for j in range(m + 1))
            return P_, T, h
        dn, dw = v["nd"], v["dw"]
        fx = [((i - (dn - 1) / 2) * max(dw + 120, (L - 2 * c) / max(dn, 1)), dw + 90, "d") for i in range(dn)]
        if dn > 1 and dw + 120 > (L - 2 * c) / dn - 1e-6:
            fx = [((i - (dn - 1) / 2) * (dw + 100), dw + 90, "d") for i in range(dn)]
        P_, T, h = wall((0, -1.0, 0), (0, -W / 2, 0), L - 2 * c, fx)
        hd = min(h - 90, 2050.0)
        for q, _, _ in fx:                                               # 扉: 枠・扉・取っ手・蝶番・窓
            fr = plate([(-dw / 2 - 45, 0), (dw / 2 + 45, 0), (dw / 2 + 45, h), (-dw / 2 - 45, h)], t, [[(-dw / 2 - 4, 40), (dw / 2 + 4, 40), (dw / 2 + 4, 48 + hd), (-dw / 2 - 4, 48 + hd)]])
            S.append(put(fr, T(q, -t, hb), (0, -1, 0), X))
            g = [[(-dw * .2, hd * .62), (dw * .2, hd * .62), (dw * .2, hd * .82), (-dw * .2, hd * .82)]] if v["win"] == "あり" else []
            S.append(put(plate([(-dw / 2, 0), (dw / 2, 0), (dw / 2, hd), (-dw / 2, hd)], t + 10, g), T(q, -t, hb + 44), (0, -1, 0), X))
            if g:
                e = 22
                S.append(put(plate([(-dw * .2 - e, hd * .62 - e), (dw * .2 + e, hd * .62 - e), (dw * .2 + e, hd * .82 + e), (-dw * .2 - e, hd * .82 + e)], 8, g), T(q, 10, hb + 44), (0, -1, 0), X))
                S.append(put(plate(g[0], 8), T(q, -10, hb + 44), (0, -1, 0), X))
            x = q + dw / 2 - 75
            S += [B(46, 14, 190, x, -W / 2 - 17, hb + 44 + hd * .44), B(22, 46, 22, x, -W / 2 - 47, hb + 44 + hd * .44 + 120), B(150, 18, 24, x - 52, -W / 2 - 79, hb + 44 + hd * .44 + 119)]
            for z in (.12, .5, .88):
                S += [cq.Solid.makeCylinder(11, 120, cq.Vector(q - dw / 2 - 4, -W / 2 - 21, hb + 44 + hd * z - 60)), B(38, 8, 96, q - dw / 2 - 27, -W / 2 - 4, hb + 44 + hd * z - 48), B(38, 8, 96, q - dw / 2 + 27, -W / 2 - 14, hb + 44 + hd * z - 48)]
            if h - hd - 48 > 170:
                S.append(B(dw, 5, h - hd - 48 - 100, q, -W / 2 - 2.5, hb + hd + 98))
        S_ = len(S)
        P_, T, h = wall((0, 1.0, 0), (0, W / 2, 0), L - 2 * c)
        if v["dp"]:                                                      # 配管貫通口（二つ割りの閉止板とゴム輪）
            r, x, z = v["dp"] / 2, L * .5 - c - max(v["dp"], 320) / 2 - 170, hb + h * .35 + v["dp"] / 4
            for s in range(S_, len(S)):
                if S[s].BoundingBox().ymax > W / 2 - t - 1:
                    S[s] = S[s].cut(cq.Solid.makeCylinder(r + 40, 3 * t, cq.Vector(x, W / 2 + t, z), cq.Vector(0, -1, 0)))
            k = r + 110
            S += [cyl_dir(k, 8, (x, W / 2 + 4, z), Y).cut(cyl_dir(r + 12, 30, (x, W / 2 - 5, z), Y)).cut(box(3, 40, 3 * k, x=x, y=W / 2 + 8, z=z - 1.5 * k)).val(), cyl_dir(r + 40, 26, (x, W / 2 + 12, z), Y).cut(cyl_dir(r, 60, (x, W / 2 - 5, z), Y)).val()]
            S += [put(head(12), (x + (k - 24) * math.cos(a), W / 2 + 12, z + (k - 24) * math.sin(a)), Y, Z) for a in (math.radians(22.5 + 45 * i) for i in range(8))]
        for s, f in ((-1, "左"), (1, "右")):
            P_, T, h = wall((float(s), 0, 0), (s * L / 2, 0, 0), W - 2 * c)
            if v["lv"] == "左右" or v["lv"][0] == f:
                w, k = min((W - 2 * c) * .62, 1200), min(h * .4, 850)
                S += [put(q, (s * (L / 2 + 4), 0, hb + 130), Z, (0, s, 0)) for q in louver(w, k, 60, 75)]
                S += [put(plate([(0, 0), (0, -6), (130, 49), (130, 55)], w + 80), (s * (L / 2 + 4), -s * (w / 2 + 40), hb + 130 + k + 70), (0, s, 0), (s, 0, 0))]
        # 屋根: パネル、水切り、吊り金具、排気フード
        n = max(1, math.ceil(L / v["pw"]))
        S += [B(L / n - 4, W + 60, 56, -L / 2 + L * (i + .5) / n, 0, zr) for i in range(n)]
        S += [B(30, W + 60, 22, -L / 2 + L * i / n, 0, H - 4) for i in range(1, n)]
        S += [B(L + 60, 6, 74, 0, s * (W / 2 + 33), zr - 18) for s in (-1, 1)] + [B(28, W + 60, 56, s * (L / 2 + 12), 0, zr) for s in (-1, 1)]
        ring = cq.Solid.makeTorus(24, 7, cq.Vector(0, 0, 38), cq.Vector(1, 0, 0))
        S += [merge([cyl(17, 16, 0), ring]).val().moved(cq.Location(cq.Vector(i * L * .4, j * (W / 2 - 60), H - 4))) for i in (-1, 1) for j in (-1, 1)]
        for i in range(v["nf"]):
            x = -L / 2 + L * (i + .5) / v["nf"] + (L / n / 2 if v["nf"] == 1 and n % 2 == 0 else 0)
            a, hh = min(W * .42, 850.0, L / v["nf"] * .7), 420.0
            z = H + 18
            S += [B(a + 90, a + 90, 24, x, 0, H - 4), B(a + 60, a + 60, 40, x, 0, z + 2 + hh), B(a - 30, a - 30, hh, x, 0, z + 2)]
            S += [B(26, 26, hh, x + q * (a / 2 - 13 + 14), y * (a / 2 - 13 + 14), z + 2) for q in (-1, 1) for y in (-1, 1)]
            for k in range(4):
                m = k * math.pi / 2
                d = (math.cos(m), math.sin(m), 0)
                S += [put(plate([(0, 0), (4, 0), (30, 46), (26, 46)], a - 34), (x + d[0] * (a / 2 - 14) + d[1] * (a / 2 - 17), d[1] * (a / 2 - 14) - d[0] * (a / 2 - 17), z + 12 + 66 * j), (-d[1], d[0], 0), (-d[0], -d[1], 0)).mirror("XY", cq.Vector(0, 0, z + 35 + 66 * j)) for j in range(int((hh - 20) // 66))]
        S += [B(260, 4, 130, -L * .5 + c + 230, -W / 2 - 6, H * .8 if H > 1500 else H * .6)] if not dn or fx[0][0] - fx[0][1] / 2 > -L / 2 + c + 380 else []
        return group(S)

    @classmethod
    def mass_factor(cls, v):
        return .16                                                       # パネルの大半は吸音材

    @classmethod
    def notes(cls, v):
        return (f"パネル厚 {v['tp']:g}（外板 鋼板 1.6・吸音材・多孔板）、目地はゴムシール", f"扉 {v['nd']} 枚（有効幅 {v['dw']:g}、内側から開くこと）" if v["nd"] else "扉なし", "給排気の開口は発熱量から決めた風量で確認すること", "外形は概略。ガス検知・消火・照明は仕様書による")

    @classmethod
    def views(cls, v):
        bb = rounded(build_shape(cls.type, v).BoundingBox())
        L, W, H = v["L"], v["W"], v["H"]
        return three_views(bb, front=[lin((-L / 2, 0), (L / 2, 0), "L"), lin((bb.xmax, 0), (bb.xmax, H), "H", side="right"), lin((bb.xmin, 0), (bb.xmin, v["hb"]), "hb", side="left")], side=[lin((-W / 2, 0), (W / 2, 0), "W")], axis={"side": [((0, -60), (0, bb.zmax + 60))], "top": [((bb.xmin - 60, 0), (bb.xmax + 60, 0))]})
