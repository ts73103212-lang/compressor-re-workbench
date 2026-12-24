"""性能計算: 物性・エネルギーの収支・傾向の確認（実機試験との照合は含まない）"""
import math
import pytest
from crwb.parts.unit import UNITS, resolve
from crwb.perf import gas as G, system
from crwb.perf.recip import chamber


def run(u, **kw):
    U = UNITS[u]
    return system.run(U.spec["kind"], resolve(u, {})[0], {**U.spec, **kw})


def test_gas():
    a = G.props("Air", 293.15, .101325)
    assert a["rho"] == pytest.approx(1.2045, rel=.002) and a["a"] == pytest.approx(343.2, rel=.003)
    m = G.props("Air", 273.15, .101325)["rho"] / 3600 * 1000
    assert G.normal_flow("Air", m) == pytest.approx(1000, rel=.01)


@pytest.mark.parametrize("u", ["unit_screw", "unit_turbo", "unit_recip"])
def test_energy(u):
    """軸動力は、同じ流量の等温圧縮の仕事より大きく、断熱効率は 1 未満"""
    r, op = run(u), UNITS[u].spec
    a = G.props(op["gas"], op["ts"] + 273.15, op["ps"])
    iso = op["ps"] * 1e6 / a["rho"] * math.log(r["pd"] / op["ps"]) * r["m"] / 1000 if "pd" in r else op["ps"] * 1e6 / a["rho"] * math.log(op["pd"] / op["ps"]) * r["m"] / 1000
    assert r["P"] > iso and .5 < r["eta"] < .95
    assert r["m"] == pytest.approx(r["q"] / 60 * a["rho"], rel=.01)


@pytest.mark.parametrize("u", ["unit_screw", "unit_recip"])
def test_trend(u):
    """圧力を上げると動力が増え、容積形の風量はわずかに減る。回転数にほぼ比例する"""
    op = UNITS[u].spec
    a, b, c = run(u), run(u, pd=op["pd"] * 1.1), run(u, rpm=op["rpm"] * .9)
    assert b["P"] > a["P"] and .93 * a["q"] < b["q"] < a["q"]
    assert c["q"] / a["q"] == pytest.approx(.9, abs=.03)


def test_turbo_similarity():
    """回転数を下げると、サージ点の流量・圧力比も下がる"""
    L = system.sweep("turbo", resolve("unit_turbo", {})[0], UNITS["unit_turbo"].spec)["lines"]
    q = [x["pts"][0]["q"] for x in L if x["pts"]]
    p = [x["pts"][0]["pd"] for x in L if x["pts"]]
    assert q == sorted(q) and p == sorted(p)


def test_calibration():
    a, b = run("unit_screw"), run("unit_screw", cal_q=.95, cal_p=1.05)
    assert b["q"] / a["q"] == pytest.approx(.95) and b["P"] / a["P"] == pytest.approx(1.05)


def test_bad_input():
    with pytest.raises(ValueError):
        run("unit_screw", pd=.05)
