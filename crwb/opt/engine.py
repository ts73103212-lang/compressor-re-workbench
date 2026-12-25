"""最適化: 性能(差分進化) / 強度(実験計画 + 応答曲面 + FEM 確認)。制約は罰則ではなく許容性規則で扱う"""
from __future__ import annotations
import math, re
import numpy as np
from scipy.stats import qmc
from ..core import REGISTRY
from ..parts.unit import core_ref, get_unit, resolve
from ..perf import system
from ..standards import PLATE_T

# 性能最適化の設計変数 (iid, key, 下限倍率, 上限倍率)
PERF_VARS = {
    "screw": [("male", "D", .85, 1.18), ("male", "L", .75, 1.3), ("male", "wrap", .85, 1.15), ("op", "rpm", .7, 1.3), ("op", "vi", .7, 1.35)],
    "turbo": [("op", "rpm", .85, 1.12), ("imp1", "D2", .88, 1.1), ("imp1", "b2", .7, 1.4), ("imp1", "beta2", .75, 1.4), ("imp1", "D1s", .9, 1.1), ("imp1", "beta1", .85, 1.15), ("imp2", "D2", .88, 1.1), ("imp2", "b2", .7, 1.5), ("imp2", "beta2", .75, 1.4), ("imp2", "D1s", .88, 1.12), ("imp2", "beta1", .85, 1.15), ("vol1", "D3", .95, 1.2), ("vol2", "D3", .95, 1.2)],
    "recip": [("cyl1", "B", .85, 1.2), ("cyl2", "B", .8, 1.2), ("crank", "S", .8, 1.25), ("op", "rpm", .7, 1.25)],
}
_ST = lambda i, c="comp": [(c, f"b2r{i}", .7, 1.4), (c, f"D1r{i}", .9, 1.1), (c, f"beta1{i}", .85, 1.15)]
PERF_VARS |= {                                                          # 圧縮機本体を 1 個の部品で表す機種。機種の名前で引く
    "unit_ohturbo": [("op", "rpm", .85, 1.12), ("comp", "D2", .88, 1.1), *_ST(""), ("comp", "beta2", .75, 1.4)],
    "unit_vrecip": [("comp", "B1", .85, 1.2), ("comp", "B2", .8, 1.2), ("comp", "Sr", .8, 1.25), ("op", "rpm", .7, 1.25)],
}


def perf_vars(u):
    """機種の設計変数"""
    return PERF_VARS.get(u.type) or PERF_VARS[u.spec["kind"]]


OBJ = {"P": ("軸動力 [kW]", 1), "sp": ("比動力 [kW/(m³/min)]", 1), "eta": ("効率", -1)}


def _apply(unit, vals, op, xs, vars_):
    v = {k: dict(d) for k, d in vals.items()}
    o = dict(op)
    for (iid, k), x in zip(vars_, xs):
        if iid == "op":
            o[k] = float(x)
        else:
            v.setdefault(iid, {})[k] = float(x)
            if iid == "male" and k == "D":                      # 軸間距離は外径に比例させ歯形の相似を保つ
                base = vals.get("male", {})
                d0, a0 = base.get("D", 204.0), base.get("A", 160.0)
                v["male"]["A"] = round(a0 * x / d0, 2)
    return v, o


def _excess(c):
    """判定項目の基準超過の割合（0 = 満足）"""
    m = re.match(r"([≦≧=]) *([\d.]+)(?:×([\d.]+))?", c["lim"])
    if not m or c["val"] is None:
        return 0.0 if c["state"] != "ng" else 1.0
    lim, x = float(m[2]) * float(m[3] or 1), c["val"]
    if m[1] == "≦":
        return max(x / max(lim, 1e-9) - 1, 0)
    return max(1 - x / max(lim, 1e-9), 0) if m[1] == "≧" else float(abs(x - lim) > 1e-9)


