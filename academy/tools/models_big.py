"""出張検査の 3D モデル（gearbox / hx / motor / screw）を web/models に書き出す。
使い方: python academy/tools/models_big.py [名前 …]   寸法は教育用の仮設定で、実製品の寸法ではない。単位 mm、Z が上"""
import math, sys
import numpy as np
import export_models as E
from export_models import cq, tessellate, write, outside, build_shape, REGISTRY

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
mX, mY = (-1, 0, 0), (0, -1, 0)
MACH, DARKC, STEELC, BOLTC, WOOD = "#e3e9e9", "#27363c", "#b4bfc2", "#7d868a", "#b99a6b"


# ---- 形の道具 ----
def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl(p, d, r, h, ri=0):
    """p から d の向きへ伸びる丸棒（ri>0 で管）"""
    s = cq.Solid.makeCylinder(r, h, cq.Vector(*p), cq.Vector(*d))
    return cq.Workplane().add(s.cut(cq.Solid.makeCylinder(ri, h + 2, cq.Vector(*(np.array(p) - np.array(d, float))), cq.Vector(*d))) if ri else s)


def cone(p, d, r0, r1, h):
    return cq.Workplane().add(cq.Solid.makeCone(r0, r1, h, cq.Vector(*p), cq.Vector(*d)))


def torus(p, d, R, r):
    return cq.Workplane().add(cq.Solid.makeTorus(R, r, cq.Vector(*p), cq.Vector(*d)))


def prism(plane, pts, a, b):
    """plane の点列を、法線方向 a から b まで押し出す"""
    return cq.Workplane(plane).workplane(offset=a).polyline(pts).close().extrude(b - a)


def fuse(*w):
    r = w[0].val().fuse(*[q for k in w[1:] for q in k.vals()]) if len(w) > 1 else w[0].val()
    return cq.Workplane().add(r)


def radius(f):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    return round(BRepAdaptor_Surface(f.wrapped).Cylinder().Radius(), 3) if f.geomType() == "CYLINDER" else 0


def comp(w):
    return cq.Workplane().add(cq.Compound.makeCompound([s for q in w for s in q.vals()]))


def cut(a, *w):
    return cq.Workplane().add(a.val().cut(*[q for k in w for q in k.vals()]))


def ring_pts(c, d, pcd, n, ph=.5):
    """中心 c、軸 d（X/Y/Z）の円周上の n 点"""
    c = np.array(c, float); u, v = [np.array(q, float) for q in {0: (Y, Z), 1: (Z, X), 2: (X, Y)}[int(np.argmax(np.abs(d)))]]
    return [tuple(c + pcd / 2 * (math.cos(a) * u + math.sin(a) * v)) for a in (2 * math.pi * (i + ph) / n for i in range(n))]


def flg(p, d, od, t, ri, pcd, n, dh):
    """p が座面、d の向きへ厚さ t のフランジ"""
    q = np.array(p, float) - np.array(d, float)
    return cut(cyl(p, d, od / 2, t), cyl(q, d, ri, t + 2), *[cyl(np.array(k) - np.array(d, float), d, dh / 2, t + 2) for k in ring_pts(p, d, pcd, n)])


def hexes(pts, d, af, h):
    pl = lambda p: cq.Plane(origin=tuple(map(float, p)), xDir=(0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0), normal=tuple(map(float, d)))
    return comp([cq.Workplane(pl(p)).polygon(6, af / math.cos(math.pi / 6)).extrude(h) for p in pts])


# ---- 書き出し ----
def save(name, items, values=None, tol=.6, ang=.45, cull=0):
    """items: (名前, 色, 形, {tol, ang, edge, split})。split(面) が (名前, 色) を返した面だけ別の部品にする"""
    acc = {}
    for nm, c, w, *o in items:
        o = o[0] if o else {}
        if isinstance(w, dict): m, face = w, None
        else:
            s = w.val() if len(w.vals()) == 1 else cq.Compound.makeCompound([q for q in w.vals()])
            if o.get("clean", 1):
                try: s = s.clean()
                except Exception: pass
            m, face = tessellate(s, o.get("tol", tol), o.get("ang", ang)), list(s.Faces())
        M = o.get("M")
        if M is not None: m = {**m, "v": m["v"] @ M[:3, :3].T + M[:3, 3], "n": m["n"] @ M[:3, :3].T, "e": [e @ M[:3, :3].T + M[:3, 3] for e in m["e"]]}
        key = {}
        if o.get("split") and face:
            for i, f in enumerate(face):
                r = o["split"](f)                                      # "消" は書き出さない面（見えない・ほかの網目で描く）
                if r: key.setdefault(r, []).append(i)
        rest = np.ones(len(m["t"]), bool)
        for k, ids in key.items():
            q = np.isin(m["f"], ids); rest &= ~q
            if k != "消": put(acc, k, m, q)
        put(acc, (nm, c), m, rest, [e for e in m["e"] if len(e) < 2 or np.ptp(e, axis=0).max() > o.get("emin", 0)] if o.get("edge", 1) else [])
    P, N, T, ED, tag, off = [], [], [], [], [], 0
    for k, g in enumerate(acc.values()):
        P += g[0]; N += g[1]; ED += g[3]
        for p, t in zip(g[0], g[2]): T.append(t + off); tag.append(np.full(len(t), k)); off += len(p)
    P, N, T, tag = map(np.concatenate, (P, N, T, tag))
    if "-v" in sys.argv: print(*[(k[0], sum(map(len, g[0])), sum(map(len, g[2])), sum(map(len, g[3]))) for k, g in acc.items()], sep="\n")
    if cull:
        k = outside(P, T, N, cull); T, tag = T[k], tag[k]
    use = np.unique(T); re = np.zeros(len(P), int); re[use] = np.arange(len(use)); P, N, T = P[use], N[use], re[T]
    groups = [dict(n=key[0], c=key[1], s=int(np.argmax(tag == i)) * 3, k=int((tag == i).sum()) * 3) for i, key in enumerate(acc) if (tag == i).any()]
    ED = [e if len(e) < 7 else e[np.unique(np.round(np.linspace(0, len(e) - 1, max(7, min(len(e), int(np.linalg.norm(np.diff(e, axis=0), axis=1).sum() / 26))))).astype(int))] for e in ED]
    write(name, name, values or {}, dict(v=P, n=N, t=T, e=ED, bbox=[*P.min(0), *P.max(0)]), groups)


