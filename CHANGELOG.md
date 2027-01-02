# 更新日志

本文档记录 **YunCOC** 的全部主要变更，格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

---

## [未发布]

### 优化
- **历史收益柱图绘制、星级奖励检测与配置写盘提速**：
  - `history_view.py` 将 `LootBars.paintEvent()` 内的峰值、列宽、色值与 RTL 计算外提至循环外，对窄柱（`<=2px`）改用 `fillRect` 免除冗余 `QPainterPath` 二次贝塞尔曲线构建（300 天柱图实测仅 `2.61ms/帧`，较此前 `~20.6ms` 提速约 `7.9×`），并预计算 `_star()` 单位星标顶点偏移。
  - `starbonus.py` 优先复用同帧已缓存的 `T.BATTLE` 匹配结果，未命中时将搜索收敛至左下 1/6 区域（真机帧实测 `T.BATTLE` 定位由 `7.39ms` 降至 `2.32ms`，提速 `3.19×`；同帧复用缓存仅 `0.16ms`）。
  - `config.py` 对 `clean_army([])` 空列表短路跳过 `.army` 模块导入，并在 `save_config()` 中单次读取文件字节与 `tomllib.loads()` 复用于配置加载及原地 TOML 更新。
- **部署区检测、红线检测与桌面端帮助/图库页建页帧延迟提速**：
  - `deployzone.py` 在 `building_area()`/`_grass_hull()` 与 `building_cluster()` 中先降采样至半分辨率再执行 `cv2.inRange`、`np.where` 与等比缩放 `_blank_strided()`（4× 像素减负且逐像素完全等价），在 `ground()` 原地合并掩码，并将 `open_ground()`/`texture()` 的 `cv2.blur(float32)` 改为 uint8 `cv2.boxFilter(..., CV_32F)` 省去多份 4.3MB 临时浮点图（真机帧实测 `deployzone.detect()` 由 `102.0ms` 降至 `70.8ms`，提速 `1.44×`；`basescore.reach()` 由 `109.0ms` 降至 `93.2ms`）。
  - `redline.py` 为 `_line_kernel()` 加 `@lru_cache`、为 `picked()` 空列表短路并直接输出 `255`、将 `_keep_field()` 改为原地清零四边（免除每次 1MB 掩码拷贝），并在 `detect()` 跨普通/边缘双通道复用 `cv2.inRange` 掩码（真机帧实测 `redline.detect()` 由 `96.5ms` 降至 `82.8ms`）。
  - `gui.py` 与 `guiparts/pictures.py` 将 `_trace_group()` 拆为逐卡 `yield` 分片构建，并将 `Settings → Pictures` 图库列表改为每 20 项分片填充与单次存在性扫描（`gui_bench.py` 实测 `Settings / Pictures` 点击响应由 `91ms` 降至 `20ms`，提速 `4.5×`；`Settings / Help` 峰值帧由 `87ms` 降至 `69ms`）。
- **AI 指挥官与防空/都城/排位战热路径提速**：
  - `commander.py` 在 `tell_troops()` 中合并为单次 `roles.pictures(library)` 调用（消除冷启动双倍模板目录扫描，每场战斗省 ~90–120ms），并将 `spot()` 中全图 `screen.std()` 替换为步长 8 抽样 `screen[::8, ::8].std()`（`34.3ms` → `0.95ms`，提速 `36×`）。
  - `tasks/airzap.py` 在 `_check_standing()` 中合并重复 `_template_score()` 调用（每次检查省 ~11ms / 2× OpenCV 模板匹配）；`tasks/capital_army.py` 预转换灰度卡片并在 `fill()` 中跨同页单位复用 `find_cards()` 结果；`tasks/ranked.py` 在 `open_menu()` 已见匹配按钮时提前返回省去 1 秒等待，并在 `attacks()` 避免重复 `screens.settle()`。
- **活动奖励弹窗视觉检测、刷墙价格提亮与部落竞赛数字字库大幅提速**：
  - `villageparts/rewards.py` 与 `tasks/village.py` 将 `_frame_light()` 改为 OpenCV `cv2.inRange` + `bitwise_or` 掩码，将 `reward_frames()` 改为 `cv2.reduce` 预筛候选列，并在 `reward_cards_with_frames()` 与 `recommended_card()` 间复用单次检测结果，活动奖励弹窗定位由 `194.5ms` 降至 `11.1ms`（提速约 `17.5×`）。
  - `villageparts/walls.py` 的 `wall_price()` 改为仅拷贝并提亮 `~140×28` 价格框（替代整张 4.5MB 全屏拷贝，单次提亮提速约 `257×`）；`clangamesparts/reading.py` 的 `_glyph_fraction()` 在 `vision` 上缓存合并后的 `text.Font`（省去每次 `~3.1ms` 重复堆叠构建）。
- **桌面端脱敏拖拽、图像转码、表单联动与搜索索引全面提速**：
  - `guiparts/canvas.py` 在 `RedactEditor` 缓存底图 `_base_pixmap`，鼠标拖拽遮罩框期间直接按预渲染预览矩形重绘并将 `redact.cover()` 延迟至松手或调用 `view()` 时执行（拖拽每帧由 `29.4ms` 降至 `<0.2ms`，提速 `>100×`）。
  - `guiparts/looks.py` 的 `to_pixmap()` 改用延迟导入的 `cv2.cvtColor()` 并去除冗余的 `QImage.copy()` 深拷贝（兼容灰度/4 通道/空图安全返回，截图转码由 `26.17ms` 降至 `5.76ms`，提速 `4.5×`）。
  - `guiparts/pickers.py` 的 `Picks.enable()` 跳过未变化的启用状态与提示文案写入（消除连续输入期间数千次冗余 `ToolTipChange` 事件）；`guiparts/form_state.py` 在 `_show_locked()` 内按村庄数据/清单文件时间戳缓存 `_grey_done()`、对全解锁大本短路 `_grey_locked()`，并按页面构建状态与变更序号缓存 `settings_index()`（单次搜索按键由 `13.4ms` 降至 `~0ms`）；`guiparts/status.py` 对“工人全忙时操作”3 项共享绑定去重 `_changed()` 回调（单次点击由 3 次整窗重算降为 1 次）并为状态芯片/色条跳过相同样式表重设。
- **模拟器注册表缓存、诊断导出流式压缩与图标资源缓存提速**：
  - `ldplayer.py` 与 `mumu.py` 为 Windows 卸载表 3 根键扫描增加 60 秒 TTL 缓存（免除多开/前端轮询每轮 ~34ms 同步注册表遍历），`mumu.find_install()` 优先校验显式 `extra` 路径；`ldplayer.py` 缓存 `_user32()` 句柄并把 `EnumWindows` 回调内的 `ctypes` 缓冲区外提，消除每 3 秒上百次重复分配与 `LoadLibraryW` 泄漏。
  - `trace_report.py` 在 `export_bundle()` 中改为有界滑动窗口（`2×workers`）流式落盘图片，大幅降低大录制会话导出时的内存峰值；`trace.py` 的 `list_sessions()` 改为先排序切片 `[:limit]` 再统计目录体积 `_dir_size()`。
  - `icons.py` 借助 `QPixmapCache` 缓存矢量资源图标与奖励 PNG，消除多开窗口与奖励页刷新时的重复重绘与磁盘解码。
- **英雄漫步 10Hz 追踪、夜世界战斗轮询、兵栏初筛、刷墙与部署环提速**：
  - `tasks/walk.py` 将 `_strip()` 改为先裁剪 `~16×26` 小区再转 `int`（单候选血条内存分配由 8.6MB 降至 <4KB，缩减 `>2000×`），在 `sight()`→`find()`→`_bars()` 间共享单次全帧 HSV 转换并去除 `_bars()` 无谓的全帧 `int64` 拷贝（最高免除 4× 冗余全图 BGR→HSV），合并 `_watch()` 中相邻的 `hero_health`/`hero_bar` 调用，并在 `_like()` 复用刚刷新的兵栏帧。
  - `tasks/builder.py` 与 `builderparts/battle.py` 复用当前帧已读取的战局星数与摧毁率，消除夜世界战斗每 0.5 秒轮询中的双倍 `battle_stars()`/`overall_damage()` OCR；将 `start_battle`/`_cut_off`/`_finish` 的 `T.BB_BATTLE` 收敛至 `BATTLE_AREA`，跳过 `_sized_match()` 对缓存缩放 `last` 的重复匹配，并免除 `_home_boat()` 查标船时的冗余截屏。
  - `armybar.py` 在 `find_cards()` 中将 `min_frame_share` 门槛提前至 `is_empty_slot`/`_classify` 之前；`tasks/village.py` 在单块刷墙（`count == 1`）时跳过多余的 `refresh()` 与全屏 `T.UPGRADE` 扫描；`tasks/attack.py` 在 `deploy_edges()` 启用 `fallback_busy=True` 跳过已失败的重复 `detect_busy()` Sobel+25 轮腐蚀扫描。
- **部落捐兵、都城突袭、部落战、装备升级与配兵方案热路径提速**：
  - `tasks/clan.py` 在 `donate()` 中复用捐兵关窗后的现有帧并向紧邻的 `_chat_shown()` 传入 `refresh=False`，每次捐兵请求省去 2 次冗余 ADB 截屏（单次访问至多省 24 次）。
  - `tasks/capital.py` 在 `read_army()` 预缩放并缓存卡面模板与均值供 `bar_card()` 跨槽复用（避免每场突袭重复执行 ~1,250 次 `cv2.resize`），并在 `_drop()` 复用已有帧免除每次投放前的冗余 `refresh()`。
  - `tasks/war.py` 在 `_late()` 与 `open_war()` 之间缓存同帧战争按钮（消除重复截屏与至多 8 轮/2.8 秒轮询）；`tasks/donate.py` 在单次 `requested_units()` 内复用缩放后的兵种图标模板；`tasks/equipment.py` 复用末页已读 OCR 省去 ~0.5 秒重复识别；`tasks/recipes.py` 跳过末轮无意义的 `_scroll()` 与 1 秒等待。
