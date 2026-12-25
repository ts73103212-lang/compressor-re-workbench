"""閲覧版（計算プログラムなしで開ける静的ページ）のデータを書き出す。
使い方: python tools/make_viewer.py 出力フォルダ [--unit unit_recip ...] [--steps model,draw,calc,lay] [--jobs 2] [--project 保存.crwb.zip ...] [--single フォルダ]
--unit を省くと登録済みの全機種。1 機種ずつ別々に実行しても、出力フォルダにある機種の一覧はまとめ直される。
出力フォルダは Web サーバーに置いて開く。--single は、1 機種を 1 つの HTML にまとめ、ダブルクリックで開けるようにする（viewer-機種.html）。"""
import argparse, base64, datetime, hashlib, json, re, shutil, sys, time, zipfile, zlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from crwb.core import REGISTRY, SOURCES, key_of                          # noqa: E402
from crwb.parts.unit import UNITS, get_unit, matrix, resolve              # noqa: E402

CHUNK = 800_000                                                           # 1 ファイルの目安（文字数）
FEM_FIRST = ("screw_casing", "impeller", "cylinder", "volute", "vessel", "crankshaft")   # 応力の代表に選ぶ順
FEM_MAX, FEM_BYTES = 5, 3_000_000                                         # 応力を載せる部品の数と、合計の大きさの上限（文字数）


# ---- 三角形の詰め込み ----
def squeeze(cols):
    """整数の列 → 符号を畳み、下位・中位・上位バイトに分けて並べ、deflate（見出しなし）と base64 にする。画面側は viewer.js の unsqueeze"""
    o = []
    for a in cols:
        a = np.asarray(a, np.int64).ravel()
        u = np.where(a >= 0, a * 2, -a * 2 - 1)
        if len(u) and u.max() >= 1 << 24:
            raise ValueError("数値が大きすぎます")
        o.append(u.astype("<u4").view("u1").reshape(-1, 4)[:, :3].T.tobytes())
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    return base64.b64encode(z.compress(b"".join(o)) + z.flush()).decode()


def dif(a):
    return np.diff(np.asarray(a, np.int64), axis=0, prepend=0)


def fresh(t):
    """三角形の番号 → 「それまでの最大番号 + 1」との差（初めて出る頂点は 0 になる）"""
    t = t.ravel().astype(np.int64)
    return np.maximum.accumulate(np.r_[-1, t[:-1]]) + 1 - t


def patches(items, step):
    """[(点列, 三角形番号 or None)] から、平行移動で重なる面・線を 1 つにまとめる。
    戻り: (型の一覧[(整数点, 番号)], 置き場所[(型, 整数位置)])。管束や多数のボルト穴が小さくなる"""
    types, inst, seen = [], [], {}
    for p, t in items:
        o = p.min(0)
        q = (p - o) / step
        k = (len(p), b"" if t is None else t.tobytes())
        j = next((j for j, r in seen.get(k, []) if np.abs(r - q).max() < .75), None)
        if j is None:
            j = len(types)
            types.append((np.rint(q).astype(np.int64), t))
            seen.setdefault(k, []).append((j, q))
        inst.append((j, np.rint(o / step).astype(np.int64)))
    return types, inst


def _cols(items, step):
    ty, ins = patches(items, step)
    q = np.vstack([dif(p) for p, _ in ty])
    I = dif(np.array([[j, *p] for j, p in ins], np.int64))
    return (len(ty), len(ins)), [[len(p) for p, _ in ty], *([[len(t) for _, t in ty]] if ty[0][1] is not None else []), *q.T, *I.T], ty


