"""フレーム列を受け取り1ファイルを復元・検証・保存する（P1: 片方向）。"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional

from ..fec import lt
from ..protocol.frame import Frame, FrameType
from . import manifest as mf


class FileReceiver:
    def __init__(self, out_dir: str | Path):
        self.out_dir = Path(out_dir)
        self.manifest: Optional[mf.Manifest] = None
        self._decoder: Optional[lt.Decoder] = None

    @property
    def ready(self) -> bool:
        """manifestを受け取り復号器が用意できたか。"""
        return self._decoder is not None

    @property
    def done(self) -> bool:
        return self._decoder is not None and self._decoder.done

    @property
    def progress(self) -> tuple[int, int]:
        if self._decoder is None:
            return (0, 0)
        return (self._decoder._n_recovered, self._decoder.K)

    def offer(self, frame: Frame) -> None:
        """検証済みフレームを投入。"""
        if frame.type == FrameType.MANIFEST:
            if self.manifest is None:
                self.manifest = mf.Manifest.from_bytes(frame.payload)
                self._decoder = lt.Decoder(self.manifest.K, self.manifest.block_size)
            return
        if frame.type == FrameType.DATA and self._decoder is not None:
            if frame.file_id == self.manifest.file_id:  # type: ignore[union-attr]
                self._decoder.add(frame.seed, frame.payload)

    def verify_and_save(self) -> Path:
        """復号完了後: SHA-256検証 → atomic move で保存。同名は上書き。"""
        assert self.manifest is not None and self._decoder is not None
        raw = self._decoder.result()[: self.manifest.size]  # パディング除去
        digest = mf.sha256_hex(raw)
        if digest != self.manifest.sha256:
            raise ValueError(f"sha256 mismatch: {digest} != {self.manifest.sha256}")

        self.out_dir.mkdir(parents=True, exist_ok=True)
        dest = self.out_dir / self.manifest.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        # 一時ファイル→rename で原子的に（同名は上書き, DESIGN §6）
        fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=".optisend-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
            os.replace(tmp, dest)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        os.chmod(dest, self.manifest.mode)
        return dest
