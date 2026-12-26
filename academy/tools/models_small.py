"""受入検査と台板の 3D モデル（圧力計・弁 3 台・溶接済み配管・台板）を web/models/*.bin に書き出す。
使い方: python academy/tools/models_small.py [gauge valve pipe base]
見る人の側（手前）が −Y、右が +X、上が +Z。単位 mm。寸法は教育用の仮設定で、実製品の寸法ではない"""
import math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_models import cq, tessellate, write  # noqa: E402

A = np.array
WELD, WOOD = ("溶接ビード", "#b08d57"), ("枕木", "#b99a6b")


def cyl(p, d, r, h, r2=None):
    p, d = cq.Vector(*p), cq.Vector(*d)
    return cq.Solid.makeCylinder(r, h, p, d) if r2 is None else cq.Solid.makeCone(r, r2, h, p, d)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))


def fuse(*s):
    r = s[0].fuse(*s[1:]).clean() if len(s) > 1 else s[0]
    return r


def ngon(p, d, af, h, n=6):
    """二面幅 af の六角・四角の柱"""
    x = cq.Vector(1, 0, 0) if abs(d[0]) < .5 else cq.Vector(0, 1, 0)
    return cq.Workplane(cq.Plane(cq.Vector(*p), x, cq.Vector(*d))).polygon(n, af / math.cos(math.pi / n)).extrude(h).val()


def poly(pl, pts, h):
    return cq.Workplane(pl).polyline(pts).close().extrude(h).val()


def arrow(x, y, z, s, h, d=(0, -1, 0), xd=(1, 0, 0)):
    """鋳出しの矢印。xd の向きを指す"""
    return poly(cq.Plane(cq.Vector(x, y, z), cq.Vector(*xd), cq.Vector(*d)), [(-s, -.18 * s), (.2 * s, -.18 * s), (.2 * s, -.5 * s), (s, 0), (.2 * s, .5 * s), (.2 * s, .18 * s), (-s, .18 * s)], h)


class Model:
    def __init__(self):
        self.g = {}

    def add(self, part, *shapes, tol=.12, ang=.3, edges=True):
        for s in shapes:
            m = tessellate(s, tol, ang)
            self.mesh(part, m["v"], m["n"], m["t"], m["e"] if edges else [])

    def mesh(self, part, v, n, t, e=()):
        g = self.g.setdefault(part, [[], [], [], [], 0])
        g[0].append(v); g[1].append(n); g[2].append(t + g[4]); g[3] += list(e); g[4] += len(v)

    def bead(self, path, U, V, sec, closed=False, wave=.13, part=WELD):
        """溶接ビード。path に沿って断面 sec（U, V 方向の点の列）を流し、1 点おきに少しやせさせて波目を作る"""
        path = A(path, float); n, k = len(path), len(sec); U, V = np.broadcast_to(A(U, float), (n, 3)), np.broadcast_to(A(V, float), (n, 3))
        s = A(sec, float); q = 1 - wave * (np.arange(n) % 2)
        v = (path[:, None] + (s[None, :, 0] * q[:, None])[..., None] * U[:, None] + (s[None, :, 1] * q[:, None])[..., None] * V[:, None]).reshape(-1, 3)
        t = []
        for i in range(n if closed else n - 1):
            a, b = i * k, (i + 1) % n * k
            for j in range(k - 1):
                t += [(a + j, b + j, b + j + 1), (a + j, b + j + 1, a + j + 1)]
        t = A(t); f = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); nr = np.zeros_like(v)
        for j in range(3):
            np.add.at(nr, t[:, j], f)
        out = (U * s[:, 0].mean() + V * max(s[:, 1].mean(), .1)).repeat(k, 0)
        if (nr * out).sum() < 0:
            nr, t = -nr, t[:, ::-1]
        self.mesh(part, v, nr / np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-9), t)

    def ring(self, c, ax, r, sec, n=64, side=1):
        """円周の溶接。U = 軸方向（side で向き）、V = 半径の外向き。n は偶数"""
        ax = A(ax, float); e1 = A([0, 0, 1.]) if abs(ax[2]) < .5 else A([1., 0, 0]); e2 = np.cross(ax, e1); q = np.arange(n) / n * 2 * np.pi
        d = np.cos(q)[:, None] * e1 + np.sin(q)[:, None] * e2
        self.bead(A(c, float) + r * d, ax * side, d, sec, True)

    def line(self, a, b, u, v, sec, pitch=7):
        a, b = A(a, float), A(b, float); n = max(2, int(np.linalg.norm(b - a) / pitch))
        self.bead(a + (b - a) * np.linspace(0, 1, n + 1)[:, None], u, v, sec)

    def save(self, name, values):
        P, N, T, E, G, off, s = [], [], [], [], [], 0, 0
        for (nm, c), g in self.g.items():
            t = np.concatenate(g[2]) + off; P += g[0]; N += g[1]; E += g[3]; T.append(t); G.append(dict(n=nm, c=c, s=s, k=len(t) * 3)); s += len(t) * 3; off += g[4]
        P, N, T = map(np.concatenate, (P, N, T))
        write(name, name, values, dict(v=P, n=N, t=T, e=E, bbox=[*P.min(0), *P.max(0)]), G)


