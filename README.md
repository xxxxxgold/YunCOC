<div align="center">

<img src="farmbot/assets/cocfarm.png" alt="YunCOC Logo" width="112">

# YunCOC

**Windows Clash of Clans Automation Suite · `v1.18.0-yun.1`**

*Silent background ADB + OpenCV automation for Home Village farming, Builder Base battles, Clan Capital raids, upgrades, multi-account orchestration, and AI-assisted diagnostic tracing.*

[![Windows Build](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml/badge.svg)](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml)
[![Release](https://img.shields.io/github/v/release/xxxxxgold/YunCOC?label=Release&color=2ea44f)](https://github.com/xxxxxgold/YunCOC/releases)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows&logoColor=white)](#supported-emulators)

**English** · [简体中文](README.zh-CN.md)

[Highlights](#-highlights) · [Screenshots](#-interface-gallery) · [Core Capabilities](#-core-capabilities) · [AI Diagnostic Tracing](AI_TRACE_GUIDE.md) · [Quick Start](#-quick-start) · [Changelog](CHANGELOG.md)

</div>

> [!WARNING]
> **Disclaimer & Account Risk:** YunCOC is an unofficial open-source project and is not affiliated with or endorsed by Supercell. *Clash of Clans* is a trademark of Supercell Oy. Using automation software violates Supercell's Terms of Service and carries account suspension risk—use strictly at your own discretion.

<p align="center">
  <img src="readme/dashboard.png" alt="YunCOC Dashboard" width="900">
</p>

---

## ✨ Highlights

YunCOC focuses on reliable unattended farming, deep Chinese usability, high-speed vision, and reproducible debugging:

| Area | What YunCOC Delivers |
|---|---|
| 🎥 **AI Diagnostic Flight Recorder** | Three-tier runtime recording (`off` / `blackbox` / `full`) with WebP/PNG keyframes, click/swipe trajectories, battle-plan tactical overlays, and one-click privacy-redacted `.zip` bundles for AI triage ([AI Trace Guide](AI_TRACE_GUIDE.md)). |
| 🌏 **Complete `zh-CN` Experience** | 2,032 aligned UI keys across desktop GUI, LAN Web Dashboard (`farmbot/web.py`), What's New notes, plus real-time Chinese live-log engine (`farmbot/zh_log.py`) and Clash of Clans glossary (`farmbot/zh_terms.py`). |
| ⚡ **FFT Vision & OCR Rescue** | Exact FFT-backed masked template matching (`3.6×–10×` faster obstacle/station scans), scoped disconnect detection (`≤32 ms`), English-first Windows OCR on Chinese Windows hosts, and single-row B/W OCR rescue (`10/10` on missed build-list rows). |
| 🎯 **v1.18 Combat & Upgrade Control** | Auto-opens red event reward cards (`Tap!`), folds event bars before sailing to Builder Base, granular Home Hero / Builder Base building & research pickers with *"Then upgrade the rest"*, **Fill, then close** idle mode, **Setup assistant**, and visual **Army builder**. |
| 🛡️ **Field-Tested Stability Guards** | Spends remaining farming Lightnings on the next Air Defense, auto-skips upgrading Builder Base heroes, backs off Clan Castle requests when full (reset immediately after attacks), fixes post-spell single-unit misclassification, and guards manual pause with cursor window PID. |

---

## 🚀 Core Capabilities

- **Home Village Farming:** Town-Hall-scaled loot filters, red-line troop/hero/spell deployment, Queen Walk with built-in Healer template fallback, full Lightning utilization against Air Defenses, Dark Elixir super-troop boost, and automatic Shop free gift / reward link claiming.
- **Builder Base & Auto-Switch:** Two-stage Builder battles, Clock Tower free boost, hourly free wall placement, Builder Base wall/building/research priorities, and seamless auto-switching between Home Village and Builder Base when storages fill.
- **Clan Capital & Clan Operations:** Automated Raid Weekend attacks, smart Clan Castle donations, and full-castle-aware troop requests (strictly zero gem spending).
- **Multi-Instance & Humanized Rhythm:** Manage multiple MuMu / LDPlayer / BlueStacks instances in parallel with active hours, randomized breaks, humanized tap/swipe variance, LAN browser dashboard, and automatic recovery from disconnects or maintenance breaks.

---

## 🖼️ Interface Gallery

<details>
<summary><b>Click to browse YunCOC Desktop UI screenshots (Home, Attacking, Upgrades, Builder Base, AI Trace, Multi-Farm &amp; more)</b></summary>

| Home Village &amp; Collecting | Attacking, Spells &amp; Queen Walk |
|---|---|
| ![Home Village](readme/home_village.png) | ![Attacking](readme/attacking.png) |

| Upgrade &amp; Hero Priorities | Builder Base &amp; Auto-Switch |
|---|---|
| ![Upgrades](readme/upgrades.png) | ![Builder Base](readme/builder_base.png) |

| AI Diagnostic Recording (Settings) | Humanized Behavior (Like a Person) |
|---|---|
| ![AI Diagnostic Recording](readme/setup.png) | ![Like a Person](readme/like_a_person.png) |

| Schedule &amp; Breaks | Multi-Instance Farm Manager |
|---|---|
| ![When to Play](readme/when_to_play.png) | ![Multi-Instance Farms](readme/farms.png) |

| Attack History &amp; Statistics | Raid Weekend &amp; Alerts |
|---|---|
| ![History](readme/history.png) | ![Raid Weekend](readme/raid_weekend.png) |

<p align="center">
  <img src="readme/alerts.png" alt="Alerts and LAN Web Dashboard" width="760">
</p>

</details>

---

## 📦 Quick Start

### Prerequisites

1. Windows 10/11 with a supported Android emulator and Clash of Clans signed in.
2. **In-game language set to English** (`Settings → Language`) for template & OCR accuracy; Windows OS and YunCOC UI can run in Simplified Chinese or English.

#### Supported Emulators

| Emulator | Tested Version | Android | Notes |
|---|---|---|---|
| [MuMu Player 12](https://www.mumuplayer.com/) | `6.8.9.0` | 15 | Recommended; multi-instance ready |
| [LDPlayer 9 / 14](https://www.ldplayer.net/) | `9.5.25.0` / `14.0.29.2` | 9 / 14 | Multi-instance cloning supported |
| [BlueStacks 5](https://www.bluestacks.com/) | `5.22.110.1028` (Pie 64-bit) | 9 | Auto-configured to `860×672` |

### Option A: Run from Source (Recommended)

```powershell
git clone https://github.com/xxxxxgold/YunCOC.git
cd YunCOC
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Launch the desktop GUI (or double-click 启动COCFARM.bat on PowerShell 7 hosts)
farmbot gui
```

### Option B: Windows Release Package

Download the latest release archive from [YunCOC Releases](https://github.com/xxxxxgold/YunCOC/releases), extract to a local directory, and run `COCFARM.exe`.

<details>
<summary><b>CLI Commands & Keyboard Shortcuts</b></summary>

```powershell
farmbot gui               # Launch desktop GUI
farmbot run               # Run headless (Ctrl+C to stop)
farmbot run --trace full  # Run with full AI diagnostic recording
farmbot trace list        # Inspect recorded diagnostic sessions
farmbot devices           # List detected emulator instances and ADB ports
farmbot inspect           # Inspect live loot, troop bar, and deploy lines
farmbot pictures          # Audit template images and report missing assets
```

- **Shortcuts:** `F5` Start · `Esc` Pause · `Ctrl+F` Search settings · `Ctrl+1`..`Ctrl+9` Switch pages.
- **Logs & Artifacts:** Runtime logs in `logs/farmbot.log`, error captures in `screens/errors/`, diagnostic sessions in `traces/`.

</details>

---

## 🌿 Branch Workflow

| Branch | Purpose |
|---|---|
| `main` | **Stable Release Line** — verified builds promoted from `dev` and tagged for [Releases](https://github.com/xxxxxgold/YunCOC/releases). |
| `dev` | **Active Development Line** — daily feature engineering, optimizations, and release staging. |

See [CHANGELOG.md](CHANGELOG.md) for release history and [CONTRIBUTING.md](CONTRIBUTING.md) for development conventions.

---

## 📄 License

YunCOC is free software distributed under the [GNU General Public License v3.0 or later](LICENSE). It is a modified derivative of [BilinP/COCFARM](https://github.com/BilinP/COCFARM) under GPLv3+; third-party component licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
