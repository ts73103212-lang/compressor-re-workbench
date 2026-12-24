"""点群・三角形データの取込み、モデルとの位置合わせ、寸法の逆算、偏差マップ"""
from __future__ import annotations
import io, math
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Ro
from ..core import REGISTRY
from ..geom import fine_mesh, mesh_of, sample_surface
from .linmodel import LinModel


def load(data: bytes, name: str, scale=1.0, n=60000):
    """PLY / STL / OBJ / GLB / XYZ / CSV。戻り: 点(N,3)[mm], 法線 or None, 情報"""
    ext = name.rsplit(".", 1)[-1].lower()
    nrm = None
    try:
        if ext in ("xyz", "txt", "csv", "asc", "pts"):
            t = data.decode("utf-8", "ignore").replace(",", " ").replace(";", " ")
            rows = []
            for ln in t.splitlines():
                q = ln.split()
                try:
                    if len(q) >= 3:
                        rows.append([float(a) for a in q[:3]])
                except ValueError:
                    continue
            P = np.array(rows, float)
            info = dict(kind="点群", raw=len(P))
        else:
            import trimesh
            m = trimesh.load(io.BytesIO(data), file_type=ext)
            if isinstance(m, trimesh.Scene):
                m = m.to_geometry() if hasattr(m, "to_geometry") else m.dump(concatenate=True)
            if hasattr(m, "faces") and len(getattr(m, "faces", ())):
                P, i = trimesh.sample.sample_surface(m, n, seed=0)
                nrm = m.face_normals[i]
                info = dict(kind="三角形データ", raw=len(m.faces))
            else:
                P = np.array(m.vertices, float)
                info = dict(kind="点群", raw=len(P))
    except Exception as e:
        raise ValueError(f"点群データとして読めません（PLY / STL / OBJ / XYZ / CSV に対応）: {str(e)[:80]}")
    P = np.asarray(P, float) * scale
    P = P[np.isfinite(P).all(1)] if nrm is None else P
    if len(P) < 200:
        raise ValueError("点が少なすぎます（200 点以上必要です）")
    if len(P) > n:
        i = np.random.default_rng(0).choice(len(P), n, replace=False)
        P, nrm = P[i], None if nrm is None else nrm[i]
    d = np.ptp(P, axis=0)
    info.update(points=len(P), size=d.round(2).tolist())
    if d.max() < 20:
        info["hint"] = "寸法が 20 mm 未満です。単位がメートルなら倍率 1000 を指定してください"
    return P, nrm, info


def _icp(P, S, N, tree, R, t, it=30, trim=.9):
    """点（データ）→ 面（モデル）"""
    e = None
    for _ in range(it):
        q = (P - t) @ R                                                  # データをモデル座標へ
        d, i = tree.query(q)
        lim = np.quantile(d, trim)
        m = d <= max(lim, 1e-9)
        n = N[i[m]]
        r = ((q[m] - S[i[m]]) * n).sum(1)
        J = np.c_[np.cross(q[m], n), n]
        H = J.T @ J + 1e-6 * np.eye(6) * len(r)
        dx = np.linalg.solve(H, -J.T @ r)
        dR = Ro.from_rotvec(dx[:3]).as_matrix()
        # q' = dR q + dx = dR (P - t) R + dx → R' , t'
        R2 = R @ dR.T
        t = t - R2 @ dx[3:]
        R = R2
        e2 = float(np.sqrt((r ** 2).mean()))
        if e is not None and abs(e - e2) < 1e-5 * max(e, 1e-9):
            break
        e = e2
    q = (P - t) @ R
    d, i = tree.query(q)
    return R, t, d, i


