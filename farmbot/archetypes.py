"""Built-in Home Village attack archetypes for YunCOC.

Every archetype configures a canonical set of ``AttackConfig`` tactical fields
(``BASELINE`` / ``MANAGED_KEYS``) so switching between archetypes always clears
mutually exclusive flags (such as ``dark_run``, ``league_bonus``,
``zap_air_defenses``, or ``hero_walk``) while preserving device calibration
(``deploy_lines``, ``sides``), timing speeds, hero ability timers, ``recipe``,
and all non-``[attack]`` settings.

UI copy is served from this module (outside ``packaging/locales.py:SOURCES``)
so ``locales/en.json`` stays 100% aligned with upstream ``BilinP/COCFARM``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping

from farmbot.config import AttackConfig, _merge

AIR, HERO_PUSH, GROUND_SPELL, FARM_SPECIAL = "air", "hero_push", "ground_spell", "farm_special"

# Canonical baseline of tactical AttackConfig fields managed by every archetype.
# Switching from any archetype to another resets every key here deterministically.
BASELINE: dict[str, Any] = {
    "placement": "spread",
    "pair_sides": False,
    "waves": 1,
    "use_siege": False,
    "super_troops": False,
    "hero_walk": "off",
    "walk_time": 60.0,
    "walk_invisibility_health": 0.95,
    "walk_spear_early": True,
    "zap_air_defenses": False,
    "lightning_target": "auto",
    "dark_run": False,
    "dark_lightning": 3,
    "dark_leave": False,
    "league_bonus": False,
    "league_bonus_damage": 0.7,
    "spells": "auto",
    "spell_placement": "spread",
    "spell_spot": "random",
    "unit_roles": True,
    "quake_aim": "spots",
    "quakes_per_spot": 4,
    "funnel": "off",
    "push_lead": "quakes",
    "rage_ahead": False,
    "spells_follow": False,
    "warden_mode": "auto",
    "totem_timing": "after",
    "end_when_no_loot": True,
    "end_at_loot_share": 0.9,
    "stay_for_star": False,
}

MANAGED_KEYS: tuple[str, ...] = tuple(BASELINE)


@dataclass(frozen=True)
class Archetype:
    id: str
    category: str
    icon: str
    levels: range
    name_zh: str
    name_en: str
    army_zh: str
    army_en: str
    how_zh: str
    how_en: str
    overrides: Mapping[str, Any]

    def th_label(self) -> str:
        return f"TH{self.levels.start}-{self.levels.stop - 1}"


ARCHETYPES: tuple[Archetype, ...] = (
    # --------------------------------------------------------- Air (6)
    Archetype(
        id="zap_dragons", category=AIR, icon="⚡", levels=range(7, 20),
        name_zh="闪龙（雷电法术飞龙）", name_en="Zap Dragons",
        army_zh="飞龙 + 气球（可配飞艇/攻城气球）；满带雷电法术（可搭 1 地震/狂暴）",
        army_en="Dragons + Balloons; Lightning Spells (optional Rage / Earthquake).",
        how_zh="开局逐座雷电劈防空（剩余雷电自动续劈下一防空），大守护者切空中模式，飞龙按阵型压进，保底拿星。",
        how_en="Zaps Air Defenses first (spending leftover Lightnings on the next AD), sets Warden to air, pushes dragons by base layout.",
        overrides={
            "zap_air_defenses": True, "lightning_target": "auto", "warden_mode": "air",
            "placement": "layout", "waves": 1, "spells": "auto", "spell_placement": "spread",
            "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="edrag_spam", category=AIR, icon="🐉", levels=range(11, 20),
        name_zh="雷电飞龙一字划（电龙）", name_en="Electro Dragon Spam",
        army_zh="雷电飞龙（电龙）+ 气球；狂暴 + 冰冻（可搭攻城气球）",
        army_en="Electro Dragons + Balloons; Rage and Freeze Spells.",
        how_zh="从最宽对角双边（pair_sides）一字排开下电龙气球，大守护者自动空中跟随，狂暴冰冻按角色自动铺开。",
        how_en="Deploys across the widest opposite pair of sides with Warden on air, auto Rage/Freeze by spell roles.",
        overrides={
            "warden_mode": "air", "placement": "spread", "pair_sides": True, "waves": 1,
            "spells": "auto", "spell_placement": "spread", "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="queen_walk_edrag", category=AIR, icon="👸", levels=range(11, 20),
        name_zh="天女雷电飞龙（电龙）", name_en="Queen Walk Electro Dragons",
        army_zh="弓箭女皇 + 4-5 天使 + 雷电飞龙 + 气球；狂暴 + 冰冻 + 隐身",
        army_en="Archer Queen + 4-5 Healers + Electro Dragons + Balloons; Rage, Freeze, Invisibility.",
        how_zh="女王带天使先手清边（掉血自动隐身保命），大守护者切空中模式，雷电飞龙从清边侧跟推且狂暴冰冻随行。",
        how_en="Queen + Healers clear one flank (auto Invisibility on low HP), then Electro Dragons & air Warden push with following spells.",
        overrides={
            "hero_walk": "queen", "walk_time": 60.0, "walk_invisibility_health": 0.95,
            "warden_mode": "air", "placement": "layout", "waves": 1, "spells": "auto",
            "spells_follow": True, "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="queen_walk_zap_dragons", category=AIR, icon="⚡", levels=range(10, 20),
        name_zh="天女闪龙（天女+雷电+飞龙/雷龙）", name_en="Queen Walk Zap Dragons",
        army_zh="弓箭女皇 + 4-5 天使 + 飞龙/雷电飞龙 + 气球；雷电法术 + 隐身/狂暴",
        army_en="Archer Queen + 4-5 Healers + Dragons/E-Drags + Balloons; Lightning, Invisibility/Rage.",
        how_zh="先雷电逐座劈防空，再下女王+天使前戏清边（掉血给隐身），随后大守护者空中率飞龙/雷龙从清边侧推平。",
        how_en="Zaps Air Defenses first, opens with Queen + Healers walk, then air Warden and dragons follow with spells.",
        overrides={
            "zap_air_defenses": True, "lightning_target": "auto",
            "hero_walk": "queen", "walk_time": 60.0, "walk_invisibility_health": 0.95,
            "warden_mode": "air", "placement": "layout", "waves": 1, "spells": "auto",
            "spells_follow": True, "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="drag_bat", category=AIR, icon="🦇", levels=range(10, 20),
        name_zh="龙球蝙蝠 / 冰冻蝙蝠空军", name_en="Dragons & Bats",
        army_zh="飞龙/雷龙 + 气球；蝙蝠法术 + 冰冻 + 狂暴",
        army_en="Dragons + Balloons; Bat, Freeze, and Rage Spells.",
        how_zh="大守护者切空中模式，飞龙主力按阵型吸收火力，法术集中随机落点配合蝙蝠与冰冻收割后排。",
        how_en="Air Warden + dragons absorb fire by base layout while concentrated spells drop around core/mid spots.",
        overrides={
            "warden_mode": "air", "placement": "layout", "waves": 1, "spells": "auto",
            "spell_placement": "together", "spell_spot": "random", "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="champion_dragons", category=AIR, icon="🛡️", levels=range(15, 20),
        name_zh="闰土飞龙 / 龙骑空军", name_en="Champion Charge Dragons",
        army_zh="飞盾战神（配火箭长矛）+ 飞龙/龙骑 + 气球；隐身 + 狂暴 + 冰冻",
        army_en="Royal Champion (Rocket Spear) + Dragons/Dragon Riders + Balloons; Invisibility, Rage, Freeze.",
        how_zh="飞盾战神先手开长矛清一侧防空（残血隐身），随后大守护者空中率龙群从清边侧跟进，法术沿路线跟随。",
        how_en="Royal Champion fires Rocket Spear early to clear one flank, then air Warden and dragons follow with spells.",
        overrides={
            "hero_walk": "champion", "walk_spear_early": True, "walk_time": 45.0,
            "walk_invisibility_health": 0.95, "warden_mode": "air", "placement": "layout",
            "waves": 1, "spells": "auto", "spells_follow": True, "use_siege": True, "stay_for_star": True,
        },
    ),
    # --------------------------------------------------------- Hero Walk & High-TH Push (4)
    Archetype(
        id="queen_walk_yeti", category=HERO_PUSH, icon="👸", levels=range(12, 20),
        name_zh="天女雪怪 / 矿猪推进", name_en="Queen Walk & Yetis / Hybrid",
        army_zh="弓箭女皇 + 4-5 天使 + 雪怪/超雪怪/矿猪 + 少量法师；4 地震 + 隐身 + 狂暴/治疗",
        army_en="Archer Queen + 4-5 Healers + Yetis/Super Yetis/Hybrid; 4 Earthquakes, Invisibility, Rage/Heal.",
        how_zh="女王带天使先清边（掉血自动隐身），四地震开中路城墙，地面大部队按坦克→主力→远程顺清边侧压进。",
        how_en="Queen + Healers walk one flank, 4 Earthquakes open the path, ground army follows with roles and spells.",
        overrides={
            "hero_walk": "queen", "walk_time": 60.0, "walk_invisibility_health": 0.95,
            "warden_mode": "ground", "placement": "layout", "waves": 1, "spells": "auto",
            "quake_aim": "path", "quakes_per_spot": 4, "spells_follow": True,
            "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="champion_charge", category=HERO_PUSH, icon="⚔️", levels=range(15, 20),
        name_zh="闰土冲锋根骑 / 雪怪", name_en="Champion Charge Root Riders & Yetis",
        army_zh="飞盾战神（火箭长矛）+ 根蔓骑士/超雪怪/皮卡泰坦小队；4 地震 + 隐身 + 狂暴 + 冰冻",
        army_en="Royal Champion (Rocket Spear) + Root Riders/Super Yetis; 4 Earthquakes, Invisibility, Rage, Freeze.",
        how_zh="飞盾战神开局先手开技能清一角，四地震破墙开路，地面咏王率根骑/雪怪主力跟推，法术随行覆盖核心。",
        how_en="Royal Champion opens early with Rocket Spear, 4 Earthquakes breach walls, ground army and spells push core.",
        overrides={
            "hero_walk": "champion", "walk_spear_early": True, "walk_time": 45.0,
            "walk_invisibility_health": 0.95, "warden_mode": "ground", "placement": "layout",
            "waves": 1, "spells": "auto", "quake_aim": "path", "quakes_per_spot": 4,
            "spells_follow": True, "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="quake_valkyrie", category=HERO_PUSH, icon="🔥", levels=range(8, 20),
        name_zh="地震女武神平推", name_en="Earthquake Valkyries Push",
        army_zh="大量瓦基丽武神 + 少量巨人/法师清边；4 地震 + 狂暴 + 治疗",
        army_en="Mass Valkyries + funnel troops; 4 Earthquakes, Rage, and Heal Spells.",
        how_zh="四地震先轰开城墙通道，边角自动下兵清边防跑偏，狂暴前置铺路（rage_ahead），武神高速旋风直冲核心。",
        how_en="4 Earthquakes open walls, troops funnel the flanks, and staggered Rage spells lead Valkyries into the core.",
        overrides={
            "warden_mode": "ground", "placement": "layout", "waves": 1, "spells": "auto",
            "quake_aim": "path", "quakes_per_spot": 4, "funnel": "troops", "push_lead": "quakes",
            "rage_ahead": True, "spells_follow": True, "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="hero_lead_ground", category=HERO_PUSH, icon="🦁", levels=range(11, 20),
        name_zh="英雄先手地面强推", name_en="Hero-Lead Ground Smash",
        army_zh="超巫 / 皮卡蓝胖 / 根骑雪怪 + 攻城器械；4 地震 + 狂暴 + 冰冻/治疗",
        army_en="Super Witches / Pekka Smash / Root Riders + Siege; 4 Earthquakes, Rage, Freeze/Heal.",
        how_zh="蛮王/女王与攻城器械先手清外围（push_lead=heroes），四地震开中路城墙，大部队与前置狂暴直捣大本。",
        how_en="Heroes and Siege clear outer buildings first, 4 Earthquakes open the path, main army and Rage smash in.",
        overrides={
            "warden_mode": "ground", "placement": "layout", "waves": 1, "spells": "auto",
            "quake_aim": "path", "quakes_per_spot": 4, "funnel": "heroes", "push_lead": "heroes",
            "rage_ahead": True, "spells_follow": True, "use_siege": True, "stay_for_star": True,
        },
    ),
    # --------------------------------------------------------- Ground & Spell Specialists (3)
    Archetype(
        id="giants_wizards", category=GROUND_SPELL, icon="🪓", levels=range(3, 11),
        name_zh="胖法 / 炸弹人经典地面", name_en="Giants, Wall Breakers & Wizards",
        army_zh="巨人 + 少量炸弹人 + 法师 + 弓箭手；治疗 + 狂暴",
        army_en="Giants + Wall Breakers + Wizards + Archers; Heal and Rage Spells.",
        how_zh="按兵种角色两波推进：巨人扛伤在前、炸弹人分组开墙、法师弓箭后排输出，中低本稳健打鱼兼拿星。",
        how_en="Two-wave role-ordered ground push: Giants tank, Wall Breakers open walls, Wizards and Archers clean up.",
        overrides={
            "warden_mode": "ground", "placement": "layout", "waves": 2, "spells": "auto",
            "spell_placement": "spread", "quake_aim": "spots", "use_siege": False, "stay_for_star": True,
        },
    ),
    Archetype(
        id="totem_ring_push", category=GROUND_SPELL, icon="🗿", levels=range(12, 20),
        name_zh="图腾环震推进流", name_en="Totem & Ring Quake Push",
        army_zh="高血量平推主力；图腾法术 + 地震法术 + 狂暴/冰冻",
        army_en="Heavy ground/air push army; Totem Spells + Earthquake Spells + Rage/Freeze.",
        how_zh="图腾法术先手落地抗伤（totem_timing=before），环形地震沿外圈削血，大部队对角双边包夹压进。",
        how_en="Drops Totem Spells before troops to tank defenses, casts ring Earthquakes, pushes from opposite sides.",
        overrides={
            "warden_mode": "auto", "placement": "spread", "pair_sides": True, "waves": 1,
            "spells": "auto", "quake_aim": "ring", "totem_timing": "before",
            "spell_placement": "spread", "use_siege": True, "stay_for_star": True,
        },
    ),
    Archetype(
        id="zap_strongest_push", category=GROUND_SPELL, icon="🌩️", levels=range(9, 20),
        name_zh="雷电斩首强推（劈最强防御）", name_en="Zap Strongest Core Defense Push",
        army_zh="任意强推主力（飞龙/女巫/雪怪等）；雷电法术 + 狂暴/冰冻",
        army_en="Any main push army; Lightning Spells targeting the strongest core defense + Rage/Freeze.",
        how_zh="雷电自动锁定威胁最高的单座核心防御（巨石/天鹰/投石/地狱塔）定向轰炸，随后主力按阵型压进。",
        how_en="Targets the highest-threat core defense (Monolith/Eagle/Scattershot/Inferno) with Lightning, then pushes.",
        overrides={
            "zap_air_defenses": False, "lightning_target": "strongest", "warden_mode": "auto",
            "placement": "layout", "waves": 1, "spells": "auto", "spell_placement": "spread",
            "use_siege": True, "stay_for_star": True,
        },
    ),
    # --------------------------------------------------------- Farming & Resource Specialists (4)
    Archetype(
        id="sneaky_goblins", category=FARM_SPECIAL, icon="👹", levels=range(11, 20),
        name_zh="隐秘哥布林（超哥偷资源）", name_en="Sneaky Goblins Loot Run",
        army_zh="隐秘哥布林（超哥）+ 少量超炸；弹跳 + 隐身 + 急速/地震",
        army_en="Sneaky Goblins (+ optional Super Wall Breakers); Jump, Invisibility, Haste/Earthquake.",
        how_zh="自动黑油激活超级兵（绝不用宝石），两波直奔资源富集侧（placement=loot），拿到 85% 资源或无收益即撤退。",
        how_en="Auto-boosts super troops (dark elixir only), targets loot-rich edges in 2 waves, exits at 85% loot or idle.",
        overrides={
            "super_troops": True, "placement": "loot", "waves": 2, "spells": "auto",
            "quake_aim": "path", "use_siege": False, "end_when_no_loot": True,
            "end_at_loot_share": 0.85, "stay_for_star": False,
        },
    ),
    Archetype(
        id="dark_lightning", category=FARM_SPECIAL, icon="🛢️", levels=range(7, 20),
        name_zh="闪电黑油党（专刷暗黑重油）", name_en="Dark Elixir Lightning Run",
        army_zh="满带雷电法术 + 任意扫资源兵种（哥布林/黄毛弓箭/飞龙）",
        army_en="Full Lightning Spells + any farming army for the Dark Elixir Storage.",
        how_zh="启用暗黑重油专项模式：逐发雷电智能检测钻井剩余黑油避免浪费，劈完后兵种直冲黑油罐。",
        how_en="Dedicated dark elixir run: zaps Dark Elixir Drills one-by-one by reading yield, then pushes the storage.",
        overrides={
            "dark_run": True, "dark_lightning": 0, "dark_leave": False, "placement": "loot",
            "waves": 2, "spells": "auto", "use_siege": False, "end_when_no_loot": True,
            "end_at_loot_share": 0.9, "stay_for_star": False,
        },
    ),
    Archetype(
        id="classic_barch", category=FARM_SPECIAL, icon="⚔️", levels=range(3, 20),
        name_zh="经典黄毛弓箭（Barch 死鱼收割）", name_en="Classic Barch Farming",
        army_zh="野蛮人 + 弓箭手（对半配比，高本可带黄毛弓箭小队）；狂暴 + 治疗",
        army_en="Barbarians and Archers (~50/50, plus Barch Squad at TH8+); Rage and Heal Spells.",
        how_zh="全本段通用低成本死鱼收割：环绕四周分两波下兵先野蛮人后弓箭手，外圈铺狂暴治疗，资源停涨即撤。",
        how_en="Low-cost collector farming round the whole base in 2 waves with outer Rage/Heal and loot-based exit.",
        overrides={
            "placement": "spread", "pair_sides": False, "waves": 2, "spells": "auto",
            "spell_placement": "spread", "quake_aim": "spots", "use_siege": False,
            "end_when_no_loot": True, "end_at_loot_share": 0.9, "stay_for_star": False,
        },
    ),
    Archetype(
        id="league_bonus_push", category=FARM_SPECIAL, icon="🏆", levels=range(10, 20),
        name_zh="联赛保底速刷（70% 撤退）", name_en="League Bonus 70% Fast Push",
        army_zh="高破坏率速推兵种（飞龙/电龙/女武神/超野蛮人等）；狂暴 + 地震/冰冻",
        army_en="High-destruction push army (Dragons/E-Drags/Valkyries); Rage, Earthquake/Freeze.",
        how_zh="开启联赛奖励模式：不挑鱼见图就打，全军一波展开速刷至 70% 破坏率立即撤退，吃满高杯联赛双倍奖励。",
        how_en="Attacks every base at full speed and exits immediately at 70% destruction to maximize league loot bonus.",
        overrides={
            "league_bonus": True, "league_bonus_damage": 0.7, "placement": "spread",
            "pair_sides": False, "waves": 1, "spells": "auto", "spell_placement": "spread",
            "use_siege": True, "stay_for_star": False,
        },
    ),
)

BY_ID: dict[str, Archetype] = {a.id: a for a in ARCHETYPES}

_CATEGORY_TEXT: dict[str, tuple[str, str]] = {
    AIR: ("空中流派", "Air"),
    HERO_PUSH: ("英雄前戏与高本强推", "Hero Walk & High-TH Push"),
    GROUND_SPELL: ("地面与法术特种", "Ground & Spell Specialists"),
    FARM_SPECIAL: ("极速打鱼与资源特化", "Farming & Resource Specialists"),
}

_UI_TEXT: dict[str, tuple[str, str]] = {
    "group_title": ("主世界流派", "Home Village Archetypes"),
    "card_title": ("内置进攻流派", "Built-in attack archetype"),
    "card_desc": ("预置 17 套经源码核验的主世界打法，一键套用全套进攻参数，下方细项仍可随时微调。",
                  "17 curated Home Village presets; apply full attack settings in one click and fine-tune below."),
    "apply_btn": ("套用流派", "Apply"),
    "reset_btn": ("恢复默认", "Reset"),
    "tune_btn": ("英雄与法术微调", "Hero & spells"),
    "apply_tip": ("立即将所选流派的全套 [attack] 战术参数写入当前账号（自动记录历史快照，可一键撤销）",
                  "Apply this archetype's [attack] settings immediately (saved to 7-day History with Undo)."),
    "reset_tip": ("将微调过的参数还原为当前流派的内置默认值",
                  "Restore managed settings back to this archetype's built-in defaults."),
    "tune_tip": ("跳转到「军队」页并自动展开英雄前戏、咏王空陆、雷电/地震等详细参数进行微调",
                 "Jump to the Army tab and expand Hero & Spell options to fine-tune details."),
    "dash_title": ("主世界流派", "Home archetype"),
    "dash_btn": ("切换", "Change"),
    "status_exact": ("✓ 已套用：{name}", "✓ Active: {name}"),
    "status_modified": ("● 基于 {name}（已微调 {n} 项）", "● {name} (modified {n})"),
    "status_custom": ("自定义进攻配置", "Custom attack settings"),
    "dash_exact": ("{name}（{th}）· {cat}", "{name} ({th}) · {cat}"),
    "dash_modified": ("{name}（已微调 {n} 项）", "{name} (modified {n})"),
    "dash_custom": ("自定义进攻配置（点右侧可一键套用内置流派）", "Custom attack settings (click Change to pick a preset)"),
    "preview_fmt": ("【{cat} · {th}】\n推荐配兵：{army}\n打法机制：{how}",
                    "[{cat} · {th}]\nRecommended army: {army}\nHow it plays: {how}"),
    "toast_applied": ("已套用流派「{name}」", "Applied archetype \"{name}\""),
    "toast_reset": ("已恢复「{name}」默认参数", "Reset \"{name}\" to defaults"),
    "toast_already": ("当前已是「{name}」的默认参数", "Already using \"{name}\" defaults"),
    "toast_undone": ("已撤销流派切换，参数已恢复", "Archetype change undone"),
    "history_label": ("Applied archetype \"{name}\"", "Applied archetype \"{name}\""),
    "history_undo": ("Undid archetype \"{name}\"", "Undid archetype \"{name}\""),
    "recommended_tag": ("推荐", "Fit"),
}


def is_zh(lang: str | None = None) -> bool:
    if lang is None:
        from farmbot import i18n
        lang = i18n.current()
    return str(lang).lower().startswith("zh")


def ui_text(key: str, lang: str | None = None, **kwargs: Any) -> str:
    zh, en = _UI_TEXT[key]
    template = zh if is_zh(lang) else en
    return template.format(**kwargs) if kwargs else template


def category_name(category: str, lang: str | None = None) -> str:
    zh, en = _CATEGORY_TEXT[category]
    return zh if is_zh(lang) else en


def by_id(archetype_id: str) -> Archetype | None:
    return BY_ID.get(str(archetype_id or "").strip())


def ordered(town_hall: int | None = None) -> list[Archetype]:
    """Return all archetypes with those matching ``town_hall`` placed first."""
    if town_hall is None:
        return list(ARCHETYPES)
    return sorted(ARCHETYPES, key=lambda a: town_hall not in a.levels)


def display_name(arch: Archetype, lang: str | None = None) -> str:
    name = arch.name_zh if is_zh(lang) else arch.name_en
    return f"{arch.icon} {name}"


def combo_label(arch: Archetype, town_hall: int | None = None, lang: str | None = None) -> str:
    base = f"{display_name(arch, lang)} · {arch.th_label()}"
    if town_hall is not None and town_hall in arch.levels:
        return f"{base} [{ui_text('recommended_tag', lang)}]"
    return base


def preview_text(arch: Archetype, lang: str | None = None) -> str:
    zh = is_zh(lang)
    return ui_text(
        "preview_fmt", lang,
        cat=category_name(arch.category, lang),
        th=arch.th_label(),
        army=arch.army_zh if zh else arch.army_en,
        how=arch.how_zh if zh else arch.how_en,
    )


def highlights(arch: Archetype, lang: str | None = None) -> list[str]:
    """Concise human-readable tags summarizing the active switches of ``arch``."""
    zh = is_zh(lang)
    s = effective_settings(arch)
    tags: list[str] = []
    if s["dark_run"]:
        tags.append("专劈黑油钻井" if zh else "Dark drills zap")
    elif s["league_bonus"]:
        tags.append(f"联赛 {int(round(s['league_bonus_damage'] * 100))}% 撤退" if zh
                    else f"League {int(round(s['league_bonus_damage'] * 100))}%")
    elif s["zap_air_defenses"]:
        tags.append("雷电劈防空" if zh else "Zap Air Defenses")
    elif s["lightning_target"] == "strongest":
        tags.append("雷电劈最强防御" if zh else "Zap strongest core")

    if s["hero_walk"] == "queen":
        tags.append(f"天女前戏 {int(s['walk_time'])}s" if zh else f"Queen walk {int(s['walk_time'])}s")
    elif s["hero_walk"] == "champion":
        tags.append(f"闰土先手 {int(s['walk_time'])}s" if zh else f"Champion charge {int(s['walk_time'])}s")

    if s["super_troops"]:
        tags.append("自动开超级兵" if zh else "Auto super troops")

    warden_map = {"air": ("咏王空中", "Warden air"), "ground": ("咏王地面", "Warden ground")}
    if s["warden_mode"] in warden_map:
        tags.append(warden_map[s["warden_mode"]][0 if zh else 1])

    if s["quake_aim"] == "path":
        tags.append(f"{s['quakes_per_spot']}震开墙" if zh else f"{s['quakes_per_spot']}x Quake path")
    elif s["quake_aim"] == "ring":
        tags.append("图腾+环震" if zh else "Totem + Ring quake")

    if s["funnel"] == "troops":
        tags.append("兵种清边" if zh else "Troop funnel")
    elif s["push_lead"] == "heroes":
        tags.append("英雄先手清边" if zh else "Hero-lead funnel")

    if s["rage_ahead"]:
        tags.append("狂暴前置" if zh else "Rage ahead")
    elif s["spells_follow"]:
        tags.append("法术跟随" if zh else "Spells follow")

    if s["pair_sides"]:
        tags.append("对角双边" if zh else "Opposite sides")
    elif s["placement"] == "loot":
        tags.append("资源富集侧" if zh else "Toward loot")
    elif s["placement"] == "layout":
        tags.append("按阵型下兵" if zh else "By base layout")
    else:
        tags.append(f"四周 {s['waves']} 波" if zh else f"Spread {s['waves']} waves")

    if s["use_siege"]:
        tags.append("攻城开启" if zh else "Siege on")
    if s["stay_for_star"]:
        tags.append("保底拿星" if zh else "Stay for star")
    return tags


def preview_html(arch: Archetype, lang: str | None = None) -> str:
    import html as _html

    zh = is_zh(lang)
    cat = _html.escape(category_name(arch.category, lang))
    th = _html.escape(arch.th_label())
    chips = _html.escape(" · ".join(highlights(arch, lang)))
    army = _html.escape(arch.army_zh if zh else arch.army_en)
    how = _html.escape(arch.how_zh if zh else arch.how_en)
    if zh:
        return (f"<b>{cat} · {th}</b>　{chips}<br>"
                f"<b>推荐配兵：</b>{army}<br>"
                f"<b>打法机制：</b>{how}")
    return (f"<b>{cat} · {th}</b> — {chips}<br>"
            f"<b>Army:</b> {army}<br>"
            f"<b>Tactics:</b> {how}")


def effective_settings(arch: Archetype) -> dict[str, Any]:
    return {**BASELINE, **arch.overrides}


def applied(attack: AttackConfig, arch: Archetype) -> AttackConfig:
    """Return a copy of ``attack`` with ``arch``'s canonical tactical settings applied."""
    updated = replace(
        attack,
        sides=list(attack.sides),
        deploy_lines={k: list(v) for k, v in attack.deploy_lines.items()},
        revive_heroes=list(attack.revive_heroes),
        army=[dict(e) for e in attack.army],
    )
    _merge(updated, effective_settings(arch), "attack.")
    updated.archetype = arch.id
    return updated


