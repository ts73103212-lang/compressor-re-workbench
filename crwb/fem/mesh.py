"""gmsh による 2 次四面体(TET10)メッシュ。gmsh はスレッド非対応のため必ず別プロセスから呼ぶ"""
from __future__ import annotations
import json, os, subprocess, sys, tempfile
import numpy as np


def tet_mesh(shape, h: float, curv: int = 10, hmin_ratio=.25, order=2, max_nodes=260000, timeout=420):
    """メッシュを作る。gmsh を同じプロセスで繰り返し使うと極端に遅くなることがあるため、毎回新しいプロセスで動かす"""
    if len(shape.Solids()) > 1:                      # 微小な分離片は除き、主たるソリッドだけを解く
        s = sorted(shape.Solids(), key=lambda x: -x.Volume())
        if s[1].Volume() > .02 * s[0].Volume():
            raise ValueError("分離した複数のソリッドがあるため応力解析できません")
        shape = s[0]
    f = tempfile.NamedTemporaryFile(suffix=".brep", delete=False)
    f.close()
    shape.exportBrep(f.name)
    out = f.name + ".npz"
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), json.dumps(dict(brep=f.name, out=out, h=h, curv=curv, hmin_ratio=hmin_ratio, order=order, max_nodes=max_nodes))],
                           capture_output=True, timeout=timeout, env={**os.environ, "OMP_WAIT_POLICY": "passive"})
        if r.returncode or not os.path.exists(out):
            raise ValueError("メッシュを作成できませんでした。メッシュの細かさか寸法を変えてください")
        with np.load(out) as d:
            return d["X"], d["E"], float(d["h"])
    except subprocess.TimeoutExpired:
        raise ValueError("メッシュの作成が時間内に終わりませんでした。粗いメッシュで試してください")
    finally:
        for q in (f.name, out):
            if os.path.exists(q):
                os.unlink(q)


def _mesh(brep, out, h, curv, hmin_ratio, order, max_nodes):
    import gmsh
    gmsh.initialize(interruptible=False)
    try:
        g = gmsh.option.setNumber
        g("General.Terminal", 0)
        g("General.NumThreads", min(4, os.cpu_count() or 1))
        gmsh.model.occ.importShapes(brep)
        gmsh.model.occ.synchronize()
        for k in range(4):
            gmsh.model.mesh.clear()
            g("Mesh.MeshSizeMax", h); g("Mesh.MeshSizeMin", h * hmin_ratio)
            g("Mesh.MeshSizeFromCurvature", curv); g("Mesh.Algorithm", 6); g("Mesh.Algorithm3D", 10 if k < 2 else 1)
            g("Mesh.ElementOrder", 1); g("Mesh.Optimize", 1); g("Mesh.OptimizeNetgen", 0)
            try:
                gmsh.model.mesh.generate(3)
                n4 = sum(len(x) for x in gmsh.model.mesh.getElements(3)[1])
                if n4 == 0:
                    raise RuntimeError("no tets")
            except Exception as e:
                err = str(e)
                h *= .8 if k == 0 else 1.3
                curv = max(6, curv - 2)
                continue
            if n4 * 1.5 > max_nodes:                      # 大きすぎる場合は粗くする
                h *= 1.35
                hmin_ratio = min(.6, hmin_ratio * 1.3)
                curv = max(6, curv - 2)
                continue
            break
        else:
            raise ValueError("メッシュを作成できませんでした。要素寸法を変えてください")
        big = sum(len(x) for x in gmsh.model.mesh.getElements(3)[1]) > 45000
        try:
            if big:
                raise RuntimeError
            gmsh.model.mesh.optimize("Netgen")                        # つぶれた要素を減らす
        except Exception:
            pass
        gmsh.model.mesh.setOrder(order)
        if order == 2 and not big:                                    # 大規模な薄肉品では時間がかかり過ぎるため省く
            try:
                gmsh.model.mesh.optimize("HighOrderElastic")          # 曲面に沿わせた時に裏返った要素を直す
            except Exception:
                pass
        g("Mesh.SecondOrderLinear", 0)
        tags, xyz, _ = gmsh.model.mesh.getNodes()
        ix = np.zeros(int(tags.max()) + 1, int)
        ix[tags] = np.arange(len(tags))
        X = xyz.reshape(-1, 3)
        et = 11 if order == 2 else 4
        _, en = gmsh.model.mesh.getElementsByType(et)
        E = ix[en].reshape(-1, 10 if order == 2 else 4)
        if order == 2:
            E = E[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]          # gmsh の辺順 → (01,12,20,03,13,23)
        used = np.zeros(len(X), bool)
        used[E] = True
        ren = np.cumsum(used) - 1
        np.savez(out, X=X[used], E=ren[E], h=h)
    finally:
        gmsh.finalize()


FACES = np.array([[0, 2, 1, 6, 5, 4], [0, 1, 3, 4, 8, 7], [1, 2, 3, 5, 9, 8], [0, 3, 2, 7, 9, 6]])


def surface(E):
    """外表面の 6 節点三角形（外向き）"""
    F = E[:, FACES].reshape(-1, 6)
    k = np.sort(F[:, :3], axis=1)
    _, inv, cnt = np.unique(k, axis=0, return_inverse=True, return_counts=True)
    return F[cnt[inv.ravel()] == 1]


def quality(X, E):
    """要素の形の良さ 0〜1。角 4 点と中間節点を含めたヤコビアンの最小/最大比も見る（つぶれた要素の応力は信用できない）"""
    from .solid import shape_t10
    P = X[E]
    a, b, c = (P[:, i] - P[:, 0] for i in (1, 2, 3))
    V = np.einsum("ij,ij->i", np.cross(a, b), c) / 6
    L2 = sum(((P[:, i] - P[:, j]) ** 2).sum(1) for i, j in ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))) / 6
    q = 6 * np.sqrt(2) * V / np.maximum(L2, 1e-30) ** 1.5
    D = []
    for r, s, t in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)):
        dN = shape_t10(r, s, t)[1]
        D.append(np.linalg.det(np.einsum("ia,eib->eab" if dN.shape[0] == 10 else "ai,eib->eab", dN, P)))
    D = np.array(D)
    return q, D.min(0) / np.maximum(np.abs(D).max(0), 1e-30)


if __name__ == "__main__":
    _mesh(**json.loads(sys.argv[1]))
