"""P3 デモ: 全二重。両機が同じコマンドを起動して同時に送り合う。

  # 両機で実行（送るものは任意・無くてもよい=受信専念）
  python -m optisend.p3 run --send ./photos --out ./incoming

  # 画面/カメラ無しの自己検証（2エンドポイントを同一プロセスで対向させる）
  python -m optisend.p3 selftest

1ループで「カメラ読取→相手フレーム処理→自分のフレーム表示」を回す。
GUIはメインスレッドで扱うため、送受信を1スレッドに畳んでいる（カメラFPSが律速）。
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import tempfile

import cv2

from .app.endpoint import Endpoint
from .app.queue import SendQueue
from .codec import qr_codec
from .optical import display, fiducial, layout
from .protocol import frame as fr

_PAYLOAD = layout.payload_region()[2]


def cmd_run(args: argparse.Namespace) -> int:
    q = SendQueue()
    if args.send:
        jobs = q.add(args.send)
        print(f"[run] {len(jobs)} jobs queued to send")
    ep = Endpoint(q, args.out, block_size=args.block_size,
                  on_complete=lambda p: print(f"[run] received {p} (sha256 OK)"))

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(f"[run] カメラ {args.camera} を開けません", file=sys.stderr)
        return 1
    win = "optisend P3 (full-duplex)"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    print("[run] 全二重セッション開始 (qで終了)")
    while True:
        ok, cam = cap.read()
        if ok:
            gray = cv2.cvtColor(cam, cv2.COLOR_BGR2GRAY)
            det = fiducial.detect(gray)
            if det.found_all:
                H = fiducial.homography(det)
                rect = fiducial.rectify(gray, H)
                data = qr_codec.decode(fiducial.crop_payload(rect))
                if data is not None:
                    ep.on_incoming(fr.unpack(data))

        out_frame = ep.outgoing()
        img = qr_codec.encode(out_frame.pack(), size=_PAYLOAD)
        cv2.imshow(win, cv2.cvtColor(display.compose(img), cv2.COLOR_GRAY2BGR))
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    return 0


def cmd_selftest(args: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory() as d:
        # A,B 双方に送信物を用意
        def setup(label, files):
            root = os.path.join(d, f"{label}_src")
            os.makedirs(root)
            data = {}
            for name, blob in files.items():
                with open(os.path.join(root, name), "wb") as f:
                    f.write(blob)
                data[name] = blob
            q = SendQueue()
            q.add([os.path.join(root, n) for n in files])
            return Endpoint(q, os.path.join(d, f"{label}_out"), block_size=128), data

        A, a_data = setup("A", {"fromA.bin": os.urandom(2500)})
        B, b_data = setup("B", {"fromB.bin": os.urandom(2000)})
        rng = random.Random(5)

        def link(frame):
            if rng.random() < 0.3:
                return None
            img = qr_codec.encode(frame.pack(), size=_PAYLOAD)  # 実QR経由
            dec = qr_codec.decode(img)
            return fr.unpack(dec) if dec is not None else None

        steps = 0
        while not (A.send_complete and B.send_complete
                   and A.recv_complete(len(b_data)) and B.recv_complete(len(a_data))):
            B.on_incoming(link(A.outgoing()))
            A.on_incoming(link(B.outgoing()))
            steps += 1
            if steps > 100000:
                print("[selftest] FAIL: 収束せず")
                return 1
        ok = (
            open(os.path.join(d, "B_out", "fromA.bin"), "rb").read() == a_data["fromA.bin"]
            and open(os.path.join(d, "A_out", "fromB.bin"), "rb").read() == b_data["fromB.bin"]
        )
        print(f"[selftest] steps={steps} bidirectional -> {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="optisend.p3")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run")
    r.add_argument("--send", nargs="*", default=[])
    r.add_argument("--out", default="./incoming")
    r.add_argument("--camera", type=int, default=0)
    r.add_argument("--block-size", type=int, default=128)
    r.set_defaults(func=cmd_run)

    t = sub.add_parser("selftest")
    t.set_defaults(func=cmd_selftest)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