def perf(unit, vals, op, unlocked, keys=None, objective="sp", progress=None, seed=1, gens=28, pop=22, q_margin=.03):
    """戻り: best / base / history / sensitivity / pareto"""
    unit = core_ref(unit)                                               # 付属品は性能に影響しないので外して速くする
    U = get_unit(unit)
    kind = U.spec["kind"]
    V0, _ = resolve(unit, vals, unlocked)
    all_ = perf_vars(U)
    sel = [t for t in all_ if keys is None or f"{t[0]}.{t[1]}" in keys]
    if not sel:
        raise ValueError("最適化する寸法を 1 つ以上選んでください")
    vars_ = [(a, b) for a, b, *_ in sel]
    base_r = system.run(kind, V0, op)
    cur = lambda a, b: (op.get(b) or base_r.get(b)) if a == "op" else V0[a][b]
    x0 = np.array([cur(a, b) for a, b in vars_], float)
    lo, hi = x0 * np.array([t[2] for t in sel]), x0 * np.array([t[3] for t in sel])
    for i, (a, b) in enumerate(vars_):
        if a != "op":
            p = next(q for q in REGISTRY[dict((q[0], q[1]) for q in U.parts)[a]].params if q.key == b)
            lo[i], hi[i] = max(lo[i], p.lo), min(hi[i], p.hi)
    rpm_max = op.get("rpm_max")
    sgn = OBJ[objective][1]
    cache = {}
    hist, pts = [], []

    def ev(x):
        k = tuple(np.round(x, 5))
        if k in cache:
            return cache[k]
        try:
            v, o = _apply(unit, vals, op, x, vars_)
            if rpm_max and o["rpm"] > rpm_max:
                raise ValueError
            V, _ = resolve(unit, v, unlocked)
            for iid in {a for a, _ in vars_ if a != "op"}:
                t = dict((q[0], q[1]) for q in U.parts)[iid]
                REGISTRY[t].check(V[iid])
            r = system.run(kind, V, o)
            viol = 0.0
            for c in r["checks"]:
                if c["name"] in ("軸動力", "分離器 上昇流速") or c["name"].endswith("伝熱面積"):
                    continue
                viol += _excess(c)
            viol += max(0, (1 + q_margin) - (r["margin"] + 1)) * 20 + max(0, r["margin"] - .25) * 2
            out = (viol, sgn * r[objective], r)
        except Exception:
            out = (1e3, 1e9, None)
        cache[k] = out
        return out
    better = lambda a, b: (a[0] < b[0]) if max(a[0], b[0]) > 1e-9 and a[0] != b[0] else a[1] < b[1]
    rng = np.random.default_rng(seed)
    n = len(sel)
    X = lo + (hi - lo) * qmc.LatinHypercube(n, seed=seed).random(pop)
    X[0] = np.clip(x0, lo, hi)
    Y = [ev(x) for x in X]
    for g in range(gens):
        for i in range(pop):
            b = min(range(pop), key=lambda j: (Y[j][0], Y[j][1]))
            a, c = rng.choice(pop, 2, replace=False)
            F = rng.uniform(.4, .9)
            m = X[i] + F * (X[b] - X[i]) + F * (X[a] - X[c])
            cr = rng.random(n) < .85
            cr[rng.integers(n)] = True
            t = np.where(cr, m, X[i])
            t = np.where(t < lo, (lo + X[i]) / 2, np.where(t > hi, (hi + X[i]) / 2, t))
            y = ev(t)
            if y[2]:
                pts.append(dict(q=y[2]["q"], P=y[2]["P"], sp=y[2]["sp"], eta=y[2]["eta"], ok=y[0] < 1e-9))
            if better(y, Y[i]):
                X[i], Y[i] = t, y
        b = min(range(pop), key=lambda j: (Y[j][0], Y[j][1]))
        hist.append(dict(gen=g + 1, val=sgn * Y[b][1] if Y[b][2] else None, viol=Y[b][0]))
        if progress:
            progress((g + 1) / gens * .92, f"探索中 {g + 1}/{gens} 世代（{len(cache)} 案を評価）")
    b = min(range(pop), key=lambda j: (Y[j][0], Y[j][1]))
    xb = X[b].copy()
    # 製作できる寸法へ丸める。丸めで制約を外れる時は隣の値も試す
    stp = [10 if k == "rpm" else 10 ** -(2 if k == "vi" else (4 if 0 < x < 1 else 1 if k in ("b2", "beta1", "beta2") or x < 100 else 0)) for (a, k), x in zip(vars_, xb)]
    cand = [np.array([round(round(x / s_) * s_, 4) for x, s_ in zip(xb, stp)])]
    for _ in range(40):
        cand.append(np.array([round((math.floor(x / s_) + int(rng.integers(2))) * s_, 4) for x, s_ in zip(xb, stp)]))
    cand = [np.clip(c, lo, hi) for c in cand]
    yc = [ev(cand[0])]
    if yc[0][0] > 1e-9:
        yc += [ev(c) for c in cand[1:]]
    j = min(range(len(yc)), key=lambda i: (yc[i][0], yc[i][1]))
    xb, feasible = cand[j], yc[j][0] < 1e-9
    v, o = _apply(unit, vals, op, xb, vars_)
    V, _ = resolve(unit, v, unlocked)
    best_r = system.run(kind, V, o)
    # 感度: 各変数を ±3%
    sens = []
    for i, (a, k) in enumerate(vars_):
        row = dict(iid=a, key=k)
        for s_, nm in ((-1, "lo"), (1, "hi")):
            x = xb.copy()
            x[i] *= 1 + .03 * s_
            y = ev(x)
            row[nm] = None if not y[2] else dict(obj=y[2][objective], q=y[2]["q"])
        sens.append(row)
    lab = lambda a, k: ("運転条件", {"rpm": "回転数", "vi": "内部容積比"}.get(k, k), {"rpm": "rpm"}.get(k, "-")) if a == "op" else (dict((q[0], q[2]) for q in U.parts)[a], *(lambda p: (p.label, p.unit))(next(q for q in REGISTRY[dict((q[0], q[1]) for q in U.parts)[a]].params if q.key == k)))
    ch = []
    for i, (a, k) in enumerate(vars_):
        pn, lb, un = lab(a, k)
        ch.append(dict(iid=a, key=k, part=pn, label=lb, unit=un, old=float(x0[i]), new=float(xb[i]), at=("下限" if xb[i] <= lo[i] * 1.002 else "上限" if xb[i] >= hi[i] * .998 else "")))
        if a == "male" and k == "D":
            ch.append(dict(iid="male", key="A", part=pn, label="軸間距離(比例)", unit="mm", old=float(V0["male"]["A"]), new=float(V["male"]["A"]), at=""))
    for s_ in sens:
        s_["part"], s_["label"], _ = lab(s_["iid"], s_["key"])
    rng.shuffle(pts)
    return system.clean(dict(mode="perf", objective=objective, obj_label=OBJ[objective][0], base=base_r, best=best_r, changes=ch, history=hist, sens=sens, cloud=pts[:400], n_eval=len(cache), feasible=feasible, proposals=propose(kind, base_r, best_r, ch, sens, objective)))


