"""形状の三角形化・エッジ抽出・配置・干渉確認。結果はディスクに保存して再利用する"""
from __future__ import annotations
import math, os, pickle, tempfile
from pathlib import Path
import numpy as np
import cadquery as cq
from .core import REGISTRY, build_shape, key_of

CACHE = Path(os.environ.get("CRWB_DATA", Path.home() / ".crwb")) / "cache"
VER = "7"


def _disk(name, fn):
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{name}-{VER}.pkl"
    if f.exists():
        try:
            return pickle.loads(f.read_bytes())
        except Exception:
            f.unlink(missing_ok=True)
    r = fn()
    t = tempfile.NamedTemporaryFile(dir=CACHE, delete=False)
    t.write(pickle.dumps(r, protocol=5))
    t.close()
    os.replace(t.name, f)
    return r


def brep_cache(type_, js, fn):
    """B-rep をディスクに保存し、別プロセス（解析・図面）で作り直さない"""
    CACHE.mkdir(parents=True, exist_ok=True)
    import json
    f = CACHE / f"b{key_of(type_, json.loads(js))}-{VER}.brep"
    if f.exists():
        try:
            return cq.Shape.importBrep(str(f))
        except Exception:
            f.unlink(missing_ok=True)
    s = fn()
    t = f.with_suffix(f".{os.getpid()}.tmp")
    s.exportBrep(str(t))
    os.replace(t, f)
    return s


def tessellate(shape: cq.Shape, tol=None, ang=0.25):
    """面ごとに独立頂点の三角形。戻り: verts, tris, face_id, normals, edges(折れ線のリスト)"""
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopLoc import TopLoc_Location
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_REVERSED
    bb = shape.BoundingBox()
    tol = tol or max(bb.DiagonalLength * 4e-4, 0.05)
    BRepMesh_IncrementalMesh(shape.wrapped, tol, False, ang, True)
    V, T, F, N, off = [], [], [], [], 0
    for fi, f in enumerate(shape.Faces()):
        loc = TopLoc_Location()
        tr = BRep_Tool.Triangulation_s(f.wrapped, loc)
        if tr is None:
            continue
        trsf = loc.Transformation()
        n = tr.NbNodes()
        v = np.array([[p.X(), p.Y(), p.Z()] for p in (tr.Node(i + 1).Transformed(trsf) for i in range(n))])
        rev = f.wrapped.Orientation() == TopAbs_REVERSED
        t = np.array([tr.Triangle(i + 1).Get() for i in range(tr.NbTriangles())], int).reshape(-1, 3) - 1
        if rev:
            t = t[:, ::-1]
        fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        vn = np.zeros_like(v)
        for k in range(3):
            np.add.at(vn, t[:, k], fn)
        vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
        V.append(v); T.append(t + off); N.append(vn); F.append(np.full(len(t), fi)); off += n
    E = []
    for e in shape.Edges():
        g = e.geomType()
        n = 2 if g == "LINE" else max(8, min(64, int(e.Length() / max(tol * 25, 1)) + 8))
        try:
            E.append(np.array([p.toTuple() for p in e.positions(np.linspace(0, 1, n))]))
        except Exception:
            continue
    return dict(v=np.vstack(V).astype("f4"), t=np.vstack(T).astype("i4"), f=np.concatenate(F).astype("i4"), n=np.vstack(N).astype("f4"), e=[x.astype("f4") for x in E],
                vol=float(shape.Volume()), bbox=[bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax])


def mesh_of(type_: str, values: dict):
    v = REGISTRY[type_].clean(values)
    return _disk("m" + key_of(type_, v), lambda: tessellate(build_shape(type_, v)))


def feature_edges(type_, values, n_max=240):
    """稜線（隣り合う面の折れ角が 20° を超えるエッジ）上の点・接線。写真の輪郭照合に使う。
    戻り: dict(p(N,3), t(N,3))。点間隔は対角長の 1/500 程度"""
    v = REGISTRY[type_].clean(values)

    def fn():
        sh = build_shape(type_, v)
        ds = sh.BoundingBox().DiagonalLength / 500
        own = {}
        for f in sh.Faces():
            for e in f.Edges():
                own.setdefault(e.hashCode(), [e, []])[1].append(f)
        P, D = [], []
        for e, fs in own.values():
            if len(fs) == 1 or e.geomType() == "":
                continue                                                 # 円筒の継ぎ目
            try:
                L = e.Length()
                if L < ds * .5:
                    continue
                a = 0
                for u in (.31, .77):
                    m = e.positionAt(u)
                    a = max(a, fs[0].normalAt(m).getAngle(fs[1].normalAt(m)))
                if a < math.radians(20):
                    continue
                q = np.linspace(0, 1, int(min(max(L / ds, 3), n_max)))
                p = np.array([x.toTuple() for x in e.positions(q)])
                d = np.gradient(p, axis=0)
                P.append(p)
                D.append(d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12))
            except Exception:
                continue
        return dict(p=np.vstack(P).astype("f4"), t=np.vstack(D).astype("f4"))
    return _disk("e" + key_of(type_, v), fn)


def fine_mesh(type_, values):
    v = REGISTRY[type_].clean(values)

    def fn():
        sh = build_shape(type_, v)
        import cadquery as cq_
        s2 = cq_.Shape.cast(_copy(sh.wrapped))                            # 粗い三角形を消してから細かく切る
        m = tessellate(s2, sh.BoundingBox().DiagonalLength * 2e-4, .1)
        return {k: m[k] for k in ("v", "t", "n", "f")}
    return _disk("f" + key_of(type_, v), fn)


def _copy(w):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    return BRepBuilderAPI_Copy(w, True, False).Shape()


# 補機は中実の簡略形状なので、実機相当の質量になる係数を掛ける
MASS_FACTOR = {"motor": .62, "panel": .14, "gearbox": .45, "pedestal": .6, "filter": .22, "jbox": .16, "transmitter": .8, "thermo": .7, "relief": .85}


def mass_of(type_, values, material=None):
    from .standards import MATERIALS
    return mesh_of(type_, values)["vol"] * MATERIALS[material or REGISTRY[type_].material]["rho"] * 1e-9 * MASS_FACTOR.get(type_, 1.0) * REGISTRY[type_].mass_factor(REGISTRY[type_].clean(values))


def step_file(type_: str, values: dict, path):
    cq.exporters.export(cq.Workplane().add(build_shape(type_, values)), str(path), "STEP")


def location(pl) -> cq.Location:
    return cq.Plane(origin=tuple(pl[0]), normal=tuple(pl[1]), xDir=tuple(pl[2])).location


def interference(a, b):
    """(種別, 値, 配置) の組 2 つの干渉体積 [mm3]"""
    A, B = (build_shape(t, v).moved(location(p)) for t, v, p in (a, b))
    x = A.intersect(B)
    return float(x.Volume()) if x else 0.0


def sample_surface(m: dict, n: int, seed=0):
    """三角形面積に比例した表面点と法線"""
    v, t = m["v"].astype(float), m["t"]
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    fn = np.cross(b - a, c - a)
    ar = np.linalg.norm(fn, axis=1)
    rng = np.random.default_rng(seed)
    i = rng.choice(len(t), n, p=ar / ar.sum())
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    p = (1 - r1)[:, None] * a[i] + (r1 * (1 - r2))[:, None] * b[i] + (r1 * r2)[:, None] * c[i]
    return p, fn[i] / np.maximum(ar[i], 1e-12)[:, None], i