fillet = lambda a, b=None: [(a, -.4), (.72 * a, .42 * (b or a)), (.42 * a, .72 * (b or a)), (-.4, b or a)]      # すみ肉（少しふくらむ）
butt = lambda w, h: [(-w / 2, -.4), (-w * .3, h * .72), (0, h), (w * .3, h * .72), (w / 2, -.4)]                # 突合せの余盛


# ---- 圧力計（φ100、下出し G1/2B） ----
def gauge():
    m = Model(); y0 = 3
    case = cq.Workplane("XZ", origin=(0, 22, 0)).circle(52).extrude(38).faces(">Y").edges().fillet(5).val()                       # y −16〜22
    case = case.cut(cyl((0, -17, 0), (0, 1, 0), 48.5, 9))
    m.add(("ケース", "#3c4a50"), fuse(case, cyl((0, y0, -66), (0, 0, 1), 10.4, 18)), ang=.27)
    m.add(("前縁の輪（ベゼル）", "#c3cbcd"), cq.Workplane("XZ", origin=(0, -10, 0)).circle(55).circle(47).extrude(11).edges("<Y").chamfer(2.4).val(), ang=.16)
    m.add(("文字盤", "#f6f7f4"), cyl((0, -9.5, 0), (0, 1, 0), 48.4, 1.2), ang=.24)
    ink, at = [], lambda k, r: (r * math.sin(math.radians(-135 + 270 * k)), r * math.cos(math.radians(-135 + 270 * k)))
    face = cq.Workplane("XZ", origin=(0, -9.4, 0))
    for i in range(1, 9):                                                                                                       # 0 の線は描かない（ゼロ点のずれは、目盛の絵で読ませる）
        x, z = at(i / 8, 38); ink.append(face.center(x, z).transformed(rotate=(0, 0, 135 - 270 * i / 8)).rect(1.4 if i % 2 else 2.2, 8).extrude(.5).val())
    for t, k in (("0.4", .25), ("0.8", .5), ("1.2", .75), ("1.6", 1)):
        x, z = at(k, 27.5); ink.append(face.center(x, z).text(t, 7.5, .5).val())
    ink.append(face.center(0, -20).text("MPa", 7, .5).val())
    m.add(("目盛・文字", "#1c2a30"), *ink, edges=False, tol=.3, ang=1.2)
    a = math.radians(225); c, s = math.cos(a), math.sin(a); rot = lambda p, q: (p * c + q * s, -p * s + q * c)
    m.add(("指針", "#b8402c"), poly(cq.Plane((0, -11.5, 0), (1, 0, 0), (0, -1, 0)), [rot(*p) for p in ((-2.2, -12), (2.2, -12), (1.5, 10), (.4, 41), (-.4, 41), (-1.5, 10))], 1), cyl((0, -10, 0), (0, -1, 0), 4.5, 3.4))
    th, z = [(0, -98), (8.6, -98)], -97.2                                                                                       # G1/2（外径 20.955、山 1.814）
    while z + 1.814 < -78:
        th += [(9.35, z), (10.45, z + .907)]; z += 1.814
    th += [(9.35, z), (9.35, -76), (0, -76)]
    m.add(("ねじ部 G1/2", "#c9a24a"), cq.Workplane("XZ", origin=(0, y0, 0)).polyline(th).close().revolve(360, (0, 0, 0), (0, 1, 0)).val(), cyl((0, y0, -101), (0, 0, 1), 3, 3.4), ang=.42)
    m.add(("六角部", "#d8b765"), ngon((0, y0, -78), (0, 0, 1), 22, 13))
    m.add(("吹出し口", "#cf6a3a"), cyl((0, 21.8, 26), (0, 1, 0), 12, 2), ang=.2)
    m.add(("裏の銘板", "#e3e6e2"), box(-24, 24, 21.8, 22.7, -26, 2))
    m.save("gauge", dict(dial=100, conn="G1/2B", max=1.6, unit="MPa"))


