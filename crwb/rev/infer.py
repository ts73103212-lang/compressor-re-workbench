"""寸法の推論: 複数の根拠（実測・図面・写真・点群・AI・規格）を不確かさで重み付けして統合する"""
from __future__ import annotations
import math
from ..core import REGISTRY, SOURCES
from ..standards import BOLT_HOLE, DN, FLANGE, PIPE, PLATE_T


def grid(p, x):
    """値 x の近くにある規格・慣用寸法の候補"""
    if p.snap == "plate":
        return list(PLATE_T)
    if p.snap == "bolt_hole":
        return sorted(BOLT_HOLE.values())
    if p.snap == "int" or p.kind == "int":
        return [math.floor(x), math.ceil(x)] if x != int(x) else [x - 1, x, x + 1]
    if p.unit == "mm" and x >= 40:                                       # 切削・鋳造品の丸い数値
        s = 5 if x < 200 else 10
        return [s * math.floor(x / s), s * math.ceil(x / s)]
    return []


def snap(p, mu, sg, prior=.8):
    """規格値への丸め。戻り: (値, 確率) or None。候補ごとの事後確率と「規格外」の仮説を比べる"""
    g = sorted(set(float(a) for a in grid(p, mu) if p.lo <= a <= p.hi))
    if not g or not sg or p.kind == "choice":
        return None
    strong = p.snap in ("plate", "bolt_hole", "int") or p.kind == "int"
    pr = prior if strong else .35
    s = max(sg, 1e-9)
    near = sorted(g, key=lambda a: abs(a - mu))[:6]
    span = max((max(g) - min(g)) / max(len(g) - 1, 1), abs(near[0] - near[-1]) / max(len(near) - 1, 1), 1e-6)
    pdf = lambda a: math.exp(-.5 * ((mu - a) / s) ** 2) / (s * 2.5066)
    w = {a: pr * pdf(a) for a in near}
    bg = (1 - pr) / span                                                 # 規格外の値が一様に現れる密度
    tot = sum(w.values()) + bg
    b = max(w, key=w.get)
    q = w[b] / tot
    return (b, q) if q > .5 else None


def fuse(type_, key, ev, use_snap=True, prefer="real"):
    """ev: [dict(src, value, sigma, note)]。戻り: dict(value, sigma, src, status, detail, snap)
    status: ok / check(要確認: 根拠どうしが矛盾) / none"""
    p = next(q for q in REGISTRY[type_].params if q.key == key)
    ev = [dict(e) for e in ev if e.get("value") is not None]
    if not ev:
        return None
    order = ["manual", "drawing", "scan", "photo", "ai", "assumed"]
    if p.kind == "choice" or p.kind == "int":
        ev.sort(key=lambda e: order.index(e["src"]) if e["src"] in order else 9)
        vals = {str(e["value"]) for e in ev if e["src"] != "assumed"}
        b = ev[0]
        return dict(value=p.coerce(b["value"]), sigma=0.0, src=b["src"], status="check" if len(vals) > 1 else "ok", detail=("根拠で値が分かれています: " + " / ".join(f"{SOURCES[e['src']][0]} {e['value']}" for e in ev)) if len(vals) > 1 else "", evidence=ev, snap=None)
    for e in ev:
        e["value"] = float(e["value"])
        if not e.get("sigma"):
            e["sigma"] = max(SOURCES[e["src"]][1] * abs(e["value"]), .02)
    real = [e for e in ev if e["src"] != "assumed"] or ev
    bad = []
    for i, a in enumerate(real):
        for b in real[i + 1:]:
            z = abs(a["value"] - b["value"]) / math.hypot(a["sigma"], b["sigma"])
            if z > 3:
                bad.append(dict(a=a["src"], b=b["src"], z=z, diff=b["value"] - a["value"]))
    if bad:                                                              # 矛盾は平均しない。現物（または図面）側の根拠だけで値を決める
        phys = [e for e in real if e["src"] in ("manual", "scan", "photo")]
        if prefer == "real" and phys and len(phys) < len(real):
            r = fuse(type_, key, phys, use_snap, prefer)
            t = dict(value=r["value"], sigma=r["sigma"], src=r["src"])
        else:
            real.sort(key=lambda e: order.index(e["src"]) if e["src"] in order else 9)
            t = real[0]
        d = max(bad, key=lambda q: q["z"])
        return dict(value=t["value"], sigma=t["sigma"], src=t["src"], status="check", evidence=ev, conflicts=bad, snap=None,
                    detail=f"{SOURCES[d['a']][0]}と{SOURCES[d['b']][0]}が {d['diff']:+.2f} {p.unit} 違います（{d['z']:.1f}σ）。現物の改造・摩耗、図面違い、写真の合わせ間違いを確認してください。いまは{'現物' if t['src'] != 'drawing' else '図面'}側の {t['value']:.2f} を採っています")
    W = sum(1 / e["sigma"] ** 2 for e in real)
    mu, sg = sum(e["value"] / e["sigma"] ** 2 for e in real) / W, W ** -.5
    main = max(real, key=lambda e: 1 / e["sigma"])
    out = dict(value=mu, sigma=sg, src=main["src"], status="ok", evidence=ev, snap=None, detail=" + ".join(f"{SOURCES[e['src']][0]} {e['value']:.2f}±{2 * e['sigma']:.2f}" for e in real))
    if use_snap and main["src"] not in ("manual", "drawing", "assumed"):
        s = snap(p, mu, sg)
        if s:
            out["snap"] = dict(value=s[0], prob=s[1])
            if s[1] > .9:
                out.update(value=s[0], src="standard", sigma=max((1 - s[1]) * sg, 1e-3), detail=out["detail"] + f" → 規格・慣用値 {s[0]:g}（確からしさ {s[1] * 100:.0f}%）")
    if main["src"] == "drawing" and not any(e["src"] in ("photo", "scan", "manual") for e in real):
        out["detail"] += "（現物との照合は未実施）"
    return out


