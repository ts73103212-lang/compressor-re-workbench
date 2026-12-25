"""図面 1 枚の構成: ビュー配置（第三角法）、尺度の自動選択、寸法・注記の配置、図枠・表題欄。
座標は紙面 mm。出力は export.py（PDF / DXF / SVG）が受け持つ"""
from __future__ import annotations
import datetime, math, re, unicodedata
import numpy as np
from ..core import REGISTRY, SOURCES, build_shape, key_of
from ..standards import MATERIALS
from . import hlr
from .en import T

PAPER = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}
SCALES = [(10, 1), (5, 1), (4, 1), (3, 1), (2.5, 1), (2, 1), (1.5, 1), (1, 1), (1, 1.5), (1, 2), (1, 2.5), (1, 3), (1, 4), (1, 5), (1, 6), (1, 8), (1, 10), (1, 15), (1, 20), (1, 25), (1, 30), (1, 40), (1, 50), (1, 60), (1, 75), (1, 80), (1, 100)]
# 層: (線幅 mm, 線種, 色)
LAYERS = {"細線": (.18, None, "#374151"), "かくれ線": (.25, (2.6, 1.3), "#6b7280"), "中心線": (.18, (8, 1.4, 1, 1.4), "#b45309"), "寸法": (.18, None, "#1d4ed8"), "推定寸法": (.18, None, "#c2410c"),
          "ハッチング": (.13, None, "#64748b"), "図枠": (.6, None, "#111827"), "罫線": (.18, None, "#111827"), "文字": (.18, None, "#111827"), "切断線": (.35, (8, 1.4, 1, 1.4), "#7c3aed"), "外形線": (.5, None, "#111827")}
UNSURE = ("assumed", "ai", "photo", "scan", "standard")
TH = 3.0                                                                  # 寸法文字高さ
POLY = {"screw_male", "screw_female", "cylinder"}


def tw(s, h=TH):
    """文字列の幅の見積り"""
    return sum((1.0 if unicodedata.east_asian_width(c) in "WFA" else .56) for c in str(s)) * h


def fmt(x):
    return f"{x:.2f}".rstrip("0").rstrip(".") if abs(x) < 1000 else f"{x:.1f}".rstrip("0").rstrip(".")


class Items(list):
    """描画要素の並び。d は寸法番号（DXF では実寸法図形に置き換える）"""
    d = None

    def line(s, a, b, l):
        s.append(dict(t="line", a=(float(a[0]), float(a[1])), b=(float(b[0]), float(b[1])), l=l, d=s.d))

    def poly(s, p, l, close=False):
        s.append(dict(t="poly", p=[(float(x), float(y)) for x, y in p], l=l, close=close, d=s.d))

    def arc(s, c, r, a0, a1, l):
        s.append(dict(t="arc", c=(float(c[0]), float(c[1])), r=float(r), a0=float(a0), a1=float(a1), l=l, d=s.d))

    def text(s, x, y, txt, h=TH, al="c", rot=0, l="文字", bold=False, raw=False):
        """al: l/c/r。y は文字の下端。図面の文字は英語にする（raw=True は利用者が入力した文字なのでそのまま）"""
        s.append(dict(t="text", x=float(x), y=float(y), s=str(txt) if raw else T(txt), h=h, al=al, rot=rot, l=l, bold=bold, d=s.d))

    def fill(s, p, l):
        s.append(dict(t="fill", p=[(float(x), float(y)) for x, y in p], l=l, d=s.d))

    def arrow(s, tip, ang, l, L=2.6):
        c, k = math.cos(ang), math.sin(ang)
        x, y = tip
        w = L * .17
        s.fill([(x, y), (x - L * c + w * k, y - L * k - w * c), (x - L * c - w * k, y - L * k + w * c)], l)

    def bounds(s):
        X, Y = [], []
        for i in s:
            t = i["t"]
            if t == "line":
                q = [i["a"], i["b"]]
            elif t in ("poly", "fill"):
                q = i["p"]
            elif t == "arc":
                n = max(3, int((i["a1"] - i["a0"]) / 15) + 2)
                q = [(i["c"][0] + i["r"] * math.cos(math.radians(a)), i["c"][1] + i["r"] * math.sin(math.radians(a))) for a in np.linspace(i["a0"], i["a1"], n)]
            else:
                q = text_box(i)
            X += [p[0] for p in q]
            Y += [p[1] for p in q]
        return (min(X), min(Y), max(X), max(Y)) if X else (0, 0, 0, 0)

    def moved(s, dx, dy):
        o = Items()
        m = lambda p: (p[0] + dx, p[1] + dy)
        for i in s:
            j = dict(i)
            for k in ("a", "b", "c"):
                if k in j and j["t"] != "text":
                    j[k] = m(j[k])
            if "p" in j:
                j["p"] = [m(p) for p in j["p"]]
            if j["t"] == "text":
                j["x"] += dx
                j["y"] += dy
            o.append(j)
        return o


def text_box(i):
    w, h = tw(i["s"], i["h"]), i["h"]
    x0 = {"l": 0, "c": -w / 2, "r": -w}[i["al"]]
    c, s = math.cos(math.radians(i["rot"])), math.sin(math.radians(i["rot"]))
    return [(i["x"] + x * c - y * s, i["y"] + x * s + y * c) for x, y in ((x0, -.2 * h), (x0 + w, -.2 * h), (x0 + w, h), (x0, h))]


