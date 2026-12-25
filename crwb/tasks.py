"""別プロセスで動く計算の入口（jobs.py から呼ばれる）"""
from __future__ import annotations
import io, json, zipfile
from pathlib import Path
import numpy as np
from .core import REGISTRY
from .parts.unit import get_unit
from .perf.system import clean

_pool = None


def pool():
    global _pool
    if _pool is None:
        from concurrent.futures import ProcessPoolExecutor
        from .jobs import CTX, NPOOL
        _pool = ProcessPoolExecutor(NPOOL, mp_context=CTX)
    return _pool


def pack(arrays: dict, extra=None) -> bytes:
    """画面へ渡すバイナリ: [u32 ヘッダ長][JSON][配列...]（4 バイト境界）"""
    hd, off, bufs = [], 0, []
    for k, a in arrays.items():
        a = np.ascontiguousarray(a)
        a = a.astype({"f": "<f4", "i": "<i4", "u": "<u4", "b": "<i4"}[a.dtype.kind])
        b = a.tobytes()
        hd.append(dict(name=k, type=a.dtype.kind, shape=list(a.shape), off=off))
        bufs.append(b)
        off += len(b)
    h = json.dumps(dict(arrays=hd, **(extra or {})), ensure_ascii=False).encode()
    h += b" " * (-len(h) % 4)
    return len(h).to_bytes(4, "little") + h + b"".join(bufs)


def mesh_bin(type_, values):
    from .geom import mesh_of
    m = mesh_of(type_, values)
    E = [np.repeat(e, 2, 0)[1:-1] for e in m["e"] if len(e) > 1]
    return pack(dict(v=m["v"], n=m["n"], t=m["t"], f=m["f"], e=np.vstack(E) if E else np.zeros((0, 3), "f4")), dict(vol=m["vol"], bbox=m["bbox"], faces=int(m["f"].max()) + 1))


def mass(type_, values, material):
    from .geom import mass_of
    return mass_of(type_, values, material)


def photo_scene(js, q):
    """ユニット全体の稜線を写真に重ねる線分"""
    from .rev import trace as T
    return pack(dict(s=T.unit_edges(js, T.Cam.of(q))))


def anchor(type_, values, M, p):
    from .rev import trace as T
    return T.anchor(type_, values, M, p)


# ---- 図面・形状の出力（形状用プールで実行） ----
def sheet(kind, fmt, args):
    from .draw import export
    sh = _sheet(kind, args)
    if fmt == "svg":
        return export.svg(sh).encode(), dict(scale=sh.sc, fit=bool(sh.fit))
    if fmt == "pdf":
        return export.pdf(sh), {}
    return _dxf(sh), {}


def _sheet(kind, a):
    from .draw import sheet as S
    if kind in ("unit", "piping"):
        ms = {i: mass(t, a["V"][i], a["materials"].get(i)) for i, t, *_ in get_unit(a["unit"]).parts}
        return S.unit_sheet(a["unit"], a["V"], a["info"], a.get("paper") or "A2", a.get("scale"), ms, a["materials"], kind == "piping")
    return S.part_sheet(a["type"], a["values"], a["meta"], a["info"], a.get("paper") or "A3", a.get("scale"), a.get("marks", True), a.get("three", True))


def _dxf(sh):
    import tempfile, os
    from .draw import export
    f = tempfile.NamedTemporaryFile(suffix=".dxf", delete=False)
    f.close()
    try:
        export.dxf(sh, f.name)
        return Path(f.name).read_bytes()
    finally:
        os.unlink(f.name)


def step(type_, values, fmt="step"):
    import tempfile, os
    from .geom import build_shape, mesh_of, step_file
    f = tempfile.NamedTemporaryFile(suffix="." + fmt, delete=False)
    f.close()
    try:
        if fmt == "step":
            step_file(type_, REGISTRY[type_].clean(values), f.name)
        else:
            import trimesh
            m = mesh_of(type_, values)
            trimesh.Trimesh(m["v"], m["t"], process=True).export(f.name)
        return Path(f.name).read_bytes()
    finally:
        os.unlink(f.name)


