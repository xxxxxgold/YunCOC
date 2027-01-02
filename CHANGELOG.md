# Changelog

All notable changes to **YunCOC** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

### Added
- **AI Trace Latency & Retry Diagnostics (`farmbot/trace.py`)**: Extended `summary.md` with **Performance & Latency Breakdown** (frame capture stats, action timings, top cumulative Vision hotspots, and slow `>=250ms` spikes) and **Notable Retry & Fallback Logs** for single-file AI bottleneck triage.

### Changed
- **Vision Engine & Region Scoping (`farmbot/vision.py`, `farmbot/villageparts/rewards.py`, `farmbot/tasks/village.py`, `farmbot/tasks/attack.py`, `farmbot/screens.py`, `farmbot/attackparts/pace.py`)**:
  - Lowered FFT `_masked_scores()` threshold (`MASKED_WORTH = 15,000`) to accelerate cropped masked templates (`buttons/chest_tap/card_event`, `buttons/chest_sword/card_event`) by 2.5–3×, lowered `SIDE_BY_SIDE` from 4 to 2 (~2× faster on 2–3 template folders like `buttons/return_home`, `buttons/end_battle`, `buttons/continue`), and deduplicated identical small-template scale candidates with `_full_level` pre-warming in `passing_scale()`.
  - Unified `REWARD_BANNER_AREA` (`find_pick_reward`) across `village.py`, `attack.py`, `rewards.py`, and `screens.py` prefetch (cutting `buttons/pick_reward` live from `20.3ms → 4.6ms` avg across 430 calls), added parallel `game.prefetch()` to `village.clear_popups()`, and scoped `buttons/speed_1x`/`speed_4x`, `builder/speed_1x`, `builder/battle_starts`, `builder/battle_ends`, and `builder/return_home` to their fixed regions. Overall live Vision latency dropped 3.9× in Home Village (`29.5s → 7.5s`) and >2× in Builder Base.
- **Action & Device Efficiency (`farmbot/game.py`, `farmbot/device.py`, `farmbot/botparts/builder_base.py`, `farmbot/botparts/village.py`, `farmbot/tasks/builder.py`, `farmbot/tasks/walk.py`)**: Slowed `recentre()` drags (`RECENTRE_DRAG_MS = 700`) to eliminate 2× emulator fling overshoot and waited for coasting to settle before caching `_zoomed_view`, upgraded `_zoomed_views` to a 4-slot LRU cache (with `<=1.08×` scale check on older entries) so post-battle returns skip redundant 5s pinches across 2-stage battles, recognized `>=1%` scale shrinks (`QUICK_ZOOM_RATIO = 0.99`) in `zoom_out(quick=True)` to eliminate double pinches on slightly-zoomed Stage 2 transitions, removed redundant pre-battle `zoom_out()` in `builder_cycle()`, skipped 5s Home Village `zoom_out()` when storages are full and neither seasonal `"ice"` bubbles nor the Craft Event station are visible, cached static ADB pinch scripts across pinches, and skipped unused full-screen HSV `sight()` scans during Queen Walks without Invisibility Spells or Spirit Fox.

