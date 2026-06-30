"""capability probe: 相手カメラで確実に読める最大密度プロファイルを選ぶ。

各プロファイルの既知テストパターンを符号化→（光チャンネル）→復号し、何回中何回正しく
読めたかを測る。成功率がしきい値以上の中で最も密なものを採用する（DESIGN §5.5）。

channel は「符号化画像 -> カメラで読めた画像（劣化込み）」を表す関数。実機では
表示+撮影+矯正、テストでは劣化シミュレータを渡す。
"""
from __future__ import annotations

import os
from typing import Callable, Optional

import numpy as np

from ..codec.profiles import LADDER, Profile
from ..optical import layout

Channel = Callable[[np.ndarray], Optional[np.ndarray]]

_SIZE = layout.payload_region()[2]


def _test_pattern(profile: Profile, trial: int) -> bytes:
    rng = (trial * 2654435761) & 0xFFFFFFFF
    cap = profile.codec().capacity
    return bytes(((rng + i * 31) & 0xFF) for i in range(cap))


def measure(profile: Profile, channel: Channel, trials: int = 5) -> float:
    """このプロファイルの成功率(0..1)を測る。"""
    codec = profile.codec()
    ok = 0
    for t in range(trials):
        data = _test_pattern(profile, t)
        img = codec.encode(data, size=_SIZE)
        received = channel(img)
        if received is None:
            continue
        if codec.decode(received) == data:
            ok += 1
    return ok / trials


def select(channel: Channel, trials: int = 5, threshold: float = 0.8) -> Profile:
    """梯子を密側から探索し、成功率>=threshold の最密プロファイルを返す。

    最低でも最も易しいプロファイルは返す（全滅でも通信を試みる）。
    """
    chosen = LADDER[0]
    for profile in LADDER:
        rate = measure(profile, channel, trials)
        if rate >= threshold:
            chosen = profile
        else:
            # 密側ほど条件が厳しい。失敗したらそれ以上密にはしない。
            break
    return chosen