def pack_mesh(m):
    """部品 1 つの三角形と稜線。位置は最大寸法の 1/65535（下限 0.02 mm）の刻み。法線は画面側で計算する"""
    v, t, f = m["v"].astype(float), m["t"], m["f"]
    step = max(float(np.ptp(v, axis=0).max()) / 65535, .02)
    cut = np.r_[0, np.nonzero(np.diff(f))[0] + 1, len(f)]
    F = []
    for a, b in zip(cut[:-1], cut[1:]):
        g = t[a:b]
        lo = int(g.min())
        F.append((v[lo:int(g.max()) + 1], (g - lo).astype("i4")))
    E = [(e.astype(float), None) for e in m["e"] if len(e) > 1]
    n, c, ty = _cols(F, step)
    n2, c2, _ = _cols(E, step)
    return dict(s=round(step, 6), nv=int(sum(len(q[0]) for q in F)), nt=len(t), ne=int(sum(len(q[0]) - 1 for q in E)), n=[*n, *n2], d=squeeze([*c, np.concatenate([fresh(q) for _, q in ty]), *c2]))


def lines(rows):
    """1 件 1 行の JSON 配列"""
    return "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]\n"


def chunks(rows, name, d):
    """大きさで区切って書き、[(ファイル名, 文字数, 件の番号)] を返す"""
    out, cur, n = [], [], 0

    def flush():
        nonlocal cur, n
        if cur:
            f = f"{name}-{len(out) + 1}.json"
            s = lines([r for _, r in cur])
            (d / f).write_text(s, encoding="utf-8")
            out.append((f, len(s.encode()), [i for i, _ in cur]))
        cur, n = [], 0
    for i, r in rows:
        k = len(json.dumps(r, ensure_ascii=False))
        if cur and n + k > CHUNK:
            flush()
        cur.append((i, r))
        n += k
    flush()
    return out


# ---- 図面 ----
def slim(svg):
    """パスの座標を相対値に直して小さくする（1/100 mm の整数で計算し、誤差をためない）"""
    num = lambda i: ("-" if i < 0 else "") + (f"{abs(i) / 100:.2f}".rstrip("0").rstrip(".").removeprefix("0") or "0")

    def path(m):
        s = m[1]
        if re.search(r"[^MLAZ\d.,\s-]", s):
            return m[0]
        o, x, y, sx, sy = [], 0, 0, 0, 0
        for c, a in re.findall(r"([MLAZ])([^MLAZ]*)", s):
            v = [float(q) for q in re.split(r"[\s,]+", a.strip()) if q]
            if c == "Z":
                o.append("z")
                x, y = sx, sy
                continue
            nx, ny = round(v[-2] * 100), round(v[-1] * 100)
            if c == "M":
                o.append(f"M{num(nx)},{num(ny)}")
                sx, sy = nx, ny
            elif c == "L":
                o.append(f"l{num(nx - x)},{num(ny - y)}")
            else:
                o.append(f"a{v[0]:g} {v[1]:g} {v[2]:g} {v[3]:g} {v[4]:g} {num(nx - x)},{num(ny - y)}")
            x, y = nx, ny
        return 'd="' + "".join(o) + '"'
    return re.sub(r'd="([^"]*)"', path, svg)


def draw_one(a):
    """図面 1 枚（別プロセス）。結果は形状と設定の指紋で保存する"""
    from crwb.draw import export, sheet
    from crwb.geom import _disk
    iid, kind, kw = a

    def fn():
        s = sheet.unit_sheet(**kw) if kind != "part" else sheet.part_sheet(**kw)
        return dict(svg=slim(export.svg(s)), scale=s.sc, fit=bool(s.fit), paper=s.paper)
    try:
        return iid, _disk("vd" + digest(kind, kw, code("draw", "parts", "core.py")), fn), None
    except Exception as e:
        return iid, None, f"{type(e).__name__}: {e}"


# ---- 指紋 ----
_code = {}


def code(*names):
    """プログラムの指紋（直した後に古い結果を使わないため）"""
    if names not in _code:
        h = hashlib.sha1()
        for n in names:
            p = ROOT / "crwb" / n
            for f in sorted(p.glob("*.py")) if p.is_dir() else [p]:
                h.update(f.read_bytes())
        _code[names] = h.hexdigest()[:10]
    return _code[names]


