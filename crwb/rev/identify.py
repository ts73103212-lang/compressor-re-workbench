"""写真のシルエットから部品の種類とおおよその向きを推定する（対応点を選ばずに姿勢合わせを始めるため）"""
from __future__ import annotations
import copy, math
import cv2
import numpy as np
from ..core import REGISTRY
from ..geom import _disk, key_of, mesh_of
from ..render import depth, intrinsics

N = 64


def segment(img, rect=None, max_px=520):
    """GrabCut による前景抽出。rect=(x0,y0,x1,y1) 元画像の画素。戻り: 元画像サイズのマスク"""
    h, w = img.shape[:2]
    k = min(1, max_px / max(h, w))
    im = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    H, W = im.shape[:2]
    x0, y0, x1, y1 = [int(round(a * k)) for a in rect] if rect else (int(W * .04), int(H * .04), int(W * .96), int(H * .96))
    x0, y0 = max(x0, 1), max(y0, 1)
    x1, y1 = min(x1, W - 2), min(y1, H - 2)
    if x1 - x0 < 20 or y1 - y0 < 20:
        raise ValueError("囲んだ範囲が小さすぎます")
    m = np.zeros((H, W), "u1")
    bg, fg = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.setRNGSeed(1)
    cv2.grabCut(im, m, (x0, y0, x1 - x0, y1 - y0), bg, fg, 6, cv2.GC_INIT_WITH_RECT)
    f = ((m == 1) | (m == 3)).astype("u1")
    f = cv2.morphologyEx(f, cv2.MORPH_OPEN, np.ones((3, 3), "u1"))
    n, lab, st, _ = cv2.connectedComponentsWithStats(f)
    if n < 2:
        raise ValueError("対象物を背景から分離できませんでした。枠を対象物に合わせて囲み直してください")
    i = 1 + int(st[1:, 4].argmax())
    f = (lab == i).astype("u1")
    return cv2.resize(f, (w, h), interpolation=cv2.INTER_NEAREST)


def norm(mask):
    """重心・面積・主軸をそろえた N×N 画像と、(重心, sqrt(面積), 主軸角)"""
    m = cv2.moments(mask, True)
    if m["m00"] < 30:
        return None
    cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
    a = .5 * math.atan2(2 * m["mu11"], m["mu20"] - m["mu02"])
    s = math.sqrt(m["m00"])
    k = N * .42 / s
    c, d = math.cos(-a) * k, math.sin(-a) * k
    M = np.array([[c, -d, N / 2 - c * cx + d * cy], [d, c, N / 2 - d * cx - c * cy]])
    if s > 3 * N:                                                         # 縮小時のギザギザを防ぐ
        mask = cv2.GaussianBlur(mask.astype("f4"), (0, 0), s / N / 2)
    g = cv2.warpAffine(mask.astype("f4"), M, (N, N), flags=cv2.INTER_LINEAR)
    return g, (cx, cy), s, a


def dirs(n=300):
    i = np.arange(n) + .5
    z = 1 - 2 * i / n
    t = math.pi * (1 + 5 ** .5) * i
    r = np.sqrt(1 - z * z)
    return np.c_[r * np.cos(t), r * np.sin(t), z]


def _Rview(d):
    """視線方向 -d（d 側から見る）の回転行列"""
    f = -d
    up = np.array([0, 0, 1.0]) if abs(d[2]) < .95 else np.array([1.0, 0, 0])
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    return np.vstack([r, np.cross(f, r), f])


def templates(type_, values, n=300):
    v = REGISTRY[type_].clean(values)

    def fn():
        m = mesh_of(type_, v)
        V, T = m["v"].astype(float), m["t"]
        c = (V.min(0) + V.max(0)) / 2
        D = np.linalg.norm(np.ptp(V, axis=0))
        px = 160
        z = 2.4 * D
        K = intrinsics(px * .92 * z / D, px, px)
        G, S = [], []
        for d in dirs(n):
            R = _Rview(d)
            zb, tid = depth(V - c, T, K, R, np.array([0, 0, z]), px, px)
            q = norm((tid >= 0).astype("u1"))
            if q is None:
                G.append(np.zeros((N, N), "f4"))
                S.append((0, 0, 1, 0))
                continue
            G.append(q[0])
            S.append((q[1][0] - px / 2, q[1][1] - px / 2, q[2], q[3]))
        return dict(g=(np.array(G) * 255).astype("u1"), s=np.array(S), c=c, fz=px * .92 * z / D, z=z)
    return _disk("t2" + key_of(type_, v), fn)


