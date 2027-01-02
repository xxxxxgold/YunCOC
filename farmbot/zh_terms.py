"""Simplified Chinese (国服官中习惯) display names for Clash of Clans entities.

Display-only mapping: internal config values and game OCR remain English.
"""

from __future__ import annotations

import re

GROUPS_ZH: dict[str, str] = {
    "Defenses": "防御建筑",
    "Traps": "陷阱",
    "Resources": "资源建筑",
    "Army": "军队建筑",
    "Troops": "圣水兵种",
    "Dark troops": "暗黑兵种",
    "Spells": "法术",
    "Siege machines": "攻城机器",
    "Buildings": "建筑",
    "Heroes": "英雄",
    "Pets": "战宠",
    "Equipment": "英雄装备",
    "King": "蛮王",
    "Queen": "女皇",
    "Warden": "永王",
    "Champion": "闰土",
    "Prince": "亡灵王子",
    "Duke": "龙公爵",
    "machines": "攻城机器",
    "spells": "法术",
    "troops": "兵种",
    "Home village": "主世界",
    "Builder Base": "夜世界",
    "Builder base": "夜世界",
    "Laboratory & Pet House": "实验室与战宠小屋",
    "Unlocked": "已解锁统计",
    "Not unlocked yet": "尚未解锁",
    "Obstacles (trees, rocks...)": "障碍物（树木、石头等）",
}

BUILDINGS_ZH: dict[str, str] = {
    "Army Camp": "兵营",
    "Town Hall": "大本营",
    "Elixir Collector": "圣水收集器",
    "Elixir Storage": "圣水瓶",
    "Gold Mine": "金矿",
    "Gold Storage": "储金罐",
    "Barracks": "训练营",
    "Laboratory": "实验室",
    "Cannon": "加农炮",
    "Archer Tower": "箭塔",
    "Wall": "城墙",
    "Wizard Tower": "法师塔",
    "Air Defense": "防空火箭",
    "Mortar": "迫击炮",
    "Clan Castle": "部落城堡",
    "Builder's Hut": "建筑工人小屋",
    "Hidden Tesla": "特斯拉电磁塔",
    "Spell Factory": "法术工厂",
    "X-Bow": "X连弩",
    "Dark Elixir Drill": "暗黑重油钻井",
    "Dark Elixir Storage": "暗黑重油罐",
    "Dark Barracks": "暗黑训练营",
    "Inferno Tower": "地狱之塔",
    "Air Sweeper": "空气炮",
    "Dark Spell Factory": "暗黑法术工厂",
    "Eagle Artillery": "天鹰火炮",
    "Bomb Tower": "炸弹塔",
    "Builder Hall": "建筑大师大本营",
    "Clock Tower": "时光钟楼",
    "Builder Barracks": "建筑大师训练营",
    "Double Cannon": "双管加农炮",
    "Multi Mortar": "多管迫击炮",
    "Star Laboratory": "星空实验室",
    "Master Builder's Hut": "建筑大师小屋",
    "Reinforcement Camp": "增援兵营",
    "Firecrackers": "防空火炮",
    "Guard Post": "守卫岗哨",
    "Mega Tesla": "超级电磁塔",
    "Air Bombs": "空中炸弹发射器",
    "Crusher": "撼地巨石",
    "Roaster": "熔岩火炮",
    "Giant Cannon": "巨型加农炮",
    "Gem Mine": "宝石矿井",
    "Workshop": "攻城机器工坊",
    "Lava Launcher": "熔岩发射器",
    "B.O.B's Hut": "奥仔小屋",
    "B.O.B Control": "奥仔控制站",
    "Scattershot": "投石炮",
    "Pet House": "战宠小屋",
    "Blacksmith": "铁匠铺",
    "Hero Hall": "英雄殿堂",
    "Spell Tower": "法术塔",
    "Monolith": "巨石碑",
    "O.T.T.O's Outpost": "奥托前哨站",
    "Multi-Gear Tower": "复合改装塔",
    "Healing Hut": "治疗小屋",
    "Sour Elixir Cauldron": "酸爽圣水釜",
    "Multi-Archer Tower": "多管箭塔",
    "Ricochet Cannon": "弹射加农炮",
    "Revenge Tower": "复仇之塔",
    "Firespitter": "烈焰喷射器",
    "Helper Hut": "帮手小屋",
    "Crafting Station": "工匠制作站",
    "Super Wizard Tower": "超级法师塔",
    "Guardian Shrine": "守护者圣坛",
    "Squad Barracks": "小队训练营",
    "Spiky Tower": "尖刺之塔",
    "Firecracker Tower": "爆竹之塔",
    "Bomb": "隐形炸弹",
    "Spring Trap": "隐形弹簧",
    "Giant Bomb": "巨型炸弹",
    "Air Bomb": "空中炸弹",
    "Seeking Air Mine": "搜空地雷",
    "Skeleton Trap": "骷髅陷阱",
    "Tornado Trap": "飓风陷阱",
    "Giga Bomb": "终极炸弹",
    "Mine": "地雷",
    "Mega Mine": "巨型地雷",
    "Push Trap": "弹射陷阱",
}

