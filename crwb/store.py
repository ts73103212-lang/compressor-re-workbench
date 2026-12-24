"""プロジェクトの保存・履歴（元に戻す）・版管理。1 プロジェクト = 1 フォルダ"""
from __future__ import annotations
import copy, datetime, hashlib, io, json, os, re, shutil, threading, uuid, zipfile
from pathlib import Path
from .core import REGISTRY, key_of
from .parts.unit import UNITS, get_unit, make_ref, matrix, resolve
from .standards import MATERIALS

ROOT = Path(os.environ.get("CRWB_DATA", Path.home() / ".crwb"))
PROJ = ROOT / "projects"
DESIGN = ("values", "meta", "unlocked", "op", "materials", "extra", "off")
_lock = threading.RLock()


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def pdir(pid):
    if not re.fullmatch(r"[0-9a-f]{12}", pid or ""):
        raise KeyError("プロジェクトがありません")
    d = PROJ / pid
    if not (d / "project.json").exists():
        raise KeyError("プロジェクトがありません")
    return d


def _write(f: Path, o):
    t = f.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
    t.write_text(json.dumps(o, ensure_ascii=False, default=float), encoding="utf-8")
    os.replace(t, f)


def load(pid):
    return _compat(json.loads((pdir(pid) / "project.json").read_text(encoding="utf-8")))


def _compat(p):
    """以前の版で保存したデータに無い項目を補う。extra=追加部品、off=外した標準付属品"""
    p.setdefault("extra", [])
    p.setdefault("off", [])
    return p


def uref(p):
    """構成を表す文字列（unit.get_unit に渡す）"""
    return make_ref(p["unit"], p["extra"], p["off"])


def unit_of(p):
    return get_unit(uref(p))


def save(p):
    p["modified"] = now()
    _write(pdir(p["id"]) / "project.json", p)


def listing():
    out = []
    for f in PROJ.glob("*/project.json"):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
            out.append({k: p.get(k) for k in ("id", "name", "unit", "rev", "modified", "created")} | dict(unit_name=UNITS[p["unit"]].name, photos=len(p.get("photos", []))))
        except Exception:
            continue
    return sorted(out, key=lambda x: x["modified"] or "", reverse=True)


def create(name, unit, info=None):
    if unit not in UNITS:
        raise ValueError("機種を選んでください")
    name = (name or "").strip()[:80]
    if not name:
        raise ValueError("プロジェクト名を入力してください")
    U = UNITS[unit]
    pid = uuid.uuid4().hex[:12]
    d = PROJ / pid
    (d / "files").mkdir(parents=True)
    (d / "revs").mkdir()
    p = dict(id=pid, name=name, unit=unit, created=now(), modified=now(), rev="0", revs=[], values={}, meta={}, unlocked={}, op={k: v for k, v in U.spec.items() if k != "kind"}, materials={}, extra=[], off=[],
             photos=[], evidence={}, drawings={}, clouds={}, results={}, info=dict(no="", customer="", drawn="", checked="", approved="", **(info or {})))
    _write(d / "project.json", p)
    _write(d / "hist.json", dict(i=0, s=[dict(label="作成", d=design(p))]))
    return p


def design(p):
    return {k: copy.deepcopy(p[k]) for k in DESIGN}


def part_type(p, iid):
    for i, t, nm, _ in unit_of(p).parts:
        if i == iid:
            return t, nm
    raise ValueError("部品がありません")


def solve(p):
    """寸法を解決して検査。成立しなければ、どの部品が問題かを添えて ValueError"""
    V, linked = resolve(uref(p), p["values"], p["unlocked"])
    for i, t, nm, _ in unit_of(p).parts:
        try:
            V[i] = REGISTRY[t].clean(V[i])
        except ValueError as e:
            raise ValueError(f"{nm}: {e}")
    return V, linked


def material(p, iid):
    return p["materials"].get(iid) or REGISTRY[part_type(p, iid)[0]].material


