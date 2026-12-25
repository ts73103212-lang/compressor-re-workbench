"""利用者が「＋ 部品を追加」で置いた物を、配置検討で動かすための計算。
機器を動かすと、口でつながった弁・ガスケットなどは形を変えずに付いて行き、自由経路の配管は両端の口に合わせて引き直す。
結果は配置案の fo（{iid: {place, path}}、ユニット座標）に入れ、採用する時に部品の位置と経路へ書き込む"""
from __future__ import annotations
import copy
import numpy as np
from ..core import REGISTRY
from ..parts.unit import _solve, get_unit, make_ref, matrix, pivot, shift
from . import network, route

NEVER = ("base",)                                                        # 動かす対象にしない物
ID = ((0.0, 0.0, 0.0), (0, 0, 1), (1, 0, 0))


def path_type(t):
    return any(q.kind == "path" for q in REGISTRY[t].params)


def movable(extra):
    """つかんで動かせる追加部品 [(iid, 種別, 名称, 主な機器か)]。経路で決まる物（配管・ケーブル・手すり）は除く"""
    return [(e["iid"], e["type"], e["name"], not REGISTRY[e["type"]].acc and e["type"] != "pipe") for e in extra if not path_type(e["type"]) and e["type"] not in NEVER]


def before(p):
    """検証で比べる元の設計。追加した機器と、配置検討で動かした部品は「動いた物」として重なりを調べるため、除いておく"""
    main = {q[0] for q in movable(p["extra"]) if q[3]}
    return dict(p, extra=[e for e in p["extra"] if e["iid"] not in main and not e.get("lay")])


def solved(p, lay, extra=None):
    U = get_unit(make_ref(p["unit"], p["extra"] if extra is None else extra, p["off"], {k: v for k, v in (lay or {}).items() if k in ("mv", "rt", "sp", "fo")}))
    V, _ = _solve(U, p["values"], p["unlocked"])
    V = {i: REGISTRY[t].clean(V[i]) for i, t, *_ in U.parts}
    return U, V, U.place(V)


def _same(T):
    return np.allclose(T, np.eye(4), atol=[[1e-5] * 3 + [.05]] * 4)


def _turn(a, b):
    """向き a を b に向ける最小の回転"""
    c, v = float(a @ b), np.cross(a, b)
    if c > 1 - 1e-9:
        return np.eye(3)
    if c < -1 + 1e-9:
        k = np.cross(a, (0, 0, 1.0) if abs(a[2]) < .9 else (1.0, 0, 0))
        k /= np.linalg.norm(k)
        return 2 * np.outer(k, k) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def _apply(T, p):
    return np.asarray(p, float) @ T[:3, :3].T + T[:3, 3]


class Links:
    """今の設計での、追加部品のつながり"""

    def __init__(s, p):
        s.p = p
        s.U, s.V, s.pl = solved(p, p.get("layout"))
        s.net = network.build(s.U, s.V, s.pl, p.get("materials"))
        s.ex = {e["iid"]: e for e in p["extra"]}
        s.ty = s.net.types
        s.line = [i for i in s.ex if s.ty[i] == "line"]

    def rigid(s, i):
        """つながった相手に付いて行く付属品か（取付先を決めた物は、取付先に付いて行く）"""
        return i in s.ex and s.ty[i] != "line" and (REGISTRY[s.ty[i]].acc or s.ty[i] == "pipe") and not s.ex[i]["place"].get("on")

    def spread(s, T, own):
        """動いた部品の行列 T {iid: 4×4} を、つながった付属品へ広げる。own: 自分で動かした物。
        T は変化のある物だけ。戻り: 付いて行く部品 {iid: 行列}、つなぎ目が外れる組 [(a, b)]"""
        out, q = {}, list(T)
        while q:
            i = q.pop(0)
            for n in s.net.of(i):
                j = n.mate and n.mate[0]
                if j and s.rigid(j) and j not in own and j not in out and j not in T:
                    out[j] = s.at(T | out, n)
                    q.append(j)
        for i in s.ex:                                                   # 口の無いボルトは、同じ面にあるガスケットに付いて行く
            if s.ty[i] in ("boltset", "studs") and i not in out and i not in own and s.rigid(i):
                for j in s.ty:
                    if s.ty[j] == "gasket" and j in (T | out) and np.linalg.norm(np.subtract(s.pl[i][0], s.pl[j][0])) < 2:
                        out[i] = (T | out)[j]
                        break
        A, bad, flex = T | out, [], set(s.line)                          # 間に自由経路の配管が無く、動き方が違う組
        for i in s.ex:
            for n in s.net.of(i) if i not in flex else ():
                j = n.mate and n.mate[0]
                if j and j not in flex and not (j in s.ex and j > i) and not _near(s.at(A, n), s.at(A, s.net.nodes[n.mate]), n.p):
                    bad.append((j, i))
        return out, bad

    def at(s, T, n):
        """口 n の動き。経路で決まる物は、口の位置と向きから求めた行列を T[(iid, 口)] で受け取る"""
        return T.get(n.id, T.get(n.iid, np.eye(4)))

    def group(s, i):
        """機器 i と一緒に動く付属品（動かしている間の表示用）"""
        M = np.eye(4)
        M[:3, 3] = 10, 10, 0
        return list(s.spread({i: M}, {i})[0])


