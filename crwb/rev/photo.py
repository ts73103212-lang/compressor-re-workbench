"""写真の読込み、マーカー検出、平面上の計測"""
from __future__ import annotations
import io, math
import cv2
import numpy as np

DICT = cv2.aruco.DICT_4X4_50


def load(data: bytes):
    """戻り: BGR 画像（EXIF の向きを反映）, 焦点距離[px] or None, 情報"""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        im = Image.open(io.BytesIO(data))
        ex = im.getexif()
        sub = ex.get_ifd(0x8769)
        im = ImageOps.exif_transpose(im).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValueError("画像として読めません。JPEG / PNG / TIFF / BMP を指定してください（HEIC は JPEG に変換してください）")
    w, h = im.size
    if min(w, h) < 200:
        raise ValueError("画像が小さすぎます（短辺 200 画素以上）")
    if max(w, h) > 6000:
        im.thumbnail((6000, 6000))
        w, h = im.size
    f35 = sub.get(0xA405)
    f = float(f35) / 43.2666 * math.hypot(w, h) if f35 else None
    info = dict(camera=" ".join(str(ex.get(k, "")).strip("\x00 ") for k in (0x010F, 0x0110)).strip(), f35=float(f35) if f35 else None, date=str(sub.get(0x9003, "") or ""), w=w, h=h)
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), f, info


def focal(f, w, h):
    """焦点距離が不明なら画角約 65°相当を仮定。戻り: f, 相対σ"""
    return (f, .02) if f else (.8 * max(w, h), .25)


def markers(img):
    """ArUco 4x4 マーカーを検出（隅は左上から時計回り）"""
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    c, ids, _ = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(DICT), p).detectMarkers(img)
    return [] if ids is None else [dict(id=int(i), c=q[0].astype(float).tolist()) for q, i in zip(c, ids.ravel())]


SHEET = dict(size=40.0, pos={0: (20, 20), 1: (150, 20), 2: (20, 237), 3: (150, 237)})      # A4 縦の台紙。左上基準 [mm]


def marker_sheet(path):
    """印刷用の台紙（A4・4 マーカー・確認用 100 mm スケール）"""
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import mm
    from ..draw.export import pdf_fonts
    f0, f1, _ = pdf_fonts()
    c = canvas.Canvas(str(path), pagesize=(210 * mm, 297 * mm))
    d = cv2.aruco.getPredefinedDictionary(DICT)
    s = SHEET["size"]
    for i, (x, y) in SHEET["pos"].items():
        g = cv2.aruco.generateImageMarker(d, i, 6)
        u = s / 6
        for r in range(6):
            for q in range(6):
                if g[r, q] < 128:
                    c.rect((x + q * u) * mm, (297 - y - (r + 1) * u) * mm, u * mm * 1.002, u * mm * 1.002, stroke=0, fill=1)
        c.setFont(f0, 8)
        c.drawString(x * mm, (297 - y - s - 5) * mm, f"ID {i}   {s:g} mm")
    c.setFont(f1, 13)
    c.drawCentredString(105 * mm, 190 * mm, "撮影用スケール台紙")
    c.setFont(f0, 9)
    for k, t in enumerate(("拡大縮小なし（100%）で印刷し、下の線が 100 mm あることを定規で確認する。", "計測したい面と同じ平面に置く。段差があると寸法がずれる。", "4 個のマーカーがすべて写り、画面の 1/5 以上の大きさになるように撮る。")):
        c.drawCentredString(105 * mm, (180 - 6 * k) * mm, t)
    c.setLineWidth(.8)
    c.line(55 * mm, 140 * mm, 155 * mm, 140 * mm)
    for x in range(0, 101, 10):
        c.line((55 + x) * mm, 140 * mm, (55 + x) * mm, (143 if x % 50 else 146) * mm)
    c.drawCentredString(105 * mm, 132 * mm, "100 mm")
    c.save()


def plane_from_markers(ms, size=None):
    """検出マーカーから平面のホモグラフィ（画像→mm）。台紙なら 4 個すべてを使う"""
    A, B = [], []
    sheet = [m for m in ms if m["id"] in SHEET["pos"]]
    s = size or SHEET["size"]
    if len(sheet) >= 2 and not size:
        for m in sheet:
            x, y = SHEET["pos"][m["id"]]
            A += m["c"]
            B += [(x, y), (x + s, y), (x + s, y + s), (x, y + s)]
    elif ms:
        A += ms[0]["c"]
        B += [(0, 0), (s, 0), (s, s), (0, s)]
    else:
        raise ValueError("マーカーが見つかりません")
    return plane(A, B)


