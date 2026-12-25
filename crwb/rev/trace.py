"""写真から配管・チューブ・ケーブルの経路と、弁・計器の取付位置を 3D に復元する。

経路の折れ点の座標を未知数とし、「X だけ動く区間なら Y と Z は両端で同じ」という形で未知数を減らして、
写真で指した位置・既知の始点と終点・撮影姿勢をまとめて最小二乗で解く。1 枚でも複数枚でも同じ式になり、
終点が分かっていれば閉合差は自然に配分され、解の共分散から位置の不確かさが出る。
保存・検査・組立への反映は unitphoto.py、画面は web/js/route.js。画像から太さを自動で測る機能は無い（管の両縁の 2 点を指定する od_from_edges だけ）。
座標はユニット座標 [mm]、画像は左上原点の画素。レンズのゆがみ（lens.py）は、入口（solve・hit・on_plane・on_line・od_from_edges）で
写真の画素をゆがみの無い画素に直し、出口（outline・unit_edges）で写真の画素に戻す。間の計算と Cam の px・ray・jac はゆがみの無い画素で行う"""
from __future__ import annotations
import functools, itertools, math
import cv2
import numpy as np
from ..core import REGISTRY
from ..parts import unit as _parts  # noqa: F401 別プロセスでも部品を登録する
from ..parts.piping import CLS
from ..render import depth, intrinsics, project
from ..standards import FLANGE, PIPE, flange
from . import lens
from .fit import rodr

AX = "xyz"
E3 = np.eye(3)
FREE = ("x", "y", "z", "xy", "yz", "zx", "xyz")                          # 区間で変わる座標。1 文字=軸平行、2 文字=その面内、3 文字=制約なし
PATH = ("line", "tubing", "cable")
JA = dict(x="X", y="Y", z="Z", xy="水平面内", yz="YZ 面内", zx="ZX 面内", xyz="自由")


def _lm(fn, up, x, n=40):
    """最小二乗。fn(x) は (残差, ヤコビアン)、up(x, d) は更新"""
    r, J = fn(x)
    c, lam = r @ r, 1e-3
    for _ in range(n):
        H, g = J.T @ J, J.T @ r
        for _ in range(9):
            try:
                y = up(x, -np.linalg.solve(H + np.diag(lam * np.diag(H) + 1e-12), g))
                r2, J2 = fn(y)
            except np.linalg.LinAlgError:
                r2 = np.array([np.inf])
            if np.isfinite(r2).all() and r2 @ r2 < c:
                break
            lam *= 7
        else:
            break
        dc = c - r2 @ r2
        x, r, J, c, lam = y, r2, J2, r2 @ r2, lam * .15
        if dc < 1e-8 * c + 1e-12:
            break
    return x, r, J


class Cam:
    """撮影姿勢。cov は (左からの微小回転 3, 並進 3, log f, ゆがみ k1) の共分散（k1 の無い 7 個も可）。
    k はゆがみの補正係数、dk は「k で直した画素」から見た k1 の誤差（誤差の伝わり方の計算だけに使う）"""

    def __init__(s, rvec, tvec, f, w, h, cov=None, k=None, dk=0.0):
        s.r, s.t, s.f, s.w, s.h = np.asarray(rvec, float).ravel(), np.asarray(tvec, float).ravel(), float(f), w, h
        s.R = rodr(s.r)
        s.K = intrinsics(s.f, w, h)
        s.C = -s.R.T @ s.t
        s.k, s.dk = tuple(k or (0.0, 0.0)), dk
        s.cov = None if cov is None else np.asarray(cov, float)
        if s.cov is not None and len(s.cov) == 7:
            s.cov = np.pad(s.cov, (0, 1))
            s.cov[7, 7] = 1e-14

    @classmethod
    def of(cls, q):
        """保存してある写真の情報から作る"""
        o = q["pose"]
        return cls(o["rvec"], o["tvec"], o["f"], q["w"], q["h"], o.get("cov"), o.get("k"))

    def und(s, p):
        """写真の画素 → ゆがみの無い画素"""
        return lens.undo(p, s.k, s.w, s.h)

    def raw(s, u):
        """ゆがみの無い画素 → 写真の画素"""
        return lens.redo(u, s.k, s.w, s.h)

    def px(s, P):
        q, z = project(np.atleast_2d(np.asarray(P, float)), s.K, s.R, s.t)
        if s.dk:
            r, d = lens.rho2(q, s.w, s.h)
            q = q - d * r * s.dk
        return q, z

    def ray(s, p):
        """ゆがみの無い画像の点を通る視線の向き（単位ベクトル）"""
        if s.dk:
            r, d = lens.rho2(p, s.w, s.h)
            p = p + d * r * s.dk
        d = s.R.T @ np.array([(p[0] - s.w / 2) / s.f, (p[1] - s.h / 2) / s.f, 1.0])
        return d / np.linalg.norm(d)

    def moved(s, d):
        """姿勢を d だけ動かした写真"""
        return Cam(cv2.Rodrigues(rodr(d[:3]) @ s.R)[0], s.t + d[3:6], s.f * math.exp(d[6]), s.w, s.h, None, s.k, s.dk + (d[7] if len(d) > 7 else 0))

    def jac(s, P):
        """画像位置と、点の座標(2,3)・姿勢とゆがみ(2,8) に対する微分"""
        q = s.R @ P
        x, y, z = q + s.t
        if z < 1:
            return None
        A = np.array([[s.f / z, 0, -s.f * x / z ** 2], [0, s.f / z, -s.f * y / z ** 2]])
        u = np.array([s.f * x / z, s.f * y / z])
        g = -u * (u @ u) / ((s.w ** 2 + s.h ** 2) / 4)
        return u + g * s.dk + (s.w / 2, s.h / 2), A @ s.R, np.c_[np.cross(q, A), A, u, g]


# ---------------- ユニット全体の写真の姿勢 ----------------
def _pose_fn(P3, P2, L, w, h, f0, sf, spx, sk=None, B=()):
    """sk: ゆがみ k1 の事前の σ（None なら P2・L はゆがみを直した画素とみなし、k1 を解かない）。B: まっすぐなはずの縁の点列"""
    def fn(x):
        R, t, lf = x[:3]
        k1 = x[3] if sk else 0.0
        c = Cam(cv2.Rodrigues(R)[0], t, math.exp(lf), w, h)
        u = lambda q, k=k1: lens.undo(q, (k, 0), w, h)
        r, J = [], []
        for p, q in zip(P3, P2):
            o = c.jac(p)
            if o is None:
                return np.array([np.inf]), None
            r += list((o[0] - u(q)) / spx)
            j = o[2][:, :7]
            if sk:
                z, d = lens.rho2(q, w, h)
                j = np.c_[j, -d * z]
            J += list(j / spx)
        for k, a, b in L:                                                # 軸に平行な縁: 消失点の方向と縁の向きを合わせる
            g = lambda c_, e=0.0: _vline(c_, k, u(a, k1 + e), u(b, k1 + e)) / spx
            r.append(g(c))
            J.append([(g(c.moved(np.eye(7)[i] * e)) - r[-1]) / e for i, e in enumerate((1e-6,) * 3 + (0,) * 3 + (1e-6,)) if e][:3] + [0, 0, 0] + [(g(c.moved(np.eye(7)[6] * 1e-6)) - r[-1]) / 1e-6] + ([(g(c, 1e-6) - r[-1]) / 1e-6] if sk else []))
        if sk:
            for q in B:
                e = _bow(u(q)) / spx
                r += list(e)
                J += [[0] * 7 + [v] for v in (_bow(u(q, k1 + 1e-6)) / spx - e) / 1e-6]
            r.append(k1 / sk)
            J.append([0] * 7 + [1 / sk])
        r.append((lf - math.log(f0)) / sf)
        J.append([0] * 6 + [1 / sf] + [0] * bool(sk))
        return np.array(r), np.array(J, float)
    return fn


def _bow(q):
    """点列の、当てはめた直線からのずれ [px]"""
    d = q - q.mean(0)
    n = np.linalg.svd(d, full_matrices=False)[2][1]
    return d @ (n if n[np.abs(n).argmax()] > 0 else -n)


def _vline(c, k, a, b):
    """縁 a-b と、その中点から軸 k の消失点へ向かう線とのずれ [px]（端点で測る）"""
    v = c.K @ c.R[:, k]
    m = (a + b) / 2
    d = v[:2] - v[2] * m
    return (d[0] * (b[1] - m[1]) - d[1] * (b[0] - m[0])) / max(np.linalg.norm(d), 1e-9)


def _up(x, d):
    return (rodr(d[:3]) @ x[0], x[1] + d[3:6], x[2] + float(np.clip(d[6], -.4, .4))) + ((float(np.clip(x[3] + d[7], -lens.KMAX, lens.KMAX)),) if len(x) > 3 else ())


