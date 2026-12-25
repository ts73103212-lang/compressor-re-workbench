"""解析用ソフト（crwb）の CAD 部品を、アカデミーの 3D 検査で使う軽い形に書き出す。
使い方（リポジトリの最上位で、crwb の導入済み Python から）: python academy/tools/export_models.py
形式: 4 バイトの長さ + JSON の見出し + 頂点(int16×3) + 法線(int8×3) + 三角形(uint16/uint32) + 稜線(int16×3)
寸法は教育用の仮設定で、実製品の寸法ではない"""
import json, struct, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import crwb.parts.unit  # noqa: E402,F401  部品の登録
from crwb.core import REGISTRY, build_shape  # noqa: E402
from crwb.geom import tessellate  # noqa: E402

MODELS = {
    "rod": ("piston_rod", dict(d=70, L=720, d1=52, l1=170, d2=60, l2=120), 1.5e-3, .22),
    "impeller": ("impeller", dict(D2=360, b2=20, D1s=196, D1h=82, Lz=98, Z=17, bore=52), 1.6e-3, .3),
    "vessel": ("vessel", dict(Di=700, TL=1300, t=12, th=12, hs=460, dn1=100, z1=950, a1=180, dn2=80, dn3=50, z3=260, a3=90, dn6=300, z6=560, a6=-20), 1.5e-3, .35),
}


def export(name, type_, values, tol, ang):
    v = REGISTRY[type_].clean(values)
    s = build_shape(type_, v)
    m = tessellate(s, s.BoundingBox().DiagonalLength * tol, ang)
    b = np.array(m["bbox"]).reshape(2, 3)
    c, h = b.mean(0), (b[1] - b[0]).max() / 2
    q = lambda a: np.clip(np.round((a - c) / h * 32000), -32767, 32767).astype("<i2")
    p, n, t = q(m["v"]), np.round(m["n"] * 127).astype("i1"), m["t"].astype("<u4" if len(m["v"]) > 65535 else "<u2")
    e = [q(x) for x in m["e"]]
    seg = np.concatenate([np.stack([x[:-1], x[1:]], 1).reshape(-1, 3) for x in e if len(x) > 1])
    n = np.pad(n, ((0, 0), (0, 1)))
    head = dict(name=name, type=type_, values=v, center=c.tolist(), half=float(h), nv=len(p), nt=len(t), ns=len(seg), wide=len(m["v"]) > 65535)
    js = json.dumps(head, ensure_ascii=False).encode()
    js += b" " * (-(len(js) + 4) % 4)
    pad = lambda x: x + b"\0" * (-len(x) % 4)
    out = struct.pack("<I", len(js)) + js + pad(p.tobytes()) + n.tobytes() + pad(t.tobytes()) + seg.tobytes()
    f = ROOT / "academy/web/models" / f"{name}.bin"
    f.write_bytes(out)
    print(name, "頂点", len(p), "三角形", len(t), "KB", len(out) // 1024, "大きさ", np.round(b[1] - b[0]).tolist())


for k, a in MODELS.items():
    export(k, *a)
