"""報告書の「配置の検証」「模擬運転」の節: 未実施・検討中の案・変更前を書き分け、判定できない項目を落とさない"""
import html
import zipfile
import pytest
from crwb import report, tasks
from crwb.layout import search, summary
from test_layout_api import cl, wait  # noqa: F401
from test_layout_physics import proj


@pytest.fixture(scope="module")
def res():
    p = proj("unit_turbo")
    c = search.check(p, {}, False)
    t = tasks.layout_test(lambda *a: None, p, {}, ["rated", "slam"], {})
    return tasks.clean(dict(check=dict(c, at="2026-01-02 03:04"), test=dict(t, at="2026-01-02 03:05")))


def make(lay, of="now"):
    B = []
    lay = lay and {k: v and dict(v, of=of) for k, v in lay.items()}
    s = dict(layout=dict(mv={"cooler": [100, 0, 0, 90]}, rt={"l_d1": []}, sp=[]), parts=[dict(iid="cooler", name="中間冷却器")])
    summary.blocks(s, lay, lambda t: B.append(("h1", f"{len(B)}. {t}")), lambda t: B.append(("p", t)), lambda ti, hd, rows, w=None: B.append(("table", ti, hd, rows, w)), lambda *a: B.append(("chart", *a)))
    return B


def text(B):
    return "\n".join(b[1] if b[0] in ("h1", "p") else b[1] + "".join(map(str, b[3])) if b[0] == "table" else b[1] for b in B)


def test_not_done():
    t = text(make(None))
    assert "配置の検証はまだ行っていません" in t and "模擬運転はまだ行っていません" in t and "適合" not in t.replace("規格への適合", "")
    assert "中間冷却器: X +100 mm、90° 回転" in t and "引き直した配管 1 本" in t


def test_state(res):
    a, b, c = (text(make(res, k)) for k in ("now", "draft", "old"))
    assert "【注意】" not in a and "まだ採用していない検討中の案" in b and "変更前のもの" in c and c.count("【注意】") == 2


def test_nothing_is_dropped(res):
    """不適合・注意・判定できない は、すべて理由と一緒に載る。件数は表と一致する"""
    B = make(res)
    rows = {b[1]: b[3] for b in B if b[0] == "table"}
    I = res["check"]["items"]
    for t, ks in (("不適合と注意", ("ng", "warn")), ("判定できない項目", ("na",))):
        want = [(q["name"], q["why"]) for k in ks for q in I if q["state"] == k]
        assert want and [(r[2], r[3]) for r in rows[t]] == want
    assert rows["判定のまとめ（件数）"][-1][1:] == tuple(str(res["check"]["count"][k]) for k in ("ng", "warn", "na", "ok"))
    X = [x for q in res["test"]["tests"] for x in q["items"]]
    assert len(rows["不適合・注意・判定できない"]) == sum(x["state"] != "ok" for x in X) and len(rows["適合した項目"]) == sum(x["state"] == "ok" for x in X)
    assert len(rows["試験の条件（仮定値）"]) == len(res["test"]["info"]["assume"])
    assert any(b[0] == "p" and "行っていない試験: 起動" in b[1] for b in B)
    assert [b[1] for b in B if b[0] == "chart"] == ["定格運転の時間変化", "吐出弁の急閉の時間変化"]


@pytest.mark.parametrize("f", ("xlsx", "docx", "pdf"))
def test_files(res, f, tmp_path):
    d = dict(title="試験", sub="報告書", rev="0", date="", info={}, blocks=make(res))
    o = tmp_path / ("r." + f)
    getattr(report, f)(lambda *a: None, d, str(o))
    if f == "pdf":
        assert o.read_bytes()[:4] == b"%PDF"
        return
    z = zipfile.ZipFile(o)
    assert sum("media/" in n for n in z.namelist()) == 2                  # グラフ 2 枚
    x = html.unescape("".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xml")))   # Excel は文字を番号で書く
    assert "Meiryo UI" in x and "判定できない" in x


def test_api(cl):  # noqa: F811
    from crwb import store
    from crwb.app import _lay_report
    pid = cl.post("/api/projects", json=dict(name="報告書", unit="unit_screw")).json()["id"]
    u = f"/api/p/{pid}/layout"
    assert _lay_report(pid) == dict(check=None, test=None)
    cl.post(u + "/plan", json=dict(mv={"cooler": [100, 0, 0, 0]}))
    wait(cl, cl.post(u + "/check"))
    assert _lay_report(pid)["check"]["of"] == "draft"
    cl.post(u + "/adopt")
    assert _lay_report(pid)["check"]["of"] == "now"
    d = report.collect(store.view(store.load(pid)), lambda *a: [], _lay_report(pid))
    t = text([b for b in d["blocks"] if b[0] != "scene"])
    assert "配置の検証" in t and "油クーラ: X +100 mm" in t and "模擬運転はまだ行っていません" in t
    cl.post(f"/api/p/{pid}/undo")
    assert _lay_report(pid)["check"]["of"] == "old"
