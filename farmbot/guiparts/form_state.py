"""The settings and the window kept the same: loaded, changed, greyed out, found and saved."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget
from qfluentwidgets import InfoBadge, InfoBadgePosition
from shiboken6 import isValid

from farmbot import accounts, diag, gamedata, i18n, instances, skeleton, townhall, upgradable
from farmbot.config import unreachable_minimums, unreachable_note
from farmbot.form import apply_form, BY_PATH, form_values, used_minimums, validate
from farmbot.guiparts.bindings import _busy_notes, Binding
from farmbot.guiparts.cards import (_fold_of, _folded_in, _hide_locked_folds, _refit_soon, _show_card, Card,
                                    card_title, FoldCard, ListCard, MoreCard)
from farmbot.guiparts.looks import tint
from farmbot.guiparts.pages import Page, TabBadge, TabbedPage
from farmbot.guiparts.settings_page import THEMES
from farmbot.i18n import tr
from farmbot.look import BAD, MUTED

log = logging.getLogger("farmbot.gui")  # (its lines keep the name they had in gui.py)

# Pages of before 1.16, still named by older log links and notes: (page, tab) -> where it is now (None: any tab).
MOVED_PAGES = {("Advanced", None): ("Settings", None), ("When to play", None): ("How it plays", "hours"),
               ("Like a person", None): ("How it plays", "person")}


def place_now(name: str, tab: str | None = None) -> tuple[str, str | None]:
    """The page and tab that ``name`` and ``tab`` are now (a page renamed or joined to another)."""
    new, new_tab = MOVED_PAGES.get((name, None), (name, tab))
    return new, new_tab or tab


class FormStateMixin:
    """The form's state (a part of :class:`farmbot.gui.FarmbotWindow`)."""

    # ------------------------------------------------------------ form state
    def collect(self) -> dict[str, Any]:
        # Every setting: those of pages not built yet as kept (and while one is being built, too).
        return {**{path: b.get() for path, b in self.bindings.items()}, **self._pending}

    def _load(self) -> None:
        self._loading = True
        self._timings = None  # (another farm's, perhaps)
        self._village_for = ()  # (and its village export)
        for path, value in form_values(self.config).items():
            if path in self.bindings:
                self.bindings[path].set(value)
            # On a page or tab not built yet, or only half: kept as its box would give it back (the kept one is
            # saved until the tab is done: an account's or mode's old one went into the next one's settings).
            if path in self._pending or path not in self.bindings and (self._lazy or self._unbuilt_tabs()):
                kind = BY_PATH[path].kind if path in BY_PATH else ""
                self._pending[path] = str(value) if kind in ("int", "instance") and isinstance(value, int) else value
        self._loading = False
        self._fit_search_minimums()  # this account's Town Hall's, if known and never set by hand
        self._adopt_army()
        self._show_army()  # (not on the form: shown from the settings)
        self._show_archetypes()
        self._show_learned()
        self._watch_army_file()  # (this account's: only a newer army in it is taken)

    def _binding_changed(self, *_) -> None:
        self._changed()

    def _changed(self, save: bool = True) -> None:
        if self._loading:
            return
        self._sync_mirrors()
        form = self.collect()
        values, errors = validate(form)
        if any(path in self._pending for path in errors):
            # A mistake on a page not built yet: built now, so its red text and badge show.
            self.build_all_pages()
            return  # (each built page went through here again)
        self.has_errors = bool(errors)
        self._show_shares(form)
        if (not self._running() and self.status_now.state == "ready" and not errors
                and self.status_now.headline == "Ready to farm"):
            # What Start will do, so a quick look shows if it's set right.
            self._show_ready(values)
        for path, card in self.cards.items():
            card.show_error(errors.get(path))
        for path, cards in self.mirror_cards.items():
            for card in cards:
                card.show_error(errors.get(path))
        self._show_human(form)
        self._show_folds(form)
        self._show_battle_end(form)
        self._show_plan(form, values)
        for path, label in self.preset_errors.items():  # (on pages built when first opened)
            show = path in errors
            label.setText(f"⚠  {errors[path]}" if show else "")
            if label.isVisible() != show:
                label.setVisible(show)
                _refit_soon(label)
        if hasattr(self, "hours_error"):
            self.hours_error.setText(f"⚠  {errors['schedule.active_hours']}" if "schedule.active_hours" in errors
                                     else "")
            self.hours_error.setVisible("schedule.active_hours" in errors)
        minimums = used_minimums(values)
        for k, v in unreachable_minimums(minimums).items():
            path = f"search.min_{k}"
            if path not in errors:
                note = unreachable_note(k, v, values.get("search.match_any", False) and len(minimums) > 1)
                for card in [self.cards.get(path), *self.mirror_cards.get(path, [])]:
                    if card is not None:
                        card.show_warning(note)
        mode = form.get("bot.mode")
        builder_mode = mode == "builder" or (mode == "auto" and (self.auto_village or form.get("bot.auto_first"))
                                             == "builder")
        self.home_panel.setVisible(not builder_mode)
        self.builder_panel.setVisible(builder_mode)
        enabled: dict[int, tuple[Binding, bool]] = {}  # a control under several switches needs them all
        shows: dict[int, tuple[QWidget, bool]] = {}  # a card under several switches needs them all, too
        for controller, things, when in self.shown:
            on = self._holds(form, controller, when)
            for card in filter(None, map(self._thing, things)):
                shows[id(card)] = (card, shows.get(id(card), (card, True))[1] and on)
        wrong = [card for card in map(self._card_of, errors) if card is not None]
        rolled: list[tuple[QWidget, bool]] = []  # (those in view, when it's you who switched them)
        for card, on in shows.values():  # (a setting with a mistake stays in view, to be put right: Start waits for it)
            _show_card(card, on or any(card is w or card.isAncestorOf(w) for w in wrong), "switch",
                       rolled if save else None)
        for controller, bindings, when in self.dependents:
            on = self._holds(form, controller, when)
            for b in bindings:
                enabled[id(b)] = (b, enabled.get(id(b), (b, True))[1] and on)
        for b, on in enabled.values():
            b.enable(on)
        self._show_locked(form, values)  # after: what's locked stays greyed out
        self._roll(rolled)
        self.start_button.setEnabled(not errors and (not self._running() or self.pause_event.is_set()))
        self._show_big_buttons()
        if form.get("bot.theme") in THEMES and form.get("bot.theme") != self._theme:
            self._apply_theme(form.get("bot.theme"))
        self._language_changed(form.get("bot.language"))
        self._show_error_places(errors)
        if not errors:
            self.save_label.setToolTip("")
            self.save_label.unsetCursor()
        if errors:
            self.save_label.setText(f"⚠ Fix {len(errors)} setting{'s' if len(errors) > 1 else ''}")
            self.save_label.setToolTip("Show me")
            self.save_label.setCursor(Qt.PointingHandCursor)
            tint(self.save_label, BAD)
            self.save_timer.stop()
        elif save:
            self.save_label.setText("Saving…")
            tint(self.save_label, MUTED)
            self.save_timer.start()
        self._changed_seq = getattr(self, "_changed_seq", 0) + 1

    def village_file(self, profile: str | None) -> Path:
        """Where the account's village export is kept (``farmbot/townhall.py``)."""
        if profile:
            return self.profiles.village_path(profile)
        if getattr(self.config, "home", None) is None:
            return self.config_path.parent / townhall.VILLAGE_FILE  # (farm 1: beside its settings)
        return instances.resolve(self.config, townhall.VILLAGE_FILE)

    def army_file(self, profile: str | None) -> Path:
        """Where the bot keeps the account's army and army space: beside its
        village export (``farmbot/armydata.py``): as ``bot._army_file`` names it."""
        village = self.village_file(profile)
        name = village.name
        return village.with_name(name[:-len("village.json")] + "army.json" if name.endswith("village.json")
                                 else village.stem + ".army.json")

    def current_village(self) -> townhall.Village | None:
        """The export of the account these settings are for, if read."""
        profile = self.config.profiles.active or None
        if getattr(self, "_village_for", ()) != (profile,):
            self._village_for = (profile,)
            try:
                self._village = townhall.load(self.village_file(profile))
            except Exception:  # no farm folder yet
                log.debug("No village data to read yet", exc_info=True)
                self._village = None
        return self._village

    def _grey_done(self, village: townhall.Village | None) -> None:
        """Picks with nothing left to upgrade at this Town Hall (or
        Laboratory), as the bot last read the game's list: greyed out
        (``farmbot/upgradable.py``). All back once the level's gone up."""
        pickers = getattr(self, "pickers", {})
        if not pickers:
            return
        from farmbot.tasks.row_names import HOME_EQUIPMENT, PICKS

        try:
            path = upgradable.path_for(self.village_file(self.config.profiles.active or None))
        except Exception:  # no farm folder yet
            log.debug("No Build list survey to read yet", exc_info=True)
            path = None
        th, lab = upgradable.levels(village) if village else (0, 0)
        for key, which, why in (
                ("upgrade.only", "buildings", f"Nothing left to upgrade of it at Town Hall {th} for now "
                                              "(or every one is upgrading)"),
                ("upgrade.research_only", "research", f"Nothing left to research of it at Laboratory {lab} "
                                                      "for now (or it's being researched)")):
            if key in pickers:
                done = upgradable.done(path, village, which, PICKS[which])
                pickers[key].set_done(done, why)
                pickers[key].set_busy(_busy_notes(village, which, PICKS[which]))
                if which == "research":  # (maxed: nothing left at this Laboratory, of what's unlocked)
                    levels = upgradable.item_levels(village, "research", PICKS["research"])
                    shown = {n: (levels.get(n, 0), None) for n in PICKS["research"]} if village else {}
                    pickers[key].set_levels(shown, done & set(levels))
                    pickers[key].show_only(set(levels) if village else None)  # (no level: not unlocked)
        if "upgrade.heroes_only" in pickers:  # (in the same list as the buildings)
            picks, heroes = pickers["upgrade.heroes_only"], PICKS["home_heroes"]
            picks.set_done(upgradable.done(path, village, "buildings", heroes),
                           f"Nothing left to upgrade of it at Town Hall {th} for now (or every one is upgrading)")
            picks.set_busy(_busy_notes(village, "buildings", heroes))
            owned = {n for i, n in gamedata.HEROES.items() if village and i in village.levels}
            picks.show_only(owned or None)
        # (The builder base's list isn't read through: only what isn't there yet is left out.)
        there = {name for i, name in {**upgradable.BUILDER_JOBS, **gamedata.TROOPS}.items()
                 if village and i in village.bb_levels}
        for key in ("builder.upgrade_only", "builder.upgrade_research_only"):
            if key in pickers:
                pickers[key].show_only(there & set(pickers[key].known) or None)
        self._show_advice(village)
        if "upgrade.equipment_only" in pickers:  # (by the export's levels and each piece's last)
            levels = upgradable.item_levels(village, "equipment", PICKS["equipment"])
            maxed = upgradable.maxed_equipment(levels)
            picks = pickers["upgrade.equipment_only"]
            picks.set_done(maxed, "Maxed: at its last level, nothing left to upgrade")
            picks.set_levels({n: (lv, gamedata.equipment_max(n)) for n, lv in levels.items()}, maxed)
            picks.show_only(upgradable.owned_equipment(village, HOME_EQUIPMENT))  # (a hero not had: none of his)

    def _show_locked(self, form: dict[str, Any], values: dict[str, Any]) -> None:
        """Mark the settings this account's Town Hall hasn't unlocked yet
        (they're skipped while it plays)."""
        village = self.current_village()
        if hasattr(self, "town_hall_label"):
            self.town_hall_label.setText(townhall.describe(village))
        if hasattr(self, "builders_card"):
            self.builders_card.set_total(village.builders if village else 0)
        if hasattr(self, "builder_builders_card"):
            self.builder_builders_card.set_total(village.builder_base_builders if village else 0)
        self._show_upgrades()
        locked = townhall.locked(village)
        self._grey_locked(locked, village.town_hall if village else 0)
        pickers = getattr(self, "pickers", {})
        if pickers:
            try:
                up_path = upgradable.path_for(self.village_file(self.config.profiles.active or None))
                st = up_path.stat() if up_path.exists() else None
                up_stamp = (str(up_path), st.st_mtime_ns, st.st_size) if st else (str(up_path), None, None)
            except Exception:
                up_stamp = (None, None, None)
            done_key = (id(village), village is not None, getattr(village, "town_hall", 0),
                        len(getattr(village, "levels", ())), tuple(sorted(pickers)), hasattr(self, "advice_text"),
                        tuple(self.config.upgrade.research_only or ()), form.get("bot.language"), up_stamp)
            if getattr(self, "_grey_done_key", None) != done_key:
                self._grey_done_village = village
                self._grey_done_key = done_key
                self._grey_done(village)
        self._show_suggested()
        if not locked:
            return
        th = village.town_hall

        def warn(path: str, feature: str, then: str = "Skipped until then.") -> None:
            note = f"Town Hall {th}: {locked[feature]}. {then}"
            for card in [self.cards.get(path), *self.mirror_cards.get(path, [])]:
                if card is not None:
                    card.show_warning(note)

        # (the rest: greyed out, with a notice atop their tab: _grey_locked)
        if values.get("search.min_dark", 0) and "dark" in locked:
            warn("search.min_dark", "dark", "No base offers it yet: keep this at 0, or none will do.")
        if form.get("bot.mode") in ("builder", "auto") and "builder_base" in locked:
            warn("bot.mode", "builder_base", "It farms the home village until then.")

    # Per tab of the home village: feature -> the settings it greys out.
    LOCKED_PARTS = {
        "bases": {"dark": ("search.min_dark",)},
        "army": {"spells": ("attack.spells", "attack.unit_roles", "attack.spell_placement", "attack.spell_spot", "attack.quakes_per_spot",
                             "attack.quake_aim", "attack.funnel", "attack.push_lead", "attack.rage_ahead",
                             "attack.zap_air_defenses", "attack.lightning_target",
                             "attack.totem_reach"),
                      "heroes": ("attack.hero_abilities", "attack.hero_ability_delay", "attack.ability_health",
                                 "attack.ability_max_wait", "attack.hero_walk", "attack.walk_time",
                                 "attack.walk_invisibility_health", "attack.walk_fox",
                                 "attack.walk_spear_early", "attack.warden_mode", "attack.revive_heroes"),
                      "super_troops": ("attack.super_troops",),
                      "siege": ("attack.use_siege",)},
        "village": {"dark": ("bot.collect_dark", "storage.dark")},
        "upgrades": {"research": (), "heroes": (), "pets": (), "dark": (), "wall_elixir": ()},  # (rows; dark tags; walls' Pay with)
    }
    # The same, per tab of the builder base (once it's open).
    BUILDER_LOCKED_PARTS = {
        "attacking": {"builder_heroes": ("builder.use_hero", "builder.troop_delay", "builder.first_hero",
                                         "builder.switch_hero", "builder.switch_below", "builder.hero_ability",
                                         "builder.hero_ability_after")},
    }
    LOCKED_ROWS = {"research": "research", "heroes": "hero", "pets": "pets"}
    # Single choices: feature -> (setting, its choices greyed out, the one to pick instead).
    LOCKED_CHOICES = {"builder_base": (("bot.mode", ("builder", "auto"), None),
                                       ("bot.auto_first", ("builder",), None)),
                      "wall_elixir": (("walls.use", ("elixir", "both"), "gold"),)}
    SHARED_CARDS = {"bot.collect_dark"}  # one toggle on a card with others: only it greys out

    def _grey_locked(self, locked: dict[str, str], th: int) -> None:
        """Pages, tabs and settings this Town Hall hasn't unlocked: greyed
        out, with a notice on top saying why (all back once unlocked)."""
        if not locked and not getattr(self, "_was_locked", False):
            return
        self._was_locked = bool(locked)
        builder = self.pages.get("Builder base")
        if builder is not None:
            builder.show_lock(f"Not available at Town Hall {th}: {locked['builder_base']}. Everything here is "
                              "skipped until then, and it farms the home village instead."
                              if "builder_base" in locked else "")
        for name, tab in (("Home village", "clan"), ("Wars & raids", "wars"), ("Wars & raids", "raids")):
            page = self.pages.get(name)
            if page is not None and tab in page.tab_pages:
                page.tab_pages[tab].show_lock(
                    f"Not available at Town Hall {th}: {locked['clan']}. Everything here is skipped until then."
                    if "clan" in locked else "", whole=True)
        home = self.pages.get("Home village")
        if home is None:
            return
        for feature, settings in self.LOCKED_CHOICES.items():
            off = feature in locked
            for path, keys, instead in settings:
                if path not in self.bindings:
                    continue
                w = self.bindings[path].widgets[0]
                for key in keys:
                    w.items[key].setEnabled(not off)
                    w.items[key].setToolTip(f"Town Hall {th}: {locked[feature]}" if off else "")
                if off and instead and self.bindings[path].get() in keys:
                    self.bindings[path].set(instead)
                w.fader.refresh()
        dark = getattr(self, "stop_full_buttons", {}).get("dark")
        if dark is not None and "dark" in locked:
            dark.setEnabled(False)  # (the dependents may turn it back on: none do)
            dark.setToolTip(f"Town Hall {th}: {locked['dark']}")
        elif dark is not None:
            dark.setEnabled(True)
            dark.setToolTip("Stop once your dark elixir storage is full")
        plays = self.pages.get("How it plays")
        if plays is not None:
            plays.tab_pages["stop"].show_lock(
                f"Town Hall {th} hasn't unlocked these yet, so they're greyed out and skipped:\n"
                f"•  {townhall.NAMES['dark']}: {locked['dark']} (the Dark storage below)" if "dark" in locked else "")
        listing = getattr(self, "upgrade_list", None)
        folds: dict[MoreCard | None, list[bool]] = {}
        if listing is not None:  # (no dark elixir yet: its tags are faded, it isn't spent)
            listing.lock_resource("dark", "dark" in locked, f"Town Hall {th}: {locked.get('dark', '')}")
        self._grey_parts(self.pages.get("Builder base"), self.BUILDER_LOCKED_PARTS, locked, th)
        for tab, parts in self.LOCKED_PARTS.items():
            lines = []
            for feature, paths in parts.items():
                off = feature in locked
                if off:
                    lines.append(f"•  {townhall.NAMES[feature]}: {locked[feature]}")
                for path in paths:
                    if path in self.SHARED_CARDS:
                        if off and path in self.bindings:  # (the dependents turned it on just before, if they should)
                            self.bindings[path].enable(False)
                        continue
                    for card in [self.cards.get(path), *self.mirror_cards.get(path, [])]:
                        if card is not None:
                            card.setEnabled(not off)
                            folds.setdefault(_fold_of(card), []).append(off)
                row = self.LOCKED_ROWS.get(feature) if tab == "upgrades" else None
                if row and listing is not None and row in listing.rows:
                    listing.lock(row, off, f"Town Hall {th}: {locked[feature]}" if off else "")
            if tab in home.tab_pages:
                home.tab_pages[tab].show_lock(
                    f"Town Hall {th} hasn't unlocked these yet, so they're greyed out and skipped:\n"
                    + "\n".join(lines) if lines else "")
        _hide_locked_folds(folds)

    def _grey_parts(self, page, parts_by_tab: dict, locked: dict[str, str], th: int) -> None:
        """Settings of ``parts_by_tab`` greyed out while locked, with a notice atop their tab."""
        if page is None:
            return
        folds: dict[MoreCard | None, list[bool]] = {}
        for tab, parts in parts_by_tab.items():
            lines = []
            for feature, paths in parts.items():
                off = feature in locked
                if off:
                    lines.append(f"•  {townhall.NAMES[feature]}: {locked[feature]}")
                for path in paths:
                    for card in [self.cards.get(path), *self.mirror_cards.get(path, [])]:
                        if card is not None:
                            card.setEnabled(not off)
                            folds.setdefault(_fold_of(card), []).append(off)
            if tab in page.tab_pages:
                page.tab_pages[tab].show_lock(
                    f"Town Hall {th} hasn't unlocked these yet, so they're greyed out and skipped:\n"
                    + "\n".join(lines) if lines else "")
        _hide_locked_folds(folds)

    def _place_of(self, card: QWidget) -> tuple[str, str | None] | None:
        """The page (and tab) a card is on."""
        for key, page in self.pages.items():
            if isinstance(page, TabbedPage):
                for tab, body in page.tab_pages.items():
                    if body.isAncestorOf(card):
                        return key, tab
            elif page.isAncestorOf(card):
                return key, None
        return None

    def _show_error_places(self, errors: dict[str, str]) -> None:
        """A red badge on each page and tab with a mistake in it (on the side
        bar, and on the tab), so the setting can be found."""
        cards = [c for path in errors
                 for c in [self.cards.get(path), self.fold_cards.get(path), *self.mirror_cards.get(path, [])] if c]
        places = list(dict.fromkeys(p for p in map(self._place_of, cards) if p))
        self.first_error = cards[0] if cards else None
        for card in cards:  # a mistake folded under "More" is opened, so its red text shows
            if isinstance(card, FoldCard):
                card.setExpand(True)
            for fold in _folded_in(card):
                fold.setExpand(True)
        if places == self.error_places:
            return
        self.error_places = places
        for badge in self.error_badges:
            if not isValid(badge):
                continue
            tab_badge = badge.findChild(TabBadge)
            if tab_badge is not None:
                tab_badge.detach()
            badge.hide()
            badge.deleteLater()
        self.error_badges = []
        for page_key in dict.fromkeys(page for page, _ in places):
            item = self.navigationInterface.widget(self.pages[page_key].objectName())
            if item is not None:
                self.error_badges.append(InfoBadge.error("!", self.navigationInterface, item,
                                                         InfoBadgePosition.NAVIGATION_ITEM))
        for page_key, tab in places:
            page = self.pages[page_key]
            if tab is not None and tab in page.tabs.items:
                self.error_badges.append(TabBadge(page, page.tabs.items[tab]).badge)

    def go_to_setting(self, path: str) -> None:
        """Open the page and tab of the setting ``path`` (a link in the log),
        its fold opened, scrolled to it and outlined for a moment. A
        :func:`diag.page` link opens its page and tab."""
        if path.startswith(diag.PAGE_LINK):
            name, _, tab = path[len(diag.PAGE_LINK):].partition("/")
            if place_now(name)[0] in self._page_order:  # (built or not yet)
                self.show_page(name, tab or None)
            return
        if self._card_of(path) is None:  # (its page or tab not made yet: that one first)
            name, tab = skeleton.measured()["where"].get(path, (None, None))
            if name in self._page_order:
                self.show_page(name, tab)
                page = self.pages.get(name)
                body = page.tab_pages.get(tab) if isinstance(page, TabbedPage) and tab else page
                making = next((m for m in self._making if m.what is body), None)
                if making is not None:
                    prev = making.then
                    making.then = ((lambda p=path, prev=prev: (prev(), self.go_to_setting(p)))
                                   if prev is not None else (lambda p=path: self.go_to_setting(p)))
                    return
            if self._card_of(path) is None:
                self.build_all_pages()
        card = self._card_of(path)
        if card is None or not self.go_to_card(card):
            log.warning("No setting %s to open", path, extra=diag.FILE_ONLY)

    def go_to_card_at(self, page_name: str, tab: str | None, title_en: str) -> None:
        """Open ``page_name`` / ``tab`` and jump to the pathless card titled ``title_en``."""
        if page_name not in self._page_order:
            return
        self.show_page(page_name, tab or None)
        page = self.pages.get(page_name)
        body = page.tab_pages.get(tab) if isinstance(page, TabbedPage) and tab else page
        making = next((m for m in self._making if m.what is body), None)
        if making is not None:
            prev = making.then
            making.then = ((lambda p=page_name, t=tab, n=title_en, prev=prev: (prev(), self.go_to_card_at(p, t, n)))
                           if prev is not None else (lambda p=page_name, t=tab, n=title_en: self.go_to_card_at(p, t, n)))
            return
        if body is None:
            return
        wanted = {tr(title_en), title_en}
        card = next((c for c in body.findChildren(QWidget)
                     if isinstance(c, (Card, ListCard, FoldCard)) and not isinstance(c, MoreCard)
                     and card_title(c) in wanted), None)
        if card is not None:
            self.go_to_card(card)

    def settings_index(self) -> list[tuple[str, str, str, Any]]:
        """Every setting on the pages made so far (and unbuilt pages from
        skeletons.json), for the search box: (its title, its page and tab,
        its explanation in lower case, its card or StaticSetting)."""
        cache_key = (len(self.pages),
                     tuple((k, len(p.unbuilt)) for k, p in self.pages.items() if isinstance(p, TabbedPage)),
                     getattr(self, "_changed_seq", 0), i18n.current())
        if getattr(self, "_settings_index_key", None) == cache_key:
            cached = getattr(self, "_settings_index_cache", None)
            if cached is not None:
                return cached
        by_tab = skeleton.search_by_tab()
        out = []

        def emit_static(page_en: str, tab_key: str) -> None:
            for tab_label_en, title_en, help_en, tip_en, path in by_tab.get((page_en, tab_key), ()):
                place = tr(page_en) + (f" → {tr(tab_label_en)}" if tab_label_en else "")
                more = f"{tr(help_en) if help_en else ''} {tr(tip_en) if tip_en else ''}".lower()
                out.append((tr(title_en), place, more, skeleton.StaticSetting(page_en, tab_key, path, title_en)))

        for name in self._page_order:
            page = self.pages.get(name)
            if page is None:
                for page_en, tab_key in by_tab:
                    if page_en == name:
                        emit_static(page_en, tab_key)
                continue
            tabs = page.tab_pages.items() if isinstance(page, TabbedPage) else [("", page)]
            for key, body in tabs:
                if isinstance(page, TabbedPage) and key in page.unbuilt:
                    emit_static(name, key)
                    continue
                place = tr(name) + (f" → {page.tabs.items[key].text()}" if key else "").replace("&&", "&")
                for card in body.findChildren(QWidget):
                    if not isinstance(card, (Card, ListCard, FoldCard)) or isinstance(card, MoreCard):
                        continue
                    if card.isHidden() and getattr(card, "hidden_for", None) != {"switch"}:
                        continue  # (hidden until something's known, unlocked or running: no switch to go to)
                    if card in (self.fix_card, self.loot_row, self.army_row):
                        continue
                    title = card_title(card)
                    if title:
                        help_raw = getattr(card, "help_text", "") or ""
                        more = f"{tr(help_raw) if help_raw else ''} {card.toolTip()}".lower()
                        out.append((title, place, more, card))
        self._settings_index_key = cache_key
        self._settings_index_cache = out
        return out

    def make_next(self, then: Callable[[], None]) -> bool:
        """Make the next page or tab not opened yet, in pieces, and call
        ``then`` once it's there (False: they all are)."""
        if self._lazy:
            self._open_next(lambda: (self._page_frame(next(iter(self._lazy), "")), then()))
            return True
        tabs = [(p, k) for p, k in self._unbuilt_tabs() if id(p.tab_pages[k]) not in self._broken]
        if not tabs:
            return False
        making = self._making_tab(*tabs[0])
        prev = making.then
        if prev is None:
            making.then = then
        elif prev is not then:
            making.then = lambda prev=prev, then=then: (prev(), then())
        self._want(making)
        return True

    def _card_of(self, path: str) -> QWidget | None:
        """The card (or fold) the setting ``path`` is on."""
        return self.cards.get(path) or self.fold_cards.get(path)

    def _switch_hiding(self, card: QWidget) -> QWidget | None:
        """The card of the switch (or choice) that would show ``card``, if one hides it."""
        while card is not None and not isinstance(card, Page):
            for controller, things, when in self.shown:
                if any(self._thing(t) is card for t in things) and not self._holds(self.collect(), controller, when):
                    return self._card_of(controller if isinstance(controller, str) else controller[0])
            card = card.parentWidget()
        return None

    def _go_to_error(self) -> None:
        """Open the page and tab of the first setting with a mistake, scrolled to it."""
        card = self.first_error
        if card is None or not isValid(card):
            return
        place = self._place_of(card)
        if place is None:
            return
        page_key, tab = place
        self.show_page(page_key, tab)
        page = self.pages[page_key]
        body = page.tab_pages[tab] if tab is not None else page
        QTimer.singleShot(50, body, lambda: isValid(card) and isValid(body) and body.ensureWidgetVisible(card, 0, 80))

    def _autosave(self) -> bool:
        self.save_failed = False  # (the file couldn't be written: no mistake in a setting)
        try:
            apply_form(self.config, self.collect())
        except ValueError:
            self._changed(save=False)
            return False
        try:
            accounts.save_active(self.config, self.config_path)
        except OSError as exc:  # (a locked file, a full disk: said, the edits kept for the next save)
            log.warning("Couldn't save the settings: %s", exc)
            self.save_label.setText("Couldn't save")
            tint(self.save_label, BAD)
            self.save_failed = True
            return False
        if self.farm == 1:
            self._apply_web()
        self._show_learned()  # (for these settings)
        self.save_label.setText("✓ Saved")
        tint(self.save_label, MUTED)
        return True
