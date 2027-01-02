"""The window's parts (farmbot/guiparts), moved out of farmbot/gui.py:
farmbot.gui keeps every name, and what tests replace there still reaches the
code that reads it."""

import ast
import importlib
from pathlib import Path

import pytest

PARTS = sorted(p for p in (Path(__file__).parent.parent / "farmbot" / "guiparts").glob("*.py") if p.stem != "__init__")
# Replaced on farmbot.gui itself by tests: code reading one stays in gui.py (add to these when a test replaces another).
REPLACED = {"notice", "undo_notice", "Confirm", "ReviewDialog", "HAND_OFF_POLL"}


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_a_part_reads_no_name_replaced_on_the_window_module(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    read = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    assert not read & REPLACED, f"farmbot.gui.{read & REPLACED} replaced in a test wouldn't reach {path.name}"


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_every_name_a_part_defines_is_on_the_window_module(path):
    gui = pytest.importorskip("farmbot.gui")  # (needs PySide6)
    part = importlib.import_module(f"farmbot.guiparts.{path.stem}")
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        names = [node.name] if isinstance(node, (ast.ClassDef, ast.FunctionDef)) else \
            [t.id for t in ast.walk(node) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)]
        for name in set(names) - {"log"}:
            assert getattr(gui, name) is getattr(part, name), f"farmbot.gui.{name}"


def test_a_tab_moving_after_its_badge_went_is_no_error():
    """"Internal C++ object (InfoBadge) already deleted", once a mistake was put right."""
    pytest.importorskip("farmbot.gui")
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QWidget
    from shiboken6 import delete

    from farmbot.gui import create_app
    from farmbot.guiparts.pages import TabBadge

    app = create_app()  # noqa: F841 (kept while the test runs)
    page = QWidget()
    page.tabs = tabs = QWidget(page)
    tab = QWidget(tabs)
    page.show()
    kept = TabBadge(page, tab)
    delete(kept.badge)
    assert kept.eventFilter(tab, QEvent(QEvent.Move)) is False  # (one still on its way to it)
    page.close()


def test_upgradable_load_caches_and_invalidates_on_save(tmp_path, monkeypatch):
    from farmbot import townhall, upgradable

    p = tmp_path / "acc.upgradable.json"
    v = townhall.Village(town_hall=10, buildings={townhall.LABORATORY: (8, 1)})
    upgradable.save(p, "buildings", v, {"Cannon"}, "2027-01-01")
    reads = 0
    real_read_text = Path.read_text

    def counting_read(self, *args, **kwargs):
        nonlocal reads
        if self == p:
            reads += 1
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counting_read)
    assert "buildings" in upgradable.load(p)
    assert "buildings" in upgradable.load(p)
    assert reads == 1
    upgradable.save(p, "buildings", v, {"Archer Tower"}, "2027-01-02")
    assert upgradable.load(p)["buildings"].names == frozenset({"Archer Tower"})


def test_village_dialog_handles_unparseable_export_and_unit_tile_caches_style(tmp_path, monkeypatch):
    pytest.importorskip("farmbot.gui")
    import json
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QWidget

    from farmbot.gui import create_app
    from farmbot.guiparts.dialogs import VillageDialog, _UnitTile

    app = create_app()  # noqa: F841
    parent = QWidget()
    bad_export = tmp_path / "bad.village.json"
    bad_export.write_text(json.dumps({"export": {"buildings": []}, "read_on": "2027-01-01"}), encoding="utf-8")
    dlg = VillageDialog(bad_export, parent)
    dlg.close()

    tile = _UnitTile(4000000, "Barbarian", 1, QPixmap(16, 16), lambda *_: None)
    styles = []
    real_ss = tile.setStyleSheet
    monkeypatch.setattr(tile, "setStyleSheet", lambda s: (styles.append(s), real_ss(s)))
    tile.set_count(0)  # unchanged from initial 0 -> no QSS reparse
    assert styles == []
    tile.set_count(3)
    tile.set_count(3)
    assert len(styles) == 1
    parent.close()