def mutate(pid, label, fn):
    """設計の変更。検査に通った時だけ保存し、履歴に積む"""
    with _lock:
        p = load(pid)
        fn(p)
        for i, m in p["materials"].items():
            if m not in MATERIALS:
                raise ValueError("材質が不明です")
        solve(p)
        f = pdir(pid) / "hist.json"
        h = json.loads(f.read_text(encoding="utf-8"))
        n = design(p)
        if n != h["s"][h["i"]]["d"]:
            h["s"] = h["s"][:h["i"] + 1] + [dict(label=label() if callable(label) else label, d=n)]
            h["s"] = h["s"][-80:]
            h["i"] = len(h["s"]) - 1
            _write(f, h)
        save(p)
        return p


def update(pid, fn):
    """設計以外（写真・結果など）の変更"""
    with _lock:
        p = load(pid)
        r = fn(p)
        save(p)
        return p if r is None else r


def step(pid, d):
    with _lock:
        f = pdir(pid) / "hist.json"
        h = json.loads(f.read_text(encoding="utf-8"))
        i = h["i"] + d
        if not 0 <= i < len(h["s"]):
            raise ValueError("これ以上戻せません" if d < 0 else "これ以上やり直せません")
        p = load(pid)
        p.update(_compat(copy.deepcopy(h["s"][i]["d"])))
        lb = h["s"][i + 1]["label"] if d < 0 else h["s"][i]["label"]
        h["i"] = i
        _write(f, h)
        save(p)
        return p, lb


def hist(pid):
    h = json.loads((pdir(pid) / "hist.json").read_text(encoding="utf-8"))
    return dict(undo=h["s"][h["i"]]["label"] if h["i"] > 0 else None, redo=h["s"][h["i"] + 1]["label"] if h["i"] + 1 < len(h["s"]) else None)


def next_rev(r):
    if r == "0":
        return "A"
    n = 0
    for c in r:
        n = n * 26 + ord(c) - 64
    n += 1
    s = ""
    while n:
        n, m = divmod(n - 1, 26)
        s = chr(65 + m) + s
    return s


def make_rev(pid, note, by=""):
    with _lock:
        p = load(pid)
        r = next_rev(p["rev"])
        _write(pdir(pid) / "revs" / f"{r}.json", design(p))
        p["rev"] = r
        p["revs"].append(dict(rev=r, date=now(), note=(note or "").strip()[:200], by=by[:40]))
        save(p)
        return p


def rev_design(pid, r):
    if not re.fullmatch(r"[A-Z]{1,3}", r or ""):
        raise ValueError("版がありません")
    f = pdir(pid) / "revs" / f"{r}.json"
    if not f.exists():
        raise ValueError("版がありません")
    return _compat(json.loads(f.read_text(encoding="utf-8")))


def rev_diff(pid, a, b=None):
    """版 a と 版 b（省略時は現在）の差"""
    p = load(pid)
    A = {**p, **rev_design(pid, a)}
    B = {**p, **rev_design(pid, b)} if b else p
    Va, Vb = solve(A)[0], solve(B)[0]
    out = []
    na, nb = ({q[0]: q[2] for q in unit_of(x).parts} for x in (A, B))
    for i in [k for k in na if k not in nb] + [k for k in nb if k not in na]:
        out.append(dict(part=na.get(i) or nb.get(i), iid=i, key="part", label="部品", unit="", a="あり" if i in na else "なし", b="あり" if i in nb else "なし"))
    for i, t, nm, _ in unit_of(B).parts:
        if i not in na:
            continue
        for q in REGISTRY[t].params:
            x, y = Va[i][q.key], Vb[i][q.key]
            if x != y:
                out.append(dict(part=nm, iid=i, key=q.key, label=q.label, unit=q.unit, a=x, b=y))
        if material(A, i) != material(B, i):
            out.append(dict(part=nm, iid=i, key="material", label="材質", unit="", a=material(A, i), b=material(B, i)))
    for k in sorted(set(A["op"]) | set(B["op"])):
        if A["op"].get(k) != B["op"].get(k):
            out.append(dict(part="運転条件", iid="op", key=k, label=k, unit="", a=A["op"].get(k), b=B["op"].get(k)))
    return out


