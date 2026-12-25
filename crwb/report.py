"""報告書（Excel / Word / PDF）。書体は Meiryo UI。内容は共通のブロック列から作る"""
from __future__ import annotations
import io
import numpy as np
from .core import REGISTRY, SOURCES
from .parts.unit import get_unit
from .perf.gas import GASES

FONT = "Meiryo UI"
ST = {"ok": "適合", "warn": "注意", "ng": "不適合", "na": "判定できない", "none": "—"}
OPL = dict(gas="ガス", ps="吸込圧力", pd="吐出圧力", ts="吸込温度", q_req="要求風量", rpm="回転数", power_rated="電動機定格", oil="油冷", r_load="昇圧に占める管路抵抗の割合", t_cool="冷却後温度", vi="内部容積比", cal_q="風量の補正係数", cal_p="動力の補正係数", dt_room="室温上昇の許容", rod_allow="許容ロッド荷重")
OPU = dict(ps="MPa(abs)", pd="MPa(abs)", ts="℃", q_req="m³/min", rpm="rpm", power_rated="kW", t_cool="℃", dt_room="℃", rod_allow="kN")


def n(x, d=2):
    if x is None:
        return "—"
    if isinstance(x, bool):
        return "はい" if x else "いいえ"
    if isinstance(x, (int, np.integer)):
        return f"{x:,}"
    if isinstance(x, float):
        s = f"{x:,.{d}f}"
        s = s.rstrip("0").rstrip(".") if "." in s else s
        return "0" if s == "-0" else s
    if isinstance(x, (list, tuple)) and len(x) > 1 and all(isinstance(q, (list, tuple)) for q in x):     # 配管・ケーブルの経路点
        return f"{len(x)} 点・延長 {np.linalg.norm(np.diff(np.array(x, float), axis=0), axis=1).sum():,.0f} mm"
    return str(x)


