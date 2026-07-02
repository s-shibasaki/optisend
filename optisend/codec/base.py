"""ペイロードCodecの共通インターフェース。

矯正済み(正規化キャンバス)前提で、bytes ⇄ 画像 を相互変換する。
実装は白黒 GridCodec（密度可変）。将来の別Codecも同じIFで差し替えられる。
"""
from __future__ import annotations

from typing import Optional, Protocol

import numpy as np


class Codec(Protocol):
    @property
    def capacity(self) -> int:
        """1フレームに載るペイロードの最大バイト数。"""
        ...

    def encode(self, data: bytes, size: int) -> np.ndarray:
        """data を size×size の画像にする（capacity以内）。"""
        ...

    def decode(self, image: np.ndarray) -> Optional[bytes]:
        """矯正済み画像から data を復元。失敗時 None。"""
        ...
