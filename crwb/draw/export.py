"""Sheet を SVG / PDF / DXF に書き出す"""
from __future__ import annotations
import html, io, math, os
from pathlib import Path
from .sheet import LAYERS, Sheet, TH

FONT = "Meiryo UI"
_fonts = None


def _find(names):
    dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts", Path.home() / "AppData/Local/Microsoft/Windows/Fonts", Path("/usr/share/fonts"), Path("/Library/Fonts"), Path("/System/Library/Fonts"), Path(__file__).parent / "fonts"]
    for n in names:
        for d in dirs:
            if (d / n).exists():
                return d / n
            if d.exists() and d.parts[:1] == ("/",):
                r = next(d.rglob(n), None)
                if r:
                    return r


def pdf_fonts():
    """(標準, 太字, 実際の書体名)。Meiryo UI が PC にあれば埋め込む。無ければ代替書体"""
    global _fonts
    if _fonts:
        return _fonts
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    r, b = _find(["meiryo.ttc"]), _find(["meiryob.ttc"])
    if r:
        try:
            pdfmetrics.registerFont(TTFont("CRWB", str(r), subfontIndex=2))         # meiryo.ttc の 3 番目が Meiryo UI
            pdfmetrics.registerFont(TTFont("CRWB-B", str(b or r), subfontIndex=2))
            _fonts = ("CRWB", "CRWB-B", "Meiryo UI")
            return _fonts
        except Exception:
            pass
    f = _find(["ipagp.ttf", "ipag.ttf", "msgothic.ttc", "YuGothM.ttc"])
    if f:
        kw = dict(subfontIndex=0) if f.suffix == ".ttc" else {}
        pdfmetrics.registerFont(TTFont("CRWB", str(f), **kw))
        pdfmetrics.registerFont(TTFont("CRWB-B", str(f), **kw))
        _fonts = ("CRWB", "CRWB-B", f.stem)
        return _fonts
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5"))
    _fonts = ("HeiseiKakuGo-W5", "HeiseiKakuGo-W5", "HeiseiKakuGo-W5")
    return _fonts


def svg(sh: Sheet) -> str:
    H = sh.h
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sh.w} {H}" width="{sh.w}mm" height="{H}mm" font-family="\'Meiryo UI\',Meiryo,\'IPAPGothic\',\'Noto Sans JP\',sans-serif"><rect width="100%" height="100%" fill="#fff"/>']
    P = lambda p: f"{p[0]:.2f},{H - p[1]:.2f}"
    grp = {}
    for i in sh.it:
        l = i["l"]
        w, dash, col = LAYERS[l]
        t = i["t"]
        g = grp.setdefault(l, [])
        if t == "line":
            g.append(f'M{P(i["a"])}L{P(i["b"])}')
        elif t == "poly":
            g.append("M" + "L".join(P(p) for p in i["p"]) + ("Z" if i["close"] else ""))
        elif t == "arc":
            c, r = i["c"], i["r"]
            e = lambda a: P((c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a))))
            d = i["a1"] - i["a0"]
            if d >= 359.99:
                g.append(f"M{e(0)}A{r:.3f} {r:.3f} 0 0 0 {e(180)}A{r:.3f} {r:.3f} 0 0 0 {e(360)}")
            else:
                g.append(f'M{e(i["a0"])}A{r:.3f} {r:.3f} 0 {int(d > 180)} 0 {e(i["a1"])}')
    for l, d in grp.items():
        if d:
            w, dash, col = LAYERS[l]
            o.append(f'<path d="{"".join(d)}" fill="none" stroke="{col}" stroke-width="{w}" stroke-linecap="{"butt" if dash else "round"}" stroke-linejoin="round"' + (f' stroke-dasharray="{" ".join(map(str, dash))}"' if dash else "") + "/>")
    for i in sh.it:
        col = LAYERS[i["l"]][2]
        if i["t"] == "fill":
            o.append(f'<polygon points="{" ".join(P(p) for p in i["p"])}" fill="{col}"/>')
        elif i["t"] == "text":
            an = {"l": "start", "c": "middle", "r": "end"}[i["al"]]
            x, y = i["x"], H - i["y"]
            rot = f' transform="rotate({-i["rot"]} {x:.2f} {y:.2f})"' if i["rot"] else ""
            o.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{i["h"]:.2f}" text-anchor="{an}" fill="{col}"{" font-weight=\'700\'" if i["bold"] else ""}{rot}>{html.escape(i["s"])}</text>')
    return "".join(o) + "</svg>"