def _overlap(a, b, m=.6):
    return a[0] < b[2] + m and b[0] < a[2] + m and a[1] < b[3] + m and b[1] < a[3] + m


class ViewLayout:
    """1 ビューを尺度 s で紙面寸法に展開（原点 = モデル原点）"""

    def __init__(s, view, geo, scale, meta, extra_circles=True):
        s.v, s.g, s.k = view, geo, scale
        s.meta = meta or {}
        s.it = Items()
        s.dims = []
        s.boxes = []
        k = scale
        s.bb = tuple(x * k for x in geo["bbox"])
        s._geometry()
        s._dims()
        s._notes()
        s.box = s.it.bounds()

    def _geometry(s):
        k, it = s.k, s.it
        P = lambda p: (p[0] * k, p[1] * k)

        def put(L, l):
            for e in L:
                if e[0] == "L":
                    it.line(P(e[1]), P(e[2]), l)
                elif e[0] == "A":
                    it.arc(P(e[1]), e[2] * k, e[3], e[4], l)
                else:
                    it.poly([P(q) for q in e[1]], l)
        s.hatch_polys = [[P(q) for q in p] for p in s.g["faces"]]
        for a, b in hlr.hatch(s.hatch_polys, 2.6):
            it.append(dict(t="line", a=a, b=b, l="ハッチング", d="hatch"))
        put(s.g["hid"], "かくれ線")
        put(s.g["smooth"], "細線")
        put(s.g["vis"], "外形線")
        for a, b in s.v.axis:
            a, b = np.array(P(a)), np.array(P(b))
            d = (b - a) / max(np.linalg.norm(b - a), 1e-9) * 3
            it.line(a - d, b + d, "中心線")
        for d in s.v.circles:
            it.arc((0, 0), d / 2 * k, 0, 360, "中心線")

    def _layer(s, key):
        src = (s.meta.get(key) or {}).get("src")
        return ("推定寸法", "*") if src in UNSURE else ("寸法", "")

    def _dims(s):
        k, x0, y0, x1, y1 = s.k, *s.bb
        rows = {q: [] for q in ("top", "bottom", "left", "right")}
        todo = []
        for d in s.v.dims:
            if d["k"] not in ("lin", "dia"):
                continue
            ly, mk = s._layer(d["key"])
            if d["k"] == "dia":
                p, q = (d["x"], d["y0"] - d["d"] / 2), (d["x"], d["y0"] + d["d"] / 2)
                side, val, pre, ref = d["side"], d["d"], "φ", None
            else:
                p, q, side, ref, pre = d["p"], d["q"], d["side"], d["ref"], ""
                val = abs(q[0] - p[0]) if side in ("top", "bottom") else abs(q[1] - p[1])
            if val < 1e-6:
                continue
            txt = T(d.get("text") or "") or pre + fmt(val)
            tol = (" " + T(d["tol"])) if d["tol"] else ""
            i = 0 if side in ("top", "bottom") else 1
            a, b = (p, q) if p[i] <= q[i] else (q, p)
            pa, pb = (a[0] * k, a[1] * k), (b[0] * k, b[1] * k)
            L, w = pb[i] - pa[i], tw(txt + tol + mk) + 1.6
            inside = L >= w + 1
            arr_out = L < 7
            lo, hi = pa[i], pb[i]
            if inside:
                ext = (lo - (5 if arr_out else 0), hi + (5 if arr_out else 0))
            else:                                                         # 入らない時は端の外側に文字を出す
                ext = (lo - 5, hi + 4 + w)
            todo.append(dict(side=side, pa=pa, pb=pb, lo=lo, hi=hi, ext=ext, L=L, txt=txt, tol=tol, mk=mk, ly=ly, inside=inside, out=arr_out or not inside, lv=d["level"], ref=None if ref is None else ref * k, i=i, val=val, raw=T(d.get("text") or ""), pre=pre, key=d["key"], w=w))
        todo.sort(key=lambda t: (t["lv"], t["L"]))
        for t in todo:
            R, r = rows[t["side"]], 0
            while True:
                if r >= len(R):
                    R.append([])
                alt = []
                if not t["inside"]:                                       # 左右どちらかに出せれば段を増やさない
                    alt = [(t["ext"], 1), ((t["lo"] - 4 - t["w"], t["hi"] + 5), -1)]
                else:
                    alt = [(t["ext"], 0)]
                hit = next(((e, sg) for e, sg in alt if not any(e[0] < o[1] - .05 and o[0] < e[1] - .05 for o in R[r])), None)
                if hit:
                    t["ext"], t["sg"] = hit
                    R[r].append(hit[0])
                    t["row"] = r
                    break
                r += 1
        for n, t in enumerate(todo):
            s._draw(t, n)

    def _draw(s, t, n):
        x0, y0, x1, y1 = s.bb
        it = s.it
        it.d = n
        side, i, ly = t["side"], t["i"], t["ly"]
        off = 9 + 7 * t["row"]
        sg = 1 if side in ("top", "right") else -1
        edge = {"top": y1, "bottom": y0, "right": x1, "left": x0}[side]
        base = edge + sg * off
        at = lambda u, w: (u, w) if i == 0 else (w, u)                    # u: 寸法方向, w: 直角方向
        lo, hi = t["lo"], t["hi"]
        for pt, u in ((t["pa"], lo), (t["pb"], hi)):
            st = pt[1 - i]
            if t["ref"] is not None and sg * (t["ref"] - st) > 0:
                st = t["ref"]
            it.line(at(u, st + sg * 1), at(u, base + sg * 1.6), ly)
        a = 0 if i == 0 else math.pi / 2
        if t["out"]:
            it.line(at(lo - 5, base), at(lo, base), ly)
            it.line(at(hi, base), at(hi + 5, base), ly)
            it.line(at(lo, base), at(hi, base), ly)
            it.arrow(at(lo, base), a, ly)
            it.arrow(at(hi, base), a + math.pi, ly)
        else:
            it.line(at(lo, base), at(hi, base), ly)
            it.arrow(at(lo, base), a + math.pi, ly)
            it.arrow(at(hi, base), a, ly)
        txt = t["txt"] + t["tol"] + t["mk"]
        if t["inside"]:
            u = (lo + hi) / 2
        elif t["sg"] > 0:
            u = hi + 4 + t["w"] / 2
            it.line(at(hi, base), at(hi + 4 + t["w"], base), ly)
        else:
            u = lo - 4 - t["w"] / 2
            it.line(at(lo, base), at(lo - 4 - t["w"], base), ly)
        if i == 0:
            it.text(u, base + .8, txt, l=ly)
        else:
            it.text(base - .8, u, txt, rot=90, l=ly)
        s.boxes.append(_bb(text_box(it[-1])))
        it.d = None
        s.dims.append(dict(n=n, p1=t["pa"], p2=t["pb"], base=at(lo, base), ang=0 if i == 0 else 90, text=(t["raw"] or t["pre"] + "<>") + t["tol"] + t["mk"], l=ly, mid=(u, base + .8 + TH / 2) if i == 0 else (base - .8 - TH / 2, u)))

    def _notes(s):
        k, it = s.k, s.it
        x0, y0, x1, y1 = s.bb
        full = it.bounds()
        n = 0
        for d in s.v.dims:
            if d["k"] == "rad":
                a = math.radians(d["ang"])
                c = (d["c"][0] * k, d["c"][1] * k)
                p = (c[0] + d["r"] * k * math.cos(a), c[1] + d["r"] * k * math.sin(a))
                txt, tgt = "R" + fmt(d["r"]), (p[0] + 14 * math.cos(a), p[1] + 14 * math.sin(a))
            elif d["k"] == "note":
                p = (d["p"][0] * k, d["p"][1] * k)
                txt = T(d["text"])
                tgt = (d["at"][0] * k, d["at"][1] * k) if d["at"] else None
            else:
                continue
            ly, mk = s._layer(d["key"])
            txt += mk
            w = tw(txt) + 1.5
            if tgt is None:                                               # 引出し線なし: 図の下に置く
                b = it.bounds()
                it.text((x0 + x1) / 2, b[1] - 7, txt, l=ly)
                s.boxes.append(_bb(text_box(it[-1])))
                continue
            right = tgt[0] >= p[0]
            best = None
            # 図形の外で、文字や寸法と重ならない場所を探す
            for dy in sorted(np.arange(-60, 61, 4), key=abs):
                for dx in (0, 6, 12, 20, 30, 42):
                    X = tgt[0] + (dx if right else -dx)
                    Y = tgt[1] + dy
                    if x0 - 3 < X < x1 + 3 and y0 - 3 < Y < y1 + 3:
                        X = x1 + 4 if right else x0 - 4
                    r = (X, Y - 1, X + w, Y + TH + 1) if right else (X - w, Y - 1, X, Y + TH + 1)
                    if r[0] < x1 + 1 and r[2] > x0 - 1 and r[1] < y1 + 1 and r[3] > y0 - 1:
                        continue
                    hit = sum(_overlap(r, b) for b in s.boxes) * 50 + sum(_cross(r, q) for q in it if q["l"] in ("寸法", "推定寸法") and q["t"] == "line") * 12
                    c = hit + abs(dy) * .4 + dx * .5 + max(0, full[1] - r[1]) * .2 + max(0, r[3] - full[3]) * .2
                    if best is None or c < best[0]:
                        best = (c, X, Y, r)
            if best is None:
                Y = y1 + 8 + 6 * n
                X = tgt[0]
                best = (0, X, Y, (X, Y - 1, X + w, Y + TH + 1) if right else (X - w, Y - 1, X, Y + TH + 1))
            _, X, Y, r = best
            it.line(p, (X, Y), ly)
            it.line((X, Y), (X + w, Y) if right else (X - w, Y), ly)
            it.arrow(p, math.atan2(p[1] - Y, p[0] - X), ly)
            it.text(X + .7 if right else X - .7, Y + .8, txt, al="l" if right else "r", l=ly)
            s.boxes.append(r)
            n += 1


