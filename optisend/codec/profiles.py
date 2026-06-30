"""密度プロファイルの梯子（易→密）と、Codec生成。

capability probe はこの梯子を低密度から試し、相手カメラで確実に読める最大密度を選ぶ。
プロファイルはセッション内で固定（LTのKがblock_sizeに依存するため）。
"""
from __future__ import annotations

from dataclasses import dataclass

from .grid_codec import GridCodec


@dataclass(frozen=True)
class Profile:
    name: str
    cols: int
    rows: int
    palette: str

    def codec(self) -> GridCodec:
        return GridCodec(self.cols, self.rows, self.palette)

    @property
    def capacity(self) -> int:
        return self.codec().capacity


# 易（低密度・頑健）→ 密（高密度・高性能カメラ向け）
LADDER: list[Profile] = [
    Profile("bw-16", 16, 16, "bw"),
    Profile("bw-24", 24, 24, "bw"),
    Profile("gray4-24", 24, 24, "gray4"),
    Profile("color8-24", 24, 24, "color8"),
    Profile("color8-40", 40, 40, "color8"),
    Profile("color8-56", 56, 56, "color8"),
]


def by_name(name: str) -> Profile:
    for p in LADDER:
        if p.name == name:
            return p
    raise KeyError(name)