def collect(s, compare_rows, lay=None):
    """画面の状態から報告書の内容を作る。s = store.view(...)、lay: 配置検討の結果 dict(check, test)（layout/summary.py）"""
    U = get_unit(s["ref"])
    nm = {p["iid"]: p["name"] for p in s["parts"]}
    R = s["results"]
    B = []
    h1, p_ = lambda t: B.append(("h1", f"{sum(b[0] == 'h1' for b in B) + 1}. {t}")), lambda t: B.append(("p", t))
    tb = lambda ti, hd, rows, w=None: B.append(("table", ti, hd, rows, w))
    old = lambda r: "（注意: この結果の後に設計が変更されています）" if r.get("stale") else ""
    h1("概要")
    tb("対象", ("項目", "内容"), [("機種", U.name), ("構成", U.desc), ("版", s["rev"] if s["rev"] != "0" else "未発行（作業中）"), ("図番", s["info"].get("no") or "—"), ("客先", s["info"].get("customer") or "—")], (1, 3))
    tb("運転条件", ("項目", "値", "単位"), [(OPL.get(k, k), GASES[v][0] if k == "gas" else n(v, 4), OPU.get(k, "")) for k, v in s["op"].items() if k != "r_load" or U.spec["kind"] == "turbo"], (2, 2, 1))
    B.append(("scene", s["ref"], s["V"]))
    f = R.get("perf")
    if f:
        h1("運転風量と性能")
        p_(f"計算上の吐出風量は {f.get('q_at_pd', f['q']):.2f} m³/min（吸込状態）で、要求 {f['q_req']:g} m³/min に対する余裕は {f['margin'] * 100:.1f}% です。軸動力は {f['P']:.1f} kW です。{old(f)}")
        tb("計算結果", ("項目", "値", "単位"), ([("要求圧力で出せる風量(吸込状態)", n(f["q_at_pd"]), "m³/min"), ("運転点の風量(管路抵抗との交点)", n(f["q"]), "m³/min")] if f.get("q_at_pd") else [("吐出風量(吸込状態)", n(f["q"]), "m³/min")]) + [ ("吐出風量(標準状態)", n(f["q_n"], 0), "Nm³/h"), ("質量流量", n(f["m"], 4), "kg/s"), ("軸動力", n(f["P"], 1), "kW"), ("比動力", n(f["sp"], 3), "kW/(m³/min)"), ("効率", n(f["eta"] * 100, 1), "%"), ("吐出温度", n(f["T2"], 1), "℃"), ("所要冷却水量", n(f["cooler"]["water"], 1), "m³/h"), ("所要換気量", n(f["vent"]["q"], 0), "m³/min")], (2, 1, 1))
        tb("判定", ("項目", "計算値", "基準", "単位", "判定"), [(c["name"], n(c["val"]), c["lim"], c["unit"], ST[c["state"]]) for c in f["checks"]], (3, 1.4, 1.6, 1, 1))
        tb("配管・ノズル流速", ("場所", "呼び径", "流速 m/s", "目安 m/s", "判定"), [(v["name"], f"{v['dn']}A", n(v["v"], 1), f"≦ {v['lim']:g}", ST[v["state"]]) for v in f["velocities"]], (2, 1, 1, 1, 1))
        if f.get("assumed"):
            K = [k for k in f["assumed"][0] if k != "段"]
            tb("性能計算に使った圧縮機の寸法", ("項目", *(f"{a['段']}段" for a in f["assumed"])), [(k + ("" if k == "回転数の比" else " mm"), *(n(a[k], 3 if k == "回転数の比" else 1) for a in f["assumed"])) for k in K])
            p_("圧縮機本体は外形の型で表しているため、外形に表れない寸法は、部品の「性能」の欄の比率と一般的な代表比率から決めた仮定値です。")
    R = {k: r for k, r in R.items() if ":" not in k or k.split(":")[1] in nm}                           # 外した部品の結果は載せない
    fe = [(k, r) for k, r in R.items() if k.startswith("fem:")]
    if fe:
        h1("応力解析")
        p_("二次四面体要素による線形弾性解析です。一般部は許容応力、局所の最大値は降伏応力と比べています。固定面のごく近くの応力は特異性があるため評価から除いています。")
        tb("結果（応力 MPa、変位 mm）", ("部品", "条件", "材質", "一般部", "許容", "最大", "降伏点", "変位", "誤差指標", "判定"), [(nm[k.split(":")[1]] + ("*" if r.get("stale") else ""), r["case"], r["material"], n(r["p99"], 0), n(r["allow"], 0), n(r["vmax"], 0), n(r["sy"], 0), n(r["umax"], 3), f"{r['zz'] * 100:.0f}%", ST[r["state"]]) for k, r in fe], (2.2, 2.4, 2, 1.1, 1, 1, 1, 1, 1, 1))
        for k, r in fe:
            for w in r.get("warn") or []:
                p_(f"【注意】{nm[k.split(':')[1]]}（{r['case']}）: {w}")
        if any(r.get("stale") for _, r in fe):
            p_("* の部品は、解析の後に設計が変更されています。再解析してください。")
    mo = [(k, r) for k, r in R.items() if k.startswith("modal:")]
    if mo:
        tb("固有値", ("部品", "支持", "1次 Hz", "2次 Hz", "3次 Hz", "回転周波数(1〜4倍)との近接"), [(nm[k.split(":")[1]], "自由" if r["free"] else "固定", *[n(x, 1) for x in (r["freqs"] + [None] * 3)[:3]], "、".join(f"{q['mode']}次≒{q['order']}N" for q in r["near"]) or "なし") for k, r in mo], (2, 1, 1, 1, 1, 2))
    r = R.get("rotor")
    if r:
        h1("ロータ危険速度")
        p_(f"運転回転数 {r['rpm']:,.0f} rpm に対し、最も近い危険速度までの離れは {r['sep'] * 100:.0f}% です（目安 20% 以上、判定: {ST[r['state']]}）。軸受剛性は仮定値です。{old(r)}")
        tb("危険速度", ("次数", "rpm", "運転回転数比"), [(f"{i + 1}次", n(c, 0), n(c / r["rpm"])) for i, c in enumerate(r["criticals"])])
    o = R.get("opt")
    if o:
        h1("最適化の提案")
        for q in o["proposals"]:
            p_(f"【{q['rank']}】{q['text']}")
        tb("変更案", ("部品", "寸法", "現在", "提案", "単位", "変化"), [(c["part"], c["label"], n(c["old"]), n(c["new"]), c["unit"], f"{(c['new'] / c['old'] - 1) * 100:+.1f}%") for c in o["changes"] if c["old"]], (2, 2, 1, 1, 1, 1))
    for k, q in R.items():
        if k.startswith("optf:"):
            tb(f"{nm[k[5:]]} の軽量化案{old(q)}", ("寸法", "現在", "提案"), [(c.get("label", c["key"]), n(c["old"]), n(c["new"])) for c in q["changes"]])
            for x in q["proposals"]:
                p_(f"【{x['rank']}】{x['text']}")
    ev = [i for i in s["evidence"] if s["evidence"][i] and i in nm]
    rows = []
    for i in ev:
        for c in compare_rows(s, i):
            rows.append((nm[i], c["label"], n(c["drawing"]), n(c["photo"]) + (f" ±{2 * c['sigma']:.2f}" if c["photo"] is not None and c["sigma"] else ""), c["by"] or "—", n(c["diff"]), c["text"]))
    if rows:
        h1("現物と図面の照合")
        p_("現物側は実測・点群・写真の値で、± は 95% 相当の幅です。")
        tb("照合結果", ("部品", "寸法", "図面", "現物", "現物の根拠", "差", "判定"), rows, (2, 2, 1, 1.6, 1.2, 1, 3))
    X = [q for q in s["parts"] if q["type"] in ("hvessel", "utube", "pfhx")]
    if X:
        from .layout import addhx
        h1("追加した機器の計算")
        try:
            C = addhx.coolers(s["ref"], s["V"], s["op"])
        except (ValueError, ArithmeticError) as e:
            C = []
            p_(f"熱交換器の能力は判定できません（運転条件から流量が決まりません: {e}）。")
        for c in C:
            r = c["r"]
            p_(f"【{c['name']}】" + ("能力は判定できません。" if r is None else "") + c["why"] + "。" + (c["fix"] + "。" if c["fix"] else "") + ("計算の方法: " + c["method"] + "。" if r else ""))
        if any(c["r"] for c in C):
            tb("熱交換器の能力", ("機器", "熱量 kW", "ガス入口 ℃", "ガス出口 ℃", "水量 m³/h", "水出口 ℃", "ガス側 kPa", "水側 kPa", "判定"), [(c["name"], *(n(c["r"][k], d) for k, d in (("Q", 1), ("T1", 1), ("T2", 1), ("qw", 1), ("tw2", 1), ("dp", 2), ("dpw", 2))), ST[c["state"]]) for c in C if c["r"]], (2.4, 1, 1.1, 1.1, 1.1, 1.1, 1.1, 1.1, 1))
        F = addhx.strength(X, s["V"], s["op"], lambda i: next(q["material"] for q in X if q["iid"] == i))
        if F:
            tb("公式による強度", ("機器", "項目", "計算値", "基準", "単位", "判定"), [(nm_, q["name"], n(q["val"]), n(q["lim"]), q["unit"], ST[q["state"]]) for nm_, q in F], (2, 3.4, 1.1, 1.1, .8, .9))
            p_("必要板厚・応力は基準以下、反力は基準以上で適合とします。板厚は腐れ代を含みません。管板は周辺を単純支持した円板の式、サドルは Zick の方法（満水、接触角 120°）による概算です。製作前に適用規格で確認してください。")
    from .layout import summary
    summary.blocks(s, lay, h1, p_, tb, lambda *a: B.append(("chart", *a)))
    nc = [(q["name"], REGISTRY[q["type"]].nocalc) for q in s["parts"] if REGISTRY[q["type"]].nocalc]
    if nc:
        h1("強度を計算していない機器")
        p_("次の機器は「判定できない（対象外）」です。問題がないという意味ではありません。")
        tb("対象外の機器", ("機器", "理由"), nc, (2, 6))
    h1("寸法一覧")
    rows = []
    cnt = {}
    for q in s["parts"]:
        if q["aux"]:
            continue
        for x in REGISTRY[q["type"]].params:
            m = s["meta"].get(q["iid"], {}).get(x.key, {})
            src = "linked" if x.key in s["linked"].get(q["iid"], []) else m.get("src", "assumed")
            cnt[src] = cnt.get(src, 0) + 1
            rows.append((q["name"], x.label, n(s["V"][q["iid"]][x.key]), x.unit if x.unit != "-" and not isinstance(s["V"][q["iid"]][x.key], (str, bool, list)) else "", SOURCES[src][0], f"±{2 * m['sigma']:.2f}" if m.get("sigma") else ""))
    p_("寸法の根拠の内訳: " + "、".join(f"{SOURCES[k][0]} {v}" for k, v in sorted(cnt.items(), key=lambda t: -t[1])) + "。「仮定」は一般的な比率から置いた値で、製作前に実測または図面で確定が必要です。")
    tb("部品寸法", ("部品", "寸法", "値", "単位", "根拠", "95%幅"), rows, (2, 2, 1, 1, 1, 1))
    h1("前提と限界")
    for t in ("性能は幾何形状と一般的な損失係数から求めた推定値です。実機の試験値で風量・動力の補正係数を合わせてから、絶対値の判断に使ってください。", "応力解析は線形弾性です。塑性、接触、熱応力、疲労き裂、溶接部の詳細は含みません。", "規格に基づく許容値・フランジ寸法は代表値です。適用版の規格原本で確認してください。法規の申請・検査に用いる強度計算書の代わりにはなりません。", "補機（電動機・増速機・制御盤など）は配置確認用の簡略形状です。"):
        p_("・" + t)
    return dict(title=s["name"], sub=f"{U.name}  技術報告書", rev=s["rev"], date=s["modified"], info=s["info"], blocks=B, filename=f"{s['name']}_報告書".replace("/", "_"))


