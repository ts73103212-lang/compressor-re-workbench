"""良い配置案を探す。機器を少しずつ動かした案をいくつも作り、同じ判定（checks）にかけて比べる"""
from __future__ import annotations
import copy
from ..core import REGISTRY
from ..parts.unit import _solve, get_unit, make_ref
from . import checks, optest, route

WEIGHT = dict(ng=100.0, warn=10.0, m=1.0, mm=.002)                       # 点数の重み: 問題あり、注意、配管 1 m、移動 1 mm。小さいほど良い


def solved(p, lay=None):
    """(構成の文字列, 寸法)。寸法の範囲も検査する"""
    ref = make_ref(p["unit"], p["extra"], p["off"], lay)
    V, _ = _solve(get_unit(ref), p["values"], p["unlocked"])
    return ref, {i: REGISTRY[t].clean(V[i]) for i, t, *_ in get_unit(ref).parts}


def check(p, lay, clash="exact", prog=lambda f, s: None):
    """配置案 1 つの判定"""
    from .added import before
    ref0, V0 = solved(before(p))
    ref, V = solved(p, lay)
    return checks.evaluate(ref, V, p["op"], p["materials"], ref0, V0, clash, prog, lay and lay.get("cond"))


def over(q):
    """許容値を超えた割合（重みを付けるため）"""
    v, l = q["val"], q["lim"]
    if not isinstance(v, (int, float)) or not isinstance(l, (int, float)) or not l or not v:
        return 0.0
    r = l / v if q["group"] == "振動" else abs(v / l)
    return min(max(r - 1, 0.0), 5.0)


def score(r, lay):
    n = r["count"]
    mv = sum(abs(m[0]) + abs(m[1]) + abs(m[2]) for m in lay["mv"].values())
    return n["ng"] * WEIGHT["ng"] + n["warn"] * WEIGHT["warn"] + sum(5 * over(q) for q in r["items"] if q["state"] in ("ng", "warn")) + r["length"] * WEIGHT["m"] + mv * WEIGHT["mm"] + 2 * len(lay["sp"])


def brief(r):
    """比較表に出す値"""
    q = [i for i in r["items"] if i["group"] == "ノズル荷重" and i["lim"] and i["val"]]
    f = [i["val"] for i in r["items"] if i["group"] == "振動" and i["val"]]
    p = r["perf"]
    return dict(count=r["count"], length=r["length"], nozzle=max((i["val"] / i["lim"] for i in q), default=None), freq=min(f, default=None), dm=p["dm"], dP=p["dP"], worst=[i["name"] for i in r["items"] if i["state"] == "ng"][:6])


def trial(p, lay, clash):
    """案を引き直して判定する。成り立たない案は None"""
    try:
        L, log = route.refresh(p, lay)
        r = check(p, L, clash)
    except (ValueError, KeyError, ArithmeticError):
        return None
    act = [q["act"] for q in r["items"] if q["act"] and q["state"] in ("ng", "warn")]
    return dict(lay=L, score=score(r, L), brief=brief(r), act=[a["sp"] for a in act if a.get("sp")], push=[a["mv"] for a in act if a.get("mv")])


def tests(p, lay, names=None, assume=None):
    ref, V = solved(p, lay)
    return [optest.one(ref, V, p["op"], k, p["materials"], assume) for k in names or optest.TESTS]


def _key(lay):
    return str((sorted(lay["mv"].items()), sorted(map(str, lay["sp"]))))