def _bb(q):
    return min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)


def _cross(r, q):
    """線分が矩形を通るか"""
    (ax, ay), (bx, by) = q["a"], q["b"]
    t0, t1 = 0.0, 1.0
    for d, a, lo, hi in ((bx - ax, ax, r[0], r[2]), (by - ay, ay, r[1], r[3])):
        if abs(d) < 1e-9:
            if not lo < a < hi:
                return False
            continue
        u, v = (lo - a) / d, (hi - a) / d
        t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
    return t0 < t1


def geometry(type_, values, three=False):
    """各ビューの投影図形（ディスクに保存して再利用）"""
    from ..geom import _disk
    v = REGISTRY[type_].clean(values)

    def fn():
        sh = build_shape(type_, v)
        return [_project(sh, type_, v, w) for w in views_of(type_, v, three)]
    return _disk(("h6" if three else "h5") + key_of(type_, v), fn)


def views_of(type_, v, three):
    from .view import complete_three
    w = REGISTRY[type_].views(v)
    return complete_three(w) if three else w


def _project(sh, type_, v, w):
    """面から厳密に求める。曲面が多い部品と、うまく求まらない形はメッシュから求める"""
    if not (REGISTRY[type_].poly and not w.section):
        try:
            return hlr.project(sh, w, type_ in POLY)
        except Exception:
            if w.section:
                raise
    from ..geom import fine_mesh, mesh_of
    from . import meshline
    return meshline.project([mesh_of(type_, v) if REGISTRY[type_].poly else fine_mesh(type_, v)], w)


