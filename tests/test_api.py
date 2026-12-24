"""画面が使う API の通し確認"""
import time
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def c():
    from crwb.app import app
    with TestClient(app) as c:
        yield c


def ok(r):
    assert r.status_code < 300, r.text[:400]
    return r.json()


def job(c, j, t=170):
    t0 = time.time()
    while time.time() - t0 < t:
        r = ok(c.get("/api/jobs/" + (j["job"] if "job" in j else j["id"])))
        if r["state"] in ("done", "error", "cancelled"):
            assert r["state"] == "done", r
            return r["result"]
        time.sleep(.2)
    raise AssertionError("時間切れ")


def new(c, u="unit_screw"):
    return "/api/p/" + ok(c.post("/api/projects", json=dict(name="試験", unit=u)))["id"]


def test_edit_undo(c):
    u = new(c)
    s0 = ok(c.get(u))
    k = s0["V"]["male"]["L"]
    s = ok(c.post(u + "/edit", json=dict(values=dict(male=dict(L=k + 10)))))
    assert s["V"]["male"]["L"] == k + 10 and s["V"]["female"]["L"] == k + 10         # 雌ロータも連動
    assert ok(c.post(u + "/undo"))["V"]["male"]["L"] == k
    assert ok(c.post(u + "/redo"))["V"]["male"]["L"] == k + 10
    assert c.post(u + "/edit", json=dict(values=dict(male=dict(L=1e6)))).status_code == 400


def test_versions_zip(c):
    u = new(c, "unit_recip")
    ok(c.post(u + "/rev", json=dict(note="初版")))
    ok(c.post(u + "/edit", json=dict(values=dict(cyl1=dict(B=230)))))
    assert any("B" in str(x) or "内径" in str(x) for x in [ok(c.get(u + "/diff?a=A"))])
    z = c.get(u + "/export").content
    q = ok(c.post("/api/projects/import", files=dict(file=("a.zip", z))))
    assert ok(c.get("/api/p/" + q["id"]))["V"]["cyl1"]["B"] == 230


def test_perf_files(c):
    u = new(c, "unit_turbo")
    ok(c.post(u + "/perf"))
    assert ok(c.get(u))["results"]["perf"]["q"] > 50
    st = c.get(u + "/cad/imp1.step").content
    assert st.startswith(b"ISO-10303-21")
    assert c.get(u + "/sheet/imp1.pdf").content[:4] == b"%PDF"
    for f, h in (("xlsx", b"PK"), ("docx", b"PK"), ("pdf", b"%PDF")):
        r = job(c, ok(c.post(u + "/report", json=dict(fmt=f))))
        assert c.get(f"{u}/file/{r['file']}").content.startswith(h)


def test_guard(c):
    assert c.get("/api/projects", headers=dict(host="evil.example.com")).status_code >= 400       # 外部サイトからの呼出しを拒む
    assert c.get(new(c) + "/file/..%2f..%2fproject.json").status_code >= 400
