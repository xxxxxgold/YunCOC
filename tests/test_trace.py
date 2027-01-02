"""End-to-end and unit tests for AI diagnostic flight recording (farmbot/trace.py & trace_report.py)."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

from farmbot import imagefile, instances, trace, trace_report
from farmbot.config import Config
from farmbot.game import Game
from farmbot.vision import TemplateLibrary, Vision


class _FakeDevice:
    serial = "127.0.0.1:5555"

    def __init__(self, screens: list[np.ndarray]):
        self._screens = list(screens)
        self._idx = 0
        self.taps: list[tuple[int, int]] = []
        self.swipes: list[tuple[int, int, int, int, int]] = []

    def screenshot(self) -> np.ndarray:
        img = self._screens[min(self._idx, len(self._screens) - 1)]
        self._idx += 1
        return img.copy()

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))

    def tap_once(self, x: int, y: int) -> None:
        self.taps.append((x, y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> None:
        self.swipes.append((x1, y1, x2, y2, duration_ms))

    def foreground_package(self) -> str:
        return ""

    def zoom_out(self, **kw) -> bool:
        return True


def _make_screen(bg: tuple[int, int, int], patch_at: tuple[int, int] | None = None) -> np.ndarray:
    img = np.full((672, 860, 3), bg, np.uint8)
    if patch_at is not None:
        x, y = patch_at
        cv2.rectangle(img, (x, y), (x + 40, y + 30), (30, 220, 240), -1)
        cv2.circle(img, (x + 20, y + 15), 8, (20, 30, 180), -1)
    return img


def _make_vision(tmp_path: Path) -> Vision:
    tdir = tmp_path / "templates" / "buttons"
    tdir.mkdir(parents=True, exist_ok=True)
    sample = _make_screen((40, 110, 40), patch_at=(120, 200))
    crop = sample[200:230, 120:160]
    imagefile.write(tdir / "attack.png", crop)
    return Vision(TemplateLibrary(tmp_path / "templates"), 0.85)


def test_off_mode_creates_no_files(tmp_path):
    cfg = Config()
    cfg.trace.mode = "off"
    cfg.trace.folder = str(tmp_path / "recordings")
    assert trace.open_recorder(cfg, farm=1) is None
    assert not (tmp_path / "recordings").exists()


def test_full_mode_records_timeline_dedup_and_summary(tmp_path):
    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "recordings")
    cfg.trace.image_format = "webp"

    s1 = _make_screen((40, 110, 40), patch_at=(120, 200))
    s2 = _make_screen((100, 70, 50), patch_at=(300, 240))
    device = _FakeDevice([s1, s1, s2])
    vision = _make_vision(tmp_path)

    rec = trace.open_recorder(cfg, farm=1, device=device)
    assert rec is not None
    game = Game(device, vision, reference_height=672, ui_scale=1.0, recorder=rec)
    try:
        rec.record_phase("Searching for a base")
        game.refresh()
        game.refresh()  # identical screen -> deduped
        assert game.click("buttons/attack")
        game.refresh()  # changed screen -> new frame
        game.tap_many([(100, 100), (140, 120), (180, 140)])
        game.swipe(200, 300, 400, 320, duration_ms=350)
        logging.getLogger("farmbot.test_trace").debug("Secret debug line for AI")
        rec.record_error("deploy_failed", "No troops went down", where="attack.py:10 deploy")
    finally:
        saved = rec.close()

    assert saved is not None and saved.is_dir()
    meta = json.loads((saved / "meta.json").read_text(encoding="utf-8"))
    events = trace.read_events(saved)
    summary = (saved / "summary.md").read_text(encoding="utf-8")

    assert meta["mode"] == "full"
    assert meta["stats"]["frames_deduped"] >= 1
    assert meta["stats"]["errors"] == 1
    assert any((saved / "frames").glob("*.webp"))

    actions = [e for e in events if e.get("type") == "action"]
    # click() enriches tap() via action_context -> no duplicate tap record
    tap_actions = [a for a in actions if a.get("kind") == "tap"]
    assert len(tap_actions) == 1
    assert tap_actions[0]["meta"]["template"] == "buttons/attack"
    assert any(a.get("kind") == "tap_many" and a["meta"]["count"] == 3 for a in actions)
    assert any(a.get("kind") == "swipe" for a in actions)
    assert any(e.get("type") == "vision" and e.get("name") == "buttons/attack" and e.get("hits") for e in events)
    assert any(e.get("type") == "log" and e.get("level") == "DEBUG"
               and "Secret debug line for AI" in e.get("msg", "") for e in events)
    assert "deploy_failed" in summary
    assert "prior action" in summary


def test_blackbox_buffers_and_dumps_on_snapshot(tmp_path):
    cfg = Config()
    cfg.trace.mode = "blackbox"
    cfg.trace.folder = str(tmp_path / "recordings")
    cfg.trace.ring_seconds = 60
    cfg.trace.ring_max_frames = 20

    s1 = _make_screen((50, 90, 60), patch_at=(120, 200))
    device = _FakeDevice([s1, s1])
    vision = _make_vision(tmp_path)
    rec = trace.open_recorder(cfg, farm=1, device=device)
    assert rec is not None
    game = Game(device, vision, reference_height=672, ui_scale=1.0, recorder=rec)
    try:
        game.refresh()
        game.tap(220, 310)
        # No bundle written while healthy.
        assert trace.list_sessions(tmp_path / "recordings") == []
        dumped = rec.trigger_snapshot("manual_snapshot", detail="User saw weird click", manual=True, wait=True)
    finally:
        rec.close()

    assert dumped is not None and dumped.is_dir()
    assert "blackbox_manual_snapshot" in dumped.name
    assert (dumped / "meta.json").is_file()
    assert (dumped / "summary.md").is_file()
    assert any((dumped / "frames").glob("*.webp"))
    events = trace.read_events(dumped)
    assert any(e.get("type") == "action" and e.get("kind") == "tap" for e in events)
    assert any(e.get("type") == "marker" and e.get("reason") == "manual_snapshot" for e in events)


def test_multi_farm_log_isolation(tmp_path):
    cfg1, cfg2 = Config(), Config()
    cfg1.trace.mode = cfg2.trace.mode = "full"
    dir1, dir2 = tmp_path / "rec1", tmp_path / "rec2"

    results: dict[int, Path | None] = {}
    barrier = threading.Barrier(2)

    def worker(farm: int, cfg: Config, folder: Path) -> None:
        instances.mark(farm)
        rec = trace.open_recorder(cfg, farm=farm, folder=folder)
        assert rec is not None
        try:
            barrier.wait(timeout=5)
            logging.getLogger("farmbot.multi").debug("only-from-farm-%d", farm)
            barrier.wait(timeout=5)
        finally:
            results[farm] = rec.close()

    t1 = threading.Thread(target=worker, args=(1, cfg1, dir1))
    t2 = threading.Thread(target=worker, args=(2, cfg2, dir2))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    ev1 = [e.get("msg", "") for e in trace.read_events(results[1]) if e.get("type") == "log"]
    ev2 = [e.get("msg", "") for e in trace.read_events(results[2]) if e.get("type") == "log"]
    assert any("only-from-farm-1" in m for m in ev1)
    assert not any("only-from-farm-2" in m for m in ev1)
    assert any("only-from-farm-2" in m for m in ev2)
    assert not any("only-from-farm-1" in m for m in ev2)


def test_prune_recordings_enforces_age_and_size(tmp_path):
    root = tmp_path / "recordings"
    now = time.time()
    for name, age_days, kb in (("old_expired", 10, 100), ("mid_over_budget", 1, 800), ("newest_keep", 0, 800)):
        d = root / name
        d.mkdir(parents=True)
        (d / "meta.json").write_text("{}", encoding="utf-8")
        (d / "blob.bin").write_bytes(b"x" * (kb * 1024))
        ts = now - age_days * 86400
        os.utime(d, (ts, ts))

    removed = trace.prune_recordings(root, max_mb=1, keep_days=7, now=now)
    assert removed == 2
    assert not (root / "old_expired").exists()
    assert not (root / "mid_over_budget").exists()
    assert (root / "newest_keep").exists()


def test_render_overlays_and_redacted_export(tmp_path):
    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "recordings")
    s1 = _make_screen((40, 110, 40), patch_at=(120, 200))
    device = _FakeDevice([s1])
    vision = _make_vision(tmp_path)
    rec = trace.open_recorder(cfg, farm=1, device=device)
    assert rec is not None
    game = Game(device, vision, reference_height=672, ui_scale=1.0, recorder=rec)
    try:
        game.refresh()
        game.click("buttons/attack")
        game.swipe(100, 200, 450, 260)
        logging.getLogger("farmbot.export").info(
            "Player name read as 'SecretChief' webhook https://discord.com/api/webhooks/12345/secret_token"
        )
    finally:
        saved = rec.close()

    assert saved is not None
    written = trace_report.render_session(saved)
    assert len(written) == 1
    rendered_img = imagefile.read(written[0], cv2.IMREAD_COLOR)
    assert rendered_img is not None and rendered_img.shape == s1.shape

    out_zip = trace_report.export_bundle(saved, redact=True, templates=tmp_path / "templates",
                                         render=True, names=["SecretChief"])
    assert out_zip.is_file()
    with zipfile.ZipFile(out_zip) as zf:
        names = zf.namelist()
        assert any(n.endswith("/meta.json") for n in names)
        assert any(n.endswith("/summary.md") for n in names)
        assert any("/annotated/" in n for n in names)
        events_txt = zf.read(f"{saved.name}/events.jsonl").decode("utf-8")
        assert "SecretChief" not in events_txt
        assert "secret_token" not in events_txt
        meta_out = json.loads(zf.read(f"{saved.name}/meta.json").decode("utf-8"))
        assert meta_out["redacted"] is True


@pytest.mark.parametrize("field_name,bad_value", [
    ("mode", "invalid"),
    ("image_format", "bmp"),
    ("max_mb", 1),
    ("keep_days", 0),
    ("ring_seconds", 2),
    ("ring_max_frames", 3),
    ("image_quality", 10),
])
def test_config_validate_rejects_bad_trace_settings(field_name, bad_value):
    cfg = Config()
    setattr(cfg.trace, field_name, bad_value)
    with pytest.raises(ValueError):
        cfg.validate()


def test_cli_trace_subcommands_end_to_end(tmp_path, capsys):
    from farmbot import cli
    from farmbot.config import save_config

    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "recordings")
    cfg_path = tmp_path / "farmbot.toml"
    save_config(cfg, cfg_path)

    s1 = _make_screen((40, 110, 40), patch_at=(120, 200))
    device = _FakeDevice([s1])
    rec = trace.open_recorder(cfg, farm=1, device=device)
    assert rec is not None
    game = Game(device, _make_vision(tmp_path), reference_height=672, ui_scale=1.0, recorder=rec)
    try:
        game.refresh()
        game.click("buttons/attack")
    finally:
        saved = rec.close()
    assert saved is not None

    assert cli.main(["-c", str(cfg_path), "trace", "list"]) == 0
    assert saved.name in capsys.readouterr().out

    assert cli.main(["-c", str(cfg_path), "trace", "render", saved.name]) == 0
    assert "rendered 1 annotated frame(s)" in capsys.readouterr().out
    assert (saved / "annotated" / "f000001.webp").is_file()

    assert cli.main(["-c", str(cfg_path), "trace", "digest", saved.name]) == 0
    assert "# Trace Summary:" in capsys.readouterr().out

    zip_out = tmp_path / "out_redacted.zip"
    assert cli.main(["-c", str(cfg_path), "trace", "export", saved.name, "--redact", "--render", "-o", str(zip_out)]) == 0
    assert zip_out.is_file()


@pytest.mark.gui
def test_gui_trace_controls_and_manual_snapshot(tmp_path):
    from farmbot import gui

    app = gui.create_app()
    cfg_path = tmp_path / "farmbot.toml"
    window = gui.FarmbotWindow(str(cfg_path))
    try:
        window.build_all_pages()
        window.show_page("Settings", "report")
        app.processEvents()

        # Default off: detail controls hidden, Dashboard live snapshot hidden.
        assert window.cards["trace.max_mb"].isHidden()
        assert window.cards["trace.ring_seconds"].isHidden()
        assert window.trace_badge.isHidden()
        assert window.trace_snapshot_button.isHidden()

        # Switch to blackbox -> blackbox window shows; switch to full -> blackbox window hides.
        window.bindings["trace.mode"].set("blackbox")
        window._changed(save=False)
        assert not window.cards["trace.max_mb"].isHidden()
        assert not window.cards["trace.ring_seconds"].isHidden()

        window.bindings["trace.mode"].set("full")
        window._changed(save=False)
        assert not window.cards["trace.max_mb"].isHidden()
        assert window.cards["trace.ring_seconds"].isHidden()

        # Mid-run config toggle when no recorder was attached must NOT show fake REC badge.
        window._recorder = None
        window._update_trace_controls(running=True)
        assert window.trace_badge.isHidden()
        assert window.trace_snapshot_button.isHidden()

        # Simulate active blackbox recorder while running -> Dashboard badge + snapshot trigger works.
        window.config.trace.mode = "blackbox"
        window.config.trace.folder = str(tmp_path / "recordings")
        rec = trace.open_recorder(window.config, farm=1)
        assert rec is not None
        rec.record_frame(_make_screen((40, 110, 40)), force=True)
        window._recorder = rec
        window._update_trace_controls(running=True)
        assert not window.trace_badge.isHidden()
        assert not window.trace_snapshot_button.isHidden()

        window._save_trace_snapshot()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and rec.last_dump is None:
            app.processEvents()
            time.sleep(0.02)
        app.processEvents()
        got = rec.last_dump
        assert got is not None and got.is_dir()
        assert (got / "meta.json").is_file()
        assert (got / "events.jsonl").is_file()
        assert (got / "summary.md").is_file()
        assert any((got / "frames").glob("*.webp"))
        rec.close()
    finally:
        window.close()


def test_battle_plan_recording_summary_and_tactical_overlay(tmp_path):
    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "recordings")
    s1 = _make_screen((45, 115, 45), patch_at=(120, 200))
    device = _FakeDevice([s1])
    rec = trace.open_recorder(cfg, farm=1, device=device)
    assert rec is not None
    game = Game(device, _make_vision(tmp_path), reference_height=672, ui_scale=1.0, recorder=rec)
    try:
        game.refresh()
        # Live full-mode session writes initial meta.json immediately so mid-run listing/export works.
        assert rec.session_dir is not None and (rec.session_dir / "meta.json").is_file()
        rec.record_battle_plan(
            "home",
            mode="war",
            center=(430, 320),
            outline=[(100 + i * 2, 120 + (i % 50)) for i in range(200)],
            origins={"nw": "red line", "ne": "deploy zone"},
            sides=["nw", "ne"],
            edges={"nw": [(220, 260), (310, 190)], "sw": [(220, 400)]},
            troop_edges={"nw": [(220, 260), (310, 190)], "ne": [(480, 180), (580, 250)]},
            spell_spot=(440, 280),
            quake_spots=[(380, 230), (440, 280)],
            funnel_ends=[(220, 260), (580, 250)],
            targets={
                "air_defenses": [(360, 260), (510, 270)],
                "castle": (430, 330),
                "commander_targets": [{"name": "eagle_artillery", "at": [420, 300], "danger": 9.5}],
            },
            strategy={"placement": "spread", "waves": 2},
        )
        game.tap(310, 190)
    finally:
        saved = rec.close()

    assert saved is not None
    events = trace.read_events(saved)
    plans = [e for e in events if e.get("type") == "battle_plan"]
    assert len(plans) == 1
    assert len(plans[0]["outline"]) == 120  # downsampled cleanly
    assert plans[0]["targets"]["castle"] == [430, 330]

    summary = (saved / "summary.md").read_text(encoding="utf-8")
    assert "## Battle Plans & Deploy Layouts" in summary
    assert "home/war" in summary
    assert "castle:1" in summary  # single-point target counted as 1, not len([x, y]) == 2
    assert "air_defenses:2" in summary

    rendered = trace_report.render_session(saved)
    assert len(rendered) == 1
    overlay = imagefile.read(rendered[0], cv2.IMREAD_COLOR)
    assert overlay is not None and overlay.shape == s1.shape
    # Overlay must differ visibly from the raw frame.
    assert float(cv2.absdiff(overlay, s1).mean()) > 1.0


def test_real_attack_engine_records_battle_plan_and_overlays(tmp_path, template_root, monkeypatch):
    import random
    from farmbot.tasks import attack
    from tests.conftest import FakeClock, FakeDevice
    from tests.test_plan import CountingBattle, base_screen, battle_on

    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "recordings")
    battle = CountingBattle([("troop", 6), ("spell", 4), ("single", 1)])
    device = FakeDevice(lambda d: battle_on(base_screen(), battle), on_tap=battle.tap)
    clock = FakeClock()
    rec = trace.open_recorder(cfg, farm=1, device=device, clock=clock)
    assert rec is not None
    vision = Vision(TemplateLibrary(template_root), default_threshold=0.9)
    game = Game(device, vision, sleep=clock.sleep, clock=clock, ui_scale=1.0, recorder=rec)
    game.rng = random.Random(0)
    monkeypatch.setattr(attack, "RESULT_SCREENS", tmp_path / "results")
    try:
        attack.attack(game, cfg, for_stars=False)
    finally:
        saved = rec.close()

    assert saved is not None
    assert battle.deployed
    events = trace.read_events(saved)
    plans = [e for e in events if e.get("type") == "battle_plan"]
    assert plans, "real attack.attack() did not emit a battle_plan event"
    plan_ev = plans[0]
    assert plan_ev["battle_kind"] == "home"
    assert plan_ev.get("sides")
    assert plan_ev.get("troop_edges")
    assert plan_ev.get("spell_spot") is not None
    assert any(e.get("type") == "action" for e in events)

    summary = (saved / "summary.md").read_text(encoding="utf-8")
    assert "## Battle Plans & Deploy Layouts" in summary
    assert "home/" in summary

    rendered = trace_report.render_session(saved)
    assert rendered, "real battle session rendered no tactical overlays"


def test_battle_plan_ignores_infinite_generators(tmp_path):
    consumed = 0

    def infinite():
        nonlocal consumed
        while True:
            consumed += 1
            yield (100, 100)

    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "recordings")
    rec = trace.open_recorder(cfg, farm=1)
    assert rec is not None
    try:
        rec.record_battle_plan("home", quake_spots=infinite(), over_base=infinite(), sides=["nw"])
    finally:
        rec.close()
    assert consumed == 0


def test_render_session_prioritizes_battle_plans_and_errors_over_early_actions(tmp_path):
    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "recordings")
    screens = [_make_screen((20 + i * 10, 80, 40)) for i in range(6)]
    device = _FakeDevice(screens)
    rec = trace.open_recorder(cfg, farm=1, device=device)
    assert rec is not None
    game = Game(device, _make_vision(tmp_path), reference_height=672, ui_scale=1.0, recorder=rec)
    try:
        for _ in range(4):
            game.refresh()
            game.tap(100, 100)
        game.refresh()
        rec.record_battle_plan("home", sides=["ne"], troop_edges={"ne": [(300, 200), (400, 260)]})
        plan_fid = rec.current_frame_id
        game.refresh()
        rec.record_error("deploy_failed", "refused")
        err_fid = rec.current_frame_id
    finally:
        saved = rec.close()

    assert saved is not None and plan_fid and err_fid
    written = trace_report.render_session(saved, max_frames=2)
    stems = {p.stem for p in written}
    assert stems == {plan_fid, err_fid}


def test_commander_pre_spells_keeps_tuner_same_army(tmp_path, monkeypatch):
    from farmbot import commander, tuner

    cfg = Config()
    cfg.bot.history = str(tmp_path / "attacks.csv")
    game = Game(_FakeDevice([_make_screen((40, 110, 40))]), _make_vision(tmp_path), ui_scale=1.0)
    game.refresh()
    commander.new_battle(game)
    commander.note_bar(game, [], {})
    commander.note_pre_spell(game, "lightning_spell", 11)
    monkeypatch.setattr(commander, "read_army", lambda *a, **k: commander.Army(
        units={"dragon": 8, "healer": 4}, spells={"haste_spell": 1}))
    written: list[dict] = []
    monkeypatch.setattr(commander, "write", lambda c, rec: written.append(rec))
    commander.finish(game, cfg, "farming", None, None, 0.9)
    assert written
    after_zap = tuner.army_of(game, written[0])
    before_zap = {"units": {"dragon": 8, "healer": 4}, "spells": {"lightning_spell": 11, "haste_spell": 1},
                  "heroes": [], "unknown": 0, "scrolls": False, "far_quakes": False}
    assert tuner.same_army(before_zap, after_zap)


def test_zh_log_live_caught_phrases():
    from farmbot.zh_log import translate_log

    assert translate_log("Collectors: next in 8 round(s)")[0] == "收集器：8 轮后再采集"
    assert "弓箭手 ×4" in translate_log("Troop bar: troop x4, troop archer x4, spell haste spell x1")[0]
    assert "仍未摧毁" in translate_log("Lightning: 2 on the Air Defense at (742, 415): still standing")[0]
    assert "配兵与此前不一致" in translate_log(
        "Learn from my battles: this battle doesn't count: the army isn't the one from before")[0]
    assert translate_log("Muted the emulator (music volume: 0)")[0] == "已静音模拟器（媒体音量：0）"
    assert translate_log("Stage: 5 troop card(s) from the right corner")[0] == "夜世界下兵：5 张兵种卡从右侧角进场"
    assert translate_log("Builder base: 1 obstacle removed")[0] == "夜世界：已清理 1 个障碍物"
    assert "此前已领取过" in translate_log("Reward links: VOUCHER 50000x Gold: claimed before")[0]
    assert "已掠夺 99% 战利品" in translate_log("Ending battle: 99% of the base's loot taken (Attacking ...)")[0]
    assert translate_log("Game loaded: popup")[0] == "游戏已就绪：弹窗"
    assert translate_log("Back in the home village (after: unknown screen, event chest room)")[0] == (
        "已返回主世界（先前操作：未知界面、活动宝箱）"
    )
    assert translate_log("Search minimums set for your storages: 200,000 gold, 200,000 elixir, 2,000 dark")[0] == (
        "已按当前资源库自动设置搜鱼门槛：金币 200,000，圣水 200,000，黑油 2,000"
    )
    assert translate_log("Search minimums set for Town Hall 10: 400,000 gold, 400,000 elixir, 0 dark")[0] == (
        "已按10本自动设置搜鱼门槛：金币 400,000，圣水 400,000，黑油 0"
    )
    assert translate_log("Builder storages hold 2,500,000 gold, 2,500,000 elixir")[0] == (
        "夜世界资源库容量：金币 2,500,000，圣水 2,500,000"
    )
    assert translate_log("Search: your gold storage is full, so a base isn't judged on that")[0] == (
        "搜鱼过滤：金币库已满，不再按该项筛阵"
    )
    assert translate_log("Upgrades: 23 troops and spells can still be upgraded")[0] == (
        "升级检查：仍有 23 项兵种与法术可继续升级"
    )
    assert translate_log("Upgrades: in the research list, not among the picks: Wall Breaker Squad")[0] == (
        "升级检查：在研究列表中发现未勾选的项：炸弹小队"
    )
    assert translate_log("Drop spells on (585, 411) (random)")[0] == "法术落点：(585, 411)（随机）"
    assert translate_log("Lightning Spell on its time, on (590, 406)")[0] == "按计划释放雷电法术于 (590, 406)"
    assert translate_log("Learn from my battles: this battle with troops in 2 waves (battle 1 of 90)")[0] == (
        "从战斗中学习：本场试验「分 2 波下兵」（第 1/90 场）"
    )
    assert translate_log("Builder base Small Root: Remove for 20000 elixir")[0] == (
        "夜世界清理 小树根：预计消耗 20000 圣水"
    )
    assert translate_log("Builder walls: no free builder")[0] == "夜世界刷墙：无空闲建筑工人"
    assert translate_log("Result: 1 star, 85% damage")[0] == "战果：1 星，摧毁率 85%"
    assert translate_log("Result: 3 stars, 100% damage")[0] == "战果：3 星，摧毁率 100%"
    assert "（2倍显示）" in translate_log("Base 1: gold 659,925, elixir 649,502, dark 8,777 (2x shown)  → attack")[0]
    assert translate_log("Poison: 2 one at a time, 8 s apart")[0] == "毒药法术：依次释放 2 发，每发间隔 8 秒"
    assert translate_log("Freeze: 3 one at a time, 5 s apart")[0] == "冰冻法术：依次释放 3 发，每发间隔 5 秒"
    assert translate_log("MuMu Player starting: MuMu says starting_vm, Android not up")[0].startswith("MuMu 模拟器启动中：")


def test_builder_walls_skip_when_no_free_builder(tmp_path, monkeypatch):
    from farmbot.tasks import builder as builder_tasks
    from farmbot.tasks import village as village_tasks
    from farmbot.tasks.search import Loot

    game = Game(_FakeDevice([_make_screen((40, 80, 40))]), _make_vision(tmp_path), ui_scale=1.0)
    monkeypatch.setattr(game, "has", lambda name: True)
    monkeypatch.setattr(game, "deselect", lambda always=False: False)
    monkeypatch.setattr(game, "zoom_out", lambda **k: True)
    monkeypatch.setattr(village_tasks, "close_all_windows", lambda g: None)
    cfg = Config().builder
    cfg.walls = True
    called = []
    monkeypatch.setattr(builder_tasks, "_upgrade_walls", lambda *a, **k: called.append(1) or (0, None, a[1]))
    monkeypatch.setattr(builder_tasks, "free_builders", lambda g: 0)
    read_called = []
    assert builder_tasks.upgrade_walls(
        game, cfg, lambda: read_called.append(1) or Loot(2_000_000, 2_000_000, 0), {"gold": 0, "elixir": 0}
    ) == 0
    assert not read_called and not called

    monkeypatch.setattr(builder_tasks, "free_builders", lambda g: None)
    builder_tasks.upgrade_walls(
        game, cfg, lambda: Loot(2_000_000, 2_000_000, 0), {"gold": 0, "elixir": 0}, last=True
    )
    assert called == [1, 1]


def test_other_device_reload_scopes_find_to_dialog_region(tmp_path, monkeypatch):
    from farmbot.villageparts import popups

    game = Game(_FakeDevice([_make_screen((40, 80, 40))]), _make_vision(tmp_path), ui_scale=1.0)
    game.refresh()
    monkeypatch.setattr(game, "has", lambda name: True)
    seen_regions = []

    def fake_find(name, threshold=None, region=None):
        seen_regions.append((name, threshold, region))
        return None

    monkeypatch.setattr(game, "find", fake_find)
    assert popups.other_device_reload(game) is None
    assert len(seen_regions) == 1
    _, thresh, reg = seen_regions[0]
    assert thresh == popups.OTHER_DEVICE_LIKE and reg is not None
    h, w = game.screen.shape[:2]
    assert 0 < reg.w < w and 0 < reg.h < h


def test_build_list_names_to_the_end_rescues_missed_row_via_read_row(tmp_path, monkeypatch):
    from farmbot.tasks import build_list, row_names

    img = _make_screen((40, 80, 40))
    game = Game(_FakeDevice([img]), _make_vision(tmp_path), ui_scale=1.0)
    game.refresh()
    fake_row = build_list.Row(kind="gold", price=1200000, x=1151, y=497, h=23)
    monkeypatch.setattr(row_names, "read", lambda g, lst, which, green=False: [(440, "Dark Spell Factory")])
    monkeypatch.setattr(build_list, "rows", lambda g, kinds, lst: [fake_row])
    monkeypatch.setattr(row_names, "read_row", lambda g, row, which="buildings": "X-Bow" if row.y == 497 else None)
    monkeypatch.setattr(build_list, "list_ends_here", lambda g: True)

    result = build_list._names_to_the_end(game, build_list.HOME, "buildings")
    assert result == {"Dark Spell Factory", "X-Bow"}


def test_read_row_clean_bw_rescues_missed_row(tmp_path, monkeypatch):
    from farmbot import redact
    from farmbot.tasks import build_list, row_names

    img = np.full((920, 1177, 3), (60, 45, 35), dtype=np.uint8)
    # Draw crisp white ink inside the expected name band above y=542
    img[510:525, 760:860] = (245, 245, 245)
    game = Game(_FakeDevice([img]), _make_vision(tmp_path), ui_scale=1.0)
    game.refresh()
    calls = []

    def fake_read(area, zoom=1.0):
        calls.append(zoom)
        return [] if len(calls) == 1 else [(None, "X-Bow x 2")]

    monkeypatch.setattr(redact, "read_text", fake_read)
    row = build_list.Row(kind="gold", price=1200000, x=1151, y=542, h=23)
    assert row_names.read_row(game, row, "buildings") == "X-Bow"
    assert calls == [row_names.OCR_ZOOM, 3]


def test_trace_summary_includes_performance_and_retry_sections(tmp_path):
    from farmbot import trace

    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path / "rec")
    cfg.trace.annotate_on_close = False
    rec = trace.TraceRecorder(cfg, root=tmp_path / "rec")
    try:
        rec.record_frame(_make_screen((40, 80, 40)), force=True, ms=240.0)
        rec.record_action("zoom_out", ms=5200.0)
        rec.record_vision("find_all", "buttons/reload", hits=[], ms=310.0)
        rec.record_log("INFO", "farmbot.test", "Upgrades: couldn't read the whole buildings list through")
    finally:
        saved = rec.close()
    assert saved is not None
    md = (saved / "summary.md").read_text(encoding="utf-8")
    assert "## Performance & Latency Breakdown" in md
    assert "`zoom_out` 5.2s" in md
    assert "Slow single vision spikes (>=250ms)" in md
    assert "`buttons/reload` 310ms" in md
    assert "## Notable Retry & Fallback Logs" in md


def test_device_zoom_out_caches_static_pinch_files(monkeypatch):
    from farmbot.device import AdbDevice, PINCH_FILE, RELEASE_FILE
    from farmbot.touch import TouchScreen

    dev = AdbDevice("127.0.0.1:16384", runner=lambda cmd: b"connected to 127.0.0.1:16384")
    dev._size = (860, 672)
    dev._touch = TouchScreen("/dev/input/event4", 672, 860, 24, True, False, 0, 1)
    pushed, shells = [], []
    monkeypatch.setattr(dev, "push_bytes", lambda data, remote: pushed.append(remote))
    monkeypatch.setattr(dev, "shell", lambda *a: shells.append(a) or "")

    assert dev.zoom_out(times=2) is True
    assert pushed == [PINCH_FILE, RELEASE_FILE]
    assert dev.zoom_out(times=1) is True
    assert pushed == [PINCH_FILE, RELEASE_FILE]  # cached: no redundant pushes
    assert len(shells) == 2

    dev.connect()
    assert dev.zoom_out(times=1) is True
    assert pushed == [PINCH_FILE, RELEASE_FILE, PINCH_FILE, RELEASE_FILE]  # re-pushed after reconnect


def test_trace_concurrent_close_and_cap_drop_counting(tmp_path):
    import threading
    import numpy as np
    from farmbot import trace
    from farmbot.config import Config

    before_users = trace._debug_users
    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path)
    cfg.trace.annotate_on_close = False
    rec = trace.TraceRecorder(cfg, tmp_path, farm=1)
    rec._session_cap_bytes = 1  # force immediate cap hit on first frame
    for i in range(4):
        frame = np.full((64, 64, 3), i * 50, np.uint8)
        rec.record_frame(frame, ms=10.0)
    t1 = threading.Thread(target=rec.close)
    t2 = threading.Thread(target=rec.close)
    t1.start()
    t2.start()
    t1.join(timeout=5.0)
    t2.join(timeout=5.0)
    assert trace._debug_users == before_users
    assert rec._stats["frames_dropped"] >= 3


def test_prune_skips_active_session_and_write_summary_survives_truncated_meta(tmp_path):
    from farmbot import trace
    from farmbot.config import Config

    cfg = Config()
    cfg.trace.mode = "full"
    cfg.trace.folder = str(tmp_path)
    cfg.trace.max_mb = 10
    cfg.trace.keep_days = 1
    cfg.trace.annotate_on_close = False
    rec = trace.TraceRecorder(cfg, tmp_path, farm=1)
    active = rec.session_dir
    assert active is not None and active.is_dir()
    try:
        # Even with keep_days=0 / max_mb=1, active session must never be pruned.
        assert trace.prune_recordings(tmp_path, max_mb=1, keep_days=0) == 0
        assert active.is_dir()
    finally:
        rec.close()
    # Truncated meta.json must not crash write_summary.
    (active / "meta.json").write_text("{bad json", encoding="utf-8")
    summary = trace.write_summary(active)
    assert summary.is_file() and "# Trace Summary:" in summary.read_text(encoding="utf-8")


def test_export_bundle_redacts_json_safely_and_reuses_frame_areas(tmp_path, monkeypatch):
    import zipfile
    from farmbot import redact as redact_mod

    session = tmp_path / "20270102-120000_farm1_full"
    (session / "frames").mkdir(parents=True)
    (session / "annotated").mkdir(parents=True)
    (session / "meta.json").write_text(json.dumps({"session_id": session.name, "note": "SecretPlayer"}), encoding="utf-8")
    events = [
        {"seq": 1, "t": 0.1, "type": "log", "msg": "Account: profile SecretPlayer"},
        {"seq": 2, "t": 0.2, "type": "log", "msg": "Account name read as SecretPlayer"},
        {"seq": 3, "t": 0.3, "type": "log", "msg": "Renamed? another profile has that name: keeping SecretPlayer"},
    ]
    (session / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    (session / "summary.md").write_text("# Summary\nPlayer: SecretPlayer\n", encoding="utf-8")
    img = _make_screen((40, 80, 120))
    imagefile.write(session / "frames" / "f000001.webp", img)
    imagefile.write(session / "annotated" / "f000001.webp", img)

    block_calls = []

    def fake_block(image, library=None):
        block_calls.append(image.shape)
        return redact_mod.Blocked([("text", (0, 0, 20, 20))], [])

    monkeypatch.setattr(redact_mod, "block", fake_block)
    out = trace_report.export_bundle(session, redact=True, render=False)
    assert len(block_calls) == 1  # raw frame redacted once; annotated frame reused its areas
    with zipfile.ZipFile(out) as zf:
        raw_events = zf.read(f"{session.name}/events.jsonl").decode("utf-8").splitlines()
        assert len(raw_events) == 3
        for line in raw_events:
            parsed = json.loads(line)  # must remain strictly valid JSONL
            assert "SecretPlayer" not in parsed["msg"]
        meta_parsed = json.loads(zf.read(f"{session.name}/meta.json").decode("utf-8"))
        assert meta_parsed["redacted"] is True and "SecretPlayer" not in meta_parsed["note"]
        assert "SecretPlayer" not in zf.read(f"{session.name}/summary.md").decode("utf-8")


def test_render_session_zero_max_frames_and_bad_battle_plan_targets(tmp_path):
    session = tmp_path / "s"
    (session / "frames").mkdir(parents=True)
    img = _make_screen((20, 30, 40))
    imagefile.write(session / "frames" / "f000001.webp", img)
    (session / "events.jsonl").write_text(
        json.dumps({"seq": 1, "t": 0.1, "type": "action", "kind": "tap", "ref": [10, 10], "frame_id": "f000001"}) + "\n",
        encoding="utf-8",
    )
    assert trace_report.render_session(session, max_frames=0) == []
    out = trace_report.annotate_frame(img, [{"type": "battle_plan", "targets": {"castle": {"x": 1}, "storage": 42}}],
                                      frame_id="f000001")
    assert out.shape == img.shape


def test_cli_cmd_run_rejects_instance_claimed_elsewhere(tmp_path, monkeypatch, capsys):
    import argparse
    from farmbot import claims, cli

    cfg_path = tmp_path / "farmbot.toml"
    cfg_path.write_text("[search]\nmaintain_only = true\n", encoding="utf-8")
    monkeypatch.setattr(claims, "claim", lambda name, farm, **kw: 2)
    monkeypatch.setattr(cli, "_device", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("should not connect")))
    args = argparse.Namespace(config=str(cfg_path), farm=1, max_attacks=1, trace=None, serial=None)
    assert cli.cmd_run(args) == 1
    assert "farm 2" in capsys.readouterr().err


def test_packaging_build_nested_licenses_and_languages_ready(tmp_path, monkeypatch):
    import importlib.metadata
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packaging"))
    import build

    app = tmp_path / "app"
    app.mkdir()
    src_root = tmp_path / "site"
    f1 = src_root / "numpy-2.0.dist-info" / "licenses" / "LICENSE.txt"
    f2 = src_root / "numpy-2.0.dist-info" / "licenses" / "openblas" / "LICENSE.txt"
    for f, txt in ((f1, "root"), (f2, "sub")):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt, encoding="utf-8")

    class _FakePath:
        def __init__(self, rel: Path, full: Path):
            self.parts = rel.parts
            self.name = rel.name
            self._full = full

        def locate(self):
            return self._full

    class _FakeDist:
        files = [
            _FakePath(Path("numpy-2.0.dist-info/licenses/LICENSE.txt"), f1),
            _FakePath(Path("numpy-2.0.dist-info/licenses/openblas/LICENSE.txt"), f2),
        ]

    monkeypatch.setattr(importlib.metadata, "distribution", lambda pkg: _FakeDist())
    build.add_licenses(app)
    assert (app / "licenses" / "numpy" / "LICENSE.txt").read_text(encoding="utf-8") == "root"
    assert (app / "licenses" / "numpy" / "openblas" / "LICENSE.txt").read_text(encoding="utf-8") == "sub"


def test_trace_handles_numpy_values_and_non_dict_meta_and_text_split_monotonic(tmp_path):
    from farmbot import text
    from farmbot.config import Config

    cfg = Config()
    cfg.trace.mode = "blackbox"
    cfg.trace.folder = str(tmp_path)
    cfg.trace.annotate_on_close = False
    rec = trace.TraceRecorder(cfg, root=tmp_path, farm=1)
    try:
        rec.record_vision("read_number", "fonts/loot", value=np.int64(12345), ms=np.float32(3.5))
        rec.record_phase("Scanning", extra_path=tmp_path / "x")
        saved = rec.trigger_snapshot(reason="manual", detail="numpy_test")
        assert saved is not None
        events = trace.read_events(saved)
        assert any(e.get("value") == 12345 for e in events)
        assert (saved / "summary.md").is_file()
    finally:
        rec.close()

    # Valid non-dict meta.json does not crash list_sessions().
    bad_dir = tmp_path / "20270102-000001_farm1_full"
    bad_dir.mkdir()
    (bad_dir / "meta.json").write_text("[]", encoding="utf-8")
    sessions = trace.list_sessions(tmp_path, limit=10)
    assert any(s["session_id"] == bad_dir.name for s in sessions)

    # Thin 1x8 mask split in text._split_joined emits strictly increasing x offsets.
    thin = np.ones((1, 8), dtype=np.uint8) * 255
    parts = text._split_joined([(10, thin)])
    xs = [x for x, _ in parts]
    assert xs == sorted(xs) and len(xs) == len(set(xs))

