"""AI による写真・スキャン図面の読取り（任意機能。既定では使わない）。
利用者が画面で送信を承認した時だけ、画像 1 枚を Claude API へ送る。"""
from __future__ import annotations
import base64, os
import cv2

MODEL = "claude-opus-5-6"
BETAS = ["server-side-fallback-2026-07-01"]


def status():
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return dict(ok=False, reason="anthropic パッケージが入っていません（pip install anthropic）")
    if os.environ.get("CRWB_AI", "") != "1":
        return dict(ok=False, reason="AI 読取りは無効です。社内の許可を得たうえで、環境変数 CRWB_AI=1 を設定して起動すると使えます")
    try:
        c = anthropic.Anthropic()
        ok = bool(getattr(c, "api_key", None) or getattr(c, "auth_token", None) or getattr(c, "credentials", None))
    except Exception:
        ok = False
    return dict(ok=True, reason="" if ok else "認証情報が見つからない可能性があります（ant auth login または ANTHROPIC_API_KEY）")


def _models():
    from pydantic import BaseModel
    from typing import List, Optional

    class Dim(BaseModel):
        key: str
        value: float
        confidence: float
        basis: str

    class PhotoRead(BaseModel):
        part_type: str
        part_confidence: float
        dims: List[Dim]
        observations: List[str]
        need: List[str]

    class DrawDim(BaseModel):
        text: str
        key: Optional[str]
        value: float
        confidence: float

    class DrawingRead(BaseModel):
        title: str
        scale: str
        material: str
        dims: List[DrawDim]
        unclear: List[str]
    return PhotoRead, DrawingRead


def _img(img, long=2000):
    h, w = img.shape[:2]
    k = min(1, long / max(h, w))
    if k < 1:
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    b = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()                # 再符号化で撮影情報（位置など）は消える
    return dict(type="image", source=dict(type="base64", media_type="image/jpeg", data=base64.b64encode(b).decode()))


def _ask(img, text, fmt):
    import anthropic
    st = status()
    if not st["ok"]:
        raise ValueError(st["reason"])
    try:
        r = anthropic.Anthropic(timeout=240, max_retries=2).beta.messages.parse(
            model=MODEL, max_tokens=16000, betas=BETAS, fallbacks="default", output_format=fmt, output_config=dict(effort="high"),
            messages=[dict(role="user", content=[_img(img), dict(type="text", text=text)])])
    except anthropic.AuthenticationError:
        raise ValueError("AI の認証に失敗しました。認証情報を確認してください")
    except anthropic.APIConnectionError:
        raise ValueError("AI に接続できません。社内ネットワークの設定を確認してください")
    except anthropic.APIStatusError as e:
        raise ValueError(f"AI がエラーを返しました（{e.status_code}）。時間をおいて再試行してください")
    except ValueError:
        raise ValueError("AI の応答を読み取れませんでした。もう一度実行してください")
    if r.stop_reason in ("refusal", "schema_enforcement_failed", "max_tokens") or r.parsed_output is None:
        raise ValueError(f"AI から使える結果が得られませんでした（{r.stop_reason}）。もう一度実行するか、手入力してください")
    return r.parsed_output


def _plist(cls):
    return "\n".join(f"- {p.key}: {p.label} [{p.unit}] 範囲 {p.lo:g}〜{p.hi:g}" if p.kind != "choice" else f"- {p.key}: {p.label} 選択肢 {list(p.choices)}" for p in cls.params)


def photo(img, cls, known: dict, types: dict):
    A, _ = _models()
    k = "、".join(f"{a}={b}" for a, b in known.items()) or "なし"
    return _ask(img, f"""圧縮機部品のリバースエンジニアリング担当として、この写真を読み取ってください。

候補の部品種別: {types}
想定している部品: {cls.type}（{cls.name}）
既知の寸法（mm）: {k}

この部品の寸法項目:
{_plist(cls)}

dims には写真から根拠を示せる項目だけを入れてください。既知の寸法との比、標準部品（ボルト・フランジ・銘板など）との比、構造上の関係を根拠にし、basis に 1 文で書いてください。根拠のない項目は入れず、need に「測るべき寸法」として挙げてください。confidence は 0〜1 です。observations には摩耗・傷・腐食・補修跡・改造の疑いなど、見えている事実だけを書いてください。すべて日本語で書いてください。""", A)


def drawing(img, cls):
    _, B = _models()
    return _ask(img, f"""この機械図面から寸法を読み取ってください。対象は {cls.name} です。

寸法項目:
{_plist(cls)}

図面に書かれている寸法だけを dims に入れてください。text は図面の表記のまま、key は対応する項目の英字キー（分からなければ null）、value は数値です。読みにくい数字は推測せず unclear に場所と理由を書いてください。title・scale・material は表題欄から読み、無ければ空文字にしてください。""", B)
