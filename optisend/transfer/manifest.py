"""ファイルのメタ情報（受信側が復元・検証に使う）。"""
from __future__ import annotations

import hashlib
import json
import zlib
from dataclasses import asdict, dataclass


@dataclass
class Manifest:
    name: str           # 相対パス
    size: int           # 元バイト数（パディング前）
    sha256: str         # 全体ハッシュ（最終検証, DESIGN §5）
    K: int              # ソースブロック数
    block_size: int     # 1ブロックのバイト数
    mode: int = 0o644

    @property
    def file_id(self) -> int:
        return zlib.crc32(self.name.encode("utf-8")) & 0xFFFFFFFF

    def to_bytes(self) -> bytes:
        return json.dumps(asdict(self), separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> "Manifest":
        return cls(**json.loads(data.decode("utf-8")))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
