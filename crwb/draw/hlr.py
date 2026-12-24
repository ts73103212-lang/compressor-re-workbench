"""陰線処理と断面の抽出。戻り値は各ビューの 2D 図形（モデル寸法 mm）"""
from __future__ import annotations
import math
import numpy as np
import cadquery as cq
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape, HLRBRep_PolyAlgo, HLRBRep_PolyHLRToShape
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.BRepLib import BRepLib
from OCP.BRepMesh import BRepMesh_IncrementalMesh


def _ent(e):
    """2D に落としたエッジ → ('L',p,q) / ('A',c,r,a0,a1) / ('P',点列)"""
    g = e.geomType()
    if g == "LINE":
        a, b = e.startPoint(), e.endPoint()
        return ("L", (a.x, a.y), (b.x, b.y))
    if g == "CIRCLE":
        c, r = e.arcCenter(), e.radius()
        n = 3
        p = [e.positionAt(t) for t in np.linspace(0, 1, n)]
        a = [math.degrees(math.atan2(q.y - c.y, q.x - c.x)) for q in p]
        if e.IsClosed() and (p[0] - p[-1]).Length < 1e-6 * max(r, 1):
            return ("A", (c.x, c.y), r, 0.0, 360.0)
        d = (a[1] - a[0] + 180) % 360 - 180
        s, t = (a[0], a[2]) if d > 0 else (a[2], a[0])
        return ("A", (c.x, c.y), r, s % 360, s % 360 + (t - s) % 360)
    n = max(3, min(48, int(e.Length() / 2.5) + 3))
    return ("P", [(p.x, p.y) for p in e.positions(np.linspace(0, 1, n))])


def _edges(comp):
    if comp is None or comp.IsNull():
        return []
    BRepLib.BuildCurves3d_s(comp)
    out = []
    for e in cq.Shape.cast(comp).Edges():
        try:
            if e.Length() > 1e-3:
                out.append(_ent(e))
        except Exception:
            pass
    return out


def _simplify(pts, tol):
    """Douglas-Peucker"""
    if len(pts) < 3:
        return pts
    P = np.asarray(pts)
    keep = np.zeros(len(P), bool)
    keep[[0, -1]] = True
    st = [(0, len(P) - 1)]
    while st:
        a, b = st.pop()
        if b - a < 2:
            continue
        d = P[b] - P[a]
        q = P[a + 1:b] - P[a]
        L = math.hypot(*d)
        h = np.abs(d[0] * q[:, 1] - d[1] * q[:, 0]) / L if L > 1e-9 else np.hypot(q[:, 0], q[:, 1])
        i = int(h.argmax())
        if h[i] > tol:
            keep[a + 1 + i] = True
            st += [(a, a + 1 + i), (a + 1 + i, b)]
    return P[keep].tolist()


def chain(segs, tol=.01):
    """ばらばらの短い線分をつないで折れ線にする"""
    from collections import defaultdict
    key = lambda p: (round(p[0] / tol), round(p[1] / tol))
    adj = defaultdict(list)
    seen = set()
    S = []
    for a, b in segs:
        ka, kb = key(a), key(b)
        if ka == kb or (min(ka, kb), max(ka, kb)) in seen:
            continue
        seen.add((min(ka, kb), max(ka, kb)))
        adj[ka].append(len(S))
        adj[kb].append(len(S))
        S.append((a, b, ka, kb))
    used = [False] * len(S)
    out = []
    order = sorted(range(len(S)), key=lambda i: min(len(adj[S[i][2]]), len(adj[S[i][3]])) == 2)
    for i in order:
        if used[i]:
            continue
        used[i] = True
        a, b, ka, kb = S[i]
        pts = [a, b]
        for rev in (False, True):
            k = ka if rev else kb
            while len(adj[k]) == 2:
                j = next((x for x in adj[k] if not used[x]), None)
                if j is None:
                    break
                used[j] = True
                p, q, kp, kq = S[j]
                n, k = (q, kq) if kp == k else (p, kp)
                pts = [n] + pts if rev else pts + [n]
        out.append(pts)
    return out


def _arc(c, tol):
    """折れ線が 1 つの円弧に載っていれば円弧に戻す"""
    P = np.asarray(c)
    if len(P) < 8:
        return None
    A = np.c_[2 * P, np.ones(len(P))]
    x, *_ = np.linalg.lstsq(A, (P ** 2).sum(1), rcond=None)
    r2 = x[2] + x[0] ** 2 + x[1] ** 2
    if r2 <= 0:
        return None
    r = math.sqrt(r2)
    if np.abs(np.hypot(*(P - x[:2]).T) - r).max() > tol or r > 1e5:
        return None
    a = np.unwrap(np.arctan2(P[:, 1] - x[1], P[:, 0] - x[0]))
    d = np.diff(a)
    if not ((d > 0).all() or (d < 0).all()) or abs(a[-1] - a[0]) < .15:
        return None
    if np.hypot(*(P[0] - P[-1])) < tol * .1:
        return ("A", (x[0], x[1]), r, 0.0, 360.0)
    lo, hi = math.degrees(min(a[0], a[-1])), math.degrees(max(a[0], a[-1]))
    return ("A", (x[0], x[1]), r, lo % 360, lo % 360 + hi - lo)


def _dir_ok(v):
    return gp_Dir(*[float(x) for x in v])