def propose(kind, a, b, ch, sens, obj):
    """数値から組み立てる提案文"""
    out = []
    a, b = ({**x, "q": x.get("q_at_pd") or x["q"]} for x in (a, b))
    d = lambda k: (b[k] / a[k] - 1) * 100
    out.append(dict(rank="結論", text=f"軸動力 {a['P']:.1f} → {b['P']:.1f} kW（{d('P'):+.1f}%）、風量 {a['q']:.2f} → {b['q']:.2f} m³/min（{d('q'):+.1f}%）、比動力 {a['sp']:.3f} → {b['sp']:.3f}（{d('sp'):+.1f}%）"))
    if d("sp") > -1:
        out.append(dict(rank="判断", text="改善は 1% 未満です。計算モデルの誤差より小さいため、現設計の維持を勧めます。"))
    big = sorted([c for c in ch if c["old"]], key=lambda c: -abs(c["new"] / c["old"] - 1))[:3]
    for c in big:
        if abs(c["new"] / c["old"] - 1) > .01:
            out.append(dict(rank="変更", text=f"{c['part']} {c['label']} を {c['old']:g} → {c['new']:g} {c['unit']}（{(c['new'] / c['old'] - 1) * 100:+.1f}%）" + (f"。探索範囲の{c['at']}に達しているため、範囲を広げると更に改善する可能性があります" if c["at"] and d("sp") <= -1 else "")))
    s = [(x, max(abs((x[k]["obj"] / b[obj] - 1)) if x[k] else 0 for k in ("lo", "hi"))) for x in sens]
    s.sort(key=lambda t: -t[1])
    if s and s[0][1] < .005:
        out.append(dict(rank="感度", text="選んだ寸法を ±3% 変えても目的値の変化は 0.5% 未満です。この運転点では寸法より、制約（要求風量・温度など）や運転条件の見直しが効きます。"))
    elif s:
        x = s[0][0]
        out.append(dict(rank="感度", text=f"最も効くのは {x['part']} の {x['label']}（±3% で目的値が最大 {s[0][1] * 100:.1f}% 変化）。" + ("回転数の設定と変動幅を先に確認してください。" if x["part"] == "運転条件" else "製作公差の管理を優先してください。")))
    if kind == "turbo" and b["surge"] < .2:
        out.append(dict(rank="注意", text=f"サージ余裕が {b['surge'] * 100:.0f}% です。サージ点は推定値のため、試運転での確認と防サージ弁の設定が必要です。"))
    for c in b["checks"]:
        if c["state"] == "ng":
            out.append(dict(rank="未達", text=f"{c['name']} が基準外です（{c['val']:.2f} {c['unit']}、基準 {c['lim']}）。"))
    out.append(dict(rank="次の作業", text="採用する場合は「反映」で新しい版を作り、変更した部品の応力解析と図面照合をやり直してください。"))
    return out


