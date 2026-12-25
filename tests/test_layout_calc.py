"""配置計算の部品定義（catalog）: 口の位置・向き・呼び径が標準配置で一致すること、概算質量と CAD 質量の差"""
import numpy as np
import pytest
from crwb.layout.catalog import body
from crwb.parts.unit import UNITS, get_unit, resolve, world


def ports(u, move=None):
    V, _ = resolve(u, {})
    U = get_unit(u)
    pl = U.place(V)
    if move:
        o, z, x = pl[move[0]]
        pl[move[0]] = (tuple(np.add(o, move[1])), z, x)
    out = []
    for i, t, *_ in U.parts:
        b = body(t, V[i])
        for q in b.ports if b else []:
            a = world(pl[i], q.p)
            out.append((i, t, q, a, world(pl[i], np.add(q.p, q.d)) - a))
    return out


def alone(P):
    """相手のない口。許容: 面のすき間・芯ずれの合計 1 mm、傾き 0.3°"""
    out = []
    for i, t, q, a, d in P:
        if not any(j != i and np.linalg.norm(a - b) < 1 and np.dot(d, e) < -np.cos(np.radians(.3)) and r.dn == q.dn for j, _, r, b, e in P):
            out.append((i, q.key))
    return out


# 外部との取合い・大気開放・溶接端。これ以外の口は、すべて相手とつながる
OPEN = dict(unit_screw={("v_out", "2"), ("psv", "2"), ("l_o2", "2"), ("l_w2", "2"), ("v_w", "2")},
            unit_turbo={("l_out", "2"), ("psv", "2"), ("l_w2", "2"), ("v_w", "2")},
            unit_recip={("v_in", "1"), ("l_out", "2"), ("psv1", "2"), ("psv2", "2"), ("l_w2", "2"), ("v_w", "2")},
            unit_ohturbo={("l_out", "2"), ("psv", "2"), ("l_w2", "2"), ("v_w", "2")},
            unit_vrecip={("l_out", "2"), ("psv1", "2"), ("psv2", "2"), ("l_w2", "2"), ("v_w", "2"), ("l_w22", "2"), ("v_w2", "2")})


@pytest.mark.parametrize("u", list(UNITS))
def test_mate(u):
    assert set(alone(ports(u))) == OPEN[u]


@pytest.mark.parametrize("u", list(UNITS))
def test_moved(u):
    """冷却器だけを 100 mm ずらすと、その 4 つの口がすべて切れる"""
    a = {k for i, k in alone(ports(u, ("cooler", (100, 0, 0)))) if i == "cooler"}
    assert a == {"S1", "S2", "T1", "T2"}


@pytest.mark.parametrize("u", list(UNITS))
def test_mass(u):
    """概算質量は CAD の体積から求めた質量と 10% 以内（溶接の首・当て板・面取りを省いた分）"""
    from crwb.geom import mass_of
    V, _ = resolve(u, {})
    for i, t, *_ in get_unit(u).parts:
        b = body(t, V[i])
        if b and b.mass:
            assert b.mass == pytest.approx(mass_of(t, V[i]), rel=.10), i
