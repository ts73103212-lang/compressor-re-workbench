"""ユニット全体の合成写真。標準の 3D から配管 1 本の経路だけを変えた「現物」を、仮想のカメラで描く。
python tests/unit_photos.py 保存先 [screw recip turbo]: 画面の通し試験（ui_route.js）が使う写真と正解の JSON を作る"""
import io, json, math, sys
from pathlib import Path
import cv2
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crwb.core import REGISTRY
from crwb.geom import mesh_of
from crwb.parts.unit import get_unit, matrix, resolve
from crwb.render import intrinsics, look_at, raster

W, H, F35 = 3000, 2250, 26
LINE = dict(screw="l_o1", recip="l_s2", turbo="l_d1")


def shifted(v, d=160.0):
    """中ほどの区間を平行にずらした経路（両端はそのまま、軸平行も保つ）。部品として成り立つものだけ"""
    P, best = np.array(v["path"], float), None
    n = len(P)
    for c in range(3):
        for i in range(1, n - 1):
            j = i
            while j + 1 < n and abs(P[j + 1, c] - P[i, c]) < 1:
                j += 1
            if j == i or j > n - 2 or abs(P[i - 1, c] - P[i, c]) < 1:       # 端の点を動かさずに、同じ座標の区間をまとめて動かせる所だけ
                continue
            for s in (d, -d, d * .6, -d * .6):
                Q = P.copy()
                Q[i:j + 1, c] += s
                try:
                    REGISTRY["line"].clean({**v, "path": Q.tolist()})
                except ValueError:
                    continue
                if best is None or j - i > best[0]:
                    best = (j - i, Q)
                break
    return best and best[1]


def machine(u, change=None):
    """部品ごとの三角形と稜線（ユニット座標）。change: {iid: 経路}"""
    U = get_unit("unit_" + u)
    V, _ = resolve("unit_" + u, {})
    for i, P in (change or {}).items():
        V[i] = {**V[i], "path": np.asarray(P).tolist()}
    pl, out = U.place(V), {}
    for i, t, *_ in U.parts:
        m, M = mesh_of(t, V[i]), np.asarray(matrix(pl[i]))
        f = lambda q: np.asarray(q, float) @ M[:3, :3].T + M[:3, 3]
        out[i] = dict(v=f(m["v"]), t=m["t"], e=[f(e) for e in m["e"]], c=REGISTRY[t].color, type=t)
    return out, V


def camera(M, az, el, near=1.0):
    A = np.vstack([q["v"] for q in M.values()])
    lo, hi = A.min(0), A.max(0)
    c, f = (lo + hi) / 2, F35 / 43.2666 * math.hypot(W, H)
    d = np.linalg.norm(hi - lo) / 2 / math.sin(math.atan(H / 2 / f)) * near
    a, b = math.radians(az), math.radians(el)
    R, t = look_at(c + d * np.array([math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)]), c)
    return R, t, f


WIDE = (-.10, .03)                                                       # スマホの広角（35mm 換算 26 mm）に相当するたる形のゆがみ（仮定値。隅で約 6%、110 画素）。一般的な式 K1, K2


def bend(cam, uv, K=(0, 0)):
    """ゆがみの無い画素 → ゆがんだ写真の画素（補正の計算とは別の式）"""
    from crwb.rev.lens import distort
    return distort(uv, K, cam[2], W, H) if any(K) else uv


