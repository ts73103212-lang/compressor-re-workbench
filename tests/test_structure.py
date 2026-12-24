"""架構系の部品: 形状の有効性、寸法を振った時の生成、三面図"""
import io
import ezdxf
import pypdfium2 as pdfium
import pytest
from crwb.core import REGISTRY, _build_raw
from crwb.draw import export, sheet

T = ["steelframe", "ladder", "stairs", "handrail", "enclosure"]


def raw(t, v):
    import json
    return _build_raw(t, json.dumps(v))


@pytest.mark.parametrize("t", T)
def test_vary(t):
    """各数値を ±20% 変えても成立する（範囲外は範囲の端に丸める）"""
    C = REGISTRY[t]
    s = raw(t, C.defaults())
    assert s.isValid() and s.Volume() > 1e5
    bad = []
    for p in C.params:
        if p.kind not in ("float", "int"):
            continue
        for k in (.8, 1.2):
            x = min(max(p.default * k, p.lo), p.hi)
            x = round(x) if p.kind == "int" else x
            if x == p.default:
                continue
            try:
                s = raw(t, C.clean({p.key: x}))
                assert s.isValid() and s.Volume() > 1e5
            except Exception as e:
                bad.append((p.key, x, repr(e)))
    assert not bad, bad


@pytest.mark.parametrize("t", T)
def test_choice(t):
    """選択肢を 1 つずつ変えても成立する"""
    C = REGISTRY[t]
    for p in C.params:
        for c in p.choices if p.kind == "choice" else ():
            if c == p.default:
                continue
            try:
                v = C.clean({p.key: c})
            except ValueError:                                           # 組合せの検査で理由を示して断るもの
                continue
            s = raw(t, v)
            assert s.isValid() and s.Volume() > 1e5, (p.key, c)


@pytest.mark.parametrize("t", T)
def test_sheet(t, tmp_path):
    C = REGISTRY[t]
    sh = sheet.part_sheet(t, C.defaults(), {}, dict(name=C.name, no="T-1"))
    assert sh.fit
    f = tmp_path / "a.dxf"
    export.dxf(sh, str(f))
    assert not ezdxf.readfile(f).audit().errors
    pdf = pdfium.PdfDocument(io.BytesIO(export.pdf(sh)))
    assert len(pdf) == 1 and "T-1" in pdf[0].get_textpage().get_text_range()