def pdf(sheets, path=None) -> bytes:
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase.pdfmetrics import stringWidth
    if isinstance(sheets, Sheet):
        sheets = [sheets]
    f0, f1, _ = pdf_fonts()
    buf = io.BytesIO()
    mm = 72 / 25.4
    c = canvas.Canvas(buf, pageCompression=1)
    c.setTitle(sheets[0].title or "Drawing")
    for sh in sheets:
        c.setPageSize((sh.w * mm, sh.h * mm))
        c.scale(mm, mm)
        c.setLineCap(1)
        c.setLineJoin(1)
        for l, (w, dash, col) in LAYERS.items():
            its = [i for i in sh.it if i["l"] == l and i["t"] in ("line", "poly", "arc")]
            if not its:
                continue
            c.setLineWidth(w)
            c.setStrokeColor(HexColor(col))
            c.setLineCap(0 if dash else 1)
            c.setDash(list(dash) if dash else [])
            p = c.beginPath()
            for i in its:
                if i["t"] == "line":
                    p.moveTo(*i["a"])
                    p.lineTo(*i["b"])
                elif i["t"] == "poly":
                    p.moveTo(*i["p"][0])
                    for q in i["p"][1:]:
                        p.lineTo(*q)
                    if i["close"]:
                        p.close()
                else:
                    x, y, r = *i["c"], i["r"]
                    p.moveTo(x + r * math.cos(math.radians(i["a0"])), y + r * math.sin(math.radians(i["a0"])))
                    p.arcTo(x - r, y - r, x + r, y + r, i["a0"], i["a1"] - i["a0"])
            c.drawPath(p, stroke=1, fill=0)
        c.setDash([])
        for i in sh.it:
            if i["t"] == "fill":
                c.setFillColor(HexColor(LAYERS[i["l"]][2]))
                p = c.beginPath()
                p.moveTo(*i["p"][0])
                for q in i["p"][1:]:
                    p.lineTo(*q)
                p.close()
                c.drawPath(p, stroke=0, fill=1)
            elif i["t"] == "text":
                c.setFillColor(HexColor(LAYERS[i["l"]][2]))
                fn = f1 if i["bold"] else f0
                c.setFont(fn, i["h"])
                w = stringWidth(i["s"], fn, i["h"])
                c.saveState()
                c.translate(i["x"], i["y"])
                c.rotate(i["rot"])
                c.drawString({"l": 0, "c": -w / 2, "r": -w}[i["al"]], 0, i["s"])
                c.restoreState()
        c.showPage()
    c.save()
    b = buf.getvalue()
    if path:
        Path(path).write_bytes(b)
    return b


def dxf(sh: Sheet, path):
    """モデル空間に実寸（1:1）で書き、図枠を尺度の逆数倍にする。寸法は DIMENSION 図形"""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment as A
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    f = 1 / sh.scale
    doc.header["$LTSCALE"] = f
    st = doc.styles.add("MEIRYO_UI", font="meiryo.ttc")
    st.set_extended_font_data("Meiryo UI")
    aci = {"外形線": 7, "細線": 8, "かくれ線": 8, "中心線": 30, "寸法": 5, "推定寸法": 1, "ハッチング": 9, "図枠": 7, "罫線": 8, "文字": 7, "切断線": 6}
    doc.linetypes.add("CRWB_HIDDEN", pattern=[3.9, 2.6, -1.3], description="Hidden")
    doc.linetypes.add("CRWB_CENTER", pattern=[11.8, 8, -1.4, 1, -1.4], description="Center")
    EN = {"外形線": "OUTLINE", "細線": "THIN", "かくれ線": "HIDDEN", "中心線": "CENTER", "寸法": "DIM", "推定寸法": "DIM_ESTIMATED", "ハッチング": "HATCH", "図枠": "FRAME", "罫線": "TABLE", "文字": "TEXT", "切断線": "CUTTING"}
    for l, (w, dash, _) in LAYERS.items():
        lw = min((13, 18, 25, 35, 50, 60 if False else 50), key=lambda q: abs(q - w * 100))
        doc.layers.add(EN[l], color=aci[l], lineweight=lw, linetype="CRWB_HIDDEN" if l == "かくれ線" else ("CRWB_CENTER" if dash else "CONTINUOUS"))
    ds = doc.dimstyles.duplicate_entry("Standard", "CRWB")
    for k, x in dict(dimtxsty="MEIRYO_UI", dimtxt=TH, dimasz=2.6, dimexo=1, dimexe=1.6, dimgap=.8, dimscale=f, dimdec=2, dimzin=8, dimtad=1, dimtih=0, dimtoh=0, dimdsep=ord(".")).items():
        ds.set_dxf_attrib(k, x)
    m = doc.modelspace()
    S = lambda p: (p[0] * f, p[1] * f)
    for i in sh.it:
        if i["d"] is not None:
            continue
        a = dict(layer=EN[i["l"]])
        t = i["t"]
        if t == "line":
            m.add_line(S(i["a"]), S(i["b"]), a)
        elif t == "poly":
            m.add_lwpolyline([S(p) for p in i["p"]], close=i["close"], dxfattribs=a)
        elif t == "arc":
            if i["a1"] - i["a0"] >= 359.99:
                m.add_circle(S(i["c"]), i["r"] * f, a)
            else:
                m.add_arc(S(i["c"]), i["r"] * f, i["a0"], i["a1"], dxfattribs=a)
        elif t == "fill":
            h = m.add_hatch(dxfattribs=a)
            h.paths.add_polyline_path([S(p) for p in i["p"]], is_closed=True)
        else:
            m.add_text(i["s"], height=i["h"] * f, rotation=i["rot"], dxfattribs={**a, "style": "MEIRYO_UI"}).set_placement(S((i["x"], i["y"])), align={"l": A.LEFT, "c": A.CENTER, "r": A.RIGHT}[i["al"]])
    if sh.hatches:
        h = m.add_hatch(dxfattribs=dict(layer="HATCH", hatch_style=0))
        h.set_pattern_fill("ANSI31", scale=2.6 / 3.175 * f)
        for q in sh.hatches:
            h.paths.add_polyline_path([S(p) for p in q], is_closed=True, flags=0)
    for d in sh.dims:
        m.add_linear_dim(base=S(d["base"]), p1=S(d["p1"]), p2=S(d["p2"]), angle=d["ang"], text=d["text"], dimstyle="CRWB", dxfattribs=dict(layer=EN[d["l"]])).render()
    doc.saveas(path)
