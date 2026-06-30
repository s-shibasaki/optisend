"""複数ファイルの受信。file_id でフレームを各ファイルの受信器に振り分ける。

manifest を見て初めてそのファイルの受信器を作るので、どの順・途中参加でも組み立て可能。
復号完了したファイルは即 SHA-256検証 → ディレクトリ構造を再現して保存する。
"""
from __future__ import annotations

import zlib
from pathlib import Path
from typing import Callable, Optional

from ..protocol.frame import Frame, FrameType
from . import manifest as mf
from .file_rx import FileReceiver


class MultiReceiver:
    def __init__(self, out_dir: str | Path,
                 on_complete: Optional[Callable[[Path], None]] = None):
        self.out_dir = Path(out_dir)
        self._receivers: dict[int, FileReceiver] = {}
        self._names: dict[int, str] = {}
        self.completed: dict[str, Path] = {}     # name -> 保存先
        self._on_complete = on_complete

    def offer(self, frame: Frame) -> None:
        fid = frame.file_id
        if frame.type == FrameType.MANIFEST:
            m = mf.Manifest.from_bytes(frame.payload)
            if m.name in self.completed:
                return
            if fid not in self._receivers:
                self._receivers[fid] = FileReceiver(self.out_dir)
                self._names[fid] = m.name
            self._receivers[fid].offer(frame)
            return

        if frame.type == FrameType.DATA:
            rx = self._receivers.get(fid)
            if rx is None:
                return            # manifest未着。後で来るので無視
            rx.offer(frame)
            if rx.done:
                self._finish(fid)

    def _finish(self, fid: int) -> None:
        rx = self._receivers.pop(fid)
        name = self._names.pop(fid)
        dest = rx.verify_and_save()
        self.completed[name] = dest
        if self._on_complete:
            self._on_complete(dest)

    @property
    def completed_ids(self) -> list[int]:
        """受信完了ファイルの file_id（ACK用）。"""
        return [zlib.crc32(n.encode("utf-8")) & 0xFFFFFFFF for n in self.completed]

    def progress(self) -> dict[str, tuple[int, int]]:
        out = {self._names[f]: r.progress for f, r in self._receivers.items()}
        for name in self.completed:
            out[name] = (1, 1)
        return out
