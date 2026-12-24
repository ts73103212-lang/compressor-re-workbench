"""同梱サンプル（tools/make_samples.py で作成した計算済みプロジェクト）"""
from __future__ import annotations
from pathlib import Path
from . import store

DIR = Path(__file__).resolve().parent.parent / "samples"
LIST = {
    "recip": ("レシプロ圧縮機（水素 0.6→3.6 MPa）", "1段シリンダを写真2枚・旧図面・点群で照合し、ボア拡大の改造を見つける例"),
    "turbo": ("ターボ圧縮機（空気 0.5 MPa）", "1段インペラを写真2枚から逆算し、応力解析・危険速度・性能改善まで行う例"),
    "screw": ("油冷スクリュ圧縮機（空気 0.8 MPa）", "運転風量の確認、ケーシングの応力解析、図面出力の例"),
}


def listing():
    return [dict(key=k, name=n, desc=d) for k, (n, d) in LIST.items() if (DIR / f"{k}.crwb.zip").exists()]


def create(key):
    if key not in LIST:
        raise ValueError("サンプルがありません")
    f = DIR / f"{key}.crwb.zip"
    if not f.exists():
        raise ValueError("サンプルのファイルが見つかりません")
    return store.import_zip(f.read_bytes())