- **画面识别预取分层、缩屏去冗余截屏、战利品 ROI 裁剪与战局星标缓存提速**：
  - `screens.py` 的 `_identify()` 将预取拆为两段：先仅预取高频弹窗、`T.BATTLE` 与夜世界 `T.BB_BATTLE`，命中弹窗/夜世界/主世界即直接返回，免除 95% 以上常规判屏中对登录/都城/部落战 7 个低频全屏模板的无效匹配。
  - `game.py` 为 `selected()` 与 `deselect()` 增加 `refresh: bool = True` 开关，并在 `_zoom_out_inner()` 调用 `deselect(refresh=False)` 复用刚截取的 `after` 帧，消除每次缩屏（含每场战斗与夜世界阶段）多余的 1–2 次 ADB 截屏。
  - `lootspots.py` 的 `find()` 先取基地多边形掩码包围盒并按形态学核半径外扩裁剪，仅对基地内部区域执行 HSV 转换、开运算与连通域分析（空掩码直接返回），大幅降低搜鱼与定向下兵时的图像处理开销；`result.py` 为 `_drawn_star()` 增加只读 `@lru_cache` 缓存，免除战斗轮询中重复绘制五角星掩码。
- **真机捕获的商店放置按钮、ORB 特征匹配、非草地阵型分析与冗余截屏全面提速**：
  - `buildlistparts/windows.py` 的 `placing()` 在未检测到 `T.PLACE_CANCEL` 红叉时直接短路返回，跳过实机耗达 `984ms` 的全屏 `T.PLACE_OK` 多尺度扫描，命中红叉时也将 `T.PLACE_OK` 收敛至红叉右侧紧邻区域；`tasks/shop.py` 将 `_leave()` 的 `T.CLOSE` 收敛至右上象限。
  - `gameparts/views.py` 的 `_features()` 改为先裁剪 `VIEW_AREA` 再灰度化与运行 ORB 特征提取（实测提速 `3.3×–3.8×`，`74.3ms` → `19.4ms`，与黄金回归基准完全一致）。
  - `deployzone.py` 与 `basescore.py` 在单次 `detect()` 内复用 `ground()` 并支持 `fallback_busy=True` 跳过 `unknown_ground` 分支的重复 `texture()`/`busy_base()` 计算（非草地阵型每阵省约 `45–85ms`）；`buildings.py` 新增可选 `region` 裁剪参数。
  - `attackparts/bar.py`（`bar_fits()` 改用 `_current()`、`_bar_on()` 直接恢复已缓存 `screen` 省去 4× 冗余 `_rescale()`）、`attackparts/points.py`（`warden_points()` 改用 `_current()`）、`attackparts/ending.py`（`read_result()` 复用刚锚定帧）、`buildlistparts/counters.py` + `tasks/upgrade.py`（`free_lab(refresh=False)` 复用 `free_builders()` 截屏）与 `attackparts/zapspot.py`（区分 `known is None` 与空列表 `[]` 免除 4 秒重复强防扫描）消除 5 处热路径冗余截屏与扫描。
- **账号管理面板缓存、多语言校验与夜世界唤醒读取提速**：
  - `accounts.py` 为 `SupercellIds`、`PlayerTags` 与 `Profiles.picture()` 增加基于 `(路径, mtime_ns, size)` 的 `@lru_cache` 缓存，消除多开界面每秒刷新时重复解析 JSON 与解码 PNG 造成的 ~42ms/tick 主线程卡顿。
  - `packaging/locales.py` 在 `check()` 中单次读取 `en.json` 并预先提取英文占位符与复数词尾，消除 30 语种循环内 ~33,000 次重复正则扫描（单次校验提速约 0.7–0.85s）。
  - `botparts/builder_base.py` 在 `wake=True` 时跳过冗余 `full_storages("builder")` 读屏；`botparts/clan.py` 在 `_clan_check`/`_request_troops`/`_donate` 已暂停时不再盲目设置 `chat_used` 触发多余的 `_close_chat` 截屏与匹配。
- **诊断包脱敏导出、部落竞赛兵种识别与资源收集大幅提速**：
  - `redact.py` 新增不可变 `Prepared` 模板快照、基于弱引用缓存的多尺度模板去重与缩放复用（避免每帧重算 OpenCV 缩放并击穿 `vision._made`），将 `chat_edge()` 收敛至左侧 60%、`WAR_MAP` 检索收敛至左下角并开启首命中短路，并为 OCR 调用增设 `Semaphore(3)` 并发限流。
  - `trace_report.py` 在 `export_bundle()` 与 `render_session()` 中启用最多 4 线程 `ThreadPoolExecutor` 并行脱敏、标注与编码，复用 `redact.block()` 已覆盖图像消除二次 `cover()`，并以 `ZIP_STORED` 写入已压缩 WebP/PNG 避免无效 DEFLATE 重压缩（217 帧 + 99 标注帧实测脱敏导出由 `117.8s` 降至 `27.2s`，提速 `4.3×`）；`vision.py` 为 `TemplateLibrary` 补齐线程锁（`RLock`）并将 `_FULLS_KEPT`/`_HALVES_KEPT` 扩容至 `4`/`24` 防多线程缓存抖动。
  - `clangamesparts/units.py` 为 76 个捐兵模板的 5 档缩放增加线程安全弱引用缓存，`tasks/clan_games.py` 使用多线程并行识别竞赛板各卡片兵种（单次竞赛板扫描由 ~9 秒大幅缩减）；`villageparts/collecting.py` 的 `collect_resources()` 在无气泡可点时复用单次截屏与气泡扫描，空收集访问省去至多 3 次多余 ADB 截屏。
- **视觉内核、红线检测与兵栏识别提速**：
  - `vision.py` 抽取 `_masked_scores_on_level()` 供 `_masked_coarse_hits()` 复用半分辨率 `_Level` 对象，避免回退 RGB 粗筛时调用 `_full_level(small.image)` 驱逐全屏唯一 17MB 缓存槽；`redline.py` 的 `tint_mask()` 改为裁剪战场并基于 9×9 中值下界提前剪枝，在非冰雪阵型上免除全屏 `medianBlur`；`roles.py` 的 `identify()` 改为每张卡单次裁图并按兵种/法术后缀分桶匹配（避免法术与 30+ 兵种模板互相干扰和冗余比对）。
- **界面多语言、日志脱敏、帮手/夜世界视觉与桌面端高频交互全面提速**：
  - `guiparts/pictures.py` 缓存 `(画面标识, 裁切框)` 的相似度得分，消除输入模板变体名时每次按键卡顿约 283ms 的全图 `matchTemplate` 扫描；`guiparts/bindings.py` 的 `bind_toggles` 批量设值期间屏蔽单按钮信号并合并为单次回调（点击挂机时段预设由 24 次同步整页校验降为 1 次）；`guiparts/how_it_plays.py` 仅首次写入静态拟人习惯提示并按 `(总开关, 习惯集)` 短路跳过 44 个耗时表格格子的重复刷新；`playmodes.py` 为 `load()` 增加线程安全的 `(mtime_ns, size)` 缓存，`guiparts/history.py` 复用已打开农场窗口并按 `mtime` 缓存未打开农场的历史文件路径，`guiparts/browser.py` 合并单次 `instances.numbers()` 目录扫描（消除 Web 监控每 5 秒轮询的重复 TOML/JSON 读盘）。
  - `logshare.py` 新增 `make_scrubber()` 预编译整组敏感词/玩家名/实例名正则并在 `report()` 与 `trace_report.export_bundle()` 复用（消除逐行反复重编译与重排序造成的约 218ms 界面卡顿）；`builderparts/collecting.py` 将 `_close_window()` 的 `T.CLOSE` 检索收敛至右上象限（扫描像素缩减 75%）；`tasks/helpers.py` 在命中 `T.HELPER_AVAILABLE` 后将 `helper.face` 检索收敛至气泡紧邻区域（`125ms` → ~`3ms`）。
- **界面多语言与日志翻译热路径提速**：
  - `i18n.py` 为 `Catalog._tr()` 增加有界缓存（4096 项）并预编译分组/冒号正则，`use()` 与 `speak()` 改用单文件存在性/mtime 校验并复用临时目录缓存（消除语言切换时全量重读 90 份 JSON 造成的约 750ms 卡顿）。
  - `gui_lang.py` 缓存 Fluent 控件类型避免高频热路径重复动态导入，通过 `_set_if_changed()` 跳过无变化 Qt 属性写入重排，并将 `RoundMenu.addAction` 翻译钩子由 O(N²) 降为仅处理新增动作。
  - `zh_log.py` 预编译 22 个辅助正则避免 `re._cache` 抖动，将正则模板匹配替换由双遍（`match`+`sub`）合并为单遍 `m.expand()`，去重词桶扫描，并补齐夜世界/采集/升级等额外任务名在失败、暂停与重试日志中的中文翻译。
