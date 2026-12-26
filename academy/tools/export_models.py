"""解析用ソフト（crwb）の CAD 部品を、アカデミーの 3D 検査で使う軽い形に書き出す。
使い方（リポジトリの最上位で、crwb の導入済み Python から）: python academy/tools/export_models.py [名前 …]
形式: 4 バイトの長さ + JSON の見出し + 頂点(int16×3) + 法線(int8×3) + 三角形(uint16/uint32) + 稜線(int16×3)
寸法は教育用の仮設定で、実製品の寸法ではない"""
import json, struct, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cadquery as cq  # noqa: E402
import crwb.parts.unit as U  # noqa: E402  部品の登録
from crwb.core import REGISTRY, build_shape  # noqa: E402
from crwb.geom import tessellate  # noqa: E402

MODELS = {
    "rod": ("piston_rod", dict(d=70, L=720, d1=52, l1=170, d2=60, l2=120), 1.5e-3, .22),
    "impeller": ("impeller", dict(D2=360, b2=20, D1s=196, D1h=82, Lz=98, Z=17, bore=52), 1.6e-3, .3),
    "vessel": ("vessel", dict(Di=700, TL=1300, t=12, th=12, hs=460, dn1=100, z1=950, a1=180, dn2=80, dn3=50, z3=260, a3=90, dn6=300, z6=560, a6=-20), 1.5e-3, .35),
}


def flange(OD=250, t=28, d=120, D=175, h=18, pcd=210, n=8, dh=19):
    """初級の検査用: いんろう（はめあいの段）付きの穴あきフランジ。z=0 が背面、上が合わせ面"""
    w = cq.Workplane("XY").circle(OD / 2).extrude(t).faces(">Z").workplane().circle(D / 2).extrude(h).edges(">Z or <Z").chamfer(1.5)
    return w.faces("<Z").workplane().circle(d / 2).cutThruAll().faces("<Z").workplane().polarArray(pcd / 2, 360 / n / 2, 360, n).circle(dh / 2).cutThruAll().val()


def plate(L=1200, W=150, t=12):
    """初級の検査用: 材質の表示が消えた長い板。片端はガス切断のまま"""
    return cq.Workplane("XY").box(L, W, t, centered=(True, True, False)).edges("|Z").chamfer(.6).val()


OWN = {"flange": (flange, dict(OD=250, t=28, d=120, D=175, h=18, pcd=210, n=8, dh=19), 6e-4, .16), "plate": (plate, dict(L=1200, W=150, t=12), 2e-3, .5)}


def export(name, type_, values, tol, ang):
    v = REGISTRY[type_].clean(values) if isinstance(type_, str) else values
    s = build_shape(type_, v) if isinstance(type_, str) else type_(**v)
    write(name, type_ if isinstance(type_, str) else name, v, tessellate(s, s.BoundingBox().DiagonalLength * tol, ang))


# ---- 圧縮機ユニット（隠しステージ）。部品ごとに色と名前を持ち、外から見えない面は捨てて軽くする ----
KIND = {"base": ("架台", "#6f8790"), "pedestal": ("架台", "#6f8790"), "support": ("架台", "#6f8790"), "tray": ("計装", "#c9d3d4"), "jbox": ("計装", "#c9d3d4"), "panel": ("制御盤", "#d9d3c0"),
        "motor": ("主電動機", "#4f7f93"), "coupling": ("軸継手の覆い", "#e0b03a"), "vrecip": ("圧縮機", "#8fa9b0"), "bottle": ("脈動防止容器", "#a9b9bb"), "hx": ("冷却器", "#9db3a6"), "line": ("配管", "#c3cccc"), "tee": ("配管", "#c3cccc"),
        "valve": ("弁", "#5b7f6b"), "relief": ("安全弁", "#c8573f"), "filter": ("吸込フィルタ", "#b9b08f"), "gauge": ("計器", "#2f4c57"), "thermo": ("計器", "#2f4c57"), "transmitter": ("計器", "#2f4c57"), "boltset": ("ボルト", "#7d868a"), "studs": ("ボルト", "#7d868a")}