def _near(A, B, p):
    return np.linalg.norm(_apply(A, p) - _apply(B, p)) < .5 and np.allclose(A[:3, :3], B[:3, :3], atol=1e-3)


def follow(p, lay, space=True):
    """配置案 lay で、追加部品をどこに置くか。戻り: (fo, 引き直しの記録)"""
    if not p["extra"]:
        return {}, []
    A = Links(p)
    U, V, pl = solved(p, {k: v for k, v in lay.items() if k != "fo"})
    P1 = {n.id: n for n in network.ports(U, V, pl)[0]}
    T = {}
    for i in pl:
        if i not in A.pl:
            continue
        if A.ty.get(i) in ("line", "pipe") and i not in A.ex:            # 標準の配管は、引き直すと口ごとに動き方が違う
            for n in A.net.of(i):
                m = P1.get(n.id)
                if m is not None and (np.linalg.norm(m.p - n.p) > .05 or m.d @ n.d < 1 - 1e-6):
                    M = np.eye(4)
                    M[:3, :3] = _turn(n.d, m.d)
                    M[:3, 3] = m.p - M[:3, :3] @ n.p
                    T[n.id] = M
                    T.setdefault(i, np.eye(4))
        else:
            M = matrix(pl[i]) @ np.linalg.inv(matrix(A.pl[i]))
            if not _same(M):
                T[i] = M
    fx = {i: q for i, q in (lay.get("fx") or {}).items() if i in A.line}
    if not T and not fx:
        log = []
        _sup(p, lay, {}, A.net.names, log)
        return {}, log
    own = {i for i in lay["mv"] if i in A.ex}
    F, bad = A.spread(T, own)
    nm, fo, log = A.net.names, {}, []
    for a, b in bad:
        log.append(dict(iid=b, name=nm[b], why=f"「{nm[a]}」と動き方が違うため、つなぎ目が外れます。間に配管（自由経路）を入れると、引き直せます", gap=None, ok=False))
    for i, M in F.items():
        fo[i] = dict(place=_frame(M @ matrix(A.pl[i])))
    T |= F
    todo = []
    for i in A.line:
        E = {n.port.key: n for n in A.net.of(i)}
        P = _apply(matrix(A.pl[i]), V[i]["path"])
        S = T.get(i, np.eye(4))
        M = [A.at(T, A.net.nodes[E[k].mate]) if E[k].mate else None for k in "12"]
        if i not in fx and all(m is None or _same(m) for m in M) and _same(S):
            continue
        if sum(m is None for m in M) == 1:                               # 片端だけつながる配管は、つながった側と一緒に動く
            M = [m if m is not None else next(q for q in M if q is not None) for m in M]
        M = [S if m is None else m for m in M]
        d = [_apply(m, -E[k].d) - _apply(m, (0, 0, 0)) for k, m in zip("12", M)]
        Q = _apply(M[0], P) if _near(M[0], M[1], P[0]) else _apply(S, P)
        a, b = _apply(M[0], P[0]), _apply(M[1], P[-1])
        todo.append((i, [a, *Q[1:-1], b], int(V[i]["dn"]), (V[i]["e1"], V[i]["e2"]), d, _near(M[0], M[1], P[0]) and _near(M[0], M[1], P[-1])))
    if not todo:
        _sup(p, lay, fo, nm, log)
        return fo, log
    U, V, pl = solved(p, dict(lay, fo=fo))
    sp = route.Space(U, V, pl) if space else None
    if sp:
        for i, (P, dn, *_) in route.lines_of(U, V).items():
            sp.add(P, dn, i)
        for i in A.line:
            if i not in [q[0] for q in todo]:
                sp.add(_apply(matrix(pl[i]), V[i]["path"]), V[i]["dn"], i)
    for i, P, dn, e, d, rig in sorted(todo, key=lambda q: -q[2]):
        skip = tuple(route.stub(dn, q) * .8 for q in e)
        clear = lambda q: sp.clear(q, dn, skip) if sp else 1e3
        if i in fx:
            Q = route.tidy(route.heal([P[0], *fx[i], P[-1]], d))
            w = route.fault(Q, dn, e, d)
            if not w:
                g = clear(Q)
                lay["fx"][i] = _pts(Q[1:-1])
                log.append(dict(iid=i, name=nm[i], why="決めた経路を使います", gap=round(float(g), 0), ok=bool(g >= route.OKGAP), fixed=True))
                _put(fo, sp, i, Q, dn)
                continue
            lay["fx"].pop(i)
            log.append(dict(iid=i, name=nm[i], why=f"決めた経路が成り立たなくなりました（{w}）", gap=None, ok=False, drop=True))
        if rig:                                                          # 両端が同じ動きなら、形を変えずに運ぶ
            Q, why = P, "つながった機器と一緒に動かしました"
            g = clear(Q)
        else:
            Q, why = route.tidy(route.heal(P, d)), "つながった機器が動いたため、端を合わせました"
            g = -1 if route.fault(Q, dn, e, d) else clear(Q)
            if g < 5:
                r = route.find(P[0], P[-1], *d, dn, e, sp)
                if r is None:
                    raise ValueError(route._cant(nm[i], P, dn, e))
                if r[1] > g:
                    (Q, g), why = r, "つながった機器が動いたため、経路を引き直しました"
        log.append(dict(iid=i, name=nm[i], why=why, gap=round(float(g), 0), ok=bool(g >= route.OKGAP or rig)))
        _put(fo, sp, i, Q, dn)
    _sup(p, lay, fo, nm, log)
    return fo, log


