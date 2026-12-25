"""部品の応力解析・固有値解析の実行（別プロセスで呼ぶ）"""
from __future__ import annotations
import math, time
import numpy as np
from scipy.spatial import cKDTree
from ..core import REGISTRY, build_shape
from ..geom import mesh_of, sample_surface
from ..standards import MATERIALS, allowable
from .mesh import quality as elem_quality, surface, tet_mesh
from .solid import Model, mises, principal, shape_t6

QUALITY = {"coarse": 1.45, "normal": 1.0, "fine": .7}


def cases(type_, values, op):
    v = REGISTRY[type_].clean(values)
    return [dict(name=c.name, note=c.note, fixed=[g.name for g, _ in c.fixed], pressure=[dict(name=g.name, p=p) for g, p in c.pressure], force=[dict(name=g.name, F=list(f)) for g, f in c.force], omega=c.omega) for c in REGISTRY[type_].load_cases(v, op)]


def auto_size(shape, type_=""):
    bb = shape.BoundingBox()
    vol, area = shape.Volume(), shape.Area()
    t = 2 * vol / area                                       # 平均肉厚の目安
    n = lambda k: (vol / .118 / k) ** (1 / 3)                # 要素数 k 個になる寸法
    return min(bb.DiagonalLength / 12, n(14000), max(1.1 * t, n(45000)))


def excluded_note(nbad, cut, smax, sy):
    """形の悪い要素のために評価から除いた応力が、表示する最大値より 1 割以上高い時の警告"""
    if not nbad or cut <= 1.1 * smax:
        return None
    s = f"形の悪い要素に接する {nbad} 節点を最大応力の評価から除いています。除いた所の最大は {cut:.0f} MPa（表示の最大は {smax:.0f} MPa）です。"
    return s + ("降伏点を超えているため、「適合」でも、この部分は細かいメッシュか別のソフトで必ず確認してください" if cut > sy else "「細かい」で再計算し、値が落ち着くか確認してください")


