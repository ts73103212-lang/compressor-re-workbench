"""ユニット全体の写真から復元した経路の管理: 入力の検査、計算（trace.py の呼び出し）、組立への反映。

写真は project の photos に部品番号 UNIT で保存し、姿勢はユニット座標で持つ。経路は routes に置く（設計ではなく写真と同じ「資料」の扱い）。
反映すると、新しい部品の追加か、既にある部品の経路の置き換えになり、「元に戻す」で取り消せる"""
from __future__ import annotations
import json, math, uuid
import numpy as np
from .. import store
from ..core import REGISTRY
from ..parts.unit import matrix
from ..standards import PIPE

UNIT = "@unit"
NAME = dict(line="配管", tubing="チューブ", cable="ケーブル")
KINDS = tuple(NAME)
PIN, FREE = .05, 5.0                                                     # 端点の誤差 σ [mm]: 口の中心に固定した時 / 面の上の点を指した時


def spx(q):
    """写真のクリックの誤差 σ [px]。拡大鏡で指しても、エルボの中心線の交点は目分量になるため、画像の大きさに比例させる"""
    return max(1.5, 6e-4 * max(q["w"], q["h"]))


def scene(p):
    """trace.hit / unit_edges に渡す、今の 3D の部品一覧"""
    V, _ = store.solve(p)
    U = store.unit_of(p)
    pl = U.place(V)
    return json.dumps([[i, t, V[i], matrix(pl[i]).T.ravel().tolist()] for i, t, *_ in U.parts])


def place(p, iid, V=None):
    """部品の種別・寸法・行列"""
    t, nm = store.part_type(p, iid)
    V = V or store.solve(p)[0]
    return t, V[iid], np.asarray(matrix(store.unit_of(p).place(V)[iid]), float), nm


def path_of(p, iid, V=None):
    """部品の経路（ユニット座標）"""
    _, v, M, _ = place(p, iid, V)
    return np.array(v["path"], float) @ M[:3, :3].T + M[:3, 3]


def camera_of(q):
    """同じカメラで撮った写真か（レンズのゆがみを使い回せるか）の見分け。機種名が写真に無ければ None"""
    return (q["camera"], round(q["f35"], 1), max(q["w"], q["h"]), min(q["w"], q["h"])) if q.get("camera") and q.get("f35") else None


def pose(q, pool=()):
    """ユニットの写真の姿勢を、対応点と軸に平行な縁から求める。レンズのゆがみは、この写真と、
    同じカメラの写真で求めた値 pool [(k1, σ)] を重み付きで平均し、誤差に対して十分大きい時だけ補正する"""
    from . import lens as Z, trace as T
    c = q["points"]
    a = ([a["p3"] for a in c], [a["p2"] for a in c], q["w"], q["h"], q["f"] if q.get("f_known") else None, [(a["k"], a["a"], a["b"]) for a in q.get("lines") or []], spx(q))
    if q.get("lens") == "off":
        r = T.pose(*a, k=(0, 0))
        z = dict(state="off", why="補正しない設定です")
    else:
        r = T.pose(*a, bows=q.get("bows") or ())
        z = r["lens"]
        own = [z["k1"], z["s"]] if "s" in z else None
        E = [e for e in [own, *pool] if e and e[1] < .2]
        if pool and E:
            w = np.array([1 / e[1] ** 2 for e in E])
            k1, s = float(w @ [e[0] for e in E] / w.sum()), float(w.sum() ** -.5)
            if len(E) > 1:                                               # 写真どうしで食い違う分も誤差に入れる
                s *= max(1.0, math.sqrt(float(w @ (np.array([e[0] for e in E]) - k1) ** 2) / (len(E) - 1)))
            o = dict(k1=k1, s=s, px=Z.corner((k1, 0), q["w"], q["h"]), spx=s * math.hypot(q["w"], q["h"]))
            if abs(k1) >= T.K1MIN * s and s < .03:
                r = T.pose(*a, k=(k1, 0), sk=s)
                z = o | dict(state="shared", n=len(E))
            elif z["state"] == "fit":                                    # この写真だけなら「ある」、ほかの写真と合わせると「誤差の範囲」
                r = T.pose(*a, k=(0, 0))
                z = o | dict(state="none", why=f"同じカメラの写真 {len(E)} 枚を合わせると、ゆがみは誤差の範囲です（隅で {o['px']:+.0f} ± {o['spx']:.0f} 画素）")
        z = z | dict(own=own)
    n = f"対応点 {sum(r['inl'])} 点" + (f"と縁 {len(q['lines'])} 本" if q.get("lines") else "")
    return {k: r[k] for k in ("rvec", "tvec", "f", "rms", "err", "inl", "lerr", "cov", "sf", "warn")} | dict(how=n, k=r.get("k"), lens=z)