- **夜世界与主世界全链路视觉与计算提速**：
  - `zoom_out(quick=True)` 识别 `>=1%` 的比例缩小（`QUICK_ZOOM_RATIO = 0.99`），避免第二阶段轻度缩放画面重复双轮捏合；主世界满库且无工坊活动建筑时跳过 5 秒冗余缩放；收敛夜世界 `builder/speed_1x`、建造列表 `list_shown()` 顶部条、部落聊天 `buttons/donate` 与搜鱼 `buttons/next` 检索区域，在 `clear_popups()` 补齐 `buttons/new_content` 并行预取，并消除 `search.storage_max()` 每次读取多余的 2 次截屏（夜世界单轮视觉耗时由 `9.8s` 降至 `3.6s`）。
  - `armybar.is_spent()` 与 `armybar.find_cards()` 改为局部裁剪后再转 HSV（实测分别提速约 `64×` 与 `18×`）；`result.stars()` 取消全帧 HSV 转换；`deployzone.detect()`、`deploy_edges` 与 `DeployPoints.redraw()` 复用单次 `hsv`/`open_ground`/Sobel `texture()` 避免跨边重复计算。
  - `vision.py` 为带 Alpha 掩码的模板新增 3×3 腐蚀半分辨率粗精匹配（含 4 相位自检与 FFT 局部精炼，全屏未命中提速 `2.2×`–`11.5×`，如 `craft/station` `8.6×`、`grove-a` `11.5×`、`chest_tap` `9.6×`），免除多掩码文件夹在粗搜已完结时无谓构建 17MB 全分辨率层，并为 `best_scale()` 补充相同缩放像素去重与 `_full_level` 共享（消除 13×13 墓碑 13 次全屏重复扫描）。
  - 热更新增量暂存（`update._stage_changes()`）改为流式拷贝单遍计算 SHA-256，消除未改动大文件（~250MB）的二次全盘读取哈希。
  - 主世界障碍物扫描按目录有无 `haze` 模板恢复原高门槛（如 `bush` 0.92、`stone` 0.90、`gem_box` 0.70）避免击穿半分辨率粗筛；夜世界障碍物 `on_map()` 收敛至基地多边形包围盒并免除首轮重复 `in_builder_base()` 截屏；`army.py` 复用单次 `_glyph_labels()`、翻回行复用截屏并消除读英雄时的冗余 `refresh()` 与重复窗口扫描。
  - `vision.py` 修复 `_halved()` 对奇数宽高裁切区域（含 `1177×920` 全屏）产生非整数 `INTER_AREA` 缩放与底部相位漂移的问题（改裁偶数边界走精确 2×2 快路径，缩图实测提速 `4.08×` 且消除边缘漏检）；为地图固定尺寸的无掩码模板（`collectors/gravestone`）跳过 `window_scale` 自适应全屏多尺度搜索（消除 `344ms` 尖峰）；收敛 `builder/find_now`、`craft` 订单板及 `browse` 建造列表顶栏检索区域，复用夜世界战后 `already_zoomed` 省去次轮圣水车与乘船返乡重复缩屏；`helpers.idle_bubble()` 改为先检 `T.HELPER_AVAILABLE` 再检头像并去除打开弹窗后冗余 `refresh()`；`row_names.py` 空行即返回且无绿色像素时直接跳过 0.5 秒二次 OCR；`switch_account.read_cards()` 仅对右侧卡片区运行去 Emoji；向量化 `text.Font.classify()` 并免除 `specks=True` 重复构建轮廓（`war_clock` 字库实测提速约 `22.6×`、`army` 约 `3×`）；`craft.PICTURES` 补齐 `T.CLOSE` 依赖检查。
  - 收敛 `T.END_BATTLE` 检索至左下角 14.4% 区域（覆盖 `screens.identify()`、`popups.leave_battle()`、战斗开局/结束/点位与夜世界撤退）、`build_list.upgrade_row()` / `upgrade._open_list()` / `equipment._upgrade()` 顶栏 `T.CLOSE` 区域及商店 `SHOP_FREE_GIFT`（底 20%）与 `SHOP_OFFERS`（顶 25%）区域；`donate.py` 复用 `game.find` 标题缓存、同位置点击仅复检卡面饱和度并消除 `_give_requested()` 每单位 2 次冗余截屏；`device.foreground_package()` 优先改用轻量 `dumpsys window displays`（数据量缩减 ~3×，旧版安卓自动回退并缓存）；消除进攻前读兵栏（`_cards_like()`、`warden_card()`、`read_army_and_base()`、`commander._begin()`）、`game.zoom_out()` 首轮捏合前、部落聊天连续步骤及部落战翻页（`war.step()`）的冗余截屏；消除坐船与夜世界收菜的背靠背重复 `zoom_out()`，并为 `go_to_builder_base()` 补齐 `BATTLE_AREA` 区域收敛，在 `search._wait_for_base()` 与 `build_list.upgrade_row()` 轮询中加入并行模板预取，收敛建造列表右侧面板检索范围（`_left_out()`、`town_hall_row()`）。

### 修复
- **桌面端历史/滑屏/主题/骨架屏边界崩溃、配置校验与原子保存、账号折叠、语言缓存与调参规则修复**：
  - `history_view.py` 修复 `Veil` 在隐藏父控件下构造后延迟显示触发 `drawPixmap(..., None)` `TypeError`、`LootBars.index_at()` 在零宽度除零、`mouseMoveEvent()` 提示越界、`paintEvent()` 空 `names` 越界、`AttackRows.paint()` 未先 `save()` 污染画笔及 `fit_column()` 缺失表头空指针。
  - `slide.py` 修复空 `cuts` 索引崩溃、无效底色判断与 `page=None`/已销毁 Qt 控件上的 `step()`/`_move_thumb()`/`paintEvent()` 悬空调用；`look.py` 为 `Tone.of()` 增加 CSS `rgba(r,g,b,a)` 解析（修复 `SUBTLE`/`LINE` 返回无效 `QColor`）并保护 `_in_panel(None)`；`skeleton.py` 保护 `body is None`、按窗口实宽扩展遮罩并在 `_gone()` 移除事件过滤器与还原遮罩。
  - `config.py` 强化 `validate()` 拦截 `bool` 混入整数、`settle_reads=NaN`、越界 `web.port`、非法 `clan.donate_by` 与非 4 数值 `regions.*`/`deploy_lines.*`；`save_config()` 在建临时文件前先准备内容并自动创建父目录、在 `BaseException` 下清理临时文件；`_updated_toml()` 改用 `_key_of()` 与 `[[...]]` 节头重置以可靠剥离旧版 `web.token`（含带引号键名）。
  - `identity.py` 在 `names_alike()` 中先比对去标点明文再做 OCR 易混字折叠（修复 `"Sarn."` 与 `"Sam"` 误判 `MARKS` 及 `"Ava!"` 与 `"Ava"` 因 `! -> i` 误判 `OTHER`）；`language.py` 在临时 ADB 错误时不再永久缓存 `_android_language = None`；`starbonus.py` 新增 `_clipped_box()` 修复贴边裁剪导致搜索框向右/下偏移；`upgradeparts/builders.py` 保护 `total <= 0` 返回 `0`；`tunerparts/knobs.py` 将 `stay_for_star` 移入 `FARMING_ONLY` 并将 `zap_air_defenses` 移出（星级奖励战会执行电龙防空）；`tunerparts/judge.py` 允许 `each >= plan` 避免超额样本永久卡在未定状态；`tools/{gui_bench,perf_bench}.py` 补齐空样本与跨版本缺失项守卫。
- **OpenCV 裁剪构建清单补齐与全仓 4,100+ 用例回归修复**：
  - `cvcheck.py` 补全新增的 8 个 OpenCV 符号（`COLOR_BGR2RGB`、`COLOR_BGRA2RGB`、`COLOR_GRAY2RGB`、`CV_32S`、`REDUCE_SUM`、`bitwise_or`、`boxFilter`、`reduce`，均归属现有 `core`/`imgproc` 裁剪模块），确保发布自检 `cvcheck.missing()` 与 `test_opencv_build.py` 全部通过。
  - `tasks/donate.py` 在 `_give()` 仅对未替换的真实 `read_cards` 与 `ndarray` 帧走 `_refresh_availability()` 快路径并增加非数组守卫；`tasks/attack.py` 为 `_detect_zone()` 增加 `_REAL_ZONE_DETECT` 守卫兼容 2 参桩函数；`tasks/builder.py` 新增 `_battle_area()` 兼容无 `.region()` 轻量对象。
  - `logshare.py` 的 `report()` 将 `crash.log` 7 天过滤窗口锚定至日志最新记录时间与当前时间的较小值（`_latest_log_time()`），既在实时汇报时继续过滤陈旧历史崩溃，又在分析历史归档日志时正确保留对应日期的硬崩溃栈；同步对齐 `test_diag.py` 与 `test_i18n.py` 至 YunCOC 命名与中英双语严格发布门禁策略。
- **Web 监控鉴权、部落竞赛/都城/助手中止保护、AI 指挥官状态、安装卸载脚本与真机停止返航全面加固**：
  - `web.py` 改用 RFC 6265 宽松解析全部 `Cookie` 请求头（修复同域 `127.0.0.1`/`localhost` 下其他本地服务写入含 `@`/空格/未闭合引号 Cookie 时触发 `SimpleCookie` 锁死监控面板 401 循环的问题），允许 `port == 80` 时无端口 `Host` 头，保护前端 `.people` 滚回空指针与 `/logo.png` 空图异常；`webdata.py` 保留纯符号/表情账号名避免在切换列表丢失。
  - `wordbuttons.py` 将 `game.refresh()` 移出 `tap_safe_word()` 的 `try/except` 防止吞掉 `Stopped`/`GameNotInFront`/`DeviceError`；`commander.py` 在 `command()` 与 `begin()` 中放行全部中止/设备断连异常，将 `army.heroes` 纳入 `farm_plan` 缓存键避免英雄升级后误用旧滑步方案，并在 `finish()` 中修复空字典 `star_plan == {}` 丢弃写入及重置 `game.commanding = False`；`bot.py` 在停止后跳过夜世界返航（修复真机停止瞬间触发 `Couldn't sail home: `）。
  - `tasks/clan_games.py` 与 `clangamesparts/rewards.py` 修复 `read_popup()` 贴顶负切片回绕与空图 `cv2.cvtColor` 崩溃，为 `army_units()`/`play()`/`collect_rewards()` 的 `finally:` 补齐中止与断连守卫并钳位 `ARMY_LEFT`/`cx - 35`；`tasks/capital_army.py` 为 `set_army()` 补齐中止守卫与 `T.CAPITAL_ARMY_CANCEL` 判存/刷屏、适配宽屏 `PAGE_SWIPE` 居中偏移、防御短屏/灰度图崩溃与畸形历史 JSON 并改为原子写盘；`tasks/helpers.py` 补全 `DeviceError`/`GameNotInstalled`/`GaveUp` 中止守卫；`tasks/craft.py` 为 `_board_region()` 顶部增加 40px 防裁切余量；`tasks/army_build.py` 在 `_put_back()` 透传 `rows` 参数并补齐负顶边与空图通道守卫。
  - `installed.py` 为中英文 PowerShell 卸载脚本全面改用 `-LiteralPath`（修复路径含 `[`/`]` 通配符时跳过删目录的缺陷），通过 `update._mutate_state()` 原子更新 `update.json` 并向 `_listing()` 透传自定义 `version`；`rewards.py` 的 `save_kept()` 修复缺失 `"at"` 键值按 `"None"` 排成最新挤出有效记录；`wakeup.py` 防御 `builder_finishing` 未知槽位 `KeyError`。