UNITS_ZH: dict[str, str] = {
    "Barbarian": "野蛮人",
    "Archer": "弓箭手",
    "Goblin": "哥布林",
    "Giant": "巨人",
    "Wall Breaker": "炸弹人",
    "Balloon": "气球兵",
    "Wizard": "法师",
    "Healer": "天使",
    "Dragon": "飞龙",
    "P.E.K.K.A": "皮卡超人",
    "Minion": "亡灵",
    "Hog Rider": "野猪骑士",
    "Valkyrie": "瓦基丽武神",
    "Golem": "戈仑石人",
    "Witch": "女巫",
    "Lava Hound": "熔岩猎犬",
    "Bowler": "巨石投手",
    "Baby Dragon": "飞龙宝宝",
    "Miner": "掘地矿工",
    "Electro Dragon": "雷电飞龙",
    "Yeti": "大雪怪",
    "Dragon Rider": "龙骑士",
    "Electro Titan": "雷霆泰坦",
    "Root Rider": "根须骑士",
    "Thrower": "投矛手",
    "Ice Golem": "戈仑冰人",
    "Headhunter": "英雄猎手",
    "Apprentice Warden": "守护者学徒",
    "Druid": "德鲁伊",
    "Furnace": "烈焰熔炉",
    "Ruin Witch": "废墟女巫",
    "Meteor Golem": "陨石戈仑",
    "Super Barbarian": "超级野蛮人",
    "Super Archer": "超级弓箭手",
    "Super Wall Breaker": "超级炸弹人",
    "Super Giant": "超级巨人",
    "Sneaky Goblin": "隐秘哥布林",
    "Super Miner": "超级矿工",
    "Rocket Balloon": "火箭气球兵",
    "Inferno Dragon": "地狱飞龙",
    "Super Valkyrie": "超级武神",
    "Super Witch": "超级女巫",
    "Ice Hound": "寒冰猎犬",
    "Super Bowler": "超级蓝胖",
    "Super Dragon": "超级飞龙",
    "Super Wizard": "超级法师",
    "Super Minion": "超级亡灵",
    "Super Hog Rider": "超级野猪骑士",
    "Super Yeti": "超级大雪怪",
    "Raged Barbarian": "狂暴野蛮人",
    "Sneaky Archer": "隐秘弓箭手",
    "Beta Minion": "异变亡灵",
    "Boxer Giant": "巨人拳击手",
    "Bomber": "炸弹兵",
    "Power P.E.K.K.A": "雷霆皮卡",
    "Cannon Cart": "加农炮战车",
    "Drop Ship": "骷髅气球",
    "Night Witch": "暗夜女巫",
    "Hog Glider": "野猪飞骑",
    "Electrofire Wizard": "电火法师",
    "Wall Wrecker": "攻城战车",
    "Battle Blimp": "攻城飞艇",
    "Stone Slammer": "攻城气球",
    "Siege Barracks": "攻城训练营",
    "Log Launcher": "攻城滚木车",
    "Flame Flinger": "攻城烈焰车",
    "Battle Drill": "攻城钻机",
    "Troop Launcher": "部队发射器",
    "Sky Wagon": "浮空战车",
    "Elephant Rider": "战象骑士",
    "Yeti Undertaker": "雪怪送葬者",
    "Totem Thrower": "图腾投掷手",
    "Barch Squad": "屌丝小队",
    "Giant Wizard Squad": "胖法小队",
    "Wall Breaker Squad": "炸弹小队",
    "Minion Squad": "亡灵小队",
    "Balloon Squad": "气球小队",
    "Golem Witch Squad": "石巫小队",
    "Hog Rider Squad": "野猪小队",
    "Miner Squad": "矿工小队",
    "Healer Squad": "天使小队",
    "P.E.K.K.A Titan Squad": "皮卡泰坦小队",
    "Dragons Squad": "飞龙小队",
    "Baby Dragon Squad": "龙宝小队",
}

