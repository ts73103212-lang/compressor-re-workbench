"""3 次元線形弾性 TET10 ソルバ（静解析・固有値）。単位: mm, N, MPa, tonne, s"""
from __future__ import annotations
import numpy as np
import scipy.sparse as sp

GA, GB = .5854101966249685, .1381966011250105
GP = np.array([[GB, GB, GB], [GA, GB, GB], [GB, GA, GB], [GB, GB, GA]])   # 4 点積分
T3 = np.array([[1 / 6, 1 / 6], [2 / 3, 1 / 6], [1 / 6, 2 / 3]])


def shape_t10(r, s, t):
    L = np.array([1 - r - s - t, r, s, t])
    dL = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1.0]])
    N, dN = np.empty(10), np.empty((10, 3))
    for i in range(4):
        N[i] = L[i] * (2 * L[i] - 1)
        dN[i] = (4 * L[i] - 1) * dL[i]
    for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))):
        N[4 + k] = 4 * L[a] * L[b]
        dN[4 + k] = 4 * (L[a] * dL[b] + L[b] * dL[a])
    return N, dN


def shape_t6(r, s):
    L = np.array([1 - r - s, r, s])
    dL = np.array([[-1, -1], [1, 0], [0, 1.0]])
    N, dN = np.empty(6), np.empty((6, 2))
    for i in range(3):
        N[i] = L[i] * (2 * L[i] - 1)
        dN[i] = (4 * L[i] - 1) * dL[i]
    for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 0))):
        N[3 + k] = 4 * L[a] * L[b]
        dN[3 + k] = 4 * (L[a] * dL[b] + L[b] * dL[a])
    return N, dN


def _solve(K, F):
    """対称正定値系。MKL PARDISO（直接法）。空きメモリが足りない時と MKL が無い時は、対角前処理の共役勾配法"""
    if K.shape[0] == 0:
        raise ValueError("自由度がありません")
    try:
        import psutil
        import pypardiso
        s = pypardiso.PyPardisoSolver(mtype=2)
        U = sp.triu(K, format="csr")
        U.sort_indices()
        F = np.ascontiguousarray(F, float)
        s.set_phase(11)                                                              # 分解の手順だけを決め、必要なメモリを見積もる
        s._call_pardiso(U, np.asfortranarray(F))
        need = max(int(s.get_iparm(15)), int(s.get_iparm(16)) + int(s.get_iparm(17))) * 1024
        if need > .85 * psutil.virtual_memory().available:
            s.free_memory(everything=True)
            raise ImportError
        s.set_phase(23)
        x = np.asarray(s._call_pardiso(U, np.asfortranarray(F)))
        s.free_memory(everything=True)
        return x
    except ImportError:
        pass
    if K.shape[0] < 30000:
        from scipy.sparse.linalg import splu
        return splu(K.tocsc()).solve(F)
    from scipy.sparse.linalg import cg
    d = 1 / np.sqrt(K.diagonal())
    A = K.tocsr(copy=True)
    A.data *= np.repeat(d, np.diff(A.indptr)) * d[A.indices]                          # 対角を 1 にそろえる
    F2 = F.reshape(K.shape[0], -1)
    out = np.empty_like(F2)
    for i in range(F2.shape[1]):
        x, info = cg(A, F2[:, i] * d, rtol=1e-7, maxiter=12000)
        if info:
            raise ValueError("連立方程式の反復計算が収束しませんでした。メッシュを粗くするか、ほかのソフトを閉じてメモリを空けてください")
        out[:, i] = x * d
    return out.reshape(F.shape)