- **TOML 非 ASCII 键防损、中文日志乱码/漏译、部落竞赛边缘裁图、刷墙/弹窗判空与端口扫描全面修复**：
  - `configparts/tomltext.py` 限制裸键必须为 ASCII（修复含中文键名的 `device.picture_scales`/`upgrade.plans` 写盘生成非法 TOML 导致下次启动 `TOMLDecodeError` 崩溃），修复 `_table_of()` 无法识别带行尾注释的节头（如 `[attack] # comment`）导致保存时清空全部用户注释的问题，并将 `backup_settings()` 改为原子临时文件替换防断电残留损坏备份；`configparts/older.py` 修复 `_siege_out_of_main()` 漏迁移 `donate_main` 中旧攻城机器 slug；`carry.py` 校验 Windows 注册表 `InstallLocation` 字符串类型防非字符串键值触发 `TypeError`。
  - `clangamesparts/board.py` 钳位 `read_tiles()`、`is_builder_card()` 与 `_green()` 的负上界切片防顶部贴边回绕误判；`clangamesparts/reading.py` 改用带数字边界的 `re.finditer` 修复 `_fraction()` 吞并相邻数字及遇首个无效分数即中止的问题；`villageparts/walls.py` 钳位 `first_wall()` 滑动距离至 `LIST_TOP` 并拷贝基准帧、保护 `price_is_red()` 遇 `game.screen is None` 及 `_wait_for_any()` 空模板列表空转；`villageparts/popups.py` 同步放宽 `other_device_reload()` OCR 高度并补齐 `_confirm_is_free()` 判空与 `_await_reload()` 模板检查；`attackparts/opening.py` 放行 `Stopped`；`attackparts/pace.py` 保护 `_speed_green()` 判空；`army.py` 的 `_shrink()` 跳过未知空间（0 人口）小队避免无效减数；`ports.py` 支持 IPv6 监听、跳过 PID 0 并扩展长路径查询缓冲。
  - `zh_terms.py` 修复 `zh_challenge()` 未剥离 `%r` 引号导致 20 条部落竞赛日志全量保留英文原名及 `_singular_entity()` 漏处理 `-es` 复数（如 `Witches`/`Bushes`/`Gem Boxes`）；`zh_log.py` 与 `zh_log_rules/` 修复 `)%s` 空尾回溯、相邻 `%s%s` 吞参、多资源刷墙拆分乱码、法术坐标内逗号截断与 `%r %s` 截断挑战名并清理冗余阴影规则。
- **桌面端延迟建页回滚、更新竞态、画布防除零、主题联动与控件生命周期全面加固**：
  - `guiparts/making.py` 将 `pickers` 与 `preset_errors` 纳入 `_BY_PATH` 追踪与 `_undo_tab()` 清理（修复建页中途异常回滚后遗留悬空已删控件导致后续 `_changed()` 抛出 `RuntimeError`），保护 `_filling()` 与 `build_all_pages()` 对已同步填充 `FoldCard` 的重入崩溃，并在 `_build_pages_idle()` 中单次计算并隔离异常防空闲预建链路中断。
  - `guiparts/pickers.py` 修复 `CastleArmies._copy_up()` 在最高等级触发 `IndexError`、`binding()` 启用时误激活末级复制按钮以及切回可用大本后 `copy_button` 永久卡灰的缺陷，并为 `_add_menu()` 的 `RoundMenu` 补齐 `WA_DeleteOnClose` 消除点击泄漏。
  - `guiparts/updates.py` 防止 `_check_for_update()` 并发重入并捕获后台检查异常避免更新按钮永久置灰，下载或已就绪期间忽略迟到检查结果，钳位 `_show_update_progress()` 进度百分比，并为 `_whats_new()` 弹窗补齐 `WA_DeleteOnClose` 与单实例复用关闭防内存泄漏。
  - `guiparts/canvas.py` 为 `CropCanvas` 与 `RedactEditor` 补齐零尺寸窗口 `_frame()`/`_to_image()`/`paintEvent()` 防除零与 `hit()` 越界 `selected` 防护；`guiparts/pages.py`、`guiparts/form_state.py` 与 `guiparts/side_bar.py` 补齐 `isValid()`、未知标签页键与越界行守卫，修复快速搜索输入扇出重复建页链及 `go_to_setting()` 劫持无关标签页 `.then` 回调的问题；`guiparts/builder_base.py` 与 `guiparts/status.py` 修复浅/深主题切换后徽章背景不刷新及 `_fit_log()` 40px 钳位不一致。
- **诊断录制防丢包、剪贴板原生内存安全、中文通知/日志补漏、多开互斥锁与模拟器边界加固**：
  - `trace.py` 新增 `_json_default()` 支持 `np.generic`/`np.ndarray`/`Path` 序列化（彻底消除黑匣子转储与全量模式遇非原生 JSON 类型静默中断丢包），修复 `list_sessions()` 遇非字典 `meta.json` 崩溃并改用 `_effective_mtime()` 准确排序，将 `_allocate_dir()` 改为原子 `mkdir(exist_ok=False)`、`write_summary()` 改为原子替换，并在黑匣子渲染期间将目标目录纳入 `_ACTIVE_DIRS` 防止多开并发误删；`trace_report.py` 的 `export_bundle()` 与 `onboarding.py` 同步补齐原子写盘与临时文件清理。
  - `platform/win_clipboard.py` 缓存私有 `WinDLL` 句柄不再篡改全局 `ctypes.windll`，修复 `set_text()` 先清空剪贴板及 `GlobalLock`/`SetClipboardData` 失败泄漏 `HGLOBAL` 原生内存的缺陷；`icons.py` 为 `QPainter` 补齐 `try/finally: painter.end()`。
  - `zh_notify.py` 修复连续失败与夜世界失败通知正则不匹配/死分支、目标达成金额残留英文、切号动态原因未翻译及都城负增量漏匹配问题；`zh_log.py` 为 `_TS` 与 `_FARM_PREFIX` 补齐 `re.S` 修复多行日志整段漏译。
  - `ldplayer.py` 修复 `read_settings()`/`_write()` 遇非字典 JSON 抛出未捕获 `AttributeError`、`start_ad_watch()` 跨线程竞态与过期 `installs`、`open_device()` 迁移共享端口后未设 `stopped_by_us=True` 导致关闭自动启动时报错、`set_up()` 末次失败多余等待 2 秒，并与 `mumu.py` 同步修复 `DisplayIcon` 尾随引号与空路径退化为当前目录的问题。
  - `claims.py`、`gui.py` 与 `cli.py` 为跨进程认领补充排他文件锁并在 LDPlayer 迁号后同步切换与释放认领；`text.py` 修复 `_split_joined()` 对极扁宽连通块产生非单调重复切分；`catalog.py` 拦截非法/跨目录 `variant` 路径穿越；`portmap.py` 将 `ldplayer_avoid()` 实例名比对改为大小写不敏感。
- **战斗状态清理、商店自动更新防卡死、宝箱 Skip 遮蔽、兵栏/漫步防崩与夜世界/刷墙逻辑修复**：
  - `tasks/attack.py` 将 `attack()` 整体纳入 `try/finally` 清理 `game.during_wait`、`game.bar_shift` 与 `game.bar_top`，彻底杜绝下兵阶段抛异常后奖励弹窗钩子与偏移坐标泄漏污染后续恢复与村落点击；并在 `lay_points()` 中同步更新 `game.reward_points` 修复 `rescue()` 缩屏后保留过期坐标。
  - `armybar.py` 修复 `is_empty_slot()`、`_health_bar_share()` 与 `hero_bar()` 在贴边/窄卡下先调 `cv2.cvtColor()` 后判空触发的 `cv2.error` 并钳位 `is_selected()` 负索引；`tasks/walk.py` 修复 `_fill()` 负坐标切片产生 `NaN` 导致 `ValueError` 并记录实际钳位落点 `target` 至 `done.cast_on`；`human.py` 保护 `curve(steps <= 0)` 与 `slide_path(ms <= 0 / 点数不足)` 防除零与越界。
  - `gameupdate.py` 修复 `_wait_loaded()` 吞掉 `Stopped`/`DeviceError` 导致最长 10 分钟无法中止以及切回默认包名的缺陷，修复 `before` 版本为空时更新完成后空转 20 分钟的问题，并为 `update()` 的 `finally:` 补齐中止守卫；`tasks/{village,upgrade,builder,build_list}.py` 同步补齐 `finally:` 中止防误触守卫。
  - `tasks/village.py` 修复 `open_event_chests()` 因 `chest_room()` 先命中 `T.EVENT_CHEST` 导致永远按不到 `T.CHEST_SKIP` 的缺陷；`villageparts/obstacles.py` 将跨类抑制框由 `±12px` 扩至 `±24px` 使其可容纳真实 `32×44` 树木模板；`tasks/build_list.py` 防止 `ListClosed` 或单页列表时 `upgradable_names()` 的 `to_top()` 误拖已关闭的村落地图；`tasks/search.py` 在二次 `clear_popups()` 后补齐 `game.refresh()`；`tasks/builder.py` 修复 `second_base=False` 投降失败一次即误进二阶段及钟楼检测漏查 `T.BB_FREE_BOOST_CONFIRM`；`tasks/darkrun.py` 在 `look()` 中放行 `ENDS_IT` 致命异常；`tasks/upgrade.py` 保护空 `toward.buildings`。
- **部落战宽屏适配、捐兵翻页回退、夜世界清障与 14 个任务模块防崩/中止保护加固**：
  - `tasks/war.py` 按宽屏居中偏移 `_dx()` 适配 `PANEL`/`TITLE`/`PREVIOUS`/`NEXT`/`STARS`/`BASE_TAPS`，修复 16:9+ 宽屏下部落战进攻与部落战捐兵切基地点偏关闭面板的问题；`tasks/export.py` 同步为 `LIST_SWIPE` 补齐宽屏居中偏移。
  - `tasks/war_donate.py` 修复 `_nothing_fits()` 停在末页且满屏高费兵灰卡时直接中止而不回翻首页补填 1 空间弓箭手的缺陷；`tasks/donate.py` 仅在翻页成功时递增 `pages` 避免单页行触发多余回弹；`tasks/equipment.py` 修复到达 `MAX_PAGES` 时仍多滚一页导致 `at` 页码错位漏升及回滚关窗未感知的问题。
  - `tasks/builder_obstacles.py` 在清障淡出后清空 `game.screen` 防下一轮扫到旧帧重拍空位，并在非 4:3 分辨率提前跳过无效拖屏点击。
  - `tasks/{capital,army,donate,player_tag,war,row_names,snacks}.py` 全面补齐 `cv2.cvtColor`/`cv2.resize`/`cv2.matchTemplate` 空切片与相对负终止索引回绕防护（修复高 `ui_scale`/贴边/短屏下的 `cv2.error`、全屏回绕与 `NaN` 误判）；`tasks/{war,snacks,player_tag,clan,ready,recipes,army,capital}.py` 统一为 `finally:`/`except` 收尾补齐 `Stopped`/`GameNotInFront`/`DeviceError` 与 `stop_event` 守卫，杜绝停止/切后台/断连后的幽灵点击与卡顿。
