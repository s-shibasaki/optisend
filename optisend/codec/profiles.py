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


# 易（低密度・頑健）→ 密（高密度・高解像度カメラ向け）。
# 実機では白黒(2値)が最も頑健なので白黒中心。manifestが1フレームに収まる密度のみ。
# （色は色ずれで誤判定しやすく実用に耐えなかったため既定の梯子から外した）
LADDER: list[Profile] = [
    Profile("bw-40", 40, 40, "bw"),   # 198B/frame  (~1.5x QR)
    Profile("bw-48", 48, 48, "bw"),   # 286B/frame  (~2.2x)
    Profile("bw-56", 56, 56, "bw"),   # 390B/frame  (~3x)
    Profile("bw-64", 64, 64, "bw"),   # 510B/frame  (~4x)
]


def by_name(name: str) -> Profile:
    for p in LADDER:
        if p.name == name:
            return p
    raise KeyError(name)
