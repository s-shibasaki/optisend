"""P0 足場デモ: ArUco四隅 + QR表示 → カメラ読取 → homography矯正 → QRデコード。

使い方:
  # 送信機(表示側): フレームを画面いっぱいに出す
  python -m optisend.p0 show --text "hello optisend"

  # 受信機(カメラ側): 相手画面を読んでデコード結果をログ表示
  python -m optisend.p0 read

  # カメラ/画面なしの自己検証: 合成→(疑似変形)→矯正→デコード
  python -m optisend.p0 selftest
"""
from __future__ import annotations

import argparse
import sys
import time

import cv2
import numpy as np

from .codec import qr_codec
from .optical import display, fiducial, layout


def _make_frame(text: str) -> np.ndarray:
    payload = qr_codec.encode(text.encode("latin-1"), size=layout.payload_region()[2])
    return display.compose(payload)


def cmd_show(args: argparse.Namespace) -> int:
    frame = _make_frame(args.text)
    bgr = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
    win = "optisend P0 show"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    print(f"[show] displaying QR payload: {args.text!r}  (qで終了)")
    while True:
        cv2.imshow(win, bgr)
        if cv2.waitKey(50) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(f"[read] カメラ {args.camera} を開けません", file=sys.stderr)
        return 1
    win = "optisend P0 read"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    print("[read] カメラ起動。相手画面を映してください (qで終了)")
    last = None
    while True:
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        det = fiducial.detect(gray)
        status = f"markers={sorted(det.ids)}"
        view = frame.copy()
        if det.found_all:
            H = fiducial.homography(det)
            rect = fiducial.rectify(gray, H)
            payload = fiducial.crop_payload(rect)
            data = qr_codec.decode(payload)
            if data is not None:
                msg = data.decode("latin-1")
                status += f"  DECODED: {msg!r}"
                if msg != last:
                    print(f"[read] OK: {msg!r}")
                    last = msg
            else:
                status += "  (QRデコード失敗)"
            cv2.imshow("rectified", rect)
        cv2.putText(view, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                    0.7, (0, 255, 0), 2)
        cv2.imshow(win, view)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    return 0


def cmd_selftest(args: argparse.Namespace) -> int:
    """画面/カメラ無しで処理パイプラインを検証する。"""
    text = "selftest-12345"
    frame = _make_frame(text)

    # 疑似的なカメラ視点: 余白付きキャンバスへ射影変形(回転+台形歪み)を加える
    big = 1280
    canvas = np.full((big, big), 255, dtype=np.uint8)
    off = (big - layout.CANVAS) // 2
    canvas[off : off + layout.CANVAS, off : off + layout.CANVAS] = frame
    src = np.float32([[off, off], [off + layout.CANVAS, off],
                      [off + layout.CANVAS, off + layout.CANVAS],
                      [off, off + layout.CANVAS]])
    # わざとずらす(カメラが少し傾いた想定)
    dst = src + np.float32([[40, 20], [-30, 50], [10, -25], [25, -10]])
    warp = cv2.getPerspectiveTransform(src, dst)
    simulated = cv2.warpPerspective(canvas, warp, (big, big), borderValue=255)

    det = fiducial.detect(simulated)
    print(f"[selftest] detected markers: {sorted(det.ids)}")
    if not det.found_all:
        print("[selftest] FAIL: 四隅マーカー未検出")
        return 1
    H = fiducial.homography(det)
    rect = fiducial.rectify(simulated, H)
    payload = fiducial.crop_payload(rect)
    data = qr_codec.decode(payload)
    if data is None:
        print("[selftest] FAIL: QRデコード失敗")
        return 1
    got = data.decode("latin-1")
    ok = got == text
    print(f"[selftest] decoded={got!r}  expected={text!r}  -> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="optisend.p0")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("show", help="フレームを画面表示")
    s.add_argument("--text", default="hello optisend")
    s.set_defaults(func=cmd_show)

    r = sub.add_parser("read", help="カメラから読取")
    r.add_argument("--camera", type=int, default=0)
    r.set_defaults(func=cmd_read)

    t = sub.add_parser("selftest", help="画面/カメラ無しの自己検証")
    t.set_defaults(func=cmd_selftest)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
