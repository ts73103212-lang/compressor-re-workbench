"""案内役の絵（4 向き × 2 人の一覧画像）を切り抜き、背景を透明にして web/img に入れる。
使い方: python tools/cut_guides.py 元の画像 [高さpx]"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as nd
src, H = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 460
im = np.asarray(Image.open(src).convert("RGB")).astype(float)
h, w = im.shape[:2]
light = im.min(2) > 238
lab, _ = nd.label(light)
edge = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
bg = np.isin(lab, edge[edge > 0])                                       # 外側とつながった白だけを背景とする（ヘルメットや作業着の白は残す）
near = nd.binary_dilation(bg, iterations=2) & ~bg
a = np.where(bg, 0., 1.)
a[near] = np.clip((254 - im[near].min(1)) / (254 - 40), 0, 1)           # 輪郭のにじみから、白を抜く
rgb = im.copy()
k = near & (a > .02)
rgb[k] = np.clip((im[k] - 254 * (1 - a[k, None])) / a[k, None], 0, 255)
out = np.dstack([rgb, a * 255]).astype(np.uint8)
D = Path(__file__).resolve().parents[1] / "web/img"
D.mkdir(exist_ok=True)
for r, who in enumerate(("kai", "mina")):
    for c, pose in enumerate(("front", "turn", "side", "back")):
        q = out[r * h // 2:(r + 1) * h // 2, c * w // 4:(c + 1) * w // 4]
        ys, xs = np.where(q[..., 3] > 8)
        p = Image.fromarray(q[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
        p = p.resize((round(p.width * H / p.height), H), Image.LANCZOS)
        f = D / f"{who}-{pose}.webp"
        p.save(f, quality=84, method=6)
        print(f.name, p.size, f.stat().st_size // 1024, "KB")
