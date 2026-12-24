"""図の向きと寸法線の位置。寸法の端点が図形の外にあれば、図の向きか寸法の座標が逆になっている"""
import numpy as np
import pytest
from crwb.core import REGISTRY
from crwb.draw.sheet import geometry, views_of
import crwb.parts.unit  # noqa: F401  部品の登録


@pytest.mark.parametrize("t", sorted(REGISTRY))
def test_dims_on_shape(t):
    v = REGISTRY[t].clean(REGISTRY[t].defaults())
    for w, g in zip(views_of(t, v, True), geometry(t, v, True)):
        x0, y0, x1, y1 = g["bbox"]
        m = .06 * max(x1 - x0, y1 - y0) + 1
        for d in w.dims:
            for q in ((d["p"], d["q"]) if d["k"] == "lin" else ((d["x"], d["y0"] - d["d"] / 2), (d["x"], d["y0"] + d["d"] / 2)) if d["k"] == "dia" else ()):
                assert x0 - m <= q[0] <= x1 + m and y0 - m <= q[1] <= y1 + m, f"{t} {w.title} {d['key']}: {q} が図形 {g['bbox']} の外"


@pytest.mark.parametrize("t", sorted(REGISTRY))
def test_third_angle(t):
    """平面図は正面図の上側から、側面図は左右から見た向きで、上下がそろっている"""
    v = REGISTRY[t].clean(REGISTRY[t].defaults())
    W = views_of(t, v, True)
    n, x = np.array(W[0].normal, float), np.array(W[0].xdir, float)
    u = np.cross(n, x)
    for w in W[1:]:
        a, b = np.array(w.normal, float), np.array(w.xdir, float)
        if w.section or abs(a @ x) < .99:
            continue
        assert np.cross(a, b) @ u > .99, f"{t} {w.title} の上下が正面図と違う"
