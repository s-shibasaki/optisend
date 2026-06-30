"""P1: ファイル→LTシンボル→(フレーム欠落)→復元→SHA-256検証。

カメラ無しで、フレームを一定確率で「落として」も復元できること（ファウンテンの頑健性）と、
誤読フレームが CRC で弾かれることを検証する。
"""
import os
import random

from optisend.protocol import frame as fr
from optisend.transfer.file_rx import FileReceiver
from optisend.transfer.file_tx import FileSender


def _run(tmp_path, data: bytes, drop_rate: float, seed: int = 0):
    src = tmp_path / "src.bin"
    src.write_bytes(data)
    sender = FileSender(src, block_size=128)
    rx = FileReceiver(tmp_path / "out")

    rng = random.Random(seed)
    sent = 0
    for frame in sender.frames():
        sent += 1
        wire = frame.pack()
        # 受信側でのフレーム欠落をシミュレート
        if rng.random() < drop_rate:
            continue
        got = fr.unpack(wire)
        assert got is not None  # 壊れていないフレームは復元できる
        rx.offer(got)
        if rx.done:
            break
        assert sent < 100000, "decode did not converge"

    dest = rx.verify_and_save()
    assert dest.read_bytes() == data
    return sent, rx.progress


def test_clean_channel(tmp_path):
    data = os.urandom(5000)
    _run(tmp_path, data, drop_rate=0.0)


def test_lossy_channel(tmp_path):
    data = os.urandom(20000)
    sent, (rec, K) = _run(tmp_path, data, drop_rate=0.3)
    assert rec == K


def test_corrupt_frame_rejected():
    sender = FileSender.__new__(FileSender)  # 軽量にFrameだけ作る
    f = fr.Frame(fr.FrameType.DATA, 1, 42, b"hello-payload")
    wire = bytearray(f.pack())
    wire[10] ^= 0xFF  # 1バイト破壊
    assert fr.unpack(bytes(wire)) is None  # CRC不一致で破棄