def _iou(A, b):
    A, b = A.reshape(len(A), -1), b.ravel()
    return np.minimum(A, b).sum(1) / np.maximum(np.maximum(A, b).sum(1), 1e-9)


def poses(mask, f, type_, values, top=6):
    """上位の姿勢候補 [(score, rvec, tvec)]"""
    q = norm(mask)
    if q is None:
        raise ValueError("対象物の範囲が小さすぎます")
    g, (cx, cy), s, a = q
    h, w = mask.shape
    t = templates(type_, values)
    G = t["g"].astype("f4") / 255
    D = dirs(len(G))
    out = []
    for flip in (0, 1):
        sc = _iou(G, g[::-1, ::-1] if flip else g)
        for i in np.argsort(-sc)[:top]:
            ox, oy, st, at = t["s"][i]
            th = a - at + math.pi * flip                                   # 画像面内の回転
            c, d = math.cos(th), math.sin(th)
            Rz = np.array([[c, -d, 0], [d, c, 0], [0, 0, 1]])
            z = t["z"] * (f / t["fz"]) * (st / s)
            k = s / st
            px, py = cx - (c * ox - d * oy) * k, cy - (d * ox + c * oy) * k
            R0 = Rz @ _Rview(D[i])
            p = np.array([(px - w / 2) / f * z, (py - h / 2) / f * z, z])
            ray = p / np.linalg.norm(p)                                    # 画面中央から外れた分だけ視線を回す
            ax = np.cross([0, 0, 1.0], ray)
            sn = np.linalg.norm(ax)
            Rr = cv2.Rodrigues(ax / sn * math.asin(min(sn, 1)))[0] if sn > 1e-9 else np.eye(3)
            R = Rr @ R0
            tv = p - R @ t["c"]
            out.append((float(sc[i]), cv2.Rodrigues(R)[0].ravel().tolist(), tv.tolist()))
    out.sort(key=lambda x: -x[0])
    return out[:top]


def _fine(mask, f, type_, values, starts=4, px=180):
    """シルエットの重なり（IoU）を、実際の遠近と向きの微調整をして測り直す。粗い一覧（300 方向・一定の距離）では、正しい部品でも向きのずれと遠近の違いで一致度が下がるため"""
    from scipy.optimize import minimize
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    m = 12 * max(w, h) / 640
    x0, y0, x1, y1 = max(xs.min() - m, 0), max(ys.min() - m, 0), min(xs.max() + m, w), min(ys.max() + m, h)
    k = px / max(x1 - x0, y1 - y0)                                       # 対象のまわりだけを小さく切り出して比べる
    W, H = int((x1 - x0) * k), int((y1 - y0) * k)
    M = cv2.warpAffine(cv2.GaussianBlur(mask.astype("f4"), (0, 0), max(.4 / k, .01)) if k < .7 else mask.astype("f4"), np.array([[k, 0, -x0 * k], [0, k, -y0 * k]]), (W, H)) > .5
    K = np.array([[f * k, 0, (w / 2 - x0) * k], [0, f * k, (h / 2 - y0) * k], [0, 0, 1.0]])
    q = mesh_of(type_, values)
    V, T = q["v"].astype(float), q["t"]
    c = (V.min(0) + V.max(0)) / 2
    V = V - c
    D = np.linalg.norm(np.ptp(V, axis=0))
    best = 0.0
    for _, r, t in poses(mask, f, type_, values, starts):
        R0 = cv2.Rodrigues(np.array(r))[0]
        t0 = np.array(t) + R0 @ c

        def cost(x):
            z = t0[2] * math.exp(x[5])
            a = depth(V, T, K, cv2.Rodrigues(np.array(x[:3]))[0] @ R0, np.array([t0[0] / t0[2] * z + x[3] * D, t0[1] / t0[2] * z + x[4] * D, z]), W, H)[1] >= 0
            return -float((a & M).sum() / max((a | M).sum(), 1))
        S = np.vstack([np.zeros(6), np.diag([.12, .12, .12, .03, .03, .06])])
        best = max(best, -minimize(cost, np.zeros(6), method="Nelder-Mead", options=dict(initial_simplex=S, maxfev=170, xatol=1e-3, fatol=2e-4)).fun)
    return best


