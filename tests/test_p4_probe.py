"""P4: capability probe が劣化に応じて適切な密度を選び、コントローラが追従する。"""
import cv2
import numpy as np

from optisend.codec.profiles import LADDER, by_name
from optisend.protocol import probe
from optisend.protocol.density import DensityController


def _clean_channel(img):
    return img


def _blur_channel(ksize):
    def ch(img):
        return cv2.GaussianBlur(img, (ksize, ksize), 0)
    return ch


def _dead_channel(img):
    return None


def test_clean_channel_picks_densest():
    chosen = probe.select(_clean_channel, trials=3)
    assert chosen == LADDER[-1]      # 劣化なし → 最密


def test_heavy_blur_picks_easier():
    # 強いブラーでは最密は読めず、より易しいプロファイルが選ばれる
    chosen = probe.select(_blur_channel(31), trials=3)
    assert LADDER.index(chosen) < len(LADDER) - 1


def test_dead_channel_returns_easiest():
    chosen = probe.select(_dead_channel, trials=3)
    assert chosen == LADDER[0]       # 全滅でも最易を返す


def test_measure_monotonic_trend():
    # 密側ほどブラーに弱い（成功率が下がる傾向）
    ch = _blur_channel(21)
    r_easy = probe.measure(LADDER[0], ch, trials=3)
    r_hard = probe.measure(LADDER[-1], ch, trials=3)
    assert r_easy >= r_hard


def test_controller_steps_down_then_up():
    c = DensityController(start=by_name("color8-40"))
    start_idx = LADDER.index(c.profile)
    # 失敗続き → 易しくなる
    for _ in range(5):
        c.observe(0.2)
    assert LADDER.index(c.profile) < start_idx
    # 成功続き → 密になる
    low_idx = LADDER.index(c.profile)
    for _ in range(10):
        c.observe(1.0)
    assert LADDER.index(c.profile) > low_idx
