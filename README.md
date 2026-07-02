# optisend

2台のノートPCを向かい合わせに置き、**画面 ↔ カメラ** の光学リンクだけでファイル/フォルダを
送受信するツール。ネットワーク（Wi-Fi/有線/Bluetooth）を使わないエアギャップ転送。

> ⚠️ **開発中（work in progress）**。プロトコルやCLIは変わる可能性があります。

## 特徴

- **位置認識**: 画面四隅の ArUco マーカー + 射影変換で、カメラが多少動いても毎フレーム追従
- **頑健な伝送**: LT(fountain)符号。ぶれ・障害物でフレームが落ちても再送要求なしに復元
- **データ検証**: フレーム CRC32 + ファイル全体 SHA-256
- **全二重**: 両機が同時に送り合い、ACK で完了確認・早期打ち切り
- **密度可変**: 白黒グリッドのセル数(bw-48/64/80/96)で密度を選択（密なほど高速・要好条件）
- **較正ガイド**: 「もっと右」「近づけて」等を画面に表示
- macOS / Windows 対応（Python + OpenCV）

## 仕組み

```
[PC-A 画面] ──光──> [PC-B カメラ]   A→B データ
[PC-A カメラ] <─光── [PC-B 画面]   B→A データ + ACK
```

各フレーム = 四隅 ArUco + 中央ペイロード（白黒グリッド）。
受信側は ArUco から homography を求めて画像を矯正し、ペイロードを復号する。
詳細は [DESIGN.md](DESIGN.md) を参照。

## セットアップ

Python 3.12 推奨（3.10+）。

```bash
python3.12 -m venv .venv
# Intel Mac では wheel を強制（ソースビルド回避）
.venv/bin/pip install --only-binary=:all: -r requirements.txt
```

Windows:
```bat
py -3.12 -m venv .venv
.venv\Scripts\pip install --only-binary=:all: -r requirements.txt
```

## 使い方（実機・2台）

統合CLI `python -m optisend`。**両機で同じ `--profile` を指定**すること。

片方向（複数ファイル/フォルダ可）:
```bash
# 表示する側
.venv/bin/python -m optisend send ./photos ./report.pdf --profile bw-64

# カメラで読む側（相手画面にカメラを向ける）
.venv/bin/python -m optisend receive --out ./incoming --profile bw-64
```

全二重（両機で同じコマンド）:
```bash
.venv/bin/python -m optisend run --send ./photos --out ./incoming --profile bw-64
```

較正ガイド / プロファイル一覧:
```bash
.venv/bin/python -m optisend calibrate
.venv/bin/python -m optisend probe
```

### プロファイル（密度）
`--profile` で白黒グリッドのセル数（密度）を選ぶ。両機で一致させる。
密なほど高速だが、良いカメラ・近接・明るさが要る。

| profile | 容量/frame | 用途 |
|---|---|---|
| `bw-48` | 236B | 既定。頑健。離れ気味/暗めでも読める |
| `bw-64` | 425B | 標準的なノートPCで高速 |
| `bw-80` | 670B | 好条件でさらに高速 |
| `bw-96` | 969B | 近接・好条件で最速 |

## 開発状況

| フェーズ | 内容 | 状態 |
|---|---|---|
| P0 | ArUco矯正 + グリッド表示/読取の足場 | ✅ |
| P1 | 片方向1ファイル転送（LT符号 + CRC + SHA-256） | ✅ |
| P2 | 複数ファイル/フォルダ + 送信キュー | ✅ |
| P3 | 全二重（双方向同時 + ACK） | ✅ |
| P4 | 較正ガイド + capability probe + GridCodec + 動的密度 | ✅ |
| 将来 | フォルダ同期（差分を送信キューに自動投入） | ⏳ |

フェーズごとのデモ（`optisend.p0`〜`p4`）と各種 selftest も残してある:
```bash
.venv/bin/python -m optisend.p4 selftest
.venv/bin/python -m pytest tests/ -q
```

## ライセンス

未定（TBD）。