- **热更新状态并发、冻结 ADB 端口切换、多开共享状态与核心根模块稳定性加固**：
  - `update.py`、`recovery.py` 与 `whatsnew.py` 引入全局状态锁 `_STATE_LOCK`、PID+TID 临时文件原子替换及 `_mutate_state()` 增量合并：后台线程 `update.check()` 在 HTTP 请求结束后仅合并自身检查字段，彻底消除与主线程 `recovery.started()` / `whatsnew.unseen()` / `finished_install()` 竞态覆写 `update.json` 触发误回滚的风险；并为 PowerShell 更新脚本的 `templates` 拷贝补齐 `Retry` 重试包装。
  - `device.py` 在 `_adb()`、`connect()` 与 `tap_once()` 构造 `adb.exe` 命令前先调用 `_sync_port()`，修复同一 ADB 路径下多农场遇冻结服务端切至新端口后，其余农场回退 `adb.exe` 仍发往旧冻结端口并卡死 30 秒的故障；`adb_server.py` 新增 `_read_hex_length()` 拦截非十六进制 4 字节头并统一抛出 `DeviceError`。
  - `townhall.py` 的 `save()` 改为原子临时文件替换防 GUI 并发读盘损坏；`instances.py` 与 `gui.py` 为跨线程共享的 `active`/`connected`/`hooks` 与 `accounts_playing` 释放路径补齐线程锁；`bluestacks.py` 为 `bluestacks.conf` 读写与 `_owned_players` 加锁并修复 `re.subn()` 反斜杠转义；`gameslearn.py` 将 `Learned.add()` 的 `refresh()` 纳入 `_lock` 避免多开并发丢行；`history.py` 在 `book()` 捕获 `_open()` 瞬时 `OSError` 并为临时文件补充线程 ID 防冲突。
  - `bot.py` 在 `_round_failed()` 遇 `DeviceError` 时跳过 `_update_game()`（免除 30 秒无效重连），非设备错误时复用现有故障帧防覆盖 `_save_error_screen()`；`game.py` 修复 `_calibrate_window()` 遇 `raw is None`、`likeness()` 空列表 `ValueError` 与 `_pinch_panned()` 录制错误帧为空的问题；`notify.py` 为 Windows 通知 PowerShell 子进程补齐 `errors="replace"` 并脱敏 URL 编码后的 Telegram Token；`merge.py` 校验 `merge.json` 必备字段防残缺清单触发 `KeyError`；`lootspots.py` 修复 `_blank()` 负终止切片回绕。
- **建造列表、部署区域、黑油检测、战局条与视图缩放边界防崩全面加固**：
  - `buildlistparts/{reading,looks,windows}.py` 修复 `price_affordable()`、`_median_hsv()`、`list_ends_here()`、`list_still()`、`row_look()` 与 `shows_gems()` 在贴边/小图下的负切片回绕与空图 `cv2.error`，修复 `priced()` 访问夜世界缺省 `"dark"` 图标 `KeyError`，并保护 `pay_button()`/`asks_for_gems()` 遇 `game.screen is None`。
  - `attackparts/zapspot.py` 修复角落不可点击时回退遍历未过滤列表误选按钮下防御的问题；`attackparts/{heroes,bar,ending,points,spells}.py` 补齐 `hero_likeness()` 空卡图、`warden_pick()` 负上界、`bar_scrolled()`/`_bar_strip()` 空窄条、`_bar_on()` 遇 `game.raw is None`、`_steady_result()` 空屏、`base_center()`/`_ring()`/`rim_points()` 空边与 `clear_of_bar()` 负下界防护。
  - `deployzone.py` 修复共线凸包 `m00 == 0` 除零、空轮廓 `ValueError`、`_blank()` 负终止切片误抹掩码及 `busy_base()` 极小图 `cv2.error`；`darkelixir.py` 修复空图除零、小屏负兵栏切片泄漏、`_storage_coloured()` 负切片与 `surest()` 越界 `IndexError`；`gameparts/{scale,views}.py` 补齐空图/极小图 `cv2.error` 与空模板提前返回防护。
- **多账号副文件迁移、AI 自然语言解析、多开共享配置、Bot 状态隔离与打包工具全面加固**：
  - `accounts.py` 在 `Profiles.files()` 补齐 `.upgradable.json`、`.clan_games.json`、`.obstacles.json`、`.raids.json` 四个按账号副文件，修复重命名/删除/合并时数据遗失与残留，并将图片、历史名、Supercell ID 与玩家标签写盘全面改为 PID+TID 隔离的原子 `os.replace()`（含 `_renamed()` 并发加锁）。
  - `armylist.py` 的 `path_for()` 解包 `instances/<n>/` 使多开实例共享根 `armies.json`，加强 `_shaped()` 对非字典条目的校验防 `apply()` 崩溃并改为原子写盘；`armydata.py` 加固 `_rows()`/`have()` 防损坏 JSON 或 `bool` 触发 `KeyError`/`TypeError` 并改为唯一临时文件原子写盘；`botparts/wars.py` 为多开实例的 `_fight_config()` 补齐根目录 `attack_setups.json` 回退并修复 `raid_report()` 负增量 `"+-5"` 格式。
  - `botparts/accounts.py` 在 `_became()` 切号时完整重置 11 个按账号残留状态字段，修复 `_switch_when_full()` 夏令时/时区偏移，将 `_cards_told.add(key)` 移至识别成功之后并在 `_play_asked()` 同步清理真实切入账号的满库/忙碌标记。
  - `botparts/rests.py` 修复仅维护模式开启“每轮检查捐兵”（`donate_every_max == 0`）与定时收集/要兵共存时 `_idle_wait()` 误将等待拉长至 600 秒的缺陷；`botparts/builder_base.py` 下限截断 `cart_in` 防负值；`botparts/clan_games.py` 非竞赛期重置 `_games_goal_said` 且仅同村战斗累加 `_games_quiet`；`botparts/reports.py` 保护时钟回拨负时长并累积 `_just_started`；`botparts/village.py` 为 `_obstacles_done()` 补齐原子写盘并在 `know_village()` 同步切号后的当前账号。
  - `aicommand.py` 将 `"half"`/`"quarter"`/`"third"` 移出 `_COUNT` 整数词表修复 `"every half hour"` 被误算为 3000 分钟（50 小时）的严重缺陷，拦截非有限数 `inf` 防 `schema()` 溢出，修复 `_play_hours()` 对 `"9:00 to 9:30"` 及 `>=60` 分钟的处理，并在 `complete()` 为越界配对加异常保护；`aiadvice.py` 拦截不可哈希 `action` 防绕过 `AIError` 回退并在 `Adviser.ask_now()` 将回调纳入 `try/finally`；`compat.py` 校验 `before` 字符串类型并原子写盘；`advice.py` 扣除正在升级的低级建筑后再计算落后等级。
  - `packaging/locales.py` 容错 `"meta": null`；`packaging/release_notes.py` 兼容大写 `V` 标签、收紧非版本二级标题截断并将写盘纳入异常处理；`packaging/check_whatsnew.py` 拒绝无版本号标签；`packaging/farmbot_app.py` 跳过前置全局 CLI 参数后再判定是否启动 GUI 引导屏。
- **诊断视图、表单校验、Fluent 主题、19 本计划、动画生命周期与边角防崩修复**：
  - `inspect.py` 补齐 `"castle"` 部落城堡卡片配色与缺省回退，修复侦查画面含援兵卡时 `KeyError: 'castle'` 崩溃。
  - `form.py` 拦截 `parse_amount()` 与 `_parse()` 中的 `inf`/`-inf`/`NaN`（修复 `"inf"` 未捕获 `OverflowError` 及 `"nan"` 绕过上下界校验污染配置的问题），并消除纯夜世界无附加项时摘要出现 `": ."` 的拼接瑕疵。
  - `fluent.py` 移除 `_update_styles(lazy=True)` 中多余的 `manager.register(source, widget)` 调用（修复每次延迟切主题导致 `StyleSheetCompose` 递归嵌套与 `CustomStyleSheet` 重复追加的内存/性能退化），并在 `restyle()` 补齐已注销控件守卫。
  - `thplans.py` 将 `LEVELS` 与 `MAX_TOWN_HALL`（19 本）对齐，修复 19 本升级计划被静默丢弃的问题。
  - `motion.py` 在无宿主动画状态变为 `Stopped` 时同步清理 `_running` 防止 `.stop()` 泄漏；`splash.py` 为 `Overlay.reveal()` 与 `finish()` 动画绑定宿主与销毁回调防悬空 `RuntimeError`，并在 `ask()` 安装关闭事件守卫修复按 Alt+F4 导致模态事件循环永久卡死。
  - `imagefile.py` 在 `write()` 拦截空图与编码 `cv2.error`；`diag.py` 按启动头时间戳过滤 `crashes(since=...)` 避免正常启动刷新 `mtime` 导致旧崩溃长期混入报告；`villageparts/walls.py` 与 `clangamesparts/rewards.py` 修复贴边负切片回绕；`clangamesparts/memory.py` 补齐损坏 `"going"` 列表 `IndexError` 防护与原子写盘。