def known_lens(p, q):
    """同じカメラの写真で分かっている、レンズのゆがみの補正係数（無ければ None）"""
    cam = camera_of(q)
    L = [x["pose"] for x in p["photos"] if x is not q and cam and camera_of(x) == cam and (x.get("pose") or {}).get("k") and x["pose"].get("lens")]
    return min(L, key=lambda o: o["lens"]["s"])["k"] if L else None


def solve_pose(p, q):
    """写真 q の向きを合わせる。同じカメラのゆがみが変わる時は、その写真も合わせ直す。戻り: 合わせ直した写真の名前"""
    cam = camera_of(q)
    same = [x for x in p["photos"] if x is not q and cam and camera_of(x) == cam and x.get("pose")]
    est = lambda L: [(x["pose"].get("lens") or {}).get("own") for x in L if x.get("lens") != "off"]
    q["pose"] = pose(q, est(same))
    out = []
    for x in same:
        if x["iid"] != UNIT or x.get("lens") == "off":
            continue
        a, b = x["pose"].get("k"), q["pose"]["k"] if q.get("lens") != "off" else x["pose"].get("k")
        if bool(a) == bool(b) and (not a or abs(a[0] - b[0]) < q["pose"]["lens"].get("s", 1)):
            continue
        try:
            x["pose"] = pose(x, est([y for y in [q, *same] if y is not x]))
        except ValueError:
            continue
        drop_photo(p, x["id"])
        out.append(x["name"])
    return out


def nums(q, n, what):
    try:
        q = [float(x) for x in q]
    except (TypeError, ValueError):
        raise ValueError(f"{what}は数値で指定してください")
    if len(q) != n or not all(math.isfinite(x) and abs(x) < 1e5 for x in q):
        raise ValueError(f"{what}が正しくありません")
    return q


def find(p, rid):
    for r in p["routes"]:
        if r["id"] == rid:
            return r
    raise KeyError("経路がありません")


def _end(e):
    if not e:
        return None
    o = dict(p=nums(e["p"], 3, "端の位置"), fix=bool(e.get("fix")), name=str(e.get("name") or "")[:80])
    if e.get("n"):
        o["n"] = nums(e["n"], 3, "面の向き")
    if e.get("dn"):
        o.update(dn=int(e["dn"]), cls=str(e.get("cls") or "")[:8])
    return o


def ends_of(p, iid):
    P = path_of(p, iid)
    return [dict(p=[round(float(c), 3) for c in P[k]], fix=True, name=t) for k, t in ((0, "今の 3D の始点"), (-1, "今の 3D の終点"))]


