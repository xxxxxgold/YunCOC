<div align="center">

<img src="farmbot/assets/cocfarm.png" alt="YunCOC 图标" width="112">

# YunCOC

**Windows 平台部落冲突（Clash of Clans）自动化打鱼与多语言增强版**

*基于 ADB 与 OpenCV，在雷电、MuMu 或蓝叠安卓模拟器中自动完成主世界打鱼、夜世界对战、部落都城突袭、村庄资源托管与多账号协同挂机。*

[![Windows Build](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml/badge.svg)](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](#已实测模拟器)
[![Upstream](https://img.shields.io/badge/Upstream-BilinP%2FCOCFARM-2ea44f?logo=github)](https://github.com/BilinP/COCFARM)

[English](README.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md)

[快速开始](#-快速开始) · [YunCOC 专属增强](#-yuncoc-专属增强) · [AI 排错录制](AI_TRACE_GUIDE.md) · [界面预览](#-界面预览) · [分支策略与上游同步](#-分支策略与上游同步) · [更新日志](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md)

</div>

> [!IMPORTANT]
> **非官方声明与上游致谢：** 本项目与 Supercell 没有任何官方关联或背书，*Clash of Clans（部落冲突）* 为 Supercell Oy 注册商标。**YunCOC** 是基于开源项目 [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM)（GPLv3+）深度本地化与增强维护的分支版本，保持完整提交历史以便随时合并上游更新。

> [!WARNING]
> **账号风险提示：** 使用自动化脚本违反 Supercell 服务条款，可能导致账号被临时封禁或永久封号。请务必仅在可承担风险的账号上使用，后果由使用者自行承担。

<p align="center">
  <img src="readme/dashboard.png" alt="YunCOC 仪表盘" width="900">
</p>

---

## ✨ YunCOC 专属增强

在严格兼容上游 `BilinP/COCFARM`（`v1.17.0+` / `fea19a3`）基础上，YunCOC 针对中文用户和实战挂机场景做了以下深度优化：

| 优化维度 | 具体增强内容 |
|---|---|
| 🌏 **全量简体中文化** | 补全桌面 GUI、Web 远程仪表盘（`farmbot/web.py`）、`v1.17` 更新说明弹窗、商店免费礼包与奖励链接等界面翻译；内置实时运行日志中文翻译引擎（`farmbot/zh_log.py`）与部落冲突专有名词词库（`farmbot/zh_terms.py`）。 |
| 🔎 **英文优先 Windows OCR 与兼容启动** | 针对中文 Windows 系统优化 `winocr.py` / `ocr.ps1` / `ocr_lines.ps1`，默认优先使用英文 OCR 提升识别率；附带 `启动COCFARM.bat`（自动注入 `USE_PS5=1`），兼容同时安装了 PowerShell 7 的主机环境。 |
| ⚡ **打鱼雷电法术利用率提升** | 主世界打鱼阶段自动将剩余雷电法术继续劈向下一座防空火箭（`farmbot/tasks/attack.py`），减少法术浪费。 |
| 👸 **天女前戏天使模板回退** | 未单独截取自定义天使卡牌时，天女前戏自动回退使用内置天使模板（`farmbot/tasks/walk.py`）。 |
| 🛠️ **实战稳定性修复** | 修复夜世界英雄升级期间仍尝试下兵（`builder_base.py`）、部落城堡已满仍反复请求增援刷屏（`clan.py`），以及释放法术后单兵误识别（`armybar.py`）等问题。 |
| 🎥 **AI 诊断录制（黑匣子 / 全量）** | 在 **设置 → 帮助** 一键开启运行录制，或运行中点击主界面「抓取现场」，按统一时间轴保存截图、点击轨迹、模板识别、三大战斗模式阵型下兵点位与全量调试日志，支持可视化叠加图与脱敏压缩包一键导出给 AI 排错，详见 [AI 排错指南](AI_TRACE_GUIDE.md)。 |

---

## 🚀 核心功能一览

- **主世界智能打鱼：** 按大本营等级自动匹配建议搜索阈值，紧贴红线精准下兵、开英雄技能与施放法术；支持自动用暗黑重油强化超级兵（绝不消耗宝石），爆仓后提前停战。
- **夜世界对战与自动切换：** 自动执行夜世界两阶段战斗（推荐纯暗夜女巫配兵）、触发英雄技能与时光钟楼免费加速；开启「自动切换」后，一侧仓库满载即自动切去另一侧继续刷资源。
- **部落都城突袭（Beta）：** 突袭周末自动耗尽攻击次数，配合超级矿工在推进前方精准丢治疗与雷电法术。
- **村庄托管与部落协作：** 自动收菜、领取战利品车与宝石矿井；按需开启刷墙、升级建筑/英雄/实验室/战宠、升级大本营、清理普通障碍物以及自动捐兵与请求增援（全程零宝石消耗）。
- **多账号协同与拟人防检测：** 在 **农场** 页面混搭管理多个模拟器实例（雷电 / MuMu / 蓝叠），按玩家标签自动匹配独立配置；支持时段排班、随机休息、拟人点击偏移、战果统计、Discord 通知以及卡死/维护自动恢复。

---

## 🖼️ 界面预览

<details>
<summary><b>点击展开全部界面截图（共 11 张）</b></summary>

| 多账号农场管理 | 主世界：搜鱼条件 |
|---|---|
| ![多账号管理](readme/farms.png) | ![主世界设置](readme/home_village.png) |

| 主世界：进攻配置 | 主世界：自动升级 |
|---|---|
| ![进攻配置](readme/attacking.png) | ![升级配置](readme/upgrades.png) |

| 部落都城突袭 | 建筑大师基地（夜世界） |
|---|---|
| ![突袭周末](readme/raid_weekend.png) | ![夜世界设置](readme/builder_base.png) |

| 历史战绩统计 | 运行时段与休息 |
|---|---|
| ![历史战绩](readme/history.png) | ![运行排班](readme/when_to_play.png) |

| 拟人操作习惯 | Discord 通知告警 |
|---|---|
| ![拟人习惯](readme/like_a_person.png) | ![Discord 告警](readme/alerts.png) |

![首次配置向导](readme/setup.png)

</details>

---

## 📦 快速开始

### 运行前提

1. 安装支持的安卓模拟器，并在其中登录部落冲突账号。
2. **游戏内语言必须设为 English**（游戏设置 → Language），按钮识别和 OCR 依赖英文游戏文本；Windows 系统与 COCFARM 软件界面可自由使用简体中文或其他 30 种内置语言。

#### 已实测模拟器

| 模拟器 | 实测版本 | Android 版本 | 说明 |
|---|---|---|---|
| [BlueStacks 5（蓝叠）](https://www.bluestacks.com/) | `5.22.110.1028`（Pie 64 位） | 9 | 自动设置 `860×672` 分辨率 |
| [LDPlayer 9（雷电 9）](https://www.ldplayer.net/) | `9.5.25.0` | 9 | 支持一键克隆多开实例 |
| [LDPlayer 14（雷电 14）](https://www.ldplayer.net/) | `14.0.29.2` | 14 | 支持一键克隆多开实例 |
| [MuMu 模拟器](https://www.mumuplayer.com/) | `6.8.9.0` | 15 | 支持一键克隆多开实例 |

### 方式一：源码部署（推荐，及时获取最新修复）

```powershell
git clone https://github.com/xxxxxgold/YunCOC.git
cd YunCOC
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 启动桌面界面（Windows 也可直接双击根目录的 启动COCFARM.bat）
farmbot gui
```

### 方式二：下载预编译程序

前往 [Releases 页面](https://github.com/xxxxxgold/YunCOC/releases) 下载 `COCFARM-windows.zip`，解压后双击运行 `COCFARM.exe`。

<details>
<summary><b>常用 CLI 命令与快捷键</b></summary>

```powershell
farmbot gui                     # 启动桌面图形界面
farmbot run                     # 无窗口命令行模式运行
farmbot run --trace blackbox    # 开启黑匣子录制（出错自动落盘前 60 秒）
farmbot trace list              # 查看已录制的 AI 诊断会话
farmbot trace render <会话目录> # 生成点击/阵型/识别叠加标注图
farmbot trace export <会话目录> --redact --render  # 导出脱敏诊断包
farmbot devices                 # 列出所有模拟器实例及其 ADB 端口
farmbot inspect                 # 实时查看识别到的资源、兵种卡片与下兵点
farmbot pictures                # 检查模板素材完整度并列出缺失项
```

- **快捷键：** `F5` 开始 · `Esc` 暂停 · `Ctrl+F` 搜索设置项 · `Ctrl+1` ~ `Ctrl+9` 切换页面。
- **排障定位：** 异常时可开启 **设置 → 帮助 → AI 诊断录制**（详见 [AI 排错指南](AI_TRACE_GUIDE.md)），或查看 `logs/farmbot.log` 与 `screens/errors/`。

</details>

---

## 🌿 分支策略与上游同步

| 分支 / 远程 | 定位 | 维护策略 |
|---|---|---|
| `main` | **稳定主线** | 日常稳定使用分支，仅合并经 `dev` 验证通过的功能与修复。 |
| `dev` | **实验支线** | 新特性试验、激进重构与上游更新预演合入分支。 |
| `upstream`（`BilinP/COCFARM`） | **上游只读源** | 追踪官方仓库最新进度，通过标准三方合并平滑同步。 |

```powershell
# 拉取上游最新提交 -> 先合入 dev 验证 -> 测试通过后合回 main
git fetch upstream
git checkout dev
git merge upstream/main
pytest -m "not gui"
git checkout main
git merge --no-ff dev
git push origin main dev
```

完整协作流程、提交规范与本地测试说明详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## 🤝 致谢与开源协议

- **上游致谢：** 衷心感谢原作者 [`BilinP/COCFARM`](https://github.com/BilinP/COCFARM) 打造了清晰优雅的开源架构、OpenCV 识别体系与 Fluent Widgets 界面。
- **开源协议：** 本项目遵循 [GNU General Public License v3.0 或更高版本（GPLv3+）](LICENSE) 开源；随项目分发的第三方组件（PySide6、PyQt-Fluent-Widgets、OpenCV 等）许可清单见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
