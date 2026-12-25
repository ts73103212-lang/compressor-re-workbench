"""閲覧版の書き出し（tools/make_viewer.py）。画面は tests/ui_viewer.js で確かめる"""
import base64, json, re, sys, zlib
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import make_viewer as mv                                                  # noqa: E402
from crwb.core import REGISTRY                                            # noqa: E402
from crwb.geom import mesh_of                                             # noqa: E402

UNITS3 = ("unit_screw", "unit_turbo", "unit_recip", "unit_ohturbo", "unit_vrecip")


class Cols:
    """web/viewer/view3d.js の Cols と同じ読み方"""
    def __init__(s, b64):
        s.b, s.p = np.frombuffer(zlib.decompress(base64.b64decode(b64), -15), "u1").astype(np.int64), 0

    def take(s, n):
        q = s.b[s.p:s.p + 3 * n].reshape(3, n)
        s.p += 3 * n
        u = q[0] | q[1] << 8 | q[2] << 16
        return np.where(u & 1, -((u + 1) >> 1), u >> 1)


def unpack(r):
    c, (nT, nI, *_) = Cols(r["d"]), r["n"]
    nv, nt = c.take(nT), c.take(nT)
    P = np.stack([c.take(nv.sum()) for _ in range(3)], 1)
    at = np.r_[0, np.cumsum(nv)]
    P = [np.cumsum(P[a:b], 0) for a, b in zip(at[:-1], at[1:])]
    ins = np.cumsum(np.stack([c.take(nI) for _ in range(4)], 1), 0)
    raw, T = c.take(nt.sum() * 3), []
    for a, n in zip(np.r_[0, np.cumsum(nt)[:-1]] * 3, nt * 3):
        m, t = -1, []
        for x in raw[a:a + n]:
            t.append(m + 1 - x)
            m = max(m, t[-1])
        T.append(np.array(t).reshape(-1, 3))
    return np.vstack([(P[j] + p)[T[j]] for j, *p in ins]) * r["s"]


@pytest.mark.parametrize("t", ["screw_casing", "impeller", "cylinder"])
def test_mesh_roundtrip(t):
    m = mesh_of(t, REGISTRY[t].defaults())
    r = mv.pack_mesh(m)
    q, w = unpack(r), m["v"][m["t"]]
    assert len(q) == r["nt"] == len(m["t"])
    assert np.abs(q - w).max() <= 1.5 * r["s"]                            # 刻みの 1.5 倍以内（まとめた時のずれを含む）


def test_slim_keeps_shape():
    s = mv.slim('<path d="M10,20 L30.5,20 L30.5,-4.25 A5,5 0 0 1 40,12 Z M1,1 L2,2"/>')
    assert s == '<path d="M10,20l20.5,0l0,-24.25a5 5 0 0 1 9.5,16.25zM1,1l1,1"/>'


@pytest.mark.parametrize("unit", UNITS3)
def test_perf_of_all_units(unit, tmp_path, monkeypatch):
    def skip(*a, **k):
        raise ValueError("試験では計算しない")
    monkeypatch.setattr(mv, "_opt", skip)

    class Ex:
        submit = skip
    D = mv.Design(unit)
    mv.do_calc(D, tmp_path, Ex(), lambda s: None)
    c = json.loads((tmp_path / "calc.json").read_text(encoding="utf-8"))
    p = c["perf"]
    assert "none" not in p and all(p[k] > 0 for k in ("q", "P", "sp", "eta", "T2"))
    assert p["checks"] and any(len(x["pts"]) > 2 for x in c["sweep"]["lines"])
    assert c["fem"] == dict(none="試験では計算しない") and "none" in c["opt"]   # できない項目は理由を出す


def small(out):
    """1 部品だけの小さい閲覧版"""
    d = out / "data" / "screw"
    d.mkdir(parents=True)
    (d / "model.json").write_text(json.dumps(dict(type="unit_screw", slug="screw", name="試験", desc="", size=[1, 1, 1], mass=1, parts=[{}])), encoding="utf-8")
    (d / "unit.svg").write_text("<svg><g></g></svg>", encoding="utf-8")
    mv.index(out)
    return d


def test_single_file(tmp_path):
    d = small(tmp_path / "v")
    f, = mv.single(tmp_path / "v", tmp_path / "s")
    t = f.read_text(encoding="utf-8")
    assert f.name == "viewer-screw.html"
    assert not re.search(r"""(src|href)=["']\./""", t)                    # 外のファイルを読まない
    m = json.loads(re.search(r'<script type="importmap">(.*?)</script>', t, re.S)[1])["imports"]
    names = set(m)
    for u in m.values():                                                  # すべての import の行き先がある
        s = base64.b64decode(u.split(",", 1)[1]).decode()
        assert set(re.findall(r"""^(?:import|export)[^;]*?from\s*['"]([^'"]+)['"]""", s, re.M)) <= names
        assert not re.search(r"""from\s*['"]\./""", s)
    assert set(re.findall(r'data-file="\./data/([^"]+)"', t)) == {"index.json", "screw/model.json", "screw/unit.svg"}
    (d / "unit.svg").write_text("<svg><script>x</script></svg>", encoding="utf-8")
    with pytest.raises(ValueError, match="埋め込めない"):
        mv.single(tmp_path / "v", tmp_path / "s")


def test_saved_project_is_used():
    """保存したプロジェクトの寸法・材質・運転条件・追加した部品が、書き出しに使われる"""
    from crwb import store
    p = store.create("閲覧版の試験", "unit_screw")
    store.edit_parts(p, dict(op="add", type="hvessel", name="追加の容器", place=dict(p=[0, 2600, 0])))
    p["op"]["pd"], p["materials"]["x1"], p["values"]["x1"] = .75, "SS400", dict(TL=2000.0)
    D = mv.Design("unit_screw", json.loads(json.dumps(p)))
    assert [(i, t, nm) for i, t, nm, _ in D.U.parts if i == "x1"] == [("x1", "hvessel", "追加の容器")]
    assert D.op["pd"] == .75 and D.V["x1"]["TL"] == 2000 and D.material("x1", "hvessel") == "SS400"
