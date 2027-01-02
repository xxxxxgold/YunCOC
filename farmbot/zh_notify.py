"""Simplified Chinese display translator for Discord, Telegram and Windows notifications.

Display-only: bot/botparts callers remain original English for upstream compatibility.
"""

from __future__ import annotations

import re

from farmbot import i18n, zh_terms

_FIELD_NAMES = {
    "⚔️ Attacks": "⚔️ 进攻场次",
    "Loot": "战利品",
    "🔁 Repeats": "🔁 重复次数",
    "⏱️ Ran for": "⏱️ 运行时长",
    "🧱 Walls upgraded": "🧱 已刷城墙",
    "🔨 Upgrades started": "🔨 已开升级",
    "⭐ Super troops boosted": "⭐ 已强化超级兵",
    "🏰 Capital raids": "🏰 都城突袭",
    "🏆 Ranked attacks": "🏆 排位赛",
    "⚔️ War attacks": "⚔️ 部落战",
}

_RES_ZH = {"gold": "金币", "elixir": "圣水", "dark": "黑油", "dark elixir": "黑油",
           "home village": "主世界", "builder base": "夜世界"}

_FOR_WHAT = {
    "the next upgrade": "下一次升级完工",
    "battle day in the clan war": "部落战战斗日开始",
    "the clan war's last hours": "部落战最后阶段",
    "another try": "稍后重试",
}

_EXACT_TITLE = {
    "Notifications work": "通知测试成功",
    "Storage full": "资源库已满",
    "Target reached": "已达资源目标",
    "Bot stopped": "挂机已停止",
    "Back after the maintenance break": "维护结束，已恢复挂机",
    "A round failed: restarting the game": "本轮执行失败，正在重启游戏",
    "A builder base round failed: restarting the game": "夜世界本轮失败，正在重启游戏",
    "Switching accounts": "正在切换账号",
    "Switching villages": "正在切换村庄",
    "Both villages are full": "主/夜世界资源库均已满",
    "Clan Games": "部落竞赛",
    "Playing on another device": "检测到其他设备登录",
    "The game updated: check COCFARM": "游戏已更新，请检查 COCFARM",
    "Restarting the emulator": "正在重启模拟器",
    "Maintenance break": "游戏维护中",
    "Troops won't deploy": "部队无法投放",
    "Upgrade done": "升级已完工",
    "Upgrade started": "已开始新升级",
    "Resting while the Town Hall upgrades": "大本营升级期间暂歇",
    "Farming again": "已恢复自动挂机",
    "Clan Capital · raids not made": "部落都城 · 未能完成突袭",
    "Clan war · fought without the whole army": "部落战 · 未满编出战提醒",
    "Ranked battles · fought without the whole army": "排位赛 · 未满编出战提醒",
}

_EXACT_BODY = {
    "COCFARM can reach you here. You'll hear from it when storage is full, when it stops, when it restarts the emulator, and with a daily summary (and, if turned on, with progress updates and alerts when something goes wrong).":
        "COCFARM 通知渠道工作正常。资源库已满、停止挂机、重启模拟器、每日战报（以及已开启的进度播报和异常告警）都会发送到此处。",
    "The game opened again, so the farm carries on.": "游戏已重新打开，自动挂机继续运行。",
    "Storage is full in the home village and the builder base, so the bot stopped.": "主世界与夜世界资源库均已满，挂机已停止。",
    "Picked the Clan Games rewards: check them in the game.": "已自动选择部落竞赛奖励，请前往游戏内查收。",
    "Your Clan Games score reached its goal: no more challenges are taken.": "部落竞赛积分已达目标，不再接取新挑战。",
    "Clash of Clans is on a maintenance break: the farm waits and carries on when it's over.": "《部落冲突》正在维护，挂机已等待并将在维护结束后自动继续。",
    "The game kept failing, so COCFARM is restarting the emulator. It carries on by itself once the game is back.": "游戏持续异常，COCFARM 正在重启模拟器，恢复后将自动继续挂机。",
    "Still farming: the run so far.": "挂机进行中，本轮阶段战绩如下。",
    "The Town Hall is done (or loot has somewhere to go again), so the farm carries on.": "大本营已升级完成（或已有资源可花），恢复自动挂机。",
    "What COCFARM farmed yesterday.": "昨日自动挂机战果汇总。",
    "No attacks yesterday.": "昨日未进行进攻。",
}