def analyze(type_, values, op, material, case=0, quality="normal", custom=None, modal=0, scale=1.0, progress=None, h=None, keep=True):
    """戻り: dict(summary, X, T(表面三角形), vm, u, p1 ...)。custom: 利用者が面を選んで指定した条件"""
    say = progress or (lambda f, s: None)
    t0 = time.time()
    cls = REGISTRY[type_]
    if cls.nocalc:
        raise ValueError(f"{cls.name}は応力解析の対象外です（判定できない）。{cls.nocalc}")
    full = cls.clean(values)
    v = cls.clean(cls.solver_values(full))                               # リブ・ふたなどの作り込みを外した形
    mat = MATERIALS[material]
    say(.05, "形状を準備しています")
    shape = build_shape(type_, v)
    h = (h or auto_size(shape)) * QUALITY[quality]
    say(.12, f"メッシュを作成しています（要素寸法 約 {h:.0f} mm）")
    X, E, h = tet_mesh(shape, h, curv={"coarse": 8, "normal": 10, "fine": 14}[quality], max_nodes={"coarse": 120000, "normal": 200000, "fine": 330000}[quality])
    F6 = surface(E)
    M = Model(X, E, mat)
    X = M.X
    # 2 次要素の面心（曲面上に載る）と法線
    N6, dN6 = shape_t6(1 / 3, 1 / 3)
    c = np.einsum("i,eia->ea", N6, X[F6])
    J = np.einsum("eia,ib->eab", X[F6], dN6)
    n = np.cross(J[:, :, 0], J[:, :, 1])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    fixed = np.zeros((M.n, 3), bool)
    basis = None
    warn, applied = [], []
    face_id = None
    if custom and (custom.get("items") or modal):
        tess = mesh_of(type_, full)                                      # 面の番号は、画面に出ている形のもの
        p, pn, ti = sample_surface(tess, 120000)
        face_id = tess["f"][ti][cKDTree(p).query(c)[1]]
        lc = None
        omega, grav = custom.get("omega", 0) * 2 * math.pi / 60, (0, 0, -9.81) if custom.get("gravity") else (0, 0, 0)
        name, note = "利用者指定", ""
        groups = []
        for it in custom.get("items") or []:
            m = np.isin(face_id, it["faces"])
            nm = "面 " + ", ".join(str(i + 1) for i in it["faces"][:6])
            groups.append((it["kind"], nm, m, it.get("value")))
    else:
        lcs = cls.load_cases(v, op)
        if not lcs:
            raise ValueError("この部品には標準の荷重条件がありません。面を選んで条件を指定してください")
        lc = lcs[min(case, len(lcs) - 1)]
        omega, grav, name, note = lc.omega, lc.gravity, lc.name, lc.note
        groups = [("fix", g.name, g.sel(c, n), code) for g, code in lc.fixed] + [("pressure", g.name, g.sel(c, n), p) for g, p in lc.pressure] + [("force", g.name, g.sel(c, n), f) for g, f in lc.force]
    if v != full:
        note = (note + "。" if note else "") + "外形の作り込み（リブ・ふたなど）は計算に含めていない"
    F = M.body(omega, lc.axis if lc else (0, 0, 1), grav) if omega or any(grav) else np.zeros((M.n, 3))
    tag = np.zeros(len(F6), "i1")
    for kind, nm, m, val in groups:
        if not m.any():
            warn.append(f"「{nm}」に該当する面が見つからず、この条件は適用されていません")
            continue
        f = F6[m]
        ar = M.area(f)
        nd = np.unique(f)
        if kind == "fix":
            tag[m] = 1
            if val == "tz":
                basis = np.tile(np.eye(3), (M.n, 1, 1)) if basis is None else basis
                a = np.arctan2(X[nd, 1], X[nd, 0])
                basis[nd] = np.stack([np.c_[np.cos(a), np.sin(a), 0 * a], np.c_[-np.sin(a), np.cos(a), 0 * a], np.c_[0 * a, 0 * a, 0 * a + 1]], 1)
                fixed[nd, 1:] = True
                val = "周方向・軸方向を拘束"
            else:
                val = val or "xyz"
                for k, ax in enumerate("xyz"):
                    if ax in val:
                        fixed[nd, k] = True
                val = "固定"
            applied.append(dict(kind="固定", name=nm, area=ar, val=val))
        elif kind == "pressure":
            tag[m] = 2
            F += M.traction(f, float(val))
            applied.append(dict(kind="圧力", name=nm, area=ar, val=f"{float(val):.3f} MPa"))
        else:
            tag[m] = 3
            fv = np.array(val, float)
            F += M.traction(f, t=fv / ar)
            applied.append(dict(kind="荷重", name=nm, area=ar, val="(" + ", ".join(f"{q / 1000:.2f}" for q in fv) + ") kN"))
    if omega:
        applied.append(dict(kind="回転", name="全体", area=0, val=f"{omega * 60 / 2 / math.pi:.0f} rpm"))
    if not fixed.any() and not modal:
        raise ValueError("固定面がありません。" + " ".join(warn))
    T = F6
    sn = np.unique(T)
    ren = np.zeros(M.n, int)
    ren[sn] = np.arange(len(sn))
    sub = T[:, [0, 3, 5, 3, 1, 4, 5, 4, 2, 3, 4, 5]].reshape(-1, 3)      # 6 節点 → 4 三角形
    out = dict(X=X[sn].astype("f4"), T=ren[sub].astype("i4"), tag=np.repeat(tag, 4))
    base = dict(type=type_, case=name, note=note, material=material, nodes=int(M.n), elems=int(len(E)), h=float(h), mass=M.mass, applied=applied, warn=warn)
    if modal:
        say(.4, f"固有値を計算しています（節点 {M.n:,}）")
        f, Q = M.modes(fixed if (basis is None) else np.zeros_like(fixed), modal)
        Q = Q[sn] / np.maximum(np.abs(Q).max(axis=(0, 1)), 1e-30)
        out["modes"] = np.transpose(Q, (2, 0, 1)).astype("f4")
        N1 = op.get("rpm", 0) / 60
        base.update(kind="modal", freqs=[float(x) for x in f], free=bool(not fixed.any() or basis is not None), time=time.time() - t0, rpm=op.get("rpm", 0),
                    near=[dict(mode=i + 1, order=k, f=float(x)) for i, x in enumerate(f) for k in (1, 2, 3, 4) if N1 and abs(x / (N1 * k) - 1) < .1])
        out["summary"] = base
        return out
    say(.35, f"連立方程式を解いています（節点 {M.n:,} / 要素 {len(E):,}）")
    u, R = M.solve(F, fixed, basis)
    say(.8, "応力を評価しています")
    S, zz = M.stress(u)
    vm = mises(S)
    pr = principal(S[sn])
    d = np.linalg.norm(u, axis=1)
    # 固定部の特異点を除いた最大
    fx = np.nonzero(fixed.any(1))[0]
    away = np.ones(M.n, bool)
    if len(fx) and basis is None:
        away = cKDTree(X[fx]).query(X, distance_upper_bound=1.6 * h)[0] > 1.5 * h
        if not away.any():
            away[:] = True
    q, j = elem_quality(X, E)
    bad = np.zeros(M.n, bool)
    bad[np.unique(E[(q < .04) | (j < .1)])] = True                       # つぶれた要素に接する節点の応力は最大値の評価に使わない
    if not (away & ~bad).any():
        bad[:] = False
    near, away = away, away & ~bad
    i_all, i_aw = int(vm.argmax()), int(np.where(away, vm, -1).argmax())
    sy, su = mat["sy"], mat["su"]
    hydro = "耐圧" in name or "115%" in name
    al = min(.9 * sy, su / 1.5) if hydro and not mat.get("brittle") else allowable(material)
    rot = omega > 0
    if rot:
        al = sy / 1.5
    smax = float(vm[i_aw])
    p1max = float(pr[:, 2].max())
    crit = "相当応力(von Mises)"
    if mat.get("brittle"):
        smax, crit = float(np.where(away[sn], pr[:, 2], -1).max()), "最大主応力(鋳鉄)"
    cut = float(np.where((near & bad)[sn], pr[:, 2], -1).max()) if mat.get("brittle") else float(np.where(near & bad, vm, -1).max())
    p99 = float(np.percentile(vm[away], 99.5))
    # 局所（ピーク）応力は 1 次応力の許容値ではなく降伏で見る
    sf_y = sy / max(smax, 1e-9)
    rf = -R.sum(0)
    out.update(vm=vm[sn].astype("f4"), u=u[sn].astype("f4"), p1=pr[:, 2].astype("f4"), p3=pr[:, 0].astype("f4"))
    gen = p99 <= al
    pk = smax <= sy
    base.update(kind="static", nbad=int(bad.sum()), vmax=smax, vmax_all=float(vm[i_all]), pos=X[i_aw].tolist(), pos_all=X[i_all].tolist(), p99=p99, p1max=p1max, umax=float(d.max()), allow=al, sy=sy, su=su, sf=sf_y, criterion=crit, zz=zz, reaction=rf.tolist(),
                balance=float(np.linalg.norm(F.sum(0) + R.sum(0)) / max(np.linalg.norm(F, axis=1).sum(), 1e-9)), fatigue=float(1 / max(smax / 2 / mat["sf"] + smax / 2 / su, 1e-9)),
                state="ok" if gen and pk else ("warn" if pk else "ng"), time=time.time() - t0)
    w = excluded_note(int(bad.sum()), cut, smax, sy)
    if w:
        warn.append(w)
    if zz > .2:
        warn.append(f"離散化誤差の指標が {zz * 100:.0f}% と大きめです。「細かい」で再計算し、最大応力の変化を確認してください")
    out["summary"] = base
    say(1, "完了")
    return out
