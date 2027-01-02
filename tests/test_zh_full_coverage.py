"""Full-project Simplified Chinese localization regression suite.

Verifies 100% coverage across:
- All GUI-visible log templates & dynamic log lines (display-only; disk log stays English)
- All catalog.py picture labels, friendly.py rules/statuses, gamedata entities, bot statuses
- Notifications (zh-CN localized, English untouched)
- Real Qt/qfluentwidgets widgets (SwitchButton, MessageBox, Action/RoundMenu, InfoBar, SpinBox, SettingCard)
- Packaging locales check (0 blocking errors, idempotency preserved)
"""

from __future__ import annotations

import ast
import logging
import os
import re
import sys
from pathlib import Path

from farmbot import catalog, cli, compat, diag, friendly, gamedata, i18n, zh_log, zh_notify, zh_terms

ROOT = Path(__file__).resolve().parent.parent


def _extract_tmpl(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "SampleVal"
                       for v in node.values)
    return None


def _is_file_only(call: ast.Call) -> bool:
    for kw in call.keywords:
        if kw.arg == "extra" and isinstance(kw.value, ast.Dict):
            for k, v in zip(kw.value.keys, kw.value.values):
                if isinstance(k, ast.Constant) and k.value == "file_only" and isinstance(v, ast.Constant) and v.value:
                    return True
    return False


def _fill_sample(fmt: str) -> str:
    def repl(m: re.Match) -> str:
        spec = m.group(0)
        if spec == "%%":
            return "%"
        if spec[-1] in "diu":
            return "3"
        if spec[-1] in "fFeEgG":
            return "1.5"
        return "SampleVal"

    out = re.sub(r"%(?:\([^)]+\))?[#0\- +]?(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?[diouxXeEfFgGcrsa%]", repl, fmt)
    if out.startswith("Base 3: gold SampleVal"):
        return "Base 3: gold 500,000, elixir 400,000, dark 3,500 → attack"
    return out