_DISTRICTS_ZH = {
    "Capital Peak": "都城之巅", "Barbarian Camp": "野蛮人营地", "Wizard Valley": "法师山谷",
    "Balloon Lagoon": "气球泻湖", "Builder's Workshop": "建筑工人工坊", "Dragon Cliffs": "飞龙悬崖",
    "Golem Quarry": "戈仑石场", "Skeleton Park": "骷髅公园", "Goblin Mines": "哥布林矿井",
}


def _res_list(text: str) -> str:
    parts = [p.strip() for p in re.split(r",\s*|\s+and\s+", text) if p.strip()]
    return "、".join(_RES_ZH.get(p.lower(), p) for p in parts)


def translate_title(title: str) -> str:
    if not title:
        return title
    if title in _EXACT_TITLE:
        return _EXACT_TITLE[title]
    if (m := re.fullmatch(r"Progress · ([\d,]+) attacks?", title)):
        return f"挂机进度 · 已完成 {m.group(1)} 场进攻"
    if (m := re.fullmatch(r"Daily summary · (.+)", title)):
        return f"每日战报 · {zh_terms.zh_date(m.group(1))}"
    if (m := re.fullmatch(r"(\d+) upgrades? done", title)):
        return f"有 {m.group(1)} 项升级已完工"
    if (m := re.fullmatch(r"(\d+) upgrades? started", title)):
        return f"已启动 {m.group(1)} 项升级"
    if (m := re.fullmatch(r"Closed until (.+)", title)):
        return f"已关闭直至{_FOR_WHAT.get(m.group(1), m.group(1))}"
    if (m := re.fullmatch(r"Paused until (.+)", title)):
        return f"已暂停直至{_FOR_WHAT.get(m.group(1), m.group(1))}"
    if (m := re.fullmatch(r"Clan Capital · (\d+) raids?", title)):
        return f"部落都城 · 已完成 {m.group(1)} 场突袭"
    if (m := re.fullmatch(r"Farm (\d+): starting again in (\d+) min", title)):
        return f"实例 {m.group(1)}：将在 {m.group(2)} 分钟后自动重启"
    return i18n.tr(title)