def lhs(bounds, n, seed=3):
    lo, hi = np.array(bounds, float).T
    return lo + (hi - lo) * qmc.LatinHypercube(len(lo), seed=seed).random(n)


class RSM:
    """放射基底関数 + 1 次項の応答曲面"""

    def __init__(self, X, y):
        self.m, self.s = X.mean(0), X.std(0) + 1e-12
        Z = (X - self.m) / self.s
        self.Z = Z
        n, d = Z.shape
        r = np.linalg.norm(Z[:, None] - Z[None], axis=2)
        P_ = np.c_[np.ones(n), Z]
        A = np.block([[r ** 3 + 1e-6 * np.eye(n), P_], [P_.T, np.zeros((d + 1, d + 1))]])
        self.w = np.linalg.lstsq(A, np.r_[y, np.zeros(d + 1)], rcond=None)[0]
        self.n = n

    def __call__(self, X):
        Z = (np.atleast_2d(X) - self.m) / self.s
        r = np.linalg.norm(Z[:, None] - self.Z[None], axis=2)
        return r ** 3 @ self.w[:self.n] + np.c_[np.ones(len(Z)), Z] @ self.w[self.n:]


def round_to(p, x):
    if p.snap == "plate":
        return float(min(PLATE_T, key=lambda t: (t < x - 1e-6, abs(t - x))) if x <= max(PLATE_T) else math.ceil(x))
    if p.kind == "int" or p.snap == "int":
        return float(round(x))
    return round(x, 1) if x < 50 else round(x)