SPELLS_HEROES_EQUIP_ZH: dict[str, str] = {
    "Lightning Spell": "雷电法术",
    "Healing Spell": "疗伤法术",
    "Rage Spell": "狂暴法术",
    "Jump Spell": "弹跳法术",
    "Freeze Spell": "冰冻法术",
    "Clone Spell": "镜像法术",
    "Invisibility Spell": "隐形法术",
    "Recall Spell": "召回法术",
    "Revive Spell": "复活法术",
    "Poison Spell": "毒药法术",
    "Earthquake Spell": "地震法术",
    "Haste Spell": "急速法术",
    "Skeleton Spell": "骷髅法术",
    "Bat Spell": "蝙蝠法术",
    "Overgrowth Spell": "蔓生法术",
    "Ice Block Spell": "冰块法术",
    "Totem Spell": "图腾法术",
    "Angry Spell": "狂怒法术",
    "Heroic Spell": "英雄法术",
    "Santa's Surprise": "圣诞奇袭",
    "Bag of Frostmites": "霜怪礼袋",
    "Barbarian King": "野蛮人之王",
    "Archer Queen": "弓箭女皇",
    "Grand Warden": "大守护者",
    "Royal Champion": "飞盾战神",
    "Minion Prince": "亡灵王子",
    "Dragon Duke": "龙公爵",
    "Battle Machine": "战争机器",
    "Battle Copter": "战斗直升机",
    "L.A.S.S.I": "莱希",
    "Mighty Yak": "大牦",
    "Electro Owl": "闪枭",
    "Unicorn": "独角兽",
    "Phoenix": "凤凰",
    "Poison Lizard": "剧毒蜥蜴",
    "Diggy": "挖地鼠",
    "Frosty": "冰霜怪",
    "Spirit Fox": "灵狐",
    "Angry Jelly": "愤怒水母",
    "Sneezy": "喷嚏怪",
    "Greedy Raven": "贪财乌鸦",
    "Barbarian Puppet": "野蛮人玩偶",
    "Rage Vial": "狂暴药瓶",
    "Archer Puppet": "弓箭手玩偶",
    "Invisibility Vial": "隐形药瓶",
    "Eternal Tome": "永恒书",
    "Life Gem": "生命宝石",
    "Seeking Shield": "飞盾",
    "Royal Gem": "皇家宝石",
    "Earthquake Boots": "地震战靴",
    "Hog Rider Puppet": "野猪骑士玩偶",
    "Giant Gauntlet": "巨型手套",
    "Vampstache": "吸血胡须",
    "Haste Vial": "急速药瓶",
    "Rocket Spear": "火箭长矛",
    "Spiky Ball": "尖刺足球",
    "Frozen Arrow": "冰冻之箭",
    "Monolith Arrow": "巨石之箭",
    "Giant Arrow": "穿云箭",
    "Heroic Torch": "英雄火炬",
    "Healer Puppet": "天使玩偶",
    "Fireball": "大火球",
    "Rage Gem": "狂暴宝石",
    "Snake Bracelet": "灵蛇手镯",
    "Healing Tome": "治疗书",
    "Dark Crown": "暗黑王冠",
    "Magic Mirror": "魔镜",
    "Electro Boots": "雷电战靴",
    "Lavaloon Puppet": "熔岩气球玩偶",
    "Henchmen Puppet": "喽啰玩偶",
    "Dark Orb": "暗黑法球",
    "Metal Pants": "金属战裤",
    "Noble Iron": "高贵铁拳",
    "Action Figure": "手办模型",
    "Meteor Staff": "陨石法杖",
    "Frost Flake": "寒霜雪花",
    "Stick Horse": "木马棍",
    "Fire Heart": "炽炎之心",
    "Rocket Backpack": "火箭背包",
    "Stun Blaster": "眩晕冲击波",
    "Flame Blower": "烈焰喷吐器",
    "Electro Fangs": "雷电尖牙",
    "Revenge Deck": "复仇卡组",
    "Portal Pendant": "传送挂坠",
    "Ice Wizard": "寒冰法师",
    "Battle Ram": "攻城槌",
    "Royal Ghost": "皇家幽灵",
    "Pumpkin Barbarian": "南瓜野蛮人",
    "Giant Skeleton": "巨人骷髅",
    "Skeleton Barrel": "骷髅气球桶",
    "Party Wizard": "派对法师",
    "Ram Rider": "蛮羊骑士",
    "Barcher": "蛮弓组合",
    "Witch Golem": "石巫巨魔",
    "Hog Wizard": "野猪法师",
    "Lavaloon": "熔岩气球",
    "C.O.O.K.I.E": "曲奇皮卡",
    "Firecracker": "烟花炮手",
    "Azure Dragon": "青龙",
    "Barbarian Kicker": "足球野蛮人",
    "Giant Thrower": "巨人投球手",
    "Broom Witch": "扫帚女巫",
    "Ice Minion": "寒冰亡灵",
    "Debt Collector": "收债哥布林",
    "Snake Barrel": "灵蛇桶",
    "Giant Giant": "巨型巨人",
    "K.A.N.E": "凯恩",
    "The Disarmer": "缴械者",
    "YEETer": "抛投猛男",
    "M.E.C.H.A": "M.E.C.H.A 机甲",
    "Rune of Gold": "金币符石",
    "Rune of Elixir": "圣水符石",
    "Rune of Dark Elixir": "暗黑重油符石",
    "Rune of Builder Gold": "建筑大师金币符石",
    "Rune of Builder Elixir": "建筑大师圣水符石",
    "Book of Building": "建筑之书",
    "Book of Fighting": "战斗之书",
    "Book of Heroes": "英雄之书",
    "Book of Spells": "法术之书",
    "Book of Everything": "万能之书",
    "Hammer of Building": "建筑之锤",
    "Hammer of Fighting": "战斗之锤",
    "Hammer of Heroes": "英雄之锤",
    "Hammer of Spells": "法术之锤",
    "Builder Potion": "建筑工人药水",
    "Clock Tower Potion": "时光钟楼药水",
    "Hero Potion": "英雄药水",
    "Pet Potion": "战宠药水",
    "Power Potion": "力量药水",
    "Research Potion": "研究药水",
    "Resource Potion": "资源药水",
    "Super Potion": "超级药水",
    "Training Potion": "训练药水",
    "Builder Bite": "建筑工人点心",
    "Study Soup": "学习浓汤",
    "Mighty Morsel": "强力零食",
    "Training Treat": "训练零食",
    "Clan Castle Cake": "部落城堡蛋糕",
    "Star Bonus Snack": "胜利之星零食",
    "Shiny Ore": "闪亮矿石",
    "Glowy Ore": "璀璨矿石",
    "Starry Ore": "星辉矿石",
    "Star Jar": "星辰罐",
    "Raid Medals": "突袭奖章",
    "Small Root": "小树根",
    "Large Root": "大树根",
    "Root": "树根",
    "Small Tree": "小树",
    "Big Tree": "大树",
    "Tree": "树木",
    "Grove": "树丛",
    "Trunk": "树干",
    "Stump": "树桩",
    "Pond": "水塘",
    "Overgrown Pond": "杂草水塘",
    "Stone": "石头",
    "Bush": "灌木",
    "Mushroom": "蘑菇",
    "Gem Box": "宝石箱",
}

