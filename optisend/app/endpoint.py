"""全二重エンドポイント（1台分）。送信ワーカーと受信ワーカーを1つにまとめる。

- outgoing(): 次に画面へ出すフレームを返す。自分のDATAと、相手宛てのACKを時間多重する。
- on_incoming(): 相手画面から読めたフレームを処理。DATA/MANIFESTは受信器へ、ACKは送信確認へ。

両機が同じEndpointをそれぞれのSendQueueで動かせば、双方向に送り合える（DESIGN §6）。
受信完了を相手へACKで伝えるので、確認済みファイルは送信側が早期に打ち切れる。
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from ..protocol import ack
from ..protocol.frame import Frame, FrameType
from ..transfer.multi_rx import MultiReceiver
from ..transfer.multi_tx import MultiSender
from .queue import SendQueue


class Endpoint:
    def __init__(self, send_queue: SendQueue, out_dir: str | Path,
                 block_size: int = 128, ack_every: int = 10,
                 on_complete: Optional[Callable[[Path], None]] = None):
        self.queue = send_queue
        self.sender = MultiSender(send_queue, block_size)
        self._data = self.sender.frames()          # 無限（全確認で停止）
        self.rx = MultiReceiver(out_dir, on_complete=on_complete)
        self.ack_every = ack_every
        self._count = 0
        self._data_exhausted = False

    # ---- 受信側 ----
    def on_incoming(self, frame: Optional[Frame]) -> None:
        if frame is None:
            return
        if frame.type == FrameType.ACK:
            for fid in ack.parse(frame):
                self.queue.confirm(fid)
        else:
            self.rx.offer(frame)

    # ---- 送信側 ----
    def _ack_frame(self) -> Frame:
        done_ids = [job_id for job_id in self.rx.completed_ids]
        return ack.build(done_ids)

    def outgoing(self) -> Frame:
        """次に表示する1フレーム。DATAとACKを時間多重。"""
        self._count += 1
        # 定期的にACKを差し込む。送るDATAが尽きていればACKのみ流す。
        if self._count % self.ack_every == 0 or self._data_exhausted:
            return self._ack_frame()
        try:
            return next(self._data)
        except StopIteration:
            self._data_exhausted = True
            return self._ack_frame()

    # ---- 状態 ----
    @property
    def send_complete(self) -> bool:
        """自分の送信が全て相手に確認されたか。"""
        return self.queue.all_confirmed

    def recv_complete(self, expected: int) -> bool:
        """期待ファイル数だけ受信し終えたか。"""
        return len(self.rx.completed) >= expected
