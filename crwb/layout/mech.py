"""配管系のはりモデルを組み立て、応力・ノズル荷重・固有振動数を求める"""
from __future__ import annotations
import math
import numpy as np
from ..core import REGISTRY
from ..parts.piping import bends
from ..parts.unit import world
from ..standards import MATERIALS, PIPE, allowable
from .piping_fe import Frame, _rot, add_line, section
from . import weight
from .shape import inertia
from .state import RHO, of_body

T0 = 20.0                                                                # 据付時の温度 ℃
ELR = {"ロ": 1.5, "シ": 1.0, "曲": 3.0}


def nozzle_limit(dn):
    """圧縮機ノズルの許容荷重の目安: F + 1.09 M ≦ 54.1 De（F: N、M: N·m、De: mm）。API 617 / NEMA SM 23×1.85 の考え方"""
    de = dn if dn <= 200 else (400 + dn) / 3
    return 54.1 * de


def anchor(type_, v, k, T):
    """固定された機器の口の熱変位（部品座標 mm）。k: 口の位置（部品座標）"""
    p = np.array(k, float)
    o = {"vessel": (0, 0, -v.get("hs", 0)), "hx": (0, -v.get("hs", 0), v.get("L", 0) * .22), "hvessel": (-v.get("ls", 0) / 2, 0, 0), "utube": (-REGISTRY["utube"].geo(v)["ls"] / 2, 0, 0) if type_ == "utube" else 0,
         "boxmotor": (-v.get("L", 0) * .53, 0, -v.get("hc", 0))}.get(type_, (0, 0, 0))
    return MATERIALS[REGISTRY[type_].material]["alpha"] * 1e-6 * (T - T0) * (p - np.array(o, float))


def bellows_k(v):
    """ベローズの軸ばね定数 N/mm の概算（EJMA の式の形。1 層・板厚 1.0 mm と仮定）"""
    od = PIPE[int(v["dn"])][0]
    w = min(14 + .05 * od, 40)
    dm = od + w
    return 1.7 * dm * 1.93e5 * 1.0 ** 3 / (w ** 3 * 1.5) / v["nc"], dm


def groups(net):
    """固定機器で区切った、ひとつながりの配管系 [[iid, ...], ...]"""
    seen, out = set(), []
    for i, b in net.bodies.items():
        if i in seen or b.ground or b.role == "inst":
            continue
        q, g = [i], []
        seen.add(i)
        while q:
            a = q.pop()
            g.append(a)
            for n in net.of(a):
                if n.mate and n.mate[0] not in seen and not net.bodies[n.mate[0]].ground and net.bodies[n.mate[0]].role != "inst":
                    seen.add(n.mate[0])
                    q.append(n.mate[0])
        out.append(g)
    return out