def pose(P3, P2, w, h, f=None, lines=(), spx=1.5, bows=(), k=None, sk=0.0):
    """対応点（4 点以上）または 対応点 2 点以上＋機械の軸に平行な縁 3 本以上 から、姿勢と焦点距離、できればレンズのゆがみを求める。
    lines: [(軸 0/1/2, a, b)]。ほかと合わない対応点は外して解き、inl に残す。f は分かっている時だけ渡す。
    bows: まっすぐなはずの縁の点列（3 点以上ずつ。ゆがみだけに効く）。k: ゆがみの補正係数を外から与える時（sk はその σ）。
    戻りの lens に、ゆがみをどう扱ったかを残す"""
    P3, P2 = np.asarray(P3, float).reshape(-1, 3), np.asarray(P2, float).reshape(-1, 2)
    L = [(int(a), np.asarray(b, float), np.asarray(c, float)) for a, b, c in lines]
    B = [np.asarray(q, float).reshape(-1, 2) for q in bows]
    B = [q for q in B if len(q) > 2]
    if k is not None:
        u = lambda q: lens.undo(q, k, w, h)
        r = _pose(P3, u(P2), [(a, u(b), u(c)) for a, b, c in L], w, h, f, spx)
        if not lens.none(k):
            C = np.pad(np.array(r["cov"]), (0, 1))
            C[7, 7] = max(sk, 1e-6) ** 2
            r.update(k=[float(x) for x in k], cov=C.tolist())
        return r | dict(lens=dict(state="given", k1=float(k[0]), s=float(sk), px=lens.corner(k, w, h)))
    r = _pose(P3, P2, L, w, h, f, spx)
    q = _with_lens(P3, P2, L, B, w, h, f, spx, r)
    return (q.pop("pose") if "pose" in q else r) | dict(lens=q)


K1S, K1MIN = .1, 3.5                                                     # k1 の事前の σ（スマホの広角で隅の 3〜7%）、「ゆがみがある」とみなす誤差の倍数


def _with_lens(P3, P2, L, B, w, h, f, spx, r0):
    """ゆがみ k1 も未知数にして解き直す。誤差に対して十分大きい時だけ採用し、それ以外は理由を返す"""
    n, nb = len(P3), sum(len(q) - 2 for q in B)
    if n < 4 or 2 * n + len(L) + nb < 14:                                # 未知数 8 個に対して、余りが 6 個以上
        return dict(state="few", why=f"対応点が {n} 組では、ゆがみと向きの誤差を見分けられません。7 組以上を画面の隅まで広げて取るか、まっすぐな縁を 3 点以上でなぞると推定できます")
    W, f0, sf = max(w, h), f or .9 * max(w, h), .02 if f else .45
    th = lambda e: np.clip(3 * 1.4826 * np.median(e), 4 * spx, .012 * W)
    best = None
    for k0 in (0.0, .05, .12, -.05):
        u = lambda q, k=k0: lens.undo(q, (k, 0), w, h)
        try:
            r = _pose(P3, u(P2), [(a, u(b), u(c)) for a, b, c in L], w, h, f, spx, True) if k0 else r0
        except ValueError:
            continue
        x = (rodr(r["rvec"]), np.array(r["tvec"]), math.log(r["f"]), k0)
        ok, okl = np.array(r["inl"]), np.ones(len(L), bool)
        for i in range(6):
            if ok.sum() < 4:
                break
            try:
                x, e, J = _lm(_pose_fn(P3[ok], P2[ok], [l for l, o in zip(L, okl) if o], w, h, f0, sf, spx, K1S, B), _up, x)
            except np.linalg.LinAlgError:
                break
            u = lambda q: lens.undo(q, (x[3], 0), w, h)
            d = _perr(P3, u(P2), x, w, h)
            el = np.array([abs(_vline(_cam(x, w, h), a, u(b), u(c))) for a, b, c in L])
            ok2, okl2 = d < th(d), el < max(6 * spx, .004 * W) if L else okl
            if i and (ok2 == ok).all() and (okl2 == okl).all():
                break
            ok, okl = ok2, okl2
        else:
            continue
        if ok.sum() < 4 or not np.isfinite(d).all():
            continue
        c = float((np.minimum(d / (4 * spx), 1) ** 2).sum())
        if best is None or c < best[0] - 1e-9:
            best = (c, x, ok, okl, d, el, e, J)
    if best is None:
        return dict(state="few", why="ゆがみを含めた計算がまとまりませんでした")
    _, x, ok, okl, d, el, e, J = best
    dof = 2 * int(ok.sum()) + int(okl.sum()) + nb - 8
    s2 = max(1.0, float(e @ e) / max(dof, 1))
    C = _cov(J) * s2
    k1, s = float(x[3]), math.sqrt(C[7, 7])
    o = dict(k1=k1, s=s, px=lens.corner((k1, 0), w, h), spx=2 * s * math.hypot(w, h) / 2)
    if dof < 6 or ok.sum() < sum(r0["inl"]) or s > .03:
        return o | dict(state="few", why=f"対応点（{int(ok.sum())} 組）の配置では、ゆがみの大きさが決まりません（隅で ±{o['spx']:.0f} 画素）。画面の隅まで広げて取るか、まっすぐな縁を 3 点以上でなぞってください")
    if abs(k1) < K1MIN * s:
        return o | dict(state="none", why=f"ゆがみは誤差の範囲です（隅で {o['px']:+.0f} ± {o['spx']:.0f} 画素）")
    u = lambda q: lens.undo(q, (k1, 0), w, h)
    r = _finish(P3, u(P2), [(a, u(b), u(c)) for a, b, c in L], x, ok, C, w, h, f, spx)
    return o | dict(state="fit", pose=r | dict(k=[k1, 0.0]))


