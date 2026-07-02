"""optisend 統合CLI。

  optisend send <paths...>   --profile bw-56   # 送信（複数/フォルダ可）
  optisend receive --out DIR --profile bw-56   # 受信
  optisend run --send <paths...> --out DIR     # 全二重（双方向同時）
  optisend calibrate                           # 較正ガイド
  optisend probe                               # プロファイル一覧

両機で同じ --profile を指定すること（Codecパラメータを一致させる必要があるため）。
profile は白黒グリッド bw-40/48/56/64（密なほど高速だが良いカメラ/近接が要る）。
"""
from __future__ import annotations

import argparse
import sys

import cv2

from .app.endpoint import Endpoint
from .app.live import make_screen_image, read_incoming
from .app.queue import SendQueue
from .codec.factory import DEFAULT_PROFILE, available, block_size_for, make_codec
from .optical import calibrate as cal
from .optical import fiducial
from .transfer.multi_rx import MultiReceiver
from .transfer.multi_tx import MultiSender


def _open_camera(idx: int):
    cap = cv2.VideoCapture(idx)
    if not cap.isOpened():
        print(f"カメラ {idx} を開けません", file=sys.stderr)
        return None
    return cap


def _fullscreen(title: str):
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(title, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)


def _draw_status(cam, det, prog):
    marker = "markers OK" if det.found_all else f"markers {len(det.ids)}/4"
    cv2.putText(cam, marker, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                (0, 200, 0) if det.found_all else (0, 165, 255), 2)
    y = 65
    for n, (r, k) in sorted(prog.items()):
        cv2.putText(cam, f"{n}: {r}/{k}", (10, y), cv2.FONT_HERSHEY_SIMPLEX,
                    0.7, (0, 200, 0), 2)
        y += 35
    return marker


# ---------------- send ----------------
def cmd_send(a):
    codec = make_codec(a.profile)
    q = SendQueue()
    jobs = q.add(a.paths)
    print(f"[send] profile={a.profile} block_size={block_size_for(codec)}B "
          f"jobs={len(jobs)}")
    sender = MultiSender(q, block_size=block_size_for(codec))
    title = "optisend send"
    _fullscreen(title)
    delay = max(1, int(1000 / a.fps))
    print("[send] 送信中... 受信側完了後 q で終了")
    sent = 0
    for frame in sender.frames():
        try:
            screen = make_screen_image(codec, frame)
        except ValueError as e:
            cv2.destroyAllWindows()
            print(f"\n[send] このプロファイルでは送れません: {e}\n"
                  f"       より高密度の --profile（例 bw-64）を指定してください。",
                  file=sys.stderr)
            return 1
        cv2.imshow(title, screen)
        sent += 1
        if sent % max(1, int(a.fps)) == 0:
            print(f"\r[send] frames={sent}", end="", flush=True)
        if cv2.waitKey(delay) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()
    print()
    return 0


# ---------------- receive ----------------
def cmd_receive(a):
    codec = make_codec(a.profile)
    cap = _open_camera(a.camera)
    if cap is None:
        return 1
    rx = MultiReceiver(a.out,
                       on_complete=lambda p: print(f"\n[receive] saved {p} (sha256 OK)"))
    title = "optisend receive"
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    print(f"[receive] profile={a.profile} 起動 (qで終了)")
    last = ""
    while True:
        ok, cam = cap.read()
        if not ok:
            continue
        det, frame = read_incoming(cam, codec)
        if frame is not None:
            rx.offer(frame)
        prog = rx.progress()
        marker = _draw_status(cam, det, prog)
        line = (f"[{marker}] " + "  ".join(f"{n} {r}/{k}"
                for n, (r, k) in sorted(prog.items()))) if prog \
            else f"[{marker}] waiting..."
        if line != last:
            print("\r" + line.ljust(len(last)), end="", flush=True)
            last = line
        cv2.imshow(title, cam)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    print()
    return 0


# ---------------- run (full-duplex) ----------------
def cmd_run(a):
    codec = make_codec(a.profile)
    q = SendQueue()
    if a.send:
        print(f"[run] queued {len(q.add(a.send))} jobs to send")
    ep = Endpoint(q, a.out, block_size=block_size_for(codec),
                  on_complete=lambda p: print(f"\n[run] received {p} (sha256 OK)"))
    cap = _open_camera(a.camera)
    if cap is None:
        return 1
    title = "optisend run (full-duplex)"
    _fullscreen(title)
    print(f"[run] profile={a.profile} 全二重開始 (qで終了)")
    while True:
        ok, cam = cap.read()
        if ok:
            det, frame = read_incoming(cam, codec)
            if frame is not None:
                ep.on_incoming(frame)
        try:
            screen = make_screen_image(codec, ep.outgoing())
        except ValueError as e:
            cv2.destroyAllWindows()
            print(f"\n[run] このプロファイルでは送れません: {e}\n"
                  f"       より高密度の --profile（例 bw-64）を指定してください。",
                  file=sys.stderr)
            return 1
        cv2.imshow(title, screen)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    return 0


# ---------------- calibrate ----------------
def cmd_calibrate(a):
    cap = _open_camera(a.camera)
    if cap is None:
        return 1
    title = "optisend calibrate"
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    print("[calibrate] 相手画面にカメラを向けてください (qで終了)")
    while True:
        ok, cam = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(cam, cv2.COLOR_BGR2GRAY)
        g = cal.analyze(fiducial.detect(gray), gray.shape)
        color = (0, 200, 0) if g.ok else (0, 165, 255)
        y = 40
        for h in g.hints_ascii:
            cv2.putText(cam, h, (20, y), cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)
            y += 45
        cv2.imshow(title, cam)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()
    return 0


# ---------------- probe (simulated recommendation) ----------------
def cmd_probe(a):
    print("利用可能なプロファイル（容量/フレーム）:")
    for name in available():
        c = make_codec(name)
        print(f"  {name:12} {c.capacity:5}B  (block_size={block_size_for(c)}B)")
    print("\n両機で同じ --profile を指定してください。"
          "離れている/暗い時は bw-40 系、近接・好条件なら bw-64。")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="optisend", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    prof_help = "codec/密度プロファイル: " + " / ".join(available())

    s = sub.add_parser("send", help="ファイル/フォルダを送信")
    s.add_argument("paths", nargs="+")
    s.add_argument("--profile", default=DEFAULT_PROFILE, help=prof_help)
    s.add_argument("--fps", type=float, default=6)
    s.set_defaults(func=cmd_send)

    r = sub.add_parser("receive", help="受信して保存")
    r.add_argument("--out", default="./incoming")
    r.add_argument("--profile", default=DEFAULT_PROFILE, help=prof_help)
    r.add_argument("--camera", type=int, default=0)
    r.set_defaults(func=cmd_receive)

    rn = sub.add_parser("run", help="全二重（双方向同時）")
    rn.add_argument("--send", nargs="*", default=[])
    rn.add_argument("--out", default="./incoming")
    rn.add_argument("--profile", default=DEFAULT_PROFILE, help=prof_help)
    rn.add_argument("--camera", type=int, default=0)
    rn.set_defaults(func=cmd_run)

    c = sub.add_parser("calibrate", help="較正ガイド")
    c.add_argument("--camera", type=int, default=0)
    c.set_defaults(func=cmd_calibrate)

    pr = sub.add_parser("probe", help="プロファイル一覧と目安")
    pr.set_defaults(func=cmd_probe)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
