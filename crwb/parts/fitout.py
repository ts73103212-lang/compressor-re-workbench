"""3 機種の標準付属品: 配管・弁・ガスケット・ボルト・サポート・計装・配線。
本体の寸法と配置から位置を計算するので、本体を変えると一緒に動く。
配管・チューブ・ケーブルの経路点はユニット座標で持つ"""
from __future__ import annotations
import math
import numpy as np
from ..core import REGISTRY
from ..standards import PIPE, flange
from . import recip, screw, static, turbo
from .piping import BOLT, Bundle, SafetyValve, Valve
from .inst import JBox, Thermo, Transmitter, Gauge
from .unit import X, Y, Z, ScrewUnit, base_top, gap, mX, mY, mZ, pipe_points, world

A = np.array
U0 = ((0, 0, 0), Z, X)
FACE = {X: Y, mX: Y, Y: X, mY: X, Z: X, mZ: X}


def tp(a):
    return tuple(float(round(q, 3)) + 0.0 for q in a)


def ax(d):
    """軸に平行な方向をタプルに"""
    return tuple(float(round(q)) + 0.0 for q in d)


class Fit:
    """items: (iid, 種別, 名称, 初期値, 連動値, 配置)"""

    def __init__(s, V, pl, lay=None):
        s.V, s.pl, s.items, s.flows, s.on = V, pl, [], [], []
        s.lay = lay or {"mv": {}, "rt": {}, "sp": []}
        s.face = []                                                      # 相手のある口 (点, 向き)。配管の端の向きを決めるのに使う
        s.path = {}                                                      # 配管の折れ線（ユニット座標）
        s.sup = 0

    def moved(s, iid):
        """配置案の移動量 [dx, dy, dz, 回転]。動かしていなければ None"""
        m = s.lay["mv"].get(iid)
        return (list(m) + [0] * 4)[:4] if m and any(m) else None

    def snap(s, line, c, d=None):
        """取付位置 c を、引き直した配管 line の直線部に移す。引き直していなければそのまま"""
        c = np.asarray(c, float)
        if line not in s.lay["rt"] and not (line in ("p_dis", "p_out") and s.moved("sep")):
            return c
        P, best = [A(p, float) for p in s.path[line]], None
        dn = next((q[4]["dn"] for q in s.items if q[0] == line), None) or s.V[line]["dn"]
        for k, (a, b) in enumerate(zip(P, P[1:])):
            L = np.linalg.norm(b - a)
            if L < 1:
                continue
            u = (b - a) / L
            m = 1.5 * dn + 70                                            # エルボ・フランジを避ける
            bad = d is not None and abs(np.dot(u, d)) > .1
            t = np.clip(np.dot(c - a, u), min(m, L / 2), max(L - m, L / 2))
            q = a + u * t
            e = (bad, L < 2 * m, float(np.linalg.norm(q - c)))
            if best is None or e < best[0]:
                best = (e, q)
        return best[1]

    def supports(s, L, zt, ex={}):
        """配置案で追加する支持。L: [[配管, 位置 0〜1], ...]。水平部にだけ付く。
        ex: 追加した配管 {iid: (名称, 呼び径, 点列)}。部品の一覧と数が変わらないよう、付けられない所でも省かない（配置案を作る時に除く）"""
        W = s.V["base"]
        for k, (i, t) in enumerate(L):
            if i not in s.path and i not in ex:
                continue
            P = [A(p, float) for p in (ex[i][2] if i in ex else s.path[i])]
            ln = [np.linalg.norm(b - a) for a, b in zip(P, P[1:])]
            r = min(max(float(t), 0), 1) * sum(ln)
            for a, b, l in zip(P, P[1:], ln):
                if r <= l or b is P[-1]:
                    break
                r -= l
            u = (b - a) / max(l, 1e-9)
            c = a + u * min(r, l)
            edge = lambda q: (m := max(abs(q[0]) - W["L"] / 2, abs(q[1]) - W["W"] / 2)) > -90 and m < 90    # 座板が架台の縁に掛かる
            if edge(c):                                                  # 縁を避けて、配管に沿って少しずらす
                q = [a + u * t for t in sorted(np.arange(40, l - 40, 10), key=lambda t: abs(t - r)) if abs(t - r) <= 260]
                c = next((x for x in q if not edge(x)), c)
            z = zt if abs(c[0]) <= W["L"] / 2 and abs(c[1]) <= W["W"] / 2 else 0.0
            if i in ex:
                s.sup += 1
                h = A((u[0], u[1], 0)) if abs(u[2]) < .99 else A(X, float)
                s.add(f"sp_{k + 1}_{i}", "support", f"追加サポート {k + 1}（{ex[i][0]}）", (tp(c), Z, tp(h / np.linalg.norm(h))), {}, on=(i,), dn=ex[i][1], H=round(min(max(float(c[2] - z), 60), 4000), 1))
                continue
            if abs(u[2]) > .1 or not 60 <= c[2] - z <= 4000:
                continue
            dn = next((q[4]["dn"] for q in s.items if q[0] == i), None) or s.V[i]["dn"]
            nm = next((q[2] for q in s.items if q[0] == i), None) or {"p_suc": "吸込配管", "p_dis": "吐出配管", "p_out": "送出配管"}.get(i, i)
            s.sup += 1
            s.add(f"sp_{k + 1}_{i}", "support", f"追加サポート {k + 1}（{nm}）", (tp(c), Z, tp(u)), {}, on=(i,), dn=dn, H=round(float(c[2] - z), 1))

    def add(s, iid, type_, name, place, init=None, on=(), **links):
        o, z, x = (np.asarray(k, float) for k in place)
        z = z / np.linalg.norm(z)
        x = x - np.dot(x, z) * z
        unit = lambda d: tuple(float(round(c, 12)) + 0.0 for c in d / np.linalg.norm(d))
        s.items.append((iid, type_, name, init or {}, links, (tuple(map(float, o)), unit(z), unit(x))))
        s.on += [(iid, k) for k in on]

    def val(s, iid, type_, init=None):
        """解決済みの値。構成を作る時（まだ無い時）は初期値"""
        return s.V.get(iid) or {**REGISTRY[type_].defaults(), **(init or {})}

    def port(s, iid, p, d):
        """部品座標の口 (位置, 向き) をユニット座標へ"""
        a = world(s.pl[iid], p)
        return a, world(s.pl[iid], np.add(p, d)) - a

    def joint(s, k, label, p, d, dn, c1, c2=None, form="うず巻形", extra=0.0, second=False):
        """フランジ継手。p, d: 手前側のフランジ面と向き。戻り: 相手側フランジ面"""
        p, d = np.asarray(p, float), np.asarray(d, float)
        t = s.val("g_" + k, "gasket")["t"]
        s.face += [(p + d * t, d), (p, -d)]
        x = FACE.get(ax(d), Z)                                      # ボルト穴の位相を決める軸
        s.add("g_" + k, "gasket", f"ガスケット（{label}）", (tp(p), tp(d), x), dict(form=form), dn=dn, cls=c1 if not second else c2 or c1)
        if not second:
            s.add("b_" + k, "boltset", f"ボルト・ナット（{label}）", (tp(p), tp(d), x), {}, on=(), dn=dn, cls=c1, cls2=c2 or c1, tg=t + extra)
        return p + d * t

    def line(s, k, name, pts, dn, e1="10K", e2="10K", st=None, **init):
        if k in s.lay["rt"]:                                             # 引き直した経路（両端は機器の口に追従する）
            pts = [pts[0], *s.lay["rt"][k], pts[-1]]
        P = [list(tp(q)) for q in pts]
        s.path[k] = P
        s.add(k, "line", name, U0, init, dn=dn, e1=e1, e2=e2, path=P)
        if st:
            s.flows.append((name, P, st))
        return P

    def valve(s, k, name, p, d, up, dn, cls, form, act="手動"):
        """戻り: 出口側フランジ面"""
        init = dict(form=form, act=act)
        v = s.val(k, "valve", init)
        s.add(k, "valve", name, (tp(p), tp(d), up), init, dn=dn, cls=cls)
        return np.asarray(p, float) + np.asarray(d, float) * Valve.ff(v)

    def studs(s, k, label, p, d, x, pcd, n, dh, grip, two="両側"):
        s.add(k, "studs", f"スタッドボルト（{label}）", (tp(p), tp(d), tp(x)), {}, pcd=pcd, n=n, d=BOLT.get(int(dh), 16), grip=round(grip, 1), two=two)

    def cooler(s, k, label):
        """熱交換器の管束と水室ボルト"""
        v, pl = s.V[k], s.pl[k]
        tt = v["tt"]
        nb = max(3, min(12, round(v["L"] / v["Di"] * .8)))
        n = len(Bundle.layout(dict(do=v["do"], pt=1.25, Di=v["Di"])))
        s.add("bn_" + k, "bundle", f"{label} 伝熱管束", (tp(world(pl, (0, 0, 0))), pl[1], pl[2]), dict(nb=nb), on=(k,), Di=v["Di"], L=v["L"], do=v["do"], nt=min(v["nt"], n))
        pcd, n, d, dh = static.HeatExchanger.bolts(v)
        for i, z in (("1", -2 * tt), ("2", v["L"] - tt)):
            s.add(f"st_{k}{i}", "studs", f"水室ボルト（{label} {i}）", (tp(world(pl, (0, 0, z))), pl[1], pl[2]), {}, pcd=pcd, n=n, d=d, grip=3 * tt)

    # ---- 計装 ----
    def tap(s, c, d, dn, boss):
        """配管中心 c から方向 d に出す取付座の先端"""
        return np.asarray(c, float) + np.asarray(d, float) * (PIPE[dn][0] / 2 + boss)

    def gauge(s, k, name, c, d, face, dn, rng, on):
        c = s.snap(on[0], c, d)
        b = s.val(k, "gauge")["boss"]
        s.add(k, "gauge", name, (tp(s.tap(c, d, dn, b)), d, face), {}, on=on, range=rng)

    def thermo(s, k, name, c, d, port, dn, on):
        """port: 端子箱の電線口の向き（d に直交）。戻り: 電線口の位置"""
        c = s.snap(on[0], c, d)
        v = s.val(k, "thermo")
        x = ax(np.cross(port, d))                                        # y = z × x = port
        p = s.tap(c, d, dn, v["boss"])
        s.add(k, "thermo", name, (tp(p), d, x), {}, on=on, L=round(max(PIPE[dn][0] / 2 + v["boss"], 40)))
        return world((p, d, x), Thermo.elec(v))

    def tube(s, k, name, pts, on, od=10.0):
        s.add(k, "tubing", name, U0, dict(od=od), on=on, path=[list(tp(q)) for q in pts])

    def cable(s, k, name, pts, on, kind="計装 CVVS 2sq-2C", od=11.0):
        s.add(k, "cable", name, U0, dict(kind=kind, od=od), on=on, path=[list(tp(q)) for q in pts])

    def jbox(s, k, name, p, x, hs, n):
        """脚付きの中継箱。p: 背面下端の足元。戻り: 各グランドの位置"""
        init = dict(hs=hs, ng=n)
        v = s.val(k, "jbox", init)
        pl = (tp(A(p, float) + (0, 0, v["hs"])), Z, x)
        s.add(k, "jbox", name, pl, init)
        return [world(pl, JBox.gland(v, i)) for i in range(int(v["ng"]))]

    def pt(s, k, name, p, x, form="圧力"):
        """スタンション形伝送器。戻り: 導圧口, 導圧口の向き, 電線口, 電線口の向き"""
        v = s.val(k, "transmitter", dict(form=form))
        pl = (tp(p), Z, x)
        s.add(k, "transmitter", name, pl, dict(form=form))
        o = world(pl, (0, 0, 0))
        return world(pl, Transmitter.ports(v)[0]), ax(world(pl, (0, -1, 0)) - o), world(pl, Transmitter.elec(v)), ax(world(pl, (-1, 0, 0)) - o)


