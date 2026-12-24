"""既存図面（DXF / ベクトル PDF）から寸法を読み取り、部品のパラメータに対応付ける"""
from __future__ import annotations
import io, math, re, tempfile, os
import numpy as np
from ..core import REGISTRY

NUM = r"\d+(?:,\d{3})*(?:\.\d+)?"


def _norm(s):
    t = "".join(chr(ord(c) - 0xFEE0) if 0xFF01 <= ord(c) <= 0xFF5E else c for c in s)
    t = re.sub("[ΦØ⌀∅ϕ]", "φ", t).replace("%%c", "φ").replace("%%C", "φ").replace("%%p", "±").replace("%%d", "°").replace("\\P", " ").replace("＊", "").replace("*", "")
    t = re.sub(r"\\[A-Za-z][^;\\]*;", "", t).replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", t).strip()


def parse(text, measure=None):
    """寸法文字列 → [dict(kind, value, tol, n, text)]。kind: dia/rad/len/pcd/bolt/ang/thk/dn/count/thread"""
    s = _norm(text)
    if measure is not None:
        s = s.replace("<>", f"{measure:g}")
    out = []

    def add(kind, v, **k):
        out.append(dict(kind=kind, value=float(str(v).replace(",", "")), text=s, tol=tol, **k))
    m = re.search(r"±\s*(" + NUM + ")", s)
    tol = float(m[1]) if m else None
    q = re.sub(r"±\s*" + NUM, "", s)
    m = re.search(r"(\d+)\s*[×xX\-−]\s*φ\s*(" + NUM + ")", q)
    if m:
        add("bolt", m[2], n=int(m[1]))
        q = q.replace(m[0], "")
    m = re.search(r"(?:P\.?C\.?D\.?|中心円)\s*:?\s*φ?\s*(" + NUM + ")", q, re.I)
    if m:
        add("pcd", m[1])
        q = q.replace(m[0], "")
    m = re.search(r"(\d+)\s*[×xX\-−]\s*M\s*(" + NUM + ")", q)
    if m:
        add("thread", m[2], n=int(m[1]))
        q = q.replace(m[0], "")
    for m in re.finditer(r"φ\s*(" + NUM + ")", q):
        add("dia", m[1])
    q = re.sub(r"φ\s*" + NUM, "", q)
    for m in re.finditer(r"(?<![A-Za-z])R\s*(" + NUM + ")", q):
        add("rad", m[1])
    q = re.sub(r"(?<![A-Za-z])R\s*" + NUM, "", q)
    for m in re.finditer("(" + NUM + r")\s*°", q):
        add("ang", m[1])
    q = re.sub(NUM + r"\s*°", "", q)
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d{2,3})\s*A(?![A-Za-z0-9])", q):
        add("dn", m[1])
    q = re.sub(r"(?<![A-Za-z0-9.])\d{2,3}\s*A(?![A-Za-z0-9])", "", q)
    for m in re.finditer(r"(?<![A-Za-z])t\s*=?\s*(" + NUM + ")", q):
        add("thk", m[1])
    q = re.sub(r"(?<![A-Za-z])t\s*=?\s*" + NUM, "", q)
    for m in re.finditer(r"(\d+)\s*[枚本歯](?![A-Za-z])|(?:歯数|枚数|本数)\s*:?\s*(\d+)", q):
        add("count", m[1] or m[2])
    if not out:
        q = re.sub(r"\(\s*(?:[A-Za-z]+|ストローク)\s*/\s*2\s*\)", "", q)
        m = re.fullmatch(r"[\(（]?\s*(" + NUM + r")\s*(?:[a-zA-Z]{1,2}\d{1,2})?\s*[\)）]?(?:\s*mm)?", q.strip())
        if m:
            add("len", m[1])
    return out


