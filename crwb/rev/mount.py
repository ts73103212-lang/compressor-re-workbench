"""写真の上で指した位置から、弁・計器の取付位置を求めて、組立に部品として反映する。計算の部品は trace.py（locate・hit・anchor）。

取付け方は 3 通り: line=既にある配管の途中、port=ノズルやフランジの口、face=機器や架台の面。どれも「既にある 3D の線・口・面の上」という条件を使うので、写真 1 枚でも位置が決まる。
free=3D に無い物の上で、向きの違う写真 2 枚の交点から求める。指した位置は mounts に置く（経路の routes と同じく、設計ではなく資料の扱い）"""
from __future__ import annotations
import json, math, uuid
import numpy as np
from .. import store
from ..core import REGISTRY
from ..parts.unit import matrix
from ..standards import PIPE, flange
from . import unitphoto as W

INLINE = ("valve", "bellows")                                            # 配管の途中に入る（フランジ 2 面）
TAP = ("gauge", "thermo")                                                # 管や胴に立てる
FLANGED = (*INLINE, "relief")                                            # 口のフランジに付けられる
KINDS = (*INLINE, *TAP, "relief", "transmitter", "jbox", "solenoid", "generic")
MODES = ("line", "port", "face", "free")
DIRS = {f"{s}{a}": np.eye(3)[k] * (1 if s == "+" else -1) for k, a in enumerate("xyz") for s in "+-"}


def click_px(q, t):
    """指す位置の誤差 σ [px]。弁箱の中心や付け根は目分量なので、折れ点の 2〜3 倍とみる"""
    return W.spx(q) * (3 if t in INLINE else 2)


def find(p, k):
    for m in p["mounts"]:
        if m["id"] == k:
            return m
    raise KeyError("取付位置がありません")


def edit(p, b):
    """取付位置の登録・入力の変更・削除"""
    op = b.get("op")
    if op == "add":
        if len(p["mounts"]) >= 200:
            raise ValueError("登録できる取付位置は 200 個までです")
        t = b.get("type")
        if t not in KINDS:
            raise ValueError("写真から取付位置を求められるのは、弁・継手・計器・電気品です")
        n = str(b.get("name") or "").strip() or f"{REGISTRY[t].name}（写真から）{sum(m['type'] == t for m in p['mounts']) + 1}"
        m = dict(id=uuid.uuid4().hex[:8], type=t, name=n[:60], pts={}, mode=None, dir=None, cut=True, vals={}, res=None, applied=None)
        p["mounts"].append(m)
        return m["id"]
    m = find(p, b.get("id"))
    if op == "del":
        p["mounts"].remove(m)
        return None
    if op != "set":
        raise ValueError("操作が不明です")
    if "name" in b:
        m["name"] = str(b["name"]).strip()[:60] or m["name"]
    for f, q in (b.get("pts") or {}).items():
        if not any(x["id"] == f and x["iid"] == W.UNIT for x in p["photos"]):
            raise KeyError("写真がありません")
        if q:
            m["pts"][f] = W.nums(q, 2, "写真の点")
        else:
            m["pts"].pop(f, None)
    if "mode" in b:
        m["mode"] = b["mode"] if b["mode"] in MODES else None
    if "dir" in b:
        m["dir"] = b["dir"] if b["dir"] in DIRS else None
    if "cut" in b:
        m["cut"] = bool(b["cut"])
    P = {x.key: x for x in REGISTRY[m["type"]].params}
    for k, x in (b.get("vals") or {}).items():
        if k not in P:
            raise ValueError("不明な寸法です")
        m["vals"][k] = P[k].coerce(x)
    if set(b) & {"pts", "mode", "dir", "vals"}:
        m["res"] = None
    return m["id"]


