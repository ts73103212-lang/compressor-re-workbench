"""ローカル Web アプリ（FastAPI）。起動: python -m crwb"""
from __future__ import annotations
import asyncio, json, math, os, re, uuid
from concurrent.futures import ProcessPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlparse
import cv2
import numpy as np
from fastapi import Body, FastAPI, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from . import __version__, jobs, store, tasks
from .core import REGISTRY, SOURCES
from .draw.sheet import PAPER, SCALES
from .opt.engine import OBJ, PERF_VARS
from .parts.unit import UNITS, get_unit
from .perf import gas, system
from .rev import mount, unitphoto
from .rev.unitphoto import UNIT
from .standards import MATERIALS

WEB = Path(__file__).resolve().parent.parent / "web"
geo: ProcessPoolExecutor = None
mgr: jobs.Manager = None


@asynccontextmanager
async def life(app):
    global geo, mgr
    store.PROJ.mkdir(parents=True, exist_ok=True)
    geo = ProcessPoolExecutor(jobs.NPOOL, mp_context=jobs.CTX)
    mgr = jobs.Manager(2)
    for _ in range(jobs.NPOOL):
        geo.submit(tasks.mass, "coupling", {}, None)                      # 起動直後の待ち時間を減らす
    yield
    mgr.close()
    geo.shutdown(wait=False, cancel_futures=True)


app = FastAPI(title="圧縮機リバースエンジニアリング・ワークベンチ", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)
HOSTS = {"127.0.0.1", "localhost", "[::1]", "testserver"} | set(filter(None, os.environ.get("CRWB_HOSTS", "").split(",")))


@app.middleware("http")
async def guard(req: Request, nxt):
    """他サイトのページから操作されるのを防ぐ（Host と Origin の確認）"""
    h = re.sub(r":\d+$", "", req.headers.get("host", ""))
    o = req.headers.get("origin")
    if h not in HOSTS or (o and req.method != "GET" and urlparse(o).netloc != req.headers.get("host")):
        return JSONResponse(dict(error="許可されていない接続元です"), 403)
    r = await nxt(req)
    r.headers["Cache-Control"] = r.headers.get("Cache-Control", "no-cache")
    r.headers["X-Content-Type-Options"] = "nosniff"
    if r.headers.get("content-type", "").startswith("text/html"):
        r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; worker-src 'self' blob:; frame-ancestors 'none'"
    return r


@app.exception_handler(ValueError)
async def _ve(_, e):
    return JSONResponse(dict(error=str(e)), 400)


@app.exception_handler(KeyError)
async def _ke(_, e):
    return JSONResponse(dict(error=str(e.args[0]) if e.args and isinstance(e.args[0], str) and " " not in e.args[0] and len(e.args[0]) > 6 else f"必要な項目がありません（{e}）"), 404)


async def in_geo(fn, *a):
    global geo
    from concurrent.futures.process import BrokenProcessPool
    try:
        return await asyncio.wrap_future(geo.submit(fn, *a))
    except BrokenProcessPool:
        geo = ProcessPoolExecutor(jobs.NPOOL, mp_context=jobs.CTX)
        return await asyncio.wrap_future(geo.submit(fn, *a))