def _up(v):
    return np.cross(v.normal, v.xdir)


def _arrange(views, L, mode):
    """各ビュー原点の配置（紙面 mm、左下基準ではなく相対）と全体 bbox"""
    pos = {0: (0.0, 0.0)}
    G = 12
    f = views[0]
    boxes = {0: L[0].box}
    row = [0]
    for i in range(1, len(views)):
        v, b = views[i], L[i].box
        nu, nr = float(np.dot(v.normal, _up(f))), float(np.dot(v.normal, f.xdir))
        al = lambda: 0.0 if np.dot(v.xdir, f.xdir) > .9 else (L[0].box[0] + L[0].box[2]) / 2 - (b[0] + b[2]) / 2
        if not v.section and abs(nu) > .9 or mode == "col":
            if not v.section and nu > .9:
                y = max(q[3] for q in boxes.values()) + G - b[1]
            else:
                y = min(q[1] for q in boxes.values()) - G - b[3]
            pos[i] = (al(), y)
        else:
            x = max(boxes[j][2] for j in row) + G - b[0]
            same = np.dot(_up(v), _up(f)) > .9
            pos[i] = (x, 0.0 if same else (L[0].bb[1] + L[0].bb[3]) / 2 - (L[i].bb[1] + L[i].bb[3]) / 2)
            row.append(i)
        boxes[i] = (b[0] + pos[i][0], b[1] + pos[i][1], b[2] + pos[i][0], b[3] + pos[i][1])
    tot = (min(b[0] for b in boxes.values()), min(b[1] for b in boxes.values()) - 9, max(b[2] for b in boxes.values()), max(b[3] for b in boxes.values()))
    return pos, tot


class Sheet:
    def __init__(s, paper="A3"):
        s.paper = paper
        s.w, s.h = PAPER[paper]
        s.it = Items()
        s.dims, s.hatches = [], []
        s.scale = 1.0
        s.title = ""


def scale_text(a):
    return f"{a[0]:g}:{a[1]:g}"


def _pick_scale(area, build, scale=None):
    W, H = area
    if scale:
        a, b = map(float, str(scale).split(":"))
        c = [(a, b)]
    else:
        c = SCALES
    last = None
    for sc in c:
        r = build(sc[0] / sc[1])
        for pos, tot, L in r:
            last = last or (sc, pos, tot, L)
            if tot[2] - tot[0] <= W and tot[3] - tot[1] <= H:
                return sc, pos, tot, L, True
        last = (sc, *r[0])
    return (*last, False)


STRIP = 50.0                                                              # 下段（注記・出所表・表題欄）の高さ


def part_sheet(type_, values, meta=None, info=None, paper="A3", scale=None, marks=True, three=True):
    """部品図。three: 正面・平面・右側面の外形図をそろえる。meta: {key: dict(src, sigma)}、info: 図番・名称など"""
    cls = REGISTRY[type_]
    v = cls.clean(values)
    info = dict(info or {})
    geo = geometry(type_, v, three)
    views = views_of(type_, v, three)
    md = (meta or {}) if marks else {}
    sh = Sheet(paper)
    m = 10
    area = (sh.w - 2 * m - 10 - 6, sh.h - 2 * m - STRIP - 6)

    def build(k):
        L = [ViewLayout(w, g, k, md) for w, g in zip(views, geo)]
        return [(*_arrange(views, L, mode), L) for mode in ("row", "col")]
    sc, pos, tot, L, fit = _pick_scale(area, build, scale)
    k = sc[0] / sc[1]
    ox = m + 10 + 3 + (area[0] - (tot[2] - tot[0])) / 2 - tot[0]
    oy = m + STRIP + 3 + (area[1] - (tot[3] - tot[1])) / 2 - tot[1]
    n0 = 0
    marked = _cut_marks(sh, views, L, pos, ox, oy)
    for i, l in enumerate(L):
        dx, dy = ox + pos[i][0], oy + pos[i][1]
        for q in l.it.moved(dx, dy):
            if isinstance(q["d"], int):
                q["d"] += n0
            sh.it.append(q)
        for d in l.dims:
            mv = lambda p: (p[0] + dx, p[1] + dy)
            sh.dims.append({**d, "n": d["n"] + n0, "p1": mv(d["p1"]), "p2": mv(d["p2"]), "base": mv(d["base"]), "mid": mv(d["mid"])})
        n0 += len(l.dims)
        sh.hatches += [[(p[0] + dx, p[1] + dy) for p in q] for q in l.hatch_polys]
        cx = dx + (l.bb[0] + l.bb[2]) / 2
        t = views[i].title
        if i not in marked:
            t = t.replace("断面 A-A", "断面（中心線を通る面）")
        sh.it.text(cx, dy + l.box[1] - 7, t, h=3.5, l="文字")
    from ..geom import MASS_FACTOR
    vol = build_shape(type_, v).Volume() * MASS_FACTOR.get(type_, 1.0) * cls.mass_factor(v)      # 画面・部品表と同じ補正
    mat = info.get("material") or cls.material
    info.setdefault("mass", vol * MATERIALS[mat]["rho"] * 1e-9)
    info.update(material=mat, scale=scale_text(sc))
    _frame(sh, m, info)
    _notes_block(sh, m, cls.notes(v), marks and any((x or {}).get("src") in UNSURE for x in (meta or {}).values()))
    if marks:
        _source_table(sh, m, cls, v, meta or {})
    sh.scale, sh.fit, sh.sc, sh.title = k, fit, scale_text(sc), T(info.get("name", cls.name))
    return sh


