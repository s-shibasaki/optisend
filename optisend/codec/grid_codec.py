"""白黒グリッドCodec（高密度・密度可変）。

矯正後はキャンバス座標が確定しているので、QRのような自己位置決め機構は不要
（DESIGN: QRのファインダ等は冗長）。単純な cols×rows の白黒セル格子に1bitずつ載せ、
各セル中心をサンプリングして読む。

密度ノブは cols/rows（細かいほど高密度＝カメラ解像度が要る）。capability probe で決める。
色は実機で色ずれのため誤判定が多く白黒に一本化した。

セル内容には先頭2バイトに実長を持たせて自己フレーミングする（格子容量は固定のため）。
"""
from __future__ import annotations

import math
from typing import Optional

import cv2
import numpy as np

from ..optical import layout

# パレット preset: BGR 値の並び。長さは2のべき乗。白黒(1bit/セル)。
PALETTES: dict[str, list[tuple[int, int, int]]] = {
    "bw": [(0, 0, 0), (255, 255, 255)],
}


class GridCodec:
    def __init__(self, cols: int = 40, rows: int = 40, palette: str = "bw"):
        self.cols = cols
        self.rows = rows
        self.palette = np.array(PALETTES[palette], dtype=np.int16)  # (P,3) BGR
        n = len(self.palette)
        assert n & (n - 1) == 0, "パレット数は2のべき乗"
        self.bits = int(math.log2(n))
        self._len_bytes = 2
        # 四隅マーカーに重なるセルはデータに使えない → マスク（True=使用可）
        self.mask = self._compute_mask()
        self.usable = int(self.mask.sum())

    def _compute_mask(self) -> np.ndarray:
        px, py, pw, ph = layout.payload_region()
        zones = [layout.marker_zone(m) for m in layout.MARKER_IDS]
        mask = np.ones(self.rows * self.cols, dtype=bool)
        for r in range(self.rows):
            for c in range(self.cols):
                cx0 = px + c * pw / self.cols
                cx1 = px + (c + 1) * pw / self.cols
                cy0 = py + r * ph / self.rows
                cy1 = py + (r + 1) * ph / self.rows
                for zx0, zy0, zx1, zy1 in zones:
                    if not (cx1 <= zx0 or cx0 >= zx1 or cy1 <= zy0 or cy0 >= zy1):
                        mask[r * self.cols + c] = False
                        break
        return mask

    @property
    def capacity(self) -> int:
        return self.usable * self.bits // 8 - self._len_bytes

    # --- bit ヘルパ ---
    def _bytes_to_symbols(self, data: bytes) -> list[int]:
        bits = []
        for byte in data:
            for i in range(7, -1, -1):
                bits.append((byte >> i) & 1)
        # bits を self.bits ごとに symbol へ
        syms = []
        for i in range(0, len(bits), self.bits):
            chunk = bits[i : i + self.bits]
            if len(chunk) < self.bits:
                chunk += [0] * (self.bits - len(chunk))
            v = 0
            for b in chunk:
                v = (v << 1) | b
            syms.append(v)
        return syms

    def _symbols_to_bytes(self, syms: list[int], n_bytes: int) -> bytes:
        bits = []
        for v in syms:
            for i in range(self.bits - 1, -1, -1):
                bits.append((v >> i) & 1)
        out = bytearray()
        for i in range(0, n_bytes * 8, 8):
            byte = 0
            for b in bits[i : i + 8]:
                byte = (byte << 1) | b
            out.append(byte)
        return bytes(out)

    def _normalize(self, means: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """観測色を各チャンネルごとにパレットのレンジへ線形補正する。

        カメラの露出・ホワイトバランス・距離による暗化/コントラスト低下を
        毎フレーム打ち消す。パレット実値の [min,max] に、観測の [2%,98%] を合わせる。
        基準はデータセル(mask)だけから取る。
        """
        out = means.copy()
        pal = self.palette.astype(np.float32)
        ref = means[mask]
        for ch in range(3):
            lo = np.percentile(ref[:, ch], 2)
            hi = np.percentile(ref[:, ch], 98)
            if hi - lo < 1e-3:
                continue
            pmin, pmax = pal[:, ch].min(), pal[:, ch].max()
            out[:, ch] = (means[:, ch] - lo) / (hi - lo) * (pmax - pmin) + pmin
        return np.clip(out, 0, 255)

    def encode(self, data: bytes, size: int) -> np.ndarray:
        if len(data) > self.capacity:
            raise ValueError(f"data {len(data)}B > capacity {self.capacity}B")
        framed = len(data).to_bytes(self._len_bytes, "big") + data
        cap_cell_bytes = self.usable * self.bits // 8
        framed = framed + b"\x00" * (cap_cell_bytes - len(framed))

        syms = self._bytes_to_symbols(framed)[: self.usable]
        syms += [0] * (self.usable - len(syms))

        # マスク外(=マーカー周辺)は白＝静穏帯。使用可セルにだけ順にシンボルを置く。
        small = np.full((self.rows, self.cols, 3), 255, dtype=np.uint8)
        usable_idx = np.nonzero(self.mask)[0]
        for s, idx in zip(syms, usable_idx):
            r, c = divmod(int(idx), self.cols)
            small[r, c] = self.palette[s].astype(np.uint8)
        return cv2.resize(small, (size, size), interpolation=cv2.INTER_NEAREST)

    def decode(self, image: np.ndarray) -> Optional[bytes]:
        if image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        h, w = image.shape[:2]

        # 各セル中心の平均色をサンプリング
        means = np.zeros((self.rows * self.cols, 3), dtype=np.float32)
        ph = max(1, h // self.rows // 4)
        pw = max(1, w // self.cols // 4)
        for r in range(self.rows):
            for c in range(self.cols):
                y0 = int((r + 0.5) * h / self.rows)
                x0 = int((c + 0.5) * w / self.cols)
                patch = image[max(0, y0 - ph): y0 + ph + 1,
                              max(0, x0 - pw): x0 + pw + 1].reshape(-1, 3)
                means[r * self.cols + c] = patch.mean(axis=0)

        # 毎フレームの明るさ/コントラスト正規化（露出・距離による暗化を補正）。
        # マーカー画素が混じらないよう使用可セルだけで基準を取る。
        means = self._normalize(means, self.mask)

        pal = self.palette.astype(np.float32)
        # 最近傍パレット（ベクトル化）
        d = ((means[:, None, :] - pal[None, :, :]) ** 2).sum(axis=2)
        syms = np.argmin(d, axis=1)

        # 使用可セルだけを順に取り出してバイト列へ
        usable_syms = syms[self.mask].tolist()
        cap_cell_bytes = self.usable * self.bits // 8
        raw = self._symbols_to_bytes(usable_syms, cap_cell_bytes)
        if len(raw) < self._len_bytes:
            return None
        n = int.from_bytes(raw[: self._len_bytes], "big")
        body = raw[self._len_bytes:]
        if n > len(body):
            return None
        return body[:n]