def bin_(b, mime="application/octet-stream", name=None):
    return Response(b, media_type=mime, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"} if name else {})


def V_of(p):
    return store.solve(p)[0]


def fpath(pid, name):
    if not re.fullmatch(r"[\w.\-]{1,80}", name) or ".." in name:
        raise KeyError("ファイルがありません")
    return store.pdir(pid) / "files" / name


# ---------------- 共通 ----------------
@app.get("/api/meta")
def meta():
    from .rev import ai
    from .rev.photo import SHEET
    return dict(version=__version__, parts={t: c.spec() | dict(cases=bool(not c.aux)) for t, c in REGISTRY.items()}, units=[dict(type=u.type, name=u.name, desc=u.desc, kind=u.spec["kind"], n=len(get_unit(u.type).parts)) for u in UNITS.values()],
                materials={k: dict(v) for k, v in MATERIALS.items()}, sources={k: v[0] for k, v in SOURCES.items()}, gases={k: (v if isinstance(v, str) else (v.get("name") if isinstance(v, dict) else (v[0] if isinstance(v, (list, tuple)) else k))) for k, v in gas.GASES.items()},
                perf_vars=PERF_VARS, obj={k: v[0] for k, v in OBJ.items()}, papers=list(PAPER), scales=[f"{a:g}:{b:g}" for a, b in SCALES], ai=ai.status(), marker=SHEET)


@app.get("/api/projects")
def projects():
    return store.listing()


@app.post("/api/projects")
def new_project(b: dict = Body(...)):
    if b.get("sample"):
        from . import samples
        return dict(id=samples.create(b["sample"])["id"])
    return dict(id=store.create(b.get("name"), b.get("unit"))["id"])


@app.get("/api/samples")
def sample_list():
    from . import samples
    return samples.listing()


@app.post("/api/projects/import")
async def import_(file: UploadFile = File(...)):
    return dict(id=store.import_zip(await file.read())["id"])


@app.get("/api/p/{pid}")
def get_project(pid: str):
    return store.view(store.load(pid))


@app.delete("/api/p/{pid}")
def del_project(pid: str):
    store.trash(pid)
    return dict(ok=True)


@app.post("/api/p/{pid}/duplicate")
def dup(pid: str):
    return dict(id=store.duplicate(pid)["id"])


@app.get("/api/p/{pid}/export")
def export_(pid: str):
    return bin_(store.export_zip(pid), "application/zip", store.load(pid)["name"] + ".crwb.zip")


@app.post("/api/p/{pid}/edit")
def edit(pid: str, b: dict = Body(...)):
    """設計の変更。b: values / unlock / lock / op / materials / reset、src, label"""
    src = b.get("src", "manual")
    if src not in SOURCES:
        raise ValueError("寸法の出所が不明です")
    lab = []

    def fn(p):
        for iid, d in (b.get("values") or {}).items():
            t, nm = store.part_type(p, iid)
            P = {q.key: q for q in REGISTRY[t].params}
            for k, x in d.items():
                if k not in P:
                    raise ValueError(f"{nm}: 不明な寸法です ({k})")
                try:
                    p["values"].setdefault(iid, {})[k] = P[k].coerce(x)
                except (TypeError, ValueError) as e:
                    raise ValueError(f"{nm} {e if str(e).startswith(P[k].label) else P[k].label + ': 数値を入力してください'}")
                p["meta"].setdefault(iid, {})[k] = dict(src=src, sigma=(b.get("sigma") or {}).get(k), detail=str(b.get("detail") or "")[:300])
                lab.append(f"{nm} {P[k].label}")
        for iid, ks in (b.get("unlock") or {}).items():
            V, _ = store.solve(p)
            u, fx = p["unlocked"].setdefault(iid, []), get_unit(p["unit"]).fixed
            for k in ks:
                if (iid, k) in fx:
                    raise ValueError(f"{store.part_type(p, iid)[1]}: {fx[(iid, k)]}")
                if k not in u:
                    u.append(k)
                    p["values"].setdefault(iid, {})[k] = V[iid][k]         # 解除した時点の値から編集を始める
                    p["meta"].setdefault(iid, {})[k] = dict(src="manual", sigma=None, detail="連動を解除")
                    lab.append("連動の解除")
        for iid, ks in (b.get("lock") or {}).items():
            p["unlocked"][iid] = [k for k in p["unlocked"].get(iid, []) if k not in ks]
            for k in ks:
                p["values"].get(iid, {}).pop(k, None)
                p["meta"].get(iid, {}).pop(k, None)
            lab.append("連動に戻す")
        for iid, ks in (b.get("reset") or {}).items():
            for k in ks:
                p["values"].get(iid, {}).pop(k, None)
                p["meta"].get(iid, {}).pop(k, None)
            lab.append("初期値に戻す")
        if b.get("op"):
            o = {**p["op"]}
            for k, x in b["op"].items():
                if k in ("gas",):
                    o[k] = str(x)
                elif k == "oil":
                    o[k] = bool(x)
                elif x is None or x == "":
                    o.pop(k, None)
                else:
                    try:
                        o[k] = float(x)
                    except (TypeError, ValueError):
                        raise ValueError("運転条件に数値でない値があります")
                    if not math.isfinite(o[k]):
                        raise ValueError("運転条件に数値でない値があります")
            system.validate(o)
            for k in ("cal_q", "cal_p"):
                if k in o and not .5 <= o[k] <= 1.5:
                    raise ValueError("補正係数は 0.5〜1.5 の範囲で入力してください")
            p["op"] = o
            lab.append("運転条件")
        for iid, m in (b.get("materials") or {}).items():
            store.part_type(p, iid)
            p["materials"][iid] = m
            lab.append("材質")
    p = store.mutate(pid, lambda: str(b.get("label") or "・".join(dict.fromkeys(lab)) or "変更")[:60], fn)
    return store.view(p)


@app.post("/api/p/{pid}/parts")
def edit_parts(pid: str, b: dict = Body(...)):
    """部品構成の変更。op: add / remove / restore / rename / place"""
    r = []

    def fn(p):
        r[:] = store.edit_parts(p, b)
    p = store.mutate(pid, lambda: r[0][:60], fn)
    return store.view(p) | dict(iid=r[1])


@app.post("/api/p/{pid}/{d}do")
def undo(pid: str, d: str):
    p, lb = store.step(pid, -1 if d == "un" else 1)
    return store.view(p) | dict(message=("元に戻しました: " if d == "un" else "やり直しました: ") + lb)


@app.post("/api/p/{pid}/info")
def info(pid: str, b: dict = Body(...)):
    def fn(p):
        if "name" in b:
            if not str(b["name"]).strip():
                raise ValueError("プロジェクト名を入力してください")
            p["name"] = str(b["name"]).strip()[:80]
        p["info"].update({k: str(v)[:60] for k, v in (b.get("info") or {}).items() if k in ("no", "customer", "drawn", "checked", "approved")})
    return store.view(store.update(pid, fn))


@app.post("/api/p/{pid}/rev")
def rev(pid: str, b: dict = Body(...)):
    return store.view(store.make_rev(pid, b.get("note"), b.get("by") or ""))


@app.get("/api/p/{pid}/diff")
def diff(pid: str, a: str, b: str = ""):
    return store.rev_diff(pid, a, b or None)


@app.post("/api/p/{pid}/restore")
def restore(pid: str, b: dict = Body(...)):
    d = store.rev_design(pid, b.get("rev"))
    return store.view(store.mutate(pid, f"版 {b['rev']} を復元", lambda p: p.update(d)))


# ---------------- 形状 ----------------
@app.post("/api/mesh")
async def mesh(b: dict = Body(...)):
    if b.get("type") not in REGISTRY:
        raise ValueError("部品の種類が不明です")
    return bin_(await in_geo(tasks.mesh_bin, b["type"], REGISTRY[b["type"]].clean(b.get("values") or {})))


@app.get("/api/p/{pid}/mass")
async def masses(pid: str):
    p = store.load(pid)
    V = V_of(p)
    U = store.unit_of(p)
    r = await asyncio.gather(*(in_geo(tasks.mass, t, V[i], store.material(p, i)) for i, t, *_ in U.parts))
    return {i: m for (i, *_), m in zip(U.parts, r)}


@app.get("/api/p/{pid}/cad/{iid}.{fmt}")
async def cad(pid: str, iid: str, fmt: str):
    p = store.load(pid)
    t, nm = store.part_type(p, iid)
    if fmt not in ("step", "stl"):
        raise ValueError("対応していない形式です")
    return bin_(await in_geo(tasks.step, t, V_of(p)[iid], fmt), name=f"{nm}_{iid}.{fmt}")


# ---------------- 図面 ----------------
def sheet_info(p, iid, nm, k):
    i = p["info"]
    no = i.get("no") or ""
    return dict(name=nm, no=f"{no}-{k:02d}" if no else f"{k:02d}", project=p["name"], rev=p["rev"], material=None if iid == "unit" else store.material(p, iid), drawn=i.get("drawn", ""), checked=i.get("checked", ""), approved=i.get("approved", ""), status="" if i.get("approved") else "参考図", date=store.now()[:10])


def sheet_args(p, iid, paper=None, scale=None, marks=True, three=True):
    V, linked = store.solve(p)
    U = store.unit_of(p)
    if iid in ("unit", "piping"):
        i = sheet_info(p, "unit", U.name if iid == "unit" else U.name + " 配管計装図", 0)
        if iid == "piping":
            i["no"] += "P"
        return iid, dict(unit=store.uref(p), V=V, info=i, paper=paper, scale=scale, materials={i: store.material(p, i) for i, t, *_ in U.parts})
    t, nm = store.part_type(p, iid)
    k = [q[0] for q in U.parts].index(iid) + 1
    return "part", dict(iid=iid, type=t, values=V[iid], meta=meta_full(p, V, linked, iid), info=sheet_info(p, iid, nm, k), paper=paper, scale=scale, marks=marks, three=three)


def meta_full(p, V, linked, iid):
    t, _ = store.part_type(p, iid)
    m = p["meta"].get(iid, {})
    return {q.key: dict(src="linked") if q.key in linked.get(iid, []) else (m.get(q.key) or dict(src="assumed")) for q in REGISTRY[t].params}


@app.get("/api/p/{pid}/sheet/{iid}.{fmt}")
async def sheet(pid: str, iid: str, fmt: str, paper: str = "", scale: str = "", marks: int = 1, three: int = 1, dl: int = 0):
    if fmt not in ("svg", "pdf", "dxf"):
        raise ValueError("対応していない形式です")
    if paper and paper not in PAPER:
        raise ValueError("用紙が不明です")
    if scale and not re.fullmatch(r"\d+(\.\d+)?:\d+(\.\d+)?", scale):
        raise ValueError("尺度は 1:5 のように入力してください")
    p = store.load(pid)
    kind, a = sheet_args(p, iid, paper, scale, bool(marks), bool(three))
    if scale and min(map(float, scale.split(":"))) <= 0:
        raise ValueError("尺度は 1:5 のように入力してください")
    d, x = await in_geo(tasks.sheet, kind, fmt, a)
    r = bin_(d, dict(svg="image/svg+xml", pdf="application/pdf", dxf="application/dxf")[fmt], f"{a['info']['no']}_{a['info']['name']}.{fmt}" if dl or fmt == "dxf" else None)
    if x:
        r.headers["X-Scale"], r.headers["X-Fit"] = x["scale"], str(int(x["fit"]))
    return r


# ---------------- 計算 ----------------
def put_result(pid, key, r, p0):
    def fn(p):
        p["results"][key] = dict(r, digest=store.result_digest(p0, V_of(p0), key), at=store.now())
    store.update(pid, fn)
    return r


@app.post("/api/p/{pid}/perf")
def perf(pid: str):
    p = store.load(pid)
    V = V_of(p)
    k = UNITS[p["unit"]].spec["kind"]
    try:
        r = system.run(k, V, p["op"])
    except (ZeroDivisionError, FloatingPointError, OverflowError):
        raise ValueError("この条件では計算が成立しません。圧力・回転数を見直してください")
    put_result(pid, "perf", r, p)
    return r


@app.get("/api/p/{pid}/hx")
def added_coolers(pid: str):
    """追加した熱交換器の能力"""
    from .layout import addhx
    p = store.load(pid)
    return dict(items=addhx.coolers(store.uref(p), V_of(p), p["op"]))


@app.post("/api/p/{pid}/sweep")
def sweep(pid: str):
    p = store.load(pid)
    return system.sweep(UNITS[p["unit"]].spec["kind"], V_of(p), p["op"])


def op_for(p, V, iid):
    k = UNITS[p["unit"]].spec["kind"]
    return system.loads_for(k, system.run(k, V, p["op"]), p["op"], iid)


@app.get("/api/p/{pid}/cases/{iid}")
def cases(pid: str, iid: str):
    from .fem import formula, run
    p = store.load(pid)
    V = V_of(p)
    t, _ = store.part_type(p, iid)
    op = op_for(p, V, iid)
    try:
        f = formula.check(t, V[iid], op, store.material(p, iid)) or []
    except Exception:
        f = []
    return system.clean(dict(cases=run.cases(t, V[iid], op), formula=f, op=op))


@app.post("/api/p/{pid}/fem/{iid}")
def fem(pid: str, iid: str, b: dict = Body(...)):
    p = store.load(pid)
    V = V_of(p)
    t, nm = store.part_type(p, iid)
    q = b.get("quality", "normal")
    if q not in ("coarse", "normal", "fine"):
        raise ValueError("メッシュの細かさが不明です")
    modal = int(b.get("modal") or 0)
    case = int(b.get("case") or 0)
    cu = b.get("custom")
    if cu:
        its = cu.get("items") or []
        if not modal and not any(i.get("kind") == "fix" for i in its):
            raise ValueError("固定する面を 1 つ以上指定してください")
        for i in its:
            if i.get("kind") not in ("fix", "pressure", "force") or not i.get("faces"):
                raise ValueError("条件に面が選ばれていません")
            i["faces"] = [int(f) for f in i["faces"]]
            i["value"] = [float(x) for x in i["value"]] if i["kind"] == "force" else (float(i["value"]) if i["kind"] == "pressure" else "xyz")
    key = f"{'modal' if modal else 'fem'}:{iid}:{'c' if cu else case}"
    name = re.sub(r"\W", "_", key) + ".bin"
    return mgr.submit("fem", f"{nm} の{'固有値' if modal else '応力'}解析", pid, lambda r: put_result(pid, key, r, p), out=str(fpath(pid, name)), type_=t, values=V[iid], op=op_for(p, V, iid), material=store.material(p, iid), case=case, quality=q, custom=cu, modal=min(modal, 12))


@app.post("/api/p/{pid}/rotor")
def rotor(pid: str, b: dict = Body({})):
    p = store.load(pid)
    k = UNITS[p["unit"]].spec["kind"]
    kb = b.get("k_brg")
    if kb is not None and not 1e6 <= float(kb) <= 1e11:
        raise ValueError("軸受剛性は 1e6〜1e11 N/m で入力してください")
    if UNITS[p["unit"]].rotor_na:
        raise ValueError("危険速度は判定できません。" + UNITS[p["unit"]].rotor_na)
    return mgr.submit("rotor", "危険速度", pid, lambda r: put_result(pid, "rotor", r, p), kind=k, V=V_of(p), op=p["op"], k_brg=float(kb) if kb else None)


@app.post("/api/p/{pid}/opt/perf")
def opt_perf(pid: str, b: dict = Body(...)):
    p = store.load(pid)
    return mgr.submit("opt_perf", "性能の最適化", pid, lambda r: put_result(pid, "opt", r, p), unit=p["unit"], vals=p["values"], op=p["op"], unlocked=p["unlocked"], keys=b.get("keys"), objective=b.get("objective", "sp"))


@app.post("/api/p/{pid}/opt/strength/{iid}")
def opt_strength(pid: str, iid: str, b: dict = Body(...)):
    p = store.load(pid)
    V, linked = store.solve(p)
    t, nm = store.part_type(p, iid)
    L = [k for k in b.get("keys") or [] if k in linked.get(iid, [])]
    if L:
        lb = {q.key: q.label for q in REGISTRY[t].params}
        raise ValueError("他部品と連動している寸法は選べません: " + "、".join(lb[k] for k in L))
    return mgr.submit("opt_strength", f"{nm} の軽量化", pid, lambda r: put_result(pid, "optf:" + iid, r, p), type_=t, values=V[iid], op=op_for(p, V, iid), material=store.material(p, iid), keys=b.get("keys") or [], ranges={k: [float(a) for a in v] for k, v in (b.get("ranges") or {}).items()}, case=int(b.get("case") or 0), sf=float(b.get("sf") or 1), umax=float(b["umax"]) if b.get("umax") else None)


@app.post("/api/p/{pid}/interference")
def interference(pid: str):
    p = store.load(pid)
    return mgr.submit("interference", "干渉の確認", pid, lambda r: put_result(pid, "itf", r, p), unit=store.uref(p), V=V_of(p))


# ---------------- 配置検討 ----------------
def _draft(p):
    """検討中の案。無ければ採用済みの配置から始める"""
    from .layout import added
    d = p.get("draft") or dict(lay=dict(p["layout"]), log=[])
    lay, cut = added.valid(p, d["lay"])
    return dict(d, lay=lay, log=d.get("log", []) + [dict(iid=None, name="追加した部品", why="案を作った後で「モデル」の画面で変わったため、この案での移動を取り消しました", gap=None, ok=False)]) if cut else d


def _lay_file(pid, k):
    f = fpath(pid, f"layout_{k}.json")
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _with(p, lay, i):
    """機器と一緒に動く付属品（動かしている間の表示用）。機器を少しずらして、同じだけ動いた部品を選ぶ"""
    from .parts.unit import _solve
    def pl(L):
        U = store.unit_of(store.with_layout(p, L))
        return U.place(_solve(U, p["values"], p["unlocked"])[0])
    m = list((lay.get("mv") or {}).get(i, (0, 0, 0, 0)))
    try:
        a, b = (pl(dict(lay, mv=dict(lay.get("mv") or {}) | {i: [m[0] + d, m[1] + d, *m[2:]]})) for d in (5, 15))
    except (ValueError, KeyError, IndexError):
        return []
    return [k for k in a if k != i and k in b and abs(b[k][0][0] - a[k][0][0] - 10) < .01 and abs(b[k][0][1] - a[k][0][1] - 10) < .01]


def _lay_state(pid, p, heavy=True):
    """画面へ渡す配置検討の状態: 検討中の案を適用した部品一覧と、保存済みの結果"""
    d = _draft(p)
    q = store.with_layout(p, d["lay"])
    v = store.view(q)
    from .layout import added
    mx, lk = added.movable(p["extra"]), None
    if mx:
        lk = added.Links(p)
    U = get_unit(p["unit"])
    dg = store.lay_digest(p, d["lay"])
    out = dict(lay=dict(mv={}, rt={}, sp=[], fx={}) | d["lay"], log=d.get("log", []), adopted=p["layout"], same=store.lay_digest(p, p["layout"]) == dg, view={k: v[k] for k in ("parts", "V", "ref", "kind", "flow", "id")},
               movable=[dict(iid=i, name=nm, turn=t != "bottle", **{"with": _with(p, d["lay"], i)}) for i, t, nm, _ in U.parts if i in U.base.movable]
               + [dict(iid=i, name=nm, turn=True, extra=True, main=m, on=next(e["place"].get("on") for e in p["extra"] if e["iid"] == i) or "", **{"with": lk.group(i)}) for i, t, nm, m in mx], saved=[{k: x for k, x in s.items() if k != "lay"} for s in p.get("layouts", [])], lines=[i for i, t, *_ in store.unit_of(q).parts if t == "line" or i in sum(U.base.swap.values(), ())])
    if heavy:
        for k in ("check", "test", "search"):
            r = _lay_file(pid, k)
            out[k] = r and dict(r, stale=r["digest"] != (dg if k != "search" else store.lay_digest(p, {})))
    from .layout import optest
    out["assume"] = [dict(key=k, name=optest.TEXT[k][0], unit=optest.TEXT[k][1], val=v) for k, v in optest.ASSUME.items() if k in optest.TEXT]
    out["tests"] = optest.TESTS
    from .layout import weight
    out["cond"] = [dict(key=k, name=q[0], unit=q[1], val=q[2]) for k, q in weight.COND.items()]
    return out


def _lay_report(pid):
    """報告書に載せる検証と模擬運転の結果。どの配置に対する結果かの印（of）を付ける"""
    p = store.load(pid)
    now, dr = store.lay_digest(p, p["layout"]), store.lay_digest(p, _draft(p)["lay"])
    out = {}
    for k in ("check", "test"):
        r = _lay_file(pid, k)
        out[k] = r and dict(r, of="now" if r["digest"] == now else "draft" if r["digest"] == dr else "old")
    return out


@app.get("/api/p/{pid}/layout")
def layout_get(pid: str):
    return _lay_state(pid, store.load(pid))


@app.post("/api/p/{pid}/layout/plan")
async def layout_plan(pid: str, b: dict = Body(...)):
    """案を変える。機器の移動 mv・支持 sp・決めた経路 fx を受け取り、配管を引き直す"""
    p = store.load(pid)
    lay = store.layout_of(p, b)
    lay, log = await in_geo(tasks.layout_plan, tasks.slim(p), lay)
    store.solve(store.with_layout(p, lay))
    store.update(pid, lambda q: q.update(draft=dict(lay=lay, log=log)))
    return _lay_state(pid, store.load(pid), False)


@app.get("/api/p/{pid}/layout/options/{iid}")
async def layout_options(pid: str, iid: str):
    p = store.load(pid)
    return await in_geo(tasks.layout_options, tasks.slim(p), _draft(p)["lay"], iid)


def _lay_job(pid, k, fn, label, **kw):
    p = store.load(pid)
    lay = _draft(p)["lay"]
    dg = store.lay_digest(p, lay if k != "search" else {})

    def done(r):
        store._write(fpath(pid, f"layout_{k}.json"), dict(r, digest=dg, at=store.now()))
        if k == "check":
            store.update(pid, lambda q: q["results"].update({"layout": dict(count=r["count"], at=store.now(), ldigest=dg)}))
        return dict(ok=True)
    return mgr.submit(fn, label, pid, done, p=tasks.slim(p), lay=lay, **kw)


@app.post("/api/p/{pid}/layout/check")
def layout_check(pid: str):
    return _lay_job(pid, "check", "layout_check", "配置の検証")


@app.post("/api/p/{pid}/layout/test")
def layout_test(pid: str, b: dict = Body(...)):
    from .layout import optest
    n = [k for k in b.get("tests") or optest.TESTS if k in optest.TESTS]
    a = {}
    for k, x in (b.get("assume") or {}).items():
        if k not in optest.TEXT:
            raise ValueError("条件が不明です")
        try:
            a[k] = float(x)
        except (TypeError, ValueError):
            raise ValueError(f"{optest.TEXT[k][0]}: 数値を入力してください")
        lo, hi = optest.RANGE[k]
        if not lo <= a[k] <= hi:
            raise ValueError(f"{optest.TEXT[k][0]}は {lo:g}〜{hi:g} の範囲で入力してください")
    if not n:
        raise ValueError("試験を 1 つ以上選んでください")
    return _lay_job(pid, "test", "layout_test", "模擬運転", names=n, assume=a)


@app.post("/api/p/{pid}/layout/search")
def layout_search(pid: str, b: dict = Body(...)):
    from .layout import added
    p = store.load(pid)
    ok = {*get_unit(p["unit"]).base.movable, *(q[0] for q in added.movable(p["extra"]) if q[3])}
    mv = [i for i in b.get("move") or [] if i in ok]
    if not mv:
        raise ValueError("動かしてよい機器を 1 つ以上選んでください")
    reach = float(b.get("reach") or 300)
    if not 50 <= reach <= 1500:
        raise ValueError("動かす範囲は 50〜1500 mm で指定してください")
    return _lay_job(pid, "search", "layout_search", "配置案の探索", move=mv, reach=reach, turn=bool(b.get("turn", True)))


@app.post("/api/p/{pid}/layout/save")
def layout_save(pid: str, b: dict = Body(...)):
    nm = str(b.get("name") or "").strip()[:60]
    if not nm:
        raise ValueError("案の名前を入力してください")

    def fn(p):
        L = p.setdefault("layouts", [])
        if len(L) >= 40:
            raise ValueError("保存できる案は 40 個までです。要らない案を消してください")
        lay = _draft(p)["lay"]
        dg = store.lay_digest(p, lay)
        c, t = _lay_file(pid, "check"), _lay_file(pid, "test")
        from .layout.search import brief
        L.append(dict(id=uuid.uuid4().hex[:8], name=nm, at=store.now(), lay=lay, digest=dg, brief=brief(c) if c and c["digest"] == dg else None, tests=[dict(key=q["key"], name=q["name"], state=q["state"]) for q in t["tests"]] if t and t["digest"] == dg else []))
    store.update(pid, fn)
    return _lay_state(pid, store.load(pid))


def _saved(p, i):
    s = next((x for x in p.get("layouts", []) if x["id"] == i), None)
    if not s:
        raise KeyError("保存した案がありません")
    return s


@app.get("/api/p/{pid}/layout/save/{i}")
def layout_open(pid: str, i: str):
    from .layout import added
    p = store.load(pid)
    s = _saved(p, i)
    return dict(s, lay=added.rebase(p, s["lay"]))


@app.delete("/api/p/{pid}/layout/save/{i}")
def layout_del(pid: str, i: str):
    store.update(pid, lambda p: p["layouts"].remove(_saved(p, i)))
    return _lay_state(pid, store.load(pid))


@app.post("/api/p/{pid}/layout/adopt")
async def layout_adopt(pid: str):
    """検討中の案を設計に採用する（図面・全体図・計装図に反映される。元に戻せる）"""
    p = store.load(pid)
    from .layout import added
    lay = _draft(p)["lay"]
    d0 = store.lay_digest(p, lay)

    def put(x):
        x.update(layout=lay)
        added.bake(x)                                                    # 追加した部品の分は、部品の位置と経路に書き込む
    q = store.mutate(pid, "配置案を採用" if lay.get("mv") or lay.get("sp") or lay.get("fx") or lay.get("cond") else "標準の配置に戻す", put)
    store.update(pid, lambda x: x.update(draft=None))
    d1 = store.lay_digest(q, q["layout"])
    if d1 != d0:                                                         # 形は同じで持ち方だけが変わったので、検証と模擬運転の結果は有効のまま
        for k in ("check", "test"):
            r = _lay_file(pid, k)
            if r and r["digest"] == d0:
                store._write(fpath(pid, f"layout_{k}.json"), dict(r, digest=d1))
        store.update(pid, lambda x: x["results"].get("layout", {}).get("ldigest") == d0 and x["results"]["layout"].update(ldigest=d1) or None)
        q = store.load(pid)
    return store.view(q)


@app.post("/api/p/{pid}/pack")
def pack(pid: str, b: dict = Body(...)):
    p = store.load(pid)
    U = store.unit_of(p)
    if b.get("kind") == "step":
        return mgr.submit("step_unit", "全体 STEP", pid, unit=store.uref(p), V=V_of(p), out=str(fpath(pid, "unit.step.bin")))
    fm = [f for f in b.get("fmts") or ["pdf", "dxf"] if f in ("pdf", "dxf")]
    ids = [i for i, *_ in U.parts]
    if b.get("scope") == "main":                                         # 主要機器だけ（付属品の部品図を省く）
        ids = [i for i, t, *_ in U.parts if not REGISTRY[t].acc]
    items = [sheet_args(p, i, None, None, bool(b.get("marks", True)), bool(b.get("three", True)))[1] for i in ids]
    return mgr.submit("drawings", "図面一式", pid, unit=p["unit"], items=items, unit_args=sheet_args(p, "unit")[1], piping_args=sheet_args(p, "piping")[1], fmts=fm, out=str(fpath(pid, "drawings.bin")))


@app.post("/api/p/{pid}/report")
def report(pid: str, b: dict = Body(...)):
    from . import report as R
    f = b.get("fmt")
    if f not in ("xlsx", "docx", "pdf"):
        raise ValueError("対応していない形式です")
    return mgr.submit("report", "報告書", pid, fmt=f, data=R.collect(store.view(store.load(pid)), compare_rows, _lay_report(pid)), out=str(fpath(pid, f"report.{f}.bin")))


@app.get("/api/p/{pid}/file/{name}")
def file_(pid: str, name: str, dl: str = ""):
    f = fpath(pid, name)
    if not f.exists():
        raise KeyError("ファイルがありません")
    if dl:
        return FileResponse(f, filename=dl, media_type="application/octet-stream")
    return FileResponse(f, media_type={".jpg": "image/jpeg", ".png": "image/png"}.get(f.suffix, "application/octet-stream"))


@app.get("/api/jobs")
def job_list(pid: str = ""):
    return [{k: v for k, v in mgr.view(j).items() if k != "result"} for j in mgr.jobs.values() if not pid or j["pid"] == pid]


@app.get("/api/jobs/{jid}")
def job(jid: str):
    if jid not in mgr.jobs:
        raise KeyError("計算が見つかりません")
    return mgr.view(mgr.jobs[jid])


@app.delete("/api/jobs/{jid}")
def job_cancel(jid: str):
    mgr.cancel(jid)
    return dict(ok=True)


# ---------------- 根拠と推論 ----------------
def put_ev(p, iid, key, src, value, sigma, note, ref=""):
    L = p["evidence"].setdefault(iid, {}).setdefault(key, [])
    L[:] = [e for e in L if not (e["src"] == src and e.get("ref", "") == ref)]
    if value is not None:
        L.append(dict(src=src, value=value, sigma=sigma, note=str(note)[:200], ref=ref))


@app.post("/api/p/{pid}/evidence/{iid}")
def evidence(pid: str, iid: str, b: dict = Body(...)):
    """根拠の追加・削除。value=null で削除"""
    def fn(p):
        t, _ = store.part_type(p, iid)
        q = next((x for x in REGISTRY[t].params if x.key == b.get("key")), None)
        if not q or b.get("src") not in SOURCES:
            raise ValueError("寸法項目を選んでください")
        v = b.get("value")
        put_ev(p, iid, q.key, b["src"], None if v is None else q.coerce(v), b.get("sigma"), b.get("note", ""), b.get("ref", ""))
    return store.view(store.update(pid, fn))


def fuse_all(p, iid, use_snap=True, prefer="real"):
    from .rev import infer
    V, linked = store.solve(p)
    t, _ = store.part_type(p, iid)
    out = []
    for q in REGISTRY[t].params:
        r = infer.fuse(t, q.key, p["evidence"].get(iid, {}).get(q.key, []), use_snap, prefer)
        if r:
            out.append(r | dict(key=q.key, label=q.label, unit=q.unit, now=V[iid][q.key], linked=q.key in linked.get(iid, [])))
    return out


@app.get("/api/p/{pid}/infer/{iid}")
def infer_(pid: str, iid: str, snap: int = 1, prefer: str = "real"):
    return system.clean(fuse_all(store.load(pid), iid, bool(snap), prefer))


@app.post("/api/p/{pid}/infer/{iid}")
def infer_apply(pid: str, iid: str, b: dict = Body(...)):
    ks = b.get("keys")

    def fn(p):
        n = 0
        for r in fuse_all(p, iid, b.get("snap", True), b.get("prefer", "real")):
            if (ks is not None and r["key"] not in ks) or r["linked"]:
                continue
            p["values"].setdefault(iid, {})[r["key"]] = r["value"] if not isinstance(r["value"], float) else round(r["value"], 2)
            p["meta"].setdefault(iid, {})[r["key"]] = dict(src=r["src"], sigma=r["sigma"], detail=r["detail"][:300], status=r["status"])
            n += 1
        if not n:
            raise ValueError("反映できる寸法がありません")
    return store.view(store.mutate(pid, f"推論結果を反映（{store.part_type(store.load(pid), iid)[1]}）", fn))


def compare_rows(p, iid):
    from .rev import infer
    V, _ = store.solve(p)
    t, _ = store.part_type(p, iid)
    ev = p["evidence"].get(iid, {})
    pick = lambda k, ss: next((e for s in ss for e in ev.get(k, []) if e["src"] == s), None)
    D = {k: e for k in ev if (e := pick(k, ["drawing"]))}
    Q = {k: e for k in ev if (e := pick(k, ["scan", "manual", "photo"]))}
    rows = infer.compare(t, V[iid], D, Q)
    for r in rows:
        r["by"] = SOURCES[Q[r["key"]]["src"]][0] if r["key"] in Q else None
    return system.clean(rows)


@app.get("/api/p/{pid}/compare/{iid}")
def compare(pid: str, iid: str):
    return compare_rows(store.load(pid), iid)


@app.post("/api/flange")
def flange(b: dict = Body(...)):
    from .rev import infer
    f = lambda k: float(b[k]) if b.get(k) not in (None, "") else None
    r = infer.flange_from(f("od"), f("pcd"), f("n"), f("dh"), f("t"))
    if not r:
        raise ValueError("外径・中心円径などを 1 つ以上入力してください")
    return r


# ---------------- 写真 ----------------
def ph_of(p, fid):
    for q in p["photos"]:
        if q["id"] == fid:
            return q
    raise KeyError("写真がありません")


def ph_img(pid, q):
    return cv2.imdecode(np.fromfile(fpath(pid, q["file"]), "u1"), 1)


@app.post("/api/p/{pid}/photos")
async def add_photo(pid: str, iid: str = Form(...), files: list[UploadFile] = File(...)):
    from .rev import photo as F
    p = store.load(pid)
    if iid != UNIT:                                                      # UNIT はユニット全体の写真（配管の経路の復元に使う）
        store.part_type(p, iid)
    new = []
    for u in files[:40]:
        d = await u.read()
        if len(d) > 80e6:
            raise ValueError("写真 1 枚は 80 MB までです")
        img, f, inf = await asyncio.to_thread(F.load, d)
        fid = uuid.uuid4().hex[:8]
        cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tofile(str(fpath(pid, fid + ".jpg")))
        ff, fs = F.focal(f, inf["w"], inf["h"])
        ms = await asyncio.to_thread(F.markers, img)
        q = dict(id=fid, iid=iid, name=(u.filename or "写真")[:80], file=fid + ".jpg", f=ff, fs=fs, f_known=bool(f), points=[], pose=None, plane=None, measures=[], markers=ms, mask=False, box=None, **inf)
        if ms:
            try:
                q["plane"] = F.plane_from_markers(ms) | dict(how=f"マーカー {len(ms)} 個")
            except ValueError:
                pass
        new.append(q)
    p = store.update(pid, lambda p: p["photos"].extend(new))
    return store.view(p)


@app.delete("/api/p/{pid}/photo/{fid}")
def del_photo(pid: str, fid: str):
    def fn(p):
        ph_of(p, fid)
        p["photos"] = [q for q in p["photos"] if q["id"] != fid]
        unitphoto.drop_photo(p, fid)
        for r in p["routes"] + p["mounts"]:
            r["pts"].pop(fid, None)
    p = store.update(pid, fn)
    for s in (".jpg", "_m.png"):
        fpath(pid, fid + s).unlink(missing_ok=True)
    return store.view(p)


@app.post("/api/p/{pid}/photo/{fid}")
def set_photo(pid: str, fid: str, b: dict = Body(...)):
    """部品の割当て、焦点距離、対応点、基準平面、計測"""
    from .rev import fit, lens, photo as F

    def fn(p):
        q = ph_of(p, fid)
        if "iid" in b:
            if (b["iid"] == UNIT) != (q["iid"] == UNIT):
                raise ValueError("部品の写真とユニット全体の写真は入れ替えられません。写真を追加し直してください")
            if b["iid"] != UNIT:
                store.part_type(p, b["iid"])
            q["iid"] = b["iid"]
        if "f35" in b:
            x = float(b["f35"])
            if not 8 <= x <= 800:
                raise ValueError("35mm 換算の焦点距離は 8〜800 mm で入力してください")
            q.update(f=x / 43.2666 * math.hypot(q["w"], q["h"]), fs=.02, f35=x, f_known=True)
        if "points" in b:
            q["points"] = [dict(p3=[float(a) for a in c["p3"]], p2=[float(a) for a in c["p2"]]) for c in b["points"]][:60]
        if "lines" in b:
            q["lines"] = [dict(k=int(c["k"]) % 3, a=unitphoto.nums(c["a"], 2, "縁の点"), b=unitphoto.nums(c["b"], 2, "縁の点")) for c in b["lines"]][:30]
        if "bows" in b:                                                  # まっすぐなはずの縁（レンズのゆがみの推定に使う）
            q["bows"] = [[unitphoto.nums(a, 2, "縁の点") for a in c][:20] for c in b["bows"] if len(c) > 2][:30]
        if "lens" in b:
            q["lens"] = "off" if b["lens"] == "off" else "auto"
        if q["iid"] == UNIT and set(b) & {"solve", "clear_pose"}:
            unitphoto.drop_photo(p, fid)
        if b.get("solve") and q["iid"] == UNIT:
            again[:] = unitphoto.solve_pose(p, q)
        elif b.get("solve"):
            k = unitphoto.known_lens(p, q)
            r = fit.pnp([c["p3"] for c in q["points"]], lens.undo([c["p2"] for c in q["points"]], k, q["w"], q["h"]), q["w"], q["h"], q["f"] if q["f_known"] else None)
            q["pose"] = dict(rvec=r["rvec"], tvec=r["tvec"], f=r["f"], rms=r["rms"], err=r["err"], how="対応点", k=k)
            q["fs"] = .02 if q["f_known"] else .08
        if b.get("clear_pose"):
            q["pose"] = None
        if "plane" in b:
            d = b["plane"]
            if d is None:
                q["plane"] = None
            elif d.get("kind") == "marker":
                q["plane"] = F.plane_from_markers(q["markers"], float(d["size"]) if d.get("size") else None) | dict(how=f"マーカー {len(q['markers'])} 個")
            elif d.get("kind") == "rect":
                w, h = float(d["w"]), float(d["h"])
                if min(w, h) <= 0:
                    raise ValueError("基準の長さを入力してください")
                q["plane"] = F.plane(d["pts"], [(0, 0), (w, 0), (w, h), (0, h)]) | dict(how=f"4 点 {w:g}×{h:g} mm")
            else:
                a, c = np.array(d["pts"], float)
                L = float(d["len"])
                if L <= 0 or np.linalg.norm(c - a) < 5:
                    raise ValueError("基準の 2 点と長さを入力してください")
                k = np.linalg.norm(c - a) / L                              # 正対した写真とみなす（傾きは補正できない）
                s = [(0, 0), (q["w"], 0), (q["w"], q["h"]), (0, q["h"])]
                q["plane"] = F.plane(s, [(x / k, y / k) for x, y in s]) | dict(how=f"2 点 {L:g} mm（正対とみなす）", weak=True)
        if "measure" in b:
            if not q["plane"]:
                raise ValueError("先に基準（マーカー・4 点・2 点）を設定してください")
            m = b["measure"]
            r = F.distance(q["plane"], *m["pts"][:2]) if m["kind"] == "len" else F.circle(q["plane"], m["pts"])
            if q["plane"].get("weak"):
                r["sigma"] = math.hypot(r["sigma"], .02 * r["value"])
            q["measures"].append(dict(id=uuid.uuid4().hex[:6], kind=m["kind"], pts=m["pts"], key=None, **r))
        if "count" in b:
            m = next(x for x in q["measures"] if x["id"] == b["count"])
            if m["kind"] != "dia":
                raise ValueError("円の計測を選んでください")
            m["count"] = F.count_periodic(ph_img(pid, q), q["plane"]["H"], m["center"], m["value"] / 2)
        if "assign" in b:
            m = next(x for x in q["measures"] if x["id"] == b["assign"]["id"])
            t, _ = store.part_type(p, q["iid"])
            if m.get("key"):
                put_ev(p, q["iid"], m["key"], "photo", None, None, "", f"{fid}:{m['id']}")
            m["key"] = b["assign"].get("key") or None
            if m["key"]:
                y = next(x for x in REGISTRY[t].params if x.key == m["key"])
                put_ev(p, q["iid"], m["key"], "photo", y.coerce(m["value"]), m["sigma"], f"{q['name']} 平面計測", f"{fid}:{m['id']}")
        if "del_measure" in b:
            m = next((x for x in q["measures"] if x["id"] == b["del_measure"]), None)
            if m and m.get("key"):
                put_ev(p, q["iid"], m["key"], "photo", None, None, "", f"{fid}:{m['id']}")
            q["measures"] = [x for x in q["measures"] if x is not m]
    again = []
    p = store.update(pid, fn)
    return store.view(p) | dict(reposed=again)


@app.post("/api/p/{pid}/photo/{fid}/snap")
def snap(pid: str, fid: str, b: dict = Body(...)):
    from .rev import photo as F
    q = ph_of(store.load(pid), fid)
    pt, ok = F.snap(ph_img(pid, q), b["pt"], int(min(max(b.get("r", 12), 4), 60)))
    return dict(pt=pt, ok=ok)


@app.post("/api/p/{pid}/photo/{fid}/identify")
def identify(pid: str, fid: str, b: dict = Body({})):
    p = store.load(pid)
    V = V_of(p)
    q = ph_of(p, fid)

    def done(r):
        def fn(p):
            x = ph_of(p, fid)
            x.update(mask=True, box=r["box"], types=r["types"])
        store.update(pid, fn)
        return r
    c = [(t, V[i], REGISTRY[t].name) for i, t, *_ in store.unit_of(p).parts if REGISTRY[t].fit and not REGISTRY[t].aux]
    return mgr.submit("identify", "部品の判定", pid, done, img=str(fpath(pid, q["file"])), rect=b.get("rect"), candidates=c, f=q["f"], mask_out=str(fpath(pid, fid + "_m.png")))


@app.post("/api/p/{pid}/photo/{fid}/autopose")
def autopose(pid: str, fid: str):
    p = store.load(pid)
    q = ph_of(p, fid)
    if not q["mask"]:
        raise ValueError("先に対象物を枠で囲んで「切り出し・判定」を行ってください")
    t, _ = store.part_type(p, q["iid"])
    k = unitphoto.known_lens(p, q)

    def done(r):
        def fn(p):
            ph_of(p, fid)["pose"] = dict(rvec=r["rvec"], tvec=r["tvec"], f=r["f"], rate=r["rate"], how="自動", k=k)
        store.update(pid, fn)
        return r
    return mgr.submit("autopose", "自動姿勢合わせ", pid, done, img=str(fpath(pid, q["file"])), mask=str(fpath(pid, fid + "_m.png")), f=q["f"], type=t, values=V_of(p)[q["iid"]], fs=.02 if q["f_known"] else .2, k=k)


@app.get("/api/p/{pid}/photo/{fid}/overlay")
def overlay(pid: str, fid: str):
    """現在のモデルを写真に重ねた輪郭と、写真の輪郭とのずれ"""
    from .geom import feature_edges, fine_mesh
    from .rev import fit, lens
    p = store.load(pid)
    q = ph_of(p, fid)
    if not q["pose"]:
        raise ValueError("まだ姿勢が合っていません")
    t, _ = store.part_type(p, q["iid"])
    v = V_of(p)[q["iid"]]
    h = fit.Photo(ph_img(pid, q), q["pose"]["f"], q["pose"]["rvec"], q["pose"]["tvec"], k=q["pose"].get("k"))
    s = fit.samples(h, fine_mesh(t, v), feature_edges(t, v), 2.0)
    if s is None:
        raise ValueError("モデルが写真の外にあります。姿勢合わせをやり直してください")
    e, st, ok = fit.search(h, s[1], s[2], 8)
    return bin_(tasks.pack(dict(p=np.nan_to_num(lens.redo(s[1] / h.k, q["pose"].get("k"), q["w"], q["h"]), nan=-1e6).astype("f4"), n=s[2].astype("f4"), e=np.where(ok, e / h.k, 1e9).astype("f4")), dict(rate=float((ok & (np.abs(e) < 2)).mean()))))


# ---------------- ユニット全体の写真からの経路の復元 ----------------
@app.get("/api/p/{pid}/photo/{fid}/scene")
async def photo_scene(pid: str, fid: str):
    """今の 3D を写真に重ねる線（見えている稜線）"""
    p = store.load(pid)
    q = ph_of(p, fid)
    if q["iid"] != UNIT or not q["pose"]:
        raise ValueError("まだ向きが合っていません")
    return bin_(await in_geo(tasks.photo_scene, unitphoto.scene(p), dict(pose=q["pose"], w=q["w"], h=q["h"])))


@app.post("/api/p/{pid}/anchor")
async def anchor(pid: str, b: dict = Body(...)):
    """3D でクリックした場所に近い、丸い端面（ノズル・フランジ・管の口）の中心"""
    t, v, M, nm = unitphoto.place(store.load(pid), b.get("iid"))
    r = await in_geo(tasks.anchor, t, v, M.tolist(), unitphoto.nums(b["p"], 3, "位置"))
    if v.get("dn") and v.get("cls"):                                     # ガスケット・弁など、部品自体が呼び径を持つ時はそれを使う
        r = [dict(q, dn=q["dn"] or v["dn"], cls=q["cls"] or v["cls"]) for q in r]
    return [dict(q, name=nm) for q in r]


@app.post("/api/p/{pid}/routes")
def edit_routes(pid: str, b: dict = Body(...)):
    """経路の登録・入力の変更・削除。op: add / set / del"""
    o = []

    def fn(p):
        o.append(unitphoto.edit(p, b))
    return store.view(store.update(pid, fn)) | dict(rid=o[0])


@app.post("/api/p/{pid}/routes/{rid}/solve")
async def solve_route(pid: str, rid: str):
    p = store.load(pid)
    r = unitphoto.find(p, rid)
    o = unitphoto.job(p, r)
    k = store.digest(r["pts"], r["start"], r["end"], r["axes"], r["vals"])
    x = await in_geo(unitphoto.solve, o)

    def fn(p):
        q = unitphoto.find(p, rid)
        if store.digest(q["pts"], q["start"], q["end"], q["axes"], q["vals"]) != k:
            raise ValueError("計算の途中で入力が変わりました。もう一度計算してください")
        q["res"] = dict(x, at=store.now())
    return store.view(store.update(pid, fn))


@app.post("/api/p/{pid}/routes/{rid}/od")
def route_od(pid: str, rid: str, b: dict = Body(...)):
    """写真で管の両縁の 2 点を指して、外径と呼び径の候補を求める"""
    p = store.load(pid)
    return unitphoto.measure(p, unitphoto.find(p, rid), ph_of(p, b.get("fid")), unitphoto.nums(b["a"], 2, "写真の点"), unitphoto.nums(b["b"], 2, "写真の点"))


@app.post("/api/p/{pid}/routes/{rid}/apply")
def apply_route(pid: str, rid: str):
    """復元した経路を部品として組立に反映する"""
    o = []

    def fn(p):
        o[:] = unitphoto.apply(p, unitphoto.find(p, rid))
    p = store.mutate(pid, lambda: o[0][:60], fn)
    return store.view(p) | dict(iid=o[1])


# ---------------- 写真からの弁・計器の取付位置 ----------------
@app.post("/api/p/{pid}/mounts")
def edit_mounts(pid: str, b: dict = Body(...)):
    """取付位置の登録・入力の変更・削除。op: add / set / del"""
    o = []
    p = store.update(pid, lambda p: o.append(mount.edit(p, b)))
    return store.view(p) | dict(mid=o[0])


@app.post("/api/p/{pid}/mounts/{mid}/solve")
async def solve_mount(pid: str, mid: str):
    p = store.load(pid)
    m = mount.find(p, mid)
    k = store.digest(m["pts"], m["mode"], m["dir"], m["vals"])
    x = await in_geo(mount.solve, mount.job(p, m))

    def fn(p):
        q = mount.find(p, mid)
        if store.digest(q["pts"], q["mode"], q["dir"], q["vals"]) != k:
            raise ValueError("計算の途中で入力が変わりました。もう一度計算してください")
        q["res"] = dict(x, at=store.now())
    return store.view(store.update(pid, fn))


@app.post("/api/p/{pid}/mounts/{mid}/apply")
def apply_mount(pid: str, mid: str):
    """求めた取付位置に部品を置く"""
    o = []
    p = store.mutate(pid, lambda: o[0][:60], lambda p: o.__setitem__(slice(None), mount.apply(p, mount.find(p, mid))))
    return store.view(p) | dict(iid=o[1])


@app.post("/api/p/{pid}/fit/{iid}")
def photo_fit(pid: str, iid: str, b: dict = Body(...)):
    p = store.load(pid)
    V = V_of(p)
    t, nm = store.part_type(p, iid)
    qs = [q for q in p["photos"] if q["iid"] == iid and q["pose"] and (not b.get("photos") or q["id"] in b["photos"])]
    if not qs:
        raise ValueError("姿勢合わせが済んだ写真がありません")
    ref = b.get("ref")
    P = {q.key: q for q in REGISTRY[t].params}
    if ref not in P or P[ref].kind != "float":
        raise ValueError("基準寸法（実測などで値が分かっている寸法）を 1 つ選んでください。写真だけでは大きさが決まりません")
    v = dict(V[iid])
    if b.get("ref_value") not in (None, ""):
        v[ref] = P[ref].coerce(b["ref_value"])
    keys = [k for k in b.get("keys") or [] if k != ref and k in P]
    ints = [k for k in keys if P[k].kind not in ("float", "path")]
    keys = [k for k in keys if P[k].kind == "float"]
    if not keys and not ints:
        raise ValueError("逆算する寸法を選んでください")
    if len(keys) > 10:
        raise ValueError("一度に逆算できる寸法は 10 個までです。効きの大きい寸法から選んでください")
    rs = float(b.get("ref_sigma") or 0) / v[ref] if b.get("ref_sigma") else .001

    def done(r):
        def fn(p):
            for q, z in zip(qs, r["photos"]):
                x = ph_of(p, q["id"])
                x["pose"] = dict(rvec=z["rvec"], tvec=z["tvec"], f=z["f"], how="輪郭照合", rate=r["rate"]["after"][qs.index(q)], k=z["k"], lens=z["lens"])
            put_ev(p, iid, ref, "manual", v[ref], rs * v[ref], "写真照合の基準寸法", "ref")
            for k in keys + ints:
                put_ev(p, iid, k, "photo", None, None, "", "fit")
            for k, d in r["dims"].items():
                if d["info"] > .5:
                    put_ev(p, iid, k, "photo", d["value"], math.hypot(d["sigma"], rs * d["value"]), f"輪郭照合（写真 {len(qs)} 枚）", "fit")
            for k, d in r["ints"].items():
                if d["sure"]:
                    put_ev(p, iid, k, "photo", d["value"], 0, f"候補比較 一致率差 {d['gap'] * 100:.0f} ポイント", "fit")
            p["results"]["fit:" + iid] = dict(r, at=store.now(), ref=ref, n=len(qs))
        store.update(pid, fn)
        return r
    return mgr.submit("photo_fit", f"{nm} の寸法を写真から逆算", pid, done, lens=b.get("lens", True) is not False, type=t, values=v, photos=[dict(img=str(fpath(pid, q["file"])), pose=q["pose"], fs=q["fs"]) for q in qs], keys=keys, ints=ints, prior={k: (V[iid][k], abs(V[iid][k]) * .12 + .5) for k in keys})


@app.get("/api/marker.pdf")
def marker():
    from .rev import photo as F
    f = store.ROOT / "marker.pdf"
    F.marker_sheet(f)
    return bin_(f.read_bytes(), "application/pdf", "撮影用スケール台紙.pdf")


# ---------------- 図面の読取り ----------------
@app.post("/api/p/{pid}/drawing/{iid}")
async def up_drawing(pid: str, iid: str, file: UploadFile = File(...)):
    from .rev import drawing as D
    p = store.load(pid)
    t, _ = store.part_type(p, iid)
    d = await file.read()
    n = (file.filename or "").lower()
    if n.endswith(".dxf"):
        r = await asyncio.to_thread(D.load_dxf, d)
    elif n.endswith(".pdf"):
        r = await asyncio.to_thread(D.load_pdf, d)
    elif n.endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff")):
        r = dict(dims=[], meta={}, texts=0, kind="画像", scanned=True, hint="画像の図面です。寸法は表に手入力するか、AI 読取りを使ってください")
    else:
        raise ValueError("DXF / PDF / 画像の図面を指定してください（DWG は DXF に変換してください）")
    prev = f"{iid}_dwg.jpg"
    img = await asyncio.to_thread(_preview, d, n)
    if img is not None:
        cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tofile(str(fpath(pid, prev)))
    m, u = D.match(t, r["dims"], V_of(p)[iid])

    def fn(p):
        p["drawings"][iid] = dict(name=(file.filename or "図面")[:80], at=store.now(), matches=m, unused=u, preview=prev if img is not None else None, **r)
    return store.view(store.update(pid, fn))


def _preview(d, n):
    try:
        if n.endswith(".pdf"):
            import pypdfium2 as P
            pg = P.PdfDocument(d)[0]
            return cv2.cvtColor(np.array(pg.render(scale=min(2200 / max(pg.get_size()), 4)).to_pil().convert("RGB")), cv2.COLOR_RGB2BGR)
        if n.endswith(".dxf"):
            import io, matplotlib
            matplotlib.use("Agg")
            from matplotlib.figure import Figure
            from ezdxf import recover
            from ezdxf.addons.drawing import Frontend, RenderContext
            from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
            import tempfile
            f = tempfile.NamedTemporaryFile(suffix=".dxf", delete=False)
            f.write(d)
            f.close()
            doc, _ = recover.readfile(f.name)
            os.unlink(f.name)
            fg = Figure(figsize=(16, 11))
            ax = fg.add_axes([0, 0, 1, 1])
            Frontend(RenderContext(doc), MatplotlibBackend(ax)).draw_layout(doc.modelspace())
            b = io.BytesIO()
            fg.savefig(b, dpi=130, facecolor=ax.get_facecolor())
            return cv2.imdecode(np.frombuffer(b.getvalue(), "u1"), 1)
        return cv2.imdecode(np.frombuffer(d, "u1"), 1)
    except Exception:
        return None


@app.post("/api/p/{pid}/drawing/{iid}/confirm")
def confirm_drawing(pid: str, iid: str, b: dict = Body(...)):
    """確認済みの対応 {key: 値} を図面の根拠として登録"""
    def fn(p):
        t, _ = store.part_type(p, iid)
        P = {q.key: q for q in REGISTRY[t].params}
        nm = p["drawings"].get(iid, {}).get("name", "図面")
        for k in P:
            put_ev(p, iid, k, "drawing", None, None, "", "dwg")
        for k, x in (b.get("values") or {}).items():
            if x in (None, "") or k not in P:
                continue
            v = P[k].coerce(x)
            put_ev(p, iid, k, "drawing", v, (b.get("sigma") or {}).get(k) or (max(.0015 * abs(v), .02) if P[k].kind == "float" else 0), nm, "dwg")
        if iid in p["drawings"]:
            p["drawings"][iid]["confirmed"] = True
    return store.view(store.update(pid, fn))


# ---------------- 点群 ----------------
@app.post("/api/p/{pid}/cloud/{iid}")
async def up_cloud(pid: str, iid: str, scale: float = Form(1.0), file: UploadFile = File(...)):
    from .rev import cloud as C
    store.part_type(store.load(pid), iid)
    if not 1e-4 <= scale <= 1e4:
        raise ValueError("倍率が不正です")
    P, N, inf = await asyncio.to_thread(C.load, await file.read(), file.filename or "a.ply", scale)
    f = f"{iid}_cloud.npz"
    np.savez_compressed(fpath(pid, f), p=P.astype("f4"))

    def fn(p):
        p["clouds"][iid] = dict(name=(file.filename or "点群")[:80], file=f, at=store.now(), **inf)
        p["results"].pop("cloud:" + iid, None)
    return store.view(store.update(pid, fn))


@app.post("/api/p/{pid}/cloudfit/{iid}")
def cloud_fit(pid: str, iid: str, b: dict = Body(...)):
    p = store.load(pid)
    if iid not in p["clouds"]:
        raise ValueError("点群がありません")
    t, nm = store.part_type(p, iid)
    P = {q.key: q for q in REGISTRY[t].params}
    keys = [k for k in b.get("keys") or [] if k in P and P[k].kind == "float"][:12]

    def done(r):
        def fn(p):
            for k, d in r["dims"].items():
                put_ev(p, iid, k, "scan", d["value"] if d["info"] > .5 else None, d["sigma"], f"点群フィット（二乗平均の偏差 {r['rms']:.2f} mm）", "cloud")
            p["results"]["cloud:" + iid] = dict(r, at=store.now())
        store.update(pid, fn)
        return r
    return mgr.submit("cloud_fit", f"{nm} の点群照合", pid, done, pts=str(fpath(pid, p["clouds"][iid]["file"])), type=t, values=V_of(p)[iid], keys=keys, prior=None, out=str(fpath(pid, f"{iid}_dev.bin")))


# ---------------- AI（任意） ----------------
@app.post("/api/p/{pid}/ai/photo/{fid}")
def ai_photo(pid: str, fid: str, b: dict = Body(...)):
    if b.get("consent") is not True:
        raise ValueError("画像を外部へ送ることの確認が必要です")
    p = store.load(pid)
    q = ph_of(p, fid)
    t, _ = store.part_type(p, q["iid"])
    P = {x.key: x for x in REGISTRY[t].params}
    kn = {P[k].label: e["value"] for k, L in p["evidence"].get(q["iid"], {}).items() for e in L if e["src"] in ("manual", "drawing", "scan")}

    def done(r):
        def fn(p):
            for d in r["dims"]:
                if d["key"] in P:
                    try:
                        v = P[d["key"]].coerce(d["value"])
                    except ValueError:
                        continue
                    put_ev(p, q["iid"], d["key"], "ai", v, abs(float(v)) * (.08 + .25 * (1 - min(max(d["confidence"], 0), 1))) if P[d["key"]].kind == "float" else 0, d["basis"], fid)
            ph_of(p, fid)["ai"] = r
        store.update(pid, fn)
        return r
    return mgr.submit("ai_photo", "AI による写真の読取り", pid, done, img=str(fpath(pid, q["file"])), type=t, known=kn)


@app.post("/api/p/{pid}/ai/drawing/{iid}")
def ai_drawing(pid: str, iid: str, b: dict = Body(...)):
    if b.get("consent") is not True:
        raise ValueError("画像を外部へ送ることの確認が必要です")
    p = store.load(pid)
    d = p["drawings"].get(iid)
    if not d or not d.get("preview"):
        raise ValueError("先に図面を読み込んでください")
    t, _ = store.part_type(p, iid)

    def done(r):
        def fn(p):
            x = p["drawings"][iid]
            x["dims"] = [dict(kind="ai", value=q["value"], text=q["text"], via="AI") for q in r["dims"]]
            x["matches"] = {q["key"]: dict(value=q["value"], conf=min(q["confidence"], .8), text=q["text"], idx=i, via="AI", tol=None, warn="AI 読取り。図面と照合してください", sigma=None) for i, q in enumerate(r["dims"]) if q["key"] in {z.key for z in REGISTRY[t].params}}
            x["unclear"] = r["unclear"]
        store.update(pid, fn)
        return r
    return mgr.submit("ai_drawing", "AI による図面の読取り", pid, done, img=str(fpath(pid, d["preview"])), type=t)


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