def _cut_marks(sh, views, L, pos, ox, oy):
    """正面図に切断線と A-A の矢印を入れる"""
    f = views[0]
    done = set()
    if f.section:
        return done
    r, u = np.array(f.xdir, float), _up(f)
    for i, v in enumerate(views[1:], 1):
        if not v.section or abs(np.dot(v.normal, f.normal)) > .1:
            continue
        n = np.array(v.normal, float)
        o = np.array(v.section, float)
        k, bb = L[0].k, L[0].bb
        dx, dy = ox + pos[0][0], oy + pos[0][1]
        if abs(np.dot(n, r)) > .9:                                         # 縦の切断線。視線方向 = -n
            x = float(np.dot(o, r)) * k
            d = -float(np.dot(n, r))
            a, b, t = (x, bb[1] - 4), (x, bb[3] + 4), (d, 0)
        elif abs(np.dot(n, u)) > .9:
            y = float(np.dot(o, u)) * k
            d = -float(np.dot(n, u))
            a, b, t = (bb[0] - 4, y), (bb[2] + 4, y), (0, d)
        else:
            continue
        done.add(i)
        for p, q in ((a, b), (b, a)):
            w = np.array(q) - np.array(p)
            w = w / np.linalg.norm(w) * 6
            P_ = (p[0] + dx, p[1] + dy)
            sh.it.line(P_, (P_[0] + w[0], P_[1] + w[1]), "切断線")
            e = (P_[0] + 7 * t[0], P_[1] + 7 * t[1])
            sh.it.line(P_, e, "細線")
            sh.it.arrow(e, math.atan2(t[1], t[0]), "外形線", 3)
            sh.it.text(e[0] - 3 * w[0] / 6 + 2.2 * t[0], e[1] - 1.5 - 2.5 * w[1] / 6 + 2 * t[1], "A", h=4.2)
    return done


def _frame(sh, m, info):
    """図枠と表題欄（右下 170×50）"""
    it, W, H = sh.it, sh.w, sh.h
    it.poly([(m + 10, m), (W - m, m), (W - m, H - m), (m + 10, H - m)], "図枠", True)
    for x, y, a in ((W / 2 + 5, m, (0, -5)), (W / 2 + 5, H - m, (0, 5)), (m + 10, H / 2, (-5, 0)), (W - m, H / 2, (5, 0))):
        it.line((x, y), (x + a[0], y + a[1]), "図枠")
    x0, y0, w = W - m - 170, m, 170
    R = lambda a, b, c, d, l="罫線": it.poly([(a, b), (c, b), (c, d), (a, d)], l, True)
    R(x0, y0, x0 + w, y0 + STRIP, "図枠")
    lab = lambda x, y, s: it.text(x + 1.2, y, s, h=2.1, al="l")

    def cell(x, y, w, h, t, s, hh=3.5, raw=False):
        R(x, y, x + w, y + h)
        lab(x, y + h - 2.9, t)
        s = str(s if s is not None else "")
        s = s if raw else T(s)
        while s and tw(s, hh) > w - 2.4 and hh > 1.9:
            hh -= .15
        it.text(x + w / 2, y + max(1.4, (h - 2.6 - hh) / 2), s, h=hh, raw=True)
    cell(x0, y0 + 34, 110, 16, "品名", info.get("name", ""), 5.5)
    cell(x0 + 110, y0 + 34, 60, 16, "図番", info.get("no", ""), 4.6, True)
    cell(x0, y0 + 24, 55, 10, "材質", info.get("material", ""))
    ms = info.get("mass")
    cell(x0 + 55, y0 + 24, 27, 10, "質量 kg", "" if ms is None else (f"{ms:,.1f}" if ms < 1000 else f"{ms:,.0f}"))
    cell(x0 + 82, y0 + 24, 28, 10, "尺度", info.get("scale", ""))
    cell(x0 + 110, y0 + 24, 20, 10, "用紙", sh.paper)
    R(x0 + 130, y0 + 24, x0 + 170, y0 + 34)
    lab(x0 + 130, y0 + 31.1, "投影法（第三角法）")
    cx, cy = x0 + 142, y0 + 27.8
    it.arc((cx, cy), 2.6, 0, 360, "外形線")
    it.arc((cx, cy), 1.4, 0, 360, "外形線")
    it.poly([(cx + 6, cy - 1.4), (cx + 13, cy - 2.6), (cx + 13, cy + 2.6), (cx + 6, cy + 1.4)], "外形線", True)
    it.line((cx - 4, cy), (cx + 15, cy), "中心線")
    it.line((cx, cy - 3.6), (cx, cy + 3.6), "中心線")
    cell(x0, y0 + 14, 82, 10, "ユニット / 案件", info.get("project", ""), raw=True)
    cell(x0 + 82, y0 + 14, 28, 10, "版", info.get("rev", ""), raw=True)
    cell(x0 + 110, y0 + 14, 60, 10, "作成日", info.get("date") or datetime.date.today().isoformat())
    for i, t in enumerate(("製図", "照査", "承認")):
        cell(x0 + i * 27, y0, 27, 14, t, info.get({"製図": "drawn", "照査": "checked", "承認": "approved"}[t], ""), 3, True)
    cell(x0 + 81, y0, 89, 14, "区分", info.get("status", "参考図（CRWB 自動作図・要照査）"), 3.2)