CHALLENGES_ZH: dict[str, str] = {
    "star collector": "星星收集者",
    "gold grab": "掠夺金币",
    "elixir embezzlement": "圣水大盗",
    "heavy lifting": "暗黑重油掠夺",
    "dark elixir challenge": "暗黑重油挑战",
    "dark elixir heist": "暗黑重油劫案",
    "gold challenge": "金币挑战",
    "elixir challenge": "圣水挑战",
    "speedy stars": "极速摘星",
    "sudden stars": "突袭摘星",
    "builder battle destructor": "夜世界摧毁者",
    "crushing the crushers": "粉碎撼地巨石",
    "bombs away": "炸弹奇袭",
    "fire all barrels": "炮火全开",
    "unguarding the posts": "摧毁守卫岗哨",
    "breaking glass": "击碎防御",
    "building breakdown": "拆迁专家",
    "elixir pump elimination": "摧毁圣水收集器",
    "hero level hunter": "英雄等级猎手",
    "king level hunter": "蛮王等级猎手",
    "queen level hunter": "女皇等级猎手",
    "warden level hunter": "永王等级猎手",
    "champion level hunter": "闰土等级猎手",
    "prince level hunter": "亡灵王子等级猎手",
    "bad weather day": "恶劣天气",
    "building boom boom": "建筑大爆破",
    "builder hall blow up": "爆破夜世界大本营",
    "healing hut havoc": "破坏治疗小屋",
    "destroy tesla towers": "摧毁电磁塔",
    "destroy bomb towers": "摧毁炸弹塔",
    "destroy inferno towers": "摧毁地狱之塔",
    "mortar mauling": "摧毁迫击炮",
    "gold storage raid": "摧毁储金罐",
    "gold mine mayhem": "摧毁金矿",
    "dark elixir plumbers": "摧毁重油钻井",
    "destroy air sweepers": "摧毁空气炮",
    "builder basher": "摧毁建筑工人小屋",
    "lord of destruction": "毁灭之王",
    "elixir storage raid": "摧毁圣水瓶",
    "destroy air defenses": "摧毁防空火箭",
    "destroy x bows": "摧毁X连弩",
    "dark spell factory sabotage": "摧毁暗黑法术工厂",
    "spell factory sabotage": "摧毁法术工厂",
    "anger management": "怒气管理",
    "getting over it": "翻山越岭",
    "lava is love": "熔岩之爱",
    "rocking along": "巨石滚滚",
    "icy onslaught": "寒冰猛攻",
    "battle blimp boogie": "飞艇舞步",
    "queen supreme": "女皇至尊",
    "reigning champion": "卫冕战神",
}