def edit(p, b):
    """経路の登録と入力の変更。戻り値は対象の経路の番号"""
    from .trace import FREE as AXES
    op = b.get("op")
    if op == "add":
        if len(p["routes"]) >= 200:
            raise ValueError("登録できる経路は 200 本までです")
        t, tg = b.get("type"), b.get("target") or None
        r = dict(id=uuid.uuid4().hex[:8], pts={}, start=None, end=None, axes=None, vals={}, target=tg, res=None, applied=None)
        if tg:
            t, nm = store.part_type(p, tg)
            if t in KINDS:
                r["start"], r["end"] = ends_of(p, tg)
        if t not in KINDS:
            raise ValueError("経路を復元できるのは、配管・チューブ・ケーブルです")
        r.update(type=t, name=(str(b.get("name") or "").strip() or (nm if tg else f"{NAME[t]}（写真から）{sum(x['type'] == t and not x['target'] for x in p['routes']) + 1}"))[:60])
        p["routes"].append(r)
        return r["id"]
    r = find(p, b.get("id"))
    if op == "del":
        p["routes"].remove(r)
        return None
    if op != "set":
        raise ValueError("操作が不明です")
    if "name" in b:
        r["name"] = str(b["name"]).strip()[:60] or r["name"]
    if "pts" in b:
        for fid, L in b["pts"].items():
            if not any(q["id"] == fid and q["iid"] == UNIT for q in p["photos"]):
                raise KeyError("写真がありません")
            if len(L) > 40:
                raise ValueError("1 本の経路の点は 40 点までです")
            n = max(map(len, r["pts"].values()), default=0)
            r["pts"][fid] = [nums(a, 2, "写真の点") for a in L]
            if not L:
                del r["pts"][fid]
            if max(map(len, r["pts"].values()), default=0) != n:
                r["axes"] = None                                         # 点の数が変わると、区間ごとの指定は意味を失う
    for k in ("start", "end"):
        if k in b:
            r[k] = _end(b[k])
    if "axes" in b:
        r["axes"] = [a if a in AXES else None for a in b["axes"]] if b["axes"] else None
    if "vals" in b:
        P = {x.key: x for x in REGISTRY[r["type"]].params if x.kind != "path"}
        for k, x in b["vals"].items():
            if k not in P:
                raise ValueError("不明な寸法です")
            r["vals"][k] = P[k].coerce(x)
    if set(b) & {"pts", "start", "end", "axes", "vals"}:
        r["res"] = None
    return r["id"]


def drop_photo(p, fid):
    """写真を消した時・姿勢を変えた時に、それを使った結果を消す"""
    for r in p["routes"] + p.get("mounts", []):
        if fid in r["pts"]:
            r["res"] = None


def _new_values(r):
    v = REGISTRY[r["type"]].defaults() | r["vals"]
    if r["type"] == "line":                                              # 端の継手は、つなぐ口のフランジに合わせる。分からなければ溶接
        for k, e in (("e1", r["start"]), ("e2", r["end"])):
            if k not in r["vals"]:
                v[k] = e["cls"] if e and e.get("cls") and e.get("dn") == v["dn"] else "溶接"
    return v


def od_of(t, v):
    return PIPE[v["dn"]][0] if t == "line" else v["od"]


def gap(A, B, n=400):
    """2 本の折れ線の離れ（互いに最も近い点までの距離の最大）[mm]"""
    def smp(P):
        P = np.asarray(P, float)
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        t = np.linspace(0, s[-1], n)
        return np.c_[[np.interp(t, s, P[:, k]) for k in range(3)]].T

    def far(Q, P):
        P = np.asarray(P, float)
        d = np.full(len(Q), np.inf)
        for a, b in zip(P, P[1:]):
            u = b - a
            t = np.clip((Q - a) @ u / max(u @ u, 1e-9), 0, 1)
            d = np.minimum(d, np.linalg.norm(Q - a - t[:, None] * u, axis=1))
        return float(d.max())
    return max(far(smp(A), B), far(smp(B), A))


def _turn(cam, uv, st, en):
    """なぞった向きが、始点・終点と逆なら True"""
    a, b = cam.und(uv[0]), cam.und(uv[-1])
    d = lambda e, q: float(np.linalg.norm(cam.px([e["p"]])[0][0] - q))
    f = g = 0.0
    if st:
        f, g = f + d(st, a), g + d(st, b)
    if en:
        f, g = f + d(en, b), g + d(en, a)
    return g < .5 * f