def _notes_block(sh, m, lines, star):
    it, x, y = sh.it, m + 12, m + STRIP - 5
    it.text(x, y, "注記", h=3.4, al="l", bold=True)
    L = ["指示なき寸法公差 JIS B 0405-m、幾何公差 JIS B 0419-K", "指示なき角は糸面取り C0.3〜0.5", *lines]
    if star:
        L.append("＊印の寸法は推定値。製作前に現物を確認すること")
    y -= 5
    wmax = 72 if sh.w > 300 else 60
    for h in (2.5, 2.3, 2.1, 1.9, 1.7):                                   # 欄に収まる大きさまで文字を縮める
        W = [_wrap(f"{n}. {T(q)}", wmax, h) for n, q in enumerate(L, 1)]
        if sum(map(len, W)) * h * 1.56 <= y - m - 1.5 + h * 1.56:
            break
    for w in W:
        for j, q in enumerate(w):
            it.text(x + (0 if j == 0 else 3), y, q, h=h, al="l", raw=True)
            y -= h * 1.56


def _wrap(s, w, h):
    """幅 w で折り返す。英語は単語の間、日本語はどこでも切れる"""
    out, c = [], ""
    for q in re.findall(r"[\u3000-\u9fff\uff00-\uffef]|\s*[^\s\u3000-\u9fff\uff00-\uffef]+", s):
        if c and tw(c + q, h) > w:
            out.append(c)
            c = q.lstrip()
        else:
            c += q
    return out + [c]