# ---- 弁 3 台 ----
CAST, FORGE, TRIM, BOLT, ARW, TAG = ("鋳物の弁箱", "#7f949b"), ("鍛造の弁箱", "#9aa6a4"), ("弁体（半月板・円板）", "#dfc98f"), ("ボルト", "#5d686d"), ("流れの矢印", "#e9eeee"), ("銘板", "#eadfb8")


def bolts(m, c, r, n, s, h, a0=.5):
    for i in range(n):
        a = (i + a0) * 2 * math.pi / n; m.add(BOLT, ngon((c[0] + r * math.cos(a), c[1] + r * math.sin(a), c[2]), (0, 0, 1), s, h), ang=1.2, tol=.5)


def drilled(s, c, ax, pcd, n, d, t):
    ax = A(ax, float); e1 = A([0, 0, 1.]); e2 = np.cross(ax, e1)
    return s.cut(*[cyl(tuple(A(c) + pcd / 2 * (math.cos((i + .5) * 2 * math.pi / n) * e1 + math.sin((i + .5) * 2 * math.pi / n) * e2)), tuple(ax), d / 2, t) for i in range(n)])


def valve():
    m = Model()
    m.add(("受入の台", "#a9b3ae"), box(-350, 350, -150, 150, -18, 0))
    # 左: スイング逆止弁 80A 10K。面間 240、流れは左から右
    X, Z = -205, 106; X1 = (1, 0, 0)
    b = fuse(cyl((X - 118, 0, Z), X1, 92.5, 18), cyl((X + 100, 0, Z), X1, 92.5, 18), cyl((X - 120, 0, Z), X1, 63, 4), cyl((X + 116, 0, Z), X1, 63, 4), cyl((X - 102, 0, Z), X1, 52, 204), cyl((X - 78, 0, Z), X1, 52, 30, 66), cyl((X - 48, 0, Z), X1, 66, 96), cyl((X + 48, 0, Z), X1, 66, 30, 52), cyl((X, 0, Z), (0, 0, 1), 60, 96), cyl((X, 0, Z + 92), (0, 0, 1), 80, 16))
    b = b.cut(cyl((X - 121, 0, Z), X1, 40, 242), cyl((X, 0, Z), (0, 0, 1), 48, 100))
    m.add(CAST, drilled(drilled(b, (X - 121, 0, Z), X1, 150, 8, 19, 25), (X + 98, 0, Z), X1, 150, 8, 19, 25).clean(), ang=.36)
    m.add(("ボルトカバー", "#8fa5ab"), fuse(cyl((X, 0, Z + 109.5), (0, 0, 1), 80, 15), cyl((X, 0, Z + 124), (0, 0, 1), 46, 9, 38)), ang=.33)
    bolts(m, (X, 0, Z + 124.5), 68, 8, 19, 11)
    m.add(TRIM, cyl((X - 20, 0, Z), (1, 0, .12), 45, 9), ang=.3)
    m.add(BOLT, cyl((X - 20, -56, Z + 62), (0, -1, 0), 13, 12), ngon((X - 20, -68, Z + 62), (0, -1, 0), 19, 9), ang=.4)
    m.add(ARW, arrow(X, -60, Z - 4, 34, 8.5))
    m.add(TAG, box(X + 2, X + 46, -61.5, -40, Z + 60, Z + 82))
    m.add(WOOD, *[poly(cq.Plane((X + dx - 14, 0, 0), (0, 1, 0), (1, 0, 0)), [(s * 38, 0), (s * 92, 0), (s * 92, 46), (s * 80, 46)], 28) for dx in (-105, 105) for s in (-1, 1)])
    # 中: リフト逆止弁 25A ソケット溶接端
    X, Z = 45, 40
    b = fuse(cyl((X - 63.5, 0, Z), X1, 23, 127), cyl((X, 0, 4), (0, 0, 1), 28, Z + 40), cq.Workplane("XY", origin=(X, 0, Z + 40)).rect(72, 60).extrude(13).edges("|Z").fillet(10).val())
    b = b.cut(cyl((X - 64, 0, Z), X1, 12.5, 128), cyl((X - 64, 0, Z), X1, 17.2, 13.5), cyl((X + 50, 0, Z), X1, 17.2, 14))
    m.add(FORGE, b.clean(), ang=.36)
    m.add(("小さいカバー", "#aab7b4"), cq.Workplane("XY", origin=(X, 0, Z + 54)).rect(72, 60).extrude(13).edges("|Z").fillet(10).val(), ang=.3)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.add(BOLT, ngon((X + sx * 26, sy * 20, Z + 67), (0, 0, 1), 13, 8), ang=.6)
    m.add(TAG, box(X - 13, X + 13, -11, 11, Z + 66.5, Z + 68))
    m.add(ARW, arrow(X, -24, Z + 6, 19, 5.8))
    m.add(WOOD, box(X - 60, X - 38, -30, 30, 0, 17.3), box(X + 38, X + 60, -30, 30, 0, 17.3))
    # 右: ウエハー形デュアルプレート逆止弁 100A。流れは奥から手前（手前が出口。ばねとヒンジが見える側）
    X, Z = 235, 96; Y = (0, 1, 0)
    b = cyl((X, -36.5, Z), Y, 79.5, 73).cut(cyl((X, -37, Z), Y, 54, 44), cyl((X, 6, Z), Y, 46, 40))
    m.add(CAST, b, ang=.28)
    m.add(("フランジに当たる面", "#d5dadb"), cq.Workplane("XZ", origin=(X, -36.2, Z)).circle(74).circle(58).extrude(1.3).val(), ang=.26)
    half = cyl((X, 1, Z), Y, 52, 6)
    m.add(TRIM, half.intersect(box(X + 5, X + 60, -5, 10, Z - 60, Z + 60)), half.intersect(box(X - 60, X - 5, -5, 10, Z - 60, Z + 60)), *[box(min(X + s * 5, X + s * 34), max(X + s * 5, X + s * 34), -5, 1, z, z + 9) for s in (-1, 1) for z in (Z - 31, Z + 22)], ang=.2)
    m.add(("ヒンジ軸", "#6d777a"), cyl((X, -8, Z - 55), (0, 0, 1), 3.6, 110))
    m.add(("ばね", "#c9853a"), *[cyl((X, -8, Z + z), (0, 0, 1), 7.5, 3.4) for z in (-16, -11, -6, -1, 4, 9, 14)], *[box(X + s * 6 - 1.5, X + s * 6 + 28 * s, -4, -1.5, Z + z, Z + z + 3) if s > 0 else box(X - 34, X - 5.5, -4, -1.5, Z + z, Z + z + 3) for s, z in ((1, 14), (-1, -16))], ang=.8, edges=False)
    d = (.7071, 0, .7071)
    m.add(ARW, arrow(X + 78 * d[0], 0, Z + 78 * d[2], 20, 4, d, (0, -1, 0)))
    m.add(TAG, box(X - 20, X + 20, -14, 12, Z + 76, Z + 81.5))
    m.add(WOOD, *[poly(cq.Plane((X, 32, 0), (1, 0, 0), (0, -1, 0)), [(s * 24, 0), (s * 88, 0), (s * 88, 60), (s * 74, 60)], 64) for s in (1, -1)])
    m.save("valve", dict(swing="80A", lift="25A", wafer="100A"))


