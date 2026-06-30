"""P1 デモ: 1ファイルを LTシンボル列で送受信（片方向）。

  # 送信機: ファイルをアニメQRで送り続ける
  python -m optisend.p1 send ./somefile --fps 8

  # 受信機: カメラで読み、SHA-256一致まで復元して保存
  python -m optisend.p1 receive --out ./incoming

  # 画面/カメラ無しの自己検証（QRラウンドトリップ + フレーム欠落）
  python -m optisend.p1 selftest
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import cv2

from .codec import qr_codec
from .optical import display, fiducial, layout
from .protocol import frame as fr
from .transfer.file_rx import FileReceiver
from .transfer.file_tx import FileSender

_PAYLOAD = layout.payload_region()[2]


def cmd_send(args: argparse.Namespace) -> int:
    sender = FileSender(args.path, block_size=args.block_size)
    m = sender.manifest
    print(f"[send] {m.name} size={m.size}B K={m.K} block={m.block_size}")
    win = "optisend P1 send"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    delay = max(1, int(1000 / args.fps))
    for frame in sender.frames():
        payload = qr_codec.encode(frame.pack(), size=_PAYLOAD)
        canvas = display.compose(payload)
        cv2.imshow(win, cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGR))
        if cv2.waitKey(delay) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()
    return 0


def cmd_receive(args: argparse.Namespace) -> int:
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(f"[receive] カメラ {args.camera} を開けません", file=sys.stderr)
        return 1
    rx = FileReceiver(args.out)
    win = "optisend P1 receive"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    print("[receive] カメラ起動。相手画面を映してください (qで終了)")
    last_seen = -1
    while True:
        ok, cam = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(cam, cv2.COLOR_BGR2GRAY)
        det = fiducial.detect(gray)
        if det.found_all:
            H = fiducial.homography(det)
            rect = fiducial.rectify(gray, H)
            data = qr_codec.decode(fiducial.crop_payload(rect))
            if data is not None:
                frame = fr.unpack(data)
                if frame is not None:
                    rx.offer(frame)
        rec, K = rx.progress
        if rec != last_seen:
            print(f"[receive] {rec}/{K} blocks")
            last_seen = rec
        if rx.done:
            dest = rx.verify_and_save()
            print(f"[receive] DONE -> {dest} (sha256 OK)")
            break
        cv2.imshow(win, cam)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    return 0


def cmd_selftest(args: argparse.Namespace) -> int:
    """QRラウンドトリップ + 30%フレーム欠落で復元できるか。"""
    import random
    import tempfile

    data = os.urandom(8000)
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "blob.bin")
        with open(src, "wb") as f:
            f.write(data)
        sender = FileSender(src, block_size=128)
        rx = FileReceiver(os.path.join(d, "out"))
        rng = random.Random(1)
        n = 0
        for frame in sender.frames():
            n += 1
            if rng.random() < 0.3:        # フレーム欠落
                continue
            img = qr_codec.encode(frame.pack(), size=_PAYLOAD)  # 実QRを経由
            decoded = qr_codec.decode(img)
            if decoded is None:
                continue
            got = fr.unpack(decoded)
            if got is None:
                continue
            rx.offer(got)
            if rx.done:
                break
            if n > 50000:
                print("[selftest] FAIL: 収束せず")
                return 1
        dest = rx.verify_and_save()
        ok = open(dest, "rb").read() == data
        print(f"[selftest] frames_sent={n} -> {'PASS' if ok else 'FAIL'} (sha256 OK={ok})")
        return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="optisend.p1")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("send")
    s.add_argument("path")
    s.add_argument("--fps", type=float, default=8)
    s.add_argument("--block-size", type=int, default=128)
    s.set_defaults(func=cmd_send)

    r = sub.add_parser("receive")
    r.add_argument("--out", default="./incoming")
    r.add_argument("--camera", type=int, default=0)
    r.set_defaults(func=cmd_receive)

    t = sub.add_parser("selftest")
    t.set_defaults(func=cmd_selftest)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
