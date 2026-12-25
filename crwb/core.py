"""パラメトリック部品の共通基盤"""
from __future__ import annotations
import functools, hashlib, json, math
from dataclasses import dataclass, field, asdict
import cadquery as cq

# 寸法の出所。σ は既定の相対標準偏差
SOURCES = {
    "manual": ("実測", 0.001), "drawing": ("図面", 0.0015), "scan": ("点群", 0.003), "photo": ("写真", 0.01),
    "ai": ("AI推定", 0.15), "standard": ("規格推論", 0.001), "linked": ("連動", 0.0), "assumed": ("仮定", 0.10),
    "optimized": ("最適化", 0.0)}


@dataclass(frozen=True)
class P:
    key: str
    label: str
    default: object
    lo: float = 0
    hi: float = 0
    unit: str = "mm"
    group: str = "主要寸法"
    kind: str = "float"          # float / int / choice / path（経路点 [[x,y,z],...]）
    choices: tuple = ()
    tip: str = ""
    snap: str = ""               # 規格推論の丸め先: plate / bolt_hole / dn / int / r

    def coerce(self, v):
        if self.kind == "choice":
            for c in self.choices:
                if str(c) == str(v):
                    return c
            for c in self.choices:                                       # 画面からは 100.0 が 100 で届く
                try:
                    if not isinstance(c, str) and float(c) == float(v):
                        return c
                except (TypeError, ValueError):
                    pass
            raise ValueError(f"{self.label}: 選択肢にない値です ({v})")
        if self.kind == "path":
            return coerce_path(self.label, v)
        v = float(v)
        if not math.isfinite(v):
            raise ValueError(f"{self.label}: 数値ではありません")
        if v < self.lo or v > self.hi:
            raise ValueError(f"{self.label}: {self.lo:g}〜{self.hi:g} {self.unit} の範囲で入力してください（入力値 {v:g}）")
        return int(round(v)) if self.kind == "int" else v


def coerce_path(label, v):
    """経路点。文字列「x, y, z; x, y, z」または [[x,y,z],...] を受け取る"""
    try:
        if isinstance(v, str):
            v = [[float(a) for a in r.replace(",", " ").split()] for r in v.replace("\n", ";").split(";") if r.strip()]
        q = [[round(float(a), 1) + 0.0 for a in r] for r in v]
    except (TypeError, ValueError):
        raise ValueError(f"{label}: 「x, y, z」を 1 行に 1 点ずつ入力してください")
    if any(len(r) != 3 for r in q) or not all(math.isfinite(a) and abs(a) <= 30000 for r in q for a in r):
        raise ValueError(f"{label}: 1 点は x, y, z の 3 つの数値（±30000 mm 以内）です")
    out = q[:1]
    for r in q[1:]:
        if math.dist(r, out[-1]) > .5:
            out.append(r)
    if not 2 <= len(out) <= 80:
        raise ValueError(f"{label}: 2〜80 点で入力してください")
    return out


@dataclass
class Group:
    """応力解析の面グループ。sel(c, n) は面中心(N,3)と外向き法線(N,3)から真偽配列を返す"""
    name: str
    sel: object


@dataclass
class LoadCase:
    name: str
    fixed: list = field(default_factory=list)       # [(Group, 'xyz')]
    pressure: list = field(default_factory=list)    # [(Group, MPa)]
    force: list = field(default_factory=list)       # [(Group, (Fx,Fy,Fz) N)]
    omega: float = 0.0                              # rad/s
    axis: tuple = (0, 0, 1)
    gravity: tuple = (0, 0, 0)                      # m/s2
    note: str = ""


class Part:
    type = ""
    name = ""
    category = ""
    params: tuple = ()
    material = "SS400"
    color = "#8fa3b5"
    aux = False                  # 補機（図面・解析の対象外の簡略形状）
    tolerances: dict = {}        # key -> 公差記号
    note_lines: tuple = ()
    acc = False                  # 配管・計装などの付属品（性能計算に影響しない）
    fit = True                   # 写真の輪郭照合・寸法逆算の対象にするか
    nocalc = ""                  # 強度などを計算しない部品の理由。画面と報告書に「判定できない（対象外）」と出す
    nozzle_na = ""               # 口の許容荷重の目安を当てはめられない理由（鋼製の機器用の目安が使えない物）
    deps = ()                    # 形を作る時に使う、ほかの部品ファイル
    poly = False                 # 図面の陰線処理を多面体で行う（曲面が多い部品）

    @classmethod
    def mass_factor(cls, v):
        """中実で簡略化した部品の質量補正"""
        return 1.0

    @classmethod
    def notes(cls, v):
        """図面の注記。寸法から決まる注記を足す時に上書きする"""
        return cls.note_lines

    @classmethod
    def defaults(cls):
        return {p.key: p.default for p in cls.params}

    @classmethod
    def keys(cls):
        return {p.key for p in cls.params}

    @classmethod
    def clean(cls, values: dict) -> dict:
        out = cls.defaults()
        for p in cls.params:
            if p.key in values:
                out[p.key] = p.coerce(values[p.key])
        cls.check(out)
        return out

    @classmethod
    def check(cls, v: dict):
        """形状が成立しない組合せで ValueError"""

    @classmethod
    def build(cls, v: dict) -> cq.Workplane:
        raise NotImplementedError

    @classmethod
    def views(cls, v: dict) -> list:
        """図面のビュー定義。draw.sheet.View のリスト。既定は外形寸法入りの三面図"""
        from .draw.view import three_views
        return three_views(build_shape(cls.type, v).BoundingBox())

    @classmethod
    def solver_values(cls, v: dict) -> dict:
        """応力解析に使う寸法。計算に含めない外形の作り込み（リブ・ふた・ボルトなど）を外す"""
        return {**v, "ext": "なし"} if "ext" in v else v

    @classmethod
    def load_cases(cls, v: dict, op: dict) -> list[LoadCase]:
        return []

    @classmethod
    def spec(cls):
        return dict(type=cls.type, name=cls.name, category=cls.category, material=cls.material, color=cls.color,
                    aux=cls.aux, acc=cls.acc, fit=cls.fit and not cls.aux, nocalc=cls.nocalc or ("簡略形状のため、強度を計算していません。" if cls.aux else ""), params=[asdict(p) for p in cls.params])