def translate_body(text: str) -> str:
    if not text:
        return text
    if text in _EXACT_BODY:
        return _EXACT_BODY[text]
    if (m := re.fullmatch(r"Your (.+?) storages? (?:is|are) full, so the bot stopped\.", text)):
        return f"你的{_res_list(m.group(1))}库已满，挂机已停止。"
    if (m := re.fullmatch(r"Storage full \((.+?)\): the bot stopped attacking and goes on donating, collecting and upgrading\. It attacks again once there's room\.", text)):
        return f"资源库已满（{_res_list(m.group(1))}）：已暂停进攻，继续捐兵、收资源与自动升级，腾出空间后将自动恢复打鱼。"
    if (m := re.fullmatch(r"You have (.+?), so the bot stopped\.", text)):
        amounts = re.sub(r"\b(dark elixir|gold|elixir|dark)\b",
                         lambda rm: _RES_ZH.get(rm.group(1).lower(), rm.group(1)),
                         m.group(1), flags=re.IGNORECASE).replace(", ", "、")
        return f"已达到资源目标（{amounts}），挂机已停止。"
    if (m := re.fullmatch(r"Finished after ([\d,]+) attacks?\.", text)):
        return f"本轮挂机结束，共完成 {m.group(1)} 场进攻。"
    if (m := re.fullmatch(r"Storage is full in the (home village|builder base)\. Now farming the (home village|builder base)\.", text)):
        return f"{_RES_ZH[m.group(1)]}资源库已满，现已切换至{_RES_ZH[m.group(2)]}继续挂机。"
    if (m := re.fullmatch(r"(\d+) attacks on (.+?)\. Now farming (.+?)\.", text)):
        return f"账号 {m.group(2)} 已完成 {m.group(1)} 场进攻，现切换至 {m.group(3)}。"
    if (m := re.fullmatch(r"(.+?)\. Now farming (.+?)\.", text)):
        why = m.group(1)
        for suffix, zh_tmpl in (
            ("'s storages are full", "账号 {0} 资源库已满"),
            ("'s builders are all busy", "账号 {0} 所有建筑工人忙碌中"),
            (" has no dark elixir run to make", "账号 {0} 暂无黑油突袭可打"),
            ("'s upgrade is done", "账号 {0} 有升级已完工"),
            ("'s clan war is due", "账号 {0} 部落战时间已到"),
        ):
            if why.endswith(suffix):
                why = zh_tmpl.format(why[:-len(suffix)])
                break
        else:
            why = i18n.tr(why)
        return f"{why}。现切换至 {m.group(2)}。"
    if (m := re.fullmatch(r"Finished: (.+?)\.", text)):
        return f"已完工：{zh_terms.zh_entity(m.group(1))}。"
    if (m := re.fullmatch(r"Someone opened this account elsewhere, so the farm (.+)", text)):
        rest = m.group(1)
        if "pauses: press Resume" in rest:
            return "检测到该账号已在其他设备登录，挂机已暂停（手动玩完后请点击“继续”）。"
        if (wm := re.search(r"until (\d\d:\d\d)", rest)):
            return f"检测到该账号已在其他设备登录，将避让至 {wm.group(1)} 后自动恢复挂机。"
        return "检测到该账号已在其他设备登录，已暂时避让。"
    if (m := re.fullmatch(r"It stopped \((.+?)\); COCFARM restarts the emulator and carries on\.", text, re.S)):
        return f"运行意外中断（{m.group(1)}），COCFARM 将自动重启模拟器并继续挂机。"
    if (m := re.fullmatch(r"Every builder \(and laboratory\) is busy, so COCFARM closed\. Windows opens it again at (.+?) for (.+?)\.", text)):
        return f"所有建筑工人与实验室均在忙碌中，COCFARM 已关闭。Windows 将于 {zh_terms.zh_date(m.group(1))} 自动重新启动以处理{_FOR_WHAT.get(m.group(2), m.group(2))}。"
    if (m := re.fullmatch(r"Every builder \(and laboratory\) is busy, so the farm paused\. It carries on at (.+?), (.+?)\.", text)):
        return f"所有建筑工人与实验室均在忙碌中，挂机已暂停。将于 {zh_terms.zh_date(m.group(1))} 自动恢复。"
    if text.startswith("Gold and elixir are full and nothing is left to upgrade"):
        return "金币与圣水均已满且暂无其他可升建筑，挂机将在大本营升级期间暂停休整。"
    if (m := re.fullmatch(r"(.+?)\. If this keeps happening, look at the emulator\.", text)):
        from farmbot.zh_log import translate_log

        why, _ = translate_log(m.group(1))
        return f"{why}。若持续发生，请检查模拟器画面。"
    if text.startswith("The game updated from ") and "COCFARM may not see it as before" in text:
        from farmbot.zh_log import translate_log

        zh_line, _ = translate_log(text)
        return (zh_line.replace("the Battle button wasn't found", "未识别到进攻按钮")
                .replace("the Build button wasn't found", "未识别到建造按钮")
                .replace("your gold, elixir and dark elixir couldn't be read", "无法读取金币/圣水/黑油余额"))
    if "\n```" in text and ("Failure " in text or "The home village carries on." in text):
        out = re.sub(r"Failure (\d+) of (\d+) in a row before the bot stops\.",
                     r"连续失败第 \1/\2 次（达到上限后将停止挂机）。", text)
        out = re.sub(r"Failure (\d+) of (\d+)\.?", r"连续失败第 \1/\2 次。", out)
        return out.replace("The home village carries on.", "主世界挂机继续运行。")
    if ", done " in text:
        items = []
        for part in text.rstrip(".").split("; "):
            pm = re.fullmatch(r"(.+?), done (.+)", part)
            items.append(f"{zh_terms.zh_entity(pm.group(1))}（预计 {zh_terms.zh_date(pm.group(2))} 完工）" if pm else part)
        return "；".join(items) + "。"
    lines = []
    changed = False
    for line in text.splitlines():
        dm = re.fullmatch(r"([^:]+): (\S+ → \S+(?: \([+-]\d+\))?)", line)
        if dm and dm.group(1) in _DISTRICTS_ZH:
            lines.append(f"{_DISTRICTS_ZH[dm.group(1)]}：{dm.group(2)}")
            changed = True
        else:
            lines.append(i18n.tr(line))
            if lines[-1] != line:
                changed = True
    return "\n".join(lines) if changed else i18n.tr(text)


def translate_fields(fields: list[tuple[str, str]]) -> list[tuple[str, str]]:
    out = []
    for name, value in fields:
        zh_name = _FIELD_NAMES.get(name, i18n.tr(name))
        zh_val = zh_terms.zh_duration(value)
        if (m := re.fullmatch(r"([\d,]+) more like this since the last message", value)):
            zh_val = f"自上次通知以来同类问题又发生 {m.group(1)} 次"
        out.append((zh_name, zh_val))
    return out


def translate_loot_line(line: str) -> str:
    if line.startswith("Loot: "):
        body = line[6:].replace("gold ", "金币 ").replace("elixir ", "圣水 ").replace("dark ", "黑油 ")
        return f"战利品：{body}"
    return line