def rise(dn, cls, extra=12):
    """フランジ面からエルボの曲がり中心までの最小長さ"""
    return 1.5 * dn + flange(dn, cls)[4] + extra


def _hyd(p):
    """圧力計の目盛上限（常用の約 1.6 倍以上の標準値）"""
    for r in (.1, .16, .25, .4, .6, 1, 1.6, 2.5, 4, 6, 10, 16, 25, 40, 60):
        if r >= p * 1.6:
            return r
    return 100


def fit_recip(V, pl, lay=None):
    f = Fit(V, pl, lay)
    b, co = V["base"], V["cooler"]
    zt = base_top(b)
    # --- シリンダのボルト ---
    for i in "12":
        c, h, d = V["cyl" + i], V["head" + i], V["dp" + i]
        o, z, x = pl["cyl" + i]
        f.studs("st_hd" + i, f"{i}段シリンダカバー", world(pl["cyl" + i], (0, 0, c["H"] - c["ft"])), z, x, c["pcd"], c["nb"], c["dh"], c["ft"] + h["t"], "片側")
        f.studs("st_dp" + i, f"{i}段シリンダ〜中間筒", world(pl["cyl" + i], (0, 0, c["ft"])), tuple(-q for q in z), x, c["pcd"], c["nb"], c["dh"], c["ft"] + 18, "片側")
    f.cooler("cooler", "中間冷却器")
    cp = lambda k: f.port("cooler", *static.HeatExchanger.port(co, k))
    nz = lambda i, s_: f.port("cyl" + i, (0, s_ * V["cyl" + i]["hn"], V["cyl" + i]["H"] / 2), (0, s_, 0))
    up, dn_, r = A(Z, float), A(mZ, float), rise
    xr = max(b["L"] / 2 + 20, max(cp(k)[0][0] for k in ("T1", "T2")) + r(co["dn2"], "10K") + 5)
    # --- 1 段吸込: 入口弁 → 配管 → 脈動防止容器 → シリンダ ---
    c1, c2 = V["cyl1"], V["cyl2"]
    p, _ = nz("1", 1)
    q = f.joint("s1", "1段吸込口", p, Z, c1["dns"], "10K")
    ib = dict(Di=300, t=9, TL=520, cls="10K", proj=110)
    vb = f.val("bot1", "bottle", ib)
    q, xb = _bottle_spool(f, "bot1", "1段吸込", q, c1["dns"])
    f.add("bot1", "bottle", "1段吸込 脈動防止容器", (tp(q), Z, xb), ib, dn1=c1["dns"], dn2=c1["dns"])
    q = q + up * 2 * (vb["proj"] + vb["Di"] / 2 + vb["t"]) + vb["x2"] * A(xb)
    q = f.joint("s2", "1段吸込容器 入口", q, Z, c1["dns"], "10K")
    zs, xs = q[2] + r(c1["dns"], "10K", 40), min(q[0] - 900, -300)
    L = f.line("l_s1", "1段吸込配管", [(xs, q[1], zs), (q[0], q[1], zs), q], c1["dns"], st="s")
    e = f.joint("s3", "入口弁 出口側", (xs, q[1], zs), mX, c1["dns"], "10K")
    ff = Valve.ff(f.val("v_in", "valve", dict(form="仕切弁")))
    f.valve("v_in", "入口弁", e - A([ff, 0, 0]), X, Z, c1["dns"], "10K", "仕切弁")
    if "l_s1" not in f.lay["rt"]:
        f.add("sp1", "support", "吸込配管サポート", ((xs + 260, q[1], zs), Z, X), {}, on=("l_s1",), dn=c1["dns"], H=zs - zt)
    f.gauge("pg1", "圧力計 PI-1（1段吸込）", (xs + 480, q[1], zs), Z, mY, c1["dns"], 1.0, ("l_s1",))
    # --- 1 段吐出: 安全弁 → 冷却器 ---
    p, _ = nz("1", -1)
    q = f.joint("d1", "1段吐出口", p, mZ, c1["dnd"], "20K")
    z1 = q[2] - r(c1["dnd"], "20K", 10)
    x1 = max(q[0] + r(c1["dnd"], "20K"), q[0] + c1["fo"] / 2 + 60)
    f.line("l_d1", "1段吐出配管 A", [q, (q[0], q[1], z1), (x1, q[1], z1)], c1["dnd"], "20K", "20K", st="d")
    e = f.joint("d2", "1段ティー 入口", (x1, q[1], z1), X, c1["dnd"], "20K")
    e = _psv(f, "psv1", "1段安全弁 PSV-1", "te1b", "1段吐出 ティー", e, X, c1["dnd"], 40)
    e = f.joint("d3", "1段ティー 出口", e, X, c1["dnd"], "20K")
    s1, _ = cp("S1")
    s1 = f.joint("c1", "冷却器 ガス入口", s1, Z, co["dn1"], "10K")
    z2 = s1[2] + r(co["dn1"], "10K", 60)
    xk = max(s1[0], e[0] + r(c1["dnd"], "20K"))
    f.line("l_d1b", "1段吐出配管 B", [e, (xk, e[1], z1), (xk, e[1], z2), (s1[0], s1[1], z2), s1], co["dn1"], "20K", "10K", st="d")
    f.gauge("pg2", "圧力計 PI-2（1段吐出）", (xk, (e[1] + s1[1]) / 2, z2), Z, X, co["dn1"], 4.0, ("l_d1b",))
    te1 = f.thermo("te1", "温度計 TE-1（1段吐出）", (xk, e[1], (z1 + z2) / 2), X, mZ, co["dn1"], ("l_d1b",))
    # --- 2 段吸込 ---
    p, _ = nz("2", 1)
    q = f.joint("s4", "2段吸込口", p, Z, c2["dns"], "10K")
    ib = dict(Di=260, t=9, TL=460, cls="10K", proj=110)
    vb = f.val("bot2", "bottle", ib)
    q, xb = _bottle_spool(f, "bot2", "2段吸込", q, c2["dns"])
    f.add("bot2", "bottle", "2段吸込 脈動防止容器", (tp(q), Z, xb), ib, dn1=c2["dns"], dn2=co["dn1"])
    q = q + up * 2 * (vb["proj"] + vb["Di"] / 2 + vb["t"]) + vb["x2"] * A(xb)
    q = f.joint("s5", "2段吸込容器 入口", q, Z, co["dn1"], "10K")
    s2, _ = cp("S2")
    s2 = f.joint("c2", "冷却器 ガス出口", s2, Z, co["dn1"], "10K")
    z3 = q[2] + r(co["dn1"], "10K", 30)
    f.line("l_s2", "2段吸込配管", [s2, (s2[0], s2[1], z3), (s2[0], q[1], z3), (q[0], q[1], z3), q], co["dn1"], st="c")
    te2 = f.thermo("te2", "温度計 TE-2（2段吸込）", (s2[0], s2[1] * .25 + q[1] * .75, z3), Z, X, co["dn1"], ("l_s2",))
    # --- 2 段吐出: 安全弁 → 逆止弁 → 送出 ---
    p, _ = nz("2", -1)
    D = c2["dnd"]
    q = f.joint("d4", "2段吐出口", p, mZ, D, "20K")
    z4 = q[2] - r(D, "20K", 10)
    x2 = max(q[0] + r(D, "20K"), q[0] + c2["fo"] / 2 + 60)
    f.line("l_d2", "2段吐出配管 A", [q, (q[0], q[1], z4), (x2, q[1], z4)], D, "20K", "20K", st="d")
    e = f.joint("d5", "2段ティー 入口", (x2, q[1], z4), X, D, "20K")
    e = _psv(f, "psv2", "2段安全弁 PSV-2", "te2b", "2段吐出 ティー", e, X, D, 25)
    e = f.joint("d6", "逆止弁 入口", e, X, D, "20K")
    e = f.valve("v_ck", "吐出逆止弁", e, X, Z, D, "20K", "逆止弁")
    e = f.joint("d7", "逆止弁 出口", e, X, D, "20K")
    xe = max(xr + 260, e[0] + 480)
    xt = e[0] + 90                                                       # 導圧管の取出し口が、逆止弁の先のフランジに当たらない位置
    f.line("l_out", "送出配管", [e, (xe, e[1], z4)], D, "20K", "20K", st="d")
    f.gauge("pg3", "圧力計 PI-3（2段吐出）", (xe - 300, e[1], z4), Z, Y, D, _hyd(3.6), ("l_out",))
    yq = e[1]
    te3 = f.thermo("te3", "温度計 TE-3（2段吐出）", (xe - 90, e[1], z4), Y, mZ, D, ("l_out",))
    # --- 冷却水 ---
    t1, _ = cp("T1")
    t1 = f.joint("w1", "冷却水入口", t1, mZ, co["dn2"], "10K")
    zw = t1[2] - r(co["dn2"], "10K", 4)
    f.line("l_w1", "冷却水 入口管", [(xr, t1[1], zw), (t1[0], t1[1], zw), t1], co["dn2"], st="c")
    e = f.joint("w2", "冷却水入口弁", (xr, t1[1], zw), X, co["dn2"], "10K")
    f.valve("v_w", "冷却水入口弁", e, X, Z, co["dn2"], "10K", "ボール弁")
    t2, _ = cp("T2")
    t2 = f.joint("w3", "冷却水出口", t2, Z, co["dn2"], "10K")
    f.line("l_w2", "冷却水 出口管", [t2, (t2[0], t2[1], t2[2] + r(co["dn2"], "10K")), (xr, t2[1], t2[2] + r(co["dn2"], "10K"))], co["dn2"], st="c")
    # --- 計装・配線 ---
    pn, yh = V["panel"], b["W"] / 2
    ytr, hs = yh - 210, 120
    zc = zt + hs + 26
    xpn = pl["panel"][0][0] + pn["W"] / 2
    p, d, el, ed = f.pt("pt1", "圧力伝送器 PT-1（2段吐出）", (min(b["L"] / 2 - 110, xe - 300), yh - 140, zt), mX)
    a = A((max(p[0] + 60, xt), yq, z4 + PIPE[D][0] / 2))
    m = p + A(d, float) * 47
    f.tube("im1", "導圧管（PT-1）", [a, (a[0], a[1], p[2]), (p[0], a[1], p[2]), p] if abs(a[1] - p[1]) > 20 else [a, (a[0], a[1], p[2] - 60), (p[0], m[1], p[2] - 60), m, p], ("pt1", "l_out"))
    x0, x1 = xpn + 70, world(pl["cooler"], (0, 0, co["L"] / 2))[0] + 70
    f.add("tray", "tray", "ケーブルラック", (((x0 + x1) / 2, ytr, zt + hs), Z, X), dict(W=150, hs=hs), L=x1 - x0)
    g = f.jbox("jb", "中継端子箱 JB-1", (x0 + 560, yh - 60, zt), mX, 600, 5)
    ends = [("TE-1", te1, mZ, "te1"), ("TE-2", te2, X, "te2"), ("TE-3", te3, mZ, "te3"), ("PT-1", el, ed, "pt1")]
    for i, (nm, q, d, k) in enumerate(ends):
        y, G, zc = ytr - 45 + 18 * i, g[i], zt + hs + 26 + 14 * i
        a = A(q, float) + A(d, float) * 40
        lead = [q, a] if d != mZ else [q]
        xq = a[0] + (0 if k != "te1" else 170)
        mid = [(a[0], a[1], zc), (xq, a[1], zc), (xq, y, zc)] if k == "te1" else [(a[0], a[1], zc), (a[0], y, zc)]
        f.cable(f"cb{i + 1}", f"計装ケーブル（{nm}）", lead + mid + [(G[0], y, zc), (G[0], G[1], zc), G], (k, "jb", "tray"))
    G, zc = g[4], zt + hs + 26 + 60
    f.cable("cb5", "計装ケーブル（JB-1〜制御盤）", [G, (G[0], G[1], zc), (G[0], ytr + 45, zc), (xpn, ytr + 45, zc)], ("jb", "panel", "tray"), "計装 CVVS 2sq-10C", 17.0)
    _power(f, V, pl, zt, (xpn, ytr - 30), side=X, swing=210)
    return f