def job(p, m):
    """solve に渡す入力（別プロセスで計算するため、必要な分だけ取り出す）"""
    ph = {q["id"]: q for q in p["photos"]}
    use = [f for f in m["pts"] if f in ph and ph[f].get("pose")]
    if not use:
        raise ValueError("向きを合わせた写真の上で、取付位置をクリックしてください")
    if any(e["iid"] == m["applied"] for e in p["extra"]):
        raise ValueError("この部品は反映済みです。求め直す時は「元に戻す」か部品を外してからにしてください")
    V, _ = store.solve(p)
    L = {i: dict(path=W.path_of(p, i, V).tolist(), name=nm, sig=(p["meta"].get(i, {}).get("path") or {}).get("sigma") or 0, **{k: V[i][k] for k in ("dn", "sch", "e1", "e2", "el")}) for i, t, nm, *_ in store.unit_of(p).parts if t == "line"}
    return dict(js=W.scene(p), lines=L, names={i: nm for i, _, nm, *_ in store.unit_of(p).parts},
                views=[dict(fid=f, p=m["pts"][f], pose=ph[f]["pose"], w=ph[f]["w"], h=ph[f]["h"], s=click_px(ph[f], m["type"])) for f in use], type=m["type"], vals=m["vals"], mode=m["mode"], dir=m["dir"])


def _on_pipe(c, u, L, near, spx):
    """画素 u（ゆがみの無い画素）に写っている配管の区間。見えている物のうち最も手前の (部品, 区間, 奥行き) か None"""
    best = None
    for i, q in L.items():
        P, r = np.array(q["path"]), PIPE[q["dn"]][0] / 2
        uv, z = c.px(P)
        for k in range(len(P) - 1):
            if min(z[k], z[k + 1]) < 10:
                continue
            d = uv[k + 1] - uv[k]
            t = float(np.clip((u - uv[k]) @ d / max(d @ d, 1e-9), 0, 1))
            zz = 1 / ((1 - t) / z[k] + t / z[k + 1])
            if np.linalg.norm(uv[k] + t * d - u) < 1.1 * r * c.f / zz + 2 * spx and zz < near + 2 * r and (best is None or zz < best[2]):
                best = i, k, zz
    return best


def _side(u):
    """向き u に直交する軸の向き（上向きを先に）"""
    f = lambda d: (d - (d @ u) * u) / np.linalg.norm(d - (d @ u) * u)
    return [(k, f(d)) for k, d in sorted(((k, d) for k, d in DIRS.items() if abs(d @ u) < .5), key=lambda q: -q[1][2])]


def _room(q, k):
    """配管 q の区間 k: 始点、向き、曲がりとフランジを除いた直線部の範囲（始点からの距離）"""
    from ..parts.piping import Line
    P = np.array(q["path"], float)
    L = float(np.linalg.norm(P[k + 1] - P[k]))
    u = (P[k + 1] - P[k]) / L
    lo, hi = 0.0, L
    for g in Line.seg(dict(path=q["path"], el=q["el"], dn=q["dn"]))[0]:
        if g[0] == "L":
            a, b = (np.asarray(g[j], float) - P[k] for j in (1, 2))
            if all(np.linalg.norm(e - (e @ u) * u) < .5 for e in (a, b)) and -1 < a @ u < b @ u < L + 1:
                lo, hi = max(float(a @ u), 0), min(float(b @ u), L)
    if k == 0 and q["e1"] != "溶接":
        lo += flange(q["dn"], q["e1"])[4]
    if k == len(P) - 2 and q["e2"] != "溶接":
        hi -= flange(q["dn"], q["e2"])[4]
    return P[k], u, lo, hi


def _values(t, vals, **kw):
    """部品の寸法。kw は取り付ける管・口に合わせる値（選べる値に無ければ初期値のまま）"""
    C = REGISTRY[t]
    v = C.defaults()
    for x in C.params:
        if kw.get(x.key) is not None and (x.kind != "choice" or kw[x.key] in x.choices):
            v[x.key] = x.coerce(kw[x.key])
    return C.clean(v | vals)


def _keep(X, w, u, lo, hi, s95, warn, note, why):
    """直線部からはみ出した位置を、誤差の範囲なら直線部に戻す"""
    if lo > hi:
        raise ValueError(f"直線部の長さが足りません（{why}）。寸法か取付け方を確かめてください")
    g = min(max(w, lo), hi) - w
    if abs(g) > max(s95, 15):
        warn.append(f"指した位置は直線部から {abs(g):.0f} mm はみ出します（{why}）。直線部の端に寄せたので、位置を確かめてください")
    elif abs(g) > 1:
        note.append(f"直線部に入るように {abs(g):.0f} mm ずらしました")
    return X + u * g, w + g


