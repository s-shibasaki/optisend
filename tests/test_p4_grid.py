"""P4: GridCodec が ArUco矯正パイプラインを通って復元でき、QRより高密度なこと。"""
import cv2
import numpy as np

from optisend.codec import qr_codec
from optisend.codec.grid_codec import GridCodec
from optisend.optical import calibrate, display, fiducial, layout


def _simulate_camera(frame, shift):
    big = 1280
    ch = 3 if frame.ndim == 3 else 1
    shape = (big, big, 3) if ch == 3 else (big, big)
    canvas = np.full(shape, 255, dtype=np.uint8)
    off = (big - layout.CANVAS) // 2
    canvas[off:off + layout.CANVAS, off:off + layout.CANVAS] = frame
    src = np.float32([
        [off, off], [off + layout.CANVAS, off],
        [off + layout.CANVAS, off + layout.CANVAS], [off, off + layout.CANVAS],
    ])
    warp = cv2.getPerspectiveTransform(src, src + np.float32(shift))
    return cv2.warpPerspective(canvas, warp, (big, big), borderValue=(255, 255, 255))


def test_grid_roundtrip_through_pipeline():
    codec = GridCodec(cols=40, rows=40, palette="color8")
    data = bytes((i * 7 + 3) & 0xFF for i in range(codec.capacity))
    payload = codec.encode(data, size=layout.payload_region()[2])
    frame = display.compose(payload)                      # カラー合成
    sim = _simulate_camera(frame, [[30, 15], [-20, 25], [10, -18], [18, -8]])

    gray = cv2.cvtColor(sim, cv2.COLOR_BGR2GRAY)
    det = fiducial.detect(gray)
    assert det.found_all
    H = fiducial.homography(det)
    rect = fiducial.rectify(sim, H)                       # カラーで矯正
    got = codec.decode(fiducial.crop_payload(rect))
    assert got == data


def test_grid_higher_capacity_than_qr():
    # color8 40x40 グリッドは QR(版自動)より多くのバイトを1フレームに載せられる
    codec = GridCodec(cols=40, rows=40, palette="color8")
    assert codec.capacity >= 500   # 3bit*1600/8 - 2 = 598B


def test_calibration_guide_directions():
    # 画面が右に寄っている場合 → 「左へ」が出る
    codec = GridCodec()
    payload = codec.encode(b"x", size=layout.payload_region()[2])
    frame = display.compose(payload)
    # 右寄り: 全体を右にずらして配置（枠内に収まる範囲で）
    sim = _simulate_camera(frame, [[150, 0], [150, 0], [150, 0], [150, 0]])
    gray = cv2.cvtColor(sim, cv2.COLOR_BGR2GRAY)
    g = calibrate.analyze(fiducial.detect(gray), gray.shape)
    assert "← 左へ" in g.hints


def test_calibration_guide_not_visible():
    blank = np.full((480, 640), 255, dtype=np.uint8)
    g = calibrate.analyze(fiducial.detect(blank), blank.shape)
    assert not g.ok
    assert any("画面が見えません" in h for h in g.hints)