def model(U, V, pl, net, st, g, materials=None, tie=(), cond=None):
    """配管系 g のはりモデル。cond: 検証の条件（weight.COND）。保温を入れる時は、その重さを足す"""
    f, cd = Frame(), weight.cond(cond)
    N, ty = {}, net.types
    mt = lambda i: (materials or {}).get(i) or REGISTRY[ty[i]].material
    info = dict(line={}, anchor={}, support=[], body={}, thrust=[], cold=[])
    jn = U.joined(V)

    def at(nid):
        n = net.nodes[nid]
        if n.mate in N:
            return N[n.mate]
        if nid not in N:
            N[nid] = f.node(n.p)
        return N[nid]

    def lump(i, extra=0.0):
        """剛体として扱う部品: 重心に質量を置き、各口と剛に結ぶ"""
        m, c, _ = inertia(ty[i], V[i], mt(i))
        a = [at(n.id) for n in net.of(i)]
        w = world(pl[i], c)
        near = [k for k in a if np.linalg.norm(f.X[k] - w) < 5]
        if near:
            k = near[0]
        else:
            k = f.node(w)
        for x in a:
            if x != k and np.linalg.norm(f.X[x] - f.X[k]) > .5:
                f.rigid(x, k, dict(iid=i))
        f.mass.append((k, (m + extra) / 1000, 0.0))
        info["body"][i] = k
    sup = [(i, np.array(pl[i][0], float), np.array(pl[i][2], float)) for i, t, *_ in U.parts if t == "support"]
    for i in g:
        t, v, s = ty[i], V[i], of_body(st, net, i)
        T = s.T if s else T0
        if s is None:
            info["cold"].append(i)
        if t in ("line", "pipe", "tee"):
            od, a, b = PIPE[int(v["dn"])]
            tw = a if v.get("sch", 40) == 40 else b
            sec, M = section(od, tw), MATERIALS[mt(i)]
            bore = math.pi / 4 * (od - 2 * tw) ** 2
            kw = dict(nu=M["nu"], rho=M["rho"] * 1e-12, w=RHO[s.fluid] * 1e-12 * bore if s and s.fluid in RHO else 0.0, alpha=M["alpha"] * 1e-6, dT=T - T0)
            E = M["E"] * 1e3
            lag = weight.lagged(net, st, i, cd)
            if lag:
                kw["w"] += weight.sleeve(od, cd) * 1e-6                  # kg/m → t/mm
        if t == "tee":
            c = f.node(world(pl[i], (0, 0, v["L"] / 2)))
            od2, a2, _ = PIPE[int(v["dn2"])]
            for k, sc in (("1", sec), ("2", sec), ("3", section(od2, a2))):
                kb = dict(kw, w=kw["w"] + (weight.sleeve(od2, cd) - weight.sleeve(od, cd)) * 1e-6) if lag and k == "3" else kw
                r2 = (od - tw) / 2
                sif = max(.9 / (tw / r2) ** (2 / 3), 1.0)                 # 補強なし枝管
                f.beam(at((i, k)), c, sc, E, tag=dict(iid=i, bend=(sif, sif, np.array((1.0, 0, 0)))), **kb)
                f.mass.append((at((i, k)), _fl(v["dn2"] if k == "3" else v["dn"], v["cls2"] if k == "3" else v["cls"], M["rho"]) / 1000, 0.0))
            info["line"][i] = dict(sec=sec, mat=mt(i), state=s, S=None)
        elif t in ("line", "pipe"):
            if t == "line":
                seg, _ = REGISTRY["line"].seg(v)
                R = ELR[v["el"][0]] * v["dn"]
                e = (v["e1"], v["e2"])
            else:
                R = 1.5 * v["dn"]
                seg, _ = bends(REGISTRY["pipe"].points(v), R)
                e = (v["ends"],) * 2
            sg = [(q[0], *(world(pl[i], x) if isinstance(x, np.ndarray) else x for x in q[1:])) for q in seg]
            cut = [(j, p, x) for j, p, x in sup if _on(sg, p, od)]
            ns, S, es = add_line(f, sg, sec, R, E, first=at((i, "1")), last=at((i, "2")), cuts=[p for _, p, _ in cut], tag=dict(iid=i), **kw)
            for k, q in ((ns[0], e[0]), (ns[-1], e[1])):
                if q not in ("なし", "溶接"):
                    f.mass.append((k, _fl(v["dn"], q, M["rho"]) / 1000, 0.0))
            info["line"][i] = dict(sec=sec, mat=mt(i), state=s, ns=ns, S=S, es=es)
            for j, p, x in cut:
                k = min(ns, key=lambda q: np.linalg.norm(f.X[q] - p))
                w = V[j]
                h, a_ = w["H"], max(50, min(100, od * .7))
                Es = 2.06e5
                kz, kh = Es * 12 * a_ / h, 3 * Es * (6 * a_ ** 3 / 12) / h ** 3
                y = np.cross((0, 0, 1.0), x)
                if cd["sup"]:                                             # 載せるだけ。据付の時に、荷重なしでちょうど触れているとする
                    f.contact.append(dict(a=k, kz=kz, kh=kh, mu=cd["mu"]))
                else:
                    f.spring.append((k, kz * np.outer((0, 0, 1.0), (0, 0, 1.0)) + kh * np.outer(y, y)))
                info["support"].append(dict(iid=j, node=k, kz=kz, kh=kh))
        elif t == "bellows":
            ka, dm = bellows_k(v)
            L, a, b = v["L"], at((i, "1")), at((i, "2"))
            tied = i in tie
            f.beam(a, b, dict(A=(1e7 if tied else ka * L) / 1.93e5, I=ka * L * dm ** 2 / 8 / 1.93e5, J=1e6, Z=1e30, od=dm, t=1.0), 1.93e5, tag=dict(rigid=True, iid=i))
            m = inertia(t, v, mt(i))[0] / 2000
            f.mass += [(a, m, 0.0), (b, m, 0.0)]
            if s and not tied:
                F = max(s.p - .1013, 0) * math.pi / 4 * dm ** 2
                d = f.X[b] - f.X[a]
                d = d / np.linalg.norm(d)
                f.F += [(a, -F * d), (b, F * d)]
                info["thrust"].append(dict(iid=i, F=F))
        elif t == "gasket":
            a, b = at((i, "1")), at((i, "2"))
            bm = next((inertia("boltset", V[j], None)[0] for j, tt, *_ in U.parts if tt == "boltset" and min(np.linalg.norm(np.array(pl[j][0]) - f.X[q]) for q in (a, b)) < 2), 0.0)
            f.rigid(a, b, dict(iid=i))
            f.mass.append((a, (inertia(t, v, None)[0] + bm) / 1000, 0.0))
        else:
            lump(i, weight.insulation(t, v, cd)[0] if weight.lagged(net, st, i, cd) else 0.0)
    # 固定機器との接続
    for i in g:
        for n in net.of(i):
            if n.mate and net.bodies[n.mate[0]].ground:
                j = n.mate[0]
                sj = st.get(n.mate) or of_body(st, net, j)
                q = next(k for k in net.bodies[j].ports if k.key == n.mate[1])
                u = anchor(ty[j], V[j], q.p, sj.T if sj else T0)
                w = world(pl[j], u) - world(pl[j], (0, 0, 0))
                f.fix[at(n.id)] = w
                info["anchor"][at(n.id)] = dict(iid=j, port=n.mate[1], dn=n.port.dn, d=net.nodes[n.mate].d, u=w)
            elif not n.mate and n.port.cls == "溶接":
                j = next((x for k in jn if i in k for x in k if x != i and x in pl and (x not in net.bodies or net.bodies[x].ground)), None)
                if j:
                    f.fix[at(n.id)] = np.zeros(3)
                    info["anchor"][at(n.id)] = dict(iid=j, port="溶接", dn=n.port.dn, d=-n.d, u=np.zeros(3))
    return f, info


