"""ガス物性。CoolProp があれば実在気体の Z と比熱を使い、無ければ内蔵の理想気体値を使う"""
from __future__ import annotations
import functools, math

R = 8.314462618
# 名称: (表示名, 分子量 g/mol, 比熱比 k(25℃), CoolProp 名)
GASES = {
    "Air": ("空気", 28.96, 1.400, "Air"), "Nitrogen": ("窒素", 28.013, 1.400, "Nitrogen"), "Oxygen": ("酸素", 31.999, 1.395, "Oxygen"),
    "Hydrogen": ("水素", 2.016, 1.405, "Hydrogen"), "Helium": ("ヘリウム", 4.0026, 1.667, "Helium"), "CarbonDioxide": ("二酸化炭素", 44.01, 1.289, "CarbonDioxide"),
    "Methane": ("メタン(天然ガス相当)", 16.04, 1.305, "Methane"), "Propane": ("プロパン", 44.10, 1.130, "Propane"), "Propylene": ("プロピレン", 42.08, 1.154, "Propylene"), "Ammonia": ("アンモニア", 17.03, 1.310, "Ammonia"), "R134a": ("R134a", 102.03, 1.106, "R134a"),
}
try:
    from CoolProp.CoolProp import PropsSI
except Exception:
    PropsSI = None


@functools.lru_cache(maxsize=20000)
def props(gas: str, T: float, p: float):
    """T[K], p[MPa] → dict(M[kg/mol], Z, cp, cv[J/kgK], k, rho, a[m/s], src)"""
    nm, M, k, cn = GASES[gas]
    M /= 1000
    Rg = R / M
    if PropsSI is not None:
        try:
            Pa = p * 1e6
            rho = PropsSI("D", "T", T, "P", Pa, cn)
            if PropsSI("Phase", "T", T, "P", Pa, cn) in (0.0, 3.0, 6.0, 8.0):       # 液・二相・臨界圧超の液
                raise ValueError("液相です")
            cp, cv = PropsSI("C", "T", T, "P", Pa, cn), PropsSI("O", "T", T, "P", Pa, cn)
            return dict(M=M, Rg=Rg, Z=Pa / (rho * Rg * T), cp=cp, cv=cv, k=cp / cv, rho=rho, a=PropsSI("A", "T", T, "P", Pa, cn), mu=_mu(cn, T, Pa), src="CoolProp")
        except Exception:
            pass
    cp = k * Rg / (k - 1)
    return dict(M=M, Rg=Rg, Z=1.0, cp=cp, cv=cp / k, k=k, rho=p * 1e6 / (Rg * T), a=math.sqrt(k * Rg * T), mu=1.8e-5, src="理想気体(内蔵値)")


def _mu(cn, T, Pa):
    try:
        return PropsSI("V", "T", T, "P", Pa, cn)
    except Exception:
        return 1.8e-5


def isentropic(gas, T1, p1, p2):
    """等エントロピー圧縮の比仕事[J/kg]と出口温度[K]"""
    a = props(gas, T1, p1)
    if a["src"] == "CoolProp":
        try:
            cn = GASES[gas][3]
            s = PropsSI("S", "T", T1, "P", p1 * 1e6, cn)
            h1, h2 = PropsSI("H", "T", T1, "P", p1 * 1e6, cn), PropsSI("H", "S", s, "P", p2 * 1e6, cn)
            return h2 - h1, PropsSI("T", "S", s, "P", p2 * 1e6, cn)
        except Exception:
            pass
    k = a["k"]
    t = T1 * (p2 / p1) ** ((k - 1) / k)
    return a["Z"] * a["cp"] * (t - T1), t


def enthalpy_T(gas, T1, p1, p2, dh):
    """比エンタルピ上昇 dh 後の温度"""
    a = props(gas, T1, p1)
    if a["src"] == "CoolProp":
        try:
            cn = GASES[gas][3]
            return PropsSI("T", "H", PropsSI("H", "T", T1, "P", p1 * 1e6, cn) + dh, "P", p2 * 1e6, cn)
        except Exception:
            pass
    return T1 + dh / a["cp"]


def normal_flow(gas, m):
    """質量流量[kg/s] → Nm3/h (0℃, 101.325 kPa, 理想気体)"""
    return m / (GASES[gas][1] / 1000) * 22.414e-3 * 3600


def dp_gap(op, i):
    """段間 i（0 から）の圧力損失の割合。dp_cool は全段間で同じ値か、段間ごとの列"""
    d = op.get("dp_cool", .02)
    return (d[i] if i < len(d) else .02) if isinstance(d, (list, tuple)) else d