def test_settings_dialogs_suggested_batching_archetype_guard_and_dashboard_stale(tmp_path, monkeypatch):
    pytest.importorskip("farmbot.gui")
    import time
    from PySide6.QtCore import Qt

    from farmbot import archetypes, gui, townhall
    from farmbot.gui import FarmbotWindow, create_app

    app = create_app()
    window = FarmbotWindow(str(tmp_path / "farmbot.toml"))
    try:
        # Modeless dialogs set WA_DeleteOnClose and replace previous dialog cleanly.
        window.show_suggested_table()
        first = window._dialog
        assert first.testAttribute(Qt.WA_DeleteOnClose)
        window.show_suggested_table()
        assert window._dialog is not first
        window._dialog.close()

        # _suggested_minimums batches 3 field updates into a single _changed() call.
        window.show_page("Home village", "bases", soon=False)
        changed_calls = 0
        real_changed = window._changed

        def count_changed(*a, **kw):
            nonlocal changed_calls
            changed_calls += 1
            return real_changed(*a, **kw)

        monkeypatch.setattr(window, "_changed", count_changed)
        window._suggested_minimums()
        assert changed_calls == 1

        # _apply_archetype skips success toast when _autosave() returns False.
        toasts = []
        monkeypatch.setattr(gui, "undo_notice", lambda *a, **kw: toasts.append(a))
        monkeypatch.setattr(window, "_autosave", lambda: False)
        window._apply_archetype(archetypes.ARCHETYPES[0])
        assert toasts == []

        # Dashboard stale warning updates even when all builders are idle.
        now = time.time()
        fresh_v = townhall.Village(town_hall=10, timestamp=int(now - 60),
                                   buildings={townhall.BUILDERS_HUT: (1, 5)})
        stale_v = townhall.Village(town_hall=10, timestamp=int(now - window.VILLAGE_DATA_OLD - 3600),
                                   buildings={townhall.BUILDERS_HUT: (1, 5)})
        cur = [fresh_v]
        monkeypatch.setattr(window, "current_village", lambda: cur[0])
        window._show_upgrades()
        assert "start the bot to read it again" not in window.upgrades_read.text()
        cur[0] = stale_v
        window._show_upgrades()
        assert "start the bot to read it again" in window.upgrades_read.text()
        app.processEvents()
    finally:
        window.close()


def test_tour_delete_on_close_cursor_restore_and_launch_emulator_default_once(tmp_path):
    pytest.importorskip("farmbot.gui")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from farmbot.gui import FarmbotWindow, create_app
    from farmbot.tour import OnboardingDialog

    app = create_app()
    window = FarmbotWindow(str(tmp_path / "farmbot.toml"))
    try:
        dlg = OnboardingDialog(window)
        assert dlg.testAttribute(Qt.WA_DeleteOnClose)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        dlg._cursor_waiting = True
        dlg.close()
        app.processEvents()
        assert not dlg._cursor_waiting
        assert QApplication.overrideCursor() is None
    finally:
        window.close()


def test_bind_toggles_batches_into_single_callback_and_roll_drop_ends_follow(monkeypatch):
    pytest.importorskip("farmbot.gui")
    from types import SimpleNamespace
    from PySide6.QtWidgets import QWidget

    from farmbot.gui import create_app
    from farmbot.guiparts.bindings import bind_toggles
    from farmbot.guiparts.cards import Roll
    from farmbot.guiparts.controls import toggle_button

    app = create_app()  # noqa: F841
    buttons = {h: toggle_button(f"{h:02d}") for h in range(24)}
    binding = bind_toggles(buttons)
    hits = 0

    def on_change(*_):
        nonlocal hits
        hits += 1

    binding.connect(on_change)
    binding.set(list(range(24)))
    assert hits == 1 and binding.get() == list(range(24))
    binding.set(list(range(24)))
    assert hits == 1  # unchanged set emits 0 callbacks

    # Interrupted Roll.drop() must finish page scroll-following and schedule deleteLater().
    w = QWidget()
    w.roll = None
    w.roll_bounds = (0, 16777215)
    roll = Roll.__new__(Roll)
    events = []
    roll.cards = {w: (0, 40, True)}
    roll.moving = SimpleNamespace(stop=lambda: events.append("stop"))
    roll.page = SimpleNamespace(follow_end=lambda: events.append("follow_end"))
    roll.on = SimpleNamespace(slide_end=lambda: events.append("slide_end"))
    roll.deleteLater = lambda: events.append("deleteLater")
    roll.drop(w)
    assert events == ["stop", "follow_end", "slide_end", "deleteLater"]


