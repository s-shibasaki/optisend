"""画面フレームの幾何レイアウト定義（送信表示・受信矯正で共有）。

座標系は「正規化キャンバス」= 送信側が表示し、受信側が homography で
このサイズに矯正して戻す基準座標。単位は px。
"""
from __future__ import annotations

import numpy as np

# --- キャンバス全体 ---
CANVAS = 900          # 正規化キャンバスの一辺(px)
MARGIN = 24           # 外周マージン
MARKER = 140          # ArUcoマーカーの一辺

# 四隅マーカーの ID（既知・固定）。左上→右上→右下→左下。
MARKER_IDS = (0, 1, 2, 3)

# ArUco 辞書（4x4, 50個）。四隅に4個しか使わないので小さい辞書で十分。
import cv2  # noqa: E402

ARUCO_DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def marker_origin(marker_id: int) -> tuple[int, int]:
    """マーカー左上隅のキャンバス座標を返す。"""
    far = CANVAS - MARGIN - MARKER
    return {
        0: (MARGIN, MARGIN),      # 左上
        1: (far, MARGIN),         # 右上
        2: (far, far),            # 右下
        3: (MARGIN, far),         # 左下
    }[marker_id]


def marker_corners(marker_id: int) -> np.ndarray:
    """マーカー4隅のキャンバス座標(TL,TR,BR,BL)。ArUco検出の角順序に対応。"""
    ox, oy = marker_origin(marker_id)
    return np.array(
        [
            [ox, oy],
            [ox + MARKER, oy],
            [ox + MARKER, oy + MARKER],
            [ox, oy + MARKER],
        ],
        dtype=np.float32,
    )


def payload_region() -> tuple[int, int, int, int]:
    """中央のペイロード(グリッド)領域を (x, y, w, h) で返す。"""
    pad = MARGIN + MARKER + MARGIN  # マーカーの内側
    side = CANVAS - 2 * pad
    return pad, pad, side, side