def step_unit(progress, unit, V, out):
    import cadquery as cq
    from .geom import build_shape, location
    U = get_unit(unit)
    pl = U.place(V)
    a = cq.Assembly(name=unit)
    for k, (i, t, nm, _) in enumerate(U.parts):
        progress(k / len(U.parts), nm)
        h = REGISTRY[t].color.lstrip("#")
        a.add(build_shape(t, V[i]), name=i, loc=location(pl[i]), color=cq.Color(*(int(h[j:j + 2], 16) / 255 for j in (0, 2, 4))))
    a.export(out) if hasattr(a, "export") else a.save(out)
    return dict(file=Path(out).name, name=f"{U.name}.step")


def drawings(progress, unit, items, unit_args, piping_args, fmts, out):
    """部品図一式 + 全体図 + 配管計装図。PDF は 1 冊、DXF は図面ごと"""
    from .draw import export
    shs = []
    ex = pool()
    fs = [ex.submit(_sheet, "unit", unit_args), ex.submit(_sheet, "piping", piping_args), *(ex.submit(_sheet, "part", a) for a in items)]
    for k, (f, a) in enumerate(zip(fs, [unit_args, piping_args, *items])):
        shs.append((a["info"]["no"] or a.get("iid", "00"), a["info"]["name"], f.result()))
        progress((k + 1) / len(fs) * .85, a["info"]["name"])
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if "pdf" in fmts:
            z.writestr("図面一式.pdf", export.pdf([s for *_, s in shs]))
        if "dxf" in fmts:
            for (no, nm, _), f in zip(shs, [ex.submit(_dxf, s) for *_, s in shs]):
                z.writestr(f"dxf/{no}_{nm}.dxf".replace(" ", "_"), f.result())
    return dict(file=Path(out).name, name="図面一式.zip", count=len(shs))


# ---- 解析 ----
def fem(progress, out, **a):
    from .fem.run import analyze
    r = analyze(progress=progress, **a)
    arr = {k: r[k] for k in ("X", "T", "tag", "vm", "u", "p1", "p3", "modes") if k in r}
    Path(out).write_bytes(pack(arr, dict(summary=clean(r["summary"]))))
    return dict(clean(r["summary"]), file=Path(out).name)


def rotor(progress, kind, V, op, k_brg=None):
    from .fem.rotor import from_unit
    progress(.1, "危険速度を計算しています")
    return clean(from_unit(kind, V, op, k_brg))


def opt_perf(progress, **a):
    from .opt import engine
    return engine.perf(progress=progress, **a)


def opt_strength(progress, **a):
    from .opt import engine
    return clean(engine.strength(progress=progress, pool=pool(), **a))


def _touch(A, B, box):
    """三角形メッシュどうしが交わる可能性があるか。False なら表面は離れている。A, B: (v, t)"""
    P = []
    for v, t in (A, B):
        q = v[t]
        lo, hi = q.min(1), q.max(1)
        k = np.all((lo <= box[1]) & (hi >= box[0]), axis=1)
        if not k.any():
            return False
        P.append((lo[k], hi[k]))
    (la, ha), (lb, hb) = sorted(P, key=lambda x: len(x[0]))
    k = np.argsort(lb[:, 0])
    lb, hb = lb[k], hb[k]
    for i in range(0, len(la), 256):
        l, h = la[i:i + 256], ha[i:i + 256]
        m = slice(0, np.searchsorted(lb[:, 0], h[:, 0].max(), "right"))
        k = np.all((lb[m] <= h.max(0)) & (hb[m] >= l.min(0)), axis=1)
        x, y = lb[m][k], hb[m][k]
        if len(x) and np.any(np.all((l[:, None] <= y[None]) & (h[:, None] >= x[None]), axis=2)):
            return True
    return False


def _inside(p, v, t):
    """点 p が閉じたメッシュの内側か（+X 方向の交差回数）"""
    a, b, c = (v[t[:, k]] - p for k in range(3))
    d = lambda u, w: u[:, 1] * w[:, 2] - u[:, 2] * w[:, 1]
    x, y, z = d(b, c), d(c, a), d(a, b)
    s_ = x + y + z
    k = ((x > 0) & (y > 0) & (z > 0)) | ((x < 0) & (y < 0) & (z < 0))
    return bool(k.any() and np.sum((a[k, 0] * x[k] + b[k, 0] * y[k] + c[k, 0] * z[k]) / s_[k] > 0) % 2)


