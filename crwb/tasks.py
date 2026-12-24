"""別プロセスで動く計算の入口（jobs.py から呼ばれる）"""
from __future__ import annotations
import io, json, zipfile
from pathlib import Path
import numpy as np
from .core import REGISTRY
from .parts.unit import UNITS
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
    if kind == "unit":
        ms = {i: mass(t, a["V"][i], a["materials"].get(i)) for i, t, *_ in UNITS[a["unit"]].parts}
        return S.unit_sheet(a["unit"], a["V"], a["info"], a.get("paper") or "A2", a.get("scale"), ms, a["materials"])
    return S.part_sheet(a["type"], a["values"], a["meta"], a["info"], a.get("paper") or "A3", a.get("scale"), a.get("marks", True))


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
    U = UNITS[unit]
    pl = U.place(V)
    a = cq.Assembly(name=unit)
    for k, (i, t, nm, _) in enumerate(U.parts):
        progress(k / len(U.parts), nm)
        h = REGISTRY[t].color.lstrip("#")
        a.add(build_shape(t, V[i]), name=i, loc=location(pl[i]), color=cq.Color(*(int(h[j:j + 2], 16) / 255 for j in (0, 2, 4))))
    a.export(out) if hasattr(a, "export") else a.save(out)
    return dict(file=Path(out).name, name=f"{U.name}.step")


def drawings(progress, unit, items, unit_args, fmts, out):
    """部品図一式 + 全体図。PDF は 1 冊、DXF は図面ごと"""
    from .draw import export
    shs = []
    n = len(items) + 1
    for k, a in enumerate(items):
        progress(k / n * .9, a["info"]["name"])
        shs.append((a["info"]["no"] or a["iid"], a["info"]["name"], _sheet("part", a)))
    progress(.88, "全体図")
    shs.insert(0, (unit_args["info"]["no"] or "00", "全体図", _sheet("unit", unit_args)))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if "pdf" in fmts:
            z.writestr("図面一式.pdf", export.pdf([s for *_, s in shs]))
        if "dxf" in fmts:
            for no, nm, s in shs:
                z.writestr(f"dxf/{no}_{nm}.dxf".replace(" ", "_"), _dxf(s))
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


def interference(progress, unit, V):
    from .geom import build_shape, location
    U = UNITS[unit]
    pl = U.place(V)
    sh = {}
    for k, (i, t, nm, _) in enumerate(U.parts):
        progress(.4 * k / len(U.parts), nm)
        sh[i] = (nm, build_shape(t, V[i]).moved(location(pl[i])))
    ids = list(sh)
    bb = {i: s.BoundingBox() for i, (_, s) in sh.items()}
    out, n, tot = [], 0, len(ids) * (len(ids) - 1) // 2
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            n += 1
            A, B = sh[ids[a]][1], sh[ids[b]][1]
            p, q = bb[ids[a]], bb[ids[b]]
            if p.xmax < q.xmin or q.xmax < p.xmin or p.ymax < q.ymin or q.ymax < p.ymin or p.zmax < q.zmin or q.zmax < p.zmin:
                continue
            x = A.intersect(B)
            v = float(x.Volume()) if x else 0.0
            if v > 1000:
                out.append(dict(a=ids[a], b=ids[b], an=sh[ids[a]][0], bn=sh[ids[b]][0], vol=v / 1000))
        progress(.4 + .6 * n / tot, "部品どうしの重なりを調べています")
    return dict(items=sorted(out, key=lambda x: -x["vol"]), pairs=tot)


# ---- 写真・点群 ----
def _img(f):
    import cv2
    return cv2.imdecode(np.fromfile(f, "u1"), 1)


def _imw(f, a):
    import cv2
    cv2.imencode(".png", a)[1].tofile(str(f))


def identify(progress, img, rect, candidates, mask_out):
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
    r = I.types(m, c, lambda f, s: progress(.2 + .8 * f, s))
    ys, xs = np.nonzero(m)
    return clean(dict(types=r[:6], box=[xs.min(), ys.min(), xs.max(), ys.max()], cover=float(m.mean())))


def autopose(progress, img, mask, f, type, values, fs=.02):
    from .rev import identify as I
    progress(.1, "向きの候補を調べています")
    return clean(I.auto_pose(_img(img), f, (_img(mask)[..., 0] > 127).astype("u1"), type, values, fs=fs))


def photo_fit(progress, type, values, photos, keys, ints, prior, fix_f=False):
    from .rev import fit
    ph = [fit.Photo(_img(p["img"]), p["pose"]["f"], p["pose"]["rvec"], p["pose"]["tvec"], p.get("fs", .03)) for p in photos]
    return clean(fit.refine(type, values, ph, keys, prior, pool(), progress, ints=ints, fix_f=fix_f))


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
