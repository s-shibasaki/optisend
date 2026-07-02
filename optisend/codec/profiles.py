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
# データグリッドは四隅マーカーを除く全面に広がる（layout.payload_region）。
# 数字は cols(=rows)。容量はマスク後の使用可セル数で決まる。
LADDER: list[Profile] = [
    Profile("bw-48", 48, 48, "bw"),   # 18.1px/cell  236B/frame  頑健
    Profile("bw-64", 64, 64, "bw"),   # 13.6px/cell  425B/frame
    Profile("bw-80", 80, 80, "bw"),   # 10.8px/cell  670B/frame
    Profile("bw-96", 96, 96, "bw"),   #  9.0px/cell  969B/frame  近接・好条件
]


def by_name(name: str) -> Profile:
    for p in LADDER:
        if p.name == name:
            return p
    raise KeyError(name)
