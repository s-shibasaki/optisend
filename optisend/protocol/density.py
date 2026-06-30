"""動的密度コントローラ。実効デコード成功率を見て密度を上下する。

セッション/ファイル境界で適用する（転送中の block_size 変更はLT復号を壊すため）。
EWMA でならした成功率が高ければ1段密に、低ければ1段易しくする。
"""
from __future__ import annotations

from ..codec.profiles import LADDER, Profile


class DensityController:
    def __init__(self, start: Profile, up: float = 0.95, down: float = 0.6,
                 alpha: float = 0.3):
        self._idx = LADDER.index(start)
        self.up = up           # これ以上なら密側へ
        self.down = down       # これ未満なら易側へ
        self.alpha = alpha
        self._rate = 1.0       # EWMA成功率

    @property
    def profile(self) -> Profile:
        return LADDER[self._idx]

    @property
    def rate(self) -> float:
        return self._rate

    def observe(self, success_rate: float) -> Profile:
        """直近の成功率を取り込み、必要なら密度を1段調整して返す。"""
        self._rate = self.alpha * success_rate + (1 - self.alpha) * self._rate
        if self._rate >= self.up and self._idx < len(LADDER) - 1:
            self._idx += 1
            self._rate = 1.0     # 段を変えたら様子見でリセット
        elif self._rate < self.down and self._idx > 0:
            self._idx -= 1
            self._rate = 1.0
        return self.profile
