# Changelog

All notable changes to **YunCOC** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

### Added
- **AI Diagnostic Flight Recorder (`farmbot/trace.py`, `farmbot/trace_report.py`, `AI_TRACE_GUIDE.md`)**:
  - Added three-tier runtime recording (`off` / `blackbox` / `full`) via `[trace]` config, capturing deduplicated WebP/PNG keyframes, template match boxes/scores, click/swipe trajectories (`ref` + `dev` coordinates + caller frames), per-farm isolated `DEBUG` logs, and `summary.md` AI triage digests.
  - Added battle formation and deploy-point tracing (`battle_plan`) across Home Village (`attack.py`), Builder Base (`builder.py`), and Clan Capital (`capital.py`) with offline tactical overlay rendering and privacy-redacted `.zip` export (`farmbot trace list|render|digest|export` and `farmbot run --trace`).
  - Added **Settings → Help → AI diagnostic recording** controls, Dashboard live recording indicator + one-click **Save snapshot**, and synced `locales/en.json`, `locales/zh-CN.json`, and `farmbot/assets/skeletons.json`.
- **Repository & Open-Source Infrastructure**: Initialized `YunCOC` dual-branch workflow (`main` stable line + `dev` experimental line) with read-only `upstream` tracking for `BilinP/COCFARM`.
- **Multilingual Documentation**: Added high-readability documentation in English (`README.md`), Simplified Chinese (`README.zh-CN.md`), Japanese (`README.ja.md`), and Korean (`README.ko.md`), along with `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, and PR templates.
- **Security & Privacy Hardening**: Added `.gitignore` protections for local AI tool directories (`.trellis/`, `.agent/`, `.codex/`, `AGENTS.md`, etc.), runtime cache JSONs (`rewards.json`, `upgradable.json`, `obstacles.json`), and common secret/key/env files (`.env*`, `*.pem`, `*.key`, `*secret*.json/toml`).

### Changed
- **Vision & Runtime Performance (`farmbot/vision.py`, `farmbot/villageparts/popups.py`, `farmbot/tasks/builder.py`)**:
  - Replaced OpenCV's scalar masked loop with exact FFT-backed `TM_CCOEFF_NORMED` (`_masked_scores`) and `_full_level` pre-warming for binary-masked map templates, speeding up `builder/obstacles/map` by 3.6× (`1663ms → 464ms`) and `craft/station` by 3–10× (`437–1406ms → 141ms`) with identical match scores.
  - Scoped `other_device_reload()`'s loose `buttons/reload` likeness check to the centered dialog region, cutting live latency spikes from `562–1203ms` down to `≤32ms`.
  - Added per-stage `sped_up` guard in `builder.attack()` to avoid re-scanning `builder/speed_1x` after switching to `4x`.

### Fixed
- **Builder Base Walls & Hero Logging (`farmbot/tasks/builder.py`, `farmbot/botparts/builder_base.py`)**: Skipped `builder.upgrade_walls()` immediately when `free_builders(game) == 0` (~35s saved per cycle) and fixed `"hero and "` log output when `use_hero=False`.
- **Build List OCR Rescue (`farmbot/tasks/row_names.py`, `farmbot/tasks/build_list.py`)**: Wired single-row fallback OCR with clean black-on-white ink extraction (`_clean_row_bw`), rescuing 10/10 previously missed `X-Bow x 2` rows during upgrade list surveys.
- **False Manual-Pause Guard (`farmbot/manual.py`)**: Checked cursor window PID (`WindowFromPoint`) before attributing mouse clicks to the emulator, preventing 3-minute false pauses when clicking other apps while the emulator is still foreground.
- **Battle Tuner & Recorder Fixes (`farmbot/commander.py`, `farmbot/tasks/attack.py`, `farmbot/trace.py`, `farmbot/trace_report.py`, `farmbot/bot.py`)**: Preserved pre-zap spells for `tuner.same_army()`, prioritized `battle_plan`/`error` frames in overlay rendering, added live 15s `meta.json` refresh, restored zero-arg `Bot._save_error_screen()` compatibility, and closed 25+ Chinese live-log (`zh_log`) translation gaps.

---

## [1.17.0-yun.1] - Based on Upstream `BilinP/COCFARM` (`v1.17.0+` / `fea19a3`)

### Added
- **Full Simplified Chinese (`zh-CN`) Localization**:
  - Extended desktop GUI, Web Dashboard (`farmbot/web.py`), `v1.17` What's New dialog, Shop free gift, and reward links translations (`locales/zh-CN.json`, `locales/zh-CN.extra.json`).
  - Built live runtime log translation engine (`farmbot/zh_log.py`) and Clash of Clans glossary (`farmbot/zh_terms.py`).
- **Windows OCR & Launcher Enhancements**:
  - Added English-first Windows OCR preference in `farmbot/winocr.py`, `farmbot/ocr.ps1`, and `farmbot/ocr_lines.ps1`.
  - Added `启动COCFARM.bat` launcher injecting `USE_PS5=1` for hosts running PowerShell 7 alongside Windows PowerShell 5.1.

### Changed
- **Farming Lightning Utilization**: Automatically casts remaining Lightning Spells onto the next Air Defense during Home Village farming (`farmbot/tasks/attack.py`).
- **Queen Walk Healer Fallback**: Falls back to the built-in Healer template when custom user captures are unavailable (`farmbot/tasks/walk.py`).

### Fixed
- Skipped attempting to deploy an upgrading Builder Base hero (`farmbot/botparts/builder_base.py`).
- Prevented repeated Clan Castle troop request spam once the castle is already full (`farmbot/botparts/clan.py`, `farmbot/tasks/clan.py`).
- Fixed post-spell single-troop misclassification on the army bar (`farmbot/armybar.py`, `farmbot/bot.py`).
- Fixed left-regex mismatch and single-placeholder formatting edge cases in `farmbot/i18n.py` and `farmbot/guiparts/pictures.py`.