def test_playmodes_load_caches_by_mtime_and_pictures_caches_lookalike(tmp_path, monkeypatch):
    pytest.importorskip("farmbot.gui")
    import numpy as np

    from farmbot import catalog, playmodes
    from farmbot.geometry import Rect
    from farmbot.gui import FarmbotWindow, create_app

    p = tmp_path / "modes.json"
    store = playmodes.Store(p, active="Farm", modes={"Farm": {"set": {}}}, given=[])
    store.save()
    reads = 0
    real_read_text = Path.read_text

    def counting_read(self, *args, **kwargs):
        nonlocal reads
        if self == p:
            reads += 1
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counting_read)
    s1 = playmodes.load(p)
    s1.modes["Mutated"] = {}
    s2 = playmodes.load(p)
    assert reads == 1 and "Mutated" not in s2.modes
    s2.active = "Other"
    s2.modes["Other"] = {"set": {}}
    s2.save()
    assert playmodes.load(p).active == "Other"

    # Typing a variant name must not re-run catalog.lookalike_score for the same image + selection.
    app = create_app()
    window = FarmbotWindow(str(tmp_path / "farmbot.toml"))
    try:
        window.show_page("Settings", "pictures", soon=False)
        img = np.full((300, 400, 3), 80, dtype=np.uint8)
        window.canvas.set_image(img)
        score_calls = 0

        def fake_score(image, crop):
            nonlocal score_calls
            score_calls += 1
            return 0.2

        monkeypatch.setattr(catalog, "lookalike_score", fake_score)
        window.canvas.select(Rect(20, 20, 60, 40))
        window.variant_name.setText("a")
        window.variant_name.setText("ab")
        window.variant_name.setText("abc")
        assert score_calls == 1
        window.canvas.select(Rect(30, 30, 70, 50))
        assert score_calls == 2
        app.processEvents()
    finally:
        window.close()


def test_cycle44_canvas_to_pixmap_castle_armies_and_pages_safety(monkeypatch):
    pytest.importorskip("farmbot.gui")
    import numpy as np
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtWidgets import QLabel, QWidget
    from shiboken6 import delete

    from farmbot import castle
    from farmbot.geometry import Rect
    from farmbot.gui import create_app
    from farmbot.guiparts.canvas import CropCanvas, RedactEditor
    from farmbot.guiparts.looks import to_pixmap
    from farmbot.guiparts.pages import Page, TabbedPage
    from farmbot.guiparts.pickers import CastleArmies

    app = create_app()  # noqa: F841
    # to_pixmap handles empty, grayscale, BGR, and BGRA safely.
    assert to_pixmap(np.zeros((0, 0, 3), dtype=np.uint8)).isNull()
    assert to_pixmap(np.full((12, 20), 128, dtype=np.uint8)).size().width() == 20
    assert to_pixmap(np.full((12, 20, 4), 128, dtype=np.uint8)).size().height() == 12
    assert to_pixmap(np.full((12, 20, 3), 128, dtype=np.uint8)).size().width() == 20

    # CropCanvas and RedactEditor tolerate 0x0 size, out-of-range selected, and defer _render during drag.
    img = np.full((100, 160, 3), 90, dtype=np.uint8)
    cc = CropCanvas()
    cc.resize(0, 0)
    cc.set_image(img)
    assert cc._frame()[1] == 0.0 and cc._to_image(QPoint(5, 5)) == QPoint(0, 0)

    ed = RedactEditor()
    ed.resize(0, 0)
    ed.set_image(img, [("name", Rect(10, 10, 30, 20))])
    assert ed._frame()[1] == 0.0 and ed.hit(QPoint(5, 5)) == (None, None)
    ed.resize(320, 200)
    ed.selected = 99
    assert ed.hit(QPoint(5, 5)) == (None, None)
    renders = 0
    real_render = ed._render

    def count_render():
        nonlocal renders
        renders += 1
        return real_render()

    monkeypatch.setattr(ed, "_render", count_render)
    ed.selected = 0
    ed._drag = ("move", QPoint(10, 10), Rect(10, 10, 30, 20), False)
    ed.areas[0] = ("name", Rect(20, 20, 30, 20))
    ed._dirty = True
    assert renders == 0
    assert ed.view() is not None and renders == 1

    # CastleArmies: _copy_up on last level is safe; binding enable/disable preserves last-level disabled state
    # and does not leave copy_button stuck disabled after toggling parent enabled state.
    ca = CastleArmies(castle.CASTLES[:3], {})
    last_lv = list(ca.castles)[-1]
    first_lv = list(ca.castles)[0]
    ca.show_level(last_lv)
    ca._copy_up()  # no IndexError
    b = ca.binding()
    b.enable(False)
    ca.show_level(first_lv)
    b.enable(True)
    assert ca.copy_button.isEnabled()
    ca.show_level(last_lv)
    b.enable(True)
    assert not ca.copy_button.isEnabled()

    # TabbedPage.show_tab ignores unknown key; Page.follow_to skips deleted widgets.
    tp = TabbedPage("t", "T", "S")
    tp.tab("a", "A")
    tp.show_tab("missing")
    assert tp.current == "a"
    page = Page("p", "P")
    lbl = QLabel("hi")
    page.layout_.addWidget(lbl)
    page.follow(lbl)
    delete(lbl)
    page.follow_to(0.5)


