"""Simplified Chinese display translator for the GUI live log panel.

Display-only: ``logs/farmbot.log`` on disk always stays original English.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from farmbot import i18n, zh_terms

_TS = re.compile(r"^(\d{2}:\d{2}:\d{2}\s+)(.*)$")
_RES_ZH = {"gold": "金币", "elixir": "圣水", "dark": "黑油", "dark elixir": "黑油", "ice": "冰爽资源",
           "both villages": "主世界与夜世界"}
_SIDE_ZH = {"nw": "左上", "ne": "右上", "sw": "左下", "se": "右下"}
_SRC_ZH = {"red line": "红线", "building ring": "建筑外圈"}
_STAGE_ZH = {"Attacking": "进攻中", "Waiting": "等待中", "Searching for a base": "搜鱼中",
             "Upgrading": "升级中", "Collecting": "收资源中", "Builder Base": "夜世界中",
             "home village": "主世界", "builder base": "夜世界", "unknown screen": "未知界面"}
_REWARD_END_ZH = {"claimed": "领取成功", "already claimed": "此前已领过", "expired": "已过期",
                  "no such link": "链接无效", "couldn't be claimed": "领取失败", "didn't open": "未能在游戏内打开"}


def _res_list(text: str) -> str:
    parts = [p.strip() for p in re.split(r",\s*|\s+and\s+", text) if p.strip()]
    return "、".join(_RES_ZH.get(p.lower(), p) for p in parts)


def _deploy_pts(m: re.Match) -> str:
    items = []
    for part in m.group(1).split(", "):
        pm = re.fullmatch(r"(nw|ne|sw|se) (\d+) \(([^)]+)\)", part.strip())
        if pm:
            items.append(f"{_SIDE_ZH[pm.group(1)]} {pm.group(2)} 点（{_SRC_ZH.get(pm.group(3), pm.group(3))}）")
        else:
            items.append(part)
    return "下兵点位：" + "，".join(items)


def _troop_bar(m: re.Match) -> str:
    out = []
    for part in m.group(1).split(", "):
        p = part.strip()
        if p == "castle":
            out.append("部落援兵")
        elif p == "single":
            out.append("英雄/单格")
        elif (tm := re.fullmatch(r"troop x(\d+)", p)):
            out.append(f"兵种 ×{tm.group(1)}")
        elif (sm := re.fullmatch(r"spell (.+?) x(\d+)", p)):
            sp = sm.group(1).title()
            out.append(f"法术 {zh_terms.zh_entity(sp)} ×{sm.group(2)}")
        else:
            out.append(zh_terms.zh_entity(p))
    return "出兵栏：" + "，".join(out)


def _end_reason(m: re.Match) -> str:
    body = m.group(1)
    if body.startswith("the storages are full"):
        return f"结束战斗：资源库已满（{i18n.tr('Attacking')} → {i18n.tr('Ending the battle')} → {i18n.tr('End when storages are full')}；关闭后可继续进攻）"
    if (nm := re.match(r"no loot gained for (\d+)s", body)):
        return f"结束战斗：连续 {nm.group(1)} 秒无资源进账（{i18n.tr('Attacking')} → {i18n.tr('Ending the battle')} → {i18n.tr('Leave when the loot stops')} / {i18n.tr('No loot for')}）"
    if (tm := re.match(r"the bot's time limit for a battle \((\d+)s\) ran out", body)):
        return f"结束战斗：已达单场战斗时长上限（{tm.group(1)} 秒）"
    if (dm := re.match(r"damage reached (\d+)%", body)):
        return f"结束战斗：摧毁率已达 {dm.group(1)}%"
    if (sm := re.match(r"(\d+) stars? reached", body)):
        return f"结束战斗：已达成 {sm.group(1)} 星"
    if (lm := re.match(r"took (\d+)% of the base's loot", body)):
        return f"结束战斗：已掠夺 {lm.group(1)}% 战利品"
    return f"结束战斗：{body}"


_EXACT: dict[str, str] = {
    "Paused": "已暂停",
    "Resumed": "已恢复运行",
    "Stopped": "已停止",
    "Game loaded: home village": "游戏已就绪：主世界",
    "Game loaded: builder base": "游戏已就绪：夜世界",
    "Requested Clan Castle troops": "已发送部落援兵请求",
    "Collected the loot cart": "已领取资源车",
    "Loot cart: left for later (the storages are full)": "资源车：资源库已满，暂留稍后再领",
    "Upgrades: the laboratory is busy": "升级检查：实验室忙碌中",
    "Upgrades: no hero upgrade for dark in the list": "升级检查：列表中暂无可用黑油升级的英雄",
    "Upgrades: no room for that new building; leaving it for now": "升级检查：新建筑暂无空位可放，暂时跳过",
    "Upgrades: a new building went up; the village data is read again next round": "升级检查：已建造新建筑，下轮将重新读取村庄数据",
    "Upgrades: the Town Hall costs more than the gold there is": "升级检查：当前金币不足以升级大本营",
    "Upgrades: couldn't read the whole buildings list through; tried again in 60 minutes": "升级检查：未能完整读取建筑列表，60 分钟后重试",
    "Upgrades: couldn't read the names in the list (Windows' text reading isn't working): only what's picked is upgraded, so nothing is": "升级检查：Windows 文字识别不可用，无法读取列表名称（仅限指定列表模式下暂不升级）",
    "Walls: no free builder": "刷墙检查：无空闲建筑工人",
    "Walls: nothing to spare above what's kept": "刷墙检查：当前资源未超过保留线，暂不刷墙",
    "Earthquakes: none brought: the troops go in as usual": "地震法术：未携带，按常规下兵",
    "Heal Spell on its time, round the base with the troops": "按时机释放疗伤法术，配合部队推进",
    "Restarting the game after a failed round": "本轮执行失败，正在重启游戏",
    "Closing the game (a break)": "进入休息时段，正在关闭游戏",
    "Closing the game (outside playing hours)": "当前不在活跃时段，正在关闭游戏",
    "No way home on the result screen; kept it in screens\\results": "结算界面未识别到“回营”按钮，已保存截图至 screens\\results",
    "Looked around: the Build list": "拟人动作：随手翻看建造列表",
    "Looked around: the clan chat": "拟人动作：随手浏览部落聊天",
    "Looked around: the village": "拟人动作：随手拖动查看村庄",
    "Room in the storages again: attacking again": "资源库已腾出空位，恢复打鱼进攻",
    "Farming again after you played in the emulator": "检测到你已结束手动操作，恢复自动挂机",
    "The maintenance break is over: farming again": "游戏维护结束，恢复自动挂机",
    "The account's player tag couldn't be read, so it's told by its name alone": "未能读取账号玩家标签，暂按账号名区分档案",
    "Lightning: no Air Defense found": "雷电法术：未检测到防空火箭",
    "Lightning: none in the army for the Air Defenses": "雷电法术：配兵中未检测到雷电法术",
    "Lightning: the Air Defenses found are under a button or at the screen's edge": "雷电法术：检测到的防空火箭位于按钮或屏幕边缘，无法点击",
    "Archer Queen walk: no Healers on the bar": "天女滑步：出兵栏中未检测到天使",
    "Battle speed: 4x": "已切换至 4 倍速战斗",
    "Shop: claimed the free gift": "商店：已自动领取免费礼物",
    "Shop: no free gift among the offers": "商店：特惠栏中未发现免费礼物",
    "Shop: it didn't open on the offers; leaving it": "商店：未能打开特惠页，已退出",
    "Shop: the free gift didn't come": "商店：免费礼物未能成功领取",
    "Shop: the gift's decoration is put down": "商店：赠送的装饰物已自动摆放到村庄",
    "Shop: the gift's decoration doesn't fit where the game offers: left unplaced": "商店：赠送的装饰物暂无空位，留待手动摆放",
    "Reward links: this emulator is played without ADB, so links can't be opened in the game": "奖励链接：当前模拟器未走 ADB，无法在游戏内自动打开链接",
    "Reward links: the game doesn't open them now; the rest is left for later": "奖励链接：游戏当前无法响应链接，其余留待稍后再试",
}

_RULES: tuple[tuple[re.Pattern, object], ...] = (
    (re.compile(r"^Dashboard in a browser: (.+)$"), r"浏览器监控面板：\1"),
    (re.compile(r"^Using device (.+)$"), r"使用设备：\1"),
    (re.compile(r"^Connected to (.+) at (.+)$"), r"已连接 \1（\2）"),
    (re.compile(r"^The emulator's Android is in Chinese \(([^)]+)\)\. COCFARM needs Clash of Clans in English:.*$"),
     r"模拟器系统为中文（\1）；请确保《部落冲突》游戏内语言已设为 English（设置 → 语言）"),
    (re.compile(r"^Playing on game ([^,]+), Android ([^,]+), display ([^,]+), density (\d+)$"),
     r"游戏版本 \1，Android \2，分辨率 \3，DPI \4"),
    (re.compile(r"^Next break in about (\d+) min of play$"), r"预计约 \1 分钟后进入休息"),
    (re.compile(r"^Attacks today: up to (\d+)$"), r"今日进攻上限：\1 场"),
    (re.compile(r"^Account: profile (.+)$"), r"当前账号配置：\1"),
    (re.compile(r"^Collectors: leaving the (.+?) ones \(storage full\)$"),
     lambda m: f"收集器：{_res_list(m.group(1))}库已满，跳过采集"),
    (re.compile(r"^Collected (.+)$"), lambda m: f"已采集：{_res_list(m.group(1))}"),
    (re.compile(r"^Collectors: next in (\d+) round\(s\)$"), r"收集器：\1 轮后再采集"),
    (re.compile(r"^The request is free in (\d+) s at most: waiting for it$"), r"援兵请求最多 \1 秒后冷却结束，等待中"),
    (re.compile(r"^The next request in (\d+) min at most$"), r"下次要兵最多在 \1 分钟后"),
    (re.compile(r"^Request is on cooldown for (\d+) more min$"), r"要兵仍在冷却中（剩余约 \1 分钟）"),
    (re.compile(r"^Storages hold ([\d,]+) gold, ([\d,]+) elixir, ([\d,]+) dark$"),
     r"当前库存：金币 \1，圣水 \2，黑油 \3"),
    (re.compile(r"^Upgrades: no pets: pets come at Town Hall (\d+)$"), r"升级检查：无战宠（\1 本解锁）"),
    (re.compile(r"^Upgrades: (\d+) of (\d+) builders already working, (\d+) free: (.+)$"),
     lambda m: f"升级检查：{m.group(1)}/{m.group(2)} 名工人忙碌，{m.group(3)} 名空闲（{'暂无空闲可开建' if m.group(3) == '0' else f'可再开工 {m.group(3)} 项'}）"),
    (re.compile(r"^Built a new building for ([\d,]+) (\w+)$"),
     lambda m: f"已建造新建筑，花费 {m.group(1)} {_RES_ZH.get(m.group(2).lower(), m.group(2))}"),
    (re.compile(r"^Upgraded a building for ([\d,]+) (\w+)$"),
     lambda m: f"已升级建筑，花费 {m.group(1)} {_RES_ZH.get(m.group(2).lower(), m.group(2))}"),
    (re.compile(r"^Upgraded (.+?) for ([\d,]+) (\w+)$"),
     lambda m: f"已升级 {zh_terms.zh_entity(m.group(1))}，花费 {m.group(2)} {_RES_ZH.get(m.group(3).lower(), m.group(3))}"),
    (re.compile(r"^Base (\d+): gold ([\d,]+), elixir ([\d,]+), dark ([\d,]+)( → attack)?$"),
     lambda m: f"搜鱼 #{m.group(1)}：金币 {m.group(2)}，圣水 {m.group(3)}，黑油 {m.group(4)}" + (" → 开打" if m.group(5) else "")),
    (re.compile(r"^Deploy points: (.+)$"), _deploy_pts),
    (re.compile(r"^(?:Spells go|Drop spells) on \((\d+), (\d+)\) \(([^)]+)\)$"),
     lambda m: f"法术落点：({m.group(1)}, {m.group(2)})（{'随机' if m.group(3) == 'random' else m.group(3)}）"),
    (re.compile(r"^Learn from my battles: this battle with (.+?) \(battle (\d+) of (\d+)\)$"),
     lambda m: f"从战斗中学习：本场试验「{i18n.tr(m.group(1))}」（第 {m.group(2)}/{m.group(3)} 场）"),
    (re.compile(r"^Learn from my battles: (.+)$"), r"从战斗中学习：\1"),
    (re.compile(r"^Star Bonus: (\d+) of (\d+) stars earned today; this battle is fought for stars$"),
     r"胜利之星：今日已拿 \1/\2 星，本场以拿星为主"),
    (re.compile(r"^Search: your (.+?) (?:is|are) full, so a base isn't judged on .+$"),
     lambda m: f"搜鱼过滤：{_res_list(m.group(1))}已满，不再按该项筛阵"),
    (re.compile(r"^Removed (\d+) obstacles? this round$"), r"本轮已清理 \1 个障碍物"),
    (re.compile(r"^Every storage is full, so an attack would bring nothing home.*$"),
     lambda m: f"资源库已全满，暂不发动常规进攻（主世界 → {i18n.tr('Attacking')} → {i18n.tr('End when storages are full')}）"),
    (re.compile(r"^Storage full \((.+?)\): stopping$"),
     lambda m: f"资源库已满（{_res_list(m.group(1))}）：停止挂机"),
    (re.compile(r"^Storage full \((.+?)\): not attacking; donating, collecting and upgrades go on$"),
     lambda m: f"资源库已满（{_res_list(m.group(1))}）：暂停进攻，继续捐兵、收资源与自动升级"),
    (re.compile(r"^Storage full in the (home village|builder base): switching to the (home village|builder base)$"),
     lambda m: f"{_STAGE_ZH[m.group(1)]}资源库已满，自动切换至{_STAGE_ZH[m.group(2)]}"),
    (re.compile(r"^Storage full in both villages: stopping$"),
     "主世界与夜世界资源库均已满：停止挂机"),
    (re.compile(r"^Builder base hero is upgrading: attacking without a hero$"),
     "夜世界英雄正在升级中，本场自动按无英雄阵型下兵"),
    (re.compile(r"^The request didn't go out, though its button is free \(Clan Castle full\?\): waiting before trying again$"),
     "部落城堡可能已满，暂停重复要兵（10 分钟或战后再试）"),
    (re.compile(r"^Accounts: (.+?) was told by its name alone \(its player tag couldn't be read\)$"),
     r"账号识别：\1 未能读取玩家标签，仅按名称匹配档案"),
    (re.compile(r"^Accounts: this is another account's village than profile (.+?)'s \(its player tag says so\)$"),
     r"账号识别：玩家标签显示当前村庄与档案 \1 不是同一个账号"),
    (re.compile(r"^You're playing in the emulator: farming again once it's left alone for (\d+) min$"),
     r"检测到你正在模拟器中手动操作，已暂停；闲置 \1 分钟后自动继续"),
    (re.compile(r"^Lightning: (\d+) left, too few for another Air Defense: kept$"),
     r"雷电法术：剩余 \1 发不够劈爆下一座防空火箭，保留给下一场"),
    (re.compile(r"^Archer Queen walk from the (nw|ne|sw|se) side; the army follows her in$"),
     lambda m: f"天女滑步从{_SIDE_ZH[m.group(1)]}侧开局，大部队随后同侧推进"),
    (re.compile(r"^Archer Queen walk: she goes in at (\([^)]+\)) on the (nw|ne|sw|se) side; the army follows once she falls \((\d+) s at most\)$"),
     lambda m: f"天女滑步：女皇已从{_SIDE_ZH[m.group(2)]}侧 {m.group(1)} 进场，倒地或最多 {m.group(3)} 秒后大部队跟进"),
    (re.compile(r"^Archer Queen walk: (\d+) Healer\(s\) behind her$"), r"天女滑步：已在女皇身后放下 \1 个天使"),
    (re.compile(r"^Archer Queen walk: health (\d+)%, no Invisibility left: her ability$"),
     r"天女滑步：女皇血量降至 \1%，自动开启技能"),
    (re.compile(r"^Archer Queen walk: health (\d+)% even so: her ability$"),
     r"天女滑步：女皇血量告急（\1%），立即开启技能保命"),
    (re.compile(r"^Not searching: ([\d,]+) gold is below ([\d,]+)$"),
     r"跳过搜鱼：当前金币 \1 低于设定的最低搜鱼金币门槛 \2"),
    (re.compile(r"^Upgraded (\d+) walls? with (gold|elixir) \(([\d,]+)\)$"),
     lambda m: f"已用{_RES_ZH[m.group(2)]}升级 {m.group(1)} 面城墙（花费 {m.group(3)}）"),
    (re.compile(r"^Lightning stays in the bar \((\d+) left\)$"),
     r"雷电法术暂留出兵栏（剩余 \1 发）"),
    (re.compile(r"^Found (\d+) air defense: (.+)$"),
     r"已识别 \1 座防空火箭：\2"),
    (re.compile(r"^Lightning: (\d+) on the Air Defense at (\([^)]+\)): destroyed$"),
     r"雷电法术：连劈 \1 发摧毁防空火箭 \2"),
    (re.compile(r"^Reward links: (.+?): (claimed|already claimed|expired|no such link|couldn't be claimed|didn't open)$"),
     lambda m: f"奖励链接「{m.group(1)}」：{_REWARD_END_ZH[m.group(2)]}"),
    (re.compile(r"^Ability at x=(\d+): health (\d+)%$"), r"英雄技能（x=\1）：血量降至 \2% 自动触发"),
    (re.compile(r"^Ability at x=(\d+): time's up$"), r"英雄技能（x=\1）：达到最晚等待时长自动触发"),
    (re.compile(r"^Ability at x=(\d+): health gone$"), r"英雄技能（x=\1）：濒危自动触发保命"),
    (re.compile(r"^Troop bar: (.+)$"), _troop_bar),
    (re.compile(r"^Heroes and siege go on the (nw|ne|sw|se) side, with the troops$"),
     lambda m: f"英雄与攻城机器随大部队从{_SIDE_ZH[m.group(1)]}侧进场"),
    (re.compile(r"^Placed (\d+) of (\d+) hero/siege/Clan Castle card\(s\)$"), r"已下英雄/攻城/援兵卡：\1/\2 张"),
    (re.compile(r"^Later: heal in (\d+) s$"), r"计划 \1 秒后释放疗伤法术"),
    (re.compile(r"^Activated (\d+) hero ability\(s\)$"), r"已开启 \1 个英雄技能"),
    (re.compile(r"^Ending battle: (.+)$"), _end_reason),
    (re.compile(r"^Took (\d+)% of the base's loot$"), r"本场掠夺比例：\1%"),
    (re.compile(r"^Result: (\d+) stars?, (\d+)% damage$"), r"战果：\1 星，摧毁率 \2%"),
    (re.compile(r"^Attack #(\d+) done$"), r"第 \1 场进攻完成"),
    (re.compile(r"^Gained gold ([+\-\d,]+), elixir ([+\-\d,]+), dark ([+\-\d,]+)$"),
     r"实得资源：金币 \1，圣水 \2，黑油 \3"),
    (re.compile(r"^Taking a (\d+)-minute break after (\d+) minutes of play$"), r"连续挂机 \2 分钟，进入 \1 分钟休息"),
    (re.compile(r"^Finished after (\d+) attack\(s\)$"), r"本轮挂机结束，共完成 \1 场进攻"),
    (re.compile(r"^Starting (com\.supercell\.clashofclans.*)$"), r"正在启动游戏：\1"),
    (re.compile(r"^Starting the farm again in (\d+) minutes?$"), r"将在 \1 分钟后自动重启挂机实例"),
    (re.compile(r"^Starting the farm again \((\d+) of (\d+)\)$"), r"正在自动重启挂机实例（第 \1/\2 次）"),
    (re.compile(r"^Closing (.+?) \(instance (\d+)\) to start it again$"), r"正在关闭 \1（实例 \2）准备重启"),
    (re.compile(r"^Starting (.+?) \(instance (\d+)\)$"), r"正在启动 \1（实例 \2）"),
    (re.compile(r"^Saved the screen to (.+)$"), r"异常截图已保存至：\1"),
    (re.compile(r"^Nothing known on screen after (\d+)s; carrying on$"), r"等待 \1 秒仍未识别到已知界面，继续尝试恢复"),
    (re.compile(r"^The village view is ([^ ]+) px off where the game put it: dragging it back$"),
     r"村庄画面偏移 \1 像素，正在自动拉回原位"),
    (re.compile(r"^Card at x=(\d+) is not deploying; moving on$"), r"位置 x=\1 的卡片未能成功投放，继续下一张"),
    (re.compile(r"^Card at x=(\d+): a held finger dropped nothing .+; tapping instead$"),
     r"位置 x=\1 的卡片长按滑放未出兵，自动改为点放"),
    (re.compile(r"^Cycle failed \((\d+) in a row\): (\w+): (.+)$"),
     lambda m: f"本轮执行失败（连续第 {m.group(1)} 次）[{m.group(2)}]：{m.group(3)}"),
    (re.compile(r"^Bot stopped: (\d+) rounds in a row failed, though the game was restarted after each: (.+)$"),
     r"挂机已停止：重启游戏后仍连续失败 \1 轮：\2"),
    (re.compile(r"^Windows notification not shown:.*$"), "系统弹窗通知未显示（当前 PowerShell 环境不支持 WinRT 通知，不影响挂机）"),
)


def translate_log(line: str, links: Sequence[tuple[str, str]] = ()) -> tuple[str, list[tuple[str, str]]]:
    """Translate a single GUI log line to Chinese while keeping setting links clickable."""
    prefix, body = "", line
    if (m := _TS.match(line)):
        prefix, body = m.group(1), m.group(2)
    out = _EXACT.get(body)
    if out is None:
        out = body
        for pat, repl in _RULES:
            if pat.match(body):
                out = pat.sub(repl, body)
                break
    new_links: list[tuple[str, str]] = []
    for title, path in links:
        zh_title = i18n.tr(title)
        if title in out and zh_title != title:
            out = out.replace(title, zh_title, 1)
        new_links.append((zh_title if zh_title in out else title, path))
    return prefix + out, new_links