# ---- 溶接済みの配管 ----
def pipe():
    m = Model(); X1, Z1 = (1, 0, 0), (0, 0, 1); RO, RI, bo, bi = 44.55, 39.05, 17., 12.5                                        # 80A 肉厚 5.5、25A 肉厚 4.5
    PIPE, FL, SM, FIT = ("本管 80A", "#8fa3a9"), ("80A フランジ", "#aebcc0"), ("枝管 25A", "#9db0b0"), ("ソケット継手・フランジ", "#c0c9c4")
    L, sb, wn, xb, zb = 1000, 7, 955, 420, 172                                                                                  # 全長、管端の引込み、突合せ溶接の位置、枝の位置、枝の高さ
    m.add(PIPE, cyl((sb, 0, 0), X1, RO, wn - sb).cut(cyl((sb - 1, 0, 0), X1, RI, wn), cyl((xb, 0, 0), Z1, bi, 60)), ang=.2)
    so = fuse(cyl((2, 0, 0), X1, 92.5, 16), cyl((0, 0, 0), X1, 63, 3)).cut(cyl((-1, 0, 0), X1, 45.3, 30))
    w = fuse(cyl((L - 18, 0, 0), X1, 92.5, 16), cyl((L - 3, 0, 0), X1, 63, 3), cyl((wn + 8, 0, 0), X1, RO, L - 18 - wn - 8, 58), cyl((wn, 0, 0), X1, RO, 8.5)).cut(cyl((wn - 1, 0, 0), X1, RI, 60))
    m.add(FL, drilled(so, (-1, 0, 0), X1, 150, 8, 19, 30), drilled(w, (L - 20, 0, 0), X1, 150, 8, 19, 30).clean(), ang=.26)
    m.add(SM, cyl((xb, 0, 38), Z1, bo, zb - 22 - 1.6 - 38).cut(cyl((xb, 0, 30), Z1, bi, 200), cyl((0, 0, 0), X1, RO - 1, 900)), cyl((xb + 23.6, 0, zb), X1, bo, 700 - 15 - xb - 23.6 + 11.4 - 1.6).cut(cyl((xb, 0, zb), X1, bi, 400)), ang=.26)
    e = fuse(cyl((xb, 0, zb - 35), Z1, 23.5, 35), cyl((xb, 0, zb), X1, 23.5, 35), cq.Solid.makeSphere(23.5, cq.Vector(xb, 0, zb), cq.Vector(0, 0, 1), -90, 90, 360)).cut(cyl((xb, 0, zb - 36), Z1, 17.3, 14), cyl((xb + 22, 0, zb), X1, 17.3, 14), cyl((xb, 0, zb - 36), Z1, bi, 36), cyl((xb, 0, zb), X1, bi, 36))
    f = fuse(cyl((688, 0, zb), X1, 62.5, 11), cyl((698, 0, zb), X1, 33.5, 2), cyl((680, 0, zb), X1, 25, 9)).cut(cyl((679, 0, zb), X1, 17.3, 14), cyl((679, 0, zb), X1, bi, 30))
    m.add(FIT, e.clean(), drilled(f, (679, 0, zb), X1, 90, 4, 19, 30).clean(), ang=.24)
    m.ring((18, 0, 0), X1, RO, fillet(8, 8), 72)                                                                                # W1 スリッポン外側
    m.ring((sb, 0, 0), X1, 45.3, [(.4, -6), (-2.2, -4.6), (-4.4, -2.4), (-5, .4)], 64)                                            # W2 スリッポン内側（フランジ面の手前で止まる）
    m.ring((wn, 0, 0), X1, RO, butt(13, 2), 72)                                                                                 # W3 突合せ
    q = np.arange(56) / 56 * 2 * np.pi; r = bo; d = np.stack([np.cos(q), np.sin(q), 0 * q], 1); z = np.sqrt(RO ** 2 - (r * d[:, 1]) ** 2)  # W4 枝の付け根（鞍形）
    t = d.copy(); t[:, 2] = -(r + 7) * d[:, 1] ** 2 / z; t /= np.linalg.norm(t, axis=1, keepdims=True)
    m.bead(np.stack([xb + r * d[:, 0], r * d[:, 1], z], 1), t, [0, 0, 1], fillet(7.5, 8), True)
    m.ring((xb, 0, zb - 35), Z1, bo, fillet(6.5, 6), 40, -1)                                                                    # W5 エルボ下
    m.ring((xb + 35, 0, zb), X1, bo, fillet(6.5, 6), 40)                                                                        # W6 エルボ横
    m.ring((680, 0, zb), X1, bo, fillet(6.5, 6.5), 40, -1)                                                                      # W7 ソケットフランジ
    m.add(WOOD, *[box(x - 28, x + 28, -70, 70, -96, -62).fuse(*[poly(cq.Plane((x - 28, 0, -62), (0, 1, 0), (1, 0, 0)), [(s * 18, 0), (s * 70, 0), (s * 70, 34), (s * 52, 34)], 56) for s in (1, -1)]).clean() for x in (190, 800)])
    m.save("pipe", dict(L=L, D="80A", b="25A"))


