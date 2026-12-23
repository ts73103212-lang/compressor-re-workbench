"""図面ビューと寸法の定義（部品側から使う宣言）。座標は各ビューの 2D 座標 [mm]"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class View:
    id: str
    title: str
    normal: tuple                 # 視線の手前向き（投影面の法線）
    xdir: tuple                   # 紙面右向き
    section: tuple | None = None  # 切断面が通る点。手前側を取り除く
    dims: list = field(default_factory=list)
    hidden: bool = True
    axis: list = field(default_factory=list)       # 中心線 [(p,q)]
    circles: list = field(default_factory=list)    # 中心線の円（直径）


def lin(p, q, key=None, side="bottom", ref=None, level=1, tol="", text=None):
    """水平/垂直寸法。side=top/bottom は x 方向、left/right は y 方向の距離"""
    return dict(k="lin", p=p, q=q, key=key, side=side, ref=ref, level=level, tol=tol, text=text)


def dia(x, d, key=None, tol="", side="right", y0=0.0, level=1):
    """軸方向 x の位置で軸に直角に測る直径寸法。側面の外へ引き出す"""
    return dict(k="dia", x=x, d=d, key=key, tol=tol, side=side, y0=y0, level=level)


def rad(c, r, ang, key=None):
    return dict(k="rad", c=c, r=r, ang=ang, key=key)


def note(p, text, at=None, key=None):
    return dict(k="note", p=p, text=text, at=at, key=key)
