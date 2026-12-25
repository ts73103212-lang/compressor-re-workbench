"""同梱サンプル（tools/make_samples.py で作り直す）が、今の部品の形と計算に合っているか"""
import pytest
from crwb import samples, store
from crwb.perf import system

FEM = dict(recip=["cyl1", "crank"], turbo=["imp1"], screw=["casing", "male", "sep"])
EXT = dict(recip=["frame", "cyl1", "cyl2"], turbo=[], screw=["casing", "cover_d", "cover_s"])


@pytest.mark.parametrize("k", list(samples.LIST))
def test_sample_is_current(k):
    p = store.load(samples.create(k)["id"])
    v = store.view(p)
    R = v["results"]
    assert {"perf", "opt", "itf", *(f"fem:{i}:0" for i in FEM[k])} <= set(R), list(R)
    assert not [n for n, r in R.items() if isinstance(r, dict) and r.get("stale")]
    for i in EXT[k]:
        assert v["V"][i]["ext"] == "あり"
    r = system.run(v["kind"], v["V"], p["op"])                             # 保存した性能が、今の計算と同じ
    assert R["perf"]["P"] == pytest.approx(r["P"], rel=1e-3)
    assert R["perf"]["q"] == pytest.approx(r["q"], rel=1e-3)
    assert len(p["photos"]) == (0 if k == "screw" else 2) and p["revs"]