ENTITY_ZH: dict[str, str] = {
    **GROUPS_ZH,
    **BUILDINGS_ZH,
    **UNITS_ZH,
    **SPELLS_HEROES_EQUIP_ZH,
}

_COUNT_UNIT = re.compile(r"^(\d+)\s+(.+)$")
_WEEKDAYS = {"Mon": "周一", "Tue": "周二", "Wed": "周三", "Thu": "周四", "Fri": "周五", "Sat": "周六", "Sun": "周日"}
_MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
           "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}
_EMU_ZH = {"MuMu Player": "MuMu 模拟器", "LDPlayer": "雷电模拟器", "BlueStacks": "蓝叠模拟器", "the emulator": "模拟器"}


def zh_emulator(name: str) -> str:
    return _EMU_ZH.get(name, name)


def zh_challenge(name: str) -> str:
    s = name.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        hit = CHALLENGES_ZH.get(s[1:-1].strip().lower())
        return f"「{hit}」" if hit else name
    return CHALLENGES_ZH.get(s.lower(), name)


def zh_date(text: str) -> str:
    """Convert short English weekday/month stamps (e.g. 'Sat 19 Dec, 14:30') to Chinese."""
    if not text:
        return text
    if text in _WEEKDAYS:
        return _WEEKDAYS[text]
    out = re.sub(
        r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(?:, (\d{2}:\d{2}(?::\d{2})?))?\b",
        lambda m: f"{_MONTHS[m.group(3)]}月{int(m.group(2))}日（{_WEEKDAYS[m.group(1)]}）"
                  + (f" {m.group(4)}" if m.group(4) else ""),
        text,
    )
    out = re.sub(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2}),? (\d{2}:\d{2})\b",
        lambda m: f"{_MONTHS[m.group(1)]}月{int(m.group(2))}日 {m.group(3)}",
        out,
    )
    out = re.sub(
        r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{2}:\d{2})\b",
        lambda m: f"{_MONTHS[m.group(2)]}月{int(m.group(1))}日 {m.group(3)}",
        out,
    )
    out = re.sub(
        r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{2}:\d{2})\b",
        lambda m: f"{_WEEKDAYS[m.group(1)]} {m.group(2)}",
        out,
    )
    return out


