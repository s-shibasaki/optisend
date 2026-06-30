"""複数ファイルの送信。送信キューを消費し、各ファイルを順に送る。

P2は片方向（受信完了の通知が無い）ため、各ファイルを「冗長度 redundancy 倍 + 余裕」の
フレーム数だけ送って次へ進む。round_robin で全体を周回すれば、ぶれて取り逃したファイルも
次の周で埋まる。P3で逆チャンネルACKが入れば、完了ファイルは早期に打ち切れる。
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Iterator, Optional

from ..app.queue import Job, JobStatus, SendQueue
from ..protocol.frame import Frame
from .file_tx import FileSender


class MultiSender:
    def __init__(self, queue: SendQueue, block_size: int = 128,
                 redundancy: float = 1.5, extra: int = 20):
        self.queue = queue
        self.block_size = block_size
        self.redundancy = redundancy
        self.extra = extra

    def _job_frames(self, job: Job) -> Iterator[Frame]:
        sender = FileSender(job.src, self.block_size, name=job.name)
        job.K = sender.manifest.K
        n_data = math.ceil(sender.manifest.K * self.redundancy) + self.extra
        yield sender.manifest_frame()
        for i, frame in enumerate(sender.data_frames()):
            if i >= n_data:
                break
            job.sent_blocks = i + 1
            yield frame

    def frames(self, rounds: Optional[int] = None) -> Iterator[Frame]:
        """キュー内ジョブを周回送出。rounds=None なら無限。

        各周回の頭で next_waiting を取り直すので、送信中に追加されたジョブも拾う。
        """
        r = 0
        while rounds is None or r < rounds:
            job = self.queue.next_waiting()
            if job is None:
                if rounds is None:
                    if self.queue.all_confirmed:
                        return  # 全ファイル受信確認済み → 送信終了
                    # 無限モード: 未確認ジョブを WAITING に戻して再周回（取り逃し対策）
                    for j in self.queue.snapshot():
                        if j.status in (JobStatus.DONE, JobStatus.SENDING):
                            self.queue.mark(j, JobStatus.WAITING)
                    r += 1
                    continue
                break
            yield from self._job_frames(job)
            self.queue.mark(job, JobStatus.DONE)