def _bottle_spool(f, k, label, q, dn):
    """容器を動かした時に、シリンダと容器の間へ入れる短管。戻り: 容器の下側フランジ面と、容器の軸の向き"""
    m = f.moved(k)
    if not m:
        return q, X
    a = math.radians(m[3])
    xb = tp((math.cos(a), math.sin(a), 0))
    if not any(m[:3]):
        return q, xb
    e = q + A(m[:3], float)
    zm = (q[2] + e[2]) / 2
    i = "l_" + k
    f.face.append((e, -A(Z, float)))
    f.line(i, f"{label} 容器〜シリンダ短管", [q, e] if math.hypot(m[0], m[1]) < 1 else [q, (q[0], q[1], zm), (e[0], e[1], zm), e], dn, st="s" if k == "bot1" else "c")
    return f.joint(k, f"{label}容器 出口", e, Z, dn, "10K"), xb


def _psv(f, k, name, kt, nt, e, d, dn, dnb):
    """ティー＋安全弁。戻り: ティー出口の面"""
    d = A(d, float)
    fo = flange(dn, "20K")[0] / 2
    it = dict(L=max(240.0, dnb * 1.5 + 190), h=round(fo + flange(dnb, "20K")[4] + 22))
    v = f.val(kt, "tee", it)
    f.add(kt, "tee", nt, (tp(e), tp(d), Z), it, dn=dn, dn2=dnb, cls="20K", cls2="20K")
    q = e + d * v["L"] / 2 + A((0, 0, v["h"]))
    q = f.joint(k, name.split(" ")[0] + " 入口", q, Z, dnb, "20K")
    dn2 = {25: 40, 40: 50, 50: 80, 80: 100}.get(dnb, 80)
    f.add(k, "relief", name, (tp(q), Z, ax(d)), dict(H=round(300 + 3 * dnb), a=95 + .6 * dnb, b=100 + .7 * dnb, dn2=dn2), dn=dnb)
    return e + d * v["L"]


