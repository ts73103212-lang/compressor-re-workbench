"""配管の 3 次元はり計算（自重・内圧・熱膨張・固有振動数）。単位は N, mm, MPa, t(=1000 kg), s。
直管は厳密なはり要素、エルボは円弧を短いはりに分け、断面の偏平化によるたわみ係数 k=1.65/h で曲げ剛性を下げる（ASME B31.3 と同じ考え方）"""
from __future__ import annotations
import math
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

G0 = 9810.0                                                              # mm/s²


def section(od, t):
    d = od - 2 * t
    A = math.pi / 4 * (od ** 2 - d ** 2)
    I = math.pi / 64 * (od ** 4 - d ** 4)
    return dict(A=A, I=I, J=2 * I, Z=2 * I / od, od=od, t=t)


def bend_factors(od, t, R):
    """エルボのたわみ特性 h、たわみ係数 k、応力集中係数 (面内, 面外)"""
    r = (od - t) / 2
    h = t * R / r ** 2
    return h, max(1.65 / h, 1.0), max(.9 / h ** (2 / 3), 1.0), max(.75 / h ** (2 / 3), 1.0)


class Frame:
    def __init__(s):
        s.X, s.E, s.fix, s.spring, s.mass, s.F, s.contact = [], [], {}, [], [], [], []

    def node(s, p):
        s.X.append(np.asarray(p, float))
        return len(s.X) - 1

    def beam(s, a, b, sec, E, nu=.3, rho=0.0, w=0.0, k=1.0, alpha=0.0, dT=0.0, tag=None):
        """rho: 材料の密度 t/mm³、w: 内容物・保温などの線質量 t/mm、k: たわみ係数、dT: 据付時との温度差"""
        s.E.append(dict(a=a, b=b, sec=sec, E=E, G=E / 2 / (1 + nu), m=rho * sec["A"] + w, k=k, eT=alpha * dT, tag=tag or {}))
        return len(s.E) - 1

    def rigid(s, a, b, tag=None):
        """剛とみなす短い部分（フランジ・弁箱・容器の胴）"""
        L = float(np.linalg.norm(s.X[a] - s.X[b]))
        d = max(L * .5, 60.0)
        s.beam(a, b, dict(A=math.pi / 4 * d ** 2, I=math.pi / 64 * d ** 4, J=math.pi / 32 * d ** 4, Z=1e30, od=d, t=d / 2), 2.06e6, tag=dict(rigid=True) | (tag or {}))

    def solve(s, cases, modes=0):
        """cases: [dict(gravity, thermal, force, state)]。戻り: 変位と要素端力、固有振動数。
        片側支持 contact がある時は、場合ごとに接触を解く（重ね合わせは成り立たない）。固有振動数は state の場合に接している支持だけを効かせて求める"""
        n = len(s.X)
        X = np.array(s.X)
        N = 6 * n
        I, J, Kv, Mv = [], [], [], []
        T_, k_, f_, L_ = [], [], [], []
        gv = np.zeros(N)
        th = np.zeros(N)
        for e in s.E:
            d = X[e["b"]] - X[e["a"]]
            L = float(np.linalg.norm(d))
            if L < 1e-6:
                raise ValueError("長さ 0 の要素があります")
            T = _rot(d / L)
            c = e["sec"]
            EI, GJ, EA = e["E"] * c["I"] / e["k"], e["G"] * c["J"], e["E"] * c["A"]
            k = _stiff(EA, EI, GJ, L)
            m = _massm(e["m"], L, (c["J"] / c["A"]) if e["m"] else 0)
            TT = np.zeros((12, 12))
            for q in range(4):
                TT[3 * q:3 * q + 3, 3 * q:3 * q + 3] = T
            ix = np.r_[6 * e["a"]:6 * e["a"] + 6, 6 * e["b"]:6 * e["b"] + 6]
            Kg, Mg = TT.T @ k @ TT, TT.T @ m @ TT
            I.append(np.repeat(ix, 12)); J.append(np.tile(ix, 12)); Kv.append(Kg.ravel()); Mv.append(Mg.ravel())
            # 等価節点力: 等分布荷重（自重）と熱ひずみ
            q = T @ np.array((0, 0, -e["m"] * G0))
            fg = np.array((q[0] * L / 2, q[1] * L / 2, q[2] * L / 2, 0, -q[2] * L * L / 12, q[1] * L * L / 12, q[0] * L / 2, q[1] * L / 2, q[2] * L / 2, 0, q[2] * L * L / 12, -q[1] * L * L / 12))
            ft = np.zeros(12)
            ft[0], ft[6] = -EA * e["eT"], EA * e["eT"]
            gv[ix] += TT.T @ fg
            th[ix] += TT.T @ ft
            T_.append(TT); k_.append(k); f_.append((fg, ft)); L_.append(ix)
        K = sp.coo_matrix((np.concatenate(Kv), (np.concatenate(I), np.concatenate(J))), (N, N)).tolil()
        M = sp.coo_matrix((np.concatenate(Mv), (np.concatenate(I), np.concatenate(J))), (N, N)).tolil()
        for a, i3 in s.spring:                                           # (節点, 6×6 または 3 並進の剛性行列)
            q = np.asarray(i3, float)
            w = len(q)
            K[6 * a:6 * a + w, 6 * a:6 * a + w] += q
        for a, m, r2 in s.mass:
            for j in range(3):
                M[6 * a + j, 6 * a + j] += m
                M[6 * a + 3 + j, 6 * a + 3 + j] += m * r2
            gv[6 * a + 2] -= m * G0
        K, M = K.tocsc(), M.tocsc()
        fx = np.zeros(N, bool)
        up = np.zeros(N)
        for a, u in s.fix.items():
            fx[6 * a:6 * a + 6] = True
            up[6 * a:6 * a + 3] = u
        fr = np.nonzero(~fx)[0]
        Kff = K[fr][:, fr]
        lu = sla.splu(Kff, options=dict(SymmetricMode=True), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0)
        out, Cc, st = [], None, None
        for c in cases:
            F = gv * c.get("gravity", 0) + th * c.get("thermal", 0)
            for a, v in (s.F if c.get("force") else []):
                F[6 * a:6 * a + 3] += v
            u = up * c.get("thermal", 0)
            u[fr] = lu.solve(F[fr] - K[fr] @ u)
            ct = None
            if s.contact:
                if Cc is None:                                           # 支持の点の 3 方向に単位の力を掛けた時の変位
                    ic = np.array([6 * q["a"] + j for q in s.contact for j in range(3)])
                    B = np.zeros((N, len(ic)))
                    B[ic, range(len(ic))] = 1
                    Cc = np.zeros_like(B)
                    Cc[fr] = lu.solve(B[fr])
                r, ct = _contact(s.contact, u[ic], Cc[ic])
                u += Cc @ r
                F[ic] += r
                if c.get("state"):
                    st = ct
            ends = []
            for e, TT, k, (fg, ft), ix in zip(s.E, T_, k_, f_, L_):
                ends.append(k @ (TT @ u[ix]) - fg * c.get("gravity", 0) - ft * c.get("thermal", 0))
            R = K @ u - F
            out.append(dict(u=u.reshape(-1, 6), ends=np.array(ends), R=R.reshape(-1, 6), contact=ct))
        fq, md = np.zeros(0), None
        if modes:
            Mff = M[fr][:, fr]
            if st and any(q["on"] for q in st):                          # 摩擦は当てにせず、上下のばねだけを効かせる（低めに出る）
                K = K.tolil()
                for q, z in zip(s.contact, st):
                    if z["on"]:
                        K[6 * q["a"] + 2, 6 * q["a"] + 2] += q["kz"]
                K = K.tocsc()
                Kff = K[fr][:, fr]
                lu = sla.splu(Kff, options=dict(SymmetricMode=True), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0)
            if len(fr) <= 700:                                            # 小さい系は直接求める。剛な要素が混ざっても桁落ちしないよう、M v = (1/ω²) K v の大きい側を解く
                import scipy.linalg as la
                q = len(fr)
                u, v = la.eigh(Mff.toarray(), Kff.toarray(), subset_by_index=(max(q - modes, 0), q - 1))
                j = u > u[-1] * 1e-12
                w, v = 1 / u[j], v[:, j]
            else:
                w, v = sla.eigsh(Kff, min(modes, len(fr) - 2), Mff, sigma=0, which="LM", OPinv=sla.LinearOperator(Kff.shape, lu.solve), v0=np.ones(len(fr)))
            k = len(w)
            o = np.argsort(w)
            fq = np.sqrt(np.maximum(w[o], 0)) / 2 / math.pi
            md = np.zeros((k, N))
            md[:, fr] = v[:, o].T
            md = md.reshape(k, -1, 6)
        return out, fq, md