def align(P, type_, values, progress=None):
    """モデルを点群に合わせる姿勢（点 = R·モデル + t）。主軸 24 通りから探す"""
    m = mesh_of(type_, values)
    S, N, _ = sample_surface(m, 30000)
    tr = cKDTree(S)
    rng = np.random.default_rng(0)
    Q = P[rng.choice(len(P), min(2500, len(P)), replace=False)]
    cm, cd = S.mean(0), P.mean(0)
    um, sm, vm = np.linalg.svd(S - cm, full_matrices=False)
    ud, sd, vd = np.linalg.svd(P - cd, full_matrices=False)
    A, B = vm.T * np.sign(np.linalg.det(vm)), vd.T * np.sign(np.linalg.det(vd))
    c = []
    ident = (S.min(0) + S.max(0)) / 2, (P.min(0) + P.max(0)) / 2
    cand = [(np.eye(3), ident[1] - ident[0]), (np.eye(3), np.zeros(3))] + [(B @ q @ A.T, None) for q in Ro.create_group("O").as_matrix()]
    # 回転体に近い形は主軸まわりの角度も振る
    ax = 0 if abs(sm[1] / sm[2] - 1) < abs(sm[0] / sm[1] - 1) else 2
    for a in np.arange(15, 90, 15):
        e = np.zeros(3)
        e[ax] = math.radians(a)
        cand += [(B @ q @ Ro.from_rotvec(e).as_matrix() @ A.T, None) for q in Ro.create_group("O").as_matrix()]
    for R, t in cand:
        t = cd - R @ cm if t is None else t
        d = tr.query((Q[:500] - t) @ R)[0]
        c.append((float(np.minimum(d, np.quantile(d, .9)).mean()), R, t))
    c.sort(key=lambda x: x[0])
    r = []
    for j, (_, R, t) in enumerate(c[:14]):
        R, t, d, _i = _icp(Q, S, N, tr, R, t, 25)
        r.append((float(np.sqrt((np.minimum(d, np.quantile(d, .9)) ** 2).mean())), R, t))
        if progress:
            progress((j + 1) / 14, "向きの候補を比べています")
    r.sort(key=lambda x: x[0])
    return r[0][1], r[0][2], r[0][0]