def put(acc, key, m, q, e=()):
    g = acc.setdefault(key, [[], [], [], []])
    if q.any():
        t = m["t"][q]; use = np.unique(t); re = np.zeros(len(m["v"]), int); re[use] = np.arange(len(use))
        g[0].append(m["v"][use]); g[1].append(m["n"][use]); g[2].append(re[t])
    g[3].extend(e)


# ---- ギアボックス（増速機ケーシング）。X=軸方向、合せ面 z=380、低速軸 y=-130、高速軸 y=170。上ケースは 460 上へつり上げた形 ----
GB = dict(ZP=380, LIFT=460, YL=-130, YH=170, RL=95, RH=65, CD=300)
GBOLT = [(sx * 205, y) for sx in (-1, 1) for y in (-250, 35, 262)] + [(x, y) for x in (-240, -80, 80, 240) for y in (-422, 352)]
GPIN = [(-160, -422), (160, 352)]


def gearbox():
    zp, yl, yh, rl, rh = (GB[k] for k in ("ZP", "YL", "YH", "RL", "RH"))
    cast, mach = ("下ケース（鋳鉄）", "#8b9c96"), "#e3e9e9"
    brg = [(sx, y, r, R) for sx in (-1, 1) for y, r, R in ((yl, rl, 140), (yh, rh, 105))]
    bore = lambda z, up: [cyl((-300, y, z), X, r, 600) for y, r in ((yl, rl), (yh, rh))]
    boss = lambda z: [cyl((150 if sx > 0 else -262, y, z), X, R, 112) for sx, y, r, R in brg]
    half = lambda z0, z1: box(-400, 400, -600, 600, z0, z1)
    flan = lambda z0, z1: box(-285, 285, -445, 375, z0, z1).edges("|Z").fillet(24)
    holes = lambda z0, h: [cyl((x, y, z0), Z, 11, h) for x, y in GBOLT] + [cyl((x, y, z0), Z, 8, h) for x, y in GPIN]
    # 下ケース
    w = fuse(box(-240, 240, -400, 330, 0, zp).edges("|Z").fillet(18), flan(zp - 36, zp), box(-285, 285, -470, 400, 0, 30).edges("|Z").fillet(16),
             *[b.intersect(half(0, zp)) for b in boss(zp)], *[box(x - 9, x + 9, -462, 392, 20, zp - 20) for x in (-175, 175)], *[box(-282, 282, y - 9, y + 9, 20, 262) for y in (yl, yh)])
    cav = cut(box(-218, 218, -378, 308, 24, zp + 5).edges("|Z").fillet(14), *[b for b in boss(zp)], *[box(sx * 194 - 26, sx * 194 + 26, -378, 275, 236, 286) for sx in (-1, 1)])
    w = cut(w, cav, *bore(zp, 0), *holes(200, 260), *[cyl((x, y, -5), Z, 14, 60) for x in (-230, 230) for y in (-440, 370)])
    w = fuse(w, *[cyl((sx * 194, -420, 262), Y, 26, 30) for sx in (-1, 1)], cyl((0, -462, 130), Y, 44, 70), flg((0, -470, 130), Y, 170, 16, 40, 140, 8, 15), box(100, 154, -412, -398, 60, 250), box(-150, -30, -404, -398, 268, 316))
    oil = [cyl((sx * 194, -425, 262), Y, 8, 640) for sx in (-1, 1)] + [cyl((sx * 194, y, 255), Z, 6, zp - 200) .intersect(half(255, zp - r + 2)) for sx, y, r, R in brg]
    cap = [cyl((sx * 263, *q), (-sx, 0, 0), 6, 28) for sx, y, r, R in brg for q in [(y + (r + R) / 2 * math.cos(a), zp + (r + R) / 2 * math.sin(a)) for a in np.radians((-155, -115, -65, -25))]]
    groove = [box(-215, 215, y - 4, y + 4, zp - 5, zp + 1) for y in (-393, 323)] + [box(sx * 211 - 4, sx * 211 + 4, *sorted((y, y2)), zp - 5, zp + 1) for sx in (-1, 1) for y, y2 in ((-393, -370), (323, 300))]
    w = cut(w, *oil, *cap, *groove, cyl((0, -480, 130), Y, 40, 110), cyl((127, -415, 90), Y, 9, 45), cyl((127, -415, 220), Y, 9, 45))
    # 上ケース
    zu = zp + GB["LIFT"]
    sh = lambda o: [(-400 + o, 0), (-400 + o, 190 - o * .5), (-300 + o * .5, 300 - o), (10, 300 - o), (330 - o, 200 - o), (330 - o, 0)]
    u = fuse(prism("YZ", [(a, b + zu) for a, b in sh(0)], -240, 240), flan(zu, zu + 36), *[b.intersect(half(zu, zu + 400)) for b in boss(zu)], box(-150, 150, -265, -25, zu + 290, zu + 314).edges("|Z").fillet(18),
             *[cyl((x, -145, zu + 280), Z, 26, 32) for x in (-196, 196)], cyl((-120, 190, zu + 230), Z, 28, 50), *[box(-255, 255, y - 9, y + 9, zu + 100, zu + b) for y, b in ((yl, 260), (yh, 215))])
    u = cut(u, cut(prism("YZ", [(a, b + zu - (5 if b == 0 else 0)) for a, b in sh(22)], -218, 218), *boss(zu)), *bore(zu, 1), *holes(zu - 5, 130), box(-110, 110, -225, -65, zu + 200, zu + 330).edges("|Z").fillet(14),
            *[cyl((x, y, zu + 296), Z, 6, 30) for x, y in [(sx * 130, -145 + k) for sx in (-1, 1) for k in (-90, 0, 90)] + [(x, -145 + sy * 100) for x in (-55, 55) for sy in (-1, 1)]], cyl((-120, 190, zu + 180), Z, 14, 120),
            *[cyl((sx * 263, *q), (-sx, 0, 0), 6, 28) for sx, y, r, R in brg for q in [(y + (r + R) / 2 * math.cos(a), zu + (r + R) / 2 * math.sin(a)) for a in np.radians((155, 115, 65, 25))]])

    def sp(up):
        zz = zu if up else zp
        tag = "上" if up else "下"

        def f(q):
            c, g, b = q.Center(), q.geomType(), q.BoundingBox()
            if g == "PLANE" and abs(b.zmax - b.zmin) < .01 and abs(c.z - zz) < .01: return (f"合せ面（{tag}ケース・機械加工）", mach)
            r = radius(q)
            if abs(r - rl) < .1 or abs(r - rh) < .1: return ("軸受穴（機械加工）", "#f0dfae")
            if g == "PLANE" and abs(abs(c.x) - 262) < .01: return ("軸受部の端面（機械加工）", mach)
            if not up and g == "PLANE" and b.zmax < .01: return ("据付足の座面", mach)
            if up and g == "PLANE" and abs(c.z - zu - 314) < .01: return ("点検窓の座（機械加工）", mach)
            if 0 < r < 13 or r == 14 and abs(c.y) > 420: return ("加工した穴", "#4b5c60")
        return f
    E1 = [cyl((sx * 108, 329, 255), Y, 34, 3.5) for sx in (-1, 1)]
    save("gearbox", [(*cast, w, dict(split=sp(0))), ("上ケース（つり上げ中）", "#97a8a1", u, dict(split=sp(1))),
                     ("押湯をならした跡", "#a9a08c", comp(E1)), ("湯口をならした跡", "#b0a78f", box(-150, -60, 329, 333, 78, 104)), ("鋳出し番号の座", "#c3cbbf", box(-146, -34, -406, -403, 272, 312)),
                     ("つり金具", "#e0b03a", comp([torus((x, -145, zu + 346), Y, 24, 7) for x in (-196, 196)] + [cyl((x, -145, zu + 311), Z, 15, 14) for x in (-196, 196)]), dict(edge=0, ang=.7))], GB, ang=.75)


