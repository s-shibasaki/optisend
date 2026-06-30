"""ACKペイロードの直列化。受信完了した file_id の集合を相手へ通知する。"""
from __future__ import annotations

import json

from .frame import Frame, FrameType


def build(done_file_ids: list[int]) -> Frame:
    payload = json.dumps({"done": sorted(done_file_ids)}, separators=(",", ":"))
    return Frame(FrameType.ACK, 0, 0, payload.encode("utf-8"))


def parse(frame: Frame) -> list[int]:
    try:
        return list(json.loads(frame.payload.decode("utf-8")).get("done", []))
    except (ValueError, KeyError):
        return []
