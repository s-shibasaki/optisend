"""Codec名 → Codecインスタンス。送受信で同じ名前を指定して使う。

  "qr"        : QRCodec（堅実・低密度・離れても読める）
  "<profile>" : GridCodec（profiles.LADDER の名前。高密度・要カメラ性能）
"""
from __future__ import annotations

from . import profiles
from .base import Codec
from .qr_codec import QRCodec

FRAME_OVERHEAD = 18  # frame header(14) + crc(4)


def make_codec(name: str) -> Codec:
    if name == "qr":
        return QRCodec()
    return profiles.by_name(name).codec()


def block_size_for(codec: Codec) -> int:
    return codec.capacity - FRAME_OVERHEAD


def available() -> list[str]:
    return ["qr"] + [p.name for p in profiles.LADDER]
