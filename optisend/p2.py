"""P2 デモ: 複数ファイル/フォルダ + 送信キューを片方向で送受信。

  # 送信機: 複数指定可。フォルダは再帰展開
  python -m optisend.p2 send ./photos ./report.pdf --fps 8

  # 受信機: 構造を再現して保存
  python -m optisend.p2 receive --out ./incoming

  # 画面/カメラ無しの自己検証（複数ファイル + サブフォルダ + 欠落）
  python -m optisend.p2 selftest
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import tempfile

import cv2

from .app.queue import SendQueue
from .codec import qr_codec
from .optical import display, fiducial, layout
from .protocol import frame as fr
from .transfer.multi_rx import MultiReceiver
from .transfer.multi_tx import MultiSender

_PAYLOAD = layout.payload_region()[2]


def cmd_send(args: argparse.Namespace) -> int:
    q = SendQueue()
    jobs = q.add(args.paths)
    print(f"[send] {len(jobs)} jobs queued")
    for j in jobs:
        print(f"   - {j.name}")
    sender = MultiSender(q, block_size=args.block_size)
    win = "optisend P2 send"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    delay = max(1, int(1000 / args.fps))
    print("[send] 送信中... 受信側が完了したら q で終了")
    sent = 0
    for frame in sender.frames():
        img = qr_codec.encode(frame.pack(), size=_PAYLOAD)
        cv2.imshow(win, cv2.cvtColor(display.compose(img), cv2.COLOR_GRAY2BGR))
        sent += 1
        if sent % args.fps == 0:   # 約1秒ごと
            print(f"\r[send] frames={sent}  jobs={len(q.snapshot())}", end="", flush=True)
        if cv2.waitKey(delay) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()
    print()
    return 0


def cmd_receive(args: argparse.Namespace) -> int:
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(f"[receive] カメラ {args.camera} を開けません", file=sys.stderr)
        return 1
    rx = MultiReceiver(args.out,
                       on_complete=lambda p: print(f"\n[receive] saved {p} (sha256 OK)"))
    win = "optisend P2 receive"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    print("[receive] カメラ起動 (qで終了)")
    last_line = ""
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

        # --- 進捗表示 ---
        prog = rx.progress()
        marker = "markers OK" if det.found_all else f"markers {len(det.ids)}/4"
        if prog:
            parts = [f"{n} {r}/{k}" for n, (r, k) in sorted(prog.items())]
            line = f"[{marker}] " + "  ".join(parts)
        else:
            line = f"[{marker}] waiting for data..."
        if line != last_line:
            print("\r" + line.ljust(len(last_line)), end="", flush=True)
            last_line = line
        cv2.putText(cam, marker, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    (0, 200, 0) if det.found_all else (0, 165, 255), 2)
        y = 65
        for n, (r, k) in sorted(prog.items()):
            cv2.putText(cam, f"{n}: {r}/{k}", (10, y), cv2.FONT_HERSHEY_SIMPLEX,
                        0.7, (0, 200, 0), 2)
            y += 35

        cv2.imshow(win, cam)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    return 0


def cmd_selftest(args: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "tree")
        os.makedirs(os.path.join(src, "sub"))
        files = {"a.txt": os.urandom(1200), "sub/c.dat": os.urandom(2600)}
        for name, data in files.items():
            with open(os.path.join(src, name), "wb") as f:
                f.write(data)

        q = SendQueue()
        q.add([src])
        sender = MultiSender(q, block_size=128)
        rx = MultiReceiver(os.path.join(d, "out"))
        rng = random.Random(3)
        n = 0
        for frame in sender.frames():
            n += 1
            if rng.random() < 0.3:
                continue
            img = qr_codec.encode(frame.pack(), size=_PAYLOAD)  # 実QR経由
            dec = qr_codec.decode(img)
            if dec is None:
                continue
            got = fr.unpack(dec)
            if got is not None:
                rx.offer(got)
            if len(rx.completed) == len(files):
                break
            if n > 100000:
                print("[selftest] FAIL: 収束せず")
                return 1
        ok = all(
            open(os.path.join(d, "out", "tree", name), "rb").read() == data
            for name, data in files.items()
        )
        print(f"[selftest] frames={n} files={len(files)} -> {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="optisend.p2")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("send")
    s.add_argument("paths", nargs="+")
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