def digest(*a):
    return hashlib.sha1(json.dumps(a, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()[:16]


# ---- 1 機種分の設計 ----
class Design:
    def __init__(s, unit, proj=None):
        p = proj or {}
        if proj:
            from crwb import store
            store._compat(p)
            s.ref = store.uref(p)
        else:
            s.ref = unit
        s.U = get_unit(s.ref)
        s.V, s.linked = resolve(s.ref, p.get("values") or {}, p.get("unlocked") or {})
        s.meta, s.mats = p.get("meta") or getattr(s.U.base, "meta", {}) or {}, p.get("materials") or {}
        s.op = p.get("op") or {k: v for k, v in s.U.spec.items() if k != "kind"}
        s.kind = s.U.spec.get("kind")
        s.vals, s.unlocked = p.get("values") or {}, p.get("unlocked") or {}
        s.slug = re.sub(r"[^a-z0-9]+", "-", unit.removeprefix("unit_").lower()).strip("-")
        s.type, s.name = unit, s.U.name

    def material(s, i, t):
        return s.mats.get(i) or REGISTRY[t].material

    def src(s, i, t):
        """寸法の出所。連動でなく記録も無いものは「仮定」"""
        L, m = s.linked.get(i, []), s.meta.get(i, {})
        return {q.key: dict(src="linked") if q.key in L else (m.get(q.key) or dict(src="assumed")) for q in REGISTRY[t].params}


def dims(D, i, t):
    """寸法表 [項目, 値, 単位, 区分, 出所, ±(95%), 補足]"""
    out, S = [], D.src(i, t)
    for p in REGISTRY[t].params:
        v, m = D.V[i][p.key], S[p.key]
        sg = m.get("sigma")
        if p.kind == "path":
            P = np.array(v, float)
            v = f"{len(P)} 点・全長 {np.linalg.norm(np.diff(P, axis=0), axis=1).sum():,.0f}"
        elif sg is None and p.kind == "float":
            sg = SOURCES[m["src"]][1] * abs(v)
        v = round(v, 3) if isinstance(v, float) else v
        out.append([p.label, v, "" if p.unit == "-" or isinstance(v, str) and p.kind != "path" else p.unit, p.group, m["src"], float(f"{2 * sg:.3g}") if sg else None, (m.get("detail") or p.tip or "")[:300]])
    return out


def explode(ids, B, base):
    """分解表示の移動方向。中心から外へ、他の部品の中にある部品は上へ抜く"""
    lo, hi = np.min([B[i][0] for i in ids], 0), np.max([B[i][1] for i in ids], 0)
    c, out = (lo + hi) / 2, {}
    size = {i: float(np.prod(B[i][1] - B[i][0])) for i in ids}
    for i in ids:
        a, b = B[i]
        d = ((a + b) / 2 - c) * [.9, 1.0, .75]
        d[2] = max(d[2], 0) + (0 if i in base else (hi[2] - lo[2]) * .06)
        if i in base:
            d = np.array([0, 0, -(hi[2] - lo[2]) * .12])
        else:
            w = [j for j in ids if j != i and j not in base and size[j] > size[i] * 1.05 and np.all(B[j][0] <= a + 2) and np.all(B[j][1] >= b - 2)]
            if w:
                j = min(w, key=size.get)                                 # いちばん内側の入れ物
                dj = ((B[j][0] + B[j][1]) / 2 - c) * [.9, 1.0, .75]
                d = dj + ((a + b) / 2 - (B[j][0] + B[j][1]) / 2) * 1.4
                d[2] = max(dj[2], 0) + (hi[2] - lo[2]) * .06 + (B[j][1][2] - a[2]) * 1.15
        out[i] = [round(float(x), 1) for x in d]
    return out


# ---- 書き出し ----
def do_model(D, d):
    from crwb.geom import mass_of, mesh_of
    U, pl = D.U, D.U.place(D.V)
    parts, mesh, B, tot = [], {}, {}, 0.0
    for i, t, nm, _ in U.parts:
        c, k = REGISTRY[t], key_of(t, D.V[i])
        m, M = mesh_of(t, D.V[i]), matrix(pl[i])
        w = m["v"] @ M[:3, :3].T + M[:3, 3]
        B[i] = (w.min(0).astype(float), w.max(0).astype(float))
        if k not in mesh:
            mesh[k] = (c.acc, dict(k=k, **pack_mesh(m)))
        mat = D.material(i, t)
        g = float(mass_of(t, D.V[i], mat))
        tot += g
        parts.append(dict(i=i, t=t, n=nm, tn=c.name, c=c.category, mat=mat, col=c.color, kg=float(f"{g:.4g}"), k=k, aux=c.aux, acc=c.acc, std=i not in U.core, M=[round(float(x), 6) for x in M.T.ravel()], dim=dims(D, i, t), note=list(c.notes(D.V[i]))[:6]))
    ids = [q["i"] for q in parts]
    ex = explode(ids, B, {q["i"] for q in parts if q["t"] == "base"})
    for q in parts:
        q["ex"] = ex[q["i"]]
    for f in d.glob("mesh-*.json"):
        f.unlink()
    fs = chunks([(k, r) for k, (acc, r) in sorted(mesh.items(), key=lambda x: x[1][0])], "mesh", d)
    lo, hi = np.min([b[0] for b in B.values()], 0), np.max([b[1] for b in B.values()], 0)
    s = json.dumps(dict(type=D.type, slug=D.slug, name=D.name, desc=U.desc, size=[round(float(x)) for x in hi - lo], box=[lo.round(1).tolist(), hi.round(1).tolist()], mass=round(tot), tri=sum(mesh[q["k"]][1]["nt"] for q in parts),
                        mesh=[dict(f=f, b=b, keys=k) for f, b, k in fs], parts=[]), ensure_ascii=False)
    # 部品は 1 件 1 行
    (d / "model.json").write_text(s[:-3] + "[\n" + ",\n".join(json.dumps(q, ensure_ascii=False, separators=(",", ":")) for q in parts) + "\n]}\n", encoding="utf-8")
    return f"部品 {len(parts)}、形状 {len(mesh)} 種、三角形 {sum(r['nt'] for _, r in mesh.values()):,}"


def do_draw(D, d, ex, say):
    from crwb.geom import mass_of
    U, day = D.U, datetime.date.today().isoformat()
    info = lambda nm, no, mat=None: dict(name=nm, no=no, project=D.name, rev="0", material=mat, status="参考図", date=day)
    mats = {i: D.material(i, t) for i, t, *_ in U.parts}
    ms = {i: mass_of(t, D.V[i], mats[i]) for i, t, *_ in U.parts}
    J = [("unit", "unit", dict(unit_type=D.ref, V=D.V, info=info(D.name, "00"), masses=ms, materials=mats, acc=False)),
         ("piping", "piping", dict(unit_type=D.ref, V=D.V, info=info(D.name + " 配管計装図", "00P"), masses=ms, materials=mats, acc=True))]
    J += [(i, "part", dict(type_=t, values=D.V[i], meta=D.src(i, t), info=info(nm, f"{k + 1:02d}", mats[i]))) for k, (i, t, nm, _) in enumerate(U.parts)]
    R, err, t0 = {}, {}, time.time()
    for n, f in enumerate(as_completed([ex.submit(draw_one, j) for j in J])):
        i, r, e = f.result()
        if r:
            R[i] = r
        else:
            err[i] = e
        if n % 10 == 9 or e:
            say(f"図面 {n + 1}/{len(J)}（{time.time() - t0:.0f} 秒）" + (f" 失敗 {i}: {e}" if e else ""))
    for f in d.glob("draw-*.json"):
        f.unlink()
    whole = {}
    for i in ("unit", "piping"):
        if i in R:
            (d / f"{i}.svg").write_text(R[i]["svg"], encoding="utf-8")
            whole[i] = dict(f=f"{i}.svg", b=len(R[i]["svg"].encode()), scale=R[i]["scale"], paper=R[i]["paper"])
    fs = chunks([(i, dict(i=i, no=kw["info"]["no"], scale=R[i]["scale"], paper=R[i]["paper"], svg=R[i]["svg"])) for i, k, kw in J if k == "part" and i in R], "draw", d)
    (d / "draw.json").write_text(json.dumps(dict(whole=whole, files=[dict(f=f, b=b, ids=k) for f, b, k in fs], err=sorted(err)), ensure_ascii=False), encoding="utf-8")
    return f"図面 {len(R)}/{len(J)} 枚、{sum(b for _, b, _ in fs) / 1e6:.1f} MB" + (f"、失敗 {sorted(err)}" if err else "")


def _fail(e):
    """未対応の機種・条件。日本語の説明があれば添える"""
    s = str(e) if isinstance(e, ValueError) else ""
    return dict(none=s if re.search(r"[ぁ-んァ-ヶ一-龠]", s) else "この機種の計算は、本体でまだ対応していないか、この条件では成立しません")


def do_calc(D, d, ex, say):
    from crwb.geom import _disk
    from crwb.perf import gas, system
    from crwb.perf.system import clean
    core = {i: D.V[i] for i in D.U.core}
    fp = digest(D.type, core, D.op, code("perf", "opt", "standards.py"))
    g = gas.GASES.get(D.op.get("gas"))
    out = dict(op=clean(D.op), kind=D.kind, gas=g if isinstance(g, str) else g.get("name") if isinstance(g, dict) else g[0] if isinstance(g, (list, tuple)) else D.op.get("gas"))
    try:
        r = _disk("vp" + fp, lambda: dict(run=system.run(D.kind, D.V, D.op), sweep=system.sweep(D.kind, D.V, D.op)))
        out["perf"] = {k: r["run"].get(k) for k in ("q", "q_at_pd", "q_n", "P", "sp", "eta", "T2", "u", "torque", "margin", "q_req", "pd", "checks", "velocities", "cooler", "resist", "gas_src", "rod", "surge")}
        out["perf"]["stages"] = [{k: x for k, x in s.items() if not isinstance(x, (list, dict))} for s in r["run"].get("stages") or [] if isinstance(s, dict)]
        out["sweep"] = r["sweep"]
    except Exception as e:
        r = None
        out["perf"] = _fail(e)
    say("性能 " + ("未計算" if r is None else f"{out['perf']['P']:.1f} kW"))
    try:
        if r is None:
            raise ValueError("性能が未計算のため、最適化も行っていません")
        o = _disk("vo" + fp, lambda: _opt(D))
        out["opt"] = {k: o.get(k) for k in ("objective", "obj_label", "changes", "sens", "history", "n_eval", "feasible", "proposals")} | {k: {q: o[k].get(q) for q in ("q", "q_at_pd", "P", "sp", "eta", "T2")} for k in ("base", "best")}
        say(f"最適化 {o['n_eval']} 案")
    except Exception as e:
        out["opt"] = _fail(e)
    for f in d.glob("fem*.json"):
        f.unlink()
    out["fem"], out["fems"], seen, tot = _fail(None), [], set(), 0
    # 共通架台は 1 部品で上限を使い切るほど大きいので最後に回す（先にすると、容器や冷却器が載らない）
    cand = [(FEM_FIRST.index(t) if t in FEM_FIRST else 99 if t == "base" else 9, n, i, t, nm) for n, (i, t, nm, _) in enumerate(D.U.parts) if i in D.U.core and not REGISTRY[t].aux]
    for _, _, i, t, nm in sorted(cand):
        if len(out["fems"]) >= FEM_MAX:
            break
        if t in seen:                                                    # 同じ種類は 1 つだけ
            continue
        try:
            a = system.loads_for(D.kind, r["run"], D.op, i) if r else dict(D.op)
            if not REGISTRY[t].load_cases(REGISTRY[t].clean(D.V[i]), a):
                continue
            mat = D.material(i, t)
            q = ("coarse",) if out["fems"] else ()                           # 2 つ目からは粗いメッシュ（大きさと時間を抑える）
            x = _disk("vf" + digest(t, D.V[i], a, mat, *q, code("fem", "parts", "core.py", "standards.py")), lambda: ex.submit(_fem, t, D.V[i], a, mat, *q).result())
            s = pack_fem(x)
            if out["fems"] and tot + len(s) > FEM_BYTES:
                say(f"応力 {nm} は大きさの上限を超えるため載せない（{len(s) / 1e3:.0f} kB）")
                continue
            n = f"fem-{len(out['fems'])}.json"
            (d / n).write_text(s, encoding="utf-8")
            out["fems"].append(dict(iid=i, name=nm, f=n, b=len(s), coarse=bool(q), s=clean(x["summary"])))
            seen.add(t)
            tot += len(s)
            say(f"応力 {nm} 最大 {x['summary']['vmax']:.0f} MPa、{len(s) / 1e3:.0f} kB")
        except Exception as e:
            say(f"応力 {nm} は計算できず: {type(e).__name__} {e}")
            out["fem"] = _fail(e)
    if out["fems"]:
        out["fem"] = {}
    (d / "calc.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return "計算 " + "、".join(f"{n}{'なし' if 'none' in out[k] else 'あり'}" for k, n in (("perf", "性能"), ("opt", "最適化"), ("fem", "応力"))) + f"（応力 {len(out['fems'])} 部品、{tot / 1e6:.2f} MB）"


def do_lay(D, d, ex, say):
    """配置の検証と模擬運転。どちらも書き出した配置（標準か、保存した案）に対する結果"""
    from crwb.geom import _disk
    k = digest(D.ref, D.V, D.op, D.mats, code("layout", "perf", "parts", "core.py", "standards.py"))
    out = {}
    for n, fn in (("check", _check), ("test", _test)):
        try:
            out[n] = _disk("vl" + n + k, lambda: ex.submit(fn, D.ref, D.V, D.op, D.mats).result())
        except Exception as e:
            say(f"{n} は計算できず: {type(e).__name__} {e}")
            out[n] = _fail(e)
    s = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    (d / "lay.json").write_text(s, encoding="utf-8")
    return f"配置の検証 {out['check'].get('count', 'なし')}、模擬運転 {[t['state'] for t in out['test'].get('tests', [])]}、{len(s.encode()) / 1e6:.2f} MB"


_ITEM = ("group", "state", "name", "why", "iid", "val", "lim", "unit", "fix")


def _check(ref, V, op, mats):
    from crwb.layout import checks
    r = checks.evaluate(ref, V, op, mats)
    return dict(count=r["count"], groups=r["groups"], items=[{k: q.get(k) for k in _ITEM} for q in r["items"]])


def _test(ref, V, op, mats):
    from crwb.layout import optest
    P = optest.Plant(get_unit(ref), V, op, mats, {})
    L = []
    for n in optest.TESTS:
        r, s = optest._one(P, n), None
        if r["series"]:                                                  # グラフは圧力・軸動力・回転数だけを、点を減らして載せる
            q = r["series"]
            j = np.unique(np.linspace(0, len(q["t"]) - 1, 120).astype(int))
            f = lambda a: [a[i] for i in j]
            s = dict(t=f(q["t"]), p=[dict(name=a["name"], y=f(a["y"])) for a in q["p"]], P=f(q["P"]), w=f(q["w"]))
        L.append(dict(key=n, name=r["name"], state=r["state"], items=[{k: a.get(k) for k in _ITEM if k != "group"} for a in r["items"]], series=s))
    return dict(tests=L, assume=optest.info(P)["assume"])


def _opt(D):
    from crwb.opt import engine
    return engine.perf(D.type, D.vals, D.op, D.unlocked)


def _fem(t, v, op, mat, quality="normal"):
    from crwb.fem.run import analyze
    r = analyze(t, v, op, mat, quality=quality)
    return {k: r[k] for k in ("X", "T", "vm", "u", "summary")}


def pack_fem(x):
    """応力メッシュ。頂点を使う順に並べ替えてから差分で詰める"""
    T = x["T"].astype(np.int64)
    _, first, inv = np.unique(T.ravel(), return_index=True, return_inverse=True)
    rank = np.empty(len(first), np.int64)
    rank[np.argsort(first)] = np.arange(len(first))
    old = T.ravel()[np.sort(first)]
    T, X, vm, u = rank[inv.ravel()], x["X"][old].astype(float), x["vm"][old].astype(float), x["u"][old].astype(float)
    o = X.min(0)
    st = max(float(np.ptp(X, axis=0).max()) / 65535, .005)
    top, um = float(vm.max()) or 1.0, float(np.abs(u).max()) or 1.0
    d = squeeze([*dif(np.rint((X - o) / st)).T, dif(np.rint(vm / top * 2000)), *dif(np.rint(u / um * 2000)).T, fresh(T)])
    return json.dumps(dict(nv=len(X), nt=len(T) // 3, s=st, o=o.tolist(), vm=top / 2000, us=um / 2000, d=d))


def index(out):
    """機種一覧（出力フォルダにあるものから作る）と画面のファイル"""
    order = {t: k for k, t in enumerate(UNITS)}
    us = []
    for f in sorted((out / "data").glob("*/model.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        us.append(dict(type=m["type"], slug=m["slug"], name=m["name"], desc=m["desc"], size=m["size"], mass=m["mass"], n=len(m["parts"]), draw=(f.parent / "draw.json").exists(), calc=(f.parent / "calc.json").exists()))
    us.sort(key=lambda u: order.get(u["type"], 99))
    (out / "data" / "index.json").write_text(json.dumps(dict(date=datetime.date.today().isoformat(), sources={k: v[0] for k, v in SOURCES.items()}, units=us), ensure_ascii=False, indent=1), encoding="utf-8")
    for f in (ROOT / "web" / "viewer").glob("*"):
        shutil.copy(f, out / f.name)
    (out / "vendor").mkdir(exist_ok=True)
    for n in ("three.module.js", "three.core.js", "OrbitControls.js"):
        shutil.copy(ROOT / "web" / "vendor" / n, out / "vendor" / n)
    fs = [f for f in out.rglob("*") if f.is_file()]
    bad = [f.name for f in fs if f.suffix not in (".json", ".svg", ".js", ".css", ".html")]
    n = sum(f.stat().st_size for f in fs)
    print(f"機種 {len(us)}、ファイル {len(fs)}、合計 {n / 1e6:.1f} MB、最大 {max(f.stat().st_size for f in fs) / 1e6:.1f} MB" + (f"、対象外の種類 {bad}" if bad else ""))
    if len(fs) > 256 or n > 64e6 or bad:
        sys.exit("公開できる上限（256 個・合計 64 MB）を超えているか、対象外のファイルがあります")


def single(out, to):
    """1 機種を 1 つの HTML にまとめる。file:// では fetch とモジュールの読込みが止められるので、プログラムは import map の data: URL、データは script 要素の文字にする"""
    to.mkdir(parents=True, exist_ok=True)
    ix, page = json.loads((out / "data" / "index.json").read_text(encoding="utf-8")), (out / "index.html").read_text(encoding="utf-8")
    js = {f.name: f.read_text(encoding="utf-8") for f in [*out.glob("*.js"), *(out / "vendor").glob("*.js")]}
    url = lambda t: "data:text/javascript;charset=utf-8;base64," + base64.b64encode(re.sub(r"""(from\s*|import\s*\(?\s*)(['"])\./(?:vendor/)?([\w.]+\.js)\2""", r"\1\2crwb/\3\2", t).encode()).decode()
    imp = json.dumps(dict(imports={"three" if n == "three.module.js" else "crwb/" + n: url(t) for n, t in js.items()}))

    def put(page, old, new):
        if page.count(old) != 1:
            raise ValueError(f"index.html の形が変わっています: {old}")
        return page.replace(old, new)
    page = put(page, '<link rel="stylesheet" href="./viewer.css">', "<style>\n" + (out / "viewer.css").read_text(encoding="utf-8") + "</style>")
    page = put(page, '<script type="importmap">{"imports":{"three":"./vendor/three.module.js"}}</script>', f'<script type="importmap">{imp}</script>')
    made = []
    for u in ix["units"]:
        d = out / "data" / u["slug"]
        data = {"index.json": json.dumps(ix | dict(units=[u]), ensure_ascii=False)} | {f"{u['slug']}/{f.name}": f.read_text(encoding="utf-8") for f in sorted(d.iterdir())}
        if bad := [k for k, t in data.items() if re.search(r"<!--|</?script", t, re.I)]:
            raise ValueError(f"HTML に埋め込めない文字があります: {bad}")
        body = "".join(f'<script type="text/plain" data-file="./data/{k}">{t}</script>\n' for k, t in data.items())
        f = to / f"viewer-{u['slug']}.html"
        f.write_text(put(page, '<script type="module" src="./viewer.js"></script>', body + '<script type="module">import "crwb/viewer.js";</script>'), encoding="utf-8")
        made.append(f)
        print(f"作成 {f}（{f.stat().st_size / 1e6:.1f} MB）")
    return made


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--unit", nargs="*", help="機種（省略時は全機種）。空の --unit なら画面と一覧だけを更新")
    ap.add_argument("--steps", default="model,draw,calc,lay")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--project", nargs="*", default=[], help="保存したプロジェクト（.crwb.zip）。その機種は保存内容の寸法・出所・運転条件を使う")
    ap.add_argument("--single", type=Path, metavar="フォルダ", help="1 機種 1 ファイルの HTML も作る（ダブルクリックで開ける）")
    a = ap.parse_args()
    proj = {}
    for f in a.project:
        with zipfile.ZipFile(f) as z:
            p = json.loads(z.read(next(n for n in z.namelist() if n.endswith("project.json"))))
        proj[p["unit"]] = p
    todo = list(UNITS) if a.unit is None else [u if u in UNITS else "unit_" + u for u in a.unit]
    bad = 0
    from crwb.jobs import CTX
    with ProcessPoolExecutor(a.jobs, mp_context=CTX) as ex:
        for u in todo:
            t0 = time.time()
            say = lambda s: print(f"[{u} {time.time() - t0:5.0f}s] {s}", flush=True)
            try:
                D = Design(u, proj.get(u))
                d = a.out / "data" / D.slug
                d.mkdir(parents=True, exist_ok=True)
                for st in a.steps.split(","):
                    say(do_model(D, d) if st == "model" else dict(draw=do_draw, calc=do_calc, lay=do_lay)[st](D, d, ex, say))
            except Exception as e:                                       # 1 機種の失敗で全体を止めない
                bad += 1
                import traceback
                traceback.print_exc()
                say(f"書き出せませんでした: {e}")
    index(a.out)
    if a.single:
        single(a.out, a.single)
    sys.exit(1 if bad else 0)
