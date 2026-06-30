"""送信キュー（App層）。動作中でもファイル/フォルダを追加できる。

キューは永続化しない（メモリ上のみ, DESIGN §9）。スレッドセーフ。
P2では「次に送るジョブを取り出す」FIFOとして使い、P3の全二重で送信ワーカーが回す。
"""
from __future__ import annotations

import threading
import zlib
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from ..transfer import folder


class JobStatus(str, Enum):
    WAITING = "waiting"
    SENDING = "sending"
    DONE = "done"            # 規定の冗長度を送り終えた（未確認, 再周回で再送され得る）
    CONFIRMED = "confirmed"  # 相手のACKで受信完了が確認された（恒久完了）
    FAILED = "failed"


@dataclass
class Job:
    src: Path                 # 絶対パス
    name: str                 # 受信側での相対パス
    status: JobStatus = JobStatus.WAITING
    sent_blocks: int = 0      # 進捗表示用（送ったソース相当数の目安）
    K: int = 0

    @property
    def file_id(self) -> int:
        # Manifest.file_id と同一式（相対名のcrc32）
        return zlib.crc32(self.name.encode("utf-8")) & 0xFFFFFFFF


class SendQueue:
    def __init__(self):
        self._jobs: list[Job] = []
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)

    def add(self, paths: list[str | Path]) -> list[Job]:
        """ファイル/フォルダを展開してキュー末尾へ。動作中でも呼べる。"""
        new = [Job(src=src, name=name) for src, name in folder.expand(paths)]
        with self._cv:
            self._jobs.extend(new)
            self._cv.notify_all()
        return new

    def next_waiting(self) -> Optional[Job]:
        """次の WAITING ジョブを SENDING にして返す。無ければ None。"""
        with self._lock:
            for job in self._jobs:
                if job.status == JobStatus.WAITING:
                    job.status = JobStatus.SENDING
                    return job
            return None

    def mark(self, job: Job, status: JobStatus) -> None:
        with self._lock:
            job.status = status

    def confirm(self, file_id: int) -> None:
        """相手ACKで受信確認された file_id のジョブを CONFIRMED に。"""
        with self._lock:
            for job in self._jobs:
                if job.file_id == file_id:
                    job.status = JobStatus.CONFIRMED

    def snapshot(self) -> list[Job]:
        with self._lock:
            return list(self._jobs)

    @property
    def all_done(self) -> bool:
        with self._lock:
            return bool(self._jobs) and all(
                j.status in (JobStatus.DONE, JobStatus.FAILED) for j in self._jobs
            )

    @property
    def all_confirmed(self) -> bool:
        with self._lock:
            return bool(self._jobs) and all(
                j.status in (JobStatus.CONFIRMED, JobStatus.FAILED) for j in self._jobs
            )
