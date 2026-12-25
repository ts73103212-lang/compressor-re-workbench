"""レンズの放射方向のゆがみ。写真の画素を、ゆがみの無い写真の画素に直す（計算はすべて直した画素で行う）。

ゆがみの無い位置 = 中心 + (写真の位置 - 中心) × (1 + k1 ρ² + k2 ρ⁴)。ρ は中心からの距離で、画面の隅を 1 とする。
k1 は「隅での補正量の割合」なので、焦点距離が分からなくても決まり、同じカメラの写真で使い回せる。
OpenCV などの係数（写真の位置 = 理想の位置 × (1 + K1 r² + …)、r は焦点距離で割った距離）とは向きと単位が逆で、おおよそ k1 = -K1 (隅の r)²"""
from __future__ import annotations
import math
import numpy as np

KMAX = .3                                                                # これより大きいと、隅の近くで元に戻せなくなる


def _k(k):
    k = tuple(float(x) for x in (k or ()))
    return (k + (0.0, 0.0))[:2]


def none(k):
    return not any(_k(k))


def rho2(q, w, h):
    """中心からの距離の 2 乗（隅で 1）と、中心からのずれ"""
    d = np.asarray(q, float) - (w / 2, h / 2)
    return (d ** 2).sum(-1, keepdims=True) / ((w * w + h * h) / 4), d


def undo(q, k, w, h):
    """写真の画素 → ゆがみの無い画素"""
    q = np.asarray(q, float)
    if none(k):
        return q
    a, b = _k(k)
    r, d = rho2(q, w, h)
    return q + d * (a * r + b * r * r)


def redo(u, k, w, h):
    """ゆがみの無い画素 → 写真の画素。写りようのない位置（戻せない所）は nan"""
    u = np.asarray(u, float)
    if none(k):
        return u
    a, b = _k(k)
    r, d = rho2(u, w, h)
    R = np.sqrt(r)
    x = np.minimum(R, 1.2)
    for _ in range(12):
        y = x * x
        s = 1 + 3 * a * y + 5 * b * y * y
        x = np.clip(x - (x * (1 + a * y + b * y * y) - R) / np.where(np.abs(s) < .05, .05, s), 0, 4)
    y = x * x
    bad = np.abs(x * (1 + a * y + b * y * y) - R) > 1e-6 * (1 + R)
    return np.where(bad | (1 + 3 * a * y + 5 * b * y * y <= 0), np.nan, np.array((w / 2, h / 2)) + d * np.where(R > 1e-12, x / np.maximum(R, 1e-12), 1))


def corner(k, w, h):
    """画面の隅での補正量 [px]"""
    return sum(_k(k)) * math.hypot(w, h) / 2


def curve(w, h, seg, k, step=24.0):
    """ゆがみの無い写真での線分 (n,4) を、写真の上の短い線分に直す（直線が曲線になるため細かく分ける）"""
    seg = np.asarray(seg, float).reshape(-1, 4)
    if none(k) or not len(seg):
        return seg
    n = np.clip(np.ceil(np.linalg.norm(seg[:, 2:] - seg[:, :2], axis=1) / step), 1, 400).astype(int)
    i = np.repeat(np.arange(len(seg)), n)
    j = np.arange(len(i)) - np.repeat(np.cumsum(n) - n, n)
    a, d = seg[i, :2], seg[i, 2:] - seg[i, :2]
    f = lambda t: redo(a + d * (t / n[i])[:, None], k, w, h)
    q = np.c_[f(j), f(j + 1)]
    return q[np.isfinite(q).all(1)]


def distort(u, K, f, w, h):
    """試験用: 一般的な式（Brown）で、理想の位置に K1, K2 のゆがみを付ける。上の補正式とは別の式"""
    d = np.asarray(u, float) - (w / 2, h / 2)
    r = (d ** 2).sum(-1, keepdims=True) / f ** 2
    return (w / 2, h / 2) + d * (1 + K[0] * r + K[1] * r * r)
