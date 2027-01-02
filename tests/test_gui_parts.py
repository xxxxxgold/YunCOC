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
