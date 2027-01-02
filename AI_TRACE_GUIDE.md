# AI 诊断录制（Flight Recorder）使用与排错指南

本功能用于在挂机运行期间，按同一时间轴记录**游戏画面、模板识别、点击/滑动轨迹、战斗阵型与下兵点位、全量调试日志**，生成自包含会话包，方便直接交给 AI（本地 Coding Agent 或外部大模型）定位 Bug、优化下兵/法术逻辑或编写回归测试。

---

## 1. 模式怎么选

| 模式 | 推荐场景 | 磁盘/性能影响 |
| :--- | :--- | :--- |
| **关闭（`off`）** | 不需要排查问题时（默认） | 零开销、零落盘 |
| **黑匣子（`blackbox`）** | **日常长期挂机抓偶发 Bug（最推荐）** | 仅在内存保留最近 60 秒的 WebP 压缩帧（约 10–14 MB 内存）；正常挂机不写盘，一旦发生回合失败、放兵失败、缩放漂移或你手动点击「抓取现场」，自动将事故前后的完整过程落盘 |
| **全量（`full`）** | **定向复现 Bug / 调优流派与下兵策略** | 持续将去重后的关键帧、战斗规划与全量 `DEBUG` 日志流式落盘，超过容量上限（默认 500 MB）自动淘汰最旧会话 |

---

## 2. 如何开启与抓取现场

### 方式 A：图形界面（GUI）
1. 打开 **设置 → 帮助 → AI 诊断录制**。
2. 在 **录制模式** 中选择 **黑匣子** 或 **全量**（支持按需调整黑匣子回溯窗口、容量上限、保留天数、截图格式及是否结束自动出标注图）。
3. 正常启动挂机后：
   - 仪表盘顶部状态栏会出现红色标识（`● 黑匣子监听中` 或 `● 全量录制中`）以及 **抓取现场** 按钮。
   - **看到异常动作（如点歪、漏放法术、卡弹窗）时**，直接点一次 **抓取现场**，立刻把最近完整画面与操作轨迹落盘到 `recordings/`。
   - 在 **设置 → 帮助 → 录制数据管理** 中，可一键 **打开目录** 或点击 **脱敏导出给 AI**（自动涂黑账号/部落名、清理 Webhook 与本机路径，打包为 `.zip`）。

### 方式 B：命令行（CLI）
```powershell
# 临时覆盖本次运行模式（不改配置文件）
farmbot run --trace blackbox
farmbot run --trace full --max-attacks 3

# 查看历史录制会话
farmbot trace list

# 为指定会话生成可视化叠加标注图（annotated/）并刷新摘要
farmbot trace render 20270101-143000_farm1_full

# 在终端直接查看 AI 首屏摘要
farmbot trace digest 20270101-143000_farm1_full

# 导出可安全发给外部 AI 或 Issue 的脱敏压缩包（含叠加图）
farmbot trace export 20270101-143000_farm1_full --redact --render
```

---

## 3. 录制包目录结构与标注图图例

每次录制（或多开农场的 `instances/<N>/recordings/`）生成独立目录：

```text
recordings/20270101-151208_farm1_blackbox_deploy_failed/
├── meta.json        # 软件版本、模拟器/分辨率/DPI、缩放比例、非默认配置快照与统计
├── summary.md       # AI 首屏导览：异常上下文、战斗阵型摘要、高频模板 miss 热点、阶段时间线
├── events.jsonl     # 单调递增时间轴：phase / frame / vision / battle_plan / action / log / error
├── frames/          # 参考坐标系关键帧（默认 WebP，坐标与点击/识图 1:1 对齐）
└── annotated/       # 离线生成的叠加标注图（执行 render 或开启自动标注后生成）
```

### 叠加标注图颜色图例
- **青色外框**：检测到的敌方阵型轮廓（`outline`，来自红线或可放兵区）
- **亮青色折线与圆点**：实际选定的进攻边缘与下兵点位（`troop_edges`，并标出边名与来源如 `NW(red line)` / `NW(fixed)`）
- **暗蓝色小点**：未被选中的其余边缘候选点（`edges`）
- **黄色十字 `C` / 黄色斜叉 `AD` `DE` `DES` `CC`**：阵型中心、防空火箭、黑油钻井/黑油罐、部落城堡及指挥官优先目标
- **紫色圆环 / 斜叉 `SPELL` `EQ` `F`**：法术落点、地震路径点、清边端点
- **绿色方框 + 分数**：模板匹配命中位置与置信度
- **红色圆环 + 编号 / 橙色折线**：实际执行的点击落点顺序与滑动轨迹
- **洋红色边框**：该帧关联了异常（`error`）或手动快照标记（`marker`）

---

## 4. 怎么把数据交给 AI 排错（提问模板）

- **本地 Coding Agent（如当前仓库内直接对话）**：直接把本地目录路径发给 AI 即可，无需手动脱敏。
- **发给网页端/外部 AI 或开源 Issue**：务必先用 GUI 的 **脱敏导出给 AI** 或 `farmbot trace export <目录> --redact --render`，只上传脱敏后的 `.zip`（原始目录不会被修改）。

推荐直接复制下面这段话发给 AI：

> 请分析录制目录 `recordings/<会话目录名>`：
> 1. 先读 `summary.md` 和 `meta.json`，定位我遇到的问题：【描述现象，例如“第 2 场战斗雷电没砸到防空 / 一直卡在搜索界面”】；
> 2. 结合 `events.jsonl` 里的 `battle_plan`、`vision`、`action` 和 `annotated/` 标注图，判断是模板识别、红线轮廓、下兵坐标还是状态机逻辑问题；
> 3. 给出根因、修复方案，并用对应帧补一个回归测试。

---

## 5. 给接手分析的 AI 的推荐排查步骤

1. **读首屏索引**：先读 `summary.md` 与 `meta.json`，确认 `scale_initial`、`config_diff`、`Errors & Snapshots`、`Battle Plans & Deploy Layouts` 与 `Vision Miss Hotspots`。
2. **下钻时间轴**：按 `summary.md` 给出的 `seq` 与 `frame_id`，查 `events.jsonl` 前后 30–50 行：
   - 看 `battle_plan.origins` 是否从 `red line` 退化成了 `fixed`；
   - 看 `action.ref` vs `action.dev` 判断是否缩放/偏移异常，并用 `action.caller` 一步跳到源码行号；
   - 看 `vision.hits` 判断按钮是否未命中或误匹配到其他区域。
3. **视觉核验与离线复现**：若 `annotated/` 尚未生成，先跑 `farmbot trace render <dir>` 查看叠加图；必要时直接把原始帧喂给 `farmbot inspect --image <dir>/frames/f000012.webp` 或提取为单元测试固件验证修复效果。

---

## 6. 隐私与磁盘安全提示

- `recordings/` 已加入 `.gitignore`，不会被 Git 误提交；COCFARM 自更新也会自动保留该目录。
- 多开农场各自写入 `instances/<农场编号>/recordings/`，日志按农场线程严格隔离，互不串线。
- 后台写盘使用有界帧队列：若磁盘瞬时繁忙，仅丢弃非关键中间帧图片（记入 `frames_dropped`），**绝不丢失点击/日志事件，也绝不阻塞战斗放兵**。