def _pairs(ref, V, idx):
    """組の一覧について重なり体積 [cm3] を求める（形状用プールで実行）"""
    from .geom import build_shape, location, mesh_of
    from .parts.unit import matrix
    U = get_unit(ref)
    pl, ty = U.place(V), {q[0]: q[1] for q in U.parts}
    M, S, out = {}, {}, []

    def mesh(i):
        if i not in M:
            m, X = mesh_of(ty[i], V[i]), matrix(pl[i])
            M[i] = (m["v"].astype(float) @ X[:3, :3].T + X[:3, 3], m["t"])
        return M[i]

    def solids(i):
        if i not in S:
            S[i] = [(x, x.BoundingBox()) for x in build_shape(ty[i], V[i]).moved(location(pl[i])).Solids()]
        return S[i]
    hit = lambda p, q: not (p.xmax < q.xmin or q.xmax < p.xmin or p.ymax < q.ymin or q.ymax < p.ymin or p.zmax < q.zmin or q.zmax < p.zmin)
    for a, b in idx:
        A, B = mesh(a), mesh(b)
        box = np.maximum(A[0].min(0), B[0].min(0)), np.minimum(A[0].max(0), B[0].max(0))
        if not _touch(A, B, box) and not _inside(B[0][0], *A) and not _inside(A[0][0], *B):
            continue
        v = 0.0
        for x, p in solids(a):
            for y, q in solids(b):
                if hit(p, q):
                    r = x.intersect(y)
                    v += float(r.Volume()) if r else 0.0
        if v > 0:
            out.append((a, b, v / 1000))
    return out


