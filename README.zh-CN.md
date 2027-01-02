<div align="center">

<img src="farmbot/assets/cocfarm.png" alt="YunCOC 图标" width="112">

# YunCOC

**Windows 平台部落冲突（Clash of Clans）自动化挂机与诊断套件 · `v1.18.0-yun.1`**

*基于 ADB 与 OpenCV 静默后台运行，支持主世界打鱼、夜世界对战、部落都城突袭、村庄自动升级、多账号协同以及 AI 诊断录制排错。*

[![Windows Build](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml/badge.svg)](https://github.com/xxxxxgold/YunCOC/actions/workflows/windows-exe.yml)
[![Release](https://img.shields.io/github/v/release/xxxxxgold/YunCOC?label=Release&color=2ea44f)](https://github.com/xxxxxgold/YunCOC/releases)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows&logoColor=white)](#已实测模拟器)

[English](README.md) · **简体中文**

[核心亮点](#-核心亮点) · [界面预览](#-界面预览) · [功能一览](#-功能一览) · [AI 诊断录制](AI_TRACE_GUIDE.md) · [快速开始](#-快速开始) · [更新日志](CHANGELOG.md)

</div>

> [!WARNING]
> **免责与账号风险声明：** YunCOC 为非官方开源工具，与 Supercell 没有任何官方关联或背书；*Clash of Clans（部落冲突）* 为 Supercell Oy 注册商标。使用自动化脚本违反游戏服务条款，存在封号风险，请仅在可承担风险的账号上使用。

<p align="center">
  <img src="readme/dashboard.png" alt="YunCOC 主仪表盘" width="900">
</p>

---

## ✨ 核心亮点

YunCOC 聚焦中文环境下的稳定无人值守挂机、视觉提速与可复现排错：

| 方向 | YunCOC 特色能力 |
|---|---|
| 🎥 **AI 诊断录制（黑匣子 / 全量）** | 支持 `off` / `blackbox` / `full` 三档时间轴录制，记录去重 WebP/PNG 关键帧、点击/滑动轨迹、三大战斗阵型下兵叠加图，一键导出隐私脱敏 `.zip` 排错包（详见 [AI 排错指南](AI_TRACE_GUIDE.md)）。 |
| 🌏 **全链路简体中文体验** | 桌面 GUI、局域网 Web 监控面板（`farmbot/web.py`）、`v1.18.0` 更新日志弹窗 `2,032` 条词条全覆盖；内置实时日志中文翻译引擎（`farmbot/zh_log.py`）与部落冲突专有名词词库（`farmbot/zh_terms.py`）。 |
| ⚡ **FFT 视觉加速与 OCR 救回** | 掩码模板匹配改用精确 FFT 提速 `3.6×–10×`、断线重连检测限时 `≤32 ms`；中文 Windows 默认优先调用英文 OCR，建造列表接入单行白底黑字 OCR 救回（实测漏行 10/10 救回）。 |
| 🎯 **v1.18 实战与升级控制** | 自动开启战后红色活动奖励卡（`Tap!`）、坐船去夜世界前自动收起活动栏、支持主世界英雄与夜世界建筑/科技精细指定名单及「之后继续升级其余项」、**满库后关闭游戏**、**设置助手**与可视化**配兵编辑器**。 |
| 🛡️ **实机打磨稳定性保护** | 打鱼剩余雷电全劈下一座防空火箭、夜世界英雄升级期自动按无英雄出兵、部落城堡满援自动退避（战后立即清零）、修正法术右侧单格误判、基于光标窗口 PID 防止跨窗口误触发手动暂停。 |

---

## 🚀 功能一览

- **主世界打鱼：** 按大本营等级自动匹配搜鱼门槛，贴红线精准下兵、开技能、丢法术；内置天女前戏天使模板兜底、自动用黑油强化超级兵，并支持自动领取商店免费礼物与官方奖励链接。
- **夜世界与双村自动切换：** 两阶段夜世界自动对战、时光钟楼免费提速、每小时自动摆放免费新城墙、夜世界刷墙与建筑/科技优先级排序；一侧资源库打满即自动坐船切去另一侧。
- **部落都城突袭与部落协助：** 自动完成突袭周末进攻、按预设自动捐兵与智能请求增援（全程零宝石消耗）。
- **多开与拟人防封：** 同屏管理多个 MuMu / 雷电 / 蓝叠实例，支持活跃时段排班、随机休息、点击偏移与弧线滑动、手机局域网看中文看板以及断线/维护自动恢复。

---

## 🖼️ 界面预览

<details>
<summary><b>点击展开全部 YunCOC 中文界面实拍截图（主世界 / 进攻 / 升级 / 夜世界 / AI 诊断录制 / 拟人化 / 多开等）</b></summary>

| 主世界与资源收集 | 进攻、法术与天女滑步 |
|---|---|
| ![主世界](readme/home_village.png) | ![进攻设置](readme/attacking.png) |

| 建筑与英雄升级优先级 | 夜世界与自动切换 |
|---|---|
| ![升级设置](readme/upgrades.png) | ![夜世界](readme/builder_base.png) |

| AI 诊断录制（设置 → 问题上报） | 拟人化操作（像真人一样操作） |
|---|---|
| ![AI 诊断录制](readme/setup.png) | ![拟人化操作](readme/like_a_person.png) |

| 挂机时段与休息策略 | 多实例挂机管理 |
|---|---|
| ![挂机时段](readme/when_to_play.png) | ![多实例管理](readme/farms.png) |

| 进攻历史与资源统计 | 突袭周末 |
|---|---|
| ![进攻历史](readme/history.png) | ![突袭周末](readme/raid_weekend.png) |

<p align="center">
  <img src="readme/alerts.png" alt="提醒与局域网 Web 监控面板" width="760">
</p>

</details>

---

## 📦 快速开始

### 运行前提

1. Windows 10/11，安装受支持的安卓模拟器并登录《部落冲突》。
2. **游戏内语言设为 English**（游戏设置 → Language），以便模板与 OCR 稳定识别；Windows 系统与 YunCOC 界面可直接使用简体中文。

#### 已实测模拟器

| 模拟器 | 实测版本 | Android 版本 | 说明 |
|---|---|---|---|
| [MuMu 模拟器 12](https://www.mumuplayer.com/) | `6.8.9.0` | 15 | 推荐，支持多开克隆 |
| [雷电模拟器 9 / 14](https://www.ldplayer.net/) | `9.5.25.0` / `14.0.29.2` | 9 / 14 | 支持多开克隆 |
| [BlueStacks 5（蓝叠）](https://www.bluestacks.com/) | `5.22.110.1028`（Pie 64 位） | 9 | 自动配置 `860×672` 分辨率 |

### 方式一：源码运行（推荐）

```powershell
git clone https://github.com/xxxxxgold/YunCOC.git
cd YunCOC
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 启动桌面端（安装了 PowerShell 7 的主机可直接双击根目录 启动COCFARM.bat）
farmbot gui
```

### 方式二：下载 Windows 发布包

前往 [YunCOC Releases](https://github.com/xxxxxgold/YunCOC/releases) 下载 `YunCOC-windows.zip`，解压至本地目录后双击 `YunCOC.exe` 即可运行。

<details>
<summary><b>常用命令行与快捷键</b></summary>

```powershell
farmbot gui               # 启动图形界面
farmbot run               # 命令行无界面运行（Ctrl+C 停止）
farmbot run --trace full  # 开启全量 AI 诊断录制运行
farmbot trace list        # 查看已保存的诊断会话
farmbot devices           # 列出模拟器实例与 ADB 端口
farmbot inspect           # 实时查看资源识别、出兵栏与下兵红线
farmbot pictures          # 检查模板图片与缺失项
```

- **快捷键：** `F5` 开始 · `Esc` 暂停 · `Ctrl+F` 搜索设置 · `Ctrl+1`..`Ctrl+9` 切换页面。
- **日志与产物：** 运行日志在 `logs/farmbot.log`，异常截图在 `screens/errors/`，诊断录制在 `traces/`。

</details>

---

## 🌿 分支工作流

| 分支 | 定位 |
|---|---|
| `main` | **稳定发布主线** — 仅接收经 `dev` 实测验证的合入并打标签发布至 [Releases](https://github.com/xxxxxgold/YunCOC/releases)。 |
| `dev` | **日常开发支线** — 日常功能迭代、本地优化与版本验证。 |

详细版本记录见 [CHANGELOG.md](CHANGELOG.md)，开发与提交规范见 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## 📄 开源协议

YunCOC 基于 [GNU General Public License v3.0 or later](LICENSE) 开源分发，为基于 [BilinP/COCFARM](https://github.com/BilinP/COCFARM) 按 GPLv3+ 协议修改的衍生版本；第三方组件许可详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