def flange_from(od=None, pcd=None, n=None, dh=None, t=None):
    """測った寸法から JIS フランジの呼び径と呼び圧力を推定"""
    r = []
    for cls, T in FLANGE.items():
        for dn, (D, C, N, H, th) in T.items():
            e, m = 0.0, 0
            for a, b, s in ((od, D, .008), (pcd, C, .008), (dh, H, .05), (t, th, .06)):
                if a:
                    e += ((a - b) / (s * b + 1)) ** 2
                    m += 1
            if n:
                e += 0 if int(n) == N else 25
                m += 1
            if m:
                r.append(dict(dn=dn, cls=cls, chi2=e, score=math.exp(-.5 * e), dims=dict(od=D, pcd=C, n=N, dh=H, t=th)))
    r.sort(key=lambda q: q["chi2"])
    s = sum(q["score"] for q in r) or 1
    for q in r:
        q["prob"] = q["score"] / s
    return r[:5]


def compare(type_, model, drawing, photo, tol=.01):
    """図面・写真（点群）・モデルの比較表。drawing/photo: {key: dict(value, sigma)}"""
    rows = []
    for p in REGISTRY[type_].params:
        d, q, m = drawing.get(p.key), photo.get(p.key), model.get(p.key)
        if not d and not q:
            continue
        r = dict(key=p.key, label=p.label, unit=p.unit, model=m, drawing=d and d["value"], photo=q and q["value"], sigma=q and q.get("sigma"))
        if d and q:
            if p.kind == "float":
                sg = math.hypot(q.get("sigma") or 0, d.get("sigma") or .0015 * abs(d["value"]))
                df = q["value"] - d["value"]
                z = abs(df) / max(sg, 1e-9)
                r.update(diff=df, z=z, state="ok" if z < 2 else ("warn" if z < 3.5 else "ng"))
                r["text"] = {"ok": "一致", "warn": "差あり（誤差の範囲をやや超える）", "ng": "不一致。改造・摩耗・図面違いの可能性"}[r["state"]]
            else:
                same = str(q["value"]) == str(d["value"])
                r.update(diff=None, z=None, state="ok" if same else "ng", text="一致" if same else "不一致。現物を確認")
        else:
            r.update(diff=None, z=None, state="none", text="図面のみ" if d else "写真・点群のみ")
        rows.append(r)
    return rows
