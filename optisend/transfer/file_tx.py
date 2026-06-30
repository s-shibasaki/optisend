"""1ファイルを LTシンボルのフレーム列として送出する（P1: 片方向）。

実際の表示/カメラ層とは独立。frames() が無限のフレーム列を返すので、
上位は「manifestを時々挟みつつ data を流し続ける」だけでよい。
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..fec import lt
from ..protocol.frame import Frame, FrameType
from . import manifest as mf


def _blockify(data: bytes, block_size: int) -> list[bytes]:
    blocks = []
    for i in range(0, len(data), block_size):
        chunk = data[i : i + block_size]
        if len(chunk) < block_size:
            chunk = chunk + b"\x00" * (block_size - len(chunk))
        blocks.append(chunk)
    return blocks or [b"\x00" * block_size]


class FileSender:
    def __init__(self, path: str | Path, block_size: int = 128,
                 name: str | None = None):
        path = Path(path)
        data = path.read_bytes()
        self.block_size = block_size
        self.blocks = _blockify(data, block_size)
        self.manifest = mf.Manifest(
            name=name or path.name,   # フォルダ送信時は相対パスを渡す
            size=len(data),
            sha256=mf.sha256_hex(data),
            K=len(self.blocks),
            block_size=block_size,
            mode=path.stat().st_mode & 0o777,
        )
        self._encoder = lt.Encoder(self.blocks, block_size)

    def manifest_frame(self) -> Frame:
        return Frame(FrameType.MANIFEST, self.manifest.file_id, 0,
                     self.manifest.to_bytes())

    def data_frames(self, start: int = 0) -> Iterator[Frame]:
        fid = self.manifest.file_id
        for seed, sym in self._encoder.stream(start):
            yield Frame(FrameType.DATA, fid, seed, sym)

    def frames(self, manifest_every: int = 16) -> Iterator[Frame]:
        """manifestを定期的に挟みつつdataを無限送出（受信途中参加に強い）。"""
        i = 0
        data = self.data_frames()
        while True:
            if i % manifest_every == 0:
                yield self.manifest_frame()
            yield next(data)
            i += 1
