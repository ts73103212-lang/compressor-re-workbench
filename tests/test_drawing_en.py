"""図面に出る文字が英語になっていること。画面の日本語と、利用者が入力した文字は変えないこと"""
import pytest
from crwb.core import REGISTRY, SOURCES
from crwb.draw.en import JP, T
from crwb.parts.unit import _solve, get_unit
from crwb.standards import MATERIALS

UNITS = ("unit_screw", "unit_turbo", "unit_recip")
TYPES = sorted(t for t in REGISTRY if not t.startswith("unit"))


def left(L):
    return [s for s in map(str, L) if JP.search(T(s))]


def test_vocabulary():
    """部品名・項目名・選択肢・注記・出所のすべてに英語がある"""
    L = [v[0] for v in SOURCES.values()] + list(MATERIALS)
    for t in TYPES:
        c = REGISTRY[t]
        L += [c.name, *(q.label for q in c.params), *(x for q in c.params if q.kind == "choice" for x in q.choices), *c.note_lines, *c.notes(c.clean({}))]
        for q in c.params:
            for x in q.choices or () if q.kind == "choice" else ():
                try:
                    L += c.notes(c.clean({q.key: x}))
                except ValueError:                                       # 組合せとして成り立たない選択肢
                    pass
    for u in UNITS:
        U = get_unit(u)
        L += [U.name, U.name + " 配管計装図", *(q[2] for q in U.parts)]
        V, _ = _solve(U, {}, {})
        L += [n for i, t, *_ in U.parts for n in REGISTRY[t].notes(V[i])]
    assert not left(L)


@pytest.mark.parametrize("t", [t for t in TYPES if t != "steelframe"])
def test_views(t):
    """ビューの名前と、図中の寸法・引出しの文字"""
    c = REGISTRY[t]
    W = c.views(c.clean({}))
    L = [w.title for w in W] + [w.title.replace("断面 A-A", "断面（中心線を通る面）") for w in W]
    L += [d[k] for w in W for d in w.dims for k in ("text", "tol") if d.get(k)]
    assert not left(L)


def test_user_text_is_kept():
    """訳せない語が混じる名前と、案件名・氏名はそのまま出す"""
    from crwb.draw import export, sheet
    assert T("左の安全弁") == "左の安全弁" and T("1段シリンダ") == "1st Stage Cylinder" and T("配管（写真から）2") == "Pipe 2 (from Photo)"
    s = sheet.part_sheet("gasket", {}, {}, dict(name="ガスケット", no="A-1", project="圧縮機 更新", drawn="製図", rev="0"))
    tx = [i["s"] for i in s.it if i["t"] == "text"]
    assert "圧縮機 更新" in tx and "製図" in tx and "Gasket" in tx
    assert {q for q in tx if JP.search(q)} == {"圧縮機 更新", "製図"}
    assert "FRONT VIEW" in export.svg(s) or "SECTION" in export.svg(s)


@pytest.mark.parametrize("u", UNITS)
def test_unit_sheets(u):
    """全体図と配管計装図（表題欄・部品表・注記）"""
    from crwb.draw import sheet
    V, _ = _solve(get_unit(u), {}, {})
    for acc in (False, True):
        s = sheet.unit_sheet(u, V, dict(name=get_unit(u).name + (" 配管計装図" if acc else ""), status="参考図"), acc=acc)
        assert not [i["s"] for i in s.it if i["t"] == "text" and JP.search(i["s"])]
        assert not [d for d in s.dims if JP.search(d["text"])]