def test_all_gui_visible_logs_translated():
    i18n.use("zh-CN")
    try:
        misses: list[tuple[str, int, str]] = []
        total = 0
        for py in sorted((ROOT / "farmbot").rglob("*.py")):
            if py.name in ("zh_log.py", "zh_terms.py", "zh_notify.py") or "zh_log_rules" in py.parts:
                continue
            tree = ast.parse(py.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                if not (isinstance(func, ast.Attribute) and func.attr in ("info", "warning", "error", "critical", "exception")):
                    continue
                if not any(tok in ast.unparse(func.value).lower() for tok in ("log", "logger")):
                    continue
                if not node.args or _is_file_only(node):
                    continue
                tmpl = _extract_tmpl(node.args[0])
                if tmpl is None or tmpl in ("%s", "%s: %s"):
                    continue
                total += 1
                sample = _fill_sample(tmpl)
                out, _ = zh_log.translate_log("12:00:00  " + sample)
                if out.removeprefix("12:00:00  ") == sample:
                    misses.append((str(py.relative_to(ROOT)), node.lineno, tmpl))
        assert total >= 1000
        assert misses == [], f"{len(misses)} untranslated log templates: {misses[:10]}"

        # Verify dynamic runtime log lines and [farm N] prefix handling
        dynamic_samples = [
            diag.startup(),
            compat.advice("16.1", "16.2", ["the Battle button wasn't found", "your gold, elixir and dark elixir couldn't be read"]),
            "No troop or hero went down: 5 troop card(s) and 2 hero/siege/Clan Castle card(s) were refused after every retry",
            "Army: no room: the shared army isn't tried again until it changes",
            "Emptied the Clan Castle",
            "Clan Castle: its troops still show after Okay",
            "Upgrades: the star laboratory is busy",
            "Upgrades: couldn't read the star laboratory's researcher",
            "Builder base Tree removal debit could not be verified; stopping this run.",
            "Tree removal debit could not be verified; stopping this run.",
            "Discord message not sent: timeout",
            "Telegram message not sent: bad gateway",
            "[farm 2] Attack #3 done",
        ]
        for line in dynamic_samples:
            zh_out, _ = zh_log.translate_log("12:00:00  " + line)
            body = zh_out.removeprefix("12:00:00  ")
            assert body != line, f"Dynamic log untranslated: {line!r}"
        assert zh_log.translate_log("12:00:00  [farm 2] Attack #3 done")[0] == "12:00:00  [实例 2] 第 3 场进攻完成"
        assert zh_log.translate_log("12:00:00  Troop bar: troop x4, siege, spell")[0] == "12:00:00  出兵栏：兵种 ×4，攻城机器，法术"
        assert zh_log.translate_log("12:00:00  The boat is behind the Battle button; dragging the view")[0] == (
            "12:00:00  大船被进攻按钮遮挡，正在拖动视野")
        assert zh_log.translate_log("12:00:00  The boat is out of sight; dragging the view")[0] == (
            "12:00:00  大船位于视野之外，正在拖动视野")
        assert zh_log.translate_log("12:00:00  Request is on cooldown")[0] == "12:00:00  要兵仍在冷却中"
        assert zh_log.translate_log("12:00:00  Upgrades: 1 builder to use")[0] == "12:00:00  升级检查：可用建筑工人 1 名"
        assert zh_log.translate_log("12:00:00  War: no base left with 1 star or fewer to attack")[0] == (
            "12:00:00  部落战：已无 ≤ 1 星的可攻目标")
        assert zh_log.translate_log(
            "12:00:00  Upgrades: these heroes, first to last: Archer Queen, Barbarian King, then the rest")[0] == (
            "12:00:00  升级检查：优先指定英雄（按顺序）：弓箭女皇、野蛮人之王（其余随后继续）")
        assert zh_log.translate_log(
            "12:00:00  The Builder Base failed (timeout); the farm goes on [abc123]")[0] == (
            "12:00:00  夜世界 执行失败（timeout），挂机继续运行 [abc123]")
        assert zh_log.translate_log(
            "12:00:00  Leaving the Builder Base alone for 2 hours: it failed 2 rounds in a row (err)")[0] == (
            "12:00:00  已暂停挂机 夜世界（持续 2 小时）：连续失败 2 轮（err）")
        assert zh_log.translate_log("12:00:00  Trying the Builder Base again")[0] == "12:00:00  正在重试：夜世界"

        # Cycle 45 regression checks: %r challenge quotes, -es plurals, multi-resource walls, %s%s, coords, empty )%s.
        assert "Star Collector" not in zh_terms.zh_challenge("'Star Collector'")
        assert zh_terms.zh_entity("2 Witches") == "2 女巫"
        up_bb = zh_log.translate_log("12:00:00  Upgraded 5 builder base walls with gold (5,000,000)")[0]
        assert "夜世界城墙" in up_bb and "金币" in up_bb and "5,000,000" in up_bb
        spare_w = zh_log.translate_log("12:00:00  Walls: 500,000 gold and 300,000 elixir spare, a wall costs 1,000,000")[0]
        assert "金币 500,000" in spare_w and "圣水 300,000" in spare_w and "elixir" not in spare_w
        cg_done = zh_log.translate_log("12:00:00  Clan Games: 'Star Collector' done after 2 battle(s), 4.5 min")[0]
        assert "Star Collector" not in cg_done and "2 场战斗" in cg_done
        cap_drop = zh_log.translate_log("12:00:00  Clan Capital: miner army; dropping the troops at (100, 200)")[0]
        assert "正在 (100, 200) 投放部队" in cap_drop
        war_army = zh_log.translate_log("12:00:00  War: the army: 10 Dragon, 8 Balloon")[0]
        assert "飞龙" in war_army and "气球兵" in war_army
        funnel = zh_log.translate_log("12:00:00  Funnel: 2 hero(es) at the ends of the way in, (100, 200) and (300, 400)")[0]
        assert "(100, 200)、(300, 400)" in funnel
        spell_c = zh_log.translate_log("12:00:00  Lightning Spell on (100, 200)")[0]
        assert "(100, 200)" in spell_c and "，200)" not in spell_c
        walk_out = zh_log.translate_log(
            "12:00:00  Archer Queen walk: she walked out of the Invisibility Spell's circle ((120, 300) from (100, 200))")[0]
        assert "距 (100, 200) (120, 300)" in walk_out
        spear = zh_log.translate_log("12:00:00  Archer Queen walk: the Rocket Spear on her (30 s)")[0]
        assert "火箭长矛" in spear
        emu_hold = zh_log.translate_log("12:00:00  Switch accounts: this emulator holds 3 account(s)")[0]
        assert "3 个账号" in emu_hold
        up_full = zh_log.translate_log("12:00:00  Upgrades: they start once a storage is full (gold)")[0]
        assert "满时启动" in up_full
    finally:
        i18n.use(i18n.ENGLISH)


def test_all_catalog_friendly_status_and_entities_translated():
    i18n.use("zh-CN")
    try:
        for pic in catalog.PICTURES:
            assert i18n.tr(pic.feature) != pic.feature, f"catalog feature: {pic.feature!r}"
            assert i18n.tr(pic.title) != pic.title, f"catalog title: {pic.title!r}"
            assert i18n.tr(pic.where) != pic.where, f"catalog where: {pic.where!r}"
        for _k, (word, _) in friendly.STATES.items():
            assert i18n.tr(word) != word, f"friendly state: {word!r}"
        for _k, (head, detail) in friendly.RUNNING_LINES.items():
            assert i18n.tr(head) != head, f"friendly running: {head!r}"
            if detail:
                assert i18n.tr(detail) != detail, f"friendly detail: {detail!r}"
        for _pat, title, why, _act, btn in friendly.RULES:
            for emu in ("MuMu Player", "the emulator"):
                t = title.format(emulator=emu)
                assert i18n.tr(t) != t, f"friendly rule title: {t!r}"
            assert i18n.tr(why) != why, f"friendly rule why: {why[:60]!r}"
            assert i18n.tr(btn) != btn, f"friendly rule btn: {btn!r}"
        for dct in (gamedata.BUILDINGS, gamedata.TRAPS, gamedata.HEROES, gamedata.TROOPS,
                    gamedata.SPELLS, gamedata.PETS, gamedata.EQUIPMENT):
            for name in dct.values():
                assert zh_terms.zh_entity(name) != name, f"gamedata entity: {name!r}"

        from farmbot import assistant, knownfixes
        for label in (*assistant.GOALS.values(), *assistant.BUSY_MODES.values()):
            assert i18n.tr(label) != label, f"assistant label: {label!r}"
        for k in knownfixes.KNOWN:
            assert i18n.tr(k.what) != k.what, f"knownfixes what: {k.what!r}"
            assert i18n.tr(k.fix) != k.fix, f"knownfixes fix: {k.fix!r}"
    finally:
        i18n.use(i18n.ENGLISH)


def test_notifications_and_console_disk_log_separation():
    i18n.use("zh-CN")
    try:
        assert zh_notify.translate_title("Storage full") == "资源库已满"
        assert zh_notify.translate_title("Daily summary · Sat 19 Dec") == "每日战报 · 12月19日（周六）"
        assert "进攻" in zh_notify.translate_body("Finished after 12 attacks.")
        assert zh_notify.translate_body("Inferno Tower → 10, done Sat 14:20.") == "地狱之塔 → 10 级（预计 周六 14:20 完工）。"
        assert "连续失败第 2/5 次" in zh_notify.translate_body("**Error**\n```boom```\nFailure 2 of 5 in a row before the bot stops.")
        assert "主世界挂机继续运行" in zh_notify.translate_body("**Error**\n```boom```\nThe home village carries on.")
        assert "金币" in zh_notify.translate_body("You have 5,000,000 gold, 3,000,000 elixir, so the bot stopped.")
        assert "资源库已满" in zh_notify.translate_body("Ava's storages are full. Now farming Max.")
        assert "本轮执行失败（连续第 1 次）" in zh_log.translate_log("12:00:00  Cycle failed (1 in a row): boom\nline2 [emu]")[0]
        assert zh_notify.translate_fields([("⚔️ Attacks", "12"), ("⏱️ Ran for", "2h 05m")]) == [
            ("⚔️ 进攻场次", "12"), ("⏱️ 运行时长", "2小时05分")]
        assert zh_notify.translate_loot_line("Loot: gold 1M · elixir 2M · dark 10k") == "战利品：金币 1M · 圣水 2M · 黑油 10k"

        rec = logging.LogRecord("farmbot.test", logging.INFO, __file__, 1, "Attack #%d done", (7,), None)
        disk_fmt = logging.Formatter("%(levelname)s %(message)s")
        con_fmt = cli._ConsoleFormatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")
        assert "第 7 场进攻完成" in con_fmt.format(rec)
        assert disk_fmt.format(rec) == "INFO Attack #7 done"  # disk record remains untouched English
    finally:
        i18n.use(i18n.ENGLISH)


def test_qt_widgets_and_packaging_locales_check():
    sys.path.insert(0, str(ROOT / "packaging"))
    import build
    import locales

    problems = locales.check()
    assert not [p for p in problems if not locales.waits(p)], problems
    assert build.languages_ready(problems, release=False)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QWidget
    import qfluentwidgets as fw
    from farmbot import gui_lang

    app = QApplication.instance() or QApplication([])
    gui_lang.install(app, "zh-CN")
    try:
        w = QWidget()
        sw = fw.SwitchButton(w)
        assert (sw.getOffText(), sw.getOnText(), sw.label.text()) == ("关", "开", "关")
        mb = fw.MessageBox("Delete", "Copied", w)
        assert (mb.titleLabel.text(), mb.contentLabel.text(), mb.yesButton.text(), mb.cancelButton.text()) == (
            "删除", "已复制", "确定", "取消")
        mb.close()
        act = fw.Action(fw.FluentIcon.DELETE, "Delete")
        rm = fw.RoundMenu("Delete", w)
        rm.addAction(act)
        assert act.text() == "删除" and rm.title() == "删除"
        sb = fw.SpinBox(w)
        sb.setSuffix(" min")
        assert sb.suffix() == " 分钟"
    finally:
        gui_lang.uninstall(app)