def _same_value(actual: Any, expected: Any) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return bool(actual) is bool(expected) if type(actual) is type(expected) else False
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return abs(float(actual) - float(expected)) <= 1e-6
    return actual == expected


def _diff_keys(attack: AttackConfig, arch: Archetype, values: Mapping[str, Any] | None = None) -> list[str]:
    diffs: list[str] = []
    for key, expected in effective_settings(arch).items():
        path = f"attack.{key}"
        actual = values[path] if values is not None and path in values else getattr(attack, key)
        if not _same_value(actual, expected):
            diffs.append(key)
    return diffs


def status_for(attack: AttackConfig, values: Mapping[str, Any] | None = None) -> tuple[str, Archetype | None, list[str]]:
    """Classify ``attack`` (optionally overlaid with live form ``values``).

    Returns ``("exact", arch, [])``, ``("modified", arch, diff_keys)``, or
    ``("custom", None, [])``.
    """
    current = by_id(getattr(attack, "archetype", ""))
    if current is not None:
        diffs = _diff_keys(attack, current, values)
        return ("exact", current, []) if not diffs else ("modified", current, diffs)
    for candidate in ARCHETYPES:
        if not _diff_keys(attack, candidate, values):
            return ("exact", candidate, [])
    return ("custom", None, [])


def status_summary(attack: AttackConfig, values: Mapping[str, Any] | None = None,
                   lang: str | None = None, *, for_dashboard: bool = False) -> tuple[str, str, Archetype | None]:
    """Return ``(state, localized_text, archetype)`` for Attacking card or Dashboard."""
    state, arch, diffs = status_for(attack, values)
    if state == "exact" and arch is not None:
        if for_dashboard:
            text = ui_text("dash_exact", lang, name=display_name(arch, lang), th=arch.th_label(),
                           cat=category_name(arch.category, lang))
        else:
            text = ui_text("status_exact", lang, name=display_name(arch, lang))
        return state, text, arch
    if state == "modified" and arch is not None:
        key = "dash_modified" if for_dashboard else "status_modified"
        return state, ui_text(key, lang, name=display_name(arch, lang), n=len(diffs)), arch
    key = "dash_custom" if for_dashboard else "status_custom"
    return state, ui_text(key, lang), None
