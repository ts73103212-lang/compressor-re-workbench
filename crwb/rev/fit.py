"""写真の再検出: 3D モデルを写真に投影し、輪郭のずれから撮影姿勢と寸法を同時に逆算する"""
from __future__ import annotations
import math
import cv2
import numpy as np
from ..core import REGISTRY
from ..geom import feature_edges, fine_mesh
from ..render import depth, intrinsics, project
from . import lens
from .linmodel import LinModel


def rodr(r):
    return cv2.Rodrigues(np.asarray(r, float))[0]


class Photo:
    """照合用に縮小した写真とこう配画像。pose は (rvec, tvec)、f は元画像の画素単位。
    d はレンズのゆがみの補正係数 k1（lens.py）。こう配画像はゆがみを直してから作るので、照合の計算はゆがみの無い写真と同じになる"""

    def __init__(s, img, f, rvec, tvec, f_sigma=.03, max_px=1400, mask=None, k=None):
        h, w = img.shape[:2]
        s.k = min(1.0, max_px / max(h, w))
        s.W, s.H = w, h
        im = cv2.resize(img, None, fx=s.k, fy=s.k, interpolation=cv2.INTER_AREA) if s.k < 1 else img
        s.h, s.w = im.shape[:2]
        s.lab = cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype("f4"), (0, 0), 1.1)
        s.ds = 1e-9                                                      # k1 の事前の σ（ほぼ 0 = 動かさない）
        s.set_lens(k[0] if k else 0.0)
        s.f, s.fs = f * s.k, f_sigma
        s.r, s.t = np.asarray(rvec, float).ravel().copy(), np.asarray(tvec, float).ravel().copy()

    def set_lens(s, d):
        """ゆがみの補正係数を変えて、こう配画像を作り直す"""
        s.d, lab = float(d), s.lab
        if s.d:
            y, x = np.mgrid[0:s.h, 0:s.w]
            m = lens.redo(np.stack([x + .5, y + .5], -1), (s.d, 0), s.w, s.h) - .5
            lab = cv2.remap(lab, np.nan_to_num(m, nan=-1).astype("f4"), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        gx = np.stack([cv2.Scharr(lab[..., c], cv2.CV_32F, 1, 0) / 32 for c in range(3)], -1)
        gy = np.stack([cv2.Scharr(lab[..., c], cv2.CV_32F, 0, 1) / 32 for c in range(3)], -1)
        c = (gx ** 2 + gy ** 2).argmax(-1)[..., None]                        # 3 成分のうち最も変化の大きいもの
        s.gx, s.gy = np.take_along_axis(gx, c, -1)[..., 0], np.take_along_axis(gy, c, -1)[..., 0]
        g = np.hypot(s.gx, s.gy)
        s.thr = max(float(np.percentile(g, 70)), 1.0)

    def K(s, f=None):
        K = intrinsics(f or s.f, s.w, s.h)
        return K

    def pose_full(s):
        """元画像の座標系での姿勢と焦点距離"""
        return dict(rvec=s.r.tolist(), tvec=s.t.tolist(), f=float(s.f / s.k), w=s.W, h=s.H, k=[s.d, 0.0] if s.d else None)


def samples(ph, mesh, edge, step=3.0):
    """写真に写るはずの輪郭点。戻り: 3D 点, 画像位置, 画像法線, 稜線か(True)外形線か(False)"""
    R, t, K = rodr(ph.r), ph.t, ph.K()
    V, T = mesh["v"].astype(float), mesh["t"]
    zb, tid = depth(V, T, K, R, t, ph.w, ph.h)
    m = tid >= 0
    if m.sum() < 200:
        return None
    # 外形線（遮蔽輪郭）
    cs, _ = cv2.findContours(m.astype("u1"), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    P, X, N, F = [], [], [], []
    for c in cs:
        c = c[:, 0].astype(float)
        if len(c) < 20:
            continue
        n = len(c)
        k = 4
        sm = sum(np.roll(c, j, 0) for j in range(-2, 3)) / 5
        tg = np.roll(sm, -k, 0) - np.roll(sm, k, 0)
        L = np.linalg.norm(tg, axis=1)
        idx = np.arange(0, n, int(step))
        idx = idx[L[idx] > 1]
        q = sm[idx]
        in_ = (c[idx, 0] > 3) & (c[idx, 0] < ph.w - 4) & (c[idx, 1] > 3) & (c[idx, 1] < ph.h - 4)
        idx, q = idx[in_], q[in_]
        if not len(idx):
            continue
        nn = np.c_[tg[idx, 1], -tg[idx, 0]] / L[idx, None]
        px = c[idx].astype(int)
        z = zb[px[:, 1], px[:, 0]]
        ok = np.isfinite(z)
        idx, q, nn, z, px = idx[ok], q[ok], nn[ok], z[ok], px[ok]
        # 輪郭画素は物体の内側にあるため、外側へ半画素ずらして境界に合わせる
        out = np.array([m[min(max(int(round(a + b * 2)), 0), ph.h - 1), min(max(int(round(c_ + d * 2)), 0), ph.w - 1)] for (c_, a), (d, b) in zip(q, nn)])
        nn = np.where(out[:, None], -nn, nn)
        x = q + .5 + nn * .41
        cam = np.c_[(x[:, 0] - K[0, 2]) / K[0, 0] * z, (x[:, 1] - K[1, 2]) / K[1, 1] * z, z]
        P.append((cam - t) @ R)
        X.append(x)
        N.append(nn)
        F.append(np.zeros(len(x), bool))
    # 稜線
    E, D = edge["p"].astype(float), edge["t"].astype(float)
    uv, z = project(E, K, R, t)
    vis = (z > 1) & (uv[:, 0] > 4) & (uv[:, 0] < ph.w - 5) & (uv[:, 1] > 4) & (uv[:, 1] < ph.h - 5)
    ei = np.nonzero(vis)[0]
    if len(ei):
        px = uv[ei].astype(int)
        z9 = np.full(len(ei), 0.0)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                q = zb[px[:, 1] + dy, px[:, 0] + dx]
                z9 = np.maximum(z9, np.where(np.isfinite(q), q, 0))
        diag = np.linalg.norm(np.ptp(V, axis=0))
        ei = ei[z[ei] <= z9 + diag * .0025]
        c = E[ei] @ R.T + t
        d = D[ei] @ R.T
        tg = np.c_[d[:, 0] * c[:, 2] - c[:, 0] * d[:, 2], d[:, 1] * c[:, 2] - c[:, 1] * d[:, 2]]
        L = np.linalg.norm(tg, axis=1)
        ok = L / c[:, 2] > .12                                             # 視線とほぼ平行な稜線は使わない
        ei, tg, L = ei[ok], tg[ok], L[ok]
        # 画像上で間引き
        cell = (uv[ei] / step).astype(int)
        _, u = np.unique(cell[:, 0] * 100003 + cell[:, 1], return_index=True)
        ei, tg, L = ei[u], tg[u], L[u]
        P.append(E[ei])
        X.append(uv[ei])
        N.append(np.c_[tg[:, 1], -tg[:, 0]] / L[:, None])
        F.append(np.ones(len(ei), bool))
    if not P:
        return None
    return np.vstack(P), np.vstack(X), np.vstack(N), np.concatenate(F)


def search(ph, X, N, w):
    """法線方向 ±w 画素で最も強い輪郭を探す。戻り: ずれ[px], 強さ, 有効"""
    s = np.arange(-w, w + .01, .5 if w < 9 else 1.0)
    mx = (X[:, None, 0] + s * N[:, None, 0] - .5).astype("f4")
    my = (X[:, None, 1] + s * N[:, None, 1] - .5).astype("f4")
    g = np.abs(cv2.remap(ph.gx, mx, my, cv2.INTER_LINEAR, borderValue=0) * N[:, None, 0].astype("f4") + cv2.remap(ph.gy, mx, my, cv2.INTER_LINEAR, borderValue=0) * N[:, None, 1].astype("f4"))
    pr = g * np.exp(-.5 * (s / (.55 * w)) ** 2)
    i = pr.argmax(1)
    r = np.arange(len(X))
    j = np.clip(i, 1, len(s) - 2)
    a, b, c = g[r, j - 1], g[r, j], g[r, j + 1]
    den = a - 2 * b + c
    off = np.where(np.abs(den) > 1e-9, .5 * (a - c) / np.where(np.abs(den) > 1e-9, den, 1), 0)
    ds = s[1] - s[0]
    e = s[j] + np.clip(off, -1, 1) * ds
    st = g[r, i]
    return e, st, (st > ph.thr * 1.5) & (np.abs(s[i]) < w - ds * .5)


def match_rate(ph, mesh, edge, w=6, tol=2.0):
    """輪郭一致率: 投影した輪郭点のうち、写真の輪郭が tol 画素以内にある割合"""
    q = samples(ph, mesh, edge)
    if q is None:
        return 0.0
    e, st, ok = search(ph, q[1], q[2], w)
    return float((ok & (np.abs(e) < tol)).mean())


def _jac(ph, P, N):
    """姿勢 6 + log f + ゆがみ k1 の画像法線方向ヤコビアンと、3D 変位→画素の係数(n,3)"""
    R = rodr(ph.r)
    c = P @ R.T
    p = c + ph.t
    z = p[:, 2]
    f = ph.f
    A = np.c_[N[:, 0] * f / z, N[:, 1] * f / z, -f * (N[:, 0] * p[:, 0] + N[:, 1] * p[:, 1]) / z ** 2]     # d(px)/d(カメラ座標)
    Jw = np.cross(c, A)                                                  # 左から微小回転
    Jf = f * (N[:, 0] * p[:, 0] + N[:, 1] * p[:, 1]) / z
    q = p[:, :2] / z[:, None] * f
    return np.c_[Jw, A, Jf, -(q * N).sum(1) * (q ** 2).sum(1) / ((ph.w ** 2 + ph.h ** 2) / 4)], A @ R


def _apply_pose(ph, d):
    ph.r = cv2.Rodrigues(rodr(d[:3]) @ rodr(ph.r))[0].ravel()
    ph.t = ph.t * 1.0
    # 回転は物体原点まわり（t は回転しない）
    ph.t += d[3:6]
    ph.f *= math.exp(max(-.2, min(.2, d[6])))
    if abs(d[7]) * math.hypot(ph.w, ph.h) / 2 > .02:                     # 画面の隅で 0.02 画素より小さい変化は無視
        ph.set_lens(np.clip(ph.d + d[7], -lens.KMAX, lens.KMAX))


def _solve(photos, geo, keys, x, x0, sx, lm, w, sig, fix_f, f0):
    """全写真をまとめて 1 回分の Gauss-Newton。戻り: 姿勢更新, 寸法更新, H, 残差統計"""
    mesh, edge = geo
    nk = len(keys)
    nv = 8 * len(photos) + nk
    H, g = np.zeros((nv, nv)), np.zeros(nv)
    res_all = []
    for i, ph in enumerate(photos):
        q = samples(ph, mesh, edge, 3.0)
        if q is None:
            raise ValueError("モデルが写真の外に出ました。姿勢合わせをやり直してください")
        P, X, N, F = q
        e, st, ok = search(ph, X, N, w)
        if ok.sum() < 25:
            raise ValueError("写真の輪郭とモデルが対応しません。姿勢合わせをやり直してください")
        P, N, F, e, st = P[ok], N[ok], F[ok], e[ok], st[ok]
        J, A = _jac(ph, P, N)
        if nk:
            D = np.zeros((nk, len(P), 3))
            F = F | (lm.tE.query(P)[0] < lm.near)                        # 稜線上にある外形線は稜線として動かす
            if F.any():
                D[:, F] = lm.edge_disp(P[F])
            if (~F).any():
                D[:, ~F] = lm.surf_disp(P[~F])
            J = np.c_[J, np.einsum("na,kna->nk", A, D)]
        c = max(2.5 * 1.4826 * np.median(np.abs(e)), 1.2)
        W = np.where(np.abs(e) < c * 2, (1 - (e / (2 * c)) ** 2) ** 2, 0) * np.minimum(st / (ph.thr * 4), 1)
        ix = np.r_[np.arange(8 * i, 8 * i + 8), np.arange(8 * len(photos), nv)]
        JW = J * W[:, None]
        H[np.ix_(ix, ix)] += JW.T @ J / sig ** 2
        g[ix] += JW.T @ e / sig ** 2
        H[8 * i + 7, 8 * i + 7] += 1 / ph.ds ** 2
        g[8 * i + 7] -= ph.d / ph.ds ** 2 if ph.ds > 1e-6 else 0
        k = 8 * i + 6
        sf = 1e-6 if fix_f else ph.fs
        H[k, k] += 1 / sf ** 2
        g[k] += -math.log(ph.f / f0[i]) / sf ** 2
        res_all.append((e[W > .1], W[W > .1], len(ok), int(ok.sum())))
    for j in range(nk):
        k = 8 * len(photos) + j
        H[k, k] += 1 / sx[j] ** 2
        g[k] += (x0[j] - x[j]) / sx[j] ** 2
    lam = np.diag(H) * 1e-4 + 1e-12
    d = np.linalg.solve(H + np.diag(lam), g)
    return d, H, res_all


def refine(type_, values, photos, keys=(), prior=None, pool=None, progress=None, iters=4, windows=(28, 18, 12, 8, 6), fix_f=False, ints=(), lens_=True):
    """photos: [Photo]。keys: 逆算する寸法。prior: {key: (値, σ)}。lens_: レンズのゆがみも推定し、誤差に対して十分大きければ補正する。
    戻り: 寸法と σ、姿勢、一致率、ゆがみの扱い"""
    say = progress or (lambda f, s: None)
    cls = REGISTRY[type_]
    full = cls.clean(values)
    v = cls.clean(cls.solver_values(full))                               # リブ・弁ふたなどの作り込みは仮定の形。細かい縁が寸法と一緒に動き、写真の隣の縁を取り違えるので、照合に使わない
    PP = {p.key: p for p in cls.params}
    keys = [k for k in keys if PP[k].kind == "float"]
    prior = prior or {}
    geo = lambda q: (fine_mesh(type_, q), feature_edges(type_, q))
    G = geo(v)
    f0 = [p.f for p in photos]
    before = [match_rate(p, *G) for p in photos]
    say(.05, "撮影姿勢を合わせています")
    big = max(max(p.w, p.h) for p in photos)
    for w in windows:
        w = w * big / 1400
        for _ in range(iters):
            d, H, R = _solve(photos, G, [], [], [], [], None, max(w, 4), 1.0, fix_f, f0)
            for i, p in enumerate(photos):
                _apply_pose(p, d[8 * i:8 * i + 8])
    pose_only = [match_rate(p, *G) for p in photos]
    say(.25, "整数・選択寸法を照合しています")
    chosen = {}
    for k in ints:                                                       # 整数寸法は候補を総当たり
        p = PP[k]
        opts = list(p.choices) if p.kind == "choice" else [n for n in range(int(v[k]) - 3, int(v[k]) + 4) if p.lo <= n <= p.hi]
        if p.kind == "choice" and all(isinstance(c, (int, float)) for c in opts):
            c0 = opts.index(v[k])
            opts = opts[max(0, c0 - 2):c0 + 3]
        sc = []
        if pool:                                                         # 形状を並列で作ってディスクに置く
            from .linmodel import _geo
            jb = []
            for o in opts:
                try:
                    jb.append(pool.submit(_geo, (type_, cls.clean({**v, k: o}), True)))
                except ValueError:
                    pass
            [j.result() for j in jb]
        for o in opts:
            try:
                q = cls.clean({**v, k: o})
                g_ = geo(q)
                sc.append((float(np.mean([match_rate(f, *g_, w=5, tol=1.6) for f in photos])), o))
            except Exception:
                pass
        if sc:
            sc.sort(key=lambda t: -t[0])
            gap = sc[0][0] - (sc[1][0] if len(sc) > 1 else 0)
            chosen[k] = dict(value=sc[0][1], score=sc[0][0], gap=gap, sure=gap > .02, table=[dict(v=o, s=s_) for s_, o in sorted(sc, key=lambda t: str(t[1]).zfill(8))])
            if gap > .004:
                v = cls.clean({**v, k: sc[0][1]})
                G = geo(v)
    out, st = {}, None
    if keys:
        x = np.array([v[k] for k in keys], float)
        x0 = np.array([prior.get(k, (v[k], 0))[0] for k in keys], float)
        sx = np.array([max(prior.get(k, (0, abs(v[k]) * .12 + .5))[1], 1e-6) for k in keys], float)
        lm = None
        R = None
        n = 7
        for it in range(n):
            if it in (0, 3):                                             # 寸法感度は途中で 1 回作り直す
                say(.3 + .45 * it / n, "寸法を変えた形状を作り、感度を求めています")
                lm = LinModel(type_, v, keys, pool)
                if len(lm.keys) != len(keys):
                    keys = lm.keys
                    x = np.array([v[k] for k in keys], float)
                    x0 = np.array([prior.get(k, (v[k], 0))[0] for k in keys], float)
                    sx = np.array([max(prior.get(k, (0, abs(v[k]) * .12 + .5))[1], 1e-6) for k in keys], float)
            w = max([14, 10, 8, 7, 6, 5, 5][it] * big / 1400, 4)
            sig = max(1.0, 1.0)
            for _ in range(2 if it < n - 1 else 3):
                d, H, R = _solve(photos, G, keys, x, x0, sx, lm, w, sig, fix_f, f0)
                if _ == 0:
                    dx = d[8 * len(photos):]
                    for i, p in enumerate(photos):
                        _apply_pose(p, d[8 * i:8 * i + 8])
                    nx = x + np.clip(dx, -.12 * np.abs(x) - 1, .12 * np.abs(x) + 1)
                    ok = False
                    for sc in (1, .5, .25):
                        try:
                            q = cls.clean({**v, **{k: float(min(max(a, PP[k].lo), PP[k].hi)) for k, a in zip(keys, x + (nx - x) * sc)}})
                            G2 = geo(q)
                            ok = True
                            break
                        except Exception:
                            continue
                    if ok:
                        v, G = q, G2
                        x = np.array([v[k] for k in keys], float)
                else:                                                    # 姿勢だけ追従
                    d, _, _ = _solve(photos, G, [], [], [], [], None, w, sig, fix_f, f0)
                    for i, p in enumerate(photos):
                        _apply_pose(p, d[8 * i:8 * i + 8])
            say(.3 + .6 * (it + 1) / n, f"寸法を逆算しています {it + 1}/{n}")
        st = dict(v=v, G=G, x=x)
    ln = _lens(type_, photos, st or dict(v=v, G=G, x=None), keys if st else [], (x0, sx, lm) if st else ([], [], None), geo, cls, PP, big, fix_f, f0, min(match_rate(p, *G) for p in photos)) if lens_ else [dict(state="off", why="補正しない設定です")] * len(photos)
    if st:
        v, G, x = st["v"], st["G"], st["x"]
        d, H, R = _solve(photos, G, keys, x, x0, sx, lm, 5 * max(big / 1400, .8), 1.0, fix_f, f0)
        C, nP = _cov(photos, H, R, sx, fix_f), 8 * len(photos)
        sg = np.sqrt(np.maximum(np.diag(C)[nP:], 0))
        for j, k in enumerate(keys):
            s_ = math.hypot(sg[j], .0025 * abs(x[j]))
            out[k] = dict(value=float(x[j]), sigma=float(s_), prior=float(x0[j]), prior_sigma=float(sx[j]), info=float(max(0.0, 1 - (sg[j] / sx[j]) ** 2)))
    after = [match_rate(p, *G) for p in photos]
    say(1, "完了")
    if "ext" in full:
        v = {**v, "ext": full["ext"]}
    return dict(values=v, dims=out, ints=chosen, photos=[p.pose_full() | dict(lens=z) for p, z in zip(photos, ln)], rate=dict(before=before, pose=pose_only, after=after))


def _cov(photos, H, R, sx, fix_f):
    """残差の大きさと、隣り合う輪郭点の相関（約 5 点分）を見込んだ共分散"""
    rms = math.sqrt(sum((w_ * e ** 2).sum() for e, w_, *_ in R) / max(sum(w_.sum() for _, w_, *_ in R), 1))
    s2 = max(rms, .25) ** 2 * 5
    pri = np.zeros(len(H))
    pri[8 * len(photos):] = 1 / np.square(sx)
    for i, p in enumerate(photos):
        pri[8 * i + 6] = 1 / (1e-6 if fix_f else p.fs) ** 2
        pri[8 * i + 7] = 1 / p.ds ** 2
    return np.linalg.pinv((H - np.diag(pri)) / s2 + np.diag(pri))


def _lens(type_, photos, st, keys, pr, geo, cls, PP, big, fix_f, f0, rate):
    """レンズのゆがみ k1 を、姿勢・寸法と一緒に解き直す。どの写真でも誤差の範囲なら、元の解のまま変えない。
    写真ごとの扱い（state と理由）を返し、採用した時は st の寸法と写真の姿勢を更新する"""
    x0, sx, lm = pr
    keep = [(p.r.copy(), p.t.copy(), p.f, p.d) for p in photos]
    s0 = dict(st)
    given = [p.d for p in photos]

    def step(w):
        d, H, R = _solve(photos, st["G"], keys, st["x"] if keys else [], x0, sx, lm, w, 1.0, fix_f, f0)
        for i, p in enumerate(photos):
            _apply_pose(p, d[8 * i:8 * i + 8])
        if keys:
            y = st["x"] + np.clip(d[8 * len(photos):], -.03 * np.abs(st["x"]) - 1, .03 * np.abs(st["x"]) + 1)
            q = cls.clean({**st["v"], **{k: float(min(max(a, PP[k].lo), PP[k].hi)) for k, a in zip(keys, y)}})
            st.update(v=q, G=geo(q), x=np.array([q[k] for k in keys], float))
        return H, R

    def back():
        for p, (r, t, f, d) in zip(photos, keep):
            p.r, p.t, p.f, p.ds = r, t, f, 1e-9
            if p.d != d:
                p.set_lens(d)
        st.clear()
        st.update(s0)
    if rate < .35:
        return [dict(state="few", why="写真と輪郭が十分に合っていないため、ゆがみは調べていません")] * len(photos)
    use = set(range(len(photos)))
    c = [math.hypot(p.W, p.H) for p in photos]

    def none(i, a, b):
        o = dict(k1=a, s=b, px=a * c[i] / 2, spx=b * c[i], own=[a, b])
        if given[i]:
            return o | dict(state="shared", k1=given[i], px=given[i] * c[i] / 2)
        return o | (dict(state="none", why=f"ゆがみは誤差の範囲です（隅で {o['px']:+.0f} ± {o['spx']:.0f} 画素）") if b < .03 else dict(state="few", why=f"部品が画面の中央だけに写っているため、ゆがみの大きさが決まりません（隅で ±{o['spx']:.0f} 画素）"))
    try:                                                                 # まず今の解のまわりで 1 回だけ見積もり、明らかに無い時は時間をかけない
        for p in photos:
            p.ds = .1
        d, H, R = _solve(photos, st["G"], keys, st["x"] if keys else [], x0, sx, lm, 5 * max(big / 1400, .8), 1.0, fix_f, f0)
        C = _cov(photos, H, R, sx, fix_f)
        e = [(given[i] + float(d[8 * i + 7]), math.hypot(math.sqrt(max(C[8 * i + 7, 8 * i + 7], 0)), .002)) for i in range(len(photos))]
        back()
        if all(abs(a - g) < 2 * b for (a, b), g in zip(e, given)):
            return [none(i, *q) for i, q in enumerate(e)]
        while True:
            for i, p in enumerate(photos):
                p.ds = .1 if i in use else 1e-9
            for w in (12, 9, 7, 6, 5, 5):
                H, R = step(max(w * big / 1400, 4))
            H, R = step(5 * max(big / 1400, .8))
            C = _cov(photos, H, R, sx, fix_f)
            s = [math.hypot(math.sqrt(max(C[8 * i + 7, 8 * i + 7], 0)), .002) for i in range(len(photos))]     # 0.002: 形の簡略化などの系統誤差
            now = [p.d for p in photos]
            ok = {i for i in use if abs(now[i]) > 3.5 * s[i] and s[i] < .03}
            if ok == use or not ok:
                break
            back()                                                       # ゆがみの決まる写真だけに絞って解き直す
            use, first = ok, (now, s) if use == set(range(len(photos))) else first
    except (ValueError, np.linalg.LinAlgError):
        back()
        return [dict(state="few", why="ゆがみを含めた計算がまとまりませんでした")] * len(photos)
    full = len(use) == len(photos)
    n0, s1 = (now, s) if full else first
    if not ok:
        back()
    out = []
    for i, p in enumerate(photos):
        p.ds = 1e-9
        out.append(dict(state="fit", k1=now[i], s=s[i], px=now[i] * c[i] / 2, spx=s[i] * c[i], own=[now[i], s[i]]) if i in ok else none(i, n0[i], s1[i]))
    return out


def pnp(P3, P2, w, h, f=None):
    """対応点から撮影姿勢。f が無ければ画角を走査して再投影誤差が最小のものを選ぶ"""
    P3, P2 = np.asarray(P3, float).reshape(-1, 3), np.asarray(P2, float).reshape(-1, 2)
    if len(P3) < 4:
        raise ValueError("対応点は 4 点以上必要です（6 点以上を推奨）")
    c = P3 - P3.mean(0)
    if np.linalg.svd(c)[1][1] < 1e-6 * max(np.linalg.svd(c)[1][0], 1e-9):
        raise ValueError("対応点が一直線に並んでいます。離れた位置の点を加えてください")
    fs = [f] if f else [max(w, h) * q for q in (.6, .7, .8, .9, 1, 1.15, 1.3, 1.5, 1.8, 2.2, 2.8)]
    best = None
    for q in fs:
        K = intrinsics(q, w, h)
        for fl in ((cv2.SOLVEPNP_SQPNP,) if len(P3) != 4 else (cv2.SOLVEPNP_AP3P, cv2.SOLVEPNP_SQPNP)):
            try:
                ok, r, t = cv2.solvePnP(P3, P2, K, None, flags=fl)
                if not ok:
                    continue
                r, t = cv2.solvePnPRefineLM(P3, P2, K, None, r, t)
            except cv2.error:
                continue
            if (P3 @ rodr(r).T + t.ravel())[:, 2].min() <= 0:
                continue
            e = np.linalg.norm(cv2.projectPoints(P3, r, t, K, None)[0][:, 0] - P2, axis=1)
            s = float(np.sqrt((e ** 2).mean()))
            if best is None or s < best["rms"]:
                best = dict(rms=s, rvec=r.ravel().tolist(), tvec=t.ravel().tolist(), f=float(q), err=e.tolist(), guessed=not f)
    if best is None:
        raise ValueError("姿勢を計算できませんでした。対応点の組合せを確認してください")
    return best
