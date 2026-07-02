"""送信フレームの描画（四隅ArUco + 中央ペイロード）。"""
from __future__ import annotations

import cv2
import numpy as np

from . import layout


def render_marker(marker_id: int) -> np.ndarray:
    img = cv2.aruco.generateImageMarker(layout.ARUCO_DICT, marker_id, layout.MARKER)
    return img


def compose(payload_img: np.ndarray) -> np.ndarray:
    """データグリッドを全面に敷き、四隅にArUcoを重ねたキャンバスを返す。

    グリッドはマーカー周辺を白（静穏帯）にしてあるので、マーカーを上から描いてよい。
    payload_img がカラー(3ch)ならカラーキャンバスを返す。
    """
    color = payload_img.ndim == 3
    shape = (layout.CANVAS, layout.CANVAS, 3) if color else (layout.CANVAS, layout.CANVAS)
    canvas = np.full(shape, 255, dtype=np.uint8)

    # 先にグリッド（全面）を敷く
    x, y, w, h = layout.payload_region()
    payload = cv2.resize(payload_img, (w, h), interpolation=cv2.INTER_NEAREST)
    canvas[y : y + h, x : x + w] = payload

    # 四隅マーカーを上から重ねる（グリッド側で該当セルは白＝静穏帯）
    for mid in layout.MARKER_IDS:
        ox, oy = layout.marker_origin(mid)
        marker = render_marker(mid)
        if color:
            marker = cv2.cvtColor(marker, cv2.COLOR_GRAY2BGR)
        canvas[oy : oy + layout.MARKER, ox : ox + layout.MARKER] = marker
    return canvas