def job(p, r):
    """solve に渡す入力をまとめる（別プロセスで計算するため、project から必要な分だけ取り出す）"""
    ph = {q["id"]: q for q in p["photos"]}
    use = [(f, L) for f, L in r["pts"].items() if L and f in ph and ph[f].get("pose")]
    if not use:
        raise ValueError("向きを合わせた写真の上で、経路の折れ点を順にクリックしてください")
    V, _ = store.solve(p)
    pl = store.unit_of(p).place(V)
    X = np.array([q[0] for q in pl.values()] + [q for i, t, *_ in store.unit_of(p).parts if t in KINDS for q in path_of(p, i, V)], float)
    m = np.ptp(X, axis=0).max() * .15
    return dict(views=[dict(fid=f, pts=L, pose=ph[f]["pose"], w=ph[f]["w"], h=ph[f]["h"], s=spx(ph[f])) for f, L in use], start=r["start"], end=r["end"], axes=r["axes"], type=r["type"], vals=_vals(p, r, V),
                box=[(X.min(0) - m).tolist(), (X.max(0) + m).tolist()], target=path_of(p, r["target"], V).tolist() if r["target"] else None)


def _vals(p, r, V):
    return dict(V[r["target"]]) if r["target"] else _new_values(r)


def solve(o):
    """経路を計算し、部品として成り立つ形に整える"""
    from . import trace as T
    cams = [T.Cam.of(dict(pose=v["pose"], w=v["w"], h=v["h"])) for v in o["views"]]
    st, en = o["start"], o["end"]
    V = [dict(cam=c, pts=v["pts"][::-1] if len(v["pts"]) > 1 and (st or en) and _turn(c, v["pts"], st, en) else v["pts"], s=v["s"]) for c, v in zip(cams, o["views"])]
    if len(V[0]["pts"]) < 2:
        raise ValueError("経路は 2 点以上必要です。始点から終点まで、折れ点を順にクリックしてください")
    e = lambda q: q and dict(p=q["p"], n=q.get("n"), s=PIN if q["fix"] else FREE)
    r = T.solve(V, e(st), e(en), o["axes"], box=o["box"])
    t, v = o["type"], dict(o["vals"])
    P, warn, note, chg = r["path"], list(r["warn"]), [], {}
    if t == "line":
        q = T.elbows(P, v["dn"], v["e1"], v["e2"], max(r["s95"]), (bool(st), bool(en)))
        if q["err"]:
            err = q["err"]
        else:
            err, P, note = None, q["path"], q["note"]
            chg = {k: q[k] for k in ("el", "e1", "e2") if q[k] != v[k]}
            if v["el"][0] == "曲" and "el" in chg:                       # 曲げ管は、入るならそのまま使う
                try:
                    REGISTRY[t].clean({**v, **{k: x for k, x in chg.items() if k != "el"}, "path": P})
                    chg.pop("el")
                except ValueError:
                    pass
    else:
        P, err = [[round(c, 1) + 0.0 for c in x] for x in P], None
        try:
            REGISTRY[t].clean({**v, "path": P})
        except ValueError as x:
            err = str(x)
    if max(r["s95"]) > 40:
        warn.append(f"折れ点の位置の幅が ±{max(r['s95']):.0f} mm と大きめです。始点と終点を 3D で指定するか、向きの違う写真を加えると小さくなります")
    od = od_of(t, v)
    L = float(np.linalg.norm(np.diff(np.array(P), axis=0), axis=1).sum())
    seg = [dict(a=a, ja=T.JA[a], len=float(math.dist(r["P"][i], r["P"][i + 1])), why=q.get("why") or "", alt=[dict(a=c["a"], ja=T.JA[c["a"]], p=c["p"]) for c in q["c"][:4]]) for i, (a, q) in enumerate(zip(r["lab"], r["alt"]))]
    return dict(P=r["P"], s95=r["s95"], seg=seg, rms=r["rms"], angle=r.get("angle"), how=r["how"], close=r.get("close"), warn=warn, note=note, err=err, path=P, chg=chg, od=od, len=L,
                over={x["fid"]: T.outline(c, P, od / 2) for x, c in zip(o["views"], cams)}, gap=gap(P, o["target"]) if o["target"] else None, n=len(V))


