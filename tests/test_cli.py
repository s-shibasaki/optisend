"""統合CLIとCodecファクトリの検証。"""
import os
import random

import cv2
import numpy as np
import pytest

from optisend.app.live import make_screen_image, read_incoming
from optisend.cli import build_parser
from optisend.codec.factory import available, block_size_for, make_codec
from optisend.optical import layout
from optisend.protocol import frame as fr


def _warp(frame, shift):
    big = 1280
    canvas = np.full((big, big, 3), 255, np.uint8)
    off = (big - layout.CANVAS) // 2
    canvas[off:off + layout.CANVAS, off:off + layout.CANVAS] = frame
    src = np.float32([[off, off], [off + layout.CANVAS, off],
                      [off + layout.CANVAS, off + layout.CANVAS], [off, off + layout.CANVAS]])
    return cv2.warpPerspective(canvas, cv2.getPerspectiveTransform(src, src + np.float32(shift)),
                               (big, big), borderValue=(255, 255, 255))


@pytest.mark.parametrize("profile", ["qr", "color8-24", "color8-40"])
def test_codec_through_live_pipeline(profile):
    codec = make_codec(profile)
    bs = block_size_for(codec)
    f = fr.Frame(fr.FrameType.DATA, 1, 9, bytes((i * 3) & 0xFF for i in range(bs)))
    screen = make_screen_image(codec, f)
    sim = _warp(screen, [[30, 15], [-20, 25], [12, -16], [16, -8]])
    det, got = read_incoming(sim, codec)
    assert det.found_all
    assert got is not None and got.pack() == f.pack()


def test_available_profiles():
    assert "qr" in available()
    assert "color8-40" in available()


def test_parser_subcommands():
    p = build_parser()
    a = p.parse_args(["send", "x.txt", "--profile", "color8-40"])
    assert a.cmd == "send" and a.profile == "color8-40" and a.paths == ["x.txt"]
    a = p.parse_args(["receive", "--out", "d"])
    assert a.cmd == "receive" and a.profile == "qr"