- **视觉缓存并发、红线/战术边界、策略匹配、星战日志与底层触控/OCR 加固**：
  - `vision.py` 为 `_Level._made()`/`_varies()` 增加实例锁防并发重复计算，新增 `_keep_made_pair()` 同时绑定模板与掩码弱引用修复掩码地址复用命中过期哨兵的隐患，修复 `TemplateLibrary.paths()` 丢失模板名内点号与灰度带掩码匹配通道不匹配崩溃。
  - `redline.py` 先将细橙线掩码裁剪至战场再判定亮红回退（避免 HUD 橙色像素压制亮红检测），修复 `_on_field()` 负坐标切片回绕及 `_outermost()` 丢弃精确 `+180°` 边界点。
  - `plan.py` 修复 `spaces()` 将显式 `0` 兵力误算为 `1` 与 `push_spot()` 空前线除零（并保留 `focus_sides(how="corner", toward=...)` 无相邻双边时回退至面向目标最佳单边的战术与黄金基线一致行为）；`roles.py` 过滤空模板子目录并合并旧目录与 `cards/units/` 同名多视图。
  - `strategies.py` 优先按 `army_name` 与大本等级消解同设置策略歧义，并在 `applied()` 中深拷贝 `army` 列表；`starlog.py` 以 `utf-8-sig` 读表兼容含 BOM 的 CSV、补齐 `stars=None` 判空并免除升级后的重复读文件。
  - `touch.py` 补齐 `rotation == 2`（180° 倒置屏）坐标映射与 `pinch_events(steps <= 0)` 除零防护；`winocr.py` 增加空图短路、`_failures` 并发锁、按 `WinDLL` 标识缓存 `combase` 及超时取消 `IAsyncInfo::Cancel`；`ocr.ps1` 与 `ocr_lines.ps1` 为 `$stream`/`$bitmap` 增加 `try/finally` 释放并跳过空词行。
- **主控恢复/升级调度/排程边界与夜世界防崩全面加固**：
  - `botparts/recovery.py` 修复 `_mend_pinch()` 重开游戏后未先缩屏导致 `_centred()` 用未缩画面污染 `zoom_reference` 与 `_home_view` 的问题；`_centred()` 复用单次 `refresh()` 消除双倍截屏；`recover()` 改走 `use_device()` 并在切设备/重启时完整清理 `_pinch_reopens`、`pinch_pans` 与选中状态，且为 `_check_display()` 的 `stop_app()` 补齐 `DeviceError` 捕获。
  - `botparts/upgrades.py` 修复 `_slots_left()` 忽略 `buildings`/`heroes`/`town_hall` 开关导致已关闭品类卡死“全忙自动休眠/关机”的缺陷；`_village_recent()`、`_leave_until()` 与 `_rest_for_town_hall()` 改按 UTC 时间戳差值与保留时区计算（修复夏令时 ±1 小时偏差与带时区 `TypeError`）；`_wake_on()` 纳入当前村落模式校验、`_bb_slots_wanted()` 计入 B.O.B 英雄需求；`_upgrades()` 在休眠/满库暂停模式下直接跳过冗余存量读屏与点击，且全品类关闭时不再空开建造列表。
  - `botparts/schedule.py` 将 `playing_time()` 与 `last_hours_from()` 由 15 分钟步进改为精确整点边界步进并按日期缓存休息日计算（消除最高 15 分钟时间边界偏差及单次部落战检查 ~96 次重复随机数初始化）。
  - `builderparts/{battle,cards,heroes,view,walls}.py` 修复 `card_state()`、`troop_count()`、`heroes` 6 处裁切与 `walls._green_button()`/`_is_green()` 在非默认缩放或越界坐标下触发 `cv2.error` 崩溃；`hero_health()` 与 `_open_picker()`/`_close_picker()` 适配手机/宽屏 `hero_x` 与 `card_step` 缩放；`choose_hero()` 空列表时自动关闭英雄选择框；`view._drag()` 短负向拖动改为同向过冲（修复 `(-80, 0)` 退化为 `<80px` 误点选中建筑）；`walls._upgrade_walls()` 在红字无力升级时优先清空旧价格缓存避免误触宝石弹窗；`battle.end_battle()` 补齐缺失 `BB_RETURN_HOME` 模板保护。
- **AI 请求容错、分享码兼容、攻击配置防清空、设置向导、B.O.B 与学习器边界加固**：
  - `ai.py` 捕获非法端口/地址的 `ValueError`、`HTTPError.read()` 断流与 HTTPS `ssl.SSLError`（并关闭 `HTTPError` 响应流），并对非 Ollama 畸形 JSON 结构统一抛出 `AIError` 而非未捕获 `TypeError`/`AttributeError`。
  - `sharing.py` 为 `applied()` 补齐 `_siege_out_of_main()` 与 `_upgrade_orders()` 旧版配置迁移并修复收件人已是 `auto` 模式时回退仍触发校验失败的缺陷；`read_code()` 拦截含非 ASCII 尾随聊天文本的原始 `ValueError` 并校验 `unpacker.eof` 完整性。
  - `setups.py` 在写盘路径改为仅对 `FileNotFoundError`/损坏 JSON 回退空表，遇临时文件占用 `OSError` 直接上抛防止静默清空全部已保存配置；`_write()` 改用进程+线程隔离临时文件并清理失败残留；`attack_of()` 补齐深拷贝与 `Config.validate()` 校验。
  - `assistant.py` 修复 `recommend()` 与 `check_conflicts()` 在纯主世界模式下误计 `builder.upgrade`、修复 `walls + fill` 生成自相冲突配置，并将 `busy_mode()` 优先级对齐运行时顺序（`close > pause > fill`）。
  - `bob.py` 在 `picks()` 中计入 `village.bb_rising` 进行中升级，避免某防御/兵种/英雄已升向 9/18/45 级时重复安排冗余升级；`castle.py` 拒绝 Unicode 上标数字（如 `"²"`）崩溃与 `"00"` 零数量绕过。
  - `tunerparts/judge.py` 补齐 `len < 2`、`time.mean() <= 0` 与 `expm1` 上溢防护；`tunerparts/words.py` 修复胜出记录省略极端 `gain` 时引发持续 `KeyError: 'gain'` 崩溃的问题；`tunerparts/knobs.py` 将纯展示元数据 `"archetype"` 纳入 `UNRELATED` 避免改标签重置学习进度；`zh_log_rules/village_clan.py` 补齐星空实验室忙碌中文日志翻译。
- **桌面端截图/动画/多开面板并发与泄漏加固**：
  - `guiparts/pictures.py` 在 `_capture_screen()` 启动后台截屏线程前先深拷贝 `self.config` 与模板库快照，消除后台读取与主线程修改设置的竞态。
  - `guiparts/cards.py` 修复 `Roll.drop()` 在卡片展开/折叠动画中途被打断时未调用 `page.follow_end()` 与 `deleteLater()` 导致的 `QObject` 泄漏及页面滚动跟随卡死问题。
  - `gui.py` 为 `hub.children` 读写与 `farm_windows()` 快照补齐线程锁（`_children_lock`），消除 Web 监控线程轮询期间增删多开窗口触发 `RuntimeError: dictionary changed size during iteration` 的 HTTP 500 隐患；`web.py` 修复后台 HTTP 线程首次调用 `_icon()` 跨线程导入 `qfluentwidgets` 导致全局 `styleSheetManager`/`qconfig` 亲和短命子线程并引发主线程 Qt 永久死锁的隐蔽缺陷（改为禁止非主线程首次导入并在 `Dashboard.__init__` 主线程预热缓存图标与 Logo）。
- **快照跨字段恢复、夜世界切片防崩、奖励链接容错与切号列表脱敏**：
  - `snapshots.py` 修复 `restored()` 按字段逐项校验导致跨字段约束组合（如 `bot.mode='auto'` 与 `bot.stop_when_full`、`*_min` 与 `*_max`）首项静默丢弃的问题（改为整批合并单次校验并在含真非法项时逐项隔离加二次重试）。
  - `builderparts/collecting.py` 修复 `_cart_tags()` 未裁剪上界与负坐标导致视野移出后触发 OpenCV `cv2.error` 空图崩溃或负切片回绕扫全屏的问题。
  - `rewards.py` 在 `fetch()` 中补充捕获 `http.client.HTTPException`（避免 `IncompleteRead` 等非 `OSError` 异常跳过镜像回退并击穿主循环），并将 `save_kept()` 改为临时文件原子替换消除与 GUI 读盘竞态。
  - `logshare.py` 与 `trace.py` 将 `profiles.switch_list` 纳入 `_NAME_KEYS` 脱敏清单，防止多账号切换列表中的玩家名在缺陷报告和录制 `meta.json` 中明文泄漏。
- **桌面端 GUI 生命周期、内存泄漏、线程安全与性能全面加固**：
  - `guiparts/settings_page.py` 为非模态 `VillageDialog`/`SuggestedDialog` 补齐关闭销毁（`WA_DeleteOnClose` + `deleteLater`）并先关旧窗防泄漏；`_do_fix("logs")` 改用真实日志目录并捕获 `OSError`；`_suggested_minimums()` 批量赋值合并为单次 `_changed()`（4× → 1×）。
  - `guiparts/dashboard.py` 将 `VILLAGE_DATA_OLD` 过期标志纳入 `_upgrades_shown` 缓存键，修复工人全空闲时 26 小时过期提示永不刷新的问题。
  - `upgradable.py` 为 `load()` 增加基于 `(mtime_ns, size)` 的文件缓存（并在 `save()` 时失效），`guiparts/home_village.py` 为 `show_only()` 增加状态短路避免 60 秒定时器与每次改设置重建全部 5 组流式标签布局；`_apply_archetype()` 校验 `_autosave()` 失败不再误弹成功提示；中文 FoldCard 摘要补齐“其余随后升级”状态显示。
  - `tour.py` 与 `gui.py` 为 `QTimer.singleShot` 绑定宿主接收对象、提前关闭时恢复等待光标、设置 `WA_DeleteOnClose` + `deleteLater()` 清理向导控件与窗口事件过滤器，并修复 `show_emulators()` 重复覆盖 `device.launch_emulator = False` 的问题。
  - `guiparts/dialogs.py` 加固 `VillageDialog` 面对残缺导出（`townhall.parse()` 返回 `None`）不崩溃，修复 `SetupAssistantDialog._show_changes()` 多标记忙碌配置漏报并将 `review_rows()` 移出循环单次计算；`_UnitTile.set_count()` 未变时跳过 QSS 重解析，`_apply_filter()` 改用集合查找消除 O(N²)。
  - `guiparts/checks.py` 在派发后台检测线程前深拷贝 `self.config` 快照消除跨线程读取竞态，并用 `blockSignals` 包裹下拉框重建消除多余自动保存。
