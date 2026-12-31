<div align="center">

<img src="farmbot/assets/cocfarm.png" alt="YunCOC Logo" width="112">

# YunCOC

**Enhanced & Multilingual Clash of Clans Farming Bot for Windows**

*Automates Home Village farming, Builder Base battles, Clan Capital raids, village upgrades, and multi-account orchestration across BlueStacks, LDPlayer, and MuMu Player.*

[![Windows Build](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml/badge.svg)](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](#tested-emulators)
[![Upstream](https://img.shields.io/badge/Upstream-BilinP%2FCOCFARM-2ea44f?logo=github)](https://github.com/BilinP/COCFARM)

**English** · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

[Quick Start](#-quick-start) · [What's Enhanced in YunCOC](#-whats-enhanced-in-yuncoc) · [Screenshots](#-screenshots) · [Branch Strategy](#-branch-strategy--upstream-sync) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

</div>

> [!IMPORTANT]
> **Unofficial & Open-Source Attribution:** YunCOC is **not** affiliated with, endorsed by, or connected to Supercell. *Clash of Clans* is a trademark of Supercell Oy. This repository is a GPLv3+ enhanced edition derived from [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM) and stays continuously merge-compatible with upstream updates.

> [!WARNING]
> **Account Risk Notice:** Using automation bots violates Supercell's Terms of Service and may lead to temporary or permanent account bans. Use strictly at your own risk and only on accounts you are willing to lose.

<p align="center">
  <img src="readme/dashboard.png" alt="YunCOC Dashboard" width="900">
</p>

---

## ✨ What's Enhanced in YunCOC

Built cleanly on top of upstream `BilinP/COCFARM` (`v1.17.0+` / `fea19a3`), YunCOC delivers deep Simplified Chinese localization and field-tested combat & stability improvements:

| Area | Enhancement |
|---|---|
| 🌏 **Full `zh-CN` Localization** | Complete Simplified Chinese translation across GUI, Web Dashboard (`farmbot/web.py`), `v1.17` What's New dialog, Shop free gifts & reward links, plus dedicated live-log translation (`farmbot/zh_log.py`) and game glossary (`farmbot/zh_terms.py`). |
| 🔎 **English-First Windows OCR** | Prioritizes English OCR recognition in `winocr.py` / `ocr.ps1` / `ocr_lines.ps1` for non-English Windows hosts, bundled with `启动COCFARM.bat` (`USE_PS5=1`) for PowerShell 5.1 compatibility. |
| ⚡ **Smarter Farming Lightning** | Spends remaining Lightning Spells on the next Air Defense during farming raids (`farmbot/tasks/attack.py`). |
| 👸 **Queen Walk Healer Fallback** | Falls back to the built-in Healer card template when custom Queen Walk captures are absent (`farmbot/tasks/walk.py`). |
| 🛠️ **Combat & Clan Stability Fixes** | Prevents attempting to deploy an upgrading Builder Base hero (`builder_base.py`), eliminates Clan Castle reinforcement request spam when full (`clan.py`), and fixes post-spell single-unit misclassification (`armybar.py`). |

---

## 🚀 Core Features

- **Home Village Farming:** Loot-threshold search scaled by Town Hall, red-line troop/hero/spell deployment, auto super-troop activation (Dark Elixir only, never gems), and early stop when storages are full.
- **Builder Base & Auto-Switch:** Two-stage Builder battles (Night Witch recommended), automatic hero ability & Clock Tower boost, plus seamless auto-switching between Home Village and Builder Base when storages fill.
- **Clan Capital Raids (Beta):** Automated Raid Weekend attacks with Healing & Lightning spell support for Super Miners.
- **Village Management & Clan Support:** Collects resources, loot carts, and Gem Mine; optionally spends surplus loot on walls, buildings, heroes, lab research, pets, Town Hall upgrades, obstacle removal, and Clan donations/requests (never spends gems).
- **Multi-Account & Humanized Operation:** Run multiple mixed emulator instances (LDPlayer, MuMu, BlueStacks) from the **Farms** page, configure active hours/breaks/humanized tap variance, monitor loot history, receive Discord alerts, and auto-recover from freezes or maintenance breaks.

---

## 🖼️ Screenshots

<details>
<summary><b>Click to expand UI gallery (11 screenshots)</b></summary>

| Farms (Multi-Account) | Home Village: Loot Filters |
|---|---|
| ![Farms](readme/farms.png) | ![Home Village](readme/home_village.png) |

| Home Village: Attacking | Home Village: Upgrades |
|---|---|
| ![Attacking](readme/attacking.png) | ![Upgrades](readme/upgrades.png) |

| Raid Weekend | Builder Base |
|---|---|
| ![Raid Weekend](readme/raid_weekend.png) | ![Builder Base](readme/builder_base.png) |

| Loot History | Schedule & Breaks |
|---|---|
| ![History](readme/history.png) | ![When to Play](readme/when_to_play.png) |

| Humanized Habits | Discord Alerts |
|---|---|
| ![Like a Person](readme/like_a_person.png) | ![Alerts](readme/alerts.png) |

![Setup Wizard](readme/setup.png)

</details>

---

## 📦 Quick Start

### Prerequisites

1. Install a supported Android emulator and sign in to Clash of Clans.
2. **Set the in-game language to English** (`Settings → Language`) — button and OCR recognition depend on English UI text. Windows itself and the COCFARM UI can be in Chinese or any of the 30 bundled locales.

#### Tested Emulators

| Emulator | Tested Version | Android | Notes |
|---|---|---|---|
| [BlueStacks 5](https://www.bluestacks.com/) | `5.22.110.1028` (Pie 64-bit) | 9 | Auto-configured to `860×672` |
| [LDPlayer 9](https://www.ldplayer.net/) | `9.5.25.0` | 9 | Supports instance cloning |
| [LDPlayer 14](https://www.ldplayer.net/) | `14.0.29.2` | 14 | Supports instance cloning |
| [MuMu Player](https://www.mumuplayer.com/) | `6.8.9.0` | 15 | Supports instance cloning |

### Option A: Run from Source (Recommended for Latest Fixes)

```powershell
git clone https://github.com/xxxxxgold/YunCOC.git
cd YunCOC
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Launch the desktop GUI (or double-click 启动COCFARM.bat on Windows)
farmbot gui
```

### Option B: Prebuilt Windows Executable

Download `COCFARM-windows.zip` from [Releases](https://github.com/xxxxxgold/YunCOC/releases), unzip to any folder, and run `COCFARM.exe`.

<details>
<summary><b>CLI Commands & Keyboard Shortcuts</b></summary>

```powershell
farmbot gui       # Launch desktop GUI
farmbot run       # Run headless without GUI
farmbot devices   # List emulator instances and ADB ports
farmbot inspect   # Show live loot, troop cards, and deploy points
farmbot pictures  # Check template images and report missing assets
```

- **Shortcuts:** `F5` Start · `Esc` Pause · `Ctrl+F` Find a setting · `Ctrl+1`..`Ctrl+9` Switch pages.
- **Diagnostics:** Check `logs/farmbot.log` and `screens/errors/` when troubleshooting.

</details>

---

## 🌿 Branch Strategy & Upstream Sync

| Branch / Remote | Role | Policy |
|---|---|---|
| `main` | **Stable Release Line** | Daily-driver stable branch; only accepts verified merges from `dev` or critical hotfixes. |
| `dev` | **Experimental Line** | Active development, feature experiments, and upstream merge staging. |
| `upstream` (`BilinP/COCFARM`) | **Upstream Source (Read-Only)** | Tracks official upstream commits for clean three-way merges. |

```powershell
# Pull upstream updates into dev, test, then promote to main
git fetch upstream
git checkout dev
git merge upstream/main
pytest -m "not gui"
git checkout main
git merge --no-ff dev
git push origin main dev
```

For full contributor guidelines, commit conventions, and testing commands, see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 🤝 Acknowledgements & License

- **Upstream Project:** Deeply grateful to [BilinP/COCFARM](https://github.com/BilinP/COCFARM) for creating the clean-room architecture, OpenCV detectors, and Fluent Widgets UI.
- **License:** Distributed under the [GNU General Public License v3.0 or later](LICENSE). Bundled third-party components (PySide6, PyQt-Fluent-Widgets, OpenCV, etc.) are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
