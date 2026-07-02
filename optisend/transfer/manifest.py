"""ファイルのメタ情報（受信側が復元・検証に使う）。

低密度プロファイル（セル大＝離れても読める）でも1フレームに収まるよう、
短キー＋sha256をbase64(44字, hex64字より短い)でコンパクトに直列化する。
"""
from __future__ import annotations

import base64
import hashlib
import json
import zlib
from dataclasses import dataclass


@dataclass
class Manifest:
    name: str           # 相対パス
    size: int           # 元バイト数（パディング前）
    sha256: str         # 全体ハッシュ hex（最終検証, DESIGN §5）
    K: int              # ソースブロック数
    block_size: int     # 1ブロックのバイト数
    mode: int = 0o644

    @property
    def file_id(self) -> int:
        return zlib.crc32(self.name.encode("utf-8")) & 0xFFFFFFFF

    def to_bytes(self) -> bytes:
        h = base64.b64encode(bytes.fromhex(self.sha256)).decode("ascii")
        obj = {"n": self.name, "s": self.size, "h": h,
               "k": self.K, "b": self.block_size, "m": self.mode}
        return json.dumps(obj, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> "Manifest":
        o = json.loads(data.decode("utf-8"))
        sha = base64.b64decode(o["h"]).hex()
        return cls(name=o["n"], size=o["s"], sha256=sha,
                   K=o["k"], block_size=o["b"], mode=o["m"])


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
