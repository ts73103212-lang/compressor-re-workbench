"""横置き円筒を 2 個のサドルで支える時の局部応力（Zick の方法。ASME BPVC VIII-2 4.15 と同じ整理の式）と、管板の板厚。
補強リングなし、胴の肉厚だけで受けるとした場合。長さ mm、力 N、応力 MPa"""
from __future__ import annotations
import math

THETA = 120.0                                                            # サドルの接触角 °（部品の形と同じ）


def factors(a_R, theta=THETA):
    """係数 K1〜K7。a_R: サドルから鏡の溶接線までの距離/平均半径"""
    q = math.radians(theta)
    D = math.pi / 6 + 5 * q / 12
    s, c = math.sin(D), math.cos(D)
    u = D + s * c - 2 * s * s / D
    a = .95 * (math.pi - q / 2)
    sa, ca = math.sin(a), math.cos(a)
    w = math.pi - a + sa * ca
    b = math.pi - q / 2
    sb, cb = math.sin(b), math.cos(b)
    v = (sb / b) ** 2 - .5 - math.sin(2 * b) / 4 / b
    K6 = (.75 * cb * (sb / b) ** 2 - 1.25 * sb * cb * cb / b + cb ** 3 / 2 - sb / 4 / b + cb / 4 - b * sb * v) / (2 * math.pi * v)
    return dict(K1=u / math.pi / (s / D - c), K1b=u / math.pi / (1 - s / D), K2=sa / w, K3=sa / math.pi * (a - sa * ca) / w, K4=.375 * sa * sa / w, K5=(1 + ca) / w, K6=K6, K7=K6 * min(max(1.5 * a_R - .5, .25), 1.0))


def ring(Q, R, t, b, L, a, welded=True, theta=THETA):
    """サドルの所の円周方向の応力: (底部の圧縮, 端部（サドルの角）の曲げ＋圧縮)。絶対値"""
    K = factors(a / R, theta)
    B = min(b + 1.56 * math.sqrt(R * t), 2 * a)
    k = .1 if welded else 1.0
    bend = 1.5 * K["K7"] * Q / t ** 2 if L >= 8 * R else 12 * K["K7"] * Q * R / L / t ** 2
    return K["K5"] * k * Q / t / B, Q / 4 / t / B + bend


def saddle(Q, L, H, a, R, t, th, b, p, theta=THETA):
    """Q: サドル 1 個の反力、L: 胴の長さ、H: 鏡の深さ、a: サドルから溶接線、R: 平均半径、b: サドル幅、p: 内圧。
    戻り: dict(mid 支間中央の引張, top サドル上の引張, comp 圧縮の最大（無圧）, shear, head, bottom, horn)"""
    K = factors(a / R, theta)
    e = 1 + 4 * H / 3 / L
    M1 = -Q * a * (1 - (1 - a / L + (R * R - H * H) / 2 / a / L) / e)     # サドルの所（負は上側が引張）
    M2 = Q * L / 4 * ((1 + 2 * (R * R - H * H) / L ** 2) / e - 4 * a / L)
    Z, m = math.pi * R * R * t, p * R / 2 / t
    lo, hi = ring(Q, R, t, b, L, a, True, theta)
    near = a <= R / 2                                                    # 鏡が胴を補強する範囲
    return dict(M1=M1, M2=M2, mid=m + abs(M2) / Z, top=m + max(-M1 / K["K1"], M1 / K["K1b"]) / Z, comp=max(abs(M2), -M1 / K["K1b"], M1 / K["K1"]) / Z,
                shear=K["K3"] * Q / R / t if near else K["K2"] * Q * (L - 2 * a) / (L + 4 * H / 3) / R / t, head=K["K4"] * Q / R / th + p * R / th if near else None, bottom=lo, horn=hi)


def comp_allow(E, sy, t, R):
    """胴の圧縮の許容（Zick の論文の式）。E は MPa"""
    x = t / R
    return min(sy / 2, E / 29 * x * (2 - 200 / 3 * x)) if x < .015 else sy / 2


# ---- 管板 ----
def ligament(do, pitch):
    """正三角配列の穴のある板の、曲げの孔効率（穴の面積を除いた割合）"""
    return 1 - math.pi / 2 / math.sqrt(3) * (do / pitch) ** 2


def plate(P, G_, S, mu, nu=.3):
    """周辺を単純支持した円板が一様な圧力を受ける時の板厚。曲げ応力を 1.5·S·孔効率 まで許す"""
    return G_ * math.sqrt(3 * (3 + nu) / 32 * P / (1.5 * S * mu))


def punch(P, area, peri, S, r):
    """管群の外周のせん断で決まる板厚。せん断応力を 0.8·S まで許す。r: 穴の外径/ピッチ"""
    return P * area / (peri * (1 - r)) / (.8 * S)