def scene_png(unit, V, w=1500, h=900):
    import cv2
    from .geom import mesh_of
    from .parts.unit import matrix
    from .render import intrinsics, look_at, raster
    U = get_unit(unit)
    pl = U.place(V)
    VV, TT, CC, o = [], [], [], 0
    for i, t, *_ in U.parts:
        m = mesh_of(t, V[i])
        M = matrix(pl[i])
        VV.append(m["v"] @ M[:3, :3].T + M[:3, 3])
        TT.append(m["t"] + o)
        o += len(m["v"])
        c = REGISTRY[t].color.lstrip("#")
        CC.append(np.tile([int(c[j:j + 2], 16) / 255 for j in (4, 2, 0)], (len(m["t"]), 1)))
    X = np.vstack(VV).astype(float)
    ce, d = (X.min(0) + X.max(0)) / 2, np.linalg.norm(np.ptp(X, axis=0))
    R, t = look_at(ce + np.array([.75, -1.15, .7]) * d, ce)
    Y = X @ np.asarray(R).T + np.asarray(t).ravel()                          # 画面いっぱいに収める
    uv = Y[:, :2] / Y[:, 2:]
    a, z = uv.min(0), uv.max(0)
    K = np.array(intrinsics(min(w / (z[0] - a[0]), h / (z[1] - a[1])) * .94, w, h), float)
    K[0, 2], K[1, 2] = w / 2 - K[0, 0] * (a[0] + z[0]) / 2, h / 2 - K[1, 1] * (a[1] + z[1]) / 2
    im, _ = raster(X, np.vstack(TT), np.vstack(CC), K, R, t, w, h, np.full((h, w, 3), 255, "f4"), spec=.1)
    return cv2.imencode(".png", np.clip(im, 0, 255).astype("u1"))[1].tobytes()