def types(mask, candidates, progress=None, f=None, top=5):
    """candidates: [(種別, 値, 表示名)]。シルエットの一致度で並べる。f（焦点距離）があれば、上位の候補は向きと遠近を合わせ直して比べる。
    外形の作り込みは「あり」「なし」の近い方を使う（実物の弁ふた・ボルトの付き方は分からないため）"""
    q = norm(mask)
    if q is None:
        raise ValueError("対象物の範囲が小さすぎます")
    g = q[0]
    r = []
    for j, (t, v, nm) in enumerate(candidates):
        L = []
        for q in [v] + ([{**v, "ext": "なし"}] if v.get("ext") == "あり" else []):
            G = templates(t, q)["g"].astype("f4") / 255
            L.append((float(max(_iou(G, g).max(), _iou(G, g[::-1, ::-1]).max())), j, q))
        s = max(L, key=lambda q: q[0])
        r.append(dict(type=t, name=nm, score=s[0], v=L))
        if progress:
            progress((j + 1) / len(candidates) * (.5 if f else 1), f"{nm} と照合")
    r.sort(key=lambda x: -x["score"])
    if f:
        for j, x in enumerate(r[:top]):
            try:
                x["score"] = max(x["score"], *(_fine(mask, f, x["type"], q) for _, _, q in x["v"]))
            except ValueError:
                pass
            if progress:
                progress(.5 + .5 * (j + 1) / top, f"{x['name']} の向きを合わせて照合")
        r[:top] = sorted(r[:top], key=lambda x: -x["score"])
    return [dict(type=x["type"], name=x["name"], score=float(x["score"])) for x in r]


def auto_pose(img, f, mask, type_, values, tries=16, fs=.02, k=None):
    """シルエット候補を粗く合わせて絞り込み、上位だけを精密に合わせる。k: 同じカメラの写真で分かっているゆがみの補正係数"""
    from .fit import Photo, match_rate, _solve, _apply_pose
    from ..geom import feature_edges, fine_mesh, mesh_of
    G = (fine_mesh(type_, values), feature_edges(type_, values))
    Gc = (mesh_of(type_, values), G[1])

    def run(p, g, ws, n):
        for w in ws:
            for _ in range(n):
                d, *_ = _solve([p], g, [], [], [], [], None, w, 1.0, True, [p.f])
                _apply_pose(p, d[:8])
    base = Photo(img, f, [0, 0, 0], [0, 0, 1], f_sigma=.02, max_px=640, k=k)
    c = []
    for sc, r, t in poses(mask, f, type_, values, tries):
        p = copy.copy(base)
        p.r, p.t = np.array(r), np.array(t)
        try:
            run(p, Gc, (34, 24, 16, 10), 2)
            c.append((match_rate(p, *Gc, w=5, tol=2), sc, p.r, p.t))
        except Exception:
            continue
    c.sort(key=lambda x: -x[0])
    base = Photo(img, f, [0, 0, 0], [0, 0, 1], f_sigma=.02, max_px=1000, k=k)
    best = None
    for m0, sc, r, t in c[:3]:
        p = copy.copy(base)
        p.r, p.t = r.copy(), t.copy()
        try:
            run(p, G, (16, 11, 8, 6), 3)
            m = match_rate(p, *G, w=5, tol=2)
        except Exception:
            continue
        if best is None or m > best["rate"]:
            best = dict(rate=m, silhouette=sc, **p.pose_full())
        if m > .85:
            break
    if best is not None and fs > .03:                                    # 焦点距離が不明: 仮の値を振り、向きと一緒に合わせ直す
        b0 = best
        for k in (.72, .85, 1.0, 1.2, 1.45, 1.75):
            p = copy.copy(base)
            p.r, p.t = np.array(b0["rvec"], float), np.array(b0["tvec"], float) * [1, 1, k]
            p.f, p.fs = p.f * k, .12
            f0 = [p.f]
            try:
                for w, n in ((22, 3), (14, 3), (9, 3), (6, 3)):
                    for _ in range(n):
                        d, *_ = _solve([p], G, [], [], [], [], None, w, 1.0, False, f0)
                        _apply_pose(p, d[:8])
                m = match_rate(p, *G, w=5, tol=2)
            except Exception:
                continue
            if m > best["rate"]:
                best = dict(rate=m, silhouette=b0["silhouette"], **p.pose_full())
    if best is None:
        raise ValueError("自動の姿勢合わせに失敗しました。対応点を選ぶ方法を使ってください")
    return best