def _power(f, V, pl, zt, target, side, swing=0, diag=False):
    """電動機端子箱 → 制御盤の動力ケーブル"""
    m = V["motor"]
    p = world(pl["motor"], static.Motor.tbox(m)) - A((0, 0, 14 + 0))
    z = zt + 95
    x, y = target
    if diag:
        P = [p, (p[0], p[1], z), (x, y, z)]
    else:
        P = [p, (p[0], p[1], z), (p[0] + swing, p[1], z), (p[0] + swing, y, z), (x, y, z)]
    f.cable("cb_p", "動力ケーブル（制御盤〜主電動機）", P, ("motor", "panel", "tray"), "電力 CV 3C", 38.0)


def fit_screw(V, pl, lay=None):
    f = Fit(V, pl, lay)
    b, c, s, co = V["base"], V["casing"], V["sep"], V["cooler"]
    zt, r = base_top(b), rise
    f.cooler("cooler", "油クーラ")
    cp = lambda k: f.port("cooler", *static.HeatExchanger.port(co, k))
    sp = lambda k: f.port("sep", *static.Vessel.port(s, k))
    # --- 本体配管の継手 ---
    P = {k: [world(pl[k], q) for q in pipe_points(V[k])] for k in ("p_suc", "p_dis", "p_out")}
    f.path.update({k: [list(tp(q)) for q in L] for k, L in P.items()})
    f.joint("suc", "吸込口", P["p_suc"][0] - A((0, 0, gap(V, "suc"))), Z, c["dns"], "10K")
    f.joint("dis", "吐出口", P["p_dis"][0] + A((0, 0, gap(V, "dis"))), mZ, c["dnd"], "20K")
    n1, d1 = sp("N1")
    f.joint("n1", "分離器入口 N1", n1, ax(d1), s["dn1"], s["cls"], "20K")
    f.joint("n2", "分離器出口 N2", sp("N2")[0], Z, s["dn2"], s["cls"], "20K")
    # --- 吸込フィルタ・逆止弁 ---
    e = f.joint("fil", "吸込フィルタ", P["p_suc"][-1], mX, c["dns"], "10K")
    f.add("fil", "filter", "吸込フィルタ", (tp(e), mX, Z), dict(D=380, H=400), dn=c["dns"])
    e = f.joint("ck1", "逆止弁 入口", P["p_out"][-1], mX, s["dn2"], "20K")
    e = f.valve("v_ck", "吐出逆止弁", e, mX, Z, s["dn2"], "20K", "逆止弁")
    e = f.joint("ck2", "逆止弁 出口", e, mX, s["dn2"], "20K")
    f.valve("v_out", "送出弁", e, mX, Z, s["dn2"], "20K", "仕切弁")
    # --- 安全弁・液面計 ---
    if s["dn4"]:
        q = f.joint("psv", "安全弁 入口 N4", sp("N4")[0], Z, s["dn4"], s["cls"])
        f.add("psv", "relief", "安全弁 PSV-1", (tp(q), Z, X), dict(dn2=50, H=420), dn=s["dn4"], cls=s["cls"])
    q, d = f.port("sep", *static.Vessel.port(s, "LG1"))
    f.add("lg", "levelgauge", "液面計 LG-1", (tp(q), Z, tp(d)), {}, C=s["c5"], cls=s["cls"])
    # --- 油配管: 分離器 N3 → 弁 → 油クーラ → ケーシング ---
    D = s["dn3"]
    q, dq = sp("N3")
    dq = ax(dq)
    q = f.joint("o1", "分離器 油出口 N3", q, dq, D, s["cls"], "20K")
    q = f.valve("v_oil", "油止め弁", q, dq, Z, D, "20K", "ボール弁")
    q = f.joint("o2", "油止め弁 出口", q, dq, D, "20K")
    s2, _ = cp("S2")
    s2 = f.joint("o3", "油クーラ 入口", s2, Z, co["dn1"], "10K")
    yb, zo = max(q[1] + r(D, "20K"), s2[1] + 3 * D + 6), s2[2] + r(D, "10K", 110)
    f.line("l_o1", "油配管 A（分離器〜クーラ）", [q, (q[0], yb, q[2]), (q[0], yb, zo), (s2[0], yb, zo), (s2[0], s2[1], zo), s2], D, "20K", "10K", st="d")
    s1, _ = cp("S1")
    s1 = f.joint("o4", "油クーラ 出口", s1, Z, co["dn1"], "10K")
    y0, zs, x0 = pl["casing"][0][1], pl["casing"][0][2], pl["casing"][0][0]
    xo = x0 + c["L"] * .62
    ye = y0 + c["A"] + c["b2"] / 2 + c["t"] - 3
    ym = ye + 3 * D + 40
    f.line("l_o2", "油配管 B（クーラ〜ケーシング給油口）", [s1, (s1[0], s1[1], zo), (xo, s1[1], zo), (xo, ym, zo), (xo, ym, zs), (xo, ye, zs)], D, "10K", "溶接", st="c")
    f.on.append(("l_o2", "casing"))
    # --- 冷却水 ---
    yo = max(b["W"] / 2 + 100, max(cp(k)[0][1] for k in ("T1", "T2")) + r(co["dn2"], "10K") + 5)
    for k, nm, i in (("T1", "入口", "1"), ("T2", "出口", "2")):
        q, d = cp(k)
        d = ax(d)
        q = f.joint("w" + i, "冷却水" + nm, q, d, co["dn2"], "10K")
        z = q[2] + d[2] * r(co["dn2"], "10K")
        f.line("l_w" + i, f"冷却水 {nm}管", [q, (q[0], q[1], z), (q[0], yo, z)][:: 1 if i == "2" else -1], co["dn2"], st="c")
        if i == "1":
            e = f.joint("w3", "冷却水入口弁", (q[0], yo, z), Y, co["dn2"], "10K")
            f.valve("v_w", "冷却水入口弁", e, Y, Z, co["dn2"], "10K", "ボール弁")
    # --- 計装 ---
    Q = P["p_out"]
    f.gauge("pg1", "圧力計 PI-1（送出）", Q[-2] * .45 + Q[-1] * .55, Z, mY, s["dn2"], 1.6, ("p_out",))
    R = P["p_dis"]
    xr = R[0][0] + ScrewUnit.links(V)["p_dis"]["l2"]                     # 標準の配置で吐出配管が立ち上がる位置
    te1 = f.thermo("te1", "温度計 TE-1（吐出）", R[2] * .45 + R[3] * .55 if len(R) == 5 and not f.moved("sep") else (xr, R[0][1], (R[0][2] + R[-1][2]) / 2), mY, mZ, c["dnd"], ("p_dis",))
    te2 = f.thermo("te2", "温度計 TE-2（給油）", ((s1[0] + xo) / 2, s1[1], zo), Z, mY, D, ("l_o2",))
    yh = -b["W"] / 2
    p, d, el, ed = f.pt("pt1", "圧力伝送器 PT-1（送出）", (Q[-1][0] * .3 + Q[-2][0] * .7 - 260, yh + 110, zt), X)
    a = A((p[0], Q[-1][1] - PIPE[s["dn2"]][0] / 2, Q[-1][2]))
    f.tube("im1", "導圧管（PT-1）", [a, (p[0], p[1] - 47, a[2]), p + A(d, float) * 47, p], ("pt1", "p_out"))
    ytr, hs = (world(pl["motor"], static.Motor.tbox(V["motor"]))[1] + pl["cooler"][0][1] - co["Di"] / 2 - 60) / 2, 120
    zc = zt + hs + 26
    pn = V["panel"]
    xp, yp = pl["panel"][0][0] + pn["W"] / 2, pl["panel"][0][1]
    xa, xb = xp + 60, pl["sep"][0][0] - s["Di"] / 2 - 190
    f.add("tray", "tray", "ケーブルラック", (((xa + xb) / 2, ytr, zt + hs), Z, X), dict(W=150, hs=hs), L=xb - xa)
    xj = xr - 330
    g = f.jbox("jb", "中継端子箱 JB-1", (xj, yh + 130, zt), X, 600, 4)
    xc = xr + c["dnd"] * 1.5
    for i, (nm, q, d, k) in enumerate((("TE-1", te1, mZ, "te1"), ("TE-2", te2, mY, "te2"), ("PT-1", el, ed, "pt1"))):
        q, G = A(q, float), g[i]
        yj, zc = G[1] + 26 + 16 * i, zt + hs + 26 + 14 * i
        if k == "te2":                                                  # クーラ側から: ラックを通って渡る
            a = q + A(d, float) * 40
            f.cable("cb2", f"計装ケーブル（{nm}）", [q, (a[0], ytr + 20, a[2]), (a[0], ytr + 20, zc), (xc + 80, ytr + 20, zc), (xc + 80, yj, zc), (G[0], yj, zc), G], (k, "jb", "tray"))
        elif k == "te1":
            f.cable("cb1", f"計装ケーブル（{nm}）", [q, (q[0], q[1], zc), (q[0], yj, zc), (G[0], yj, zc), G], (k, "jb", "tray"))
        else:
            a = q + A(d, float) * 40
            f.cable("cb3", f"計装ケーブル（{nm}）", [q, a, (a[0], a[1], zc), (a[0], yj, zc), (G[0], yj, zc), G], (k, "jb", "tray"))
    G, zc = g[3], zt + hs + 26 + 44
    f.cable("cb5", "計装ケーブル（JB-1〜制御盤）", [G, (G[0], G[1], zc), (xc + 40, G[1], zc), (xc + 40, ytr - 20, zc), (xp - 40, ytr - 20, zc), (xp - 40, yp - pn["D"] / 2 + 15, zc)], ("jb", "panel", "tray"), "計装 CVVS 2sq-10C", 17.0)
    m = world(pl["motor"], static.Motor.tbox(V["motor"]))
    _power(f, V, pl, zt, (min(m[0], xp - 90), yp - pn["D"] / 2 + 15), None, diag=True)
    return f