def test_cycle44_making_undo_prefilled_fold_and_busy_single_changed(tmp_path, monkeypatch):
    pytest.importorskip("farmbot.gui")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel

    from farmbot.gui import FarmbotWindow, create_app
    from farmbot.guiparts.cards import FoldCard

    app = create_app()
    window = FarmbotWindow(str(tmp_path / "farmbot.toml"))
    try:
        # _undo_tab removes pickers and preset_errors registered during a failed tab step.
        window.pickers = getattr(window, "pickers", {})
        window.pickers["fake.pick"] = object()
        window.preset_errors["fake.preset"] = QLabel("err")
        body = window.pages["Dashboard"]
        added = {k: [] for k in (*window._BY_PATH, *window._REGISTERS)}
        added["pickers"].append("fake.pick")
        added["preset_errors"].append("fake.preset")
        window._undo_tab(body, body.layout_.count(), added)
        assert "fake.pick" not in window.pickers and "fake.preset" not in window.preset_errors

        # _filling tolerates a FoldCard that was already filled synchronously.
        fc = FoldCard(window.start_button.icon(), "Test fold")
        fc.fill = lambda: None
        making = window._filling(fc)
        fc.fill_now()
        window._make_all(making)
        assert making not in window._making

        # Clicking the "When every builder is busy" segmented control fires _changed() once, not 3x.
        window.show_page("Home village", "upgrades", soon=False)
        changed = 0
        real_changed = window._changed

        def count_changed(*a, **kw):
            nonlocal changed
            changed += 1
            return real_changed(*a, **kw)

        monkeypatch.setattr(window, "_changed", count_changed)
        seg = window.bindings["upgrade.wake_up"].widgets[0]
        seg.items["pause"].click()
        assert changed == 1

        # settings_index() returns cached list between identical states and invalidates after _changed().
        idx1 = window.settings_index()
        idx2 = window.settings_index()
        assert idx1 is idx2
        window._changed(save=False)
        assert window.settings_index() is not idx1

        # _whats_new dialog sets WA_DeleteOnClose and replaces any open previous instance.
        window._whats_new(force=True)
        first = window._whats_new_dialog
        assert first is not None and first.testAttribute(Qt.WA_DeleteOnClose)
        window._whats_new(force=True)
        assert window._whats_new_dialog is not first
        window._whats_new_dialog.close()
        app.processEvents()
    finally:
        window.close()