# ---- 多管式クーラー。X=管の向き、管板の外面 x=0（-X 向き）、軸心 y=0 z=520。手前の水室は外して y=690 に置いてある ----
HX = dict(ZC=520, Ro=203.2, do=25.4, pitch=32, tt=45, L=1700, BY=690, BZ=330)


def tubes_at():
    p, q = HX["pitch"], []
    for j in range(-7, 8):
        for i in range(-8, 9):
            y, z = (i + (j % 2) / 2) * p, j * p * math.sqrt(3) / 2
            z += 9 if j > 0 else -9
            if j and math.hypot(y, z) < 174: q.append((round(y, 2), round(z, 2)))
    return q


def rings(prof, pts, n, x0=0):
    """X 軸まわりの回転面 [(x, r), …] を pts の位置に並べた軽い網目（面ごとに法線を分ける）"""
    a = np.linspace(0, 2 * math.pi, n + 1); cs = np.stack([np.zeros(n + 1), np.cos(a), np.sin(a)], 1); V, N, T, E_ = [], [], [], []
    for (xa, ra), (xb, rb) in prof:
        d = math.hypot(xb - xa, rb - ra); nr = cs * (-(xb - xa) / d) + np.array([(rb - ra) / d, 0, 0]); k = sum(map(len, V))
        V += [cs * ra + (xa + x0, 0, 0), cs * rb + (xb + x0, 0, 0)]; N += [nr, nr]
        for i in range(n): T += [(k + i, k + i + 1, k + n + 2 + i), (k + i, k + n + 2 + i, k + n + 1 + i)]
    V, N, T = np.concatenate(V), np.concatenate(N), np.array(T)
    g = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); T = T[np.linalg.norm(g, axis=1) > 1e-6]; g = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); bad = (g * N[T[:, 0]]).sum(1) < 0; T[bad] = T[bad][:, ::-1]
    m = len(V)
    return dict(v=np.concatenate([V + (0, y, z) for y, z in pts]), n=np.concatenate([N] * len(pts)), t=np.concatenate([T + i * m for i in range(len(pts))]), e=[])


def nozzle(p, d, r, t, h, od, ft, pcd, n, dh):
    """p から d へ伸びる管台（先端にフランジ）。先端の面は p + d*h"""
    tip = np.array(p, float) + np.array(d, float) * h
    return fuse(cyl(p, d, r, h - 2, r - t), flg(tip, tuple(-np.array(d, float)), od, ft, r - t, pcd, n, dh))