def EXT(tip):
    """外形の作り込みの有無。寸法と標準荷重は変わらない"""
    return P("ext", "外形の作り込み", "なし", kind="choice", choices=("なし", "あり"), group="外形", tip=tip + "を足す。形と質量だけに効き、応力解析では外して計算する")


REGISTRY: dict[str, type[Part]] = {}


def register(cls):
    REGISTRY[cls.type] = cls
    return cls


def key_of(type_: str, v: dict) -> str:
    return hashlib.sha1((type_ + _src(type_) + json.dumps(v, sort_keys=True, default=str)).encode()).hexdigest()[:16]


@functools.lru_cache(maxsize=None)
def _src(type_):
    """形を作るプログラムの指紋。プログラムを直した後に、保存済みの古い形状を使わないため"""
    from pathlib import Path
    d = Path(__file__).parent
    m = REGISTRY[type_].__module__.split(".")[-1] + ".py" if type_ in REGISTRY else "*.py"
    dep = [d / "parts" / f"{q}.py" for q in REGISTRY[type_].deps] if type_ in REGISTRY else []
    fs = sorted({*dep, d / "core.py", d / "standards.py", d / "parts" / "piping.py", d / "parts" / "profile.py", *(d / "parts").glob(m)})
    return hashlib.sha1(b"".join(f.read_bytes() for f in fs if f.exists())).hexdigest()[:8]


@functools.lru_cache(maxsize=256)
def _build_cached(type_: str, js: str):
    from .geom import brep_cache
    return brep_cache(type_, js, lambda: _build_raw(type_, js))


def _build_raw(type_: str, js: str):
    w = REGISTRY[type_].build(json.loads(js))
    s = w.val() if isinstance(w, cq.Workplane) and len(w.vals()) == 1 else (
        cq.Compound.makeCompound(w.vals()) if isinstance(w, cq.Workplane) else w)
    if s.Volume() <= 0:
        raise ValueError("体積が 0 の形状になりました")
    return s


def build_shape(type_: str, values: dict) -> cq.Shape:
    v = REGISTRY[type_].clean(values)
    return _build_cached(type_, json.dumps(v, sort_keys=True))


# ---- 形状ヘルパ ----
def cyl(r, h, z=0.0, x=0.0, y=0.0):
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(r, h, cq.Vector(x, y, z), cq.Vector(0, 0, 1)))


def cyl_dir(r, h, p, d):
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(r, h, cq.Vector(*p), cq.Vector(*d)))


def box(lx, ly, lz, x=0.0, y=0.0, z=0.0):
    """底面中心が (x,y,z) の直方体"""
    return cq.Workplane("XY").add(cq.Solid.makeBox(lx, ly, lz, cq.Vector(x - lx / 2, y - ly / 2, z)))


def tube(ro, ri, h, z=0.0):
    return cyl(ro, h, z).cut(cyl(ri, h, z))


def bolt_circle(pcd, n, d, h, z=0.0, phase=0.5):
    """n 個の穴を束ねた形状（cut 用）"""
    sol = []
    for i in range(int(n)):
        a = 2 * math.pi * (i + phase) / n
        sol.append(cq.Solid.makeCylinder(d / 2, h, cq.Vector(pcd / 2 * math.cos(a), pcd / 2 * math.sin(a), z)))
    return cq.Workplane("XY").add(cq.Compound.makeCompound(sol))


def nozzle(p, d, length, dn, cls="10K", through=0.0):
    """p から方向 d へ伸びるノズル(管+フランジ)。(実体, 穴) を返す"""
    from .standards import PIPE, flange
    od, t, _ = PIPE[int(dn)]
    fo, pcd, n, h, ft = flange(dn, cls)
    pl = cq.Plane(origin=p, xDir=_perp(d), normal=d)
    body = cq.Workplane(pl).circle(od / 2).extrude(length)
    fl = cq.Workplane(pl).workplane(offset=length - ft).circle(fo / 2).extrude(ft)
    pts = [(pcd / 2 * math.cos(2 * math.pi * (i + .5) / n), pcd / 2 * math.sin(2 * math.pi * (i + .5) / n)) for i in range(n)]
    holes = cq.Workplane(pl).workplane(offset=length - ft - 1).pushPoints(pts).circle(h / 2).extrude(ft + 2)
    bore = cq.Workplane(pl).workplane(offset=-through).circle(od / 2 - t).extrude(length + through + 1)
    return body.union(fl).cut(holes), bore


def _perp(d):
    x, y, z = d
    return (0, 0, 1) if abs(z) < 0.9 * math.sqrt(x * x + y * y + z * z) else (1, 0, 0)
