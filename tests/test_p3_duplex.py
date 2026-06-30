"""P3: 全二重。2台が同時に送り合い、ACKで相互に完了確認する（フレーム欠落あり）。"""
import os
import random

from optisend.app.endpoint import Endpoint
from optisend.app.queue import JobStatus, SendQueue
from optisend.protocol import frame as fr


def _endpoint(tmp_path, label, files):
    root = tmp_path / f"{label}_src"
    root.mkdir()
    data = {}
    for name, blob in files.items():
        (root / name).write_bytes(blob)
        data[name] = blob
    q = SendQueue()
    q.add([root / n for n in files])
    return Endpoint(q, tmp_path / f"{label}_out", block_size=128), data


def test_bidirectional_with_acks(tmp_path):
    a_files = {"fromA1.bin": os.urandom(2000), "fromA2.bin": os.urandom(1500)}
    b_files = {"fromB.bin": os.urandom(3000)}

    A, a_data = _endpoint(tmp_path, "A", a_files)
    B, b_data = _endpoint(tmp_path, "B", b_files)

    rng = random.Random(11)

    def link(frame):
        # 30%欠落するノイジーな光チャンネル
        if rng.random() < 0.3:
            return None
        return fr.unpack(frame.pack())

    steps = 0
    while not (A.send_complete and B.send_complete
               and A.recv_complete(len(b_files)) and B.recv_complete(len(a_files))):
        # A→B と B→A を同時に1フレームずつ
        B.on_incoming(link(A.outgoing()))
        A.on_incoming(link(B.outgoing()))
        steps += 1
        assert steps < 200000, "duplex did not converge"

    # 双方向に正しく届く
    for name, blob in a_data.items():
        assert (tmp_path / "B_out" / name).read_bytes() == blob
    for name, blob in b_data.items():
        assert (tmp_path / "A_out" / name).read_bytes() == blob

    # ACKにより送信ジョブが CONFIRMED で打ち切られている
    assert all(j.status == JobStatus.CONFIRMED for j in A.queue.snapshot())
    assert all(j.status == JobStatus.CONFIRMED for j in B.queue.snapshot())