def solve(o):
    """取付位置を計算する。戻り: 置く位置と向き、95% の幅、選んだ取付け方、注意"""
    from . import trace as T
    t, V, s = o["type"], o["views"], max(v["s"] for v in o["views"])
    cams = [T.Cam.of(v) for v in V]
    uv = [np.array(v["p"], float) for v in V]
    warn, note, H, tail, px = [], [], [], None, [0.0]
    eye = np.mean([c.C for c in cams], axis=0)
    face = lambda z, X: max((d for _, d in _side(z)), key=lambda d: d @ (eye - X))      # 文字板は、撮影した側に最も近い軸の向き
    for c, q in zip(cams, uv):
        try:
            H.append(T.hit(o["js"], c, q))
        except ValueError:
            H.append(None)
    pipe = [_on_pipe(c, c.und(q), o["lines"], float((c.R @ np.array(h["p"]) + c.t)[2]) if h else np.inf, s) for c, q, h in zip(cams, uv, H)]
    mode, port = o["mode"], None
    if t in FLANGED and mode in (None, "port"):
        P = {i: (ty, v, np.array(M).reshape(4, 4).T) for i, ty, v, M in json.loads(o["js"])}
        for c, q, h in zip(cams, uv, H):
            if h and not port and P[h["iid"]][0] not in ("tubing", "cable", "support", "boltset", "studs"):
                L = [a for a in T.anchor(*P[h["iid"]], h["p"]) if a["dn"] and a["cls"] in T.CLS and (c.C - a["p"]) @ np.array(a["n"]) > 0]     # こちらを向いた口だけ
                if L:
                    port = L[0] | dict(iid=h["iid"], px=float(np.linalg.norm(c.px([L[0]["p"]])[0][0] - c.und(q))))
                    if mode is None and np.dot(h["n"], L[0]["n"]) < .9:   # 口の面そのものを指した時だけ、自動で口とみなす
                        port = None
    if mode is None:
        mode = "line" if t in INLINE + TAP and any(pipe) and not port else "port" if port else "face"
    if mode == "line":
        k = next((q for q in pipe if q), None)
        if t not in INLINE + TAP:
            raise ValueError(f"{REGISTRY[t].name}は、配管の途中ではなく口か面に取り付けます")
        if k is None:
            raise ValueError("指した位置に、3D の配管がありません。先に配管の経路を直すか、ほかの取付け方を選んでください")
        if any(q and q[:2] != k[:2] for q in pipe):
            warn.append("写真によって、違う配管か違う区間の上を指しています。同じ場所か確かめてください")
        on, seg, _ = k
        L = o["lines"][on]
        a, u, lo, hi = _room(L, seg)
        od, sides = PIPE[L["dn"]][0], _side(u)
        if t in TAP:
            v = _values(t, o["vals"], L=round(max(od / 2 + REGISTRY[t].defaults()["boss"], 40)) if t == "thermo" else None)
            E = []
            for key, d in sides:                                         # 表面の線（中心線を d 方向に半径だけずらした線）のうち、写真と最も合う向き
                r = T.locate(cams, uv, a + d * od / 2, u, s, False)
                back = np.mean([d @ (c.C - a) / np.linalg.norm(c.C - a) for c in cams]) < -.5            # 管の裏側で見えない
                E.append((float(np.sqrt(np.mean(np.square(r[3])))) / s + 4 * back + (0 if key == "+z" else .5), key, d))
            E.sort(key=lambda q: q[0])
            if not o["dir"] and len(E) > 1 and E[1][0] - E[0][0] < 1.5:
                warn.append(f"取付けの向きが写真から 1 つに決まりません（{E[0][1].upper()} か {E[1][1].upper()}）。違う時は選び直してください")
            z, dirs = next((q for q in E if q[1] == o["dir"]), E[0])[2], [q[1] for q in E]
            X, s95, _, px = T.locate(cams, uv, a + z * od / 2, u, s)
            X, w = _keep(X, float((X - a) @ u), u, lo + 25, hi - 25, s95, warn, note, "曲がりやフランジにかかります")
            pos, x = X + z * v["boss"], face(z, X)
        else:
            v = _values(t, o["vals"], dn=L["dn"], cls=next((L[e] for e in ("e1", "e2") if L[e] != "溶接"), None))
            ff, ft = REGISTRY[t].ff(v) if t == "valve" else v["L"], flange(v["dn"], v["cls"])[4]
            X, s95, _, px = T.locate(cams, uv, a, u, s)
            X, w = _keep(X, float((X - a) @ u), u, lo + ff / 2 + ft, hi - ff / 2 - ft, s95, warn, note, f"面間 {ff:.0f} mm とフランジが入りません")
            z, pos, dirs, x = u, X - u * ff / 2, [q[0] for q in sides], dict(sides).get(o["dir"], sides[0][1])
            tail = dict(iid=on, seg=seg, a=w - ff / 2, b=w + ff / 2, cls=v["cls"])
            if v["dn"] != L["dn"]:
                warn.append(f"配管は {L['dn']}A ですが、部品は {v['dn']}A です")
        s95 = math.hypot(s95, 2 * L["sig"])                              # 配管の経路も写真から求めた物なら、その誤差も入れる
        how = f"「{L['name']}」の区間 {seg + 1}→{seg + 2}、始点側の折れ点から {w:.0f} mm"
    elif mode == "port":
        if t not in FLANGED or not port:
            raise ValueError("指した位置の近くに、こちらを向いたフランジの口がありません。口の面をクリックするか、ほかの取付け方を選んでください")
        v, on = _values(t, o["vals"], dn=port["dn"], cls=port["cls"]), port["iid"]
        z, X, pos, px, s95 = np.array(port["n"]), np.array(port["p"]), np.array(port["p"]), [port["px"]], 2 * W.PIN
        dirs, x = [q[0] for q in _side(z)], dict(_side(z)).get(o["dir"], _side(z)[0][1])
        how = f"「{o['names'][on]}」の口（{port['dn']}A {port['cls']}）の中心"
        note.append("3D にある口の中心に合わせました。位置の誤差は、その機器の 3D の寸法の誤差と同じです")
    else:
        if mode == "free":
            if len(cams) < 2:
                raise ValueError("「写真 2 枚の交点」で求めるには、向きの違う写真 2 枚以上で同じ場所を指してください")
            X, s95, _, px = T.locate(cams, uv, np.zeros(3), np.eye(3), s)
            n, on, how = DIRS["+z"], None, "3D の面を使わず、写真どうしの交点"
        else:
            h = next((h for h in H if h), None)
            if not h:
                raise ValueError("指した位置に部品の表面がありません。3D に無い物の上なら、向きの違う写真 2 枚で指して「写真 2 枚の交点」を選んでください")
            n, on = np.array(h["n"]), h["iid"]
            k = max(DIRS, key=lambda k: DIRS[k] @ n)
            n = DIRS[k] if DIRS[k] @ n > math.cos(math.radians(6)) else n     # 曲面は平らな小片で近似しているので、軸に近い面は軸に合わせる
            X, s95, _, px = T.locate(cams, uv, h["p"], np.linalg.svd(n[None])[2][1:].T, s)
            how = f"「{o['names'][on]}」の面の上"
            if any(q and q["iid"] != on for q in H):
                warn.append("写真によって、違う部品の面を指しています。同じ場所か確かめてください")
        z, dirs, v = DIRS.get(o["dir"], n), list(DIRS), _values(t, o["vals"])
        pos, x = X + z * v["boss"] if t in TAP else X, None
        if t == "jbox":                                                  # 壁に付く物: 上向きに立て、背面を壁に向ける
            if abs(z[2]) > .5:
                warn.append("上か下を向いた面です。箱の正面の向きを選んでください")
                z = DIRS["-y"]
            z, x = DIRS["+z"], np.cross(-z, DIRS["+z"])
        elif t in ("transmitter", "generic"):
            z = DIRS["+z"]
        x = face(z, X) if t == "gauge" else store._x0(z) if x is None else x / np.linalg.norm(x)
    if len(cams) > 1 and max(px) > 3 * s:
        warn.append(f"写真どうしで {max(px):.0f} 画素ずれています。同じ場所を指しているか、3D と実物の形が違わないか確かめてください")
    if s95 > 40:
        warn.append(f"位置の幅が ±{s95:.0f} mm と大きめです。向きの違う写真でも同じ場所を指すと小さくなります")
    over = {}
    for q, c in zip(V, cams):                                            # 写真に重ねる印: 求めた位置と、立ち上がる向き
        g, d = c.px([X, X + (x if t in INLINE else z) * 150])
        over[q["fid"]] = c.raw(g).ravel().tolist() if (d > 1).all() else None
    f = lambda q: [float(a) + 0.0 for a in q]
    return dict(mode=mode, on=on, how=how, p=f(pos), c=f(X), z=f(z), x=f(x), s95=float(s95), px=px, dirs=dirs, vals=v, tail=tail, warn=warn, note=note, n=len(V), over=over, at=matrix((pos, z, x)).T.ravel().tolist())