def _contact(L, w0, C, tol=1e-12, itmax=400):
    """上から載っているだけの支持の接触と摩擦。w0: 支持が無い時の変位、C: 支持の点どうしのたわみやすさ。
    上下は押される時だけばね kz、横は 1 点ごとに min(kh·s, μN) で滑りと反対向き（割線の剛性で繰り返す）。戻り: 管が受ける力, 状態"""
    n = len(L)
    kz, kh, mu = (np.array([q[k] for q in L], float) for k in ("kz", "kh", "mu"))
    on, ks, seen = np.ones(n, bool), np.where(mu > 0, kh, 0.0), 0
    for it in range(itmax):
        D = np.zeros(3 * n)
        D[2::3], D[::3], D[1::3] = on * kz, on * ks, on * ks
        w = np.linalg.solve(np.eye(3 * n) + C * D, w0)
        N = np.maximum(-w[2::3] * kz, 0)
        s = np.hypot(w[::3], w[1::3])
        on2 = w[2::3] < 0
        k2 = np.where(mu > 0, np.minimum(kh, mu * N / np.maximum(s, 1e-12)), 0.0)
        if (on2 == on).all() and (np.abs(k2 - ks)[on] <= tol * kh[on] + 1e-7 * ks[on]).all():
            return -D * w, [dict(on=bool(on[j]), N=float(N[j]) if on[j] else 0.0, T=float(ks[j] * s[j]) if on[j] else 0.0, slip=bool(on[j] and mu[j] > 0 and ks[j] < kh[j] * (1 - 1e-6)), gap=float(max(w[3 * j + 2], 0)), move=float(s[j])) for j in range(n)]
        if (on2 != on).any():                                            # 行き来が続く時は 1 か所ずつ変える
            seen += 1
            d = np.nonzero(on2 != on)[0]
            on = on2 if seen < 20 else np.where(np.arange(n) == d[seen % len(d)], on2, on)
        ks = k2 if it < 40 else np.sqrt(np.maximum(k2 * ks, 0))
    raise ValueError("支持の接触と摩擦が決まりません")


