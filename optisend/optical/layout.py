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


# データグリッドは四隅マーカーを避けてキャンバス全面に広げる（余白を有効活用）。
DATA_MARGIN = 16       # グリッドの外周マージン
MARKER_GUARD = 20      # マーカー周囲の白い静穏帯（ArUco検出に必要）


def payload_region() -> tuple[int, int, int, int]:
    """データグリッド領域 (x, y, w, h)。四隅マーカーを含む全面（角はマスクで除外）。"""
    p = DATA_MARGIN
    side = CANVAS - 2 * p
    return p, p, side, side


def marker_zone(marker_id: int) -> tuple[int, int, int, int]:
    """マーカー＋静穏帯の占有矩形 (x0, y0, x1, y1)。この領域のセルはデータに使わない。"""
    ox, oy = marker_origin(marker_id)
    g = MARKER_GUARD
    return ox - g, oy - g, ox + MARKER + g, oy + MARKER + g
