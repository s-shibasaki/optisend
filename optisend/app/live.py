"""実カメラ/画面の共通処理。送受信ループで重複していた光路を1か所に集約。

- make_screen_image: Frame -> 表示する合成画像（四隅ArUco + ペイロード）
- read_incoming    : カメラ画像 -> (検出結果, 復元Frame or None)
"""
from __future__ import annotations

from typing import Optional

import cv2
import numpy as np

from ..codec.base import Codec
from ..optical import display, fiducial, layout
from ..protocol import frame as fr

_SIZE = layout.payload_region()[2]


def make_screen_image(codec: Codec, frame: fr.Frame) -> np.ndarray:
    """送信フレームをBGR画像に。"""
    payload = codec.encode(frame.pack(), size=_SIZE)
    canvas = display.compose(payload)
    if canvas.ndim == 2:
        canvas = cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGR)
    return canvas


def read_incoming(cam: np.ndarray, codec: Codec):
    """カメラBGR画像から四隅検出→矯正→復号。返り値 (Detection, Frame|None)。"""
    gray = cv2.cvtColor(cam, cv2.COLOR_BGR2GRAY)
    det = fiducial.detect(gray)
    if not det.found_all:
        return det, None
    H = fiducial.homography(det)
    rect = fiducial.rectify(cam, H)          # カラーのまま矯正（GridCodec対応）
    data = codec.decode(fiducial.crop_payload(rect))
    return det, (fr.unpack(data) if data is not None else None)