def _source_table(sh, m, cls, v, meta):
    """寸法の出所と不確かさ"""
    if sh.w < 400:
        return
    it = sh.it
    X0, X1 = m + 92, sh.w - m - 170
    rows = [(p, meta.get(p.key) or {"src": "assumed"}) for p in cls.params if p.kind != "path"]
    rows.sort(key=lambda r: r[1].get("src") not in UNSURE)
    per = 11
    cw = 64.0
    nc = max(1, min(int((X1 - X0) / cw), math.ceil(len(rows) / per)))
    it.text(X0, m + STRIP - 5, "寸法の出所（±は 95% 区間）" + (f"  他 {len(rows) - per * nc} 件は報告書を参照" if len(rows) > per * nc else ""), h=2.8, al="l", bold=True)
    for i, (p, q) in enumerate(rows[:per * nc]):
        x, y = X0 + (i // per) * cw, m + STRIP - 9.4 - (i % per) * 3.65
        val = v[p.key]
        est = q.get("src") in UNSURE
        l = "推定寸法" if est else "文字"
        lb, lh = T(p.label), 2.3
        while tw(lb, lh) > 26 and lh > 1.5:
            lh -= .1
        it.text(x, y, lb, h=lh, al="l", l=l)
        vs = fmt(val) if isinstance(val, (int, float)) else T(val)
        it.text(x + 37, y, vs, h=min(2.3, max(1.3, 2.3 * 20 / max(tw(vs, 2.3) + max(0, tw(lb, lh) - 17), 1e-6))) if tw(vs, 2.3) > 36 - tw(lb, lh) else 2.3, al="r", l=l)
        sg = q.get("sigma")
        if sg is None and isinstance(val, (int, float)) and p.kind == "float":
            sg = SOURCES[q.get("src", "assumed")][1] * abs(val)
        it.text(x + 38.5, y, f"±{2 * sg:.0f}" if sg and 2 * sg >= 10 else f"±{2 * sg:.2g}" if sg else "-", h=2.3, al="l", l=l)
        it.text(x + 50, y, SOURCES[q.get("src", "assumed")][0], h=2.3, al="l", l=l)
        it.line((x, y - .9), (x + cw - 3, y - .9), "罫線")


# ---- ユニット全体図 ----
HIDDEN = {"male", "female", "pinion", "imp1", "imp2", "crank", "rod1", "rod2", "prod1", "prod2", "xh1", "xh2", "pis1", "pis2", "bn_cooler", "bn_cooler2"}


def unit_geometry(unit_type, V):
    from ..geom import _disk, mesh_of
    from ..parts.unit import get_unit, matrix
    from . import meshline
    import json
    U = get_unit(unit_type)
    pl = U.place(V)

    def fn():
        from .view import View
        ms, ctr = [], {}
        for i, t, *_ in U.parts:
            m, M = mesh_of(t, V[i]), matrix(pl[i])
            v = m["v"] @ M[:3, :3].T + M[:3, 3]
            ctr[i] = (*v.min(0).tolist(), *v.max(0).tolist())
            if i not in HIDDEN:
                ms.append(dict(v=v, t=m["t"], n=m["n"] @ M[:3, :3].T, f=m["f"]))
        W = [View("front", "正面図", (0, -1, 0), (1, 0, 0), hidden=False), View("top", "平面図", (0, 0, 1), (1, 0, 0), hidden=False), View("side", "右側面図", (1, 0, 0), (0, 1, 0), hidden=False)]
        return W, [meshline.project(ms, w) for w in W], ctr
    return _disk("u5" + key_of(unit_type.split("|")[0], json.loads(json.dumps([unit_type, V], default=str))), fn)


def spec_text(type_, v):
    """部品表の仕様欄"""
    C, o = REGISTRY[type_], []
    if "dn" in C.keys():
        o.append(f"{v['dn']}A")
    for k in ("cls", "form", "kind", "act"):
        if k in C.keys():
            o.append(str(v[k]))
    if type_ == "tubing":
        o.append(f"φ{fmt(v['od'])}×t{fmt(v['t'])}")
    if type_ == "cable":
        o.append(f"φ{fmt(v['od'])}")
    if type_ == "studs":
        o.append(f"M{fmt(v['d'])}×{v['n']}本")
    if "range" in C.keys():
        o.append(f"0〜{fmt(v['range'])} MPa")
    if "path" in C.keys():
        P = np.array(v["path"], float)
        o.append(f"L={np.linalg.norm(np.diff(P, axis=0), axis=1).sum():.0f}")
    return " ".join(o)


GROUP = {"gasket", "boltset", "studs"}                                    # 仕様が同じものを 1 行にまとめる種別


def bom(U, V, masses, materials, acc):
    """部品表の行。戻り: [dict(no, ids, name, spec, mat, n, mass)]"""
    rows, idx = [], {}
    for i, t, nm, _ in U.parts:
        C = REGISTRY[t]
        if C.acc != acc:
            continue
        m, sp = materials.get(i) or C.material, spec_text(t, V[i]) if acc else ""
        k = (t, sp, m) if t in GROUP else i
        if k in idx:
            r = rows[idx[k]]
            r["ids"].append(i)
            r["n"] += 1
            r["mass"] = None if r["mass"] is None or i not in masses else r["mass"] + masses[i]
            continue
        idx[k] = len(rows)
        rows.append(dict(ids=[i], name=C.name if t in GROUP else nm, spec=sp, mat=m, n=1, mass=masses.get(i)))
    for n, r in enumerate(rows):
        r["no"] = n + 1
    return rows


def _balloons(sh, items, y, X0, X1, up):
    """items: [(番号, (x, y))] を y の高さに等間隔に並べて引き出す"""
    items = sorted(items, key=lambda q: q[1][0])
    r = 3.2
    need = (len(items) - 1) * 2.15 * r
    if X1 - X0 < need:
        c = (X0 + X1) / 2
        X0, X1 = c - need / 2, c + need / 2
    gap = (X1 - X0) / max(len(items) - 1, 1)
    for j, (n, (px, py)) in enumerate(items):
        bx = X0 + gap * j if len(items) > 1 else (X0 + X1) / 2
        a = math.atan2(py - y, px - bx)
        sh.it.line((bx + r * math.cos(a), y + r * math.sin(a)), (px, py), "寸法")
        sh.it.arc((px, py), .5, 0, 360, "寸法")
        sh.it.arc((bx, y), r, 0, 360, "寸法")
        sh.it.text(bx, y - 1.1, str(n), h=2.8, l="寸法")


def unit_sheet(unit_type, V, info=None, paper="A2", scale=None, masses=None, materials=None, acc=False):
    """全体図: 3 面、主要外形寸法、照合番号、部品表。
    acc=False は主要機器、True は配管・弁・計装などの付属品（配管計装図）に照合番号を付ける"""
    from ..parts.unit import get_unit
    from .view import lin
    U = get_unit(unit_type)
    views, geo, bb = unit_geometry(unit_type, V)
    masses, materials = masses or {}, materials or {}
    rows = bom(U, V, masses, materials, acc)
    info = dict(info or {})
    sh = Sheet(paper)
    m = 10
    cw = [9, 44, 52, 27, 8, 16] if acc else [9, 44, 39, 9, 17]
    TW = sum(cw)
    if sh.w < 500:
        cw = [c * .8 for c in cw]
        TW = sum(cw)
    area = (sh.w - 2 * m - 10 - TW - 10, sh.h - 2 * m - STRIP - 6)
    for w, g in zip(views, geo):
        x0, y0, x1, y1 = g["bbox"]
        w.dims = [lin((x0, y0), (x1, y0), side="bottom"), lin((x1, y0), (x1, y1), side="right")] if w.id == "front" else ([lin((x1, y0), (x1, y1), side="right")] if w.id == "top" else [])

    def build(k):
        L = [ViewLayout(w, g, k, {}) for w, g in zip(views, geo)]
        pos, tot = _arrange(views, L, "row")
        return [(pos, (tot[0] - 16, tot[1] - (12 if acc else 0), tot[2] + 8, tot[3] + 14), L)]
    sc, pos, tot, L, fit = _pick_scale(area, build, scale)
    k = sc[0] / sc[1]
    ox = m + 10 + 3 + (area[0] - (tot[2] - tot[0])) / 2 - tot[0]
    oy = m + STRIP + 3 + (area[1] - (tot[3] - tot[1])) / 2 - tot[1]
    n0 = 0
    for i, l in enumerate(L):
        dx, dy = ox + pos[i][0], oy + pos[i][1]
        for q in l.it.moved(dx, dy):
            if isinstance(q["d"], int):
                q["d"] += n0
            if q["l"] == "外形線":
                q["l"] = "細線"                                             # 全体図は線が密なため細くする
            sh.it.append(q)
        for d in l.dims:
            mv = lambda p: (p[0] + dx, p[1] + dy)
            sh.dims.append({**d, "n": d["n"] + n0, "p1": mv(d["p1"]), "p2": mv(d["p2"]), "base": mv(d["base"]), "mid": mv(d["mid"])})
        n0 += len(l.dims)
        sh.it.text(dx + (l.bb[0] + l.bb[2]) / 2, dy + l.box[1] - 7, views[i].title, h=3.5)
    # 照合番号: 平面図の上へ引き出す。数が多い時は半分を正面図の下へ
    at = lambda v, i: ((bb[i][0] + bb[i][3]) / 2 * k + ox + pos[v][0], ((bb[i][1] + bb[i][4]) if v == 1 else (bb[i][2] + bb[i][5])) / 2 * k + oy + pos[v][1])
    see = [(r["no"], next((i for i in r["ids"] if i not in HIDDEN), None)) for r in rows]
    see = [(n, i) for n, i in see if i]
    span = lambda v: (L[v].bb[0] + ox + pos[v][0], L[v].bb[2] + ox + pos[v][0])
    top = see
    if len(see) > 26:
        see.sort(key=lambda q: bb[q[1]][5])                               # 低い位置にある物を正面図の下から指す
        low, top = see[:len(see) // 2], see[len(see) // 2:]
        _balloons(sh, [(n, at(0, i)) for n, i in low], oy + pos[0][1] + L[0].box[1] - 14, *span(0), False)
    pt = lambda i: (bb["base"][0] * k + ox + pos[1][0] + 4, bb["base"][1] * k + oy + pos[1][1] + 4) if i == "base" else at(1, i)
    _balloons(sh, [(n, pt(i)) for n, i in top], L[1].bb[3] + oy + pos[1][1] + 13, *span(1), True)
    tm = sum(q for r in rows if (q := r["mass"]))
    info.setdefault("mass", (tm if acc else sum(masses.values())) or None)
    info.update(material="部品表による", scale=scale_text(sc))
    _frame(sh, m, info)
    # 部品表（上から下へ）
    it = sh.it
    X, Y = sh.w - m - TW, sh.h - m
    n = len(rows) + 1
    rh = min(6.2, (sh.h - 2 * m - STRIP - 4) / n)
    B = [("番号", "部品名", "仕様", "材質", "数", "質量 kg") if acc else ("番号", "部品名", "材質", "数", "質量 kg")]
    for r in rows:
        ms = "" if r["mass"] is None else f"{r['mass']:,.1f}"
        B.append((r["no"], r["name"], r["spec"], r["mat"], r["n"], ms) if acc else (r["no"], r["name"], r["mat"], r["n"], ms))
    for r, row in enumerate(B):
        x, y = X, Y - rh * (r + 1)
        for q, w in zip(row, cw):
            it.poly([(x, y), (x + w, y), (x + w, y + rh), (x, y + rh)], "罫線", True)
            q = T(q)
            h = min(2.7, rh * .62)
            while tw(q, h) > w - 1.6 and h > 1.5:
                h -= .1
            it.text(x + w / 2, y + (rh - h) / 2 + .2, q, h=h, bold=r == 0)
            x += w
    b = np.array(list(bb.values()))
    lo, hi = b[:, :3].min(0), b[:, 3:].max(0)
    N = [f"外形 {hi[0] - lo[0]:.0f}×{hi[1] - lo[1]:.0f}×{hi[2] - lo[2]:.0f} mm（{np.prod(hi - lo) / 1e9:.1f} m³）"]
    N += ["ガスケット・ボルトは仕様ごとにまとめ、代表の 1 か所に照合番号を付けた", "主要機器の照合番号は全体図による"] if acc else ["照合番号のない部品はケーシング内部にある", "配管・弁・計装の照合番号は配管計装図による"]
    _notes_block(sh, m, N, False)
    sh.scale, sh.fit, sh.sc, sh.title = k, fit, scale_text(sc), T(info.get("name", U.name))
    return sh