def interference(progress, unit, V):
    """全部品の組について重なりを調べる。離れている組はメッシュで先に除き、残りだけ形状どうしの共通部分を計算する"""
    from .geom import mesh_of
    from .parts.unit import matrix
    U = get_unit(unit)
    pl, nm = U.place(V), {q[0]: q[2] for q in U.parts}
    ex = pool()
    progress(.02, "形状を用意しています")
    fs = [ex.submit(_bbox, t, V[i], matrix(pl[i])) for i, t, *_ in U.parts]
    bb = {}
    for k, (f, q) in enumerate(zip(fs, U.parts)):
        bb[q[0]] = f.result()
        progress(.02 + .4 * k / len(fs), q[2])
    ids = [q[0] for q in U.parts]
    cand = [(a, b) for k, a in enumerate(ids) for b in ids[k + 1:] if np.all(bb[a][0] <= bb[b][1]) and np.all(bb[b][0] <= bb[a][1])]
    n = 12
    fs = [ex.submit(_pairs, unit, V, cand[i:i + n]) for i in range(0, len(cand), n)]
    out, jn = [], U.joined(V)
    for k, f in enumerate(fs):
        for a, b, v in f.result():
            if v > (60 if frozenset((a, b)) in jn else 1):              # ねじ込み・溶接・グランドの重なりは正常
                out.append(dict(a=a, b=b, an=nm[a], bn=nm[b], vol=v))
        progress(.42 + .58 * (k + 1) / len(fs), f"部品どうしの重なりを調べています（{min((k + 1) * n, len(cand))} / {len(cand)} 組）")
    return dict(items=sorted(out, key=lambda x: -x["vol"]), pairs=len(ids) * (len(ids) - 1) // 2)


def _bbox(t, v, M):
    from .geom import mesh_of
    q = mesh_of(t, v)["v"] @ M[:3, :3].T + M[:3, 3]
    return q.min(0) - .5, q.max(0) + .5


# ---- 配置検討 ----
def slim(p):
    """配置の計算に要る項目だけ"""
    return {k: p[k] for k in ("unit", "extra", "off", "values", "unlocked", "materials", "op", "layout") if k in p}


def layout_plan(p, lay):
    from .layout import route
    return route.refresh(p, lay)


def layout_options(p, lay, iid):
    from .layout import route
    return route.options(p, lay, iid)


def layout_check(progress, p, lay):
    from .layout import search
    return search.check(p, lay, "exact", progress)


def layout_test(progress, p, lay, names, assume):
    from .layout import optest, search
    from .parts.unit import get_unit as gu
    progress(.05, "配置から計算の条件を作っています")
    ref, V = search.solved(p, lay)
    P = optest.Plant(gu(ref), V, p["op"], p["materials"], assume)
    out = []
    for k, n in enumerate(names):
        progress(.1 + .9 * k / len(names), f"{optest.TESTS[n]}を計算しています")
        out.append(optest._one(P, n))
    return dict(tests=out, info=optest.info(P))


def layout_search(progress, p, lay, move, reach, turn):
    from .layout import search
    return clean(search.run(progress, pool(), p, lay, move, reach, turn))


# ---- 写真・点群 ----
def _img(f):
    import cv2
    return cv2.imdecode(np.fromfile(f, "u1"), 1)


def _imw(f, a):
    import cv2
    cv2.imencode(".png", a)[1].tofile(str(f))


def identify(progress, img, rect, candidates, mask_out, f=None):
    from .rev import identify as I
    progress(.05, "対象物を背景から切り出しています")
    m = I.segment(_img(img), rect)
    _imw(mask_out, m * 255)
    progress(.2, "部品の種類を照合しています")
    seen, c = set(), []
    for t, v, nm in candidates:
        if t not in seen:
            seen.add(t)
            c.append((t, v, nm))
    r = I.types(m, c, lambda a, s: progress(.2 + .8 * a, s), f)
    ys, xs = np.nonzero(m)
    return clean(dict(types=r[:6], box=[xs.min(), ys.min(), xs.max(), ys.max()], cover=float(m.mean())))


def autopose(progress, img, mask, f, type, values, fs=.02, k=None):
    from .rev import identify as I
    progress(.1, "向きの候補を調べています")
    return clean(I.auto_pose(_img(img), f, (_img(mask)[..., 0] > 127).astype("u1"), type, values, fs=fs, k=k))


def photo_fit(progress, type, values, photos, keys, ints, prior, fix_f=False, lens=True):
    from .rev import fit
    ph = [fit.Photo(_img(p["img"]), p["pose"]["f"], p["pose"]["rvec"], p["pose"]["tvec"], p.get("fs", .03), k=p["pose"].get("k")) for p in photos]
    return clean(fit.refine(type, values, ph, keys, prior, pool(), progress, ints=ints, fix_f=fix_f, lens_=lens))


def cloud_fit(progress, pts, type, values, keys, prior, out):
    from .rev import cloud
    from .geom import mesh_of
    P = np.load(pts)["p"].astype(float)
    r = cloud.fit(P, type, values, keys, prior, pool(), progress)
    d = cloud.deviation(P, type, r["values"], r["R"], r["t"])
    m = mesh_of(type, r["values"])
    Path(out).write_bytes(pack(dict(v=m["v"], t=m["t"], n=m["n"], dev=np.nan_to_num(d["vert"], nan=1e9), pts=d["q"], r=d["r"]), {}))
    return dict(clean(r), file=Path(out).name)


def cloud_dev(progress, pts, type, values, R, t, out):
    from .rev import cloud
    from .geom import mesh_of
    P = np.load(pts)["p"].astype(float)
    d = cloud.deviation(P, type, values, R, t)
    m = mesh_of(type, values)
    Path(out).write_bytes(pack(dict(v=m["v"], t=m["t"], n=m["n"], dev=np.nan_to_num(d["vert"], nan=1e9), pts=d["q"], r=d["r"]), {}))
    return clean(dict(rms=d["rms"], p95=d["p95"], max=d["max"], out=d["out"], file=Path(out).name))


def ai_photo(progress, img, type, known):
    from .rev import ai
    progress(.2, "AI が写真を読み取っています（1 分ほどかかることがあります）")
    return ai.photo(_img(img), REGISTRY[type], known, {t: c.name for t, c in REGISTRY.items()}).model_dump()


def ai_drawing(progress, img, type):
    from .rev import ai
    progress(.2, "AI が図面を読み取っています（1 分ほどかかることがあります）")
    return ai.drawing(_img(img), REGISTRY[type]).model_dump()


def report(progress, fmt, data, out):
    from . import report as R
    getattr(R, fmt)(progress, data, out)
    return dict(file=Path(out).name, name=data["filename"] + "." + fmt)
