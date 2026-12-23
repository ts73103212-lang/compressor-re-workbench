"""gmsh による 2 次四面体(TET10)メッシュ。gmsh はスレッド非対応のため必ず別プロセスから呼ぶ"""
from __future__ import annotations
import os, tempfile
import numpy as np
import cadquery as cq


def tet_mesh(shape: cq.Shape, h: float, curv: int = 10, hmin_ratio=.25, order=2, max_nodes=260000):
    import gmsh
    if len(shape.Solids()) > 1:                      # 微小な分離片は除き、主たるソリッドだけを解く
        s = sorted(shape.Solids(), key=lambda x: -x.Volume())
        if s[1].Volume() > .02 * s[0].Volume():
            raise ValueError("分離した複数のソリッドがあるため応力解析できません")
        shape = s[0]
    f = tempfile.NamedTemporaryFile(suffix=".brep", delete=False)
    f.close()
    shape.exportBrep(f.name)
    gmsh.initialize(["", "-noenv"], interruptible=False) if False else gmsh.initialize(interruptible=False)
    try:
        g = gmsh.option.setNumber
        g("General.Terminal", 0)
        g("General.NumThreads", min(4, os.cpu_count() or 1))
        gmsh.model.occ.importShapes(f.name)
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
        gmsh.model.mesh.setOrder(order)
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
        return X[used], ren[E], h
    finally:
        gmsh.finalize()
        os.unlink(f.name)


FACES = np.array([[0, 2, 1, 6, 5, 4], [0, 1, 3, 4, 8, 7], [1, 2, 3, 5, 9, 8], [0, 3, 2, 7, 9, 6]])


def surface(E):
    """外表面の 6 節点三角形（外向き）"""
    F = E[:, FACES].reshape(-1, 6)
    k = np.sort(F[:, :3], axis=1)
    _, inv, cnt = np.unique(k, axis=0, return_inverse=True, return_counts=True)
    return F[cnt[inv.ravel()] == 1]