def hx():
    zc, ro, tt, L = HX["ZC"], HX["Ro"], HX["tt"], HX["L"]; pts = tubes_at(); O = (0, 0, zc); e = tt + L
    P_ = [(y, z + zc) for y, z in pts]
    sheet = cut(cyl(O, X, 270, tt), *[cyl(q, X, 11.5, tt + 4) for q in ring_pts((-2, 0, zc), X, 490, 16)], *[cyl((-1, y, z), X, HX["do"] / 2 - .2, 40) for y, z in P_], box(-1, 5, -181, 181, zc - 6, zc + 6))
    shell = cut(fuse(cyl((tt, 0, zc), X, ro, L), cyl((300, 0, zc), Z, 82.6, ro + 118), cyl((1490, 0, zc), (0, 0, -1), 82.6, ro + 118)), cyl((300, 0, zc + 60), Z, 75, 400), cyl((1490, 0, zc - 60), (0, 0, -1), 75, 400))
    n1, n2 = flg((300, 0, zc + ro + 120), (0, 0, -1), 280, 22, 75, 240, 8, 23), flg((1490, 0, zc - ro - 120), Z, 280, 22, 75, 240, 8, 23)
    rear = [cyl((e, 0, zc), X, 270, 40), cyl((e + 44, 0, zc), X, 270, 36), cyl((e + 39, 0, zc), X, 236, 6), cyl((e + 80, 0, zc), X, ro, 120)]
    dome = cq.Workplane("XY").add(cq.Solid.revolve(cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(cq.Vector(0, ro, 0), cq.Vector(74, ro * .707, 0), cq.Vector(104, 0, 0)), cq.Edge.makeLine(cq.Vector(104, 0, 0), cq.Vector(0, 0, 0)), cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(0, ro, 0))]), [], 360, cq.Vector(0, 0, 0), cq.Vector(1, 0, 0))).translate((e + 200, 0, zc))
    rn = ring_pts((e + 80, 0, zc), X, 490, 16) + [tuple(np.array(q) - (14, 0, 0)) for q in ring_pts((e, 0, zc), X, 490, 16)]
    sad = lambda x: fuse(cut(box(x - 8, x + 8, -175, 175, 12, zc - 60), cyl((x - 20, 0, zc), X, ro + 1, 40)), cut(box(x - 70, x + 70, -190, 190, 0, 14), *[(cyl((x, y, -2), Z, 12, 20) if x < 900 else box(x - 26, x + 26, y - 12, y + 12, -2, 20)) for y in (-160, 160)]), *[cut(box(x - 60, x + 60, y - 6, y + 6, 12, zc - 100), cyl((x - 80, 0, zc), X, ro + 1, 160)) for y in (-120, 120)])
    vent = fuse(cyl((1640, 0, zc + ro - 6), Z, 21, 40), hexes([(1640, 0, zc + ro + 34)], Z, 46, 18)); drain = fuse(cyl((900, 0, zc - ro + 6), (0, 0, -1), 21, 40), hexes([(900, 0, zc - ro - 34)], (0, 0, -1), 46, 18))
    ear = lambda x: cut(box(x - 45, x + 45, -8, 8, zc + ro - 4, zc + ro + 62), cyl((x, -20, zc + ro + 34), Y, 17, 40))
    np_ = fuse(box(830, 990, -ro - 44, -ro - 38, zc + 10, zc + 110), box(840, 852, -ro - 40, -ro + 12, zc + 20, zc + 100), box(968, 980, -ro - 40, -ro + 12, zc + 20, zc + 100))
    # 外した水室（開口が -X 向き）
    by, bz = HX["BY"], HX["BZ"]; bo = (0, by, bz)
    bx = cut(fuse(cyl(bo, X, 270, 36), cyl(bo, X, ro, 330), *[cyl((180, by, bz), (0, s, 0), 57.2, ro + 98) for s in (-1, 1)]), cyl((-2, by, bz), X, ro - 9.5, 322), *[cyl((180, by, bz), (0, s, 0), 51, 400) for s in (-1, 1)], *[cyl(q, X, 11.5, 60) for q in ring_pts((-2, by, bz), X, 490, 16)])
    bf = comp([flg((180, by + s * (ro + 100), bz), (0, -s, 0), 210, 18, 52, 175, 8, 19) for s in (-1, 1)])
    part = box(-1, 324, by - 6, by + 6, bz - ro + 5, bz + ro - 5)
    wood = comp([box(x, x + 90, by - 230, by + 230, 0, 60) for x in (0, 210)] + [box(x, x + 90, by + s * 150 - 60, by + s * 150 + 60, 60, z1) for x, z1 in ((0, 96), (210, 152)) for s in (-1, 1)])
    wood = cut(wood, cyl((-20, by, bz), X, 270, 70), cyl((-20, by, bz), X, ro, 400))
    # 溶接ビード: 胴と管板、長手、管台の根元、水室
    long_ = [cyl((tt, ro * math.cos(a), zc + ro * math.sin(a)), X, 6, L) for a in (math.radians(140),)]
    bd = [torus((tt + 3, 0, zc), X, ro + 2, 8), torus((e - 3, 0, zc), X, ro + 2, 8), torus((e + 200, 0, zc), X, ro - 1, 6), *long_]
    for x, s in ((300, 1), (1490, -1)):
        q = [(x + 86 * math.cos(t), 86 * math.sin(t), zc + s * math.sqrt(ro * ro - (86 * math.sin(t)) ** 2)) for t in np.linspace(0, 2 * math.pi, 25)[:-1]]
        w = cq.Edge.makeSpline([cq.Vector(*k) for k in q], periodic=True); bd.append(cq.Workplane(cq.Plane(origin=q[0], normal=w.tangentAt(0).toTuple())).circle(7).sweep(cq.Workplane().add(cq.Wire.assembleEdges([w]))))
    r = HX["do"] / 2; far = [k for k in P_]
    end = rings([((0, r + 2.8), (-3.6, r - 2)), ((-3.6, r - 2), (33, r - 2))], far, 11)
    save("hx", [("管板（チューブシート）", "#cfd6d4", sheet, dict(emin=26, split=lambda f: ("加工した穴", "#4b5c60") if radius(f) == 11.5 else "消" if radius(f) == 12.5 or f.Area() < 600 else None)), ("管の口（管と管板の接合部）", "#c99a63", end), ("管の奥", "#1c282d", rings([((32.5, 195), (32.5, 0))], [(0, zc)], 24)),
                ("胴", "#8fa8a4", shell), ("管台フランジ（胴側）", "#b4bfc2", comp([n1, n2]), dict(emin=30)), ("奥の管板・水室", "#7f9a9a", comp(rear + [dome])), ("ボルト", BOLTC, comp([hexes(rn, X, 30, 14)]), dict(edge=0, tol=3, ang=1.2)),
                ("据付脚（固定側・動く側）", "#6f8790", comp([sad(560), sad(1250)])), ("ベント・ドレン", "#5b7f6b", comp([vent, drain])), ("つり耳", "#e0b03a", comp([ear(700), ear(1100)])), ("銘板座", "#d9d3c0", np_),
                ("溶接ビード", "#7c7468", comp(bd), dict(edge=0, tol=4, ang=1.6)), ("外した水室（管側）", "#6f93a6", bx), ("管台フランジ（管側）", "#b4bfc2", bf, dict(emin=30)), ("仕切板", "#a9bcc4", part), ("枕木", WOOD, wood)], HX, tol=1.4, ang=1)
    print("管", len(pts), "本", [tuple(k) for k in pts][:3])



# ---- 横形の三相誘導電動機。X=軸方向（負荷側が +X）、軸心 y=0 z=280、枠の中央が x=0、据付面 z=0 ----
MT = dict(H=280, D=65, E=140, R=236, L=560, XS=378)