### Fixed
- **Builder Base Stage 2 Ability Delay (`farmbot/tasks/builder.py`)**: Skipped 0-tap dead/spent troop ability batches immediately instead of sleeping `ability_delay` (~6s each), preventing fresh Stage 2 reinforcement troops from waiting 12+ seconds to fire their abilities.
- **Auto-Switch Village Transition Wait (`farmbot/bot.py`)**: Skipped the 60–94s `IDLE_WAIT` sleep when `cycle()` actively switched villages (e.g. full Home Village → Builder Base in `auto` mode), sailing over immediately instead of idling.
- **Queen Walk / Earthquake Entry Side vs Lightning Order (`farmbot/tasks/attack.py`)**: Resolved the single-side `quake_front()` push side before running `airzap.zap()` and `lightning_target` so Lightning Spells always destroy the Air Defenses on the actual entry side first instead of clearing the opposite side and walking into a full-HP Air Defense.
- **Phantom Spell Card Past Selected Spell (`farmbot/armybar.py`)**: Stopped promoting one-sided uncounted empty slots bleeding off a selected spell's glowing border into phantom `"spell"` cards (eliminating 7s deploy-failure stalls and `tuner` army-mismatch rejections).
- **Air Defense Rubble Rejection & Template Guard (`farmbot/tasks/airzap.py`, `farmbot/tasks/darkrun.py`)**:
  - Tightened `CORE_SHIFT` (`4 → 1 px`) and added pre-zap core pixel MAD check (`CORE_MAD_MAX = 24.0`, `SELF_KEEP = 0.50`, `BORDER_SELF = 0.65`) after Round 6 live traces caught scorched rubble mimicking dark AD contrast and wasting bolts #4–#8; verified 100% separation across all 24 live zap samples.
  - Guarded `game.has(T.AIR_DEFENSE)` in `_capture_baseline()` / `_template_score()` to prevent `FileNotFoundError` aborting Lightning spells, and scaled `darkrun.aim_point()` `DRILL_FEET` by `h / 920` instead of aspect-dependent width.
- **Full Clan Castle Grey Request Button (`farmbot/tasks/clan.py`)**: Added HSV saturation check (`_request_grey`, `< 15`) before tapping `T.REQUEST` so desaturated full-castle buttons skip wasted taps and 4s Send waits.
- **Manual-Pause Key Hygiene (`farmbot/manual.py`)**: Ignored OS modifier, lock, media/volume, and IME keys (`IGNORE_KEYS`) while logging triggering PIDs/keys at `DEBUG` level to prevent 3-minute false pauses from `Alt+Tab` or volume keys.
- **GUI Lifecycle & Localization (`farmbot/guiparts/browser.py`, `farmbot/guiparts/cards.py`, `farmbot/guiparts/home_village.py`, `farmbot/zh_notify.py`, `farmbot/knownfixes.py`, `farmbot/web.py`, `locales/zh-CN.extra.json`)**:
  - Added `shiboken6.isValid()` guards against deleted Qt C++ objects on window close and restored lazy `gui.notice` lookup in `home_village.py`.
  - Fixed single-upgrade Chinese notifications leaking English `done Sat 14:20.`, completed `zh-CN` coverage for `v1.18.0` Setup Assistant, `knownfixes.py`, `T.CHEST_SWORD`, and remaining live logs (`Result: 1 star`, `Touchscreen`, `trace.py`, `The boat is behind the Battle button / out of sight`), and preserved exact HTML `<option selected>` markup in English web dashboard mode.

---

## [1.18.0-yun.1] - 2027-01-02 (Based on Upstream `BilinP/COCFARM` `v1.18.0` / `639b0f1`)

### Added
- **Upstream `v1.18.0` Sync (`639b0f1`, 17 commits)**:
  - **Event Reward Cards Handling**: Added cutout templates (`templates/buttons/chest_sword/`, `templates/buttons/chest_tap/`) and OCR fallback (`"Tap!"`) to automatically open red event reward cards after battles without stalling.
  - **Granular Upgrade Picks & Ordering**: Added per-item selection, priority ordering, and **"Then upgrade the rest"** for Home Village heroes, Builder Base buildings, and Builder Base research (`farmbot/tasks/upgrade.py`, `farmbot/guiparts/home_village.py`, `farmbot/guiparts/builder_base.py`).
  - **Setup Assistant & Visual Army Builder**: Added rule-based **Setup assistant** (`farmbot/assistant.py`, `SetupAssistantDialog`) with conflict detection, log diagnostics, and undoable history, plus icon-based **Army builder** (`farmbot/army.py`, `ArmyBuilderDialog`).
  - **Fill, Then Close & Scheduling**: Added `upgrade.fill_then_pause` (farm until Home Village storages are full before closing the game until the next builder finishes), hourly free Builder Base wall placement, and configurable `bot.obstacles_every_hours` (1–168 h).
  - **Full `v1.18.0` `zh-CN` Localization & Live Logs**: Merged `locales/en.json` & `locales/zh-CN.json` to 2,032 aligned keys (preserving all AI Diagnostic Recorder & YunCOC custom polish), translated all 13 `v1.18.0` What's New entries (`locales/zh-CN.extra.json`), merged `farmbot/assets/skeletons.json`, and added `v1.18.0` live log rules in `farmbot/zh_log.py`.