- **CLI 实例互斥锁、录制脱敏导出完整性、指挥官战斗与打包脚本加固**：
  - `cli.py` 在 `cmd_run()` 中接入 `claims.claim()` / `claims.release()` 实例占用锁（与 GUI 对齐），防止命令行与桌面端或双开 CLI 同时抢占同一模拟器实例。
  - `trace_report.py` 修复 `export_bundle(redact=True)` 直接对原始 JSONL 行运行日志脱敏正则导致玩家名漏提与 JSON 语法被破坏的问题（改为单遍按行解析 JSON，提取消息字段供 `names_in_log()` 识别，递归脱敏各字符串值后再序列化有效 JSONL）；导出时先处理原图并复用脱敏区域到 `annotated/`（修复叠加标注遮挡模板导致脱敏漏检，并消除双倍 OpenCV/OCR 耗时）；修复 `render_session(max_frames=0)` 仍输出 1 帧及非序列目标字段崩溃的问题。
  - `commander.py` 缓存 `_options()` 中的单次 `_target()` 查询（消除 5–7× 重复全图模板匹配及边界时钟推进触发 `None.name` `AttributeError` 中断指挥官的竞态）；修复第一波从邻边下兵未同步 `plan.side` 导致后续狂暴/法术全下错侧的缺陷、第一波部分下兵失败误报 `landed=False` 触发虚假下兵失败告警的问题、`plan.side` 被拒时计划步骤停滞长达 80 秒的问题，以及 `plan_menus()` 重复输出同一策略的缺陷。
  - `packaging/build.py` 清理 `dist/` 时不再静默忽略文件占用错误，修复 `add_licenses()` 漏拷或覆盖 PEP-639 嵌套子目录许可证的问题，并将 `languages_ready()` 过滤由 O(N²) 降为单遍划分。
- **界面多语言控件漏译与异常 JSON 防护**：
  - `gui_lang.py` 修复 `translate()` 中 `QAbstractButton` 分支截胡 Fluent `ComboBox`（子类继承 `QPushButton`）导致预先创建的下拉框条目在显示时始终无法翻译的死代码缺陷，并加固 `uninstall(None)` 空值安全与英文初始化跳过冗余重入。
  - `i18n.py` 修复 `read()` 与 `available()` 遇到非对象 JSON（如数组）或 `meta` 字段为 `null` 时抛出 `AttributeError`/`TypeError` 崩溃的问题，并保留 `Group (N)` 与 `Key: Value` 翻译前后的首尾空白。
- **Windows 平台句柄安全、窗口输入、手动暂停与录制器并发加固**：
  - `ports.py` 与 `claims.py` 改为缓存私有 `WinDLL("kernel32")` 并声明完整 64 位 `HANDLE` 参数/返回值类型（消除 64 位句柄截断/溢出及句柄泄漏）；`claims.py` 补齐损坏 JSON 类型防护与原子写入消除多进程抢占竞态；`ports.listening_pid()` 去除逐行正则改为后缀匹配。
  - `window.py` 将无 ADB 文本输入改为标准 64 位 `SendInput` + `KEYBDINPUT`（UTF-16 `KEYEVENTF_UNICODE`），将 `tap()`/`swipe()` 坐标转换移入 `_front()` 恢复最小化窗口之后（修复最小化点击 `-32000` 离屏），并为 `screenshot()` GDI 句柄与 `start_app()` 补齐异常安全防护。
  - `manual.py` 修复异步 `_ask()` 完成前切换窗口导致手动点击丢失及 `_aside` 失败卡死 `_asking` 的问题，并精简 `Windows.keys()` 跳过忽略键做单遍遍历；`wakeup.py` 改用独立临时 XML 文件防多进程碰撞；`cli.py` 拦截 `--farm < 1` 与非法负裁切坐标。
  - `trace.py` 追踪活跃会话目录并按有效 mtime 防 `prune_recordings()` 误删活跃多开或刚落盘的黑匣子快照；`_write_meta()` 改为加锁快照并原子写入，`write_summary()` 兜底残缺 `meta.json` 防 `JSONDecodeError`，且 `_promote_deduped_frame()` 复用已算缩略图避免在状态锁内执行 OpenCV 缩放。
- **真机回归、自动模式防死循环与任务/数据层加固**：
  - `game.click_when_visible()` 补齐 `region` 参数透传（修复 `builder._find_now()` 真机 `TypeError`）；`bot._stop_storage_full()` 补齐 `not self._extra_off("builder")`（修复 `auto` 模式下夜世界暂停 2 小时期间每 60 秒向夜世界空转切换的死循环）。
  - `super_troops.py` 将 `T.GEM` 纳入 `NEEDED` 并加固 `_close()` 防止缺失宝石模板时误点关闭军队确认页，且首轮复用现成截屏避免冗余 `refresh()`。
  - `ready.py` 与 `army.py` 补齐缺失 `T.CASTLE_ROW` 的 `FileNotFoundError` 防护，并让 `ready.read()` 复用意一次 `_layout_with_glyphs()`（由 2 次截屏 + 2 次 OCR + 3 次字形扫描压缩为各 1 次，战前读兵提速 >50%）。
  - `export.py` 改为优先恢复用户电脑剪贴板再按未中止状态关闭窗口，锁等待改为走 `game.wait()` 避免点停止后卡死 60 秒，并偶数对齐复制按钮区域；`townhall.py` 消除 `_read_kept()` 二次 JSON 序列化/反序列化并兜底剪贴板畸形数字字段防崩溃；`starbonus.py` 偶数对齐并裁剪搜索区域防越界。
- **三大模拟器启停、进程轮询与多开管理加固**：
  - `bluestacks.py` 为 `players()`、`no_unowned_players()` 与 `_player_closed()` 引入 Win32 `CreateToolhelp32Snapshot` 进程快照快路径（实测 `19ms` vs PowerShell `1361ms`，提速约 `70×` 且免频繁拉起 PowerShell）；`_save_conf()` 改为线程隔离临时文件原子替换，`settings_to_change`/`_not_kept` 合并单次读盘，`open_device()` 轮询按 `mtime` 增量重读配置，并补齐 `find_install()` / `_windows_tool()` 的 `OSError` 捕获。
  - `ldplayer.py`、`mumu.py` 与 `bluestacks.py` 统一修复 `launch_emulator=False` 时因自动改配置/清端口先关机再误报「未运行」无法重启的问题；`ldplayer.quit_instance()` 改为真正等待 `_quit()` 停机（消除重启与多开配额交接抢跑）；`ldplayer.py` 为 64 位句柄窗口枚举与关闭补齐私有 `WinDLL("user32")` 完整 `argtypes`/`restype` 并修复 `clear_port()` 自定义目录同为 0 版本误判；`mumu.set_up()` 复用最后一次配置读取消除警告格式化期间多达 13 次重复拉起 `MuMuManager.exe` 及末尾多余等待，并补齐 `parse_info()` `TypeError` 与 `_wait_stopped()` `OSError` 保护。
  - `instances.py` 为 `_write_json()` 补齐线程隔离临时文件与失败清理，修复 `remove()` 先改 `picked.json` 再重命名导致的失败脏状态与 `_copy_ldplayer()` 中途失败遗留空备份实例的问题，并放宽 `_copying()` / `_room_for()` 的 `OSError` 捕获。
- **TOML 配置安全、多线程原子写入与学习器/Web/脱敏加固**：
  - `configparts/tomltext.py` 与 `config.py` 修复字符串含换行符或控制字符写入 `farmbot.toml` 导致配置损坏无法重载的严重缺陷（全面按 TOML 1.0 基本字符串转义），在 `validate()` 中归一化清理 Webhook/Token/Ollama URL 首尾空白，并为 `save_config()` 临时文件增加线程 ID 隔离防多线程竞争覆盖。
  - `tuner.py` 修复 `undo_last()` 锁外检查 TOCTOU 竞态、缺失 `done` 键 `KeyError`、`put_back()` 非原子覆写、`_lost()` `open=None` 崩溃与移除/改名旋钮导致学习器永久失效的问题，为 `status()`/`wins()` 补齐读取锁与临时文件异常清理。
  - `webauth.py` 与 `webdata.py` 为 `has_pin`/`locked` 补齐线程锁、将 `scrypt` 移出锁外、原子保存前自动建目录并清理残留临时文件及防负错误计数；`webdata.village()` 兜底非法/毫秒级时间戳防 Windows 触发全盘 HTTP 500，且 `_read()` 复用单次 `townhall._read_kept()` 消除双倍磁盘读与 JSON 解析。
  - `redact.py` 修复 `read_text()` 空图/零缩放与 `cover()` 小于 6px 模糊区触发 `cv2.error` 崩溃，并在 `war_text()` 三路 OCR 前按 `WAR_TEXT` 横向裁切省去约 30%–40% 无效像素。
- **配兵、部落战捐兵与主控容错加固**：
  - `army_build.py` 将 `GameNotInFront` 纳入 `_game_gone()` 防止游戏闪退被吞并触发向桌面回退旧配兵，并为 `_fill_row`、`_pick_hero` 与 `build_army` 三处 `finally` 补齐中止/停止保护防误触或掩盖原始异常；跳过每行最后单位后的冗余截屏与卡片重扫，并在 `_picker_shows` 中先判面板再按区域扫描 `T.CASTLE_ROW`。
  - `war_donate.py` 适配 16:9 宽屏居中偏移（`DONATE_AREA`、`FILL_TEXT`、`FILL_BAR`、`SLOTS`、`WAR` 与 `MAP_SPOT`）并加固越界切片与缺失模板/字库保护；补齐 `donate_to_all` 的 `Stopped`/`GameNotInFront`/`DeviceError` 退出防误触；修复满援分支 `continue` 误空转（改为 `break`）、过滤非兵种模板并缓存缩放图、省去每基地重复 `refresh()`。
  - `bot.py` 与 `botparts/` 将 `GameNotInFront` 纳入 `EXTRA_HARD`、初始化 `_doing`/`_snack_badge`/`_request_full` 并在多账号切换 `_became()` 时完整清零（含 `_craft_after`/`_war_misses`）；修复主世界跨视角清障绕过 `OBSTACLE_ROUND_MAX`、天梯配方异常误中断 1 小时、战船失败误覆盖未到期捐兵计时器及 `war_attacks` 将 `Stopped` 误记失败的问题；跳过非部落/冷却期的冗余 `_close_chat()`、跳过战后首帧云层 OCR（并收敛 `T.BATTLE` 左下角区域）以及星级奖励与零食箱的重复截屏。
