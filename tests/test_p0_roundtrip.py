"""P0: 歪み付き画像からの ArUco矯正 + QRデコード ラウンドトリップ。"""
import cv2
import numpy as np

from optisend.codec import qr_codec
from optisend.optical import display, fiducial, layout


def _simulate_camera(frame: np.ndarray, shift) -> np.ndarray:
    big = 1280
    canvas = np.full((big, big), 255, dtype=np.uint8)
    off = (big - layout.CANVAS) // 2
    canvas[off:off + layout.CANVAS, off:off + layout.CANVAS] = frame
    src = np.float32([
        [off, off], [off + layout.CANVAS, off],
        [off + layout.CANVAS, off + layout.CANVAS], [off, off + layout.CANVAS],
    ])
    warp = cv2.getPerspectiveTransform(src, src + np.float32(shift))
    return cv2.warpPerspective(canvas, warp, (big, big), borderValue=255)


def _roundtrip(text: str, shift) -> str | None:
    payload = qr_codec.encode(text.encode("latin-1"), size=layout.payload_region()[2])
    frame = display.compose(payload)
    sim = _simulate_camera(frame, shift)
    det = fiducial.detect(sim)
    assert det.found_all, f"markers not all found: {det.ids}"
    H = fiducial.homography(det)
    rect = fiducial.rectify(sim, H)
    data = qr_codec.decode(fiducial.crop_payload(rect))
    return None if data is None else data.decode("latin-1")


def test_roundtrip_no_distortion():
    assert _roundtrip("hello", [[0, 0]] * 4) == "hello"


def test_roundtrip_with_perspective():
    shift = [[40, 20], [-30, 50], [10, -25], [25, -10]]
    assert _roundtrip("selftest-12345", shift) == "selftest-12345"
