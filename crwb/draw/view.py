"""図面ビューと寸法の定義（部品側から使う宣言）。座標は各ビューの 2D 座標 [mm]"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class View:
    id: str
    title: str
    normal: tuple                 # 視線の手前向き（投影面の法線）
    xdir: tuple                   # 紙面右向き
    section: tuple | None = None  # 切断面が通る点。手前側を取り除く
    dims: list = field(default_factory=list)
    hidden: bool = True
    axis: list = field(default_factory=list)       # 中心線 [(p,q)]
    circles: list = field(default_factory=list)    # 中心線の円（直径）


def lin(p, q, key=None, side="bottom", ref=None, level=1, tol="", text=None):
    """水平/垂直寸法。side=top/bottom は x 方向、left/right は y 方向の距離"""
    return dict(k="lin", p=p, q=q, key=key, side=side, ref=ref, level=level, tol=tol, text=text)


def dia(x, d, key=None, tol="", side="right", y0=0.0, level=1):
    """軸方向 x の位置で軸に直角に測る直径寸法。側面の外へ引き出す"""
    return dict(k="dia", x=x, d=d, key=key, tol=tol, side=side, y0=y0, level=level)


def rad(c, r, ang, key=None):
    return dict(k="rad", c=c, r=r, ang=ang, key=key)


def note(p, text, at=None, key=None):
    return dict(k="note", p=p, text=text, at=at, key=key)


TRI = (("front", "正面図", (0, -1, 0), (1, 0, 0), 0, 2), ("top", "平面図", (0, 0, 1), (1, 0, 0), 0, 1), ("side", "右側面図", (1, 0, 0), (0, 1, 0), 1, 2))


def three_views(bb, front=(), top=(), side=(), axis=None):
    """正面・平面・右側面。全体寸法を自動で入れ、front/top/side に渡した寸法を加える"""
    lo, hi = (bb.xmin, bb.ymin, bb.zmin), (bb.xmax, bb.ymax, bb.zmax)
    out = []
    for (id_, t, n, x, i, j), ex in zip(TRI, (front, top, side)):
        d = list(ex)
        lv = 1 + max([q["level"] for q in d if q["k"] == "lin" and q["side"] == "bottom"] or [0])
        lr = 1 + max([q["level"] for q in d if q["k"] == "lin" and q["side"] == "right"] or [0])
        if id_ == "front":
            d += [lin((lo[0], lo[2]), (hi[0], lo[2]), None, side="bottom", level=lv), lin((hi[0], lo[2]), (hi[0], hi[2]), None, side="right", level=lr)]
        elif id_ == "side":
            d += [lin((lo[1], lo[2]), (hi[1], lo[2]), None, side="bottom", level=lv)]
        out.append(View(id_, t, n, x, hidden=False, dims=d, axis=list((axis or {}).get(id_, []))))
    return out


def path_views(P, m, label, key="path"):
    """経路部品（配管・チューブ・ケーブル）の三面図。曲がり点の間隔を直列に、全長を並列に記入する。
    P: 経路点、m: 外形の張出し、label: 引出し文字"""
    lo, hi = [min(p[k] for p in P) for k in range(3)], [max(p[k] for p in P) for k in range(3)]
    out = []
    for id_, t, n, x, i, j in TRI:
        a = [((p[i], p[j]), (q[i], q[j])) for p, q in zip(P, P[1:]) if abs(p[i] - q[i]) + abs(p[j] - q[j]) > 1]
        if not a and out:
            continue
        d = []
        for ax, side, ref in ((0, "bottom", lo[j] - m), (1, "right", hi[i] + m)):
            k = (i, j)[ax]
            c = []
            for p in P:
                if all(abs(p[k] - u[k]) > 1 for u in c):
                    c.append(p)
            c.sort(key=lambda p: p[k])
            for p, q in zip(c, c[1:]):
                d.append(lin((p[i], p[j]), (q[i], q[j]), key, side=side, ref=ref, text=f"{abs(q[k] - p[k]):.0f}"))
            if len(c) > 2:
                d.append(lin((c[0][i], c[0][j]), (c[-1][i], c[-1][j]), key, side=side, ref=ref, level=2, text=f"{c[-1][k] - c[0][k]:.0f}"))
        if id_ == "front":
            p, q = max(zip(P, P[1:]), key=lambda s: abs(s[0][i] - s[1][i]) + abs(s[0][j] - s[1][j]))
            d.append(note(((p[i] + q[i]) / 2, (p[j] + q[j]) / 2), label, at=(lo[i], hi[j] + 2.2 * m + 40), key="dn"))
        out.append(View(id_, t, n, x, hidden=False, dims=d, axis=a))
    return out


def complete_three(views):
    """正面図を基準に、足りない外形図（正面・平面・右側面）を補う。断面図は残す"""
    import numpy as np
    f = views[0]
    n, x = np.array(f.normal, float), np.array(f.xdir, float)
    u = np.cross(n, x)
    ext = [v for v in views if not v.section]
    has = lambda d: any(np.dot(v.normal, d) > .99 for v in ext)
    out = list(views)
    tp = lambda a: tuple(float(round(c, 9)) + 0.0 for c in a)
    if f.section and not has(n):
        out.insert(0, View("front", "正面図", f.normal, f.xdir, hidden=False, axis=f.axis))
    if not (has(u) or has(-u)):
        out.append(View("top", "平面図", tp(u), tp(x), hidden=False))
    if not (has(x) or has(-x)):
        out.append(View("side_r", "右側面図", tp(x), tp(-n), hidden=False))
    return out