class Model:
    def __init__(self, X, E, mat):
        self.X, self.E, self.mat = np.asarray(X, float), np.asarray(E), mat
        self.n = len(self.X)
        Ey, nu = mat["E"] * 1e3, mat["nu"]
        la, mu = Ey * nu / (1 + nu) / (1 - 2 * nu), Ey / 2 / (1 + nu)
        D = np.zeros((6, 6))
        D[:3, :3] = la
        D[[0, 1, 2], [0, 1, 2]] += 2 * mu
        D[[3, 4, 5], [3, 4, 5]] = mu
        self.D = D
        self.rho = mat["rho"] * 1e-12
        self.G, self.w, self.xg, self.Ng = [], [], [], []
        Xe = self.X[self.E]
        for g in GP:
            N, dN = shape_t10(*g)
            J = np.einsum("eia,ib->eab", Xe, dN)
            det = np.linalg.det(J)
            if (det <= 0).any():
                bad = det <= 0
                if bad.mean() > .01:
                    raise ValueError("ゆがんだ要素が多すぎます。要素寸法を小さくしてください")
                # 曲面でつぶれた要素は中間節点を辺の中央へ戻す
                for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))):
                    self.X[self.E[bad, 4 + k]] = (self.X[self.E[bad, a]] + self.X[self.E[bad, b]]) / 2
                self.__init__(self.X, self.E, mat)
                return
            self.G.append(np.einsum("ib,eba->eia", dN, np.linalg.inv(J)))
            self.w.append(det / 24)
            self.xg.append(np.einsum("i,eia->ea", N, Xe))
            self.Ng.append(N)
        self.vol = float(sum(w.sum() for w in self.w))
        self.mass = self.vol * self.rho * 1000      # kg

    def _B(self, G):
        B = np.zeros((len(G), 6, 30))
        for a in range(3):
            B[:, a, a::3] = G[:, :, a]
        B[:, 3, 0::3], B[:, 3, 1::3] = G[:, :, 1], G[:, :, 0]
        B[:, 4, 1::3], B[:, 4, 2::3] = G[:, :, 2], G[:, :, 1]
        B[:, 5, 0::3], B[:, 5, 2::3] = G[:, :, 2], G[:, :, 0]
        return B

    def _dofs(self):
        return (self.E[:, :, None] * 3 + np.arange(3)).reshape(len(self.E), 30)

    def K(self):
        Ke = np.zeros((len(self.E), 30, 30))
        for G, w in zip(self.G, self.w):
            B = self._B(G)
            Ke += np.einsum("eki,kl,elj,e->eij", B, self.D, B, w, optimize=True)
        d = self._dofs()
        I, J = np.repeat(d, 30, axis=1).ravel(), np.tile(d, (1, 30)).ravel()
        return sp.csr_matrix((Ke.ravel(), (I, J)), shape=(3 * self.n, 3 * self.n))

    def lumped(self):
        """HRZ 集中質量"""
        d = np.zeros(10)
        for N in self.Ng:
            d += N * N / 4
        d /= d.sum()
        me = sum(self.w) * self.rho
        M = np.zeros(self.n)
        np.add.at(M, self.E, me[:, None] * d)
        return M

    def body(self, omega=0.0, axis=(0, 0, 1), g=(0, 0, 0)):
        F = np.zeros((self.n, 3))
        ax = np.array(axis, float) / np.linalg.norm(axis)
        for N, w, x in zip(self.Ng, self.w, self.xg):
            b = np.tile(np.array(g, float) * 1000, (len(w), 1))
            if omega:
                b += omega ** 2 * (x - (x @ ax)[:, None] * ax)
            f = b * (self.rho * w)[:, None]
            for i in range(10):
                np.add.at(F, self.E[:, i], N[i] * f)
        return F

    def traction(self, F6, p=0.0, t=None):
        """圧力 p[MPa]（面を押す向き）または面力 t[MPa]"""
        F = np.zeros((self.n, 3))
        Xf = self.X[F6]
        for r, s in T3:
            N, dN = shape_t6(r, s)
            J = np.einsum("eia,ib->eab", Xf, dN)
            nA = np.cross(J[:, :, 0], J[:, :, 1])
            q = -p * nA if t is None else np.linalg.norm(nA, axis=1)[:, None] * np.array(t)
            for i in range(6):
                np.add.at(F, F6[:, i], N[i] * q / 6)
        return F

    def area(self, F6):
        a = 0
        for r, s in T3:
            _, dN = shape_t6(r, s)
            J = np.einsum("eia,ib->eab", self.X[F6], dN)
            a += np.linalg.norm(np.cross(J[:, :, 0], J[:, :, 1]), axis=1).sum() / 6
        return float(a)

    def solve(self, F, fixed, basis=None):
        """fixed: bool(N,3)。basis: 節点ごとの局所座標 (N,3,3)（円筒拘束用、行=基底）"""
        K = self.K()
        f = F.ravel().copy()
        T = None
        if basis is not None:
            T = sp.bsr_matrix((np.transpose(basis, (0, 2, 1)), np.arange(self.n), np.arange(self.n + 1))).tocsr()
            K = (T.T @ K @ T).tocsr()
            f = T.T @ f
        free = np.nonzero(~fixed.ravel())[0]
        if len(free) == 3 * self.n:
            raise ValueError("拘束がありません。固定面を指定してください")
        u = np.zeros(3 * self.n)
        Kf = K[free][:, free]
        u[free] = _solve(Kf, f[free])
        r = K @ u - f
        if not np.isfinite(u).all() or np.abs(u).max() > 1e6:
            raise ValueError("拘束が不足して剛体移動しています。固定面を見直してください")
        if T is not None:
            u, r = T @ u, T @ r
        return u.reshape(-1, 3), r.reshape(-1, 3)

    def stress(self, u):
        """積分点応力を要素節点へ外挿し、体積重みで平均。戻り: 節点応力(N,6), 要素内最大との不連続指標"""
        ue = u[self.E].reshape(len(self.E), 30)
        sg = np.stack([np.einsum("kl,elj,ej->ek", self.D, self._B(G), ue, optimize=True) for G in self.G], 1)      # e,gp,6
        # 積分点→頂点の線形外挿
        a = (1 - GB) / (GA - GB)
        b = -GB / (GA - GB)
        M = np.full((4, 4), b)
        np.fill_diagonal(M, a)
        sv = np.einsum("vg,egk->evk", M, sg)
        edge = np.array([[0, 1], [1, 2], [2, 0], [0, 3], [1, 3], [2, 3]])
        se = np.concatenate([sv, (sv[:, edge[:, 0]] + sv[:, edge[:, 1]]) / 2], 1)
        w = sum(self.w)
        S, W = np.zeros((self.n, 6)), np.zeros(self.n)
        for i in range(10):
            np.add.at(S, self.E[:, i], se[:, i] * w[:, None])
            np.add.at(W, self.E[:, i], w)
        S /= W[:, None]
        # Zienkiewicz-Zhu 型の誤差指標（エネルギーノルム）
        Ci = np.linalg.inv(self.D)
        en = et = 0.0
        for gi, N in enumerate(self.Ng):
            d = np.einsum("i,eik->ek", N, S[self.E]) - sg[:, gi]
            en += np.einsum("ek,kl,el,e->", d, Ci, d, self.w[gi], optimize=True)
            et += np.einsum("ek,kl,el,e->", sg[:, gi], Ci, sg[:, gi], self.w[gi], optimize=True)
        return S, float(np.sqrt(en / max(et, 1e-30)))

    def modes(self, fixed, n=8):
        from scipy.sparse.linalg import eigsh, LinearOperator
        K, m = self.K(), np.repeat(self.lumped(), 3)
        free = np.nonzero(~fixed.ravel())[0]
        fr = len(free) == 3 * self.n
        Kf = K[free][:, free]
        Mf = sp.diags(m[free]).tocsr()
        sig = -(2 * np.pi * 20) ** 2 if fr else 0.0
        A = (Kf - sig * Mf).tocsr()
        try:
            import pypardiso
            s = pypardiso.PyPardisoSolver(mtype=2)
            U = sp.triu(A, format="csr")
            U.sort_indices()
            s.factorize(U)
            s.set_phase(33)
            op = lambda b: s._call_pardiso(U, np.asarray(b, float).reshape(-1, 1)).ravel()
            op(np.ones(len(free)))
        except Exception:
            from scipy.sparse.linalg import splu
            lu = splu(A.tocsc())
            op = lu.solve
        w, V = eigsh(Kf, k=n + (6 if fr else 0), M=Mf, sigma=sig, OPinv=LinearOperator(A.shape, matvec=op, dtype=float), which="LM", tol=1e-6)
        f = np.sqrt(np.maximum(w, 0)) / 2 / np.pi
        i = np.argsort(f)
        if fr:
            i = i[6:]
        Q = np.zeros((3 * self.n, len(i)))
        Q[free] = V[:, i]
        return f[i], Q.reshape(self.n, 3, -1)


def mises(S):
    x, y, z, a, b, c = S.T
    return np.sqrt(.5 * ((x - y) ** 2 + (y - z) ** 2 + (z - x) ** 2) + 3 * (a * a + b * b + c * c))


def principal(S):
    A = np.empty((len(S), 3, 3))
    A[:, 0, 0], A[:, 1, 1], A[:, 2, 2] = S[:, 0], S[:, 1], S[:, 2]
    A[:, 0, 1] = A[:, 1, 0] = S[:, 3]
    A[:, 1, 2] = A[:, 2, 1] = S[:, 4]
    A[:, 0, 2] = A[:, 2, 0] = S[:, 5]
    return np.linalg.eigvalsh(A)