def _sup(p, lay, fo, nm, log):
    """追加した配管の支持のうち、水平でない所や、下に空きが無い所の物を除く"""
    from ..parts.unit import base_top
    ex = {e["iid"] for e in p["extra"]}
    if not any(i in ex for i, _ in lay["sp"]):
        return
    U, V, pl = solved(p, dict(lay, sp=[], fo=fo))
    b, X = V["base"], U.xlines(V, pl)
    out = []
    for i, t in lay["sp"]:
        if i in ex:
            q, S = route.seg_points(X[i][2], 10) if i in X else (None, None)
            k = 0 if q is None else int(np.argmin(abs(S - t * S[-1])))
            u = np.zeros(3) if q is None else np.subtract(q[min(k + 1, len(q) - 1)], q[max(k - 1, 0)])
            z = 0 if q is None or abs(q[k][0]) > b["L"] / 2 or abs(q[k][1]) > b["W"] / 2 else base_top(b)
            if q is None or abs(u[2]) > .1 * np.linalg.norm(u) or not 60 <= q[k][2] - z <= 4000:
                log.append(dict(iid=i, name=nm.get(i, i), why=f"{t * 100:.0f}% の位置は水平でないか、床・架台との間が 60〜4000 mm でないため、支持を付けられません", gap=None, ok=False))
                continue
        out.append([i, t])
    lay["sp"] = out


def _pts(P):
    return [[float(round(x, 3)) + 0.0 for x in q] for q in P]


def _put(fo, sp, i, Q, dn):
    fo[i] = dict(place=[list(q) for q in ID], path=_pts(Q))
    if sp:
        sp.add(Q, dn, i)


