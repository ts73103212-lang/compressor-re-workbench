"""図面一式の範囲（主要機器だけ／全部品）と、大きな架構の尺度"""
import io, time, zipfile
import pypdfium2 as pdfium
from fastapi.testclient import TestClient
from crwb import app as A
from crwb.core import REGISTRY
from crwb.draw import sheet


def test_large_frame():
    """1:50 では A3 に収まらない架構を、1:60〜1:100 で収める"""
    v = dict(L=9000, W=4000)
    s = sheet.part_sheet("steelframe", v, {}, dict(name="Frame", no="F-1"))
    a, b = map(float, s.sc.split(":"))
    assert s.fit and a == 1 and 50 < b <= 100
    assert not sheet.part_sheet("steelframe", v, {}, dict(name="Frame", no="F-1"), scale="1:50").fit


def test_pack_main():
    """主要機器だけにすると、付属品の部品図が入らず、全体図と配管計装図は残る"""
    with TestClient(A.app) as c:
        pid = c.post("/api/projects", json=dict(name="一式", unit="unit_screw")).json()["id"]
        P = c.get(f"/api/p/{pid}").json()["parts"]
        n = sum(not REGISTRY[q["type"]].acc for q in P)
        j = c.post(f"/api/p/{pid}/pack", json=dict(fmts=["pdf"], scope="main")).json()
        t0 = time.time()
        while j["state"] in ("queued", "running"):
            assert time.time() - t0 < 400
            time.sleep(.5)
            j = c.get(f"/api/jobs/{j['id']}").json()
        assert j["state"] == "done" and j["result"]["count"] == n + 2 < len(P)
        z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/p/{pid}/file/{j['result']['file']}").content))
        assert z.namelist() == ["図面一式.pdf"] and len(pdfium.PdfDocument(z.read("図面一式.pdf"))) == n + 2
