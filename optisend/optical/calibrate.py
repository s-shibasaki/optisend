"""較正ガイド: ArUco検出結果から「もっと右/近づけて/傾き直して」を算出する。

カメラを手で画面に向ける運用なので、自機画面に矢印やメッセージを出して
置き方を直してもらう（DESIGN §6.5）。マーカー姿勢から数値で判断できる。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import layout
from .fiducial import Detection


@dataclass
class Guide:
    ok: bool                 # 較正OK（4隅安定・歪み小）
    hints: list[str]         # 人間向けの指示（日本語・ログ/UI用）
    hints_ascii: list[str]   # cv2.putText用（Hersheyフォントは非ASCII不可）
    dx: float                # 中心ズレ（正規化, 右が+）
    dy: float                # 中心ズレ（正規化, 下が+）
    fill: float              # 画面占有率（見かけ面積 / カメラ面積）
    skew: float              # 台形歪み度（0=正対）


# しきい値
_CENTER_TOL = 0.08
_FILL_LOW = 0.10
_FILL_HIGH = 0.80
_SKEW_TOL = 0.15


def analyze(det: Detection, frame_shape: tuple[int, int]) -> Guide:
    h, w = frame_shape[:2]
    if not det.found_all:
        seen = len(det.ids)
        return Guide(
            False,
            [f"画面が見えません（マーカー {seen}/4）。枠全体がカメラに入るように"],
            [f"screen not visible ({seen}/4 markers)"],
            0, 0, 0, 0,
        )

    # 4マーカーの全コーナーから外接領域の重心と広がり
    pts = np.concatenate([det.corners[m] for m in layout.MARKER_IDS], axis=0)
    cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
    dx = (cx - w / 2) / w
    dy = (cy - h / 2) / h

    # 占有率: 4マーカー重心が作る四角形の面積 / 画面面積
    centers = np.array([det.corners[m].mean(axis=0) for m in layout.MARKER_IDS])
    area = _quad_area(centers)
    fill = area / (w * h)

    # 台形歪み: 上辺/下辺、左辺/右辺の長さ比のズレ
    skew = _skew(centers)

    hints: list[str] = []
    ascii_hints: list[str] = []

    def add(jp: str, en: str):
        hints.append(jp)
        ascii_hints.append(en)

    if dx > _CENTER_TOL:
        add("← 左へ", "<- move LEFT")
    elif dx < -_CENTER_TOL:
        add("→ 右へ", "move RIGHT ->")
    if dy > _CENTER_TOL:
        add("↑ 上へ", "move UP")
    elif dy < -_CENTER_TOL:
        add("↓ 下へ", "move DOWN")
    if fill < _FILL_LOW:
        add("近づけて", "move CLOSER")
    elif fill > _FILL_HIGH:
        add("離して", "move BACK")
    if skew > _SKEW_TOL:
        add("正面を向けて（傾き）", "face straight (tilt)")

    ok = not hints
    if ok:
        hints = ["OK（較正完了）"]
        ascii_hints = ["OK (calibrated)"]
    return Guide(ok, hints, ascii_hints, float(dx), float(dy), float(fill), float(skew))


def _quad_area(c: np.ndarray) -> float:
    # c は TL,TR,BR,BL の順。靴ひも公式
    x = c[:, 0]
    y = c[:, 1]
    return 0.5 * abs(
        x[0] * y[1] - x[1] * y[0]
        + x[1] * y[2] - x[2] * y[1]
        + x[2] * y[3] - x[3] * y[2]
        + x[3] * y[0] - x[0] * y[3]
    )


def _skew(c: np.ndarray) -> float:
    def d(a, b):
        return float(np.linalg.norm(c[a] - c[b]))
    top, bottom = d(0, 1), d(3, 2)
    left, right = d(0, 3), d(1, 2)
    h_ratio = abs(top - bottom) / max(top, bottom, 1e-6)
    v_ratio = abs(left - right) / max(left, right, 1e-6)
    return max(h_ratio, v_ratio)