def _on(sg, p, od):
    for q in sg:
        if q[0] == "L":
            L = np.linalg.norm(q[2] - q[1])
            u = (q[2] - q[1]) / L
            x = float((p - q[1]) @ u)
            if -1 < x < L + 1 and np.linalg.norm(p - q[1] - x * u) < od * .5:
                return True
    return False


def _fl(dn, cls, rho):
    from .catalog import flange_mass
    return flange_mass(dn, cls, rho)


def stresses(f, info, res):
    """配管ごとの応力。res: solve の結果 [持続荷重, 熱膨張]。戻り {iid: dict(sl, se, ...)}"""
    out = {}
    for n, e in enumerate(f.E):
        i = e["tag"].get("iid")
        if i not in info["line"] or e["tag"].get("rigid"):
            continue
        L = info["line"][i]
        s, sec = L["state"], e["sec"]
        S = allowable(L["mat"])
        p = max((s.p if s else .1013) - .1013, 0)
        hoop = p * sec["od"] / 2 / sec["t"]
        b = e["tag"].get("bend")
        d = f.X[e["b"]] - f.X[e["a"]]
        T = _rot(d / np.linalg.norm(d))
        for q, k in ((0, e["a"]), (6, e["b"])):
            v = []
            for r in res:
                Mx, My, Mz = r["ends"][n][q + 3:q + 6]
                if b:                                                     # 面内・面外に分ける
                    z = T @ b[2]
                    m = np.array((0, My, Mz))
                    mo = m - (m @ z) * z                                  # 曲げ面の法線まわり = 面内
                    mi = abs(m @ z)
                    sb = math.hypot(b[0] * mi, b[1] * np.linalg.norm(mo)) / sec["Z"]
                else:
                    sb = math.hypot(My, Mz) / sec["Z"]
                v.append((sb, abs(Mx) / 2 / sec["Z"]))
            sl = p * sec["od"] / 4 / sec["t"] + math.hypot(max(.75 * v[0][0], math.hypot(*r_m(res[0], n, q)) / sec["Z"]), 2 * v[0][1])
            se = math.hypot(v[1][0], 2 * v[1][1])
            sa = 1.25 * 2 * S - min(sl, S)
            o = out.setdefault(i, dict(iid=i, sl=0, se=0, hoop=hoop, S=S, sa=sa, r=0, pos=None))
            if sl > o["sl"]:
                o.update(sl=sl, psl=f.X[k].tolist())
            if se > o["se"]:
                o.update(se=se, sa=sa, pse=f.X[k].tolist())
    for o in out.values():
        o["r_sl"], o["r_se"], o["r_h"] = o["sl"] / o["S"], o["se"] / o["sa"], o["hoop"] / o["S"]
    return out