def run(progress, pool, p, lay, move=None, reach=300, turn=True, keep=4):
    """今の案から始めて、機器の位置を 1 つずつ → 組合せ → 重なりをほどく・支持の追加 の順に試す。
    制御盤は性能や応力に影響しないので、重なった時にだけずらす"""
    base = {"mv": {}, "sp": [], "fx": {}} | copy.deepcopy({k: v for k, v in (lay or {}).items() if k not in ("rt", "fo", "at")})
    U = get_unit(p["unit"])
    from .added import movable
    ex = [q for q in movable(p["extra"]) if q[3]]
    ok = [*U.base.movable, *(q[0] for q in ex)]                          # 初めは標準の機器だけを動かす。追加した機器は指定した時だけ
    names, ty = {q[0]: q[2] for q in [*U.parts, *ex]}, {q[0]: q[1] for q in [*U.parts, *ex]}     # 立形の容器は回しても変わらない
    move = [i for i in (move or [i for i in U.base.movable]) if i in ok]
    push, move = move, [i for i in move if i != "panel"] or move
    done, n = {}, [0, 1]

    def go(L, clash, a, b, msg):
        L = [q for k, q in {(_key(q), clash): q for q in L}.items() if k not in done]
        fs = [(q, pool.submit(trial, p, q, clash)) for q in L]
        for k, (q, f) in enumerate(fs):
            r = f.result()
            n[0] += 1
            done[(_key(q), clash)] = r and dict(r, src=q)
            progress(a + (b - a) * (k + 1) / len(fs), f"{msg}（{k + 1} / {len(fs)} 案）")
        return sorted([done[(_key(q), clash)] for q in L if done[(_key(q), clash)]], key=lambda r: r["score"])

    def put(q, i, d):
        q = copy.deepcopy(q)
        m = list(q["mv"].get(i, (0, 0, 0, 0)))
        m = [m[0] + d[0], m[1] + d[1], m[2], (m[3] + d[2]) % 360]
        q["mv"][i] = m
        if not any(m):
            q["mv"].pop(i)
        return q
    first = go([base], "fast", 0, .03, "今の案を調べています")
    if not first:
        raise ValueError("今の案の配管が引けません。機器を少し戻してから探してください")
    d = [(x * s * reach, y * s * reach, 0) for s in ((1 / 3, 2 / 3, 1) if len(move) < 3 else (.5, 1)) for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    d = [tuple(round(k / 10) * 10 for k in q[:2]) + (0,) for q in d] + ([(0, 0, 90), (0, 0, 180), (0, 0, 270)] if turn else [])
    R1 = go([put(base, i, q) for i in move for q in d if not q[2] or ty[i] != "bottle"], False, .03, .3, "機器を 1 つずつ動かしています")
    b0 = go([base], False, .3, .31, "比べる元の案を調べています")
    best = {}
    for r in R1:                                                         # 機器ごとに良かった動かし方
        i = next((k for k in move if r["src"]["mv"].get(k) != base["mv"].get(k)), None)
        best.setdefault(i, []).append(r["src"])
    cb = []
    k = [i for i in move if best.get(i)]
    for a in range(len(k)):
        for b in range(a + 1, len(k)):
            for x in best[k[a]][:3]:
                for y in best[k[b]][:3]:
                    q = copy.deepcopy(x)
                    if k[b] in y["mv"]:
                        q["mv"][k[b]] = y["mv"][k[b]]
                    cb.append(q)
    s = max(20, round(reach / 60) * 10)
    for r in (R1 or b0)[:2]:                                             # 良い案の近くを細かく
        cb += [put(r["src"], i, q) for i in move if i in r["src"]["mv"] for q in ((s, 0, 0), (-s, 0, 0), (0, s, 0), (0, -s, 0))]
    R2 = go(cb, False, .31, .5, "動かし方を組み合わせています")
    top = sorted(R1 + R2 + b0, key=lambda r: r["score"])[:2 * keep]
    F = go([r["src"] for r in top], "fast", .5, .7, "重なりまで調べています") + first
    for step in range(3):                                                # 指摘された所へ支持を足す
        L = []
        for r in sorted(F, key=lambda r: r["score"])[:keep]:
            q = copy.deepcopy(r["src"])
            for a in r["push"][:2]:
                if a[0] in push:
                    q = put(q, a[0], (a[1], a[2], 0))
            for a in r["act"]:
                if not any(x[0] == a[0] and abs(x[1] - a[1]) < .08 for x in q["sp"]):
                    q["sp"].append(a)
            if _key(q) != _key(r["src"]):
                L.append(q)
        if not L:
            break
        F += go(L, "fast", .7 + .08 * step, .78 + .08 * step, "重なりをほどき、支持を足して調べ直しています")
    out, seen = [], []
    for r in sorted(F, key=lambda r: r["score"]):
        f = lambda q: {i: tuple(q["mv"].get(i, (0, 0, 0, 0))) for i in move}
        if any(all(abs(a - b) < 40 for i in move for a, b in zip(f(r["src"])[i], f(o["src"])[i])) for o in seen):
            continue                                                     # ほとんど同じ案は 1 つだけ残す
        seen.append(r)
        out.append(r)
        if len(out) >= keep:
            break
    if first[0] not in out:
        out.append(first[0])
    fs = [pool.submit(tests, p, r["lay"]) for r in out]
    res = []
    for k, (r, f) in enumerate(zip(out, fs)):
        try:
            t = [dict(key=q["key"], name=q["name"], state=q["state"]) for q in f.result()]
        except ValueError:
            t = []
        progress(.94 + .06 * (k + 1) / len(out), "模擬運転で確かめています")
        what = [f"{names[i]}: " + "、".join([f"{a} {v:+.0f} mm" for a, v in zip("XYZ", m) if v] + ([f"{m[3]:.0f}° 回転"] if m[3] else [])) for i, m in r["lay"]["mv"].items()]
        res.append(dict(lay=r["lay"], score=r["score"], brief=r["brief"], tests=t, what=what + ([f"支持を {len(r['lay']['sp'])} か所追加"] if r["lay"]["sp"] else []), now=r is first[0]))
    return dict(items=res, tried=n[0])