def _meta(texts):
    r = {}
    for t in texts:
        s = _norm(t)
        m = re.search(r"(?:尺度|SCALE)\s*:?\s*(\d+(?:\.\d+)?)\s*[:/]\s*(\d+(?:\.\d+)?)", s, re.I) or re.fullmatch(r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", s)
        if m and "scale" not in r:
            r["scale"] = f"{m[1]}:{m[2]}"
        from ..standards import MATERIALS
        for k in MATERIALS:
            if k.split("(")[0] in s and "material" not in r:
                r["material"] = k
    return r


def load_dxf(data: bytes):
    import ezdxf
    from ezdxf import recover
    from ezdxf.lldxf.const import DXFError
    f = tempfile.NamedTemporaryFile(suffix=".dxf", delete=False)
    f.write(data)
    f.close()
    try:
        doc, _ = recover.readfile(f.name)
    except (IOError, DXFError, Exception) as e:
        raise ValueError(f"DXF として読めません: {str(e)[:80]}")
    finally:
        os.unlink(f.name)
    m = doc.modelspace()
    D, T = [], []
    lines = []
    for e in m:
        t = e.dxftype()
        try:
            if t == "DIMENSION":
                v = e.get_measurement()
                v = v if isinstance(v, (int, float)) else float(getattr(v, "magnitude", 0))
                v = abs(v)
                txt = e.dxf.get("text", "") or "<>"
                k = e.dimtype & 7
                base = txt if "<>" in txt or re.search(r"\d", txt) else "<> " + txt
                pr = parse(base, round(v, 3))
                p = e.dxf.get("text_midpoint", e.dxf.get("defpoint", (0, 0, 0)))
                for q in pr:
                    if k == 3 and q["kind"] == "len":
                        q["kind"] = "dia"
                    if k == 4 and q["kind"] == "len":
                        q["kind"] = "rad"
                    if k in (2, 5) and q["kind"] == "len":
                        q["kind"] = "ang"
                    q.update(x=float(p[0]), y=float(p[1]), measured=round(v, 3), via="寸法図形")
                    if "<>" not in txt and re.search(r"\d", txt) and abs(q["value"] - v) > .02 * max(v, 1):
                        q["warn"] = f"記入値と図形の長さ {v:.2f} が異なる（非比例寸法の可能性）"
                    D.append(q)
            elif t in ("TEXT", "MTEXT"):
                s = e.plain_text() if t == "MTEXT" else e.dxf.text
                p = e.dxf.insert
                T.append((s, float(p[0]), float(p[1])))
            elif t == "LINE":
                a, b = e.dxf.start, e.dxf.end
                lines.append([a.x, a.y, b.x, b.y])
        except Exception:
            continue
    for s, x, y in T:
        for q in parse(s):
            if q["kind"] != "len":
                D.append({**q, "x": x, "y": y, "via": "文字"})
    circ = [dict(r=c.dxf.radius, x=c.dxf.center.x, y=c.dxf.center.y) for c in m.query("CIRCLE")]
    return dict(dims=D, meta=_meta([t[0] for t in T]), circles=len(circ), texts=len(T), kind="DXF")


def load_pdf(data: bytes):
    import pdfplumber
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
        pages = pdf.pages[:6]
    except Exception as e:
        raise ValueError(f"PDF として読めません: {str(e)[:80]}")
    D, texts, n = [], [], 0
    for pi, pg in enumerate(pages):
        W = pg.extract_words(keep_blank_chars=False, use_text_flow=False, x_tolerance=2, y_tolerance=2, extra_attrs=["upright"])
        # 縦書き（90°回転）の文字は 1 文字ずつ拾われるため、上下に連結する
        ch = sorted([c for c in pg.chars if not c["upright"]], key=lambda c: (round(c["x0"]), -c["bottom"]))
        cur, last = "", None
        rot = []
        for c in ch:
            if last and abs(c["x0"] - last["x0"]) < 1.5 and -1 < last["top"] - c["bottom"] < 6:
                cur += (" " if last["top"] - c["bottom"] > 2 else "") + c["text"]
            else:
                if cur:
                    rot.append((cur, x, y))
                cur, x, y = c["text"], c["x0"], c["top"]
            last = c
        if cur:
            rot.append((cur, x, y))
        L = {}
        for w in W:
            if w["upright"]:
                L.setdefault(round(w["top"] / 3), []).append(w)
        run = []
        for r in L.values():
            r.sort(key=lambda w: w["x0"])
            s, x0, x1, y = r[0]["text"], r[0]["x0"], r[0]["x1"], r[0]["top"]
            for w in r[1:]:
                if w["x0"] - x1 < 4:
                    s += " " + w["text"]
                else:
                    run.append((s, x0, y))
                    s, x0, y = w["text"], w["x0"], w["top"]
                x1 = w["x1"]
            run.append((s, x0, y))
        for s, x, y in run + rot:
            n += 1
            texts.append(s)
            for q in parse(s):
                D.append({**q, "x": float(x), "y": float(y), "page": pi, "via": "文字"})
    scanned = n < 8
    return dict(dims=D, meta=_meta(texts), texts=n, kind="PDF", scanned=scanned, hint="文字情報のない（スキャン）PDF です。寸法は手入力するか、AI 読取りを使ってください" if scanned else "")


# パラメータの性質: 種別ごとの寸法の種類
def kinds(type_, p):
    k, lb = p.key, p.label
    if p.kind == "choice":
        return {"dn": 1} if "呼び径" in lb else {}
    if p.unit == "°":
        return {"ang": 1}
    if p.unit in ("本", "枚", "歯", "箇所") or p.kind == "int":
        return {"count": 1, "bolt_n": 1}
    if "中心円" in lb:
        return {"pcd": 1, "dia": .4}
    if "ボルト穴径" in lb:
        return {"bolt": 1, "dia": .2}
    if "板厚" in lb or "肉厚" in lb or lb.endswith("厚"):
        return {"thk": 1, "len": .9}
    if "半径" in lb:
        return {"rad": 1}
    if ("径" in lb) and "フランジ幅" not in lb:
        return {"dia": 1, "len": .45, "rad": .1}
    return {"len": 1, "dia": .12, "thk": .3}


WORDS = ("胴", "鏡", "管板", "ピン", "主軸", "軸端", "羽根", "ハブ", "シュラウド", "ボス", "フランジ", "ロッド", "ピストン", "水室", "ウェブ", "舌部", "大端", "小端", "内径", "外径", "キー", "ねじ", "歯数", "高さ")


def _word(label, text):
    """寸法に添えられた語と項目名の一致（+: 合う, -: 別の部位を指している）"""
    a, b = {w for w in WORDS if w in text}, {w for w in WORDS if w in label}
    if not a:
        return 0.0
    return -.8 if a & b else (1.0 if b else .4)


def match(type_, dims, values, spread=.12):
    """寸法 → パラメータの対応（最適割当）。values は現在のモデル値。戻り: {key: dict(value, conf, text, ...)}, 未対応"""
    from scipy.optimize import linear_sum_assignment
    ps = [p for p in REGISTRY[type_].params]
    items = []
    for i, d in enumerate(dims):
        half = re.search(r"\(\s*([A-Za-z]+|ストローク)\s*/\s*2\s*\)", d["text"])          # 「85 (S/2)」は 2 倍して読む
        items.append((i, "len" if half else d["kind"], d["value"] * (2 if half else 1)))
        if d["kind"] in ("bolt", "thread") and d.get("n"):
            items.append((i, "bolt_n", float(d["n"])))
    if not items:
        return {}, []
    C = np.full((len(ps), len(items) + len(ps)), 9.0)
    for a, p in enumerate(ps):
        K = kinds(type_, p)
        cur = values.get(p.key)
        for b, (i, k, v) in enumerate(items):
            w = K.get(k, 0)
            if not w:
                continue
            if p.kind == "choice":
                if v not in [float(c) for c in p.choices if isinstance(c, (int, float))]:
                    continue
            elif not p.lo <= v <= p.hi:
                continue
            c = float(cur) if isinstance(cur, (int, float)) else v
            e = abs(math.log(max(v, 1e-6) / max(c, 1e-6))) / spread if c > 0 and v > 0 else 3
            same = 0 if abs(v - c) < 1e-3 * max(abs(c), 1) else .3
            C[a, b] = max(min(e, 8) + same + (1 - w) * 2.2 + _word(p.label, dims[i]['text']), 0)
        C[a, len(items) + a] = 4.0                                        # 対応なし
    r, c = linear_sum_assignment(C)
    out, used = {}, set()
    for a, b in zip(r, c):
        if b < len(items) and C[a, b] < 4:
            i, k, v = items[b]
            rest = np.delete(C[a, :len(items)], b)
            riv = rest[[j for j in range(len(rest)) if abs(np.delete([q[2] for q in items], b)[j] - v) > 1e-6]] if len(rest) else np.array([9.0])
            col = np.delete(C[:, b], a)
            gap = min((riv.min() if len(riv) else 9) - C[a, b], (col.min() if len(col) else 9) - C[a, b])
            conf = float(1 / (1 + math.exp(-(gap - .2) * 1.6)) * math.exp(-C[a, b] * .12))
            d = dims[i]
            out[ps[a].key] = dict(value=int(v) if ps[a].kind != "float" else v, conf=conf, text=d["text"], idx=i, via=d.get("via", ""), tol=d.get("tol"), warn=d.get("warn", ""), sigma=(d["tol"] / 2 if d.get("tol") else None))
            used.add(i)
    return out, [i for i in range(len(dims)) if i not in used]