def zh_duration(text: str) -> str:
    """Convert '2d 4h', '3h 3m', '12m', 'under a minute' to Chinese."""
    s = text.strip()
    if s == "under a minute":
        return "不足 1 分钟"
    m = re.fullmatch(r"(\d+)d\s+(\d+)h", s)
    if m:
        return f"{m.group(1)}天{m.group(2)}小时"
    m = re.fullmatch(r"(\d+)h\s+(\d+)m", s)
    if m:
        return f"{m.group(1)}小时{m.group(2)}分"
    m = re.fullmatch(r"(\d+)m", s)
    if m:
        return f"{m.group(1)}分钟"
    m = re.fullmatch(r"(\d+)s", s)
    if m:
        return f"{m.group(1)}秒"
    return text


def _singular_entity(name: str) -> str:
    if name in ENTITY_ZH:
        return ENTITY_ZH[name]
    if name.endswith("ies") and (name[:-3] + "y") in ENTITY_ZH:
        return ENTITY_ZH[name[:-3] + "y"]
    if name.endswith("es") and name[:-2] in ENTITY_ZH:
        return ENTITY_ZH[name[:-2]]
    if name.endswith("s") and name[:-1] in ENTITY_ZH:
        return ENTITY_ZH[name[:-1]]
    return ""


def zh_entity(name: str) -> str:
    """Translate a Clash entity name, counted entry, numbered entry, or comma list."""
    if not name:
        return name
    s = name.strip()
    direct = ENTITY_ZH.get(s)
    if direct:
        return direct
    if s.endswith(" research"):
        base = s[:-9]
        if base in ENTITY_ZH:
            return f"{ENTITY_ZH[base]}研究"
    m_num = re.fullmatch(r"(\d+)\.\s+(.+)", s)
    if m_num:
        inner = zh_entity(m_num.group(2))
        if inner != m_num.group(2):
            return f"{m_num.group(1)}. {inner}"
    m_cap = re.fullmatch(r"(.+?)\s*\((\d+) at most\)", s)
    if m_cap:
        base = zh_entity(m_cap.group(1))
        return f"{base}（最多 {m_cap.group(2)} 个）"
    m_x = re.fullmatch(r"(.+?)\s*×(\d+)", s)
    if m_x:
        base = zh_entity(m_x.group(1))
        if base != m_x.group(1):
            return f"{base} ×{m_x.group(2)}"
    m_arrow = re.fullmatch(r"(.+?)\s+(\d+)\s*→\s*(\d+)", s)
    if m_arrow:
        base = zh_entity(m_arrow.group(1))
        if base != m_arrow.group(1):
            return f"{base} {m_arrow.group(2)}→{m_arrow.group(3)} 级"
    m_to = re.fullmatch(r"(.+?)\s*→\s*(\d+)", s)
    if m_to:
        base = zh_entity(m_to.group(1))
        if base != m_to.group(1):
            return f"{base} → {m_to.group(2)} 级"
    m_cnt = _COUNT_UNIT.match(s)
    if m_cnt:
        found = _singular_entity(m_cnt.group(2))
        if found:
            return f"{m_cnt.group(1)} {found}"
    tail = ""
    body = s
    m_gone = re.search(r"\s*\((\d+) with nothing left\)$", body)
    if m_gone:
        tail = f"（其中 {m_gone.group(1)} 项无可升级）" + tail
        body = body[:m_gone.start()]
    m_more = re.search(r"\s+and (\d+) more$", body)
    if m_more:
        tail = f" 及另外 {m_more.group(1)} 项" + tail
        body = body[:m_more.start()]
    if ", " in body or tail:
        parts = [p.strip() for p in body.split(",")]
        mapped = [zh_entity(p) if p != s else p for p in parts]
        if tail or any(a != b for a, b in zip(parts, mapped)):
            return "、".join(mapped) + tail
    return name


