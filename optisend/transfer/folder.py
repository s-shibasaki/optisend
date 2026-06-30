"""送信対象（ファイル/フォルダ混在）を (絶対パス, 相対名) のジョブ列へ展開する。

フォルダはその名前をルートにした相対パスで再帰展開し、受信側で構造を再現できるようにする。
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator


def expand(paths: list[str | Path]) -> list[tuple[Path, str]]:
    jobs: list[tuple[Path, str]] = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            root = p.name
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    rel = Path(root) / f.relative_to(p)
                    jobs.append((f, rel.as_posix()))
        elif p.is_file():
            jobs.append((p, p.name))
        else:
            raise FileNotFoundError(p)
    return jobs
