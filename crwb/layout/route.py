"""配管の自動引き直し。機器を動かした後、付属配管の標準経路が成り立つかを調べ、
成り立たない（エルボが入らない・口の向きが合わない・機器に当たる）配管だけ、直角に曲がる経路を探して置き換える"""
from __future__ import annotations
import copy, itertools
import numpy as np
from scipy.spatial import cKDTree
from ..core import REGISTRY
from ..parts.piping import bends
from ..parts.unit import _solve, get_unit, make_ref
from ..standards import PIPE, flange
from .shape import cloud, seg_points, to_world

GAP = 25.0                                                               # 引き直した配管と機器のすきま（管の外面から）mm
OKGAP = 15.0                                                             # これ未満は「避けきれない」と知らせる
SOFT = {"cable", "tubing", "gauge", "thermo", "support", "gasket", "boltset", "studs", "bundle", "line", "pipe"}   # 経路を決める時に避けない物
INNER = {"screw_male", "screw_female", "pinion", "impeller", "crankshaft", "conrod", "piston_rod", "piston", "crosshead"}


def tidy(P):
    """重なる点と、一直線上の点を除く"""
    out = [np.asarray(P[0], float)]
    for p in P[1:]:
        p = np.asarray(p, float)
        if np.linalg.norm(p - out[-1]) > .5:
            out.append(p)
    i = 1
    while i < len(out) - 1:
        a, b = out[i] - out[i - 1], out[i + 1] - out[i]
        if np.dot(a, b) > np.linalg.norm(a) * np.linalg.norm(b) * (1 - 1e-9):
            out.pop(i)
        else:
            i += 1
    return out


def stub(dn, e):
    """フランジ面からエルボの曲がり中心までの最小長さ"""
    return 1.5 * dn + (flange(dn, e)[4] + 12 if e != "溶接" else 5)


def fault(P, dn, e, d):
    """経路が成り立たない理由。成り立てば None。e, d: 両端の形式と、配管が口から出る向き（決まっていなければ None）"""
    P = tidy(P)
    if len(P) < 2:
        return "両端が近すぎます"
    for k, (a, b) in enumerate(((P[0], P[1]), (P[-1], P[-2]))):
        u = (b - a) / np.linalg.norm(b - a)
        if d[k] is not None and np.dot(u, d[k]) < .999:
            return "口の向きと配管の向きが合いません"
        if len(P) > 2 and np.linalg.norm(b - a) < 1.5 * dn + (flange(dn, e[k])[4] if e[k] != "溶接" else 0) - .01:
            return "端の直線が短く、エルボが入りません"
    if len(P) == 2 and np.linalg.norm(P[1] - P[0]) < sum(flange(dn, q)[4] + 5 for q in e if q != "溶接"):
        return "両端のフランジが入りません"
    try:
        bends(P, 1.5 * dn)
    except ValueError as x:
        return str(x)
    return None


class Space:
    """障害物。機器の表面の点と、床・架台の面"""

    def __init__(s, U, V, pl, only=None):
        q = [to_world(pl[i], cloud(t, V[i])) for i, t, *_ in U.parts if t not in SOFT and t not in INNER and t != "base" and (only is None or i in only)]
        s.tree = cKDTree(np.vstack(q)) if q else None
        s.lines = []
        b = V["base"]
        from ..parts.unit import base_top
        s.zt, s.L, s.W = base_top(b), b["L"], b["W"]

    def add(s, P, dn, iid=""):
        q, _ = seg_points(P)
        s.lines.append((cKDTree(q), PIPE[int(dn)][0] / 2, iid))

    def without(s, iid):
        q = copy.copy(s)
        q.lines = [x for x in s.lines if x[2] != iid]
        return q

    def clear(s, P, dn, skip=(0, 0)):
        """管の外面から障害物までの最小すきま mm。skip: 両端で調べない長さ"""
        q, S = seg_points(P)
        r = PIPE[int(dn)][0] / 2
        k = (S >= skip[0]) & (S <= S[-1] - skip[1])
        if not k.any():
            return 1e3
        q = q[k]
        inb = (np.abs(q[:, 0]) < s.L / 2 + r) & (np.abs(q[:, 1]) < s.W / 2 + r)
        out = float((q[:, 2] - np.where(inb, s.zt, 0)).min()) - r
        if s.tree:
            out = min(out, float(s.tree.query(q, distance_upper_bound=r + 400)[0].min()) - r)
        for t, r2, _ in s.lines:
            out = min(out, float(t.query(q, distance_upper_bound=r + r2 + 400)[0].min()) - r - r2)
        return min(out, 1e3)