def _mpl_font():
    """グラフの書体。Meiryo UI が PC にあれば使う（.ttc の 3 番目なので、取り出してから渡す）。無ければ代替書体"""
    import tempfile
    from pathlib import Path
    from matplotlib.font_manager import FontProperties
    from .draw.export import _find
    r = _find(["meiryo.ttc"])
    if r:
        f = Path(tempfile.gettempdir()) / "crwb_meiryoui.ttf"
        try:
            if not f.exists():
                from fontTools.ttLib import TTCollection
                TTCollection(str(r)).fonts[2].save(str(f))
            return FontProperties(fname=str(f))
        except Exception:
            pass
    r = _find(["ipagp.ttf", "ipag.ttf"])
    return FontProperties(fname=str(r)) if r else FontProperties()


COL = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac")            # 画面のグラフと同じ順
DASH = ("-", (0, (5, 1.6)), (0, (1.4, 1.4)), (0, (6, 1.5, 1.4, 1.5)), "-")      # 白黒で印刷しても見分けられるようにする


def chart_png(xl, x, panels, w=1500, h=930):
    """小さなグラフを 2 列に並べる。panels: [(縦軸名, [(名前, 値の列)], 基準線 (値, 名前) か None)]"""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fp = _mpl_font()
    F = lambda z, **k: dict(fontproperties=fp, fontsize=z, color="#33404d", **k)
    g = Figure(figsize=(w / 200, h / 200), dpi=200, facecolor="white")
    FigureCanvasAgg(g)
    for j, (yl, L, ref) in enumerate(panels):
        a = g.add_subplot((len(panels) + 1) // 2, 2, j + 1)
        for k, (nm, y) in enumerate(L):
            a.plot(x, y, color=COL[k % 5], ls=DASH[k % 5], lw=1.4, label=nm, solid_capstyle="round")
        if ref:
            a.axhline(ref[0], color="#666666", lw=.9, ls=(0, (4, 3)), label=ref[1])
        lo, hi = a.get_ylim()
        if hi - lo < 1e-3 * max(abs(hi), abs(lo)):                       # ほとんど変わらない値を、大きく揺れて見せない
            m = (hi + lo) / 2
            a.set_ylim(m - .05 * abs(m), m + .05 * abs(m))
        a.set_title(yl, loc="left", pad=4, **F(8))
        a.grid(axis="y", color="#e3e8ee", lw=.6)
        a.set_axisbelow(True)
        for s in ("top", "right", "left"):
            a.spines[s].set_visible(False)
        a.spines["bottom"].set_color("#9aa5b1")
        a.tick_params(length=0, labelsize=6.5, labelcolor="#5b6773")
        a.yaxis.get_major_formatter().set_useOffset(False)
        for q in (*a.get_xticklabels(), *a.get_yticklabels()):
            q.set_fontproperties(fp)
            q.set_fontsize(6.5)
        a.margins(x=.01)
        if j >= len(panels) - 2:
            a.set_xlabel(xl, **F(7))
        if len(L) + bool(ref) > 1:
            q = fp.copy()
            q.set_size(6.3)
            a.legend(prop=q, frameon=False, loc="upper center", bbox_to_anchor=(.5, -.1 if j < len(panels) - 2 else -.24), ncol=2 if len(L) + bool(ref) > 3 or any(len(z[0]) > 9 for z in L) else 4, handlelength=2.6, columnspacing=1.2, labelcolor="#33404d", borderaxespad=0)
    g.subplots_adjust(left=.07, right=.985, top=.945, bottom=.155, hspace=.62, wspace=.17)
    b = io.BytesIO()
    g.savefig(b, format="png")
    return b.getvalue()


def _num(x):
    return str(x).split(" ±")[0].replace(",", "").replace(".", "").lstrip("+-±").rstrip("%").isdigit()


def _numcol(rows, j):
    """数値が過半の列か（見出しを右寄せにする）"""
    return sum(_num(r[j]) for r in rows) * 2 > len(rows)


def sign(i):
    return ("作成", "確認", "承認"), [i.get(k) or "" for k in ("drawn", "checked", "approved")]


def _shade(st):
    return {"判定できない": "ECE8F6", "適合": "E3F4E6", "一致": "E3F4E6", "注意": "FFF2D1", "不適合": "FBE0E0"}.get(st) or ("FBE0E0" if str(st).startswith("不一致") else "FFF2D1" if str(st).startswith("差あり") else None)


# ---------------- Excel ----------------
def xlsx(progress, d, out):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    th = Side(style="thin", color="C9D1DA")
    F = lambda **k: Font(name=FONT, **k)
    ws, r = None, 1
    for b in d["blocks"]:
        if b[0] == "h1":
            ws = wb.create_sheet(b[1].split(". ", 1)[-1][:28])
            ws.sheet_view.showGridLines = False
            ws["A1"] = b[1]
            ws["A1"].font = F(size=14, bold=True, color="123B6D")
            ws["A2"] = f"{d['title']}　版 {d['rev']}　{d['date']}"
            ws["A2"].font = F(size=9, color="666666")
            r = 4
            ws._w = {}
            ws.page_setup.orientation = "landscape"
            ws.page_setup.paperSize = 9
            ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
            ws.sheet_properties.pageSetUpPr.fitToPage = True
        elif b[0] == "p":
            c = ws.cell(r, 1, b[1])
            c.font, c.alignment = F(size=10), Alignment(wrap_text=True, vertical="top")
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
            ws.row_dimensions[r].height = 16 * (1 + len(b[1]) // 62)
            r += 1
        elif b[0] == "table":
            r += 1
            ws.cell(r, 1, b[1]).font = F(size=11, bold=True)
            r += 1
            top = r
            for j, x in enumerate(b[2]):
                c = ws.cell(r, j + 1, x)
                c.font, c.fill, c.alignment = F(size=10, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E79"), Alignment(horizontal="center", vertical="center", wrap_text=True)
            for row in b[3]:
                r += 1
                for j, x in enumerate(row):
                    v = x
                    if isinstance(x, str):
                        try:
                            v = float(x.replace(",", ""))
                        except ValueError:
                            pass
                    c = ws.cell(r, j + 1, v)
                    c.font, c.border = F(size=10), Border(bottom=th)
                    c.alignment = Alignment(horizontal="right" if isinstance(v, (int, float)) else "left", vertical="center", wrap_text=len(str(x)) > 26)
                    if isinstance(v, float):
                        q = x.split(".")
                        c.number_format = "#,##0" + ("." + "0" * len(q[1]) if len(q) > 1 else "")
                    s = _shade(x)
                    if s:
                        c.fill = PatternFill("solid", fgColor=s)
                    L = sum(2 if ord(z) > 255 else 1.1 for z in str(x))
                    ws._w[j] = max(ws._w.get(j, 9), min(L + 3, 46))
            for j, x in enumerate(b[2]):
                ws._w[j] = max(ws._w.get(j, 9), min(sum(2 if ord(z) > 255 else 1.1 for z in x) + 3, 30))
            for j, w in ws._w.items():
                ws.column_dimensions[get_column_letter(j + 1)].width = w
            if len(b[3]) > 25:
                ws.auto_filter.ref = f"A{top}:{get_column_letter(len(b[2]))}{r}"
                ws.freeze_panes = f"A{top + 1}"
            r += 1
        elif b[0] == "scene":
            progress(.4, "3D の図を作成しています")
            im = Image(io.BytesIO(scene_png(b[1], b[2])))
            im.width, im.height = 600, 360
            ws.add_image(im, "F4")
        elif b[0] == "chart":
            progress(.6, "グラフを作成しています")
            r += 1
            ws.cell(r, 1, b[1]).font = F(size=11, bold=True)
            im = Image(io.BytesIO(chart_png(*b[2:])))
            im.width, im.height = 750, 465
            ws.add_image(im, f"A{r + 1}")
            r += 25
    wb.save(out)


# ---------------- Word ----------------
def docx(progress, d, out):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
    D = Document()
    s = D.sections[0]
    s.page_width, s.page_height, s.left_margin, s.right_margin, s.top_margin, s.bottom_margin = Mm(210), Mm(297), Mm(20), Mm(20), Mm(20), Mm(18)
    for nm in ("Normal", "Heading 1", "Heading 2", "Title", "Header", "Footer"):
        st = D.styles[nm]
        st.font.name = FONT
        rp = st.element.get_or_add_rPr()
        rf = rp.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rp.append(rf)
        for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(a), FONT)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(a), None)
    D.styles["Normal"].font.size = Pt(10)
    D.styles["Normal"].paragraph_format.space_after = Pt(4)
    for nm, z in (("Heading 1", 14), ("Heading 2", 11)):
        D.styles[nm].font.size, D.styles[nm].font.color.rgb = Pt(z), RGBColor(0x12, 0x3B, 0x6D)
    t = D.add_paragraph()
    q = t.add_run(d["title"])
    q.bold, q.font.size = True, Pt(20)
    D.add_paragraph(f"{d['sub']}　版 {d['rev']}　{d['date']}")
    i = d["info"]
    T = D.add_table(2, 3)
    T.style, T.alignment, T.autofit = "Table Grid", 2, False
    for q in T.columns:
        q.width = Mm(26)
    for r_, row in enumerate(sign(i)):
        for j, x in enumerate(row):
            c = T.cell(r_, j)
            c.width = Mm(26)
            c.paragraphs[0].alignment = AL.CENTER
            c.paragraphs[0].paragraph_format.space_after = Pt(0)
            c.paragraphs[0].add_run(x or " ").font.size = Pt(9 if r_ == 0 else 14)
    s.footer.paragraphs[0].alignment = AL.CENTER
    r = s.footer.paragraphs[0].add_run()
    for ty, tx in (("begin", None), (None, "PAGE"), ("end", None)):
        e = OxmlElement("w:fldChar" if ty else "w:instrText")
        if ty:
            e.set(qn("w:fldCharType"), ty)
        else:
            e.text = tx
        r._r.append(e)

    def shade(c, col):
        e = OxmlElement("w:shd")
        e.set(qn("w:val"), "clear")
        e.set(qn("w:fill"), col)
        c._tc.get_or_add_tcPr().append(e)
    for k, b in enumerate(d["blocks"]):
        progress(k / len(d["blocks"]), "Word を作成しています")
        if b[0] == "h1":
            D.add_heading(b[1], 1)
        elif b[0] == "p":
            D.add_paragraph(b[1])
        elif b[0] == "scene":
            D.add_picture(io.BytesIO(scene_png(b[1], b[2])), width=Mm(150))
            D.paragraphs[-1].alignment = AL.CENTER
        elif b[0] == "chart":
            D.add_heading(b[1], 2)
            D.add_picture(io.BytesIO(chart_png(*b[2:])), width=Mm(168))
        else:
            D.add_heading(b[1], 2)
            hd, rows = b[2], b[3]
            T = D.add_table(1 + len(rows), len(hd))
            T.style = "Table Grid"
            T.autofit = False
            w = b[4] or [1] * len(hd)
            W = [170 * x / sum(w) for x in w]
            fs = Pt(8 if len(hd) > 6 or len(rows) > 40 else 9)
            for j in range(len(hd)):
                T.columns[j].width = Mm(W[j])
            cells = list(T._cells)
            m = len(hd)
            for r_, row in enumerate([hd] + list(rows)):
                for j, x in enumerate(row):
                    c = cells[r_ * m + j]
                    c.width = Mm(W[j])
                    p = c.paragraphs[0]
                    p.paragraph_format.space_after = Pt(0)
                    u = p.add_run(str(x))
                    u.font.size = fs
                    if r_ == 0:
                        u.bold = True
                        u.font.color.rgb = RGBColor(255, 255, 255)
                        shade(c, "1F4E79")
                        if _numcol(rows, j):
                            p.alignment = AL.RIGHT
                    else:
                        if _num(x):
                            p.alignment = AL.RIGHT
                        if _shade(x):
                            shade(c, _shade(x))
            e = OxmlElement("w:tblHeader")
            T.rows[0]._tr.get_or_add_trPr().append(e)
            D.add_paragraph()
    D.save(out)


# ---------------- PDF ----------------
def pdf(progress, d, out):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle as PS
    from reportlab.lib.units import mm
    from reportlab.platypus import CondPageBreak, Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape
    from .draw.export import pdf_fonts
    f0, f1, _ = pdf_fonts()
    P = PS("p", fontName=f0, fontSize=9.5, leading=15, wordWrap="CJK", spaceAfter=3)
    H1, H2 = PS("h1", parent=P, fontName=f1, fontSize=14, leading=20, textColor="#123B6D", spaceBefore=12, spaceAfter=5), PS("h2", parent=P, fontName=f1, fontSize=10.5, leading=16, spaceBefore=7)
    i = d["info"]
    E = [Paragraph(escape(d["title"]), PS("t", parent=P, fontName=f1, fontSize=20, leading=28)), Paragraph(escape(f"{d['sub']}　版 {d['rev']}　{d['date']}"), P)]
    E.append(Table([[Paragraph(x, PS("s", parent=P, fontSize=8, leading=11, alignment=1, spaceAfter=0)) for x in q] for q in sign(i)], [26 * mm] * 3, [5.5 * mm, 11 * mm], hAlign="RIGHT", style=TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#8a94a0")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])))
    for k, b in enumerate(d["blocks"]):
        progress(.8 * k / len(d["blocks"]), "PDF を作成しています")
        if b[0] == "h1":
            E += [CondPageBreak(62 * mm), Paragraph(escape(b[1]), H1)]
        elif b[0] == "p":
            E.append(Paragraph(escape(b[1]), P))
        elif b[0] == "scene":
            E.append(Image(io.BytesIO(scene_png(b[1], b[2])), 140 * mm, 84 * mm))
        elif b[0] == "chart":
            E += [CondPageBreak(120 * mm), Paragraph(escape(b[1]), H2), Image(io.BytesIO(chart_png(*b[2:])), 172 * mm, 172 * 930 / 1500 * mm)]
        else:
            hd, rows = b[2], b[3]
            w = b[4] or [1] * len(hd)
            z = 7 if len(hd) > 6 else 8.5
            C, CR, CH = PS("c", parent=P, fontSize=z, leading=z * 1.35, spaceAfter=0), None, PS("ch", parent=P, fontName=f1, fontSize=z, leading=z * 1.35, textColor="#ffffff", spaceAfter=0)
            CR = PS("cr", parent=C, alignment=TA_RIGHT)
            sty = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")), ("LINEBELOW", (0, 1), (-1, -1), .3, colors.HexColor("#c9d1da")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
            for r, row in enumerate(rows):
                for j, x in enumerate(row):
                    if _shade(x):
                        sty.append(("BACKGROUND", (j, r + 1), (j, r + 1), colors.HexColor("#" + _shade(x))))
            CHR = PS("chr", parent=CH, alignment=TA_RIGHT)
            E += [CondPageBreak(min(38, 16 + 6 * len(rows)) * mm), Paragraph(escape(b[1]), H2), Table([[Paragraph(escape(str(x)), CHR if _numcol(rows, j) else CH) for j, x in enumerate(hd)]] + [[Paragraph(escape(str(x)), CR if _num(x) else C) for x in row] for row in rows], [174 * mm * x / sum(w) for x in w], repeatRows=1, style=TableStyle(sty)), Spacer(1, 4)]

    def foot(c, doc):
        c.setFont(f0, 8)
        c.setFillGray(.4)
        c.drawString(18 * mm, 10 * mm, d["title"][:60])
        c.drawRightString(192 * mm, 10 * mm, f"{doc.page}")
    SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=17 * mm, title=d["title"], author="").build(E, onFirstPage=foot, onLaterPages=foot)
