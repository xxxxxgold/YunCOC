"""Simplified Chinese display translator for the GUI live log panel and console.

Display-only: ``logs/farmbot.log`` on disk always stays original English.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from functools import lru_cache

from farmbot import i18n, zh_terms

_TS = re.compile(r"^(\d{2}:\d{2}:\d{2}\s+)(.*)$", re.S)
_FARM_PREFIX = re.compile(r"^\[farm (\d+)\]\s+(.*)$", re.S)
_FMT_SPEC = re.compile(r"%(?:\([^)]+\))?[#0\- +]?(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?([diouxXeEfFgGcrsa%])")
_REPL_REF = re.compile(r"\{(\d+)(?::([a-z]+))?\}")

_RES_ZH = {
    "gold": "金币", "elixir": "圣水", "dark": "黑油", "dark elixir": "黑油", "ice": "冰爽资源",
    "builder gold": "夜世界金币", "builder elixir": "夜世界圣水", "gem": "宝石", "gems": "宝石",
    "gold storage": "金币", "elixir storage": "圣水", "dark storage": "黑油", "dark elixir storage": "黑油",
    "gold storages": "金币", "elixir storages": "圣水", "dark storages": "黑油", "dark elixir storages": "黑油",
    "builder gold storage": "夜世界金币", "builder elixir storage": "夜世界圣水",
    "both villages": "主世界与夜世界", "home village": "主世界", "builder base": "夜世界",
    "all": "全部资源", "nothing": "无", "none": "无",
}
_SIDE_ZH = {
    "nw": "左上", "ne": "右上", "sw": "左下", "se": "右下",
    "top left": "左上", "top right": "右上", "bottom left": "左下", "bottom right": "右下",
    "left": "左侧", "right": "右侧", "top": "上方", "bottom": "下方",
}
_SRC_ZH = {"red line": "红线", "building ring": "建筑外圈"}
_STAGE_ZH = {
    "Attacking": "进攻中", "Waiting": "等待中", "Searching for a base": "搜鱼中",
    "Upgrading": "升级中", "Collecting": "收资源中", "Builder Base": "夜世界中",
    "home village": "主世界", "builder base": "夜世界", "unknown screen": "未知界面",
    "battle": "战斗界面", "battle results": "结算界面", "event chest room": "活动宝箱",
    "reward picker": "奖励弹窗", "popup": "弹窗", "clan capital": "部落都城",
    "clan war": "部落战", "login screen": "登录界面", "maintenance break": "系统维护",
    "home": "主世界", "builder": "夜世界",
}
_REWARD_END_ZH = {
    "claimed": "领取成功", "already claimed": "此前已领过", "expired": "已过期",
    "no such link": "链接无效", "couldn't be claimed": "领取失败", "didn't open": "未能在游戏内打开",
}
_ACTION_ZH = {"start": "开始", "pause": "暂停", "resume": "继续", "stop": "停止", "mode": "切换模式"}
_MODE_ZH = {"air": "空中模式", "ground": "地面模式", "walking": "地面模式", "flying": "空中模式",
            "walk": "地面模式", "fly": "空中模式", "troop": "兵种", "spell": "法术", "siege": "攻城机器",
            "hero": "英雄", "troops": "兵种", "spells": "法术", "sieges": "攻城机器", "heroes": "英雄"}
_EXTRA_ZH = {
    "collecting": "资源采集", "the loot cart": "战利品车", "gravestones": "墓碑清理",
    "snacks and potions": "魔法零食与药水", "craft event orders": "工坊活动订单",
    "the clan castle treasury": "部落城堡宝库", "reward links": "奖励链接领取",
    "the shop's free gift": "商店免费礼包", "the clan (donations, requests)": "部落事务（捐兵与要兵）",
    "clan capital raids": "部落都城突袭", "the clan games": "部落竞赛",
    "troop requests": "部落要兵", "donations": "部落捐兵", "the clan check": "部落检查",
    "closing the clan chat": "关闭部落聊天", "removing obstacles": "清理主世界障碍物",
    "removing builder base obstacles": "清理夜世界障碍物", "upgrades": "自动升级",
    "the builder base": "夜世界", "looking around the game": "闲置拟人浏览",
    "ranked battles": "天梯对战", "clan war attacks": "部落战进攻",
    "war base donations": "部落战援兵捐赠", "the army": "军队配兵", "the army recipe": "配兵配方",
}


_KIND_ZH = {
    "research": "研究", "buildings": "建筑", "equipment": "装备", "pets": "战宠",
    "heroes": "英雄", "troops and spells": "兵种与法术", "random": "随机",
    "default": "默认", "your storages": "当前资源库", "storages": "主世界资源库",
    "builder storages": "夜世界资源库",
}
_TUNER_EXACT = {
    "all troops at once": "一次性全军下兵",
    "troops from two opposite sides": "双侧夹击下兵",
    "troops from all your sides": "多侧分散下兵",
    "troops placed by the base": "按阵型下兵",
    "troops toward the loot": "朝资源方向下兵",
    "troops all round": "环绕下兵",
    "heroes in first": "英雄先下",
    "troops in first": "兵种先下",
    "heroes clearing the way in": "英雄清边",
    "troops clearing the way in": "兵种清边",
    "no funnel": "不清边",
    "Rage ahead of the troops": "狂暴前置施放",
    "Rage all at once": "狂暴集中施放",
    "not leaving over the loot taken": "不按掠夺比例撤退",
    "hero abilities by time only": "仅按时间开英雄技能",
}


_SPLIT_COMMA_RE = re.compile(r",\s+")
_AMOUNT_RE = re.compile(r"([\d,]+)\s+(.+)")
_TUNER_WAVES_RE = re.compile(r"troops in (\d+) waves")
_TUNER_NO_LOOT_RE = re.compile(r"leaving after ([\d.]+) s without loot")
_TUNER_LOOT_PCT_RE = re.compile(r"leaving once (\d+)% of the loot is taken")
_TUNER_HERO_S_RE = re.compile(r"hero abilities after ([\d.]+) s")
_TUNER_HERO_HP_RE = re.compile(r"hero abilities at (\d+)% health")
_TH_KIND_RE = re.compile(r"Town Hall (\d+)")
_RES_SPLIT_RE = re.compile(r",\s*|\s+and\s+")
_DEPLOY_PT_RE = re.compile(r"(nw|ne|sw|se) (\d+) \(([^)]+)\)")
_TROOP_X_RE = re.compile(r"troop x(\d+)")
_TROOP_NAME_X_RE = re.compile(r"troop (.+?) x(\d+)")
_TROOP_NAME_RE = re.compile(r"troop (.+)")
_SPELL_X_RE = re.compile(r"spell x(\d+)")
_SPELL_NAME_X_RE = re.compile(r"spell (.+?) x(\d+)")
_SPELL_NAME_RE = re.compile(r"spell (.+)")
_END_NO_LOOT_RE = re.compile(r"no loot gained for (\d+)s")
_END_TIME_RE = re.compile(r"the bot's time limit for a battle \((\d+)s\) ran out")
_END_DMG_RE = re.compile(r"damage reached (\d+)%")
_END_STARS_RE = re.compile(r"(\d+) stars? reached")
_END_TOOK_RE = re.compile(r"took (\d+)% of the base's loot")
_END_TAKEN_RE = re.compile(r"(\d+)% of the base's loot taken")


def _amounts_zh(text: str) -> str:
    parts = [p.strip() for p in _SPLIT_COMMA_RE.split(text) if p.strip()]
    out = []
    for p in parts:
        m = _AMOUNT_RE.fullmatch(p)
        if m and m.group(2).lower() in _RES_ZH:
            out.append(f"{_RES_ZH[m.group(2).lower()]} {m.group(1)}")
        else:
            out.append(p)
    return "，".join(out)


def _spell_stem_zh(val: str) -> str:
    for cand in (f"{val} Spell", f"{val}ing Spell", val):
        hit = zh_terms.ENTITY_ZH.get(cand)
        if hit:
            return hit[:-2] if hit.endswith("法术") else hit
    return zh_terms.zh_entity(val)


def _tuner_zh(val: str) -> str:
    if val in _TUNER_EXACT:
        return _TUNER_EXACT[val]
    if (m := _TUNER_WAVES_RE.fullmatch(val)):
        return f"分 {m.group(1)} 波下兵"
    if (m := _TUNER_NO_LOOT_RE.fullmatch(val)):
        return f"连续 {m.group(1)} 秒无收益即撤退"
    if (m := _TUNER_LOOT_PCT_RE.fullmatch(val)):
        return f"掠夺达 {m.group(1)}% 即撤退"
    if (m := _TUNER_HERO_S_RE.fullmatch(val)):
        return f"开战 {m.group(1)} 秒后开英雄技能"
    if (m := _TUNER_HERO_HP_RE.fullmatch(val)):
        return f"英雄血量降至 {m.group(1)}% 时开技能"
    return i18n.tr(val)


def _kind_zh(val: str) -> str:
    if (m := _TH_KIND_RE.fullmatch(val)):
        return f"{m.group(1)}本"
    return _KIND_ZH.get(val.lower(), zh_terms.zh_entity(val))


def res_list(text: str) -> str:
    parts = [p.strip() for p in _RES_SPLIT_RE.split(text) if p.strip()]
    return "、".join(_RES_ZH.get(p.lower(), p) for p in parts)


def transform_val(val: str, kind: str | None) -> str:
    if not kind or not val:
        return val
    if kind == "res":
        return res_list(val)
    if kind == "side":
        return _SIDE_ZH.get(val.lower(), val)
    if kind == "ent":
        return zh_terms.zh_entity(val)
    if kind == "date":
        return zh_terms.zh_date(val)
    if kind == "dur":
        return zh_terms.zh_duration(val)
    if kind == "emu":
        return zh_terms.zh_emulator(val)
    if kind == "ch":
        return zh_terms.zh_challenge(val)
    if kind == "tr":
        return i18n.tr(val)
    if kind == "stage":
        return _STAGE_ZH.get(val, _STAGE_ZH.get(val.lower(), val))
    if kind == "stages":
        return "、".join(_STAGE_ZH.get(p.strip(), _STAGE_ZH.get(p.strip().lower(), p.strip()))
                        for p in val.split(",") if p.strip())
    if kind == "amounts":
        return _amounts_zh(val)
    if kind == "spell":
        return _spell_stem_zh(val)
    if kind == "tuner":
        return _tuner_zh(val)
    if kind == "kind":
        return _kind_zh(val)
    if kind == "act":
        return _ACTION_ZH.get(val.lower(), val)
    if kind == "mode":
        return _MODE_ZH.get(val.lower(), zh_terms.zh_entity(val))
    if kind == "extra":
        return _EXTRA_ZH.get(val.lower(), val)
    return val


def _deploy_pts(m: re.Match) -> str:
    items = []
    for part in m.group(1).split(", "):
        pm = _DEPLOY_PT_RE.fullmatch(part.strip())
        if pm:
            items.append(f"{_SIDE_ZH[pm.group(1)]} {pm.group(2)} 点（{_SRC_ZH.get(pm.group(3), pm.group(3))}）")
        else:
            items.append(part)
    return "下兵点位：" + "，".join(items)


def _troop_bar(m: re.Match) -> str:
    tag = m.group(1) or ""
    out = []
    for part in m.group(2).split(", "):
        p = part.strip()
        if p == "castle":
            out.append("部落援兵")
        elif p == "single":
            out.append("英雄/单格")
        elif p == "siege":
            out.append("攻城机器")
        elif p == "troop":
            out.append("兵种")
        elif p == "spell":
            out.append("法术")
        elif (tm := _TROOP_X_RE.fullmatch(p)):
            out.append(f"兵种 ×{tm.group(1)}")
        elif (tm := _TROOP_NAME_X_RE.fullmatch(p)):
            out.append(f"{zh_terms.zh_entity(tm.group(1).title())} ×{tm.group(2)}")
        elif (tm := _TROOP_NAME_RE.fullmatch(p)):
            out.append(zh_terms.zh_entity(tm.group(1).title()))
        elif (sm := _SPELL_X_RE.fullmatch(p)):
            out.append(f"法术 ×{sm.group(1)}")
        elif (sm := _SPELL_NAME_X_RE.fullmatch(p)):
            out.append(f"法术 {zh_terms.zh_entity(sm.group(1).title())} ×{sm.group(2)}")
        elif (sm := _SPELL_NAME_RE.fullmatch(p)):
            out.append(f"法术 {zh_terms.zh_entity(sm.group(1).title())}")
        else:
            out.append(zh_terms.zh_entity(p))
    return f"出兵栏{tag}：" + "，".join(out)


def _end_reason(m: re.Match) -> str:
    body = m.group(1)
    if body.startswith("the storages are full"):
        return f"结束战斗：资源库已满（{i18n.tr('Attacking')} → {i18n.tr('Ending the battle')} → {i18n.tr('End when storages are full')}；关闭后可继续进攻）"
    if (nm := _END_NO_LOOT_RE.match(body)):
        return f"结束战斗：连续 {nm.group(1)} 秒无资源进账（{i18n.tr('Attacking')} → {i18n.tr('Ending the battle')} → {i18n.tr('Leave when the loot stops')} / {i18n.tr('No loot for')}）"
    if (tm := _END_TIME_RE.match(body)):
        return f"结束战斗：已达单场战斗时长上限（{tm.group(1)} 秒）"
    if (dm := _END_DMG_RE.match(body)):
        return f"结束战斗：摧毁率已达 {dm.group(1)}%"
    if (sm := _END_STARS_RE.match(body)):
        return f"结束战斗：已达成 {sm.group(1)} 星"
    if (lm := _END_TOOK_RE.match(body)):
        return f"结束战斗：已掠夺 {lm.group(1)}% 战利品"
    if (lm := _END_TAKEN_RE.match(body)):
        return f"结束战斗：已掠夺 {lm.group(1)}% 战利品（达到掠夺比例上限）"
    if "no cards left" in body or "all units deployed" in body:
        return "结束战斗：所有兵力已投放完毕"
    return f"结束战斗：{body}"


def _compile_template(en_tmpl: str, zh_tmpl: str) -> tuple[str, int, re.Pattern, object]:
    """Compile a printf-style English log format into a prefix-keyed regex and formatter."""
    parts: list[str] = []
    pos = 0
    specs = list(_FMT_SPEC.finditer(en_tmpl))
    first_spec = specs[0].start() if specs else len(en_tmpl)
    head = en_tmpl[:first_spec]
    if ":" in head:
        bucket = head.split(":", 1)[0] + ":"
    elif " " in head:
        bucket = head.split(" ", 1)[0]
    else:
        bucket = ""
    for i, m in enumerate(specs):
        parts.append(re.escape(en_tmpl[pos:m.start()]))
        code = m.group(1)
        if code == "%":
            parts.append("%")
        elif code in "diu":
            parts.append(r"([+\-\d,]+)")
        elif code in "fFeEgG":
            parts.append(r"([+\-\d.,]+)")
        else:
            adjacent_next = i + 1 < len(specs) and specs[i + 1].start() == m.end()
            adjacent_prev = i > 0 and specs[i - 1].end() == m.start()
            prev_alpha = m.start() > 0 and en_tmpl[m.start() - 1].isalpha()
            prev_paren = m.start() > 0 and en_tmpl[m.start() - 1] == ")"
            next_alpha = m.end() < len(en_tmpl) and en_tmpl[m.end()].isalpha()
            is_last = i == len(specs) - 1 and m.end() == len(en_tmpl)
            if adjacent_next or adjacent_prev or prev_alpha or prev_paren or next_alpha:
                parts.append(r"(.*)" if is_last else r"(.*?)")
            elif is_last:
                parts.append(r"(.+)")
            else:
                parts.append(r"(.+?)")
        pos = m.end()
    parts.append(re.escape(en_tmpl[pos:]))
    pat = re.compile("^" + "".join(parts) + "$", re.S)
    lit_len = len(_FMT_SPEC.sub("", en_tmpl))

    def fmt(match: re.Match) -> str:
        return _REPL_REF.sub(lambda rm: transform_val(match.group(int(rm.group(1))), rm.group(2)), zh_tmpl)

    return bucket, lit_len, len(specs), pat, fmt


_BASE_EXACT: dict[str, str] = {
    "Paused": "已暂停",
    "Resumed": "已恢复运行",
    "Stopped": "已停止",
    "Game loaded: home village": "游戏已就绪：主世界",
    "Game loaded: builder base": "游戏已就绪：夜世界",
    "Requested Clan Castle troops": "已发送部落援兵请求",
    "Collected the loot cart": "已领取资源车",
    "Loot cart: left for later (the storages are full)": "资源车：资源库已满，暂留稍后再领",
    "Upgrades: the laboratory is busy": "升级检查：实验室忙碌中",
    "Upgrades: the star laboratory is busy": "升级检查：星空实验室忙碌中",
    "Upgrades: couldn't read the star laboratory's researcher": "升级检查：未能读取星空实验室研究状态",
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
    "Emptied the Clan Castle": "已清空部落城堡援兵",
    "Clan Castle: its troops still show after Okay": "部落城堡：点击确认后援兵仍显示存在",
    "Storage full in both villages: stopping": "主世界与夜世界资源库均已满：停止挂机",
    "Builder base hero is upgrading: attacking without a hero": "夜世界英雄正在升级中，本场自动按无英雄阵型下兵",
    "The request didn't go out, though its button is free (Clan Castle full?): waiting before trying again": "部落城堡可能已满，暂停重复要兵（10 分钟或战后再试）",
    "Folded the event bar: it can cover the boat": "已收起左侧活动栏（防止遮挡夜世界小船）",
    "Close between upgrades: every builder base builder busy: sailing home to read when they're done": "空闲自动关机：夜世界工人全忙，正坐船回主世界读取完工时间",
}

_BASE_REGEX: tuple[tuple[str, object], ...] = (
    (r"^Deploy points: ((?:nw|ne|sw|se) \d+ \([^)]+\)(?:, (?:nw|ne|sw|se) \d+ \([^)]+\))*)$", _deploy_pts),
    (r"^Troop bar([^:]*): (.+)$", _troop_bar),
    (r"^Ending battle: (.+)$", _end_reason),
    (r"^Base (\d+): gold ([\d,?]+), elixir ([\d,?]+), dark ([\d,?]+)(.*)$",
     lambda m: f"搜鱼 #{m.group(1)}：金币 {m.group(2)}，圣水 {m.group(3)}，黑油 {m.group(4)}"
               + re.sub(r" \((\d+)x shown\)", r"（\1倍显示）", m.group(5))
                 .replace(" → attack", " → 开打").replace(" (star bonus)", "（胜利之星）")
                 .replace(" (league bonus)", "（联赛奖励）").replace(" (Clan Games)", "（部落竞赛）")
                 .replace(" (dark run)", "（速刷黑油）")),
    (r"^Result: (\d+) stars?, (.+?) damage$", r"战果：\1 星，摧毁率 \2"),
    (r"^(MuMu Player|LDPlayer|BlueStacks) starting: (.+)$",
     lambda m: f"{zh_terms.zh_emulator(m.group(1))}启动中：{m.group(2)}"),
    (r"^The emulator's Android is in Chinese \(([^)]+)\)\. COCFARM needs Clash of Clans in English:.*$",
     r"模拟器系统为中文（\1）；请确保《部落冲突》游戏内语言已设为 English（设置 → 语言）"),
    (r"^Playing on game ([^,]+), Android ([^,]+), display ([^,]+), density (\d+)$",
     r"游戏版本 \1，Android \2，分辨率 \3，DPI \4"),
    (r"^Every storage is full, so an attack would bring nothing home.*$",
     lambda m: f"资源库已全满，暂不发动常规进攻（主世界 → {i18n.tr('Attacking')} → {i18n.tr('End when storages are full')}）"),
    (r"^Reward links: (.+?): (claimed|already claimed|expired|no such link|couldn't be claimed|didn't open)$",
     lambda m: f"奖励链接「{m.group(1)}」：{_REWARD_END_ZH[m.group(2)]}"),
    (r"^Windows notification not shown:.*$", "系统弹窗通知未显示（当前 PowerShell 环境不支持 WinRT 通知，不影响挂机）"),
    (r"^(?:YunCOC|COCFARM) ([\d.]+) \((YunCOC\.exe|COCFARM\.exe|from source)\) on (.+), Python ([\d.]+)$",
     lambda m: f"YunCOC {m.group(1)}（{'打包版' if m.group(2).endswith('.exe') else '源码运行'}）运行于 {m.group(3)}，Python {m.group(4)}"),
    (r"^Army: (.+): the shared army isn't tried again until it changes$",
     r"配兵方案：\1；在配兵变更前不再重复尝试该共享阵容"),
    (r"^Close between upgrades: nothing left to start in the builder base \(free builder\(s\): (\d+)\):.*$",
     r"空闲自动关机：夜世界暂无可开启的升级项目（空闲工人 \1 名），正坐船回主世界"),
    (r"^Upgrades: (only these|these) (.+?), first to last: (.+?)(?:, then the rest| \(then the rest\))?$",
     lambda m: (
         f"升级检查：{'仅限' if m.group(1) == 'only these' else '优先'}指定"
         + {"buildings": "建筑", "heroes": "英雄", "research": "科技",
            "builder base buildings": "夜世界建筑", "builder base research": "夜世界科技"}.get(m.group(2).lower(), m.group(2))
         + "（按顺序）："
         + "、".join(zh_terms.zh_entity(x.strip()) for x in m.group(3).split(", "))
         + ("（其余随后继续）" if m.group(0).endswith(("then the rest", "(then the rest)")) else "")
     )),
    (r"^Upgrades: no upgrades of (.+?) for (.+?) in the list$",
     lambda m: (
         f"升级检查：列表中暂无可用{res_list(m.group(2))}升级的"
         + {"buildings": "建筑", "heroes": "英雄", "research": "科技",
            "builder base buildings": "夜世界建筑", "builder base research": "夜世界科技"}.get(m.group(1).lower(), zh_terms.zh_entity(m.group(1)))
     )),
    (r"^Upgrades: no upgrade of the (.+?) picked that (.+?) covers$",
     lambda m: (
         f"升级检查：当前{res_list(m.group(2))}暂不够升级所选"
         + {"buildings": "建筑", "heroes": "英雄", "research": "科技",
            "builder base buildings": "夜世界建筑", "builder base research": "夜世界科技"}.get(m.group(1).lower(), zh_terms.zh_entity(m.group(1)))
     )),
    (r"^Upgrades: the (.+?) picked that can be paid for, first to last: (.+)$",
     lambda m: (
         "升级检查：当前可负担的所选"
         + {"buildings": "建筑", "heroes": "英雄", "research": "科技",
            "builder base buildings": "夜世界建筑", "builder base research": "夜世界科技"}.get(m.group(1).lower(), zh_terms.zh_entity(m.group(1)))
         + "（按优先级）："
         + "、".join(zh_terms.zh_entity(x.strip()) for x in m.group(2).split(", "))
     )),
)


@lru_cache(maxsize=1)
def _compiled():
    from farmbot.zh_log_rules import load_all

    mod_exact, mod_templates, mod_regex = load_all()
    exact = {**_BASE_EXACT, **mod_exact}
    regexes = [(re.compile(p, re.S), r) for p, r in (*_BASE_REGEX, *mod_regex)]
    buckets: dict[str, list[tuple[int, int, re.Pattern, object]]] = {}
    for en_tmpl, zh_tmpl in mod_templates:
        b, lit_len, n_specs, pat, fn = _compile_template(en_tmpl, zh_tmpl)
        buckets.setdefault(b, []).append((lit_len, n_specs, pat, fn))
    for entries in buckets.values():
        entries.sort(key=lambda item: (-item[0], item[1]))
    return exact, regexes, buckets


def _translate_body(body: str) -> str:
    exact, regexes, buckets = _compiled()
    if (hit := exact.get(body)) is not None:
        return hit
    for pat, repl in regexes:
        if (m := pat.match(body)):
            replaced = repl(m) if callable(repl) else m.expand(repl)
            return replaced + body[m.end():]
    keys = []
    if ":" in body:
        keys.append(body.split(":", 1)[0] + ":")
    if " " in body:
        sp = body.split(" ", 1)[0]
        if sp not in keys:
            keys.append(sp)
    keys.append("")
    for key in keys:
        for _, _, pat, fn in buckets.get(key, ()):
            if (m := pat.match(body)):
                out = fn(m)
                if "COCFARM 识别可能受影响：" in out:
                    out = (out.replace("the Battle button wasn't found", "未识别到进攻按钮")
                           .replace("the Build button wasn't found", "未识别到建造按钮")
                           .replace("your gold, elixir and dark elixir couldn't be read", "无法读取金币/圣水/黑油余额"))
                return out
    return body


def translate_log(line: str, links: Sequence[tuple[str, str]] = ()) -> tuple[str, list[tuple[str, str]]]:
    """Translate a single GUI/console log line to Chinese while keeping setting links clickable."""
    prefix, body = "", line
    if (m := _TS.match(line)):
        prefix, body = m.group(1), m.group(2)
    farm_prefix = ""
    if (fm := _FARM_PREFIX.match(body)):
        farm_prefix, body = f"[实例 {fm.group(1)}] ", fm.group(2)
    out = _translate_body(body)
    new_links: list[tuple[str, str]] = []
    for title, path in links:
        zh_title = i18n.tr(title)
        if title in out and zh_title != title:
            out = out.replace(title, zh_title, 1)
        new_links.append((zh_title if zh_title in out else title, path))
    return prefix + farm_prefix + out, new_links
