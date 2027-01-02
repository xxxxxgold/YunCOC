# Contributing to YunCOC / 贡献指南

Thank you for your interest in contributing to **YunCOC**!
感谢你对 **YunCOC** 的关注与支持。

---

## 🌿 Branching & Release Model / 分支模型

| Branch / Remote | Purpose | Target for PRs |
|---|---|---|
| `main` | Stable release line (daily-driver) / 稳定主线 | Verified merges from `dev` & urgent hotfixes |
| `dev` | Experimental & integration line / 实验支线 | **Default PR target for features & fixes** |
| `upstream` (`BilinP/COCFARM`) | Read-only upstream remote / 上游只读源 | Synced via three-way merge |

- New features and experimental changes should branch off `dev` and open Pull Requests against `dev`.
- Only tested and stabilized changes on `dev` are merged into `main`.

---

## 🏷️ 版本号与发布规范 / Versioning & Release Rules

- **标准三段式版本号（禁用自定义后缀）**：发布标签统一采用 `vX.Y.Z`（例如 `v1.18.0`），严禁使用 `-yun.1` 等额外后缀。
- **从 `.0` 起步递增**：同步上游大/次版本时从 `.0` 开始（如 `v1.18.0`），后续 YunCOC 自身发版依次递增修订位（`v1.18.0` → `v1.18.1` → `v1.18.2`…），确保与软件内置三段式版本比较（`farmbot/update.py`、`farmbot/recovery.py`）完全一致。
- **发版同步清单**：每次递增版本号前，需同步更新 `farmbot/__init__.py`（`__version__`）、`pyproject.toml`（`version`）、`farmbot/whatsnew.py`（对应版本 `NOTES`）及中文 `CHANGELOG.md`（`## [X.Y.Z]`）。
- **YunCOC 产物命名与中文发布说明**：Windows 打包与自动更新统一使用 `YunCOC-windows.zip`、`YunCOC.exe`、`YunCOC-files.json`、`YunCOC-part-*.zip`；GitHub Release 正文统一使用简体中文，由 `packaging/release_notes.py` 从 `CHANGELOG.md` 提取生成，保持 `generate_release_notes: false`。

---

## 🔄 Syncing Upstream Updates / 合并上游更新指南

### One-Click Script (PowerShell 7) / 一键同步脚本（推荐）

```powershell
# 1. Check whether upstream BilinP/COCFARM has new commits / 检查上游新提交
pwsh -File tools/sync_upstream.ps1 -CheckOnly

# 2. Fetch and merge upstream into `dev` for testing / 拉取并合入实验支线 dev
pwsh -File tools/sync_upstream.ps1

# 3. After testing, promote `dev` to stable `main` and push / 验证通过后合回主线并推送
pwsh -File tools/sync_upstream.ps1 -PromoteMain -Push
```

### Manual Git Steps / 手动步骤

Configure the upstream remote once (if cloning fresh):

```powershell
git remote add upstream https://github.com/BilinP/COCFARM.git
git remote set-url --push upstream no_push
```

Whenever `BilinP/COCFARM` publishes new commits:

```powershell
# 1. Fetch upstream without altering local branches
git fetch upstream

# 2. (Optional) Fast-forward local mirror branch
git checkout upstream-main
git merge --ff-only upstream/main

# 3. Merge upstream into the experimental branch `dev` first
git checkout dev
git merge upstream/main
# Resolve any conflicts, then run tests:
pytest -m "not gui"

# 4. Promote verified changes into stable `main`
git checkout main
git merge --no-ff dev
git push origin main dev
```

> [!TIP]
> Keeping localization additions isolated in `locales/zh-CN.extra.json`, `farmbot/zh_log.py`, and `farmbot/zh_terms.py` minimizes merge conflicts when pulling upstream updates.

---

## 🛠️ Local Development & Testing / 本地开发与测试

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Fast non-GUI test suite
pytest -m "not gui"

# Targeted test run
pytest tests/test_airzap.py
```

### Local-Only Directories / 仅限本地目录

- `docs/` and AI workflow/agent directories (`.trellis/`, `.agent/`, `.agents/`, `.codex/`, `.claude/`, `AGENTS.md`, etc.) are intentionally gitignored for local-only use and must not be committed.
- Never commit `.env*`, API keys, webhooks, bot tokens, or personal game data.

---

## 📝 Pull Request & Privacy Checklist / 提交规范与隐私红线

1. Follow concise Conventional Commit prefixes (`feat:`, `fix:`, `docs:`, `chore:`, `local:`).
2. Keep PRs focused and include targeted `pytest` verification output.
3. **Never commit personal game data**: `farmbot.toml`, `profiles/`, `screens/`, `attacks.csv`, `commander.jsonl`, `web-devices.json`, or account screenshots.
4. Respect the [GNU GPL v3.0+](LICENSE) license and preserve attribution to upstream [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM).