def motor_items():
    h, R, L2 = MT["H"], MT["R"], MT["L"] / 2; fin, r1 = "#4f7f93", 262
    O = lambda x: (x, 0, h)
    frame = cyl(O(-L2), X, R, 2 * L2)
    skip = lambda a: 238 < a < 302 or 66 < a < 114                          # 足の間と、端子箱の下にはひれを付けない
    fins = comp([box(-L2 + 14, L2 - 14, -2.6, 2.6, R - 5, r1).rotate((0, 0, 0), X, a - 90).translate(O(0)) for a in range(0, 360, 7) if not skip(a)])
    end = lambda x, s: fuse(cyl(O(x), (s, 0, 0), 262, 22), cone(O(x + s * 22), (s, 0, 0), 240, 150, 46), cyl(O(x + s * 60), (s, 0, 0), 92, 22))
    de, nde = end(L2, 1), end(-L2, -1)
    bolts = [(L2 + 21, *q[1:]) for q in ring_pts(O(0), X, 492, 8)]; cap = ring_pts(O(L2 + 81), X, 150, 6)
    shaft = cut(cyl(O(300), X, 32.5, MT["XS"] - 300 + MT["E"]), box(MT["XS"] + 8, MT["XS"] + 128, -9, 9, h + 32.5 - 7, h + 40), cyl(O(MT["XS"] + MT["E"] - 30), X, 8.5, 40)).edges(">X").chamfer(2)
    slope = [(-270, 0), (-270, 26), (-218, 30), (-150, h - 150), (-60, h - 150), (-60, 0)]
    foot = lambda x: cut(fuse(prism("YZ", slope, x - 45, x + 45), prism("YZ", [(-a, b) for a, b in slope], x - 45, x + 45)), cyl((x - 60, 0, h), X, R - 3, 120), *[cyl((x, y, -2), Z, 12, 60) for y in (-228.5, 228.5)], *[box(x - 32, x + 32, y - 34 if y < 0 else y - 60, y + 60 if y < 0 else y + 34, 26, 200) for y in (-222, 222)])
    feet = comp([foot(-209.5), foot(209.5)])
    fan = cut(fuse(cyl(O(-L2 - 22), (-1, 0, 0), 256, 150), cone(O(-L2 - 172), (-1, 0, 0), 256, 226, 26)), cyl(O(-L2 - 20), (-1, 0, 0), 252, 150), cone(O(-L2 - 168), (-1, 0, 0), 250, 222, 26),
              *[box(-L2 - 210, -L2 - 185, -5, 5, 62, 200).rotate((0, 0, 0), X, a).translate(O(0)) for a in range(0, 360, 12)])
    fanin = [cyl(O(-L2 - 150), (-1, 0, 0), 46, 34)] + [box(-L2 - 176, -L2 - 120, -3, 3, 40, 210).rotate((0, 0, 0), X, a).translate(O(0)) for a in range(0, 360, 40)]
    tb = fuse(box(-150, 130, -140, 140, h + R - 8, h + R + 26), box(-130, 110, -120, 120, h + R + 20, h + R + 146).edges("|Z").fillet(18))
    lid = box(-138, 118, -128, 128, h + R + 146, h + R + 164).edges("|Z").fillet(18); lb = [(x, y, h + R + 164) for x in (-122, 102) for y in (-112, 112)]
    gl = [fuse(hexes([(x, -120, h + R + 80)], mY, 62, 14), cyl((x, -132, h + R + 80), mY, 25, 34)) for x in (-60, 40)]
    plug = [cut(hexes([(x, -166, h + R + 80)], mY, 60, 18), cyl((x, -150, h + R + 80), mY, 21, 60)) for x in (-60, 40)]
    lug = [fuse(cyl((x, y, h + 194), Z, 22, 54), torus((x, y, h + 276), X, 27, 8)) for x, y in ((205, 118), (-205, -118))]
    grease = [fuse(cyl((x, 0, h + 88), Z, 7, 38), hexes([(x, 0, h + 126)], Z, 17, 9), cyl((x, 0, h + 134), Z, 4.5, 12)) for x in (L2 + 71, )] + [fuse(cyl((-L2 - 60, -70, h + 190), (0, -.5, .866), 7, 88))]
    drain = [cyl((x, 0, h - R + 8), (0, 0, -1), 13, 24) for x in (-190, 190)]; relief = [cyl((L2 + 71, 0, h - 88), (0, 0, -1), 10, 26)]
    vb = [cyl((L2 + 52, -172, h), mY, 14, 36), cyl((L2 + 52, 0, h + 172), Z, 14, 36), cyl((L2 + 82, 40, h + 66), X, 12, 18)]
    plate = box(-80, 80, -272, -262, h + 30, h + 130); earth = [cyl((238, -268, 14), mY, 11, 10), hexes([(238, -278, 14)], mY, 17, 8)]
    return [("枠（フレーム）", fin, frame), ("冷却ひれ", "#5a8a9e", fins), ("負荷側ブラケット", "#457286", de), ("反負荷側ブラケット", "#457286", nde), ("軸端（キー溝つき）", "#d9dfdf", shaft), ("据付足", "#457286", feet, dict(split=lambda f: ("据付足の座面", MACH) if f.geomType() == "PLANE" and f.BoundingBox().zmax < .01 else ("加工した穴", "#4b5c60") if radius(f) == 12 else None)),
                   ("ファンカバー（吸気口）", "#6f8790", fan), ("冷却ファン", "#27363c", comp(fanin), dict(edge=0)), ("端子箱", "#5a8a9e", tb), ("端子箱のふた", "#7aa3b3", lid), ("ボルト", BOLTC, comp([hexes(bolts, X, 24, 10), hexes(cap, X, 16, 7), hexes(lb, Z, 16, 7)]), dict(edge=0)),
                   ("電線の引込口", DARKC, comp(gl + plug)), ("つり金具", "#e0b03a", comp(lug), dict(edge=0)), ("グリースニップル", "#c8573f", comp(grease), dict(edge=0)), ("ドレン・グリース排出口", "#5b7f6b", comp(drain + relief)), ("振動の計測点", "#cf3b2b", comp(vb)), ("銘板座", "#d9d3c0", plate), ("接地端子", "#c99a63", comp(earth))]


def motor():
    save("motor", motor_items(), MT, tol=.7, ang=.5)



# ---- スクリュー圧縮機ユニット（無給油 1 段・増速歯車内蔵）。X=軸方向、床 z=0、台板の上面 z=220、軸心 y=-380 z=800 ----
SC = dict(ZT=220, ZS=800, Y0=-380, L=3900, W=1700, ZD=380)