def candidates(a, b, da, db, dn, e, box):
    """直角に曲がる経路の候補を、延長と曲がりの数の少ない順に返す"""
    a, b, da, db = (np.asarray(q, float) for q in (a, b, da, db))
    sa, sb, D = stub(dn, e[0]), stub(dn, e[1]), 3.0 * dn
    out, seen = [], set()
    lo, hi = np.minimum(np.minimum(a, b), box[0]), np.maximum(np.maximum(a, b), box[1])

    def put(P):
        P = tidy(P)
        for x, y, z in zip(P, P[1:], P[2:]):                               # 折り返しは除く
            if np.dot(y - x, z - y) < -1e-6:
                return
        k = tuple(np.round(np.concatenate(P), 0))
        if k in seen:
            return
        seen.add(k)
        if fault(P, dn, e, (da, db)) is None:
            L = sum(np.linalg.norm(y - x) for x, y in zip(P, P[1:]))
            top = max(p[2] for p in P) - max(a[2], b[2])
            out.append((L + 4.0 * dn * (len(P) - 2) + .3 * max(top - 6 * dn, 0), P))
    put([a, b])
    ext = (0, D, 2 * D, 4 * D)
    for ea, eb in itertools.product(ext, ext):
        p, q = a + da * (sa + ea), b + db * (sb + eb)
        # 出口側の長さを相手の位置に合わせる
        for P1 in {tuple(p), tuple(a + da * max(np.dot(q - a, da), sa + ea))}:
            for Q1 in {tuple(q), tuple(b + db * max(np.dot(np.array(P1) - b, db), sb + eb))}:
                P1_, Q1_ = np.array(P1), np.array(Q1)
                for o in itertools.permutations(range(3)):
                    c, L = P1_.copy(), [a, P1_]
                    for k in o[:2]:
                        c = c.copy()
                        c[k] = Q1_[k]
                        L.append(c)
                    put(L + [Q1_, b])
                if ea or eb:
                    continue
                for i in range(3):                                       # 一度わきへ逃げてから渡る
                    C = {P1_[i] - D, P1_[i] + D, Q1_[i] - D, Q1_[i] + D, P1_[i] - 2.5 * D, P1_[i] + 2.5 * D, lo[i] - 2 * dn - GAP, hi[i] + 2 * dn + GAP, (P1_[i] + Q1_[i]) / 2}
                    j, k = [x for x in range(3) if x != i]
                    for c in C:
                        for u, v in ((j, k), (k, j)):
                            A_ = P1_.copy(); A_[i] = c
                            B_ = A_.copy(); B_[u] = Q1_[u]
                            C_ = B_.copy(); C_[v] = Q1_[v]
                            put([a, P1_, A_, B_, C_, Q1_, b])
    return sorted(out, key=lambda q: q[0])


def find(a, b, da, db, dn, e, sp, gap=GAP, avoid=()):
    """最良の経路。戻り: (点列, すきま mm)。候補が無ければ None。avoid: 保守空間 [(lo, hi)]（通ると不利にする）"""
    skip = tuple(stub(dn, q) * .8 for q in e)
    c = candidates(a, b, da, db, dn, e, (np.minimum(a, b), np.maximum(a, b)))
    best = None
    L = []
    for cost, P in c[:700]:
        if avoid:
            q, _ = seg_points(P)
            cost += sum(1500 for lo, hi in avoid if np.any(np.all((q > lo) & (q < hi), axis=1)))
        L.append((cost, P))
    for cost, P in sorted(L, key=lambda q: q[0]):
        g = sp.clear(P, dn, skip) if sp else 1e3
        if g >= gap:
            return P, g
        if best is None or g > best[1]:
            best = (P, g)
    return best


def _cant(nm, P, dn, e):
    """引けない時の説明。必要な寸法を添える"""
    d = np.abs(P[-1] - P[0])
    h = [f"{'XYZ'[k]} 方向のずれ {d[k]:.0f} mm を 0 または {3 * dn} mm 以上に" for k in range(3) if 1 < d[k] < 3 * dn]
    return f"「{nm}」（{dn}A）を引けません。曲がり 2 か所に {3 * dn} mm、両端に {stub(dn, e[0]):.0f} mm と {stub(dn, e[1]):.0f} mm の直線が必要です。" + ("、".join(h) + "するか、" if h else "") + "機器をもう少し離してください"