def outside(P, T, N, h=8.):
    """空間を 8 mm の升に分け、外側とつながった升に面している三角形だけを残す"""
    from scipy import ndimage
    lo = P.min(0) - 4 * h
    G = np.zeros(np.ceil((P.max(0) - lo) / h).astype(int) + 5, bool)
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    n = np.maximum(1, np.ceil(np.maximum.reduce([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - a, axis=1), np.linalg.norm(c - b, axis=1)]) / (h * .7))).astype(int)
    for k in np.unique(n):
        i = np.flatnonzero(n == k)
        u, w = np.meshgrid(np.arange(k + 1) / k, np.arange(k + 1) / k)
        u, w = u[u + w <= 1 + 1e-9], w[u + w <= 1 + 1e-9]
        for j in np.array_split(i, max(1, len(i) * len(u) // 2_000_000)):
            q = ((a[j, None] + (b - a)[j, None] * u[None, :, None] + (c - a)[j, None] * w[None, :, None] - lo) / h).astype(np.int32).reshape(-1, 3)
            G[q[:, 0], q[:, 1], q[:, 2]] = True
    lab, _ = ndimage.label(~G)
    out = lab == lab[0, 0, 0]
    keep = np.zeros(len(T), bool)
    nr = N[T].mean(1)
    for f in ((1 / 3, 1 / 3, 1 / 3), (.8, .1, .1), (.1, .8, .1), (.1, .1, .8)):
        m = a * f[0] + b * f[1] + c * f[2]
        for d in (6, 12, 20, 28):
            q = ((m + nr * d - lo) / h).astype(int)
            keep |= out[q[:, 0], q[:, 1], q[:, 2]]
    return keep


def export_unit(ref="unit_vrecip", name="unit"):
    u = U.get_unit(ref)
    V, _ = U._solve(u, {}, {})
    pl, acc = u.place(V), {}
    # 解析用の並びは「逆止弁 → 安全弁」。教材では、安全弁が圧縮機の側に来るように入れ替える（逆止弁が固着しても守れる位置）
    gap, vx, tx, end = 4.5, pl["v_ck"][0][0], pl["te2b"][0][0], pl["g_d7"][0][0]
    move = {k: vx - tx for k in ("te2b", "psv2", "g_psv2", "b_psv2")} | {"v_ck": (vx - V["te2b"]["L"] - gap) - vx}
    mid = vx - V["te2b"]["L"]
    move |= {k: mid - pl[k][0][0] for k in ("g_d6", "b_d6")}
    assert abs((vx + move["v_ck"]) - (vx - (tx + gap)) - end) < 1, "入れ替えた後の長さが合わない"
    for k, d in move.items():
        pl[k] = ((pl[k][0][0] + d, *pl[k][0][1:]), *pl[k][1:])
    for i, t, nm, *_ in u.parts:
        if t not in KIND:
            continue                                                   # ガスケット・管束・ケーブルは外から見えないか細すぎる
        s = build_shape(t, REGISTRY[t].clean(V[i]))
        bolt = t in ("boltset", "studs")
        m, M = tessellate(s, s.BoundingBox().DiagonalLength * (.03 if bolt else 8e-3), 1.6 if bolt else .8 if t in ("line", "tee", "valve", "relief") else .62), U.matrix(pl[i])
        g = acc.setdefault(KIND[t], [[], [], [], [], 0])
        g[0].append(m["v"] @ M[:3, :3].T + M[:3, 3]); g[1].append(m["n"] @ M[:3, :3].T); g[2].append(m["t"] + g[4]); g[4] += len(m["v"])
        if t in ("base", "motor", "vrecip", "bottle", "hx", "panel", "coupling"):
            g[3] += [e @ M[:3, :3].T + M[:3, 3] for e in m["e"]]
    P, N, T, E, tag, off = [], [], [], [], [], 0
    for k, (key, g) in enumerate(acc.items()):
        p = np.concatenate(g[0]); P.append(p); N.append(np.concatenate(g[1])); T.append(np.concatenate(g[2]) + off); E += g[3]; tag.append(np.full(len(T[-1]), k)); off += len(p)
    P, N, T, tag = map(np.concatenate, (P, N, T, tag))
    k = outside(P, T, N); T, tag = T[k], tag[k]
    use = np.unique(T); re = np.zeros(len(P), int); re[use] = np.arange(len(use)); P, N, T = P[use], N[use], re[T]
    groups = [dict(n=key[0], c=key[1], s=int(np.argmax(tag == i)) * 3, k=int((tag == i).sum()) * 3) for i, key in enumerate(acc) if (tag == i).any()]
    write(name, ref, dict(L=V["base"]["L"], W=V["base"]["W"]), dict(v=P, n=N, t=T, e=E, bbox=[*P.min(0), *P.max(0)]), groups)


def write(name, type_, v, m, groups=None):
    b = np.array(m["bbox"]).reshape(2, 3)
    c, h = b.mean(0), (b[1] - b[0]).max() / 2
    q = lambda a: np.clip(np.round((a - c) / h * 32000), -32767, 32767).astype("<i2")
    p, n, t = q(m["v"]), np.round(m["n"] * 127).astype("i1"), m["t"].astype("<u4" if len(m["v"]) > 65535 else "<u2")
    e = [q(x) for x in m["e"]]
    seg = np.concatenate([np.stack([x[:-1], x[1:]], 1).reshape(-1, 3) for x in e if len(x) > 1])
    n = np.pad(n, ((0, 0), (0, 1)))
    head = dict(name=name, type=type_, values=v, center=c.tolist(), half=float(h), nv=len(p), nt=len(t), ns=len(seg), wide=len(m["v"]) > 65535, **({"groups": groups} if groups else {}))
    js = json.dumps(head, ensure_ascii=False).encode()
    js += b" " * (-(len(js) + 4) % 4)
    pad = lambda x: x + b"\0" * (-len(x) % 4)
    out = struct.pack("<I", len(js)) + js + pad(p.tobytes()) + n.tobytes() + pad(t.tobytes()) + seg.tobytes()
    f = ROOT / "academy/web/models" / f"{name}.bin"
    f.write_bytes(out)
    print(name, "頂点", len(p), "三角形", len(t), "KB", len(out) // 1024, "大きさ", np.round(b[1] - b[0]).tolist())


if __name__ == "__main__":
    for k, a in {**MODELS, **OWN, "unit": None}.items():
        if len(sys.argv) > 1 and k not in sys.argv[1:]:
            continue
        export_unit() if k == "unit" else export(k, *a)
