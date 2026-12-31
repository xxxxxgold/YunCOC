<div align="center">

<img src="farmbot/assets/cocfarm.png" alt="YunCOC ロゴ" width="112">

# YunCOC

**Windows 向けクラッシュ・オブ・クラン（Clash of Clans）多言語・機能強化ファーミングボット**

*ADB と OpenCV を用いて、BlueStacks・LDPlayer・MuMu Player 上で昼村の資源狩り、夜村バトル、クランの都レイド、村のアップグレード、複数アカウント管理を自動化します。*

[![Windows Build](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml/badge.svg)](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](#動作確認済みエミュレーター)
[![Upstream](https://img.shields.io/badge/Upstream-BilinP%2FCOCFARM-2ea44f?logo=github)](https://github.com/BilinP/COCFARM)

[English](README.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md)

[クイックスタート](#-クイックスタート) · [YunCOC の強化点](#-yuncoc-の主な強化点) · [スクリーンショット](#-スクリーンショット) · [ブランチ戦略と上流同期](#-ブランチ戦略と上流同期) · [変更履歴](CHANGELOG.md) · [コントリビューション](CONTRIBUTING.md)

</div>

> [!IMPORTANT]
> **非公式・ライセンス表示：** 本プロジェクトは Supercell と一切の提携・承認関係にありません。*Clash of Clans* は Supercell Oy の商標です。**YunCOC** は [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM)（GPLv3+）をベースにした拡張エディションであり、上流リポジトリの更新を継続的にマージできる履歴構造を維持しています。

> [!WARNING]
> **アカウント凍結リスクについて：** 自動化ツールの使用は Supercell の利用規約に違反し、一時的または永久的なアカウント停止の対象となる可能性があります。必ず自己責任のもと、失っても問題のないアカウントでのみご利用ください。

<p align="center">
  <img src="readme/dashboard.png" alt="YunCOC ダッシュボード" width="900">
</p>

---

## ✨ YunCOC の主な強化点

上流 `BilinP/COCFARM`（`v1.17.0+` / `fea19a3`）をベースに、ローカライズ品質と実戦での安定性を強化しています。

| 分野 | 強化内容 |
|---|---|
| 🌏 **簡体字中国語の完全ローカライズ** | GUI・Web ダッシュボード（`farmbot/web.py`）・`v1.17` 更新案内・ショップ無料ギフトや報酬リンク画面を網羅し、リアルタイムログ翻訳（`farmbot/zh_log.py`）と専用用語辞書（`farmbot/zh_terms.py`）を内蔵。 |
| 🔎 **英語優先 Windows OCR と互換ランチャー** | 非英語環境の Windows ホスト向けに `winocr.py` / `ocr.ps1` / `ocr_lines.ps1` で英語 OCR を優先。PowerShell 7 導入環境でも安定起動する `启动COCFARM.bat`（`USE_PS5=1`）を同梱。 |
| ⚡ **ファーミング時のライトニング呪文最適化** | 余ったライトニング呪文を次の対空砲へ自動投下（`farmbot/tasks/attack.py`）し、呪文の無駄を削減。 |
| 👸 **クイヒー用ヒーラーテンプレート補完** | カスタム画像がない場合、組み込みヒーラーテンプレートへ自動フォールバック（`farmbot/tasks/walk.py`）。 |
| 🛠️ **戦闘・クラン処理の不具合修正** | 工事中の夜村ヒーロー出撃試行（`builder_base.py`）、援軍満杯時の連続リクエスト（`clan.py`）、呪文使用後の単体ユニット誤認識（`armybar.py`）を修正。 |

---

## 🚀 主な機能

- **昼村ファーミング：** タウンホールレベルに応じた目標資源量での検索、赤線沿いの正確なユニット・ヒーロー・呪文展開、スーパーユニット自動ブースト（ダークエリクサーのみ使用、エメラルド不使用）、ストレージ満杯時の早期終了。
- **夜村バトル＆自動切替：** 2 ステージ戦（ナイトウィッチ編成推奨）、ヒーロー能力・時計塔の自動発動に対応。「自動切替」を有効にすると、片方のストレージが満杯になった時点で自動的に別拠点へ移動します。
- **クランの都レイド（Beta）：** 週末合戦の攻撃回数を自動消化し、スーパーディガー前方にヒール・ライトニングを投下。
- **拠点管理＆クラン支援：** 資源・略奪カート・エメラルド鉱山の回収、余剰資源による壁・設備・ヒーロー・ラボ・ペット・TH アップグレード、通常障害物の撤去、援軍の寄付・申請（エメラルド消費ゼロ）。
- **複数アカウント＆人間味のある動作：** **Farms** ページで複数エミュレーター（LDPlayer / MuMu / BlueStacks 混在可）を並列管理。稼働時間帯・ランダム休憩・タップ揺らぎ・戦績グラフ・Discord 通知・フリーズ／メンテ自動復旧を備えています。

---

## 🖼️ スクリーンショット

<details>
<summary><b>UI ギャラリーを展開する（全 11 枚）</b></summary>

| 複数アカウント管理（Farms） | 昼村：資源検索フィルター |
|---|---|
| ![Farms](readme/farms.png) | ![Home Village](readme/home_village.png) |

| 昼村：攻撃設定 | 昼村：自動アップグレード |
|---|---|
| ![Attacking](readme/attacking.png) | ![Upgrades](readme/upgrades.png) |

| 週末合戦（クランの都） | 大工の拠点（夜村） |
|---|---|
| ![Raid Weekend](readme/raid_weekend.png) | ![Builder Base](readme/builder_base.png) |

| 戦績履歴 | 稼働時間・休憩設定 |
|---|---|
| ![History](readme/history.png) | ![When to Play](readme/when_to_play.png) |

| 人間らしい操作習慣 | Discord 通知 |
|---|---|
| ![Like a Person](readme/like_a_person.png) | ![Alerts](readme/alerts.png) |

![セットアップウィザード](readme/setup.png)

</details>

---

## 📦 クイックスタート

### 事前準備

1. 対応する Android エミュレーターをインストールし、Clash of Clans にログインします。
2. **ゲーム内言語を English に設定してください**（設定 → Language）。ボタン判定と OCR は英語表記を前提とします（Windows 本体や COCFARM の表示言語は日本語を含む 30 言語から自由に選択可能です）。

#### 動作確認済みエミュレーター

| エミュレーター | 確認済みバージョン | Android | 備考 |
|---|---|---|---|
| [BlueStacks 5](https://www.bluestacks.com/) | `5.22.110.1028` (Pie 64-bit) | 9 | 解像度 `860×672` を自動構成 |
| [LDPlayer 9](https://www.ldplayer.net/) | `9.5.25.0` | 9 | インスタンス複製に対応 |
| [LDPlayer 14](https://www.ldplayer.net/) | `14.0.29.2` | 14 | インスタンス複製に対応 |
| [MuMu Player](https://www.mumuplayer.com/) | `6.8.9.0` | 15 | インスタンス複製に対応 |

### 方法 A：ソースコードから実行（最新修正を利用したい方向け）

```powershell
git clone https://github.com/xxxxxgold/YunCOC.git
cd YunCOC
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# デスクトップ GUI を起動（Windows では 启动COCFARM.bat のダブルクリックでも起動可）
farmbot gui
```

### 方法 B：ビルド済み実行ファイルを使用

[Releases](https://github.com/xxxxxgold/YunCOC/releases) から `COCFARM-windows.zip` をダウンロードして展開し、`COCFARM.exe` を起動してください。

<details>
<summary><b>CLI コマンド・ショートカット一覧</b></summary>

```powershell
farmbot gui       # デスクトップ GUI を起動
farmbot run       # GUI なしでヘッドレス実行
farmbot devices   # エミュレーターと ADB ポート一覧を表示
farmbot inspect   # 認識中の資源・ユニットカード・配置位置を確認
farmbot pictures  # テンプレート画像と不足アセットを確認
```

- **ショートカット：** `F5` 開始 · `Esc` 一時停止 · `Ctrl+F` 設定検索 · `Ctrl+1`〜`Ctrl+9` ページ切替。
- **トラブルシューティング：** 問題発生時は `logs/farmbot.log` と `screens/errors/` を確認してください。

</details>

---

## 🌿 ブランチ戦略と上流同期

| ブランチ / リモート | 役割 | 運用ルール |
|---|---|---|
| `main` | **安定メインライン** | 日常利用向けの安定ブランチ。`dev` で検証済みの変更のみマージします。 |
| `dev` | **実験ブランチ** | 新機能検証・実験的変更・上流更新のマージ検証を行うブランチです。 |
| `upstream` (`BilinP/COCFARM`) | **上流ソース（読取専用）** | 公式リポジトリの更新を追跡し、クリーンな 3-way マージを行います。 |

```powershell
# 上流更新を取得 -> dev でマージ＆テスト -> 安定後に main へ反映
git fetch upstream
git checkout dev
git merge upstream/main
pytest -m "not gui"
git checkout main
git merge --no-ff dev
git push origin main dev
```

開発ガイドライン、コミット規約、テスト手順の詳細は [CONTRIBUTING.md](CONTRIBUTING.md) をご覧ください。

---

## 🤝 謝辞とライセンス

- **上流プロジェクト：** クリーンルーム設計、OpenCV 検出基盤、Fluent Widgets UI を開発した [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM) に深く感謝いたします。
- **ライセンス：** 本ソフトウェアは [GNU General Public License v3.0 以降（GPLv3+）](LICENSE) のもとで配布されています。同梱サードパーティライブラリの権利表記は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) を参照してください。