def lines_of(U, V):
    """付属配管の折れ線と、両端で配管が口から出る向き {iid: (点列, 呼び径, (始端, 終端), (向き, 向き))}"""
    f, _ = U._fit(V, U._base(V))
    ty = {q[0]: q[1] for q in U.parts}
    if U.swapped:
        from ..parts.static import Vessel
        from ..parts.unit import world
        pl = U._base(V)
        n, d = Vessel.port(V["sep"], "N1")
        f.face += [(np.array(V["p_dis"]["path"][0]), np.array((0, 0, -1.0))), (np.array(V["p_dis"]["path"][-1]), world(pl["sep"], np.add(n, d)) - world(pl["sep"], n)), (np.array(V["p_out"]["path"][0]), np.array((0, 0, 1.0)))]
    out = {}
    for i, P in f.path.items():
        if ty.get(i) != "line":
            continue
        P = [np.array(q, float) for q in P]
        d = []
        for p in (P[0], P[-1]):
            # joint は (相手の面, 相手から見た向き) を記録する。配管が出る向き = 面から相手の反対側
            c = [q[1] for q in f.face if np.linalg.norm(np.asarray(q[0]) - p) < .6]
            d.append(np.asarray(c[0], float) if c else None)
        T = tidy(P)
        if len(T) > 1:
            d = [q if q is not None else (y - x) / np.linalg.norm(y - x) for q, x, y in ((d[0], T[0], T[1]), (d[1], T[-1], T[-2]))]
        v = V[i]
        out[i] = (P, int(v["dn"]), (v["e1"], v["e2"]), d)
    return out


def heal(P, d):
    """両端が動いた後の折れ線を、直角を保ったまま端に合わせる。P: 点列（両端は新しい位置）、d: 両端で配管が出る向き"""
    P = [np.array(q, float) for q in P]
    for Q, u in ((P, d[0]), (P[::-1], d[1])):
        ax = int(np.argmax(np.abs(u)))
        for k in range(1, len(Q) - 1):
            dl = Q[k - 1] - Q[k]
            if k > 1:
                ax = int(np.argmax(np.abs(old[1] - old[0])))
            old = Q[k].copy(), Q[k + 1].copy()
            dl[ax] = 0
            if np.abs(dl).max() < .05:
                break
            Q[k] += dl
    return P


def refresh(p, lay, space=True, follow=True):
    """配置案 lay（mv, sp, fx）に対して、引き直す配管の経路 rt を決める。fx: 利用者が決めた経路 {配管: 途中の点列}（そのまま使う）
    p: プロジェクト（unit, extra, off, values, unlocked、あれば layout）。follow: 追加した部品も、つながりに合わせて動かす（fo）。戻り: (新しい lay, 引き直した配管の一覧)"""
    lay, log = _refresh(p, lay, space)
    if follow and p["extra"]:
        from . import added
        fo, q = added.follow(p, lay, space)                              # 支持を付けられない所の sp は除かれる
        lay["fo"], log = fo, log + q
        lay["at"] = added.stamp(p, lay)
    return lay, log


