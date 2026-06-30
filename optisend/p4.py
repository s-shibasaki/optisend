"""P4 デモ: capability probe → 密度プロファイル選択 → GridCodec で全二重転送。

  # 画面/カメラ無しの自己検証（probe→選択→双方向転送、ArUco光路シミュレート）
  python -m optisend.p4 selftest

  # 較正ガイドのライブ確認（カメラに相手画面を映す）
  python -m optisend.p4 calibrate
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import tempfile

import cv2
import numpy as np

from .app.endpoint import Endpoint
from .app.queue import SendQueue
from .codec.profiles import Profile
from .optical import calibrate as cal
from .optical import display, fiducial, layout
from .protocol import frame as fr
from .protocol import probe

FRAME_OVERHEAD = 18  # header(14) + crc(4)
_SIZE = layout.payload_region()[2]


def block_size_for(profile: Profile) -> int:
    return profile.codec().capacity - FRAME_OVERHEAD


def _warp_canvas(frame, shift):
    """合成済みフレームを大きな白地に置いて射影変形（カメラ撮影の擬似）。"""
    big = 1280
    canvas = np.full((big, big, 3), 255, dtype=np.uint8)
    off = (big - layout.CANVAS) // 2
    canvas[off:off + layout.CANVAS, off:off + layout.CANVAS] = frame
    src = np.float32([
        [off, off], [off + layout.CANVAS, off],
        [off + layout.CANVAS, off + layout.CANVAS], [off, off + layout.CANVAS],
    ])
    warp = cv2.getPerspectiveTransform(src, src + np.float32(shift))
    return cv2.warpPerspective(canvas, warp, (big, big), borderValue=(255, 255, 255))


def make_optical_link(profile: Profile, rng: random.Random, drop: float = 0.2):
    """Frame -> (光路: 符号化/表示/撮影/矯正/復号) -> Frame or None。"""
    codec = profile.codec()
    shift = [[25, 12], [-18, 20], [12, -15], [15, -7]]

    def link(frame: fr.Frame):
        if rng.random() < drop:
            return None
        img = codec.encode(frame.pack(), size=_SIZE)
        composed = display.compose(img)
        sim = _warp_canvas(composed, shift)
        gray = cv2.cvtColor(sim, cv2.COLOR_BGR2GRAY)
        det = fiducial.detect(gray)
        if not det.found_all:
            return None
        H = fiducial.homography(det)
        rect = fiducial.rectify(sim, H)
        data = codec.decode(fiducial.crop_payload(rect))
        return fr.unpack(data) if data is not None else None

    return link


def cmd_selftest(args: argparse.Namespace) -> int:
    rng = random.Random(9)

    # 1) probe: 劣化の無いクリーン光路で最密プロファイルを選ぶ
    def probe_channel(img):
        composed = display.compose(img)
        sim = _warp_canvas(composed, [[25, 12], [-18, 20], [12, -15], [15, -7]])
        gray = cv2.cvtColor(sim, cv2.COLOR_BGR2GRAY)
        det = fiducial.detect(gray)
        if not det.found_all:
            return None
        H = fiducial.homography(det)
        return fiducial.rectify(sim, H)[
            layout.payload_region()[1]:layout.payload_region()[1] + _SIZE,
            layout.payload_region()[0]:layout.payload_region()[0] + _SIZE,
        ]

    profile = probe.select(probe_channel, trials=3)
    bs = block_size_for(profile)
    print(f"[selftest] probe -> {profile.name} (capacity={profile.capacity}B, block_size={bs}B)")

    # 2) 選んだプロファイルで全二重転送
    with tempfile.TemporaryDirectory() as d:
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
            return Endpoint(q, os.path.join(d, f"{label}_out"), block_size=bs), data

        A, a_data = setup("A", {"fromA.bin": os.urandom(6000)})
        B, b_data = setup("B", {"fromB.bin": os.urandom(4000)})
        link = make_optical_link(profile, rng, drop=0.2)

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
        print(f"[selftest] steps={steps} duplex+grid -> {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1


def cmd_calibrate(args: argparse.Namespace) -> int:
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(f"[calibrate] カメラ {args.camera} を開けません", file=sys.stderr)
        return 1
    win = "optisend P4 calibrate"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    print("[calibrate] 相手画面にカメラを向けてください (qで終了)")
    while True:
        ok, camf = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(camf, cv2.COLOR_BGR2GRAY)
        g = cal.analyze(fiducial.detect(gray), gray.shape)
        color = (0, 200, 0) if g.ok else (0, 165, 255)
        y = 40
        for h in g.hints_ascii:   # Hersheyフォントは非ASCII不可なのでASCIIを描画
            cv2.putText(camf, h, (20, y), cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)
            y += 45
        cv2.imshow(win, camf)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="optisend.p4")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("selftest")
    t.set_defaults(func=cmd_selftest)
    c = sub.add_parser("calibrate")
    c.add_argument("--camera", type=int, default=0)
    c.set_defaults(func=cmd_calibrate)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