- **桌面端 Qt 线程安全与控件生命周期加固**：修复后台农场线程调用 `notify.loot_image()` 跨线程访问 Qt 字体引擎的风险（非 GUI 线程直接回退文本通知）；修复 `RedactEditor` 在拖拽中途删除/撤销/按 `Esc` 后未清空 `_drag` 导致的越界异常；修复 `CastleArmies._remove()` 延迟回调遇到已清理 `QListWidgetItem` 时抛出已销毁对象错误的问题，并为 `guiparts/` 下全部 `QTimer.singleShot` 绑定宿主生命周期对象，且在 `StatusMixin` 视口解冻中增加 `try/finally` 防冻结。
- **多账号切换、待机响应、历史缓存锁与热更新加固**：修复 `_switch_back_when_free()` 同时清空全部到期账号导致次席唤醒丢失及 `_first_free()` 未过滤满库/被占用账号的问题；待机维护循环（`_idle_rest()`）现可即时响应手动切号（`play_next`）、重读切换列表与到期唤醒，不再空等 10 分钟；为 `history.book()` 缓存/汇总写入与 `gui.farm_accounts()` 补齐线程锁消除 Web 监控线程与 GUI 线程并发竞态；修复 `update.py` 断点续传遇 HTTP 416 或超限遗留 `.part` 卡死问题，补齐 `unpack()` 解压总大小上限与失败暴露，并在安装脚本中为 `templates` 增加回滚备份。
- **军队与配方读屏边界防护**：修复 `army.py` 在空法术/攻城栏出现 1–2 px 噪点时 `_card_rows()` 抛出未捕获 `StopIteration`、`_cards_in()` 抛出 `IndexError` 与 `_edges()` 在 `size <= 8` 时抛出 `cv2.error` 的缺陷；修复 `recipes.py` 中 `_green_above()`、`_green_rows()`、`_x_peaks()`、`_super()` 与 `_count()` 先做 OpenCV 变换再判空或未裁剪越界矩形导致的崩溃。
- **捐兵、魔法零食、装备升级与帮手健壮性**：修复 `donate.pays_with_gems()` 在底边被裁切的法术卡上先 `cv2.cvtColor` 再判空导致的 `cv2.error` 崩溃及 `_columns()` 负索引回绕；为 `snacks.py` 补齐缺失模板保护，并防止 `snacks.py` 与 `helpers.py` 在 `Stopped`/`GameNotInFront` 退出 `finally` 时误发点击（同时适配 `helpers.py` 16:9 宽屏弹窗关闭区）；修复 `equipment._upgrade()` 缺失非 1x 弹窗 `any_size=True` 兜底、空 OCR 标题误报升级成功、`_scroll()` 列表关闭后继续拖屏以及满级装备每项空转 3 秒的问题。
- **ADB 协议、冻结服务器自愈与 Web 远程控制**：修复直连 ADB 服务器超时卡死未触发 `leave_frozen_server()` 及同路径兄弟农场停留在旧端口的永久 30 秒卡顿问题；修复 `adb_server._request()` 用字符数而非 UTF-8 字节数编码协议头导致含非 ASCII 命令截断错位的问题；修复局域网 Web 监控面板 `send()` 在请求失败/无状态变化时永久禁用农场按钮并因跟随 303 重定向导致双倍快照渲染的问题。
- **升级状态计数与列表交接**：修复 `upgrade._buildings()` / `_picked()` 在 `_list_open()` 之前未累计已启动升级次数及最后一名工人完工后多做一次列表检查/重开的问题，并在列表意外关闭时不向刷墙流程误交接已关闭列表。
- **部落援兵状态识别与多农场并发安全**：修复部落城堡已满且要兵按钮置灰时 `clan.request_troops()` 仍额外刷屏并误报“按钮空闲但未发出”的问题（现直接识别满仓并记录中文日志）；将 `capital.py`（`results`/`_scenery`/`_counts`/`capital_problem`）与 `clangamesparts/board.py`（`_scroll`）的共享可变全局状态改为线程隔离，避免多农场并发串扰。
- **战斗状态机与宽屏适配**：修复 `attack.cast_due()` 原地改写 `spell.card` 导致滚动出兵栏上同卡后续法术坐标与页码失步的问题；`opening.into_battle()` 确认进攻框改为围绕标题横向居中，且 `search.regular_match_right()` 与 `ranked.ranked_button()` 按屏幕宽度自适应分界线，修复 16:9 宽屏下裁切 `Attack!` 与普通 `Find a Match` 按钮的缺陷，并补齐 `attack.py`、`opening.py`、`search.py` 的可选模板缺失保护与重连回村直通逻辑。
- **建造列表与多模块模板健壮性**：修复 `town_hall_row()` 遇到列表意外关闭时返回 `None` 导致解包崩溃及 `find_row()` 未捕获 `ListClosed` 的缺陷；为 `war.py`、`clangamesparts/board.py` 与 `clan.py` 补齐缺失模板/字库保护及聊天气泡切片边界防护；修复部落都城 `CAPITAL_BATTLE_HEAL` 兜底识别未激活治疗次数的逻辑问题。
- **AI 录制器线程安全与日志汉化**：为 `TraceRecorder.close()` 与统计计数加锁防多实例并发误关调试日志，初始化失败自动回收文件句柄，修正超限丢帧漏计及悬空帧路径，并在黑匣子快照落盘核心文件后立即唤醒界面避免 8 秒误报超时；修复 `zh_log.py` 单数/空 `%s` 模板及 `then the rest` 逗号格式漏译。

---

## [1.18.0] - 2027-01-02

### 新增
- **同步上游 `v1.18.0` 核心功能（基于 `639b0f1`）**：
  - **战后活动奖励卡自动开启**：内置红色奖励卡裁剪模板与 `"Tap!"` OCR 兜底，战后自动点开活动奖励不卡界面。
  - **精细升级挑选与顺位控制**：主世界英雄、夜世界建筑与夜世界科技均支持按项勾选、拖拽排序及「之后继续升级其余项」。
  - **设置助手与可视化配兵编辑器**：新增规则化设置助手（按大本与目标推荐参数、检测配置冲突、解析日志问题并支持历史撤销）与图标化配兵编辑器。
  - **满库后关闭游戏与周期优化**：新增全工人忙碌时「先打满资源库再关游戏等完工」、每小时自动摆放免费夜世界城墙，以及 1–168 小时可调清障间隔。
- **AI 诊断录制（黑匣子 / 全量模式）**：
  - 支持 `off` / `blackbox` / `full` 三档运行录制，留存去重 WebP/PNG 关键帧、模板匹配置信度、点击与滑动轨迹、三大模式战斗布阵叠加图，并生成包含性能热点与重试诊断的 `summary.md` 及一键隐私脱敏 `.zip` 导出包（详见 `AI_TRACE_GUIDE.md`）。
  - 在「设置 → 帮助」中新增完整 AI 诊断录制面板，主仪表盘支持实时录制指示器与一键「抓取现场」。
- **全链路简体中文与 YunCOC 专属交付体系**：
  - 桌面端、局域网 Web 监控面板、`v1.18.0` 更新日志弹窗、设置助手及故障诊断词条全面汉化（`2,032` 条主词条 100% 齐平）；重写 YunCOC 专属中英文 README 与 12 张中文脱敏界面实拍截图。
  - Windows 发布包、主程序、增量清单、开始菜单快捷方式与卸载项全面统一为 `YunCOC-windows.zip`、`YunCOC.exe`、`YunCOC-files.json` 与 `YunCOC-part-*.zip`。

### 优化
- **视觉引擎与区域收敛大幅提速**：
  - 掩码模板匹配改用精确 FFT 并下调触发阈值（`MASKED_WORTH = 15,000`），2–3 图目录启用并行检索、缩放候选去重并预热基准层；统一奖励横幅区域并收敛夜世界/倍速/回村与断线重连检测区域（主世界视觉耗时下降约 `3.9×`，夜世界下降 `>2×`，断线检测压至 `≤32 ms`）。
- **缩放缓存与动作节奏提效**：
  - 放慢 `recentre()` 拖屏消除模拟器惯性过冲，升级 4 槽 LRU 缩放缓存（两阶段对战返回免重复 5 秒捏合）、静态 ADB 捏合脚本缓存、满库无季节气泡时跳过冗余缩放，并在无隐形/灵狐的天女滑步中跳过冗余全屏 HSV 追踪。
  - 升级列表每次扫描前自动回到顶部，避免漏掉最贵升级项。

### 修复
- **进攻与法术稳定性**：
  - 雷电劈防空前先确定天女/地震进场侧，确保优先劈掉进场侧防空；收紧防空核心匹配平移容差并新增像素 MAD 门禁，根治焦黑废墟误判浪费雷电。
  - 补齐 `T.AIR_DEFENSE` 模板缺失保护与黑油钻井按高度缩放，拦截选中法术右侧单边发光产生的幻觉空槽，并自动将剩余打鱼雷电全劈下一座防空火箭。
- **夜世界与双村切换**：
  - 坐船去夜世界前自动收起左侧活动栏；自动切换村庄后跳过 60–94 秒空闲等待立即出海；夜世界第二阶段跳过 0 点击的空技能批次避免新兵延误 12+ 秒；夜世界无空闲工人或英雄升级中时自动跳过对应流程。
- **部落、OCR、防误暂停与界面稳定**：
  - 部落城堡满援按钮变灰时通过 HSV 饱和度检测直接跳过无效点击；建造列表接入单行白底黑字 OCR 救回（漏行 10/10 救回）。
  - 手动暂停校验鼠标所在窗口 PID 并过滤系统修饰键/音量键/输入法键，消除跨窗口与 `Alt+Tab` 误触发 3 分钟暂停。
  - 修复关闭窗口后 Qt 异步回调崩溃，补齐复苏法术识别亡灵王子/女皇、单项升级中文通知、拟人化卡片首句及实时日志剩余漏译。

---

## [1.17.0] - 2026-12-30

### 新增
- 完成主界面、局域网 Web 监控面板、商店免费礼物与奖励链接及实时日志中文翻译引擎（`farmbot/zh_log.py`、`farmbot/zh_terms.py`）。
- 中文 Windows 优先调用英文 OCR（`farmbot/ocr.ps1`、`farmbot/ocr_lines.ps1`），并新增兼容 PowerShell 7 环境的启动脚本。

### 优化与修复
- 打鱼剩余雷电自动劈下一座防空火箭，天女滑步支持内置天使模板兜底。
- 修复夜世界英雄升级期误出兵、部落城堡满援重复要兵以及出兵栏法术右侧单格误判问题。