def zh_dynamic(text: str) -> str:
    """Translate dynamic UI fragments (durations, busy notes, levels, dates, lists)."""
    if not text:
        return text
    s = text.strip()
    dur = zh_duration(s)
    if dur != s:
        return dur
    m = re.fullmatch(r"(?:(\d+/\d+),\s*)?done by now", s)
    if m:
        return f"{m.group(1)}，现应已完工" if m.group(1) else "现应已完工"
    m = re.fullmatch(r"(?:(\d+/\d+),\s*)?(\d+d \d+h|\d+h \d+m|\d+m|under a minute) left", s)
    if m:
        left_zh = zh_duration(m.group(2))
        return f"{m.group(1)}，剩余 {left_zh}" if m.group(1) else f"剩余 {left_zh}"
    m = re.fullmatch(r"Done by now: (upgrading|researching) when the village data was read", s)
    if m:
        act = "研究" if m.group(1) == "researching" else "升级"
        return f"现应已完工：上次读取村庄数据时正在{act}"
    m = re.fullmatch(r"(?:(\d+) of (\d+) )?(upgrading|researching|Upgrading|Researching): the first done (.+?) \(by the village data, read once a day\)", s)
    if m:
        act = "研究" if m.group(3).lower() == "researching" else "升级"
        head = f"共 {m.group(2)} 个中有 {m.group(1)} 个正在{act}" if m.group(1) else f"正在{act}"
        return f"{head}：预计首个于 {zh_date(m.group(4))} 完工（按每日一次读取的村庄数据推算）"
    m = re.fullmatch(r"(\d+)/(\d+) busy", s)
    if m:
        return f"{m.group(1)}/{m.group(2)} 忙碌"
    m = re.fullmatch(r"(\d+) free", s)
    if m:
        return f"{m.group(1)} 名空闲"
    if s == "All free":
        return "全部空闲"
    m = re.fullmatch(r"level (\d+)", s, re.I)
    if m:
        return f"{m.group(1)} 级"
    if "at level " in s:
        out = re.sub(r"(\d+) at level (\d+)", r"\1 个 \2 级", s, flags=re.I)
        if out != s:
            return out.replace(", ", "，")
    m = re.fullmatch(r"(MuMu Player|LDPlayer|BlueStacks): a copy of (.+?) \(instance (\d+)\)", s)
    if m:
        return f"{_EMU_ZH.get(m.group(1), m.group(1))}：{m.group(2)} 的多开副本（实例 {m.group(3)}）"
    m = re.fullmatch(r"(.+?) \(since (.+?)\)", s)
    if m:
        return f"{m.group(1)}（登录于 {zh_date(m.group(2))}）"
    m = re.fullmatch(r"(\d+)\s+\(yours\)", s)
    if m:
        return f"{m.group(1)} 本（当前）"
    m = re.fullmatch(r"(\d{1,2} [A-Z][a-z]{2} \d{2}:\d{2}) · (\d+) settings?", s)
    if m:
        return f"{zh_date(m.group(1))} · {m.group(2)} 项设置"
    m = re.fullmatch(r"Today: (\d+)", s)
    if m:
        return f"今日：{m.group(1)} 场"
    m = re.fullmatch(r"Today in total: (.+)", s)
    if m:
        return f"今日总计：{m.group(1)}"
    m = re.fullmatch(r"Today ([0-9.,]+[kMB]?)", s)
    if m:
        return f"今日 {m.group(1)}"
    m = re.fullmatch(r"Offered (.+?) gold · (.+?) elixir · (.+?) dark(?:  ·  took (\d+%))?", s)
    if m:
        tail = f"  ·  抢走 {m.group(4)}" if m.group(4) else ""
        return f"可掠夺 {m.group(1)} 金币 · {m.group(2)} 圣水 · {m.group(3)} 黑油{tail}"
    m = re.fullmatch(r"Gained gold (.+?) · elixir (.+?) · dark (.+)", s)
    if m:
        return f"实得 金币 {m.group(1)} · 圣水 {m.group(2)} · 黑油 {m.group(3)}"
    m = re.fullmatch(r"(.+?)  · required", s)
    if m:
        return f"{m.group(1)} · 必需"
    m = re.fullmatch(r"waiting for farm (\d+)", s, re.I)
    if m:
        return f"等待实例 {m.group(1)}"
    m = re.fullmatch(r"Farm (\d+)", s)
    if m:
        return f"实例 {m.group(1)}"
    m = re.fullmatch(r"TH (\d+)", s)
    if m:
        return f"{m.group(1)} 本"
    m = re.fullmatch(r"(\d+) of (\d+)", s)
    if m:
        return f"{m.group(1)} / {m.group(2)}"
    m = re.fullmatch(r"Stopped at (\d\d:\d\d) after (\d+) attacks?\. (.+)", s)
    if m:
        from farmbot import i18n

        return f"已于 {m.group(1)} 停止（共完成 {m.group(2)} 场进攻）。{i18n.tr(m.group(3))}"
    m = re.fullmatch(r"(\d+) pictures?", s)
    if m:
        return f"{m.group(1)} 张图片"
    m = re.fullmatch(r"(\d+) instances?", s)
    if m:
        return f"{m.group(1)} 个实例"
    m = re.fullmatch(r"(.+?) · not a farm yet: switch it on to farm with it", s)
    if m:
        return f"{zh_emulator(m.group(1))} · 尚未设为挂机实例：开启右侧开关即可用来挂机"
    m = re.fullmatch(r"(.+?) · its connection port is farm (\d+)'s instance's: the two can't farm at the same time", s)
    if m:
        return f"{zh_emulator(m.group(1))} · 其连接端口与实例 {m.group(2)} 冲突：两者不能同时挂机"
    m = re.fullmatch(r"(.+?) · its account is found when it (?:runs|first plays)", s)
    if m:
        return f"{zh_emulator(m.group(1))} · 首次挂机时自动识别绑定账号"
    if s in ("s", "sec"):
        return "秒"
    if s == "min":
        return "分钟"
    if s == "h":
        return "小时"
    if s in ("base", "bases"):
        return "个阵型"
    if s in ("attack", "attacks"):
        return "场进攻"
    if s in ("day", "days"):
        return "天"
    if s in ("round", "rounds"):
        return "轮"
    if s.startswith("Blocked: ") or s.startswith("Nothing is blocked."):
        parts = s
        rep = (
            ("Nothing is blocked.", "尚未遮挡任何隐私区域。"),
            ("Blocked: ", "已自动打码："),
            ("the name and clan at the top left", "左上角玩家名与部落名"),
            ("the war's clan and player names", "部落战双方部落与玩家名"),
            ("clan chat", "部落聊天记录"),
            ("the Clan Castle", "部落城堡标识"),
            ("The Clan Castle wasn't found: if it shows, drag a box over it before sharing.",
             "未自动识别到部落城堡：如画面中露出，分享前请手动拖框遮挡。"),
            ("You took the box off ", "你移除了以下区域的遮挡框："),
            (": it will show.", "（分享时将会露出）。"),
        )
        for old, new in rep:
            parts = parts.replace(old, new)
        parts = re.sub(r"(\d+) areas? you added", r"你手动添加的 \1 处区域", parts)
        parts = parts.replace(" and ", "、").replace(", ", "、").replace("。", "。").replace(". ", " ")
        if parts.endswith("."):
            parts = parts[:-1] + "。"
        return parts
    ent = zh_entity(s)
    if ent != s:
        return ent
    dated = zh_date(s)
    if dated != s:
        return dated
    return text