def test_cycle50_gui_fixes_and_dialogs(tmp_path):
    pytest.importorskip("farmbot.gui")
    from PySide6.QtCore import Qt

    from farmbot import i18n, snapshots, townhall
    from farmbot.config import Config
    from farmbot.gui import FarmbotWindow, create_app
    from farmbot.guiparts.controls import ControlsMixin
    from farmbot.guiparts.dialogs import ArmyBuilderDialog, HistoryDialog, SetupAssistantDialog

    app = create_app()
    assert ControlsMixin._holds({"search.lower_after": "0"}, "search.lower_after", True) is False
    assert ControlsMixin._holds({"notify.telegram_token": "   "}, "notify.telegram_token", True) is False
    assert ControlsMixin._holds({"notify.telegram_token": "123:abc"}, "notify.telegram_token", True) is True

    window = FarmbotWindow(str(tmp_path / "farmbot.toml"))
    try:
        # Float percent string in walls.keep_gold does not crash _show_shares().
        window.show_page("Home village", "upgrades", soon=False)
        window._show_shares({"walls.keep_gold": "12.5", "storage.gold": "8500000"})

        # Out-of-range millisecond village.timestamp does not crash _show_upgrades().
        bad_v = townhall.Village(town_hall=12, timestamp=1700000000000)
        window._village_cache = {None: bad_v}
        window.current_village = lambda: bad_v
        window._show_upgrades()

        # Invalid FoldCard setting (bot.obstacles_every_hours) populates first_error & error label.
        window.show_page("Home village", "village", soon=False)
        window.bindings["bot.obstacles_every_hours"].set("999")
        window._changed(save=False)
        assert window.first_error is not None and window.error_places
        assert "bot.obstacles_every_hours" in window.preset_errors and window.preset_errors["bot.obstacles_every_hours"].text()
        window.bindings["bot.obstacles_every_hours"].set("24")
        window._changed(save=False)

        # update_card includes "What's new" in its managed controls.
        window.show_page("Settings", "app", soon=False)
        assert len(window.update_card.controls) == 3

        # SetupAssistantDialog aligns each change with its own reason across sorted sections.
        dlg = SetupAssistantDialog(Config(), 12, window.cards, window)
        dlg.th_box.setCurrentIndex(11)
        dlg.goal_box.setCurrentIndex(0)
        dlg.builder_check.setChecked(True)
        dlg._show_changes()
        preview = dlg.preview_label.text()
        why_by_path = {path: reason for path, _, _, reason in dlg.changes}
        # Verify builder.upgrade and bot.mode each carry their own reason (no cross-section zip mismatch).
        bullets = [b for b in preview.split("•  ") if b.strip()]
        mode_bullet = next((b for b in bullets if "auto" in b.lower() and "mode" in b.lower()), "")
        if mode_bullet and why_by_path.get("bot.mode"):
            assert why_by_path["bot.mode"] in mode_bullet
            assert why_by_path.get("builder.upgrade", "") not in mode_bullet
        upgrade_bullets = [b for b in bullets if "Upgrade" in b]
        assert any(why_by_path["builder.upgrade"] in b for b in upgrade_bullets)
        assert preview and dlg.yesButton.isEnabled()
        dlg.done(0)

        # HistoryDialog with 25 snapshots stays bounded in height.
        snaps = [snapshots.Snapshot(1700000000 + i * 60, f"Snap {i}", {"a.b": i}) for i in range(25)]
        hdlg = HistoryDialog(snaps, window)
        assert hdlg.sizeHint().height() < 800
        hdlg.done(0)

        # ArmyBuilderDialog searches localized zh-CN names too.
        prev_lang = i18n.current()
        try:
            i18n.use("zh-CN")
            ab = ArmyBuilderDialog([], None, tmp_path, window)
            ab._apply_filter("飞龙")
            visible = [t.name for _k, _h, _w, _g, tiles in ab._sections for t in tiles if not t.isHidden()]
            assert any("Dragon" in n for n in visible)
            ab.done(0)
        finally:
            i18n.use(prev_lang)
        app.processEvents()
    finally:
        window.close()