def warp(im, cam, K):
    """ゆがみの無い画像から、ゆがんだ写真を作る（逆変換は OpenCV の反復計算）"""
    y, x = np.mgrid[0:H, 0:W].astype("f4")
    A = intrinsics(cam[2], W, H)
    m = cv2.undistortPoints(np.stack([x + .5, y + .5], -1).reshape(-1, 1, 2).astype("f8"), A, np.array([K[0], K[1], 0, 0.0]), P=A).reshape(H, W, 2).astype("f4") - .5
    return cv2.remap(im.astype("f4"), m, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def shoot(M, cam, seed=0, K=(0, 0)):
    """JPEG（EXIF に焦点距離）と深度（深度はゆがみの無い画像の位置）"""
    from PIL import Image
    R, t, f = cam
    V, T, C, n = [], [], [], 0
    for q in M.values():
        V.append(q["v"])
        T.append(q["t"] + n)
        n += len(q["v"])
        h = q["c"].lstrip("#")
        C.append(np.tile([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], (len(q["t"]), 1)))
    V = np.vstack(V)
    lo, hi = V.min(0), V.max(0)
    g = np.array([[x, y, lo[2] - .5] for x in (lo[0] - 3000, hi[0] + 3000) for y in (lo[1] - 3000, hi[1] + 3000)])
    T.append(np.array([[0, 1, 3], [0, 3, 2]]) + n)
    C.append(np.full((2, 3), .62))
    bg = np.linspace(176, 206, H)[:, None, None] * np.ones((H, W, 3))
    im, z = raster(np.vstack([V, g]), np.vstack(T), np.vstack(C), intrinsics(f, W, H), R, t, W, H, bg.astype("f4"), spec=.15, amb=.42)
    rng = np.random.default_rng(seed)
    im = cv2.GaussianBlur(warp(im, cam, K) if any(K) else im, (0, 0), 1.0) + rng.normal(0, 3, im.shape)
    o, ex, b = Image.fromarray(cv2.cvtColor(np.clip(im, 0, 255).astype("u1"), cv2.COLOR_BGR2RGB)), Image.Exif(), io.BytesIO()
    ex[0x010F] = "Synthetic"
    ex.get_ifd(0x8769)[0xA405] = F35
    o.save(b, "JPEG", quality=92, exif=ex)
    return b.getvalue(), z


def px(cam, P):
    R, t, f = cam
    q = np.atleast_2d(P) @ R.T + t
    return np.c_[f * q[:, 0] / q[:, 2] + W / 2, f * q[:, 1] / q[:, 2] + H / 2], q[:, 2]


def corners(M, cam, z, n=8, skip=()):
    """写真に写っている箱の角（直線の稜線が 3 本以上集まる点）のうち、互いに離れた n 点（現物と 3D の対応点に使う）"""
    E = np.vstack([e[[0, -1]] for i, q in M.items() if i not in skip and q["type"] not in ("line", "tubing", "cable", "boltset", "studs", "gasket") for e in q["e"] if len(e) == 2 and np.linalg.norm(e[1] - e[0]) > 8])
    E, k = np.unique(E.round(1), axis=0, return_counts=True)
    E = E[k >= 3]
    uv, d = px(cam, E)
    k = (uv[:, 0] > 60) & (uv[:, 0] < W - 60) & (uv[:, 1] > 60) & (uv[:, 1] < H - 60)
    E, uv, d = E[k], uv[k], d[k]
    k = [bool((z[int(v) - 3:int(v) + 4, int(u) - 3:int(u) + 4] > a - 4).any() and z[int(v) - 3:int(v) + 4, int(u) - 3:int(u) + 4].min() > a - 25) for (u, v), a in zip(uv, d)]
    E, uv = E[k], uv[k]
    i = [int(np.argmin(uv.sum(1)))]
    while len(i) < min(n, len(E)):                                       # 画像と空間の両方で離れた点を順に選ぶ
        s = np.min([np.linalg.norm(uv - uv[j], axis=1) / W + np.linalg.norm(E - E[j], axis=1) / np.ptp(E, axis=0).max() for j in i], axis=0)
        i.append(int(s.argmax()))
    return E[i], uv[i]


def views(u, n=2, K=(0, 0), near=.95):
    """現物（配管 1 本の経路が違う）を撮った写真。経路の折れ点がなるべく多く見える向きを選ぶ。
    K: レンズのゆがみ。near: 撮影距離の倍率（.62 で、ユニットが画面いっぱいに写る）"""
    iid = LINE[u]
    std, V = machine(u)
    true = shifted(V[iid])
    M, _ = machine(u, {iid: true})
    small = []
    for az in range(0, 360, 30):                                         # 小さく描いて、対象の配管がよく見える向きを探す
        R, t, f = camera(M, az, 24, .95)
        from crwb.render import depth
        A, T, k = np.vstack([q["v"] for q in M.values()]), [], 0
        for q in M.values():
            T.append(q["t"] + k)
            k += len(q["v"])
        own = np.concatenate([np.full(len(q["t"]), i == iid) for i, q in M.items()])
        s = 400 / W
        _, tid = depth(A, np.vstack(T), intrinsics(f * s, W * s, H * s), R, t, 400, int(H * s))
        small.append((int(own[tid[tid >= 0]].sum()), az))
    best = max(((a[0] + b[0], a[1], b[1]) for a in small for b in small if 30 <= (b[1] - a[1]) % 360 <= 60), key=lambda q: q[0])[1:]
    out = []
    for k, az in enumerate(best[:n]):
        c = camera(M, az, 20 + 8 * k, near)
        jpg, z = shoot(M, c, k, K)
        P, uv = corners(M, c, z, 8, {iid})
        out.append(dict(jpg=jpg, cam=c, P=P, uv=bend(c, uv, K), path=bend(c, px(c, true)[0], K), az=az))
    return iid, np.array(V[iid]["path"], float), true, out


if __name__ == "__main__":
    wide = "--lens" in sys.argv                                          # 広角のゆがみを付け、近くから撮る
    A = [a for a in sys.argv[1:] if a != "--lens"]
    d = Path(A[0])
    d.mkdir(parents=True, exist_ok=True)
    for u in A[1:] or LINE:
        iid, std, true, vs = views(u, K=WIDE, near=.62) if wide else views(u)
        for k, v in enumerate(vs):
            (d / f"{u}_{k + 1}.jpg").write_bytes(v["jpg"])
        (d / f"{u}.json").write_text(json.dumps(dict(iid=iid, std=std.tolist(), true=true.tolist(), views=[dict(P=v["P"].tolist(), uv=v["uv"].tolist(), path=v["path"].tolist(), cam=dict(rvec=cv2.Rodrigues(v["cam"][0])[0].ravel().tolist(), tvec=v["cam"][1].tolist(), f=v["cam"][2], h=H)) for v in vs])))
        print(u, iid, len(true), "点", [v["az"] for v in vs], flush=True)