def plane(img_pts, mm_pts):
    A, B = np.array(img_pts, float), np.array(mm_pts, float)
    if len(A) < 4:
        raise ValueError("基準点は 4 点必要です")
    H, _ = cv2.findHomography(A, B, 0)
    if H is None or abs(np.linalg.det(H)) < 1e-15:
        raise ValueError("基準点が一直線に並んでいます")
    e = np.linalg.norm(to_plane(H, A) - B, axis=1)
    return dict(H=H.tolist(), rms=float(np.sqrt((e ** 2).mean())), n=len(A), src=A.tolist(), dst=B.tolist())


def to_plane(H, p):
    p = np.asarray(p, float).reshape(-1, 2)
    q = np.c_[p, np.ones(len(p))] @ np.asarray(H).T
    return q[:, :2] / q[:, 2:]


def _mc(pl, pts, fn, spx=.7, n=300):
    """クリック誤差と基準点の誤差をモンテカルロで寸法に伝える"""
    rng = np.random.default_rng(0)
    src, dst = np.array(pl["src"]), np.array(pl["dst"])
    v = []
    for _ in range(n):
        H, _m = cv2.findHomography(src + rng.normal(0, .35, src.shape), dst, 0)
        if H is None:
            continue
        try:
            v.append(fn(to_plane(H, np.asarray(pts) + rng.normal(0, spx, np.shape(pts)))))
        except Exception:
            pass
    return float(np.std(v)) if len(v) > 20 else float("nan")


def distance(pl, a, b):
    fn = lambda q: float(np.linalg.norm(q[1] - q[0]))
    v = fn(to_plane(pl["H"], [a, b]))
    return dict(value=v, sigma=math.hypot(_mc(pl, [a, b], fn), .002 * v))


def _circle(q):
    A = np.c_[2 * q, np.ones(len(q))]
    x, *_ = np.linalg.lstsq(A, (q ** 2).sum(1), rcond=None)
    return x[:2], math.sqrt(x[2] + x[0] ** 2 + x[1] ** 2)


def circle(pl, pts):
    if len(pts) < 3:
        raise ValueError("円周上の点は 3 点以上必要です（5 点以上を推奨）")
    q = to_plane(pl["H"], pts)
    c, r = _circle(q)
    fn = lambda q: 2 * _circle(q)[1]
    back = np.linalg.inv(np.array(pl["H"]))
    th = np.linspace(0, 2 * np.pi, 73)
    return dict(value=2 * r, sigma=math.hypot(_mc(pl, pts, fn), .002 * r), center=c.tolist(), fit=float(np.sqrt(((np.linalg.norm(q - c, axis=1) - r) ** 2).mean())), curve=to_plane(back, c + r * np.c_[np.cos(th), np.sin(th)]).tolist())


def snap(img, p, r=12):
    """クリック位置を最も強い輪郭の角・線へ寄せる"""
    h, w = img.shape[:2]
    x, y = p
    x0, y0, x1, y1 = max(int(x) - r, 0), max(int(y) - r, 0), min(int(x) + r + 1, w), min(int(y) + r + 1, h)
    g = cv2.GaussianBlur(cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype("f4"), (0, 0), 1)
    m = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    yy, xx = np.mgrid[y0:y1, x0:x1]
    s = m * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * (r / 2.2) ** 2))
    i = np.unravel_index(s.argmax(), s.shape)
    if m[i] < 20:
        return [float(x), float(y)], False
    return [float(xx[i]) + .5, float(yy[i]) + .5], True


def count_periodic(img, pl_or_H, center, radius, kmax=60):
    """中心と半径を指定した円周上の濃淡から、穴数・羽根枚数を推定する（自己相関）"""
    n = 1440
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    H = np.linalg.inv(np.array(pl_or_H))
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), 1.2).astype("f4")
    pr = []
    for rr in np.linspace(.985, 1.015, 5):
        q = to_plane(H, np.asarray(center) + radius * rr * np.c_[np.cos(th), np.sin(th)]).astype("f4")
        pr.append(cv2.remap(g, q[:, 0].reshape(1, -1), q[:, 1].reshape(1, -1), cv2.INTER_LINEAR)[0])
    s = np.mean(pr, 0)
    s = s - np.convolve(np.r_[s, s, s], np.ones(n // 3) / (n // 3), "same")[n:2 * n]
    F = np.abs(np.fft.rfft(s)) ** 2
    e = []
    for k in range(3, kmax):
        e.append((float(sum(F[k * j] / j ** .3 for j in range(1, 6) if k * j < len(F)) - .5 * sum(F[k * j // 2] for j in (1, 3, 5) if k % 2 == 0)), k))
    e.sort(reverse=True)
    tot = sum(max(a, 0) for a, _ in e[:8]) or 1
    return dict(count=e[0][1], conf=float(max(e[0][0], 0) / tot), others=[k for _, k in e[1:4]])