def test_cycle52_p0_and_lifecycle(tmp_path, monkeypatch):
    pytest.importorskip("farmbot.gui")
    import os

    from farmbot.config import Config, load_config, save_config
    from farmbot.gui import FarmbotWindow, create_app

    cfg = Config()
    cfg.bot.claim_rewards = True
    cfg.bot.claim_shop_gift = False
    path = tmp_path / "farmbot.toml"
    save_config(cfg, path)

    app = create_app()
    window = FarmbotWindow(str(path))
    try:
        # P0-1: _open_recordings works without NameError: os and catches OSError.
        opened = []
        monkeypatch.setattr(os, "startfile", lambda p: opened.append(p))
        window._open_recordings()
        assert len(opened) == 1
        monkeypatch.setattr(os, "startfile", lambda p: (_ for _ in ()).throw(OSError("denied")))
        window._open_recordings()

        # P0-2: Lazy non-tabbed Reward links hydrates from _pending and saves edits.
        window.show_page("Reward links", soon=False)
        assert window.bindings["bot.claim_rewards"].get() is True
        assert "bot.claim_rewards" not in window._pending
        window.bindings["bot.claim_shop_gift"].set(True)
        assert window.collect()["bot.claim_shop_gift"] is True
        assert window._autosave() is True
        assert load_config(path).bot.claim_shop_gift is True

        # P0-3: Stale "finished" event while a new run is alive does not disable Stop or mark Stopped.
        from farmbot.gui import describe_status

        window.thread = type("_Alive", (), {"is_alive": lambda self: True})()
        window.stop_button.setEnabled(True)
        running_status = describe_status("Attacking")
        window._show_status(running_status)
        window.events.put(("finished", None))
        window._poll()
        assert window.stop_button.isEnabled() is True
        assert window.status_now.state == running_status.state
        window.thread = None

        # P1-4: closeEvent stops timers, detaches focusChanged, and prevents post-close _apply_web restart.
        window.config.web.enabled = True
        window.close()
        assert not window.poll_timer.isActive()
        assert not window.clock_timer.isActive()
        assert not window.update_timer.isActive()
        assert not window.upgrades_timer.isActive()
        assert not window.farms_page.timer.isActive()
        window._apply_web()
        assert window.web_server is None
    finally:
        window.thread = None
        if not window._closing:
            window.close()


def test_static_search_finds_zh_cn_unbuilt_settings_without_building_all_pages(tmp_path, monkeypatch):
    """Ctrl+F searches translated zh-CN titles/descriptions on unbuilt lazy pages via skeletons.json."""
    pytest.importorskip("qfluentwidgets")
    from farmbot import i18n, skeleton
    from farmbot.config import Config, save_config
    from farmbot.gui import FarmbotWindow, create_app

    app = create_app()
    monkeypatch.setattr(FarmbotWindow, "IDLE_BEFORE_PAGES", 1e9)
    prev_lang = i18n.current()
    window = None
    try:
        cfg_path = tmp_path / "farmbot.toml"
        cfg = Config()
        cfg.bot.language = "zh-CN"
        save_config(cfg, cfg_path)
        i18n.use("zh-CN")
        window = FarmbotWindow(str(cfg_path))
        assert "Home village" in window._lazy
        window.find_setting.search("先开路")
        app.processEvents()
        # Searching must NOT trigger building all unbuilt lazy pages.
        assert window.find_setting.looking is False
        assert "Home village" in window._lazy
        assert any(isinstance(v, skeleton.StaticSetting) and v.path == "attack.funnel"
                   for v in window.find_setting.found.values())
        # Picking one static match builds ONLY the target page/tab, leaving other lazy pages untouched.
        label = next(k for k, v in window.find_setting.found.items()
                     if isinstance(v, skeleton.StaticSetting) and v.path == "attack.funnel")
        window.find_setting._picked(label)
        for _ in range(80):
            app.processEvents()
            if not window.is_making():
                break
        assert "Home village" in window.pages
        assert "Builder base" in window._lazy
    finally:
        if window is not None and not window._closing:
            window.close()
        i18n.use(prev_lang)