# ---- 部品の追加・削除・配置 ----
def to_place(p, b, V=None):
    """画面の指定（ユニット座標の位置 p・向き z・回転 rot[度]・取付先 on）を保存形式にする。
    取付先がある時は親部品の座標で持ち、親が動くと一緒に動く"""
    import math
    import numpy as np
    U = unit_of(p)
    try:
        o, z, rot = np.array(b.get("p") or (0, 0, 0), float), np.array(b.get("z") or (0, 0, 1), float), float(b.get("rot") or 0)
    except (TypeError, ValueError):
        raise ValueError("位置と向きは数値で入力してください")
    if o.shape != (3,) or z.shape != (3,) or not np.all(np.isfinite([*o, *z, rot])) or np.abs(o).max() > 30000:
        raise ValueError("位置は ±30000 mm 以内の数値で入力してください")
    if np.linalg.norm(z) < 1e-9:
        raise ValueError("向きを指定してください")
    z = z / np.linalg.norm(z)
    k = np.array((0.0, 0, 1) if abs(z[2]) < .9 else (1.0, 0, 0))          # 回転 0 の基準: 横向きなら上、縦向きなら +X
    x = k - np.dot(k, z) * z
    x /= np.linalg.norm(x)
    a = math.radians(rot)
    x = math.cos(a) * x + math.sin(a) * np.cross(z, x)
    on = b.get("on") or ""
    if on:
        part_type(p, on)
        if on in U.extra:
            raise ValueError("取付先には、追加した部品ではなく元からある部品を選んでください")
        M = matrix(U.place(V or solve(p)[0])[on])
        R = M[:3, :3]
        o, z, x = R.T @ (o - M[:3, 3]), R.T @ z, R.T @ x
    f = lambda q, n: [round(float(c), n) + 0.0 for c in q]
    return dict(p=f(o, 3), z=f(z, 9), x=f(x, 9), on=on, rot=rot)


def edit_parts(p, b):
    """部品構成の変更。戻り値は (履歴に残す名前, 対象の iid)"""
    op, i = b.get("op"), b.get("iid")
    U = unit_of(p)
    if op == "add":
        t = b.get("type")
        if t not in REGISTRY:
            raise ValueError("部品の種類を選んでください")
        if len(p["extra"]) >= 300:
            raise ValueError("追加できる部品は 300 個までです")
        used = {q[0] for q in U.parts} | {q[0] for q in U.std} | set(p["values"])
        n = next(k for k in range(1, 9999) if f"x{k}" not in used)
        i, nm = f"x{n}", (b.get("name") or "").strip()[:60] or f"{REGISTRY[t].name} {n}"
        C = REGISTRY[t]
        v = b.get("values") or {}
        if any(k not in C.keys() for k in v):
            raise ValueError("不明な寸法です")
        p["extra"].append(dict(iid=i, type=t, name=nm, place=to_place(p, b.get("place") or {})))
        p["values"][i] = {q.key: q.coerce(v[q.key]) for q in C.params if q.key in v}
        src = b.get("src", "manual")
        p["meta"][i] = {k: dict(src=src, sigma=(b.get("sigma") or {}).get(k), detail=str(b.get("detail") or "")[:300]) for k in v}
        return f"{nm} を追加", i
    _, nm = part_type(p, i) if op != "restore" else ("", "")
    if op == "restore":
        if i not in p["off"]:
            raise ValueError("外した部品がありません")
        p["off"].remove(i)
        return "外した部品を戻す", i
    e = next((q for q in p["extra"] if q["iid"] == i), None)
    if op == "remove":
        if not e and i in U.core:
            raise ValueError(f"{nm}は機種の本体部品のため外せません")
        if not e:
            V = solve(p)[0]
            pl = U.place(V)
            for q in p["extra"]:                                         # 付いていた追加部品は今の位置に残す
                if q["place"].get("on") == i:
                    o, z, x = pl[q["iid"]]
                    q["place"] = dict(p=list(o), z=list(z), x=list(x), on="", rot=q["place"].get("rot", 0))
            p["off"].append(i)
        else:
            p["extra"].remove(e)
            for k in ("values", "meta", "unlocked", "materials"):
                p[k].pop(i, None)
        return f"{nm} を外す", i
    if not e:
        raise ValueError("元からある部品の名前と位置は変えられません。外してから追加してください")
    if op == "rename":
        n = (b.get("name") or "").strip()[:60]
        if not n:
            raise ValueError("名前を入力してください")
        e["name"] = n
        return "名前の変更", i
    if op == "place":
        e["place"] = to_place(p, b.get("place") or {})
        return f"{nm} の配置", i
    raise ValueError("操作が不明です")


