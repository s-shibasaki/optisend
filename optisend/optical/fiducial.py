"""ArUco検出と homography による矯正（位置認識の中核）。

カメラ画像から四隅マーカーを検出し、正規化キャンバス座標へ射影変換する。
カメラが多少動いても毎フレームここで座標を取り直すのでズレが吸収される。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from . import layout

# OpenCV 4.7+ の新API
_params = cv2.aruco.DetectorParameters()
_detector = cv2.aruco.ArucoDetector(layout.ARUCO_DICT, _params)


@dataclass
class Detection:
    """検出結果。"""

    ids: list[int]
    # マーカーID -> 画像上の4隅(TL,TR,BR,BL)
    corners: dict[int, np.ndarray]

    @property
    def found_all(self) -> bool:
        return all(mid in self.corners for mid in layout.MARKER_IDS)


def detect(gray: np.ndarray) -> Detection:
    corners, ids, _ = _detector.detectMarkers(gray)
    out: dict[int, np.ndarray] = {}
    found: list[int] = []
    if ids is not None:
        for c, i in zip(corners, ids.flatten()):
            i = int(i)
            if i in layout.MARKER_IDS:
                out[i] = c.reshape(4, 2).astype(np.float32)
                found.append(i)
    return Detection(ids=found, corners=out)


def homography(det: Detection) -> Optional[np.ndarray]:
    """検出結果から 画像→正規化キャンバス の射影変換を求める。"""
    if not det.found_all:
        return None
    src, dst = [], []
    for mid in layout.MARKER_IDS:
        src.append(det.corners[mid])              # 画像上の4隅
        dst.append(layout.marker_corners(mid))    # キャンバス上の4隅
    src = np.concatenate(src, axis=0)
    dst = np.concatenate(dst, axis=0)
    H, _ = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    return H


def rectify(gray: np.ndarray, H: np.ndarray) -> np.ndarray:
    """homographyで正規化キャンバスサイズへ矯正。"""
    return cv2.warpPerspective(gray, H, (layout.CANVAS, layout.CANVAS))


def crop_payload(rectified: np.ndarray) -> np.ndarray:
    x, y, w, h = layout.payload_region()
    return rectified[y : y + h, x : x + w]