def _rot(d):
    """局所 x が d を向く回転（行が局所軸）"""
    a = np.array((0, 0, 1.0)) if abs(d[2]) < .9 else np.array((1.0, 0, 0))
    y = np.cross(a, d)
    y /= np.linalg.norm(y)
    return np.array((d, y, np.cross(d, y)))


def _stiff(EA, EI, GJ, L):
    k = np.zeros((12, 12))
    a, t = EA / L, GJ / L
    b, c, d, e = 12 * EI / L ** 3, 6 * EI / L ** 2, 4 * EI / L, 2 * EI / L
    for i, j, v in ((0, 0, a), (0, 6, -a), (6, 6, a), (3, 3, t), (3, 9, -t), (9, 9, t),
                    (1, 1, b), (1, 5, c), (1, 7, -b), (1, 11, c), (5, 5, d), (5, 7, -c), (5, 11, e), (7, 7, b), (7, 11, -c), (11, 11, d),
                    (2, 2, b), (2, 4, -c), (2, 8, -b), (2, 10, -c), (4, 4, d), (4, 8, c), (4, 10, e), (8, 8, b), (8, 10, c), (10, 10, d)):
        k[i, j] = k[j, i] = v
    return k


def _massm(m, L, r2):
    q = np.zeros((12, 12))
    c = m * L / 420
    for i, j, v in ((0, 0, 140), (0, 6, 70), (6, 6, 140), (3, 3, 140 * r2), (3, 9, 70 * r2), (9, 9, 140 * r2),
                    (1, 1, 156), (1, 5, 22 * L), (1, 7, 54), (1, 11, -13 * L), (5, 5, 4 * L * L), (5, 7, 13 * L), (5, 11, -3 * L * L), (7, 7, 156), (7, 11, -22 * L), (11, 11, 4 * L * L),
                    (2, 2, 156), (2, 4, -22 * L), (2, 8, 54), (2, 10, 13 * L), (4, 4, 4 * L * L), (4, 8, -13 * L), (4, 10, -3 * L * L), (8, 8, 156), (8, 10, 22 * L), (10, 10, 4 * L * L)):
        q[i, j] = q[j, i] = v * c
    return q


def add_line(f, seg, sec, R, E, step=250.0, first=None, last=None, cuts=(), **kw):
    """直線・円弧の並び（piping.bends の戻り）をはりの列にする。first, last: 既にある端の節点、cuts: 節点を置く点（支持の位置）
    戻り: (節点の列, 始点からの距離, 要素番号の列)"""
    ns, S, es = [f.node(seg[0][1]) if first is None else first], [0.0], []
    _, k, ii, io = bend_factors(sec["od"], sec["t"], R)
    tag = kw.pop("tag", {})
    for q in seg:
        if q[0] == "L":
            L = float(np.linalg.norm(q[2] - q[1]))
            n = max(1, math.ceil(L / step))
            u = (q[2] - q[1]) / L
            t = [L * (i + 1) / n for i in range(n)]
            for c in cuts:
                x = float(np.dot(np.asarray(c) - q[1], u))
                if np.linalg.norm(np.asarray(c) - q[1] - x * u) < sec["od"] * .5 and 1 < x < L - 1:
                    t = [y for y in t if abs(y - x) > 20 or y == L] + [x]
            t = sorted(t)
            pts = [q[1] + u * x for x in t]
            ds = np.diff([0, *t])
            el = None
        else:
            _, a, m, b, c, r, th = q
            n = max(3, math.ceil(math.degrees(th) / 22.5))
            u, w = (a - c) / r, None
            nrm = np.cross(a - c, b - c)
            nrm = nrm / max(np.linalg.norm(nrm), 1e-12)
            w = np.cross(nrm, u)
            pts = [c + r * (math.cos(th * (i + 1) / n) * u + math.sin(th * (i + 1) / n) * w) for i in range(n)]
            el = (ii, io, nrm)
            L = r * th
            ds = [L / n] * n
        for p, dl in zip(pts, ds):
            a = ns[-1]
            ns.append(last if last is not None and q is seg[-1] and p is pts[-1] else f.node(p))
            ln = float(np.linalg.norm(f.X[ns[-1]] - f.X[a]))
            # 円弧を弦で置き換えた長さの不足は、たわみ係数に含める
            es.append(f.beam(a, ns[-1], sec, E, k=k * (dl / ln) if el else 1.0, tag=dict(tag, bend=el), **kw))
            S.append(S[-1] + dl)
    return ns, S, es