def _pose(P3, P2, L, w, h, f, spx, quick=False):
    """ゆがみの無い画素から、姿勢と焦点距離を求める。quick: 候補を減らして粗く解く（ゆがみの初期値さがし用）"""
    n = len(P3)
    ax = {k for k, _, _ in L}
    if n < 4 and not (n >= 2 and len(L) >= 3 and len(ax) >= 2):
        raise ValueError("対応点は 4 点以上必要です（6 点以上を推奨）。2〜3 点しか取れない時は、機械の軸に平行な縁を 2 方向・3 本以上なぞってください")
    if n >= 4:
        sv = np.linalg.svd(P3 - P3.mean(0))[1]
        if sv[1] < 1e-3 * max(sv[0], 1e-9) and len(L) < 3:
            raise ValueError("対応点が一直線に並んでいます。離れた位置の点を加えてください")
    W = max(w, h)
    f0, sf = (f, .02) if f else (.9 * W, .45)
    fs = [f] if f else [W * q for q in (.55, .65, .77, .9, 1.05, 1.25, 1.5, 1.8, 2.2, 2.8)]
    cand = []
    if n >= 4:
        S = list(itertools.combinations(range(n), 4)) if n <= 9 else [tuple(np.random.default_rng(k).choice(n, 4, replace=False)) for k in range(140)]
        for q in fs:
            K = intrinsics(q, w, h)
            for s in S:
                s = list(s)
                try:
                    ok, r, t = cv2.solvePnP(P3[s], P2[s], K, None, flags=cv2.SOLVEPNP_AP3P)
                except cv2.error:
                    continue
                if ok and np.isfinite(t).all():
                    cand.append((_msac(P3, P2, (rodr(r), t.ravel(), math.log(q)), w, h, .012 * W), rodr(r), t.ravel(), math.log(q)))
    if L and (n < 6 or len(L) >= 5):
        cand += _line_starts(P3, P2, L, w, h, fs)
    if not cand:
        raise ValueError("姿勢を計算できませんでした。対応点の組合せを確認してください")
    cand.sort(key=lambda c: c[0])
    best = None
    need = min(4, n) if not L else 2
    for _, *x in cand[:4 if quick else 24]:                              # 許容ずれを順に狭めながら解き直す
        x = tuple(x)
        for th in (.012 * W, .005 * W, max(4 * spx, .0025 * W)):
            e = _perr(P3, P2, x, w, h)
            i = np.nonzero(e < th)[0]
            if len(i) < need:
                i = np.argsort(e)[:max(need, n // 2)]
            x, r, J = _lm(_pose_fn(P3[i], P2[i], L, w, h, f0, sf, spx), _up, x, 15)
        e = _perr(P3, P2, x, w, h)
        c = (np.minimum((e / max(4 * spx, .0025 * W)) ** 2, 1)).sum() + (sum(min((_vline(_cam(x, w, h), *l) / (4 * spx)) ** 2, 1) for l in L) if L else 0)
        if best is None or c < best[0] - 1e-9:
            best = (c, x)
    x = best[1]
    ok, okl = np.ones(n, bool), np.ones(len(L), bool)
    for _ in range(4):                                                   # 残差のばらつきから外れ値を決める
        e = _perr(P3, P2, x, w, h)
        el = np.abs([_vline(_cam(x, w, h), *l) for l in L]) if L else np.zeros(0)
        th = np.clip(3 * 1.4826 * np.median(e), 4 * spx, .012 * W)
        ok2 = e < th
        if ok2.sum() < need:
            ok2 = np.argsort(np.argsort(e)) < need
        okl2 = el < max(6 * spx, .004 * W)
        if okl2.sum() < 3 and n < 4:
            okl2 = np.ones(len(L), bool)
        x, r, J = _lm(_pose_fn(P3[ok2], P2[ok2], [l for l, o in zip(L, okl2) if o], w, h, f0, sf, spx), _up, x)
        if (ok2 == ok).all() and (okl2 == okl).all() and _:
            break
        ok, okl = ok2, okl2
    dof = len(r) - 7
    s2 = max(1.0, float(r @ r) / dof) if dof > 0 else 1.0
    return _finish(P3, P2, L, x, ok, np.linalg.pinv(J.T @ J, rcond=1e-14) * s2, w, h, f, spx)


def _finish(P3, P2, L, x, ok, C, w, h, f, spx):
    """解いた姿勢の、対応点ごとのずれと注意をまとめる"""
    n, W = len(P3), max(w, h)
    e = _perr(P3, P2, x, w, h)
    el = [abs(float(_vline(_cam(x, w, h), *l))) for l in L]
    rms = float(np.sqrt((e[ok] ** 2).mean()))
    sfo = math.sqrt(max(C[6, 6], 0))
    wn = []
    bad = [i + 1 for i in range(n) if not ok[i]]
    if bad:
        wn.append(f"対応点 {'、'.join(map(str, bad))} はほかの点と合わないため使っていません。3D と写真で同じ場所を指しているか確認してください")
    if n < 6 and len(L) < 3:
        wn.append(f"対応点が {n} 点だけです。1 点の誤りを見分けられないので 6 点以上にしてください")
    if sfo > .06:
        wn.append(f"焦点距離があまり決まっていません（±{200 * sfo:.0f}%）。奥行きの違う点を加えてください")
    if n >= 4 and not f:
        sv = np.linalg.svd(P3[ok] - P3[ok].mean(0))[1]
        if sv[2] < .03 * sv[0]:
            wn.append("使った対応点がほぼ同じ平面にあります。高さの違う点を加えると確かになります")
    if rms > max(4 * spx, .004 * W):
        wn.append(f"ずれが {rms:.0f} 画素と大きめです。3D の寸法が実物と違うか、対応点がずれています")
    return dict(rvec=cv2.Rodrigues(x[0])[0].ravel().tolist(), tvec=x[1].tolist(), f=math.exp(x[2]), rms=rms, err=e.tolist(), inl=[bool(o) for o in ok], lerr=el, cov=C.tolist(), sf=sfo, warn=wn, guessed=not f)


def _cam(x, w, h):
    return Cam(cv2.Rodrigues(x[0])[0], x[1], math.exp(x[2]), w, h)


def _perr(P3, P2, x, w, h):
    uv, z = project(P3, intrinsics(math.exp(x[2]), w, h), x[0], x[1])
    return np.where(z > 1, np.linalg.norm(uv - P2, axis=1), 1e6)


def _msac(P3, P2, x, w, h, th):
    return float(np.minimum((_perr(P3, P2, x, w, h) / th) ** 2, 1).sum())


def _line_starts(P3, P2, L, w, h, fs):
    """軸に平行な縁だけから向きの候補を作る（カメラの方位と俯角を総当たり）。位置は対応点から線形に解く"""
    from ..render import look_at
    out = []
    for f in fs[::2] if len(fs) > 1 else fs:
        for az in range(0, 360, 20):
            for el in (-8, 6, 20, 40, 65):
                a, b = math.radians(az), math.radians(el)
                R, _ = look_at((math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)), (0, 0, 0))
                t = _tlin(P3, P2, R, f, w, h)
                if t is None:
                    continue
                c = Cam(cv2.Rodrigues(R)[0], t, f, w, h)
                s = sum(min(abs(_vline(c, *l)) / np.linalg.norm(l[2] - l[1]) * 3, 1) for l in L)
                out.append((s + 2 * _msac(P3, P2, (R, t, math.log(f)), w, h, .15 * w) / len(P3), R, t, math.log(f)))
    out.sort(key=lambda c: c[0])
    res = []
    for _, *x in out[:14]:
        x, r, _j = _lm(_pose_fn(P3, P2, L, w, h, f, .5 if len(fs) > 1 else .02, 2.0), _up, tuple(x), 25)
        res.append((float(np.minimum(r ** 2 / 9, 1).sum()) * .1, *x))
    return res


def _tlin(P3, P2, R, f, w, h):
    A, b = [], []
    for p, q in zip(P3 @ R.T, P2):
        u, v = (q[0] - w / 2) / f, (q[1] - h / 2) / f
        A += [[1, 0, -u], [0, 1, -v]]
        b += [u * p[2] - p[0], v * p[2] - p[1]]
    t = np.linalg.lstsq(np.array(A), np.array(b), rcond=None)[0]
    return t if ((P3 @ R.T + t)[:, 2] > 1).all() else None


# ---------------- 経路の最小二乗 ----------------
def _cov(J):
    """(JᵀJ)⁻¹。列の大きさをそろえてから逆行列にする。そろえないと、桁の大きい成分（確定とみなしたゆがみ 1e14）に対して
    桁の小さい成分（姿勢の並進 1e-3）が 0 とみなされて捨てられ、誤差の幅が狭く出る"""
    d = 1 / np.maximum(np.linalg.norm(J, axis=0), 1e-12)
    return np.linalg.pinv((J * d).T @ (J * d), rcond=1e-16, hermitian=True) * np.outer(d, d)


def _isqrt(C):
    """共分散の逆の平方根（姿勢の拘束に使う）"""
    d = np.sqrt(np.maximum(np.diag(C), 1e-18))
    w, V = np.linalg.eigh(C / np.outer(d, d))
    return (V / np.sqrt(np.maximum(w, 1e-9))).T / d


def _fit(cams, m, obs, free, start=None, end=None, P0=None, iters=40):
    """obs: [(写真, 点, uv または (a, b), σ)]。(a, b) は「線 a-b の上に写る」。free[i]: 区間 i で変わる座標。
    start / end: dict(p, s)。戻り: 点、共分散(3m,3m)、観測ごとの残差[px]"""
    g = np.zeros((m, 3), int)
    k = 3
    g[0] = 0, 1, 2
    for i in range(1, m):
        for c in range(3):
            if AX[c] in free[i - 1]:
                g[i, c] = k
                k += 1
            else:
                g[i, c] = g[i - 1, c]
    P0 = np.asarray(P0, float)
    x0 = np.array([P0[g == j].mean() for j in range(k)])
    Ls = [None if c.cov is None else _isqrt(c.cov) for c in cams]
    nb = k + 8 * len(cams)

    def fn(x):
        P = x[g]
        D = x[k:].reshape(-1, 8)
        C = [c if L is None else c.moved(d) for c, d, L in zip(cams, D, Ls)]
        r, J = [], []
        for v, i, q, s in obs:
            o = C[v].jac(P[i])
            if o is None:
                return np.array([np.inf]), None
            j = np.zeros((2, nb))
            j[:, g[i]] = o[1]
            if Ls[v] is not None:
                j[:, k + 8 * v:k + 8 * v + 8] = o[2]
            if isinstance(q, tuple):
                t = q[1] - q[0]
                nn = np.array([-t[1], t[0]]) / max(np.linalg.norm(t), 1e-9)
                r.append(nn @ (o[0] - q[0]) / s)
                J.append(nn @ j / s)
            else:
                r += list((o[0] - q) / s)
                J += list(j / s)
        for e, i in ((start, 0), (end, m - 1)):
            if e:
                for c in range(3):
                    j = np.zeros(nb)
                    j[g[i, c]] = 1 / e["s"]
                    r.append((P[i, c] - e["p"][c]) / e["s"])
                    J.append(j)
        for v, L in enumerate(Ls):
            j = np.zeros((8, nb))
            q = slice(k + 8 * v, k + 8 * v + 8)
            j[:, q] = np.eye(8) if L is None else L
            r += list(j[:, q] @ x[q])
            J += list(j)
        r += list((x[:k] - x0) * 1e-6)                                   # どの写真からも決まらない方向を止める
        J += list(np.eye(nb)[:k] * 1e-6)
        return np.array(r), np.array(J)
    x, r, J = _lm(fn, lambda x, d: x + d, np.r_[x0, np.zeros(8 * len(cams))], iters)
    if not np.isfinite(r).all():
        raise ValueError("経路が撮影位置の後ろに回りました。始点と対応点を確認してください")
    P = x[g]
    no = sum(1 if isinstance(o[2], tuple) else 2 for o in obs)
    c2 = float(r @ r)
    dof = no + 3 * bool(start) + 3 * bool(end) - k
    C = _cov(J)[:k, :k] * max(1.0, c2 / dof if dof > 0 else 1.0)
    i = g.ravel()
    px, n = [], 0
    for o in obs:
        q = 1 if isinstance(o[2], tuple) else 2
        px.append(float(np.linalg.norm(r[n:n + q]) * o[3]))
        n += q
    D = x[k:].reshape(-1, 8)
    return dict(P=P, cov=C[np.ix_(i, i)], px=px, chi2=c2, dof=dof, cams=[c if L is None else c.moved(d) for c, d, L in zip(cams, D, Ls)])


# ---------------- 1 枚: 軸に平行という条件で順に復元 ----------------
def _along(cam, P, k, uv):
    """P から軸 k 方向に進んで uv に最も近づく点。戻り: 進む量, 像の線からのずれ[px], 像の長さ[px], 視線と軸のなす角の sin"""
    o = cam.jac(P)
    if o is None:
        return None
    v = cam.K @ cam.R[:, k]                                              # 軸の消失点
    d = v[:2] - v[2] * o[0]
    L = np.linalg.norm(d)
    if L < 1e-9:
        return None
    d /= L
    q = np.asarray(uv, float) - o[0]
    foot = o[0] + d * (q @ d)
    u, C = cam.ray(foot), cam.C
    w0 = P - C
    b = u[k]
    den = 1 - b * b
    if den < 1e-6:
        return None
    s = (b * (u @ w0) - w0[k]) / den
    if (P + s * E3[k] - C) @ u <= 1:
        return None
    w1 = w0 / np.linalg.norm(w0)
    return float(s), abs(float(d[0] * q[1] - d[1] * q[0])), float(np.linalg.norm(q)), math.sqrt(max(1 - w1[k] ** 2, 0))


def _angle(cam, P, a, b):
    """点 P で、軸 a と軸 b が写真上でなす角 [度]"""
    o = cam.px([P])[0][0]
    d = []
    for k in (a, b):
        v = cam.K @ cam.R[:, k]
        q = v[:2] - v[2] * o
        d.append(q / max(np.linalg.norm(q), 1e-9))
    return math.degrees(math.acos(min(abs(float(d[0] @ d[1])), 1)))


def _lean(cam, P, k, a, b):
    """写真の線 a-b と、軸 k に平行な線とのなす角 [度]"""
    v = cam.K @ cam.R[:, k]
    d, e = v[:2] - v[2] * cam.px([P])[0][0], np.subtract(b, a)
    return math.degrees(math.acos(min(abs(float(d @ e)) / max(np.linalg.norm(d) * np.linalg.norm(e), 1e-9), 1)))


def _beam(cam, uv, start, axes, box, spx, tol, keep=160):
    """区間ごとの軸の組合せを、像の傾きとの一致で並べる。戻り: [(費用, 罰則, 軸の並び, 点列)]"""
    uv = np.asarray(uv, float)
    P0 = np.asarray(start["p"], float)
    o = cam.jac(P0)
    if o is None:
        raise ValueError("始点が撮影位置の後ろにあります。対応点を確認してください")
    sh = uv[0] - o[0]
    sh = sh if np.linalg.norm(sh) < .05 * cam.w else sh * 0               # 姿勢の小さなずれは、始点のずれとして全体から引く
    uv = uv - sh
    diag = np.linalg.norm(np.subtract(box[1], box[0])) if box else 6000.0
    B = [(0.0, 0.0, (), (P0,))]
    for i in range(1, len(uv)):
        ov = axes[i - 1] if axes else None
        N = []
        for c, pen, lab, Q in B:
            P = Q[-1]
            opt = []
            for k in range(3):
                if ov and ov != AX[k]:
                    continue
                q = _along(cam, P, k, uv[i])
                if q is None:
                    continue
                s, d, L, sn = q
                e = (d / math.hypot(1.5 * spx, L * math.tan(math.radians(tol / 3)))) ** 2
                p = 0.0
                if lab and lab[-1] == AX[k]:
                    p += 0 if ov else (3 if s * (P[k] - Q[-2][k]) > 0 else 30)
                if not lab and start.get("n") is not None and not ov:      # ノズル・管の口からは面に垂直に出る
                    p += 0 if s * start["n"][k] > .9 * abs(s) else 16
                if sn < .12:
                    p += 6
                opt.append((e, p, AX[k], P + s * E3[k], abs(s)))
            if (ov and len(ov) == 2) or (not ov and (not opt or min(q[0] for q in opt) > 2)):      # 軸に合わない時は面内の斜めも候補にする
                for lb, p in (("xy", 20), ("yz", 24), ("zx", 24)):
                    if ov and ov != lb:
                        continue
                    k = next(j for j in range(3) if AX[j] not in lb)
                    u = cam.ray(uv[i])
                    s = (P[k] - cam.C[k]) / u[k] if abs(u[k]) > 1e-3 else -1
                    if s > 1:
                        X = cam.C + s * u
                        opt.append((0.0, 0 if ov else p, lb, X, np.linalg.norm(X - P)))
            for e, p, lb, X, L in opt:
                if L < 4:
                    p += 8
                p += (max(L / diag - .8, 0) * 8) ** 2
                if box:
                    p += (np.maximum(np.subtract(box[0], X), np.subtract(X, box[1])).clip(0).max() / (.12 * diag)) ** 2
                N.append((c + e + p, pen + p, lab + (lb,), Q + (X,)))
        if not N:
            raise ValueError(f"区間 {i} の点を復元できません。始点の位置と、写真の {i + 1} 点目を確認してください")
        N.sort(key=lambda q: q[0])
        B = N[:keep]
    return B


def _single(cam, uv, start, end, axes, box, spx, tol):
    B = _beam(cam, uv, start, axes, box, spx, tol)
    m = len(uv)
    obs = [(0, i, np.asarray(q, float), spx) for i, q in enumerate(uv)]
    R = []
    top = B[0][0]
    for c, pen, lab, Q in B[:40 if end else 14]:
        if c > top + (400 if end else 40):
            break
        try:
            r = _fit([cam], m, obs, lab, start, end, np.array(Q), 12)
        except ValueError:
            continue
        R.append((r["chi2"] + pen, lab, r))
    if not R:
        raise ValueError("経路を復元できませんでした。始点と姿勢を確認してください")
    R.sort(key=lambda q: q[0])
    p = np.exp(-.5 * (np.array([q[0] for q in R]) - R[0][0]) / 1.5)        # 姿勢誤差などの系統誤差を見込み、差を控えめに読む
    p /= p.sum()
    lab, r = R[0][1], R[0][2]
    r = _fit([cam], m, obs, lab, start, end, r["P"])
    alt = []
    for i in range(m - 1):
        d = {}
        for q, (_, l2, r2) in zip(p, R):
            e = d.setdefault(l2[i], [0.0, r2["P"]])
            e[0] += float(q)
        L = sorted(({"a": a, "p": v[0], "len": float(np.linalg.norm(v[1][i + 1] - v[1][i]))} for a, v in d.items()), key=lambda q: -q["p"])
        L = [q for q in L if q["p"] > .03][:3]
        why = ""
        if len(L) > 1 and L[0]["p"] < .9:
            a, b = L[0]["a"], L[1]["a"]
            if len(a) == len(b) == 1:
                g = _angle(cam, r["P"][i], AX.index(a), AX.index(b))
                why = f"{JA[a]} と {JA[b]} は、この場所では写真上の傾きが {g:.1f}° しか違いません" if g < 12 else f"{JA[a]} と {JA[b]} のどちらでも、前後の区間とつじつまが合います"
            else:
                why = "軸に平行な線と傾きが合いません。斜めの区間なら、どの面内かを選んでください"
        elif len(lab[i]) == 2 and not (axes and axes[i]):
            why = "軸に平行な線と傾きが合わないため、面内の斜めとみなしました"
        dev = _lean(cam, r["P"][i], AX.index(lab[i]), uv[i], uv[i + 1]) if len(lab[i]) == 1 else None
        n = np.linalg.norm(np.subtract(uv[i + 1], uv[i]))
        if dev is not None and dev > max(tol / 4, math.degrees(3 * spx / max(n, 1))) and not (axes and axes[i]):
            why = why or f"写真では {JA[lab[i]]} 軸から {dev:.1f}° 傾いて見えます。少し斜めの区間かもしれません"
        alt.append(dict(c=L, why=why, dev=dev))
    return lab, r, obs, alt


# ---------------- 2 枚以上: 折れ点の対応付けと三角測量 ----------------
def tri(cams, uv):
    """視線の最も近い点。戻り: 点, 再投影誤差[px], 視線どうしの最大角[度]"""
    A, b, U = np.zeros((3, 3)), np.zeros(3), []
    for c, q in zip(cams, uv):
        u = c.ray(q)
        M = E3 - np.outer(u, u)
        A += M
        b += M @ c.C
        U.append(u)
    P = np.linalg.lstsq(A, b, rcond=None)[0]
    for _ in range(3):
        J, r = [], []
        for c, q in zip(cams, uv):
            o = c.jac(P)
            if o is None:
                return P, 1e6, 0.0
            r += list(o[0] - q)
            J += list(o[1])
        P = P - np.linalg.lstsq(np.array(J), np.array(r), rcond=None)[0]
    e = [np.linalg.norm(c.px([P])[0][0] - q) if c.px([P])[1][0] > 1 else 1e6 for c, q in zip(cams, uv)]
    a = max(math.degrees(math.acos(min(abs(float(u @ v)), 1))) for u, v in itertools.combinations(U, 2))
    return P, float(np.sqrt(np.mean(np.square(e)))), a


def _fund(a, b):
    """a の点 p に対する b のエピポーラ線 l = F p"""
    R = b.R @ a.R.T
    t = b.t - R @ a.t
    T = np.array([[0, -t[2], t[1]], [t[2], 0, -t[0]], [-t[1], t[0], 0]])
    return np.linalg.inv(b.K).T @ T @ R @ np.linalg.inv(a.K)


def _on_seg(l, B):
    """エピポーラ線 l と折れ線 B の各区間: (区間の外へのはみ出し[px], 区間と線のなす角の sin)"""
    d = (B @ l[:2] + l[2]) / max(np.linalg.norm(l[:2]), 1e-12)
    a, b = d[:-1], d[1:]
    return np.where(a * b <= 0, 0, np.minimum(np.abs(a), np.abs(b))), np.abs(b - a) / np.maximum(np.linalg.norm(B[1:] - B[:-1], axis=1), 1e-9)


def _dp(E, SA, SB, pe):
    """順番を保った対応付け。E: 折れ点どうし、SA[i,j]: a の点 i が b の区間 j の上、SB[j,i]: その逆、pe: 端で片方にしか写っていない点"""
    n, m = E.shape
    D = np.full((n + 1, m + 1), np.inf)
    T = {}
    D[0, 0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            for di, dj in ((1, 1), (1, 0), (0, 1)):
                a, b = i - di, j - dj
                if a < 0 or b < 0 or not np.isfinite(D[a, b]):
                    continue
                if di and dj:
                    c = E[a, b]
                elif di:
                    c = SA[a, j - 1] if 0 < j < m else pe
                else:
                    c = SB[b, i - 1] if 0 < i < n else pe
                if D[a, b] + c < D[i, j]:
                    D[i, j] = D[a, b] + c
                    T[i, j] = (a, b)
    out, q = [], (n, m)
    while q != (0, 0):
        a, b = T[q]
        out.append((a if q[0] > a else None, b if q[1] > b else None, q[0], q[1]))
        q = (a, b)
    return float(D[n, m]), out[::-1]


def match(ca, A, cb, B, s):
    """2 枚の折れ線の対応付け。戻り: ([(a の番号, b の番号, a の次の番号, b の次の番号)], b を逆順にしたか, 方法)"""
    A, B = np.asarray(A, float), np.asarray(B, float)
    best = None
    for rev in (False, True):
        b = B[::-1] if rev else B
        E = np.array([[min((tri([ca, cb], [p, q])[1] / s) ** 2, 900) for q in b] for p in A])
        if len(A) == len(b) and np.mean(np.diag(E)) < 9:
            c, L, how = float(np.trace(E)), [(i, i, i + 1, i + 1) for i in range(len(A))], "同じ順番"
        else:
            F = _fund(ca, cb)
            f = lambda X, Y, G: np.array([(o[0] / s) ** 2 + 14 + 10 * (o[1] < .2) for o in (_on_seg(G @ (*p, 1), Y) for p in X)]).reshape(len(X), -1)
            c, L = _dp(E, f(A, b, F), f(b, A, F.T), 30.0)
            how = "エピポーラ線"
        if best is None or c < best[0] - 4:
            best = (c, L, rev, how)
    return best[1:]


def _multi(views, start, end, axes, snap, tol, box, spx, partial=False):
    cams = [v["cam"] for v in views]
    U = [np.asarray(v["pts"], float) for v in views]
    s = [v.get("s") or spx for v in views]
    o = sorted(range(len(U)), key=lambda i: -len(U[i]))
    c0 = lambda i: np.median([cams[i].ray(q) for q in U[i]], axis=0)
    a = o[0]
    b = max(o[1:], key=lambda i: math.acos(min(abs(float(c0(a) @ c0(i) / np.linalg.norm(c0(a)) / np.linalg.norm(c0(i)))), 1)) + np.linalg.norm(cams[a].C - cams[i].C) * 1e-4)
    wn = []
    L, rev, how = match(cams[a], U[a], cams[b], U[b], max(2.5 * s[a], 2.5 * s[b], 3))
    if how != "同じ順番" and not partial:
        raise ValueError("写真の間で折れ点が対応しません。どの写真でも同じ折れ点を、同じ順番で、1 つも飛ばさずに指してください")
    if rev:
        U[b] = U[b][::-1]
        wn.append("2 枚でなぞる向きが逆だったため、片方を逆順にして対応させました")
    m = len(L)
    obs, P, ang = [], np.full((m, 3), np.nan), []
    for n, (i, j, i1, j1) in enumerate(L):
        qa = U[a][i] if i is not None else None
        qb = U[b][j] if j is not None else None
        if qa is None and 0 < i1 < len(U[a]):
            l = _fund(cams[b], cams[a]) @ (*qb, 1)
            seg = (U[a][i1 - 1], U[a][i1])
            P[n] = tri([cams[a], cams[b]], [_cross(l, *seg), qb])[0]
            obs += [(a, n, seg, s[a]), (b, n, qb, s[b])]
        elif qb is None and 0 < j1 < len(U[b]):
            l = _fund(cams[a], cams[b]) @ (*qa, 1)
            seg = (U[b][j1 - 1], U[b][j1])
            P[n] = tri([cams[a], cams[b]], [qa, _cross(l, *seg)])[0]
            obs += [(a, n, qa, s[a]), (b, n, seg, s[b])]
        elif qa is not None and qb is not None:
            P[n], _, g = tri([cams[a], cams[b]], [qa, qb])
            ang.append(g)
            obs += [(a, n, qa, s[a]), (b, n, qb, s[b])]
        else:
            obs.append((a, n, qa, s[a]) if qa is not None else (b, n, qb, s[b]))
    k = np.nonzero(np.isfinite(P[:, 0]))[0]
    if len(k) < 1 or (len(k) < 2 and m > 1):
        raise ValueError("2 枚の写真で折れ点が対応しません。同じ配管をなぞっているか、姿勢合わせを確認してください")
    ax = [None] * (m - 1) if not axes or len(axes) != m - 1 else list(axes)
    lone = {}
    for rng, sg in ((range(k[0] - 1, -1, -1), -1), (range(k[-1] + 1, m), 1)):      # 片方の写真にしか写っていない端は、軸平行の条件で延ばす
        rng = list(rng)
        if not rng:
            continue
        v = next(q[0] for q in obs if q[1] == rng[0])
        uv = [q[2] for q in obs if q[0] == v and q[1] in rng]
        uv = [cams[v].px([P[rng[0] - sg]])[0][0]] + (uv if sg > 0 else uv[::-1])
        B = _beam(cams[v], uv, dict(p=P[rng[0] - sg]), [ax[i - 1 if sg > 0 else i] for i in rng], box, spx, tol)[0]
        for i, X, lb in zip(rng, B[3][1:], B[2]):
            P[i] = X
            lone[i - 1 if sg > 0 else i] = lb
        wn.append(f"端の {len(rng)} 点は 1 枚にしか写っていないため、軸に平行とみなして求めました")
    for v in o[1:]:                                                      # 3 枚目からは、復元した経路を写してから対応させる
        if v == b:
            continue
        r = _fit(cams, m, obs, ["xyz"] * (m - 1) if not lone else [lone.get(i, "xyz") for i in range(m - 1)], start, end, P)
        uv = cams[v].px(r["P"])[0]
        sd = np.array([math.sqrt(np.trace(J @ r["cov"][3 * i:3 * i + 3, 3 * i:3 * i + 3] @ J.T) / 2 + (3 * s[v]) ** 2) for i, J in enumerate(cams[v].jac(X)[1] for X in r["P"])])
        best = None
        for rv in (False, True):
            c = U[v][::-1] if rv else U[v]
            E = np.minimum((np.linalg.norm(uv[:, None] - c[None], axis=2) / sd[:, None]) ** 2, 900)
            q = _dp(E, np.array([(_seg_dist(p, c) / d) ** 2 + 6 for p, d in zip(uv, sd)]).reshape(m, -1), np.array([(_seg_dist(p, uv) / sd.min()) ** 2 + 14 for p in c]).reshape(len(c), -1), 9.0)
            if best is None or q[0] < best[0] - 4:
                best = (*q, c)
        for i, j, i1, j1 in best[1]:
            if i is not None and j is not None and np.linalg.norm(uv[i] - best[2][j]) < 5 * sd[i] + 20:
                obs.append((v, i, best[2][j], s[v]))
            elif i is not None and 0 < j1 < len(best[2]):
                obs.append((v, i, (best[2][j1 - 1], best[2][j1]), s[v]))
        U[v] = best[2]
    if ang and np.median(ang) < 6:
        wn.append(f"2 枚の視線の角度が {np.median(ang):.1f}° しかなく、奥行きが不確かです。もっと離れた位置から撮った写真を加えてください")
    base = [lone.get(i, "xyz") for i in range(m - 1)]
    r0 = _fit(cams, m, obs, base, start, end, P)
    dev = [None] * (m - 1)
    lab = list(base)
    for i in range(m - 1):
        q = r0["P"][i + 1] - r0["P"][i]
        L_ = np.linalg.norm(q)
        if L_ < 1e-6:
            continue
        u = np.abs(q) / L_
        k1 = int(u.argmax())
        dev[i] = math.degrees(math.acos(min(u[k1], 1)))
        S = r0["cov"][3 * i:3 * i + 6, 3 * i:3 * i + 6]
        G = np.c_[-E3, E3]
        sa = math.degrees(math.sqrt(max(np.linalg.eigvalsh(G @ S @ G.T)[-1], 0)) / L_)           # 向きの不確かさ
        if ax[i]:
            lab[i] = ax[i]
        elif snap and i not in lone:
            if dev[i] < max(tol, min(2.5 * sa, 25)):
                lab[i] = AX[k1]
            else:
                k2 = int(u.argmin())
                if math.degrees(math.asin(min(u[k2], 1))) < max(.6 * tol, min(2 * sa, 15)):
                    lab[i] = {0: "yz", 1: "zx", 2: "xy"}[k2]
    r = _fit(cams, m, obs, lab, start, end, r0["P"])
    for _ in range(m):                                                   # 補正すると写真と合わなくなる区間は、補正をやめる
        w = [(q, n[1]) for q, n in zip(r["px"], obs)]
        w0 = max(r0["px"])
        if max(w)[0] < max(6 * spx, 2.5 * w0):
            break
        i = max(w)[1]
        c = [(dev[j] or 0, j) for j in (i - 1, i) if 0 <= j < m - 1 and lab[j] != "xyz" and not ax[j] and j not in lone]
        if not c:
            break
        lab[max(c)[1]] = "xyz"
        r = _fit(cams, m, obs, lab, start, end, r0["P"])
    alt = [dict(c=[dict(a=l, p=1.0, len=float(np.linalg.norm(r["P"][i + 1] - r["P"][i])))], why="" if l != "xyz" or not snap else f"軸から {dev[i]:.1f}° 傾いているため、補正していません", dev=dev[i]) for i, l in enumerate(lab)]
    return lab, r, obs, alt, dict(how=how, angle=float(np.median(ang)) if ang else None, warn=wn, free_px=float(np.sqrt(np.mean(np.square(r0["px"])))))


def _cross(l, a, b):
    """線 l と a-b の交点（線分の外なら近い端）"""
    da, db = l @ (*a, 1), l @ (*b, 1)
    return a if abs(da - db) < 1e-12 else a + (b - a) * min(max(da / (da - db), 0), 1)


def _seg_dist(p, B):
    """点から折れ線の各区間までの距離"""
    d = B[1:] - B[:-1]
    t = np.clip(((p - B[:-1]) * d).sum(1) / np.maximum((d ** 2).sum(1), 1e-9), 0, 1)
    return np.linalg.norm(B[:-1] + t[:, None] * d - p, axis=1)


# ---------------- 経路の復元（入口） ----------------
def _anchor(e, d=3.0):
    if not e or e.get("p") is None:
        return None
    p = [float(a) for a in e["p"]]
    if len(p) != 3 or not all(map(math.isfinite, p)):
        raise ValueError("始点・終点の座標が正しくありません")
    n = e.get("n")
    return dict(p=p, s=max(float(e.get("s") or d), .05), n=None if n is None else [float(a) for a in n])


def solve(views, start=None, end=None, axes=None, snap=True, tol=6.0, box=None, spx=1.5, partial=False):
    """views: [dict(cam, pts, s=クリックの誤差[px])]。start / end: dict(p=[x,y,z], n=面の向き or None, s=誤差[mm])。
    axes: 区間ごとの指定（None=自動、FREE のどれか）。box: ユニットの範囲（[min, max]、おおよその妥当性の判断に使う）。
    partial: 写真ごとに折れ点の数が違っても対応付ける（未完成。抜けた折れ点の位置が数百 mm ずれても注意が出ないことがある）。
    戻り: 点、区間の軸と候補、不確かさ、再投影誤差、閉合差、注意"""
    views = [dict(v, pts=v["cam"].und(v["pts"])) for v in views if len(v["pts"])]
    if not views:
        raise ValueError("写真の上で経路をクリックしてください")
    st, en = _anchor(start), _anchor(end)
    if len({len(v["pts"]) for v in views}) > 1 and not partial:
        raise ValueError("折れ点の数が写真ごとに違います。どの写真でも同じ折れ点を、同じ順番で指してください")
    axes = [a if a in FREE else None for a in axes] if axes else None
    if axes and len({len(v["pts"]) for v in views}) == 1 and len(axes) != len(views[0]["pts"]) - 1:
        axes = None
    X = {}
    if len(views) == 1:
        v = views[0]
        n = len(v["pts"])
        flip = not st and en
        if flip:
            st, en = en, None
        if not st:
            raise ValueError("写真が 1 枚の時は、始点を 3D で指定してください（奥行きが決まりません）。別の向きの写真でも同じ経路をなぞれば、始点は要りません")
        uv = np.asarray(v["pts"], float)[::-1 if flip else 1]
        if n == 1:
            lab, alt, obs = [], [], [(0, 0, uv[0], v.get("s") or spx)]
            r = _fit([v["cam"]], 1, obs, [], st, None, [st["p"]])
        else:
            ax = axes[::-1] if axes and flip else axes
            if ax and any(a == "xyz" for a in ax):
                raise ValueError("1 枚の写真では、斜めの区間は動く面（水平面内・YZ 面内・ZX 面内）を選んでください")
            lab, r, obs, alt = _single(v["cam"], uv, st, en, ax, box, v.get("s") or spx, tol)
        X = dict(how="1 枚（軸に平行と仮定）", angle=None, warn=[])
        if en:                                                           # 終点を使わずに解いた時のずれ
            r1 = _fit([v["cam"]], n, obs, lab, st, None, r["P"])
            g = r1["P"][-1] - en["p"]
            sg = 2 * math.sqrt(np.linalg.eigvalsh(r1["cov"][-3:, -3:])[-1])
            X["close"] = dict(v=g.tolist(), d=float(np.linalg.norm(g)), exp=sg)
        d1 = float(np.linalg.norm(v["cam"].px([st["p"]])[0][0] - uv[0]))
        if d1 > max(8 * (v.get("s") or spx), .008 * v["cam"].w):
            X["warn"].append(f"3D の始点と、写真の 1 点目が {d1:.0f} 画素ずれています。同じ場所を指しているか、姿勢合わせを確認してください")
        if flip:
            r["P"], lab, alt = r["P"][::-1], list(lab)[::-1], alt[::-1]
            r["cov"] = _rev(r["cov"], n)
            obs = [(o[0], n - 1 - o[1], *o[2:]) for o in obs]
    else:
        lab, r, obs, alt, X = _multi(views, st, en, axes, snap, tol, box, spx, partial)
        if en and st:
            r1 = _fit([v["cam"] for v in views], len(r["P"]), obs, lab, st, None, r["P"])
            g = r1["P"][-1] - en["p"]
            X["close"] = dict(v=g.tolist(), d=float(np.linalg.norm(g)), exp=2 * math.sqrt(np.linalg.eigvalsh(r1["cov"][-3:, -3:])[-1]))
    P, wn = r["P"], X["warn"]
    m = len(P)
    sg = np.sqrt(np.maximum(np.diag(r["cov"]), 0)).reshape(-1, 3)
    if X.get("close") and X["close"]["d"] > max(3 * X["close"]["exp"], 30):
        wn.append(f"終点が {X['close']['d']:.0f} mm 合いません（見込みは ±{X['close']['exp']:.0f} mm）。軸の向き、途中の折れ点の抜け、終点の場所を確認してください")
    if box:
        o = np.maximum(np.subtract(box[0], P), np.subtract(P, box[1])).max(1)
        if (o > .1 * np.linalg.norm(np.subtract(box[1], box[0]))).any():
            wn.append("経路がユニットの範囲から大きく外れています。軸の向きを確認してください")
    amb = [i + 1 for i, a in enumerate(alt) if len(a["c"]) > 1 and a["c"][0]["p"] < .9]
    if amb:
        wn.append(f"区間 {'、'.join(map(str, amb))} は軸の向きが 1 つに決まりません。候補から選ぶか、終点の指定か別の写真を加えてください")
    ln = [i + 1 for i, a in enumerate(alt) if a.get("why", "").startswith("写真では")]
    if ln:
        wn.append(f"区間 {'、'.join(map(str, ln))} は、軸に平行とみなしましたが少し斜めかもしれません。斜めなら区間の向きを選び直してください")
    er = [[] for _ in views]
    for o, e in zip(obs, r["px"]):
        er[o[0]].append(dict(i=int(o[1]), e=e))
    keep = simplify(P, lab)
    return dict(P=P.tolist(), lab=list(lab), alt=alt, sig=(2 * sg).tolist(), s95=[float(2 * math.sqrt(max(np.linalg.eigvalsh(r["cov"][3 * i:3 * i + 3, 3 * i:3 * i + 3])[-1], 0))) for i in range(m)], cov=r["cov"],
                rms=float(np.sqrt(np.mean(np.square(r["px"])))) if r["px"] else 0.0, err=er, keep=keep, path=P[keep].tolist(), **X)


def _rev(C, n):
    i = np.arange(3 * n).reshape(-1, 3)[::-1].ravel()
    return C[np.ix_(i, i)]


def simplify(P, lab=None, deg=3.0, dmin=3.0):
    """ほぼ一直線の折れ点と、重なった点を省いた番号"""
    P = np.asarray(P, float)
    k = [0]
    for i in range(1, len(P) - 1):
        if np.linalg.norm(P[i] - P[k[-1]]) < dmin or np.linalg.norm(P[-1] - P[i]) < dmin:
            continue
        nx = next((P[j] for j in range(i + 1, len(P)) if np.linalg.norm(P[j] - P[i]) >= dmin), P[-1])
        a, b = P[i] - P[k[-1]], nx - P[i]
        if a @ b < math.cos(math.radians(deg)) * np.linalg.norm(a) * np.linalg.norm(b):
            k.append(i)
    return k + ([len(P) - 1] if len(P) > 1 else [])


# ---------------- 1 点の位置（弁・計器） ----------------
def _spread(cam, p2, fn, X, spx, n=60):
    """クリックと姿勢の誤差による位置のばらつき（95%）"""
    rng = np.random.default_rng(0)
    L = np.zeros((8, 8)) if cam.cov is None else np.linalg.cholesky(cam.cov + np.diag(np.maximum(np.diag(cam.cov), 1e-18)) * 1e-9)
    v = []
    for _ in range(n):
        q = fn(cam.moved(L @ rng.normal(size=8)), np.asarray(p2, float) + rng.normal(0, spx, 2))
        if q is not None:
            v.append(q - X)
    return float(2 * np.sqrt(np.linalg.eigvalsh(np.cov(np.array(v).T))[-1])) if len(v) > 10 else None


def on_plane(cam, p2, o, n, spx=1.5):
    """視線と平面（点 o、法線 n）の交点。戻り: 点, 95% の幅"""
    p2 = cam.und(p2)
    o, n = np.asarray(o, float), np.asarray(n, float)

    def fn(c, q):
        u = c.ray(q)
        b = u @ n
        s = (o - c.C) @ n / b if abs(b) > 1e-6 else -1
        return c.C + s * u if s > 1 else None
    X = fn(cam, p2)
    if X is None or abs(cam.ray(p2) @ n) < .03:
        raise ValueError("視線がその面とほぼ平行か、面が後ろ側にあります。別の面か、別の写真を使ってください")
    return X, _spread(cam, p2, fn, X, spx)


def on_line(cam, p2, a, b, spx=1.5):
    """視線に最も近い、直線 a-b 上の点（既にある配管の上に弁を置く時など）。戻り: 点, 95% の幅, 線から外れた量[px]"""
    p2 = cam.und(p2)
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / np.linalg.norm(b - a)

    def fn(c, q):
        u = c.ray(q)
        w = a - c.C
        k = u @ d
        return a + d * (k * (u @ w) - d @ w) / (1 - k * k) if 1 - k * k > 1e-4 else None
    X = fn(cam, p2)
    if X is None:
        raise ValueError("管がほぼ奥行き方向を向いているため、位置が決まりません")
    return X, _spread(cam, p2, fn, X, spx), float(np.linalg.norm(cam.px([X])[0][0] - p2))


def locate(cams, uv, o, B, spx=1.5, move=True):
    """写真ごとに 1 点ずつ指した画素 uv に最も合う、o + B·u の位置。B は (3,1) 直線、(3,2) 面、(3,3) どこでも（2 枚以上）。
    撮影姿勢の誤差も一緒に解く（move=False なら姿勢を動かさない）。1 枚で直線・面の時は on_line・on_plane と同じ位置になる。
    戻り: 点, 95% の幅, 共分散(3,3), 写真ごとのずれ[px]"""
    o, B = np.asarray(o, float), np.asarray(B, float).reshape(3, -1)
    n, Q = B.shape[1], [c.und(q) for c, q in zip(cams, uv)]
    M, b = np.zeros((3, 3)), np.zeros(3)
    for c, q in zip(cams, Q):                                            # 初期値: どの視線にも近い点
        u = c.ray(q)
        E = E3 - np.outer(u, u)
        M += E
        b += E @ (c.C - o)
    A = B.T @ M @ B
    if np.linalg.eigvalsh(A)[0] < .02:                                   # 視線とほぼ平行（約 8° 以内）
        raise ValueError({1: "管がほぼ奥行き方向を向いているため、位置が決まりません。別の向きの写真で指してください", 2: "視線がその面とほぼ平行なため、位置が決まりません。別の面か、別の向きの写真を使ってください"}.get(n, "写真の向きが近すぎて、奥行きが決まりません。30° 以上違う向きの写真で指してください"))
    x0 = np.r_[np.linalg.solve(A, B.T @ b), np.zeros(8 * len(Q))]
    Ls = [None if c.cov is None or not move else _isqrt(c.cov) for c in cams]

    def fn(x):
        X, r, J = o + B @ x[:n], [], []
        for i, (c, q, L) in enumerate(zip(cams, Q, Ls)):
            k = slice(n + 8 * i, n + 8 * i + 8)
            a = (c if L is None else c.moved(x[k])).jac(X)
            if a is None:
                return np.array([np.inf]), None
            j = np.zeros((10, len(x)))
            j[:2, :n], j[:2, k] = a[1] @ B / spx, 0 if L is None else a[2] / spx
            j[2:, k] = np.eye(8) if L is None else L
            r += [*((a[0] - q) / spx), *(j[2:, k] @ x[k])]
            J.append(j)
        return np.array(r), np.vstack(J)
    x, r, J = _lm(fn, lambda x, d: x + d, x0)
    if not np.isfinite(r).all():
        raise ValueError("指した位置が撮影位置の後ろになります。向き合わせを確認してください")
    dof, px = 2 * len(Q) - n, [float(np.hypot(*r[10 * i:10 * i + 2])) * spx for i in range(len(Q))]
    C = B @ _cov(J)[:n, :n] @ B.T * max(1.0, float(r @ r) / dof if dof > 0 and len(Q) > 1 else 1.0)
    return o + B @ x[:n], float(2 * math.sqrt(max(np.linalg.eigvalsh(C)[-1], 0))), C, px


@functools.lru_cache(maxsize=4)
def _scene(js):
    """ユニット全体の三角形。js は [[iid, 種別, 寸法, 行列(16)], ...]"""
    import json
    from ..geom import mesh_of
    V, T, E, I, ids, n = [], [], [], [], [], 0
    for k, (iid, t, v, M) in enumerate(json.loads(js)):
        try:
            m = mesh_of(t, v)
        except Exception:
            continue
        M = np.array(M).reshape(4, 4).T
        f = lambda q: q.astype(float) @ M[:3, :3].T + M[:3, 3]
        V.append(f(m["v"]))
        T.append(m["t"] + n)
        n += len(m["v"])
        I.append(np.full(len(m["t"]), len(ids)))
        E += [f(e) for e in m["e"]]
        ids.append(iid)
    return np.vstack(V), np.vstack(T).astype(np.int32), np.concatenate(I), E, ids


def hit(js, cam, p2, spx=1.5, skip=()):
    """視線が最初に当たる部品の表面。戻り: dict(p, n, iid, s)"""
    V, T, I, _, ids = _scene(js)
    u, C = cam.ray(cam.und(p2)), cam.C
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    e1, e2 = b - a, c - a
    q = np.cross(u, e2)
    det = (e1 * q).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        w = C - a
        x = (w * q).sum(1) / det
        r = np.cross(w, e1)
        y = r @ u / det
        s = (e2 * r).sum(1) / det
    ok = (np.abs(det) > 1e-9) & (x >= -1e-6) & (y >= -1e-6) & (x + y <= 1 + 1e-6) & (s > 1)
    if skip:
        ok &= ~np.isin(I, [ids.index(k) for k in skip if k in ids])
    if not ok.any():
        raise ValueError("その位置に部品の表面がありません")
    i = int(np.where(ok, s, np.inf).argmin())
    n = np.cross(e1[i], e2[i])
    n /= np.linalg.norm(n)
    n = -n if n @ u > 0 else n
    X = C + s[i] * u
    try:
        sd = on_plane(cam, p2, X, n, spx)[1]
    except ValueError:
        sd = None
    return dict(p=X.tolist(), n=n.tolist(), iid=ids[I[i]], s=sd)


def unit_edges(js, cam, max_px=1500):
    """今の 3D を写真に重ねる線（見えている稜線）。戻り: 線分 (n,4) [px]"""
    V, T, _, E, _ = _scene(js)
    k = min(1.0, max_px / max(cam.w, cam.h))
    w, h = int(cam.w * k), int(cam.h * k)
    K = intrinsics(cam.f * k, cam.w * k, cam.h * k)
    zb, _ = depth(V, T, K, cam.R, cam.t, w, h)
    zf = np.where(np.isfinite(zb), zb, 0)
    zf = cv2.dilate(zf.astype("f4"), np.ones((3, 3), "u1"))
    out = []
    for e in E:
        uv, z = project(e, K, cam.R, cam.t)
        if (z < 1).any() or uv[:, 0].max() < 0 or uv[:, 0].min() > w or uv[:, 1].max() < 0 or uv[:, 1].min() > h:
            continue
        for p, q, a, b in zip(uv[:-1], uv[1:], z[:-1], z[1:]):
            L = np.linalg.norm(q - p)
            n = int(min(max(L / 6, 1), 400))
            t = np.linspace(0, 1, n + 1)
            zz = 1 / ((1 - t) / a + t / b)
            x = p + (q - p) * t[:, None]
            c = (x[:-1] + x[1:]) / 2
            i = c.astype(int)
            on = (i[:, 0] >= 0) & (i[:, 0] < w) & (i[:, 1] >= 0) & (i[:, 1] < h)
            i = np.where(on[:, None], i, 0)
            on &= (zz[:-1] + zz[1:]) / 2 < zf[i[:, 1], i[:, 0]] * 1.002 + 3
            for r in itertools.groupby(range(n), lambda j: on[j]):       # 見えている所だけをつなぐ
                if r[0]:
                    g = list(r[1])
                    out.append((*x[g[0]], *x[g[-1] + 1]))
    return lens.curve(cam.w, cam.h, np.array(out, float).reshape(-1, 4) / k, cam.k).astype("f4")


def ports(type_, values):
    """部品にある丸い端面（ノズル・フランジ・管の口）。戻り: [dict(p, n, ro=外半径, ri=穴の半径)]（部品座標）"""
    from ..core import build_shape, key_of
    from ..geom import _disk
    v = REGISTRY[type_].clean(values)

    def fn():
        out = []
        for f in build_shape(type_, v).Faces():
            if f.geomType() != "PLANE":
                continue
            w = f.outerWire().Edges()
            if not w or any(e.geomType() != "CIRCLE" for e in w):
                continue
            c = w[0].arcCenter().toTuple()
            r = w[0].radius()
            if r < 2.5 or any(abs(e.radius() - r) > .01 or math.dist(e.arcCenter().toTuple(), c) > .01 for e in w):
                continue
            ri = [q[0].radius() for q in (i.Edges() for i in f.innerWires()) if q and q[0].geomType() == "CIRCLE" and math.dist(q[0].arcCenter().toTuple(), c) < .05]
            out.append(dict(p=list(c), n=list(f.normalAt().toTuple()), ro=r, ri=max(ri) if ri else 0.0))
        return out
    return _disk("p" + key_of(type_, v), fn)


def anchor(type_, values, M, p, d=None):
    """3D でクリックした点に近い丸い端面の中心へ寄せる。M: 部品→ユニットの行列(4,4)。
    戻り: 近い順の候補 [dict(p, n, r, dn, cls, name)]（ユニット座標）"""
    M = np.asarray(M, float)
    q = M[:3, :3].T @ (np.asarray(p, float) - M[:3, 3])
    out = []
    for o in ports(type_, values):
        c, n = np.array(o["p"]), np.array(o["n"])
        h = (q - c) @ n
        rad = np.linalg.norm(q - c - h * n)
        g = math.hypot(h, max(rad - o["ro"], 0))
        if g > max(.6 * o["ro"], 12) or o["ro"] < 4:
            continue
        dn, cls = _face(o)
        out.append((g / o["ro"] + (0 if o["ri"] else .35) + (0 if dn else .15), dict(p=(M[:3, :3] @ c + M[:3, 3]).tolist(), n=(M[:3, :3] @ n).tolist(), r=o["ro"], ri=o["ri"], dn=dn, cls=cls)))
    out.sort(key=lambda t: t[0])
    res = []
    for _, o in out:
        if all(math.dist(o["p"], x["p"]) > 1 or np.dot(o["n"], x["n"]) < .9 for x in res):
            res.append(o)
    return res[:5]


def _face(o):
    """端面の大きさから呼び径とフランジの圧力クラスを当てる"""
    for cls in CLS:
        for dn, (fo, pcd, n, h, ft) in FLANGE[cls].items():
            if (abs(2 * o["ro"] - fo) < .6 or abs(2 * o["ro"] - (pcd - h)) < .6) and (not o["ri"] or abs(2 * o["ri"] - PIPE[dn][0]) < .3 * PIPE[dn][0]):
                return dn, cls
    for dn, (od, a, b) in PIPE.items():
        if abs(2 * o["ro"] - od) < .3 and o["ri"]:
            return dn, "溶接"
    return None, None


# ---------------- 太さ ----------------
def _tang(cam, A, d, uv):
    """輪郭線の上の点 uv を通る視線と、管の中心線 (A, d) との符号付き距離"""
    c = np.cross(cam.ray(uv), d)
    return float((cam.C - A) @ c / max(np.linalg.norm(c), 1e-9))


def od_from_edges(cam, a, b, A, B, cov=None, spx=1.5):
    """管の両縁の 2 点 a, b と中心線 A-B から外径を求める。戻り: 外径, σ"""
    A, B = np.asarray(A, float), np.asarray(B, float)
    d = (B - A) / np.linalg.norm(B - A)
    a, b = cam.und(a), cam.und(b)
    od = abs(_tang(cam, A, d, a) - _tang(cam, A, d, b))
    c = cam.px([A])[0][0]
    t = cam.px([A + d * 10])[0][0] - c
    nn = np.array([-t[1], t[0]]) / max(np.linalg.norm(t), 1e-9)
    w = max(abs((b - a) @ nn), .5)
    z = np.linalg.norm((A + B) / 2 - cam.C)
    u = cam.ray((a + b) / 2)
    sz = math.sqrt(max(u @ cov @ u, 0)) / z if cov is not None else 0
    return od, od * math.hypot(math.sqrt(2) * spx / w, sz)


def nominal(kind, od, s):
    """外径の測定値に近い規格寸法。戻り: [dict(v=寸法値, od, p)], 使う寸法のキー"""
    T = dict(line=("dn", {d: q[0] for d, q in PIPE.items()}), tubing=("od", {c: c for c in REGISTRY["tubing"].params[0].choices}), gauge=("D", {c: c + 10 for c in REGISTRY["gauge"].params[0].choices}),
             cable=("od", None), valve=("dn", {(d, c): FLANGE[c][d][0] for c in CLS for d in FLANGE[c]}))
    if kind not in T:
        return [], None
    key, t = T[kind]
    if t is None:
        return [dict(v=float(min(max(round(od * 2) / 2, 3), 90)), od=od, p=1.0)], key
    s = math.hypot(s, .015 * od)
    e = {k: math.exp(-.5 * min(((od - x) / s) ** 2, 400)) for k, x in t.items()}
    m = sum(e.values())
    if m < 1e-3:                                                         # 規格のどれとも合わない: 近い順に、低い確からしさで出す
        L = sorted(t.items(), key=lambda q: abs(math.log(q[1] / od)))[:3]
        return [dict(v=k, od=x, p=.1) for k, x in L], key
    return sorted((dict(v=k, od=t[k], p=e[k] / m) for k in e if e[k] / m > .02), key=lambda q: -q["p"])[:4], key


# ---------------- エルボとの整合 ----------------
def elbows(path, dn, e1="溶接", e2="溶接", s95=0.0, lock=(True, False)):
    """曲がりが入るエルボを選び、わずかに足りない区間は不確かさの範囲で延ばす。
    lock: 始点・終点を動かさない。戻り: dict(path, el, e1, e2, note)。どうしても入らない時は err"""
    C = REGISTRY["line"]
    P = [list(map(float, q)) for q in path]
    err, note = None, []
    base = C.defaults()

    def ok(P, el, a, b):
        try:
            C.clean({**base, "dn": dn, "path": P, "el": el, "e1": a, "e2": b})
        except ValueError as e:
            return str(e)
    for a, b in dict.fromkeys(((e1, e2), (e1, "溶接"), ("溶接", e2), ("溶接", "溶接"))):
        for el, k in (("ロング 1.5D", 1.5), ("ショート 1.0D", 1.0)):
            q = P
            x = ok(q, el, a, b)
            err = err or x
            if x:
                q = _stretch(P, k * dn, [flange(dn, c)[4] if c in CLS else 0 for c in (a, b)], lock, max(s95, 15.0))
                x = "NG" if q is None else ok(q, el, a, b)
                if not x:
                    note.append("曲がりが入るように、短い区間を " + f"{max(math.dist(i, j) for i, j in zip(P, q)):.0f} mm 延ばしました")
            if not x:
                if el[0] == "シ":
                    note.append("区間が短いため、ショートエルボとみなしました")
                if (a, b) != (e1, e2):
                    note.append("端の直線が短く、フランジが入らないため、溶接とみなしました")
                return dict(path=[[round(c, 1) + 0.0 for c in r] for r in q], el=el, e1=a, e2=b, note=note, err=None)
    return dict(path=P, el="ロング 1.5D", e1=e1, e2=e2, note=note, err=err)


def _stretch(P, r, ft, lock, lim):
    """曲がりに必要な長さに足りない区間を延ばす。延ばした分は平行な別の区間で戻し、固定した端は動かさない"""
    P = [np.array(p, float) for p in P]
    n = len(P)
    D = [b - a for a, b in zip(P, P[1:])]
    if any(np.linalg.norm(d) < 1 for d in D):
        return None
    U = [d / np.linalg.norm(d) for d in D]
    T = [ft[0]] + [r * math.tan(math.acos(min(max(float(a @ b), -.8), 1)) / 2) for a, b in zip(U, U[1:])] + [ft[1]]
    need = [T[i] + T[i + 1] + .2 for i in range(n - 1)]
    for i in range(n - 1):
        g = need[i] - np.linalg.norm(P[i + 1] - P[i])
        if g <= 0:
            continue
        if g > lim:
            return None
        done = False
        for j in sorted((j for j in range(n - 1) if j != i), key=lambda j: abs(j - i)):
            c = float(U[j] @ U[i])
            if abs(c) < .99 or (c > 0 and np.linalg.norm(P[j + 1] - P[j]) - g < need[j]):
                continue
            a, b, s = (i + 1, j, 1) if j > i else (j + 1, i, -1)
            for k in range(a, b + 1):
                P[k] = P[k] + s * g * U[i]
            done = True
            break
        if not done:
            if not lock[1]:
                P[i + 1:] = [p + g * U[i] for p in P[i + 1:]]
            elif not lock[0]:
                P[:i + 1] = [p - g * U[i] for p in P[:i + 1]]
            else:
                return None
    return [p.tolist() for p in P]


def outline(cam, P, r):
    """中心線と太さから、写真に重ねる輪郭（区間ごとの両縁の線分）を作る"""
    P = np.asarray(P, float)
    out = []
    for a, b in zip(P, P[1:]):
        L = np.linalg.norm(b - a)
        if L < 1e-6:
            continue
        d, v = (b - a) / L, np.array([a, b]) - cam.C
        m = np.cross(v, d)
        D = np.linalg.norm(m, axis=1, keepdims=True)
        if (D < 2 * r).any():
            continue
        m = m / D * r / np.sqrt(1 - (r / D) ** 2)
        for s in (-1, 1):
            q, z = cam.px(np.array([a, b]) + s * m)
            if (z > 1).all():
                out.append(q.ravel().tolist())
    return lens.curve(cam.w, cam.h, out, cam.k).tolist()
