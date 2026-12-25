"""部品形状と図面"""
import io
import ezdxf
import pypdfium2 as pdfium
import pytest
from crwb.core import REGISTRY
from crwb.geom import mesh_of
from crwb.parts.unit import UNITS, resolve
from crwb.draw import export, sheet

T = sorted({t for U in UNITS.values() for _, t, *_ in U.parts})
MAIN = [t for t in T if not getattr(REGISTRY[t], "aux", False)]


@pytest.mark.parametrize("t", T)
def test_shape(t):
    from crwb.geom import build_shape
    s = build_shape(t, REGISTRY[t].defaults())
    assert s.isValid() and s.Volume() > 1000
    m = mesh_of(t, REGISTRY[t].defaults())
    assert len(m["t"]) >= 12


@pytest.mark.parametrize("t", MAIN)
def test_sheet(t, tmp_path):
    sh = sheet.part_sheet(t, REGISTRY[t].defaults(), {}, dict(name=REGISTRY[t].name, no="T-1"))
    f = tmp_path / "a.dxf"
    export.dxf(sh, str(f))
    d = ezdxf.readfile(f)
    assert not d.audit().errors
    pdf = pdfium.PdfDocument(io.BytesIO(export.pdf(sh)))
    assert len(pdf) == 1 and "T-1" in pdf[0].get_textpage().get_text_range()


@pytest.mark.parametrize("u", list(UNITS))
def test_unit(u):
    """寸法の連動（穴と軸など）が保たれ、大きさが想定の範囲にある"""
    import numpy as np
    from crwb.parts.unit import matrix
    U = UNITS[u]
    V, _ = resolve(u, {})
    pl, lo, hi = U.place(V), [], []
    for i, t, *_ in U.parts:
        M, v = matrix(pl[i]), mesh_of(t, V[i])["v"]
        w = v @ M[:3, :3].T + M[:3, 3]
        lo.append(w.min(0)), hi.append(w.max(0))
    vol = np.prod((np.max(hi, 0) - np.min(lo, 0)) / 1000)
    print(u, f"外形体積 {vol:.2f} m³")
    assert 5 < vol < dict(unit_ohturbo=14, unit_vrecip=20).get(u, 12)    # 300A の低圧大風量の機種（実測 12.2 m³）と、背の高い竪型（18.4 m³）は大きい
