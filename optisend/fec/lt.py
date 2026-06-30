"""LT符号（Luby Transform / ファウンテン符号）。

ソースを K 個の固定長ブロックに分け、エンコーダは無限に「シンボル」を生成する。
各シンボルは d 個のソースブロックの XOR で、d と対象ブロックは seed から決定的に導く。
受信側は任意の ~K*(1.05〜1.10) 個のシンボルが揃えば peeling で全ブロックを復元できる。

カメラのぶれ・障害物でフレームが落ちても、次々流れる別シードのシンボルで自然に埋まる
= 明示的な再送要求なしに頑健に伝送できる（DESIGN §4）。
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Iterator, Optional


def _robust_soliton(K: int, c: float = 0.1, delta: float = 0.5) -> list[float]:
    """ロバスト・ソリトン分布の確率質量 (degree 1..K)。"""
    # 理想ソリトン
    rho = [0.0] * (K + 1)
    rho[1] = 1.0 / K
    for d in range(2, K + 1):
        rho[d] = 1.0 / (d * (d - 1))

    # ロバスト成分 tau
    import math

    R = c * math.log(K / delta) * math.sqrt(K) if K > 1 else 1.0
    tau = [0.0] * (K + 1)
    # pivot = K/R は K より大きくなり得るので K にクランプ
    pivot = min(K, max(1, int(round(K / R))))
    for d in range(1, pivot):
        tau[d] = R / (d * K)
    tau[pivot] = R * math.log(R / delta) / K if R > delta else 0.0

    mix = [rho[d] + tau[d] for d in range(K + 1)]
    Z = sum(mix)
    return [m / Z for m in mix]  # index 0 は 0


class _DegreeSampler:
    def __init__(self, K: int):
        self.K = K
        self.pmf = _robust_soliton(K)
        # 累積分布
        self.cdf: list[float] = []
        acc = 0.0
        for p in self.pmf:
            acc += p
            self.cdf.append(acc)

    def sample(self, rng: random.Random) -> int:
        u = rng.random() * self.cdf[-1]
        # 線形探索（degreeは小さいことが多い）
        for d in range(1, self.K + 1):
            if u <= self.cdf[d]:
                return d
        return self.K


def neighbors(seed: int, K: int, sampler: _DegreeSampler) -> list[int]:
    """seed から対象ソースブロックの添字集合を決定的に導く。"""
    rng = random.Random(seed)
    d = sampler.sample(rng)
    return rng.sample(range(K), d)


def _xor(a: bytearray, b: bytes) -> None:
    for i in range(len(a)):
        a[i] ^= b[i]


@dataclass
class Encoder:
    blocks: list[bytes]
    block_size: int
    _sampler: _DegreeSampler = field(init=False)

    def __post_init__(self):
        self._sampler = _DegreeSampler(len(self.blocks))

    @property
    def K(self) -> int:
        return len(self.blocks)

    def symbol(self, seed: int) -> bytes:
        idxs = neighbors(seed, self.K, self._sampler)
        out = bytearray(self.block_size)
        for i in idxs:
            _xor(out, self.blocks[i])
        return bytes(out)

    def stream(self, start: int = 0) -> Iterator[tuple[int, bytes]]:
        """(seed, symbol) を無限生成。"""
        seed = start
        while True:
            yield seed, self.symbol(seed)
            seed += 1


class Decoder:
    """peeling デコーダ。シンボルを足していき、全ブロック復元で完了。"""

    def __init__(self, K: int, block_size: int):
        self.K = K
        self.block_size = block_size
        self._sampler = _DegreeSampler(K)
        self.recovered: list[Optional[bytes]] = [None] * K
        self._n_recovered = 0
        # 未解決シンボル: 残りの隣接集合(set) -> XOR累積値(bytearray)
        self._symbols: list[tuple[set[int], bytearray]] = []

    @property
    def done(self) -> bool:
        return self._n_recovered == self.K

    def add(self, seed: int, symbol: bytes) -> None:
        if self.done:
            return
        idxs = set(neighbors(seed, self.K, self._sampler))
        acc = bytearray(symbol)
        # 既に復元済みのブロックは即座に XOR で消す
        for i in list(idxs):
            if self.recovered[i] is not None:
                _xor(acc, self.recovered[i])
                idxs.discard(i)
        self._symbols.append((idxs, acc))
        self._peel()

    def _peel(self) -> None:
        progress = True
        while progress:
            progress = False
            for idxs, acc in self._symbols:
                if len(idxs) == 1:
                    (i,) = tuple(idxs)
                    if self.recovered[i] is None:
                        self.recovered[i] = bytes(acc)
                        self._n_recovered += 1
                        self._propagate(i)
                        progress = True
            # degree0(空)になったシンボルを掃除
            self._symbols = [(s, a) for (s, a) in self._symbols if s]

    def _propagate(self, i: int) -> None:
        block = self.recovered[i]
        for idxs, acc in self._symbols:
            if i in idxs:
                _xor(acc, block)
                idxs.discard(i)

    def result(self) -> bytes:
        if not self.done:
            raise ValueError("not fully decoded")
        return b"".join(self.recovered)  # type: ignore[arg-type]