def fit_turbo(V, pl, lay=None):
    f = Fit(V, pl, lay)
    b, co = V["base"], V["cooler"]
    zt, r = base_top(b), rise
    f.cooler("cooler", "中間冷却器")
    cp = lambda k: f.port("cooler", *static.HeatExchanger.port(co, k))
    from .unit import TurboUnit
    v1, v2 = V["vol1"], V["vol2"]
    # --- 1 段吸込: フィルタ → 入口案内弁 → 渦室 ---
    p, d = f.port("vol1", (0, 0, v1["b3"] + v1["Lin"]), (0, 0, 1))
    D = v1["dns"]
    ff = Valve.ff(f.val("v_in", "valve", dict(form="バタフライ弁", act="空気作動")))
    q = f.joint("s1", "吸込調節弁 出口側", p, X, D, "10K", extra=ff + f.val("g_s2", "gasket")["t"])
    q = f.valve("v_in", "吸込調節弁", q, X, Z, D, "10K", "バタフライ弁", "空気作動")
    q = f.joint("s2", "吸込調節弁 入口側", q, X, D, "10K", second=True)
    f.add("fil", "filter", "吸込フィルタ", (tp(q), X, Z), dict(D=520, H=560, h=110), dn=D)
    # --- 1 段吐出 → 冷却器 ---
    _, q, _ = TurboUnit._dis(V, pl, "vol1")
    D1 = v1["dnd"]
    q = f.joint("d1", "1段吐出口", q, Z, D1, "20K")
    s2, _ = cp("S2")
    s2 = f.joint("c1", "冷却器 ガス入口", s2, Z, co["dn1"], "10K")
    z1 = max(q[2] + r(D1, "20K"), s2[2] + r(co["dn1"], "10K")) + 30
    L1 = f.line("l_d1", "1段吐出配管", [q, (q[0], q[1], z1), (s2[0], q[1], z1), (s2[0], s2[1], z1), s2], co["dn1"], "20K", "10K", st="d")
    # --- 冷却器 → 2 段吸込 ---
    s1, _ = cp("S1")
    s1 = f.joint("c2", "冷却器 ガス出口", s1, Z, co["dn1"], "10K")
    vb = f.val("bel", "bellows", dict(L=220))
    f.add("bel", "bellows", "伸縮継手", (tp(s1), Z, X), dict(L=220), dn=co["dn1"], cls="10K")
    q = f.joint("c3", "伸縮継手 出口", s1 + A((0, 0, vb["L"])), Z, co["dn1"], "10K")
    p2, _ = f.port("vol2", (0, 0, v2["b3"] + v2["Lin"]), (0, 0, 1))
    p2 = f.joint("s3", "2段吸込口", p2, mX, v2["dns"], "10K")
    zc_, xs = q[2] + r(co["dn1"], "10K", 40), p2[0] - r(co["dn1"], "10K", 60)
    f.line("l_s2", "2段吸込配管", [q, (q[0], q[1], zc_), (xs, q[1], zc_), (xs, p2[1], zc_), (xs, p2[1], p2[2]), p2], co["dn1"], st="c")
    # --- 2 段吐出 → 安全弁 → 逆止弁 → 送出 ---
    _, q, _ = TurboUnit._dis(V, pl, "vol2")
    D2 = v2["dnd"]
    q = f.joint("d2", "2段吐出口", q, Z, D2, "20K")
    z2 = max(q[2] + r(D2, "20K"), z1) + 120
    y1 = q[1] - r(D2, "20K") - 40
    f.line("l_d2", "2段吐出配管 A", [q, (q[0], q[1], z2), (q[0], y1, z2)], D2, "20K", "20K", st="d")
    e = f.joint("d3", "ティー 入口", (q[0], y1, z2), mY, D2, "20K")
    e = _psv(f, "psv", "安全弁 PSV-1", "te2b", "吐出ティー", e, mY, D2, 80)
    e = f.joint("d4", "逆止弁 入口", e, mY, D2, "20K")
    e = f.valve("v_ck", "吐出逆止弁", e, mY, Z, D2, "20K", "逆止弁")
    e = f.joint("d5", "逆止弁 出口", e, mY, D2, "20K")
    f.line("l_out", "送出配管", [e, (e[0], e[1] - 420, z2)], D2, "20K", "20K", st="d")
    # --- 冷却水 ---
    yo = max(b["W"] / 2 + 80, max(cp(k)[0][1] for k in ("T1", "T2")) + r(co["dn2"], "10K") + 5)
    for k, nm, i in (("T1", "入口", "1"), ("T2", "出口", "2")):
        q, d = cp(k)
        d = ax(d)
        q = f.joint("w" + i, "冷却水" + nm, q, d, co["dn2"], "10K")
        z = q[2] + d[2] * r(co["dn2"], "10K")
        f.line("l_w" + i, f"冷却水 {nm}管", [q, (q[0], q[1], z), (q[0], yo, z)][:: 1 if i == "2" else -1], co["dn2"], st="c")
        if i == "1":
            e2 = f.joint("w3", "冷却水入口弁", (q[0], yo, z), Y, co["dn2"], "10K")
            f.valve("v_w", "冷却水入口弁", e2, Y, Z, co["dn2"], "10K", "仕切弁")
    # --- 計装 ---
    dn = co["dn1"]
    xq, yq = L1[1][0], L1[1][1]
    xa, xe = xq, L1[min(2, len(L1) - 1)][0]
    te1 = f.thermo("te1", "温度計 TE-1（1段吐出）", (xa + (xe - xa) * .45, yq, z1), Z, mY, dn, ("l_d1",))
    f.gauge("pg1", "圧力計 PI-1（1段吐出）", (xa + (xe - xa) * .62, yq, z1), Z, mY, dn, .4, ("l_d1",))
    f.gauge("pg2", "圧力計 PI-2（送出）", (e[0], e[1] - 150, z2), Z, X, D2, 1.0, ("l_out",))
    te3 = f.thermo("te3", "温度計 TE-3（送出）", (e[0], e[1] - 290, z2), mX, mZ, D2, ("l_out",))
    te2 = f.thermo("te2", "温度計 TE-2（2段吸込）", (xs, p2[1], (zc_ + p2[2]) / 2), mX, mY, dn, ("l_s2",))
    yh = -b["W"] / 2
    ytr, hs = yh + 85, 120
    zc = zt + hs + 26
    ct = f.snap("l_d1", (xa + (xe - xa) * .8, yq, z1), mY)
    p, d, el, ed = f.pt("pt1", "圧力伝送器 PT-1（1段吐出）", (ct[0], yh + 265, zt), X)
    a = A((p[0], ct[1] - PIPE[dn][0] / 2, ct[2]))
    f.tube("im1", "導圧管（PT-1）", [a, (p[0], p[1] - 47, a[2]), p + A(d, float) * 47, p], ("pt1", "l_d1"))
    ce = [world(pl["cooler"], (0, 0, q))[0] for q in (-2 * co["tt"] - co["Lc"], co["L"] + 2 * co["tt"] + co["Lc"])]
    xk = min(ce) - 100 - (0 if abs(pl["cooler"][1][0]) > .5 else co["Di"] / 2 + 40)      # 冷却器の左を通って渡る位置
    x1 = xk + 60
    f.add("tray", "tray", "ケーブルラック", (((x1 + p[0]) / 2, ytr, zt + hs), Z, X), dict(W=150, hs=hs), L=p[0] - x1)
    g = f.jbox("jb", "中継端子箱 JB-1", (xk - 230, b["W"] / 2 - 50, zt), mX, 600, 5)
    for i, (nm, q, d, k) in enumerate((("TE-1", te1, mY, "te1"), ("TE-2", te2, mY, "te2"), ("TE-3", te3, mZ, "te3"), ("PT-1", el, ed, "pt1"))):
        q, G, y, zc = A(q, float), g[3 - i], ytr - 45 + 18 * i, zt + hs + 26 + 14 * i
        xm = xk - 16 * i
        if k == "te1":
            lead = [q, (q[0], y, q[2]), (q[0], y, zc)]
        elif k == "te2":
            y = yh + 40
            lead = [q, (q[0], y, q[2]), (q[0], y, zc)]
        elif k == "te3":
            y = yh + 25
            lead = [q, (q[0], q[1], zt + 420), (q[0], y, zt + 420), (q[0], y, zc)]
        else:
            a = q + A(d, float) * 40
            lead = [q, a, (a[0], a[1], zc), (a[0], y, zc)]
        f.cable(f"cb{i + 1}", f"計装ケーブル（{nm}）", lead + [(xm, y, zc), (xm, G[1], zc), (G[0], G[1], zc), G], (k, "jb", "tray"))
    pn = V["panel"]
    xp, yp = pl["panel"][0][0] + pn["W"] / 2, pl["panel"][0][1]
    G, zc = g[4], zt + hs + 26 + 60
    f.cable("cb5", "計装ケーブル（JB-1〜制御盤）", [G, (G[0], G[1], zc), (G[0], yp, zc), (xp, yp, zc)], ("jb", "panel", "tray"), "計装 CVVS 2sq-10C", 17.0)
    m = world(pl["motor"], static.Motor.tbox(V["motor"]))
    _power(f, V, pl, zt, (min(m[0], xp - 90), yp - pn["D"] / 2 + 15), None, diag=True)
    return f


FIT = {"unit_screw": fit_screw, "unit_turbo": fit_turbo, "unit_recip": fit_recip}