def apply(p, r):
    """組立に反映する。戻り値は (履歴に残す名前, 部品番号)"""
    s = r["res"]
    if not s:
        raise ValueError("先に経路を計算してください")
    if s["err"]:
        raise ValueError(f"この経路は部品として成り立ちません。{s['err']}")
    det = f"写真 {s['n']} 枚からの経路復元（95% の幅 ±{max(s['s95']):.0f} mm）"
    sg = max(s["s95"]) / 2
    if not r["target"]:
        old = r["applied"] if any(q["iid"] == r["applied"] for q in p["extra"]) else None
        v = _new_values(r) | s["chg"] | dict(path=s["path"])
        if old:                                                          # 前に反映した部品を置き換える
            place_ = next(q for q in p["extra"] if q["iid"] == old)
            place_["place"] = store.to_place(p, {})
            C = {x.key: x for x in REGISTRY[r["type"]].params}
            p["values"][old] = {k: C[k].coerce(x) for k, x in v.items()}
            p["meta"].setdefault(old, {})["path"] = dict(src="photo", sigma=sg, detail=det)
            return f"{r['name']} の経路を写真から更新", old
        lb, i = store.edit_parts(p, dict(op="add", type=r["type"], name=r["name"], values=v, src="photo", sigma=dict(path=sg), detail=det, place={}))
        for k in v:
            if k != "path":                                              # 太さなどは人が選んだ値
                p["meta"][i][k] = dict(src="manual" if k in r["vals"] else "assumed", sigma=None, detail="")
        r["applied"] = i
        return lb, i
    i = r["target"]
    t, v, M, nm = place(p, i)
    P = (np.array(s["path"], float) - M[:3, 3]) @ M[:3, :3]
    new = dict(path=[[round(float(c), 1) + 0.0 for c in q] for q in P]) | s["chg"]
    C = {x.key: x for x in REGISTRY[t].params}
    ln = store.solve(p)[1].get(i, [])
    for k, x in new.items():
        if k in ln and k not in p["unlocked"].setdefault(i, []):
            p["unlocked"][i].append(k)
        p["values"].setdefault(i, {})[k] = C[k].coerce(x)
        p["meta"].setdefault(i, {})[k] = dict(src="photo", sigma=sg if k == "path" else None, detail=det)
    r["applied"] = i
    return f"{nm} の経路を写真から変更", i


def measure(p, r, q, a, b):
    """管の両縁の 2 点から外径を求める。どの区間かは、2 点の中央に最も近い区間とする"""
    from . import trace as T
    s = r["res"]
    if not s or not q.get("pose"):
        raise ValueError("太さは、経路を計算した後に測れます")
    cam = T.Cam.of(q)
    P = np.array(s["path"], float)
    uv, z = cam.px(P)
    m = (cam.und(a) + cam.und(b)) / 2
    d = np.where((z[1:] > 1) & (z[:-1] > 1), T._seg_dist(m, uv), np.inf)
    k = int(d.argmin())
    if not np.isfinite(d[k]) or d[k] > max(.6 * math.dist(a, b), 6 * spx(q)):
        raise ValueError("経路から離れています。復元した管の上で、両側の縁を 1 点ずつクリックしてください")
    od, sg = T.od_from_edges(cam, a, b, P[k], P[k + 1], np.eye(3) * (max(s["s95"]) / 2) ** 2, spx(q))
    L, key = T.nominal(r["type"], od, sg)
    return dict(od=od, s=2 * sg, seg=k, key=key, cand=[dict(v=x["v"], od=x["od"], p=x["p"]) for x in L])