def screw():
    zt, zs, y0, zd = SC["ZT"], SC["ZS"], SC["Y0"], SC["ZD"]; I = []
    add = lambda n, c, w, **o: I.append((n, c, w, o))
    def lib(n, c, t, o, z=Z, x=X, v=None, **k):
        """解析用ソフトの部品を、原点 o・局所 z 軸・局所 x 軸で置く"""
        v = REGISTRY[t].clean(v or {}); w = cq.Workplane().add(build_shape(t, v)); M = E.U.matrix((o, z, x)); add(n, c, w, **{"M": M, **k}); return v
    OILB, OILA, RET, WAT, GAS, PNT = "#b8742a", "#e39a2d", "#7a4b28", "#4f9a7c", "#c3cccc", "#6f8790"
    B = dict(edge=0, tol=4, ang=1.3); pipe = lambda n, c, dn, pts, e1="10K", e2="10K", **k: lib(n, c, "line", (0, 0, 0), v=dict(dn=dn, path=[list(map(float, p)) for p in pts], e1=e1, e2=e2), **{"tol": 2.2, "ang": .75, "emin": 60, **k})
    bolts = lambda dn, p, d, c="10K": lib("ボルト", BOLTC, "boltset", p, d, X if abs(d[0]) < .5 else Y, dict(dn=dn, cls=c, cls2=c, tg=3), **B)
    # 台板
    hb = lambda x0, x1, y: comp([box(x0, x1, y - 75, y + 75, 0, 14), box(x0, x1, y - 75, y + 75, zt - 26, zt - 12), box(x0, x1, y - 5, y + 5, 14, zt - 26)])
    add("台板", PNT, comp([box(-1950, 1950, -850, 850, zt - 12, zt), *[hb(-1950, 1950, y) for y in (-775, 0, 775)], *[box(x - 6, x + 6, -770, 770, 0, zt - 12) for x in (-1944, -1100, -300, 500, 1300, 1944)]]))
    add("台板", PNT, comp([cut(box(x - 60, x + 60, *sorted((s * 850, s * 930)), 0, 22), cyl((x, s * 892, -2), Z, 13, 30)) for x in (-1700, -600, 600, 1700) for s in (-1, 1)] + [cut(box(x - 50, x + 50, *sorted((s * 850, s * 868)), 60, 180), cyl((x, s * 840, 128), (0, s, 0), 24, 40)) for x in (-1250, 1250) for s in (-1, 1)]))
    # 主電動機（motor と同じ物）と座
    M = np.eye(4); M[:3, 3] = (-900, y0, zs - MT["H"])
    for n, c, w, *o in motor_items():
        if n in ("振動の計測点", "グリースニップル", "ドレン・グリース排出口", "接地端子"): continue
        I.append((n if n in ("軸端（キー溝つき）", "端子箱", "つり金具", "電線の引込口") else "端子箱" if n == "端子箱のふた" else "ボルト" if n == "ボルト" else "銘板座" if n == "銘板座" else "主電動機", c, w, {"M": M, "tol": 1.5, "ang": .8, "edge": (o[0] if o else {}).get("edge", 1)}))
    ped = lambda x0, x1, y, w, z1: fuse(box(x0, x1, y - w, y + w, zt, zt + 16), box(x0, x1, y - w, y + w, z1 - 20, z1), *[box(x0 + 8, x1 - 8, *sorted((y + s * (w - 26), y + s * (w - 14))), zt + 10, z1 - 10) for s in (-1, 1)], *[box(x - 6, x + 6, y - w + 14, y + w - 14, zt + 10, z1 - 10) for x in (x0 + 14, x1 - 14)])
    add("電動機と圧縮機の座", PNT, comp([ped(-1190, -610, y0, 290, zs - 280), ped(-215, -45, y0, 200, 560), fuse(*[box(505, 605, *sorted((y0 + k * 85, y0 + k * 150)), zt, 645) for k in (-1, 1)], box(505, 605, y0 - 150, y0 + 150, 600, 645))]))
    # 継手カバー
    g = cut(fuse(cyl((-508, y0, zs), X, 150, 262), box(-508, -246, y0 - 150, y0 + 150, zt, zs)), cyl((-520, y0, zs), X, 143, 300), box(-501, -253, y0 - 143, y0 + 143, zt - 5, zs))
    g = cut(g, *[box(-490 + i * 24, -480 + i * 24, y0 - 170, y0 + 170, zs - 190, zs - 20) for i in range(10)], *[box(-490 + i * 24, -480 + i * 24, y0 - 60, y0 + 60, zs + 100, zs + 200) for i in range(10)])
    add("継手カバー", "#e0b03a", g); add("軸継手", "#8d999c", comp([cyl((-470, y0, zs), X, 95, 40), cyl((-300, y0, zs), X, 95, 40), cyl((-430, y0, zs), X, 60, 130)]))
    # 圧縮機本体: 歯車室 → 吸込側端面 → ロータ室 → 吐出側端板
    ribs = [box(x - 6, x + 6, y0 - 196, y0 + 196, zs - 40, zs + 40) for x in (90, 190, 290)] + [cyl((x - 6, y0, zs), X, 178, 12) for x in (90, 190, 290)]
    gear = fuse(box(-240, -20, y0 - 210, y0 + 210, 560, 1030).edges("|X").fillet(60), box(-240, -222, y0 - 232, y0 + 232, 548, 1048).edges("|X").fillet(60), box(-44, -20, y0 - 232, y0 + 232, 548, 1048).edges("|X").fillet(60))
    body = fuse(*[cyl((-20, y0 + s * 62, zs), X, 142, 470) for s in (-1, 1)], cyl((-20, y0, zs), X, 205, 26), cyl((424, y0, zs), X, 205, 26), *ribs, cyl((110, y0, zs + 80), Z, 118, 100), cyl((395, y0, 640), Z, 78, 80), box(20, 420, y0 - 90, y0 + 90, 655, 700))
    endc = fuse(cyl((450, y0, zs), X, 205, 24), cyl((474, y0, zs), X, 178, 110), cyl((584, y0 - 62, zs), X, 72, 24), cyl((584, y0 + 62, zs), X, 72, 24))
    add("圧縮機本体（歯車室）", "#7f9ba6", gear); add("圧縮機本体（ロータ室）", "#93adb6", body); add("圧縮機本体（吐出側端板）", "#7f9ba6", endc)
    hb_ = ring_pts((472, y0, zs), X, 384, 16) ; add("ボルト", BOLTC, comp([hexes(hb_, X, 24, 12), hexes([(-256, y, z) for y in (y0 - 218, y0 + 218) for z in (640, 760, 880, 980)], X, 22, 14)]), **B)
    add("圧縮機の銘板座", "#d9d3c0", box(-190, -70, y0 - 220, y0 - 208, 900, 980))
    # 吸込: フィルタ兼消音器
    add("吸込口", GAS, flg((110, y0, 1002), (0, 0, -1), 350, 28, 95, 305, 12, 25)); lib("吸込フィルタ・消音器", "#b9b08f", "filter", (110, y0, 1005), Z, X, dict(dn=200, cls="20K", D=440, H=560, h=150), tol=2.5, ang=.8); lib("ボルト", BOLTC, "boltset", (110, y0, 1002), Z, X, dict(dn=200, cls="20K", cls2="20K", tg=3), **B)
    # 吐出: 圧縮機 → 温度計・圧力計 → 安全弁 → 逆止弁 → 圧力計 → 止め弁
    add("吐出配管", GAS, fuse(cyl((395, y0, 565), Z, 57, 90), flg((395, y0, 563), Z, 210, 18, 50, 175, 8, 19)))
    pipe("吐出配管", GAS, 100, [(395, y0, 560), (395, y0, zd), (1040, y0, zd)]); bolts(100, (395, y0, 563), (0, 0, -1))
    add("吐出配管", GAS, fuse(cyl((820, y0, zd + 40), Z, 24.3, 100), flg((820, y0, zd + 160), (0, 0, -1), 140, 18, 20, 105, 4, 19)))
    lib("安全弁 PSV-1（逆止弁の手前）", "#c8573f", "relief", (820, y0, zd + 163), Z, X, dict(dn=40, dn2=50, H=420, a=110, b=120), tol=1.6, ang=.7)
    pipe("安全弁の放出管", "#d08d7c", 50, [(943, y0, zd + 273), (1060, y0, zd + 273), (1060, y0, 1450)], "10K", "溶接"); lib("ボルト", BOLTC, "boltset", (820, y0, zd + 160), Z, X, dict(dn=40, tg=3), **B)
    vc = lib("逆止弁", "#5b7f6b", "valve", (1043, y0, zd), X, Z, dict(dn=100, form="逆止弁"), tol=2, ang=.7); xc = 1043 + E.REGISTRY["valve"].ff(vc)
    bolts(100, (1040, y0, zd), X); bolts(100, (xc, y0, zd), X)
    pipe("吐出配管", GAS, 100, [(xc + 3, y0, zd), (xc + 330, y0, zd)]); vb = lib("止め弁", "#4f7f63", "valve", (xc + 333, y0, zd), X, Z, dict(dn=100, form="バタフライ弁"), tol=2, ang=.7); xb = xc + 333 + E.REGISTRY["valve"].ff(vb)
    pipe("吐出配管", GAS, 100, [(xb + 3, y0, zd), (xb + 260, y0, zd)])
    for x in (690, xc + 60, xb + 170): lib("配管サポート", PNT, "support", (x, y0, zd), Z, X, dict(dn=100, H=zd - zt), edge=0, tol=3, ang=1.1)
    # 給油: 油タンク → ポンプ（主・予備） → 油クーラー → 2 連フィルタ → 清浄度試験の金網の入る短管 → 軸受・歯車
    tank = fuse(box(-1150, -50, 330, 800, 250, 556), box(-1165, -35, 315, 815, 548, 560), *[box(x - 30, x + 30, y - 30, y + 30, zt, 252) for x in (-1100, -100) for y in (380, 750)])
    add("油タンク", "#8fa06e", cut(tank, cyl((-51, 450, 340), X, 24, 10))); add("油タンクの点検ふた", "#a9b88a", fuse(cyl((-820, 565, 558), Z, 150, 14), box(-880, -760, 555, 575, 570, 590)))
    add("ボルト", BOLTC, hexes(ring_pts((-820, 565, 572), Z, 264, 12), Z, 17, 8), **B); add("油タンクの息抜き", "#5d6a48", fuse(cyl((-420, 680, 556), Z, 20, 60), cyl((-420, 680, 612), Z, 48, 50)))
    add("油面計（サイトグラス）", "#ffcf70", box(-640, -610, 802, 822, 330, 500), tol=1); add("油面計の枠", "#4c5a3a", comp([box(-655, -595, 799, 806, 310, 520), box(-650, -600, 804, 826, 312, 330), box(-650, -600, 804, 826, 500, 518)]))
    add("油タンクのドレン弁", "#5b7f6b", fuse(cyl((-1150, 565, 285), mX, 17, 60), cyl((-1200, 565, 285), mX, 28, 40), box(-1226, -1214, 560, 570, 305, 370), cyl((-1240, 565, 285), mX, 17, 30)))
    for n, y, c in (("主油ポンプ", 450, "#5a7f9a"), ("予備油ポンプ", 700, "#7893a6")):
        zp = 340; pipe("給油配管（ポンプ〜フィルタ）", OILB, 40, [(-50, y, zp), (118, y, zp)], "溶接"); add("吸込ストレーナ", "#6b6f4a", fuse(cyl((30, y, zp), X, 36, 60), cyl((60, y, zp), (0, 0, -1), 30, 70)))
        add(n, c, fuse(cyl((121, y, zp), X, 70, 16), cyl((137, y, zp), X, 62, 96), cyl((233, y, zp), X, 74, 14), cyl((185, y, zp), Z, 34, 90), box(130, 560, y - 80, y + 80, zt, zt + 16), box(150, 220, y - 45, y + 45, zt + 10, zp)))
        add(n + "の電動機", "#4f7f93", fuse(cyl((247, y, zp), X, 48, 50), cyl((297, y, zp), X, 84, 200), cyl((497, y, zp), X, 80, 44), box(330, 430, y - 45, y + 45, zp + 70, zp + 130), box(320, 480, y - 65, y + 65, zt + 10, zp - 50)))
        add(n + "の電動機", "#4f7f93", comp([box(305, 490, -2.5, 2.5, 80, 96).rotate((0, 0, 0), X, a).translate((0, y, zp)) for a in range(100, 441, 24) if not 60 < a % 360 < 120]))
        add("ポンプ吐出の逆止弁", "#5b7f6b", fuse(cyl((185, y, 560), Z, 44, 26), cyl((185, y, 586), Z, 38, 40), cyl((185, y, 626), Z, 44, 26)))
    zh = 820; pipe("給油配管（ポンプ〜フィルタ）", OILB, 40, [(185, 450, 430), (185, 450, zh), (185, 620, zh), (878, 620, zh), (878, 620, 719)], "溶接"); pipe("給油配管（ポンプ〜フィルタ）", OILB, 40, [(185, 700, 430), (185, 700, zh), (185, 625, zh)], "溶接", "溶接", )
    pipe("油の逃し配管", RET, 25, [(185, 450, 700), (-250, 450, 700), (-250, 450, 560)], "溶接", "溶接"); add("油の逃し弁", "#c8573f", fuse(cyl((-40, 450, 700), X, 32, 80), cyl((0, 450, 700), Z, 24, 110), cyl((0, 450, 810), Z, 12, 24)))
    lib("油クーラー", "#9db3a6", "hx", (760, 620, 520), X, Y, dict(Di=180, L=800, t=8, Lc=110, tt=22, do=16, nt=40, dn1=40, dn2=40, proj=100, hs=300), tol=1.8, ang=.7, emin=60)
    zc = 520 + 90 + 8 + 100; bolts(40, (878, 620, zc), Z)
    pipe("冷却水配管", WAT, 40, [(672, 620, 319), (672, 900, 319)], "溶接"); add("冷却水配管", WAT, cyl((672, 620, 319 - 24), Z, 24, 30)); pipe("冷却水配管", WAT, 40, [(1648, 620, zc + 3), (1648, 620, 805), (1648, 900, 805)])
    zf = 560; pipe("給油配管（ポンプ〜フィルタ）", OILB, 40, [(1442, 620, zc + 3), (1442, 620, 850), (1442, 340, 850), (1442, 340, zf), (1442, 228, zf)])
    fx = (1270, 1450); add("油フィルタ（2 連切替）", "#c9b26a", comp([fuse(cyl((x, 180, 600), Z, 78, 300), cyl((x, 180, 900), Z, 90, 22), cyl((x, 180, 922), Z, 60, 24), cyl((x, 180, 960 - 14), Z, 12, 40)) for x in fx])); add("油フィルタの切替弁", "#8a8f5c", fuse(box(1185, 1535, 135, 225, 515, 600), cyl((1360, 135, 558), mY, 30, 30), box(1350, 1370, 88, 104, 545, 690)))
    add("電動機と圧縮機の座", PNT, comp([box(x - 25, x + 25, 155, 205, zt, 516) for x in (1215, 1505)])); add("ボルト", BOLTC, comp([hexes(ring_pts((x, 180, 922), Z, 156, 8), Z, 17, 9) for x in fx]), **B)
    add("差圧計（フィルタの目づまり）", "#2f4c57", fuse(cyl((1360, 120, 800), mY, 55, 30), cyl((1360, 150, 760), Z, 6, 10), box(1354, 1366, 110, 150, 600, 770)))
    pipe("給油配管（フィルタの後）", OILA, 25, [(1185, 180, zf), (1060, 180, zf), (1060, 180, 860), (1060, 0, 860), (822, 0, 860)], "溶接"); bolts(25, (822, 0, 860), mX)
    add("清浄度試験の金網を入れる短管", "#cf3b2b", cut(cyl((819, 0, 860), mX, 62.5, 10), cyl((830, 0, 860), mX, 17, 30))); add("清浄度試験の金網を入れる短管", "#cf3b2b", fuse(box(809, 819, -12, 12, 918, 985), cyl((819, 0, 985), mX, 20, 10)))
    pipe("給油配管（フィルタの後）", OILA, 25, [(806, 0, 860), (-130, 0, 860)], "10K", "溶接"); t15 = lambda x, y1, z: pipe("給油配管（フィルタの後）", OILA, 15, [(x, 0, 860), (x, 0, z), (x, y1, z)] if z != 860 else [(x, 0, 860), (x, y1, 860)], "溶接", "溶接")
    t15(-130, y0 + 210, 860); t15(530, y0 + 178, 860); t15(-60, y0 + 210, 760); add("給油の口（オリフィス）", "#8a8f5c", comp([hexes([(x, y, z)], Y, 32, 26) for x, y, z in ((-130, -170, 860), (530, -240, 860), (-60, -170, 760))]))
    # 戻り
    add("油の戻り配管", RET, comp([flg((-130, y0 + 210, 640), Y, 155, 16, 25, 120, 4, 19)])); pipe("油の戻り配管", RET, 50, [(-130, y0 + 229, 640), (-130, 380, 632), (-130, 380, 545)], "10K", "溶接"); pipe("油の戻り配管", RET, 40, [(530, y0 + 160, 650), (530, 90, 648), (-130, 90, 638)], "溶接", "溶接")
    add("戻り油のサイトグラス", "#ffcf70", comp([cyl((-130, 200, 636), X, 34, 46), cyl((-130, 200, 636), mX, 34, 46)])); add("戻り油のサイトグラスの枠", "#4c5a3a", fuse(cyl((-130, 200, 636), X, 44, 40), cyl((-130, 200, 636), mX, 44, 40), cyl((-130, 150, 636), Y, 44, 100)))
    # 計器
    dial = lambda p, f: (add("圧力計の文字板", "#f4f6f3", cyl(p, f, 44, 1.6), tol=1, ang=.5, edge=0), add("圧力計の針", "#1c282d", cut(cyl(p, f, 40, 2.6), box(-9e3, 9e3, -9e3, 9e3, -9e3, p[2] - 2), box(-9e3, 9e3, -9e3, 9e3, p[2] + 2, 9e3)), edge=0))
    G = lambda n, x, y, z, up=Z, f=mY, od=57: (dial((x, y - 16, z + od + 20 + 171), f), lib("圧力計 " + n, "#2f4c57", "gauge", tuple(np.array((x, y, z), float) + np.array(up, float) * (od + 20)), up, f, dict(D=100, boss=20), tol=1.2, ang=.75, edge=0))
    Th = lambda n, x, y, z, od=57: lib("温度計 " + n, "#3f6a78", "thermo", (x, y, z + od + 20), Z, mY, dict(form="測温抵抗体 Pt100", L=60, n=70, boss=20), tol=1.5, ang=.8, edge=0)
    Th("TE-1（吐出）", 600, y0, zd); G("PI-1（吐出・逆止弁の手前）", 715, y0, zd); G("PI-2（逆止弁の先）", xc + 170, y0, zd); G("PI-3（給油）", 660, 0, 860, od=17); Th("TE-2（給油）", 420, 0, 860, od=17)
    # 計器盤
    pn = fuse(box(-1910, -1630, -760, -140, zt, 1720)); add("計器盤", "#d9d3c0", pn); add("計器盤の表示", "#20333b", comp([box(-1916, -1908, -600, -300, 1330, 1540)])); add("計器盤の計器", "#2f4c57", comp([cyl((-1908, y, 1200), mX, 48, 14) for y in (-620, -510, -390, -280)]))
    add("計器盤のボタン", "#4f9a7c", comp([cyl((-1908, y, 1060), mX, 17, 18) for y in (-600, -520, -440)])); add("非常停止ボタン", "#cf3b2b", cyl((-1908, -300, 1060), mX, 30, 34)); add("計器盤の表示", "#20333b", box(-1912, -1908, -200, -180, 900, 1010))
    # 振動の計測点
    V = [((-1192, y0 - 256, zs), mY), ((-568, y0 - 172, zs), mY), ((-130, y0 - 210, zs), mY), ((530, y0 - 178, zs), mY)]
    add("振動の計測点", "#cf3b2b", comp([cyl(p, d, 17, 42) for p, d in V] + [cyl((x, y0, z), Z, 17, 42) for x, z in ((-568, zs + 172), (-130, 1030), (530, zs + 178))]))
    save("screw", I, SC, tol=1.8, ang=.7, cull=9)



ALL = {"gearbox": gearbox, "hx": hx, "motor": motor, "screw": screw}
if __name__ == "__main__":
    for k in [a for a in sys.argv[1:] if a != "-v"] or ALL: ALL[k]()