def fit(P, type_, values, keys, prior=None, pool=None, progress=None, R=None, t=None, noise=None, again=False):
    """姿勢と寸法を同時に最小二乗で合わせる"""
    say = progress or (lambda f, s: None)
    cls = REGISTRY[type_]
    v = cls.clean(values)
    PP = {p.key: p for p in cls.params}
    keys = [k for k in keys if PP[k].kind == "float"]
    prior = prior or {}
    if R is None:
        R, t, _ = align(P, type_, v, lambda f, s: say(.3 * f, s))
    rng = np.random.default_rng(1)
    Q = P[rng.choice(len(P), min(20000, len(P)), replace=False)]
    x0 = {k: prior.get(k, (v[k], None))[0] for k in keys}
    sx = {k: prior.get(k, (0, None))[1] or abs(v[k]) * .15 + 1 for k in keys}
    rms0 = None
    H = None
    lm = None
    n = 14
    diag = float(np.linalg.norm(np.ptp(mesh_of(type_, v)['v'], axis=0)))
    for it in range(n):
        if it in (0, 6) or lm is None:
            say(.32 + .04 * it, "寸法を変えた形状を作り、感度を求めています")
            lm = LinModel(type_, v, keys, pool)
            keys = lm.keys
            S, N = lm.S, lm.N
        elif keys:
            S, N, _ = sample_surface(fine_mesh(type_, v), 40000)
        tr = cKDTree(S)
        q = (Q - t) @ R
        d, i = tr.query(q)
        n_ = N[i]
        r = ((q - S[i]) * n_).sum(1)
        s = max(1.4826 * np.median(np.abs(r)), 1e-3)
        if rms0 is None:
            rms0 = float(np.sqrt(np.mean(np.minimum(np.abs(r), 4 * s) ** 2)))
        cut = max(4 * s, .11 * diag * .58 ** it)                          # 初めは広く、徐々に絞る（大きな寸法差を拾うため）
        w = np.where(np.abs(r) < cut, (1 - (r / cut) ** 2) ** 2, 0) * (d < 2 * cut + 3)
        J = np.c_[np.cross(q, n_), n_]
        if keys:
            D = lm.surf_disp(S[i])                                        # (k, n, 3)
            J = np.c_[J, -np.einsum("kna,na->nk", D, n_)]
        JW = J * w[:, None]
        sg = max(noise or s, 1e-3)
        H = JW.T @ J / sg ** 2
        g = -JW.T @ r / sg ** 2
        for j, k in enumerate(keys):
            H[6 + j, 6 + j] += 1 / sx[k] ** 2
            g[6 + j] += (x0[k] - v[k]) / sx[k] ** 2
        dx = np.linalg.solve(H + np.diag(np.diag(H) * 1e-6 + 1e-12), g)
        dR = Ro.from_rotvec(dx[:3]).as_matrix()
        R2 = R @ dR.T
        t = t - R2 @ dx[3:6]
        R = R2
        if keys:
            for sc in (1, .5, .25):
                try:
                    v2 = cls.clean({**v, **{k: float(np.clip(v[k] + sc * np.clip(a, -.15 * abs(v[k]) - 1, .15 * abs(v[k]) + 1), PP[k].lo, PP[k].hi)) for k, a in zip(keys, dx[6:])}})
                    fine_mesh(type_, v2)
                    v = v2
                    break
                except Exception:
                    continue
        say(.35 + .55 * (it + 1) / n, f"寸法を合わせています {it + 1}/{n}")
        if it > 8 and (not keys or np.abs(dx[6:] / np.array([abs(v[k]) + 1 for k in keys])).max() < 5e-5):
            break
    v00 = cls.clean(values)
    if keys and not again and max(abs(v[k] / v00[k] - 1) if v00[k] else 0 for k in keys) > .06:
        return {**fit(P, type_, v, keys, {k: (x0[k], sx[k]) for k in keys} if prior else None, pool, lambda f, s_: say(.5 + f / 2, "大きな寸法差があったため、もう一度合わせています"), R, t, noise, True), "rms0": rms0}
    C = np.linalg.pinv(H)
    out = {}
    for j, k in enumerate(keys):
        s_ = math.sqrt(max(C[6 + j, 6 + j], 0) * 25)                      # 点どうしの相関を見込んだ割増
        out[k] = dict(value=v[k], sigma=float(math.hypot(s_, 4e-4 * abs(v[k]) + .01)), info=float(max(0, 1 - C[6 + j, 6 + j] * 25 / sx[k] ** 2)))
    dv = deviation(P, type_, v, R, t)
    say(1, "完了")
    return dict(values=v, dims=out, R=R.tolist(), t=np.asarray(t).tolist(), rms0=rms0, **{k: dv[k] for k in ("rms", "p95", "max", "out")})


def deviation(P, type_, values, R, t):
    """点ごとの符号付き偏差（+ が外側）と、モデル頂点ごとの色付け用の値"""
    m = mesh_of(type_, values)
    S, N, _ = sample_surface(fine_mesh(type_, values), 80000)
    q = (P - np.asarray(t)) @ np.asarray(R)
    _, i = cKDTree(S).query(q)
    r = ((q - S[i]) * N[i]).sum(1)
    d, j = cKDTree(q).query(m["v"].astype(float), k=16)                        # 測定ノイズをならす
    lim = np.median(cKDTree(q).query(q[:3000], k=2)[0][:, 1]) * 8 + 1
    w = d <= np.maximum(d[:, :1] * 2.5, lim)                                               # 離れた面の点は混ぜない
    vv = (r[j] * w).sum(1) / np.maximum(w.sum(1), 1)
    vv[d[:, 0] > lim] = np.nan
    a = np.abs(r)
    far = a > max(8 * 1.4826 * np.median(a), np.linalg.norm(np.ptp(m["v"], axis=0)) * .03)      # モデルに属さない点（背景・治具）
    k = ~far
    return dict(r=r, vert=vv, q=q, rms=float(np.sqrt((r[k] ** 2).mean())), p95=float(np.quantile(a[k], .95)), max=float(a[k].max()), out=float(far.mean()))