def cut_half(shape, view):
    """断面: 切断面より手前（法線側）を取り除く"""
    bb = shape.BoundingBox()
    L = bb.DiagonalLength * 2 + 100
    pl = cq.Plane(origin=view.section, normal=view.normal, xDir=view.xdir)
    b = cq.Workplane(pl).rect(2 * L, 2 * L).extrude(L).val()
    s = shape.cut(b)
    if s.Volume() <= 0:
        raise ValueError("切断面が部品の外にあります")
    return s


def faces_on(shape, view):
    """切断面上の面の輪郭（外形+穴）→ 2D 多角形のリスト"""
    n = cq.Vector(*view.normal).normalized()
    o = cq.Vector(*view.section)
    x = cq.Vector(*view.xdir).normalized()
    y = n.cross(x)
    out = []
    for f in shape.Faces():
        if f.geomType() != "PLANE":
            continue
        c = f.Center()
        if abs((c - o).dot(n)) > 1e-3 or f.normalAt().dot(n) < .999:
            continue
        for w in [f.outerWire()] + f.innerWires():
            pts = []
            for e in _ordered(w):
                k = 2 if e.geomType() == "LINE" else max(6, min(90, int(e.Length() / 2) + 4))
                q = [e.positionAt(t) for t in np.linspace(0, 1, k)]
                if e.wrapped.Orientation().value == 1:
                    q = q[::-1]
                if pts and (q[0] - pts[-1]).Length > (q[-1] - pts[-1]).Length:
                    q = q[::-1]
                pts += q
            out.append([((p).dot(x), (p).dot(y)) for p in pts])
    return out


def _ordered(w):
    from OCP.BRepTools import BRepTools_WireExplorer
    ex = BRepTools_WireExplorer(w.wrapped)
    r = []
    while ex.More():
        r.append(cq.Edge(ex.Current()))
        ex.Next()
    return r or w.Edges()


def project(shape, view, poly=False):
    """戻り: dict(vis, hid, smooth, faces, bbox)"""
    n, x = view.normal, view.xdir
    faces = []
    if view.section:
        shape = cut_half(shape, view)
        faces = faces_on(shape, view)
    pr = HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), _dir_ok(n), _dir_ok(x)))
    if poly:
        bb = shape.BoundingBox()
        BRepMesh_IncrementalMesh(shape.wrapped, bb.DiagonalLength * 5e-4, False, .2, True)
        h = HLRBRep_PolyAlgo()
        h.Load(shape.wrapped)
        h.Projector(pr)
        h.Update()
        t = HLRBRep_PolyHLRToShape()
        t.Update(h)
    else:
        h = HLRBRep_Algo()
        h.Add(shape.wrapped)
        h.Projector(pr)
        h.Update()
        h.Hide()
        t = HLRBRep_HLRToShape(h)
    vis = _edges(t.VCompound()) + _edges(t.OutLineVCompound())
    smooth = _edges(t.Rg1LineVCompound())
    hid = (_edges(t.HCompound()) + _edges(t.OutLineHCompound())) if view.hidden and not view.section else []
    if poly:
        def merge(L):
            segs = [(a[1], a[2]) for a in L if a[0] == "L"] + [(p, q) for a in L if a[0] == "P" for p, q in zip(a[1], a[1][1:])]
            tol = shape.BoundingBox().DiagonalLength
            return [_arc(c, tol * 2.5e-4) or ("P", _simplify(c, tol * 6e-5)) for c in chain(segs, tol * 1e-6)]
        vis, hid, smooth = merge(vis), merge(hid), []
    return dict(vis=vis, hid=hid, smooth=smooth, faces=faces, bbox=bounds(vis + hid))


def bounds(ents):
    xs, ys = [], []
    for e in ents:
        if e[0] == "L":
            p = [e[1], e[2]]
        elif e[0] == "A":
            n = max(2, int((e[4] - e[3]) / 10) + 2)
            p = [(e[1][0] + e[2] * math.cos(math.radians(a)), e[1][1] + e[2] * math.sin(math.radians(a))) for a in np.linspace(e[3], e[4], n)]
        else:
            p = e[1]
        xs += [q[0] for q in p]
        ys += [q[1] for q in p]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 1, 1)


def hatch(polys, pitch, ang=45):
    """多角形群（偶奇規則）のハッチング線"""
    if not polys:
        return []
    c, s = math.cos(math.radians(-ang)), math.sin(math.radians(-ang))
    R = np.array([[c, -s], [s, c]])
    E = []
    for p in polys:
        q = np.asarray(p) @ R.T
        E.append(np.hstack([q, np.roll(q, -1, 0)]))
    E = np.vstack(E)
    lo, hi = E[:, [1, 3]].min(), E[:, [1, 3]].max()
    out = []
    for y in np.arange(math.ceil(lo / pitch) * pitch + 1e-6, hi, pitch):
        m = (E[:, 1] > y) != (E[:, 3] > y)
        e = E[m]
        x = np.sort(e[:, 0] + (y - e[:, 1]) * (e[:, 2] - e[:, 0]) / (e[:, 3] - e[:, 1]))
        for a, b in zip(x[::2], x[1::2]):
            if b - a > .02 * pitch:
                P = np.array([[a, y], [b, y]]) @ R
                out.append((tuple(P[0]), tuple(P[1])))
    return out
