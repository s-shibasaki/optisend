"""QRコードによるペイロードの符号化/復号（P0用の堅実なCodec）。

将来は GridCodec(カラーグリッド) に差し替え可能なよう encode/decode に統一。
"""
from __future__ import annotations

import base64
from typing import Optional

import cv2
import numpy as np
import qrcode


def encode(data: bytes, size: int) -> np.ndarray:
    """bytes を QR 画像(size x size, グレースケール)にする。

    QR/デコーダは UTF-8 テキストを前提とするため、任意バイトを安全に運べるよう
    base64(ASCII) に変換してから載せる。
    """
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    qr.add_data(base64.b64encode(data).decode("ascii"))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("L")
    arr = np.array(img, dtype=np.uint8)
    return cv2.resize(arr, (size, size), interpolation=cv2.INTER_NEAREST)


_detector = cv2.QRCodeDetector()


def decode(image: np.ndarray) -> Optional[bytes]:
    """矯正済み画像(グレースケール想定)からQRをデコード。失敗時 None。"""
    text, points, _ = _detector.detectAndDecode(image)
    if not text:
        return None
    try:
        return base64.b64decode(text.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return None


class QRCodec:
    """共通Codecインターフェース版（堅実・低密度）。GridCodecと差し替え可能。"""

    name = "qr"

    @property
    def capacity(self) -> int:
        return 146   # block_size=128 + frame overhead 18 に対応する控えめな容量

    def encode(self, data: bytes, size: int) -> np.ndarray:
        return encode(data, size)

    def decode(self, image: np.ndarray) -> Optional[bytes]:
        return decode(image)