def digest(*a):
    return hashlib.sha1(json.dumps(a, sort_keys=True, default=str).encode()).hexdigest()[:12]


def trash(pid):
    """削除は退避フォルダへ移すだけ（projects_trash から手で戻せる）"""
    with _lock:
        d = pdir(pid)
        t = ROOT / "projects_trash"
        t.mkdir(parents=True, exist_ok=True)
        shutil.move(str(d), str(t / f"{pid}_{datetime.datetime.now():%Y%m%d%H%M%S}"))


def duplicate(pid, name=None):
    with _lock:
        p = load(pid)
        n = uuid.uuid4().hex[:12]
        shutil.copytree(pdir(pid), PROJ / n)
        p.update(id=n, name=(name or p["name"] + " の複製")[:80], created=now())
        _write(PROJ / n / "project.json", p)
        return p


def export_zip(pid):
    d = pdir(pid)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for f in d.rglob("*"):
            if f.is_file() and f.suffix != ".tmp":
                z.write(f, f.relative_to(d).as_posix())
    return b.getvalue()


def import_zip(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        p = json.loads(z.read("project.json"))
        p["unit"], p["values"], p["op"]
        _compat(p)
    except Exception:
        raise ValueError("プロジェクトファイル（.crwb.zip）として読めません")
    if sum(i.file_size for i in z.infolist()) > 2 * 2 ** 30:
        raise ValueError("ファイルが大きすぎます")
    pid = uuid.uuid4().hex[:12]
    d = PROJ / pid
    for i in z.infolist():
        q = Path(i.filename)
        if i.is_dir():
            continue
        if q.is_absolute() or ".." in q.parts or ":" in i.filename or "\\" in i.filename or q.suffix not in (".json", ".jpg", ".png", ".npz", ".npy", ".pdf", ".dxf", ".bin"):
            shutil.rmtree(d, ignore_errors=True)
            raise ValueError("許可されていないファイルが含まれています")
        (d / q).parent.mkdir(parents=True, exist_ok=True)
        (d / q).write_bytes(z.read(i))
    for s in ("files", "revs"):
        (d / s).mkdir(exist_ok=True)
    p["id"] = pid
    try:
        solve(p)
        if not (d / "hist.json").exists():
            _write(d / "hist.json", dict(i=0, s=[dict(label="読込", d=design(p))]))
        _write(d / "project.json", p)
    except Exception as e:
        shutil.rmtree(d, ignore_errors=True)
        raise ValueError(f"内容が正しくありません: {e}")
    return p


def view(p):
    """画面に渡す状態"""
    V, linked = solve(p)
    U = unit_of(p)
    pl = U.place(V)
    ex = set(U.extra)
    parts = []
    for i, t, nm, _ in U.parts:
        c = REGISTRY[t]
        parts.append(dict(iid=i, type=t, name=nm, aux=c.aux, acc=c.acc, extra=i in ex, std=i not in ex and i not in U.core, color=c.color, category=c.category, material=material(p, i), key=key_of(t, V[i]), matrix=matrix(pl[i]).T.ravel().tolist()))
        if i in ex:
            e = U.extra[i]["place"]
            parts[-1]["place"] = dict(p=list(pl[i][0]), z=list(pl[i][1]), rot=e.get("rot", 0), on=e.get("on", ""))
    res = {k: dict(v) for k, v in p["results"].items()}
    for k, r in res.items():
        r["stale"] = "digest" in r and r["digest"] != result_digest(p, V, k)
    names = {q[0]: q[2] for q in U.std}
    return dict(p, ref=uref(p), removed=[dict(iid=i, name=names.get(i, i)) for i in p["off"]], V=V, linked=linked, kind=U.spec["kind"], unit_name=U.name, desc=U.desc, parts=parts, flow=U.flow(V, pl), hist=hist(p["id"]), results=res)


def result_digest(p, V, key):
    """結果がどの設計に対するものかの印。設計が変わると「古い結果」と表示する"""
    if key.startswith(("fem:", "modal:", "optf:")):
        i = key.split(":")[1]
        return digest(V.get(i), p["op"], material(p, i) if i in V else "")
    if key == "itf":
        return digest(V, uref(p))
    core = get_unit(p["unit"]).core                                     # 配管・計装の変更で性能の結果を古くしない
    return digest({i: V[i] for i in core}, p["op"])