def _frame(M):
    f = lambda q, n: [float(round(x, n)) + 0.0 for x in q]
    return [f(M[:3, 3], 6), f(M[:3, 2], 12), f(M[:3, 0], 12)]


def stamp(p, lay):
    """配置案が前提にした、追加部品の位置と経路"""
    ex = {e["iid"]: e for e in p["extra"]}
    return {i: [copy.deepcopy(ex[i]["place"]), copy.deepcopy(p["values"].get(i, {}).get("path"))] for i in {*lay["mv"], *lay.get("fo", {})} if i in ex}


def valid(p, lay):
    """検討中の案の後で、追加部品が変わっていれば、その部品の移動を取り消した案を返す。戻り: (案, 取り消したか)"""
    at = lay.get("at") or {}
    if all(stamp(p, dict(mv={i: 0})).get(i) == q for i, q in at.items()):
        return lay, False
    return dict(lay, mv={i: m for i, m in lay["mv"].items() if i not in at}, fo={}, fx={i: q for i, q in lay.get("fx", {}).items() if i not in at}, at={}), True


def rebase(p, lay):
    """保存した案の移動量を、今の設計の位置からの移動量に直す（採用すると、追加部品の位置そのものが変わるため）"""
    at = lay.get("at") or {}
    ex = {e["iid"]: e for e in p["extra"]}
    lay = dict(lay, mv=dict(lay["mv"]))
    todo = [i for i in at if i in lay["mv"] and i in ex and ex[i]["place"] != at[i][0]]
    for i in at:
        if i not in ex:
            lay["mv"].pop(i, None)
    if todo:
        old = solved(p, dict(mv=lay["mv"], rt=lay.get("rt")), [dict(e, place=at[e["iid"]][0]) if e["iid"] in todo else e for e in p["extra"]])[2]
        U, V, new = solved(p, dict(mv={k: m for k, m in lay["mv"].items() if k not in todo}, rt=lay.get("rt")))
        for i in todo:
            c = pivot(ex[i]["type"], V[i])
            for a in (0, 90, 180, 270):
                q = shift(new[i], (0, 0, 0, a), c)
                if np.allclose(q[1:], old[i][1:], atol=1e-3):
                    d = np.subtract(old[i][0], q[0])
                    lay["mv"][i] = [*(float(round(x, 1)) + 0.0 for x in d), float(a)]
                    break
            else:
                lay["mv"].pop(i)                                         # 傾きを変えた物は、今の位置のままにする
    lay["mv"] = {i: m for i, m in lay["mv"].items() if any(m)}
    return lay


def bake(p):
    """採用した案（p["layout"]）のうち、追加部品の分を、部品の位置と経路に書き込む"""
    from ..store import rot_of
    L = p["layout"]
    ex = {e["iid"]: e for e in p["extra"]}
    ids = [i for i in {*L.get("mv", {}), *L.get("fo", {})} if i in ex]
    if ids:
        U, V, pl = solved(p, L)
        for i in ids:
            o, z, x = (np.array(q, float) for q in pl[i])
            e, on = ex[i], ex[i]["place"].get("on") or ""
            rot = rot_of(z, x)
            if on in pl:
                M = matrix(pl[on])
                R = M[:3, :3]
                o, z, x = R.T @ (o - M[:3, 3]), R.T @ z, R.T @ x
            f = lambda q, n: [round(float(c), n) + 0.0 for c in q]
            e["lay"] = True                                              # 配置検討で動かした印（検証で、動いた物として扱う）
            e["place"] = dict(p=f(o, 3), z=f(z, 9), x=f(x, 9), on=on, rot=rot)
            if "path" in L.get("fo", {}).get(i, {}):
                p["values"].setdefault(i, {})["path"] = copy.deepcopy(L["fo"][i]["path"])
                p["meta"].setdefault(i, {})["path"] = dict(src="manual", sigma=None, detail="配置検討で引き直した経路")
    p["layout"] = {k: ({i: q for i, q in v.items() if i not in ex} if k in ("mv", "fx") else v) for k, v in L.items() if k not in ("fo", "at")}
