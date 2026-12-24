"""配管のつながりの読み取り。全部品の口（catalog）をユニット座標に置き、向かい合う口を対にする。
相手の無い口は、標準の構成で元から外部に開いている口か、外れた口かを区別する"""
from __future__ import annotations
import functools
from dataclasses import dataclass, field
import numpy as np
from ..parts.unit import get_unit, resolve, world
from .catalog import body
from .shape import inertia

TOL_P, TOL_A = 1.0, .3                                                    # つながっているとみなす、面のすき間・芯ずれの合計 mm と傾き °
NEAR = 400.0                                                             # 外れた口の相手を探す範囲 mm


@dataclass
class Node:
    """ユニット座標に置いた口"""
    iid: str
    type: str
    port: object
    p: np.ndarray
    d: np.ndarray
    mate: tuple | None = None                                            # 相手 (iid, 口)

    @property
    def id(s):
        return (s.iid, s.port.key)


@dataclass
class Net:
    nodes: dict = field(default_factory=dict)                            # (iid, 口) → Node
    bodies: dict = field(default_factory=dict)                           # iid → Body
    names: dict = field(default_factory=dict)
    types: dict = field(default_factory=dict)
    faults: list = field(default_factory=list)                           # 外れ・芯ずれ
    opens: list = field(default_factory=list)                            # 外部に開いた口（正常）

    def of(s, iid):
        return [n for n in s.nodes.values() if n.iid == iid]

    def across(s, nid):
        """口 nid の部品の中を通って出られる口"""
        i, k = nid
        return [(i, b if a == k else a) for a, b in s.bodies[i].links if k in (a, b)]


def ports(U, V, pl, materials=None):
    """全部品の口。戻り: (口の一覧, {iid: Body})"""
    out, B = [], {}
    for i, t, *_ in U.parts:
        b = body(t, V[i], (materials or {}).get(i))
        if not b:
            continue
        B[i] = b
        for q in b.ports:
            a = world(pl[i], q.p)
            out.append(Node(i, t, q, a, world(pl[i], np.add(q.p, q.d)) - a))
    return out, B


def _pair(P):
    """向かい合う口を対にする。1 つの口に相手は 1 つ"""
    if not P:
        return
    X, D = np.array([n.p for n in P]), np.array([n.d for n in P])
    c = np.cos(np.radians(TOL_A))
    for a, n in enumerate(P):
        if n.mate:
            continue
        d = np.linalg.norm(X - n.p, axis=1)
        for b in np.argsort(d):
            if d[b] >= TOL_P:
                break
            m = P[b]
            if m.iid != n.iid and not m.mate and D[b] @ n.d < -c and m.port.dn == n.port.dn:
                n.mate, m.mate = m.id, n.id
                break


@functools.lru_cache(16)
def standard_open(unit):
    """標準の構成で相手の無い口（外部との取合い・大気開放・溶接端）"""
    U = get_unit(unit)
    V, _ = resolve(unit, {})
    P, _ = ports(U, V, U.place(V))
    _pair(P)
    return frozenset(n.id for n in P if not n.mate)


def build(U, V, pl, materials=None):
    """つながりを読み取る"""
    P, B = ports(U, V, pl, materials)
    _pair(P)
    net = Net({n.id: n for n in P}, B, {q[0]: q[2] for q in U.parts}, {q[0]: q[1] for q in U.parts})
    std = standard_open(U.type)
    free = [n for n in P if not n.mate]
    jn = U.joined(V)
    for n in free:
        if n.id in std and n.iid not in U.extra:
            net.opens.append(n.id)
            continue
        # 最も近い相手の候補: 別の部品の、相手の無い口。無ければ相手のある口も見る
        c = [(float(np.linalg.norm(m.p - n.p)) + (0 if m in free else 60) + (0 if m.port.dn == n.port.dn else 30), m) for m in P if m.iid != n.iid and m.d @ n.d < -.5]
        c = [q for q in c if q[0] < NEAR]
        m = min(c, key=lambda q: q[0])[1] if c else None
        if n.port.cls == "溶接" and any(n.iid in k for k in jn):
            net.opens.append(n.id)
            continue
        f = dict(iid=n.iid, port=n.port.key, name=net.names[n.iid], pos=n.p.tolist(), dn=n.port.dn, extra=n.iid in U.extra)
        if m is not None:
            e = m.p - n.p
            ax = float(e @ n.d)
            f.update(to=m.iid, to_name=net.names[m.iid], gap=ax, off=float(np.linalg.norm(e - ax * n.d)), ang=float(np.degrees(np.arccos(np.clip(-m.d @ n.d, -1, 1)))), dn2=m.port.dn, move=e.tolist())
        net.faults.append(f)
    return net


def mass(U, V, i, material=None):
    """質量 kg・重心（部品座標）。CAD の体積から求めるので、概算式の無い弁・容器・圧縮機にも値がある"""
    m, c, _ = inertia(U_type(U, i), V[i], material)
    return m, c


def U_type(U, i):
    return next(q[1] for q in U.parts if q[0] == i)


def load(ref, values=None, unlocked=None):
    """試験・確認用: 構成の文字列から一式を作る"""
    U = get_unit(ref)
    V, _ = resolve(ref, values or {}, unlocked)
    pl = U.place(V)
    return U, V, pl, build(U, V, pl)


__all__ = ["build", "load", "Net", "Node"]
