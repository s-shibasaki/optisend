"""P2: 複数ファイル/フォルダ + 送信キューの送受信（片方向, フレーム欠落あり）。"""
import os
import random

from optisend.app.queue import JobStatus, SendQueue
from optisend.protocol import frame as fr
from optisend.transfer.multi_rx import MultiReceiver
from optisend.transfer.multi_tx import MultiSender


def _make_tree(root):
    (root / "sub").mkdir(parents=True)
    files = {
        "a.txt": os.urandom(1500),
        "b.bin": os.urandom(4000),
        "sub/c.dat": os.urandom(2500),
    }
    for name, data in files.items():
        (root / name).write_bytes(data)
    return files


def test_folder_roundtrip_lossy(tmp_path):
    src = tmp_path / "data"
    files = _make_tree(src)

    q = SendQueue()
    q.add([src])
    # フォルダ展開で3ファイルがジョブ化される
    assert len(q.snapshot()) == 3

    sender = MultiSender(q, block_size=128)
    rx = MultiReceiver(tmp_path / "out")

    rng = random.Random(7)
    n = 0
    for frame in sender.frames():        # 無限モード（周回）
        n += 1
        if rng.random() < 0.3:           # 30%欠落
            continue
        got = fr.unpack(frame.pack())
        assert got is not None
        rx.offer(got)
        if len(rx.completed) == len(files):
            break
        assert n < 200000, "did not converge"

    # 構造を保って復元され、内容が一致
    out = tmp_path / "out" / "data"
    for name, data in files.items():
        assert (out / name).read_bytes() == data


def test_enqueue_during_send(tmp_path):
    """送信開始後にキューへ追加したファイルも届く。"""
    f1 = tmp_path / "f1.bin"; f1.write_bytes(os.urandom(1200))
    f2 = tmp_path / "f2.bin"; f2.write_bytes(os.urandom(1800))

    q = SendQueue()
    q.add([f1])
    sender = MultiSender(q, block_size=128)
    rx = MultiReceiver(tmp_path / "out")

    added = False
    n = 0
    for frame in sender.frames():
        n += 1
        rx.offer(fr.unpack(frame.pack()))
        # f1が片付くタイミングで動作中に f2 を追加
        if not added and "f1.bin" in rx.completed:
            q.add([f2])
            added = True
        if len(rx.completed) == 2:
            break
        assert n < 200000

    assert (tmp_path / "out" / "f1.bin").read_bytes() == f1.read_bytes()
    assert (tmp_path / "out" / "f2.bin").read_bytes() == f2.read_bytes()
