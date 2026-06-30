"""光学フレームのペイロード（ヘッダ + CRC32）の直列化。

1フレーム = QR等に載せる1パケット。誤読フレームは CRC で即破棄する（DESIGN §5）。
ペイロードは latin-1 経由で QR に載るバイト列。
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

MAGIC = b"OS"          # optisend
VERSION = 1


class FrameType(IntEnum):
    MANIFEST = 1        # ファイルメタ情報（K, block_size, sha256, name...）
    DATA = 2           # LTシンボル
    ACK = 3            # 逆チャンネル: 受信完了file_idの通知（全二重, DESIGN §4/§6）


# ヘッダ: magic(2) ver(1) type(1) file_id(4) seed(4) length(2)
_HEADER = struct.Struct(">2sBBIIH")
_CRC = struct.Struct(">I")


@dataclass
class Frame:
    type: FrameType
    file_id: int
    seed: int          # DATAではLTのseed。MANIFESTでは0
    payload: bytes

    def pack(self) -> bytes:
        head = _HEADER.pack(MAGIC, VERSION, int(self.type), self.file_id,
                            self.seed, len(self.payload))
        body = head + self.payload
        crc = zlib.crc32(body) & 0xFFFFFFFF
        return body + _CRC.pack(crc)


def unpack(data: bytes) -> Optional[Frame]:
    """CRC検証付きでデコード。壊れていれば None。"""
    if len(data) < _HEADER.size + _CRC.size:
        return None
    body, crc_bytes = data[:-_CRC.size], data[-_CRC.size:]
    (crc,) = _CRC.unpack(crc_bytes)
    if (zlib.crc32(body) & 0xFFFFFFFF) != crc:
        return None
    magic, ver, ftype, file_id, seed, length = _HEADER.unpack(body[:_HEADER.size])
    if magic != MAGIC or ver != VERSION:
        return None
    payload = body[_HEADER.size:]
    if len(payload) != length:
        return None
    try:
        ft = FrameType(ftype)
    except ValueError:
        return None
    return Frame(type=ft, file_id=file_id, seed=seed, payload=payload)