def _one(a):
    """FEM 1 点（プロセスプール用）"""
    type_, v, op, mat, case, quality = a
    from ..fem.run import analyze
    try:
        s = analyze(type_, v, op, mat, case, quality)["summary"]
        return dict(ok=True, s=s["p99"], smax=s["vmax"], mass=s["mass"], u=s["umax"], allow=s["allow"], sy=s["sy"])
    except Exception as e:
        return dict(ok=False, err=str(e))


def strength(type_, values, op, material, keys, ranges, case=0, sf=1.0, umax=None, n=None, pool=None, progress=None, quality="coarse", peak_ratio=1.0):
    """質量最小化。制約: 一般応力 ≦ 許容/ sf、最大応力 ≦ 降伏/ peak、変位 ≦ umax"""
    cls = REGISTRY[type_]
    P_ = {p.key: p for p in cls.params}
    v0 = cls.clean(values)
    if not 1 <= len(keys) <= 4:
        raise ValueError("設計変数は 1〜4 個選んでください")
    b = []
    for k in keys:
        lo, hi = ranges.get(k) or (v0[k] * .6, v0[k] * 1.4)
        b.append((max(lo, P_[k].lo), min(hi, P_[k].hi)))
        if b[-1][0] >= b[-1][1]:
            raise ValueError(f"{P_[k].label} の範囲が不正です")
    d = len(keys)
    n = n or (4 + 4 * d)
    X = np.vstack([[v0[k] for k in keys], lhs(b, n)])
    feas, vs = [], []
    for x in X:
        try:
            vs.append(cls.clean({**v0, **{k: P_[k].coerce(q) for k, q in zip(keys, x)}}))
            feas.append(True)
        except ValueError:
            vs.append(None)
            feas.append(False)
    run_ = lambda V: [f.result() for f in [pool.submit(_one, (type_, v, op, material, case, quality)) for v in V]] if pool else [_one((type_, v, op, material, case, quality)) for v in V]
    ok_i = [i for i, f in enumerate(feas) if f]
    if len(ok_i) < d + 3:
        raise ValueError("形状が成立する組合せが少なすぎます。範囲を狭めてください")
    res = {}
    done = 0
    for s in range(0, len(ok_i), 3):
        ch = ok_i[s:s + 3]
        for i, r in zip(ch, run_([vs[i] for i in ch])):
            res[i] = r
        done += len(ch)
        if progress:
            progress(.75 * done / len(ok_i), f"応力解析 {done}/{len(ok_i)} 点")
    good = [i for i in ok_i if res[i]["ok"]]
    if len(good) < d + 3:
        raise ValueError("解析に成功した点が少なすぎます: " + next((r["err"] for r in res.values() if not r["ok"]), ""))
    XX = np.array([[vs[i][k] for k in keys] for i in good], float)
    f = lambda k: np.array([res[i][k] for i in good])
    al, sy = res[good[0]]["allow"] / sf, res[good[0]]["sy"] / peak_ratio
    tried = []
    best = None
    for it in range(4):                                                  # 予測最適 → FEM 確認 → 追加学習
        Ms, Ss, Ps, Us = RSM(XX, f("mass")), RSM(XX, np.log(f("s"))), RSM(XX, np.log(f("smax"))), RSM(XX, np.log(np.maximum(f("u"), 1e-9)))
        C = np.vstack([lhs(b, 6000, 11 + it), XX])
        gen, pk, um = np.exp(Ss(C)), np.exp(Ps(C)), np.exp(Us(C))
        viol = np.maximum(gen / al - 1, 0) + np.maximum(pk / sy - 1, 0) + (np.maximum(um / umax - 1, 0) if umax else 0)
        order = np.lexsort((Ms(C), np.round(viol, 3)))
        pick = None
        for j in order[:400]:
            r = {k: P_[k].coerce(min(max(round_to(P_[k], q), P_[k].lo), P_[k].hi)) for k, q in zip(keys, C[j])}
            t = tuple(r.values())
            if t in tried:
                continue
            try:
                vv = cls.clean({**v0, **r})
            except ValueError:
                continue
            pick = vv
            tried.append(t)
            break
        if pick is None:
            break
        r = run_([pick])[0]
        if progress:
            progress(.78 + .05 * it, f"最適候補を確認しています {it + 1}/4")
        if not r["ok"]:
            continue
        ix = len(X) + it
        res[ix] = r
        vs.extend([None] * (ix + 1 - len(vs)))
        vs[ix] = pick
        good.append(ix)
        XX = np.vstack([XX, [pick[k] for k in keys]])
    ok = lambda r: r["s"] <= al * 1.001 and r["smax"] <= sy * 1.001 and (not umax or r["u"] <= umax * 1.001)
    rank = sorted(good, key=lambda i: (not ok(res[i]), res[i]["mass"] if ok(res[i]) else res[i]["s"] / al))
    best = rank[0]
    b0 = res.get(0) if res.get(0, {}).get("ok") else None
    rows = [dict(x={k: vs[i][k] for k in keys}, mass=res[i]["mass"], s=res[i]["s"], smax=res[i]["smax"], u=res[i]["u"], ok=ok(res[i]), base=i == 0, best=i == best) for i in good]
    Ss, Ms = RSM(XX, np.log(f("s"))), RSM(XX, f("mass"))
    xb = np.array([vs[best][k] for k in keys], float)
    sens = []
    for j, k in enumerate(keys):
        q = np.linspace(b[j][0], b[j][1], 15)
        Q = np.tile(xb, (15, 1))
        Q[:, j] = q
        sens.append(dict(key=k, label=P_[k].label, x=q.tolist(), s=np.exp(Ss(Q)).tolist(), mass=Ms(Q).tolist()))
    r = res[best]
    ch = [dict(key=k, label=P_[k].label, unit=P_[k].unit, old=v0[k], new=vs[best][k], at="下限" if vs[best][k] <= b[j][0] * 1.005 else ("上限" if vs[best][k] >= b[j][1] * .995 else "")) for j, k in enumerate(keys)]
    pr = []
    if ok(r):
        if b0:
            pr.append(dict(rank="結論", text=f"質量 {b0['mass']:.1f} → {r['mass']:.1f} kg（{(r['mass'] / b0['mass'] - 1) * 100:+.1f}%）。一般部応力 {b0['s']:.0f} → {r['s']:.0f} MPa（許容 {al:.0f}）、最大応力 {r['smax']:.0f} MPa（降伏 {r['sy']:.0f}）"))
            if r["mass"] > .98 * b0["mass"] and ok(b0):
                pr.append(dict(rank="判断", text="軽量化の余地は 2% 未満です。現寸法の維持を勧めます。"))
            if not ok(b0):
                pr.append(dict(rank="注意", text="現寸法は制約を満たしていません。提案寸法への変更、または材料の変更を検討してください。"))
    else:
        pr.append(dict(rank="未達", text="指定範囲では制約を満たす寸法が見つかりませんでした。範囲を広げる、材料を強くする、荷重を見直す、のいずれかが必要です。"))
    for c in ch:
        if abs(c["new"] - c["old"]) > 1e-6:
            pr.append(dict(rank="変更", text=f"{c['label']} {c['old']:g} → {c['new']:g} {c['unit']}" + (f"（範囲の{c['at']}）" if c["at"] and d("sp") <= -1 else "")))
    pr.append(dict(rank="次の作業", text="粗いメッシュでの結果です。採用前に「細かい」で応力解析をやり直し、鋳造・溶接の最小肉厚、腐れ代、剛性、騒音を確認してください。"))
    return system.clean(dict(mode="strength", base=b0, best={**r, "ok": ok(r)}, changes=ch, rows=rows, sens=sens, allow=al, sy=sy, proposals=pr, n_eval=len(good), failed=len(ok_i) + len(tried) - len(good)))
