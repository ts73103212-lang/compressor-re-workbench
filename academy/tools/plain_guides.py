"""テスト版（build_standalone.js --trial）用に、案内役のヘルメットの会社名を消した絵を作る。
使い方: python3 tools/plain_guides.py （Pillow と numpy が要る。出力は web/img/plain/）"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

D = Path(__file__).resolve().parent.parent / "web/img"
# 会社名が見えるのは正面と斜めだけ。(左, 上, 右, 下)
BOX = {"front": (66, 40, 170, 71), "turn": (102, 34, 194, 68)}

(D / "plain").mkdir(exist_ok=True)
for who in ("kai", "mina"):
    for v, (x0, y0, x1, y1) in BOX.items():
        im = Image.open(D / f"{who}-{v}.webp").convert("RGBA")
        a = np.array(im)
        c = a[y0:y1, x0:x1].astype(int)
        ink = (c[..., 2] - c[..., 0] > 30).astype("uint8") * 255
        ink = np.array(Image.fromarray(ink).filter(ImageFilter.MaxFilter(5))) > 0
        ink &= (c[..., :3].max(-1) > 90) | (c[..., 2] - c[..., 0] > 30)  # 輪郭の黒い線は残す
        c[ink, :3] = np.median(c[~ink & (c[..., :3].min(-1) > 225)][:, :3], axis=0)
        a[y0:y1, x0:x1] = c
        Image.fromarray(a.astype("uint8")).save(D / f"plain/{who}-{v}.webp", quality=88, method=6)
