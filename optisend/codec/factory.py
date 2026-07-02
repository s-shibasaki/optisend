"""Codec名 → Codecインスタンス。送受信で同じ名前を指定して使う。

名前は profiles.LADDER の白黒プロファイル（bw-40/48/56/64）。
密度が高いほど1フレームの容量が増えるが、より良いカメラ/近接が要る。
"""
from __future__ import annotations

from . import profiles
from .base import Codec

FRAME_OVERHEAD = 18  # frame header(14) + crc(4)

DEFAULT_PROFILE = "bw-48"


def make_codec(name: str) -> Codec:
    return profiles.by_name(name).codec()


def block_size_for(codec: Codec) -> int:
    return codec.capacity - FRAME_OVERHEAD


def available() -> list[str]:
    return [p.name for p in profiles.LADDER]