def r_m(r, n, q):
    return r["ends"][n][q + 4], r["ends"][n][q + 5]


def analyze(U, V, pl, net, st, materials=None, tie=(), modes=40, cond=None):
    """全配管系の計算。戻り: [dict(ids, ok, why, stress, nozzle, freq, mode, sag, support)]"""
    out = []
    for g in groups(net):
        nm = [i for i in g if net.types[i] in ("line", "pipe", "tee")]
        r = dict(ids=g, lines=nm, name="・".join(net.names[i] for i in nm[:3]) or net.names[g[0]])
        f, info = model(U, V, pl, net, st, g, materials, tie, cond)
        if not f.fix:
            out.append(r | dict(ok=False, why="機器につながっていないため、固定点がありません"))
            continue
        if not f.E:
            out.append(r | dict(ok=False, why="配管がありません"))
            continue
        try:
            res, fq, md = f.solve([dict(gravity=1, force=1), dict(thermal=1), dict(gravity=1, force=1, thermal=1, state=1), dict(gravity=1)], modes)
            if f.contact:                                                # 重ね合わせが使えないので、熱の分は「運転 − 自重と内圧」とする
                res[1] = {k: res[2][k] - res[0][k] for k in ("u", "ends", "R")}
        except (RuntimeError, np.linalg.LinAlgError, ValueError) as e:
            out.append(r | dict(ok=False, why=f"計算が収束しません（{e}）"))
            continue
        sag = [(float(-res[3]["u"][k, 2]), f.X[k].tolist(), i) for i, L in info["line"].items() if L.get("ns") for k in L["ns"]]
        nz = []
        for k, a in info["anchor"].items():
            q = -res[2]["R"][k]
            q0 = -res[0]["R"][k]
            F, M = float(np.linalg.norm(q[:3])), float(np.linalg.norm(q[3:]) / 1000)
            nz.append(dict(iid=a["iid"], port=a["port"], name=net.names.get(a["iid"], a["iid"]), dn=a["dn"], F=F, M=M, Fv=q[:3].tolist(), Mv=(q[3:] / 1000).tolist(), lim=nozzle_limit(a["dn"]), val=F + 1.09 * M, dead=float(np.linalg.norm(q0[:3]) + 1.09 * np.linalg.norm(q0[3:]) / 1000), pos=f.X[k].tolist(), role=net.bodies[a["iid"]].role if a["iid"] in net.bodies else "compressor"))
        mode = []
        for a in range(len(fq)):
            u = np.linalg.norm(md[a][:, :3], axis=1)
            k = int(u.argmax())
            i = next((e["tag"].get("iid") for e in f.E if k in (e["a"], e["b"]) and e["tag"].get("iid")), None)
            mode.append(dict(f=float(fq[a]), pos=f.X[k].tolist(), dir=(md[a][k, :3] / max(u[k], 1e-12)).tolist(), iid=i))
        shape = {i: dict(P=[f.X[k].tolist() for k in L["ns"]], u=[res[2]["u"][k, :3].tolist() for k in L["ns"]]) for i, L in info["line"].items() if L.get("ns")}
        sp = [dict(iid=q["iid"], F=float(q["kz"] * -res[2]["u"][q["node"], 2])) for q in info["support"]]
        if f.contact:
            sp = [dict(iid=q["iid"], F=a["N"], T=a["T"], slip=a["slip"], gap=a["gap"], move=a["move"], cold=b["on"], N0=b["N"], pos=f.X[q["node"]].tolist()) for q, a, b in zip(info["support"], res[2]["contact"], res[0]["contact"])]
        out.append(r | dict(ok=True, stress=stresses(f, info, res[:2]), nozzle=nz, modes=mode, sag=max(sag, default=None), support=sp, thrust=info["thrust"], cold=info["cold"], shape=shape, n=len(f.X)))
    return out


__all__ = ["analyze", "model", "groups", "nozzle_limit"]