def apply(p, m):
    """組立に反映する。戻り値は (履歴に残す名前, 部品番号)"""
    s = m["res"]
    if not s:
        raise ValueError("先に取付位置を計算してください")
    if any(e["iid"] == m["applied"] for e in p["extra"]):
        raise ValueError("この部品は反映済みです")
    on = s["on"] if s["on"] and s["on"] not in store.unit_of(p).extra else ""
    lb, i = store.edit_parts(p, dict(op="add", type=m["type"], name=m["name"], values=s["vals"], src="assumed", place=dict(p=s["p"], z=s["z"], rot=store.rot_of(s["z"], s["x"]), on=on)))
    for k in s["vals"]:
        if k in m["vals"]:
            p["meta"][i][k] = dict(src="manual", sigma=None, detail="")
        elif s["mode"] in ("line", "port") and k in ("dn", "cls"):
            p["meta"][i][k] = dict(src="linked", sigma=None, detail="取り付ける配管・口に合わせた")
    next(e for e in p["extra"] if e["iid"] == i)["src"] = dict(src="photo", sigma=s["s95"] / 2, detail=f"写真 {s['n']} 枚からの取付位置（{s['how']}。95% の幅 ±{s['s95']:.0f} mm）")
    m["applied"] = i
    if s["tail"] and m["cut"]:
        _cut(p, m, s["tail"])
    return lb, i