# ---- 台板 ----
def beam(axis, a, b, c, web=None, H=200, B=200, tw=8, tf=12):
    """H 形鋼。axis 'x' は y=c、'y' は x=c。web を渡すと、ウェブだけその長さまで伸ばす（端の切欠き）"""
    w = web or (a, b); f = lambda z0, z1: box(a, b, c - B / 2, c + B / 2, z0, z1) if axis == "x" else box(c - B / 2, c + B / 2, a, b, z0, z1)
    k = box(*w, c - tw / 2, c + tw / 2, tf - 1, H - tf + 1) if axis == "x" else box(c - tw / 2, c + tw / 2, *w, tf - 1, H - tf + 1)
    return fuse(f(0, tf), f(H - tf, H), k)


def base():
    m = Model(); PAINT, PADC, RIB, MACH, LUG = ("枠（塗装）", "#5f8791"), ("座（塗装した側面）", "#54777f"), ("補強リブ", "#6b949d"), ("加工面", "#dfe5e6"), ("吊り耳", "#d9a53a")
    ym, yb, pads = 450, 220, [(x, s * 450, 220, 180, 500, 27) for x in (-900, -330) for s in (-1, 1)] + [(x, s * 220, 200, 180, 270, 22) for x in (450, 880) for s in (-1, 1)]
    cross, zt = (-1100, -120, 240, 1100), 228
    frame = [beam("x", -1200, 1200, s * ym) for s in (-1, 1)] + [beam("y", -350, 350, x, (-446, 446)) for x in cross] + [beam("x", 340, 1000, s * yb, (244, 1096)) for s in (-1, 1)]
    sg = lambda v: 1 if v > 0 else -1
    holes = [cyl((x, sg(y) * h, 150), (0, 0, 1), d / 2, 90) for x, y, _, _, h, d in pads]
    anchor = [cyl((x, s * 505, -5), (0, 0, 1), 16, 30) for x in (-1050, -560, 100, 1050) for s in (-1, 1)]
    m.add(PAINT, fuse(*frame).cut(*holes, *anchor).clean(), tol=.5, ang=.5)
    for (x, y, l, b, h, d), hc in zip(pads, holes):
        m.add(PADC, box(x - l / 2, x + l / 2, y - b / 2, y + b / 2, 200, zt - 1.5).cut(hc), tol=.4, ang=.4, edges=False)
        m.add(MACH, box(x - l / 2, x + l / 2, y - b / 2, y + b / 2, zt - 1.5, zt).cut(hc), tol=.4, ang=.4)
        c, x0, x1, y0, y1 = fillet(9), x - l / 2, x + l / 2, y - b / 2, y + b / 2
        for a, e, u in (((x0, y0), (x1, y0), (0, -1, 0)), ((x1, y0), (x1, y1), (1, 0, 0)), ((x1, y1), (x0, y1), (0, 1, 0)), ((x0, y1), (x0, y0), (-1, 0, 0))):
            m.line((*a, 200), (*e, 200), u, (0, 0, 1), c, 13)
        for dx in (-70, 70):                                                                                                    # 座の下のリブ（ウェブの両側）
            for s in (-1, 1):
                a, e = y + s * 4, y + s * 92; m.add(RIB, box(x + dx - 5, x + dx + 5, min(a, e), max(a, e), 12, 188))
                if s == sg(y) or abs(y) < 300:
                    m.line((x + dx + 5, a, 12), (x + dx + 5, a, 188), (0, s, 0), (1, 0, 0), fillet(6), 16)
                    m.line((x + dx + 5, a, 12), (x + dx + 5, e, 12), (0, 0, 1), (1, 0, 0), fillet(6), 16)
    for x in cross:                                                                                                             # 横梁と主桁のつなぎ
        for s in (-1, 1):
            m.line((x - 100, s * 350, 200), (x + 100, s * 350, 200), (0, 1, 0), (0, 0, 1), butt(15, 3), 13)
            for t in (-1, 1):
                m.line((x + t * 4, s * 446, 12), (x + t * 4, s * 446, 188), (0, -s, 0), (t, 0, 0), fillet(7), 16)
    for s in (-1, 1):
        for x, t in ((340, 1), (1000, -1)):                                                                                     # 電動機側の縦梁のつなぎ
            m.line((x, s * yb - 100, 200), (x, s * yb + 100, 200), (1, 0, 0), (0, 0, 1), butt(15, 3), 13)
            for q in (-1, 1):
                m.line((x - t * 96, s * yb + q * 4, 12), (x - t * 96, s * yb + q * 4, 188), (t, 0, 0), (0, q, 0), fillet(7), 16)
        for x in (-1130, 1130):                                                                                                 # 吊り耳（ウェブの真上）
            y = s * ym; m.add(LUG, cq.Workplane("XZ", origin=(x, y + 11, 0)).moveTo(-60, 200).lineTo(60, 200).lineTo(45, 265).threePointArc((0, 310), (-45, 265)).close().extrude(22).val().cut(cyl((x, y - 20, 265), (0, 1, 0), 22, 40)), tol=.4, ang=.3)
            for q in (-1, 1):
                m.line((x - 60, y + q * 11, 200), (x + 60, y + q * 11, 200), (0, q, 0), (0, 0, 1), fillet(9), 11)
    m.add(("銘板", "#eadfb8"), box(-60, 60, -457, -453.8, 70, 140))
    m.add(("接地端子", "#c98d4a"), cyl((-1165, -454, 60), (0, -1, 0), 17, 30), cyl((1165, 454, 60), (0, 1, 0), 17, 30), ang=.4)
    m.save("base", dict(L=2400, W=1100, H=zt))


if __name__ == "__main__":
    for k in ("gauge", "valve", "pipe", "base"):
        if len(sys.argv) < 2 or k in sys.argv[1:]:
            globals()[k]()