- **AI Diagnostic Flight Recorder (`farmbot/trace.py`, `farmbot/trace_report.py`, `AI_TRACE_GUIDE.md`)**:
  - Added three-tier runtime recording (`off` / `blackbox` / `full`) via `[trace]` config, capturing deduplicated WebP/PNG keyframes, template match boxes/scores, click/swipe trajectories (`ref` + `dev` coordinates + caller frames), per-farm isolated `DEBUG` logs, and `summary.md` AI triage digests.
  - Added battle formation and deploy-point tracing (`battle_plan`) across Home Village (`attack.py`), Builder Base (`builder.py`), and Clan Capital (`capital.py`) with offline tactical overlay rendering and privacy-redacted `.zip` export (`farmbot trace list|render|digest|export` and `farmbot run --trace`).
  - Added **Settings → Help → AI diagnostic recording** controls, Dashboard live recording indicator + one-click **Save snapshot**, and synced `locales/en.json`, `locales/zh-CN.json`, and `farmbot/assets/skeletons.json`.
- **Repository & Open-Source Infrastructure**: Initialized `YunCOC` dual-branch workflow (`main` stable line + `dev` experimental line) with read-only `upstream` tracking for `BilinP/COCFARM`.
- **Multilingual Documentation**: Added high-readability documentation in English (`README.md`), Simplified Chinese (`README.zh-CN.md`), Japanese (`README.ja.md`), and Korean (`README.ko.md`), along with `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, and PR templates.
- **Security & Privacy Hardening**: Added `.gitignore` protections for local AI tool directories (`.trellis/`, `.agent/`, `.codex/`, `AGENTS.md`, etc.), runtime cache JSONs (`rewards.json`, `upgradable.json`, `obstacles.json`), and common secret/key/env files (`.env*`, `*.pem`, `*.key`, `*secret*.json/toml`).

### Changed
- **Upgrade List Top-Down Search (`farmbot/tasks/build_list.py`)**: Always resets scrolled upgrade lists back to the top before each scan so the dearest upgrades are never skipped (from upstream `v1.18.0`).
- **Vision & Runtime Performance (`farmbot/vision.py`, `farmbot/villageparts/popups.py`, `farmbot/tasks/builder.py`)**:
  - Replaced OpenCV's scalar masked loop with exact FFT-backed `TM_CCOEFF_NORMED` (`_masked_scores`) and `_full_level` pre-warming for binary-masked map templates, speeding up `builder/obstacles/map` by 3.6× (`1663ms → 464ms`) and `craft/station` by 3–10× (`437–1406ms → 141ms`) with identical match scores.
  - Scoped `other_device_reload()`'s loose `buttons/reload` likeness check to the centered dialog region, cutting live latency spikes from `562–1203ms` down to `≤32ms`.
  - Added per-stage `sped_up` guard in `builder.attack()` to avoid re-scanning `builder/speed_1x` after switching to `4x`.

### Fixed
- **Upstream `v1.18.0` Stability Fixes (`farmbot/tasks/attack.py`, `farmbot/tasks/builder.py`)**: Folded the left event bar before clicking the Builder Base boat so open events cannot block sailing, and added fallen Minion Prince / Archer Queen card templates so Revive Spells reliably detect every hero.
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