def _refresh(p, lay, space):
    lay = {"mv": {i: m for i, m in (lay.get("mv") or {}).items() if any(m)}, "rt": {}, "sp": list(lay.get("sp") or []), "fx": dict(lay.get("fx") or {})} | ({"cond": dict(lay["cond"])} if lay.get("cond") else {})
    if not lay["mv"] and not lay["fx"]:
        return lay, []
    U0 = get_unit(make_ref(p["unit"], p["extra"], p["off"]))
    U = get_unit(make_ref(p["unit"], p["extra"], p["off"], dict(mv=lay["mv"], rt=lay["fx"])))
    V0, _ = _solve(U0, p["values"], p["unlocked"])
    V, _ = _solve(U, p["values"], p["unlocked"])
    L0, L = lines_of(U0, V0), lines_of(U, V)
    log, moved = [], set(lay["mv"])
    sp = near = None
    pl = U.place(V)
    if space:
        sp, near = Space(U, V, pl), Space(U, V, pl, moved)
    from .shape import upkeep
    keep = [(q["lo"], q["hi"]) for q in upkeep(U, V, pl)] if space else ()
    todo = []
    for i, (P, dn, e, d) in L.items():
        lock = "path" in (p["unlocked"].get(i) or [])
        same = i in L0 and len(L0[i][0]) == len(P) and np.allclose(np.array(L0[i][0]), np.array(P), atol=.5)
        why = None if lock else fault(P, dn, e, d)
        skip = tuple(stub(dn, q) * .8 for q in e)
        if not why and not lock and space:
            g = (near if same else sp).clear(P, dn, skip)
            if g < 5:
                why = f"機器に当たります（すきま {g:.0f} mm）"
        if why:
            todo.append((i, P, dn, e, d, why))
        elif space:
            sp.add(P, dn, i)
    nm = {q[0]: q[2] for q in U.parts}
    todo.sort(key=lambda q: -q[2])                                       # 太い配管から決める
    done = {}
    ex = {e["iid"] for e in p["extra"]}
    for i, mid in list(lay["fx"].items()):                               # 利用者が決めた経路
        if i in ex:                                                      # 追加した配管は added.follow で決める
            continue
        if i not in L:
            lay["fx"].pop(i)
            continue
        P, dn, e, d = L[i]
        Q = tidy(heal(P, d))
        w = fault(Q, dn, e, d)
        if w:
            lay["fx"].pop(i)
            log.append(dict(iid=i, name=nm[i], why=f"決めた経路が成り立たなくなりました（{w}）", gap=None, ok=False, drop=True))
            continue
        todo = [q for q in todo if q[0] != i]
        sp = sp and sp.without(i)
        g = sp.clear(Q, dn, tuple(stub(dn, q) * .8 for q in e)) if sp else 1e3
        lay["rt"][i] = lay["fx"][i] = [[float(round(x, 1)) + 0.0 for x in q] for q in Q[1:-1]]
        log.append(dict(iid=i, name=nm[i], why="決めた経路を使います", gap=round(float(g), 0), ok=bool(g >= OKGAP), fixed=True))
        done[i] = 1
        if sp:
            sp.add(Q, dn, i)
    while todo:
        i, P, dn, e, d, why = todo.pop(0)
        r = find(P[0], P[-1], *d, dn, e, sp, avoid=keep)
        if r is None:
            raise ValueError(_cant(nm[i], P, dn, e))
        if r[1] < OKGAP and sp:                                          # 標準経路のままの配管がじゃまをしている時は、そちらも引き直す
            for _, _, j in list(sp.lines):
                if j in done or "path" in (p["unlocked"].get(j) or []):
                    continue
                q = find(P[0], P[-1], *d, dn, e, sp.without(j), avoid=keep)
                if q and q[1] >= OKGAP:
                    sp, r = sp.without(j), q
                    todo.append((j, *L[j], f"「{nm[i]}」に経路を譲ります"))
                    break
        Q, g = r
        done[i] = 1
        lay["rt"][i] = [[float(round(x, 1)) + 0.0 for x in q] for q in Q[1:-1]]
        log.append(dict(iid=i, name=nm[i], why=why, gap=round(float(g), 0), ok=bool(g >= OKGAP)))
        if sp:
            sp.add(Q, dn, i)
    return lay, log


def options(p, lay, iid, n=6):
    """配管 iid の別の経路の候補（短い順、互いに 60 mm 以上違うもの）。[dict(mid, L, gap, bends)]"""
    U = get_unit(make_ref(p["unit"], p["extra"], p["off"], dict(mv=lay.get("mv") or {}, fo=lay.get("fo") or {}, rt=({iid: []} if iid in sum(get_unit(p["unit"]).base.swap.values(), ()) else {}) | (lay.get("rt") or {}))))
    V, _ = _solve(U, p["values"], p["unlocked"])
    L, pl = lines_of(U, V), U.place(V)
    if any(e["iid"] == iid and e["type"] == "line" for e in p["extra"]):  # 追加した配管
        L |= {i: (P, dn, (V[i]["e1"], V[i]["e2"]), [(b - a) / np.linalg.norm(b - a) for a, b in ((P[0], P[1]), (P[-1], P[-2]))]) for i, (_, dn, P) in U.xlines(V, pl).items()}
    if iid not in L:
        raise ValueError("この配管の経路は変えられません。機器に直付けの配管か、付属配管ではない部品です")
    sp = Space(U, V, pl)
    for i, (P, dn, *_) in L.items():
        if i != iid:
            sp.add(P, dn, i)
    P, dn, e, d = L[iid]
    a, b = P[0], P[-1]
    skip = tuple(stub(dn, q) * .8 for q in e)
    out = []
    for _, Q in candidates(a, b, *d, dn, e, (np.minimum(a, b), np.maximum(a, b)))[:500]:
        g = sp.clear(Q, dn, skip)
        if g < OKGAP:
            continue
        q = seg_points(Q, 40)[0]
        if any(max(cKDTree(q).query(o["q"])[0].max(), cKDTree(o["q"]).query(q)[0].max()) < 60 for o in out):
            continue
        out.append(dict(q=q, mid=[[float(round(x, 1)) + 0.0 for x in k] for k in Q[1:-1]], L=float(sum(np.linalg.norm(y - x) for x, y in zip(Q, Q[1:]))), gap=float(g), bends=len(Q) - 2))
        if len(out) >= n:
            break
    return [{k: v for k, v in o.items() if k != "q"} for o in out]


__all__ = ["refresh", "find", "options", "heal", "Space", "fault", "REGISTRY"]