def _cut(p, m, c):
    """弁・継手の面間の分だけ配管を切り、先の側を新しい配管にする"""
    i = c["iid"]
    t, v, M, nm = W.place(p, i)
    P = [list(map(float, q)) for q in v["path"]]                         # 部品座標（切る位置は区間の始点からの距離なので、座標系によらない）
    a, b = np.array(P[c["seg"]]), np.array(P[c["seg"] + 1])
    u = (b - a) / np.linalg.norm(b - a)
    r = lambda q: [round(float(k), 2) + 0.0 for k in q]
    A, B = [*P[:c["seg"] + 1], r(a + u * c["a"])], [r(a + u * c["b"]), *P[c["seg"] + 1:]]
    try:
        for q in ({"path": A, "e2": c["cls"]}, {"path": B, "e1": c["cls"]}):
            REGISTRY[t].clean({**v, **q})
    except ValueError as e:
        raise ValueError(f"「{nm}」を {m['name']} の所で切ると部品として成り立ちません（{e}）。「配管を切る」を外すか、位置を変えてください")
    V, ln = store.solve(p)
    _, z, x = store.unit_of(p).place(V)[i]
    _, j = store.edit_parts(p, dict(op="add", type=t, name=f"{nm[:50]}（{REGISTRY[m['type']].name}の先）", src="assumed", values={**v, "path": B, "e1": c["cls"]}, place=dict(p=M[:3, 3].tolist(), z=list(z), rot=store.rot_of(z, x))))
    p["meta"][j] |= {k: dict(q) for k, q in p["meta"].get(i, {}).items() if q}      # 寸法の根拠は元の配管から引き継ぐ
    for k, y in (("path", A), ("e2", c["cls"])):
        if k in ln.get(i, []) and k not in p["unlocked"].setdefault(i, []):
            p["unlocked"][i].append(k)
        p["values"].setdefault(i, {})[k] = y
    p["meta"].setdefault(i, {})["e2"] = p["meta"][j]["e1"] = dict(src="linked", sigma=None, detail=f"{m['name']} のフランジに合わせた")
