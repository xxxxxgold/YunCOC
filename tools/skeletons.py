"""Measures the window's tabs for their previews (farmbot/skeleton.py).

    python tools/skeletons.py            # writes farmbot/assets/skeletons.json
    python tools/skeletons.py --check    # only says if it's out of date

Run it after adding, moving or removing a setting. The window opens off
screen, in a folder of its own that's thrown away after.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def measure(window) -> dict:
    """Every tab's cards as laid out in ``window`` (all its pages made)."""
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QLabel

    from farmbot import gui

    def conditions(card) -> list:
        """What has to be set for ``card`` to show: a setting's path (or several: any), and its value."""
        return [[list(c) if isinstance(c, tuple) else c, list(when) if isinstance(when, tuple) else when]
                for c, things, when in window.shown if any(window._thing(t) is card for t in things)]

    def text_width(label) -> int:
        if label is None or not label.text().strip():
            return 0
        return round(min(label.fontMetrics().horizontalAdvance(label.text()) / 20, 28)) * 20  # (roughly: fonts differ)

    def row(card) -> dict:
        header = card.card if isinstance(card, gui.FoldCard) else card
        title, text = getattr(header, "titleLabel", None), getattr(header, "contentLabel", None)
        if title is None or not hasattr(header, "iconLabel"):
            return {"kind": "box", "h": max(round(card.height() / 10) * 10, 40), "title": 0, "text": 0, "control": [0, 0]}
        controls = QRect()
        for w in getattr(card, "controls", []):
            if not w.isHidden() and not (isinstance(w, QLabel) and w.wordWrap()):
                controls = controls.united(w.geometry())
        # (taller where its controls are: Deploy from's four sides)
        return {"kind": "card", "h": max(gui.CARD_HEIGHT, round((controls.height() + 24) / 5) * 5), "title": text_width(title), "text": min(text_width(text), 560),
                "control": [round(controls.width() / 10) * 10, round(controls.height() / 5) * 5]}

    tabs, where, search = {}, {}, []
    all_cards = {**window.cards, **window.fold_cards}
    card_to_path = {id(card): path for path, card in all_cards.items()}

    def record_search(page_en: str, tab_key: str, tab_label_en: str, body) -> None:
        missing_card = getattr(body, "missing_card", None)
        for card in body.findChildren(gui.QWidget):
            if not isinstance(card, (gui.Card, gui.ListCard, gui.FoldCard)) or isinstance(card, gui.MoreCard):
                continue
            if card.isHidden() and getattr(card, "hidden_for", None) != {"switch"}:
                continue
            if card in (window.fix_card, window.loot_row, window.army_row, missing_card):
                continue
            title = gui.card_title(card)
            if not title:
                continue
            help_text = str(getattr(card, "help_text", "") or "")
            tip = str(card.toolTip() or "")
            search.append([page_en, tab_key, tab_label_en, title, help_text, tip, card_to_path.get(id(card), "")])

    for name, page in window.pages.items():
        if not isinstance(page, gui.TabbedPage):
            for path, card in all_cards.items():
                if path not in where and page.isAncestorOf(card):
                    where[path] = [name, None]
            if name == "Reward links":
                record_search(name, "", "", page)
            continue
        for key, body in page.tab_pages.items():
            groups = []
            for i in range(body._head, body.layout_.count()):
                group = body.layout_.itemAt(i).widget()
                if not isinstance(group, gui.SettingCardGroup):
                    continue
                rows = []
                for card in group.findChildren(gui.QWidget):
                    if card.parentWidget() is not group or not isinstance(card, (gui.SettingCard, gui.ExpandSettingCard,
                                                                                 gui.SimpleCardWidget)):
                        continue
                    needs = conditions(card)
                    if getattr(card, "hidden_for", set()) - {"switch"} or card.isHidden() and not needs:
                        continue  # (shown only once something's known or unlocked)
                    rows.append({**row(card), **({"if": needs} if needs else {})})
                groups.append({"title": text_width(group.titleLabel), "rows": rows})
            tabs[body.objectName()] = groups
            for path, card in all_cards.items():
                if body.isAncestorOf(card):
                    where[path] = [name, key]
            record_search(name, key, page.tabs.items[key].text().replace("&&", "&"), body)
    return {"tabs": tabs, "where": dict(sorted(where.items())), "search": search}


def outline(found: dict) -> dict:
    """What must match: each tab's cards in order, and when each shows (not their sizes, which differ by PC)."""
    return {"where": found["where"],
            "tabs": {name: [[(r["kind"], json.dumps(r.get("if", []))) for r in g["rows"]] for g in groups]
                     for name, groups in found["tabs"].items()},
            "search": found.get("search", [])}


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    sys.path.insert(0, str(ROOT))
    file = ROOT / "farmbot" / "assets" / "skeletons.json"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.chdir(folder)
        from farmbot import claims, i18n, instances, onboarding
        from farmbot.config import Config, save_config

        i18n.use(i18n.ENGLISH)

        instances.emulators, instances.choices = (lambda: []), (lambda cfg=None: [])
        onboarding.start_if_new = lambda path: False
        claims.FOLDER = Path(folder) / "claims"
        config = Config()
        config.bot.check_updates = False
        save_config(config, Path(folder) / "farmbot.toml")
        from farmbot import gui

        app = gui.create_app()
        gui.FarmbotWindow.scan_emulators = lambda self, *a, **k: None
        window = gui.FarmbotWindow(str(Path(folder) / "farmbot.toml"))
        window.resize(1160, 780)
        window.show()
        window.build_all_pages()
        for name, page in window.pages.items():  # (laid out as each is shown)
            for key in page.tab_pages if isinstance(page, gui.TabbedPage) else [None]:
                window.show_page(name, key)
                app.processEvents()
        found = measure(window)
        os.chdir(ROOT)
    current = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"tabs": {}, "where": {}}
    same = outline(json.loads(json.dumps(found))) == outline(current)
    if "--check" in sys.argv:
        print("Up to date" if same else "Out of date: run tools/skeletons.py")
    else:
        file.write_text(json.dumps(found, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"{file}: {len(found['tabs'])} tabs, {file.stat().st_size:,} bytes")
    sys.stdout.flush()
    os._exit(0 if same or "--check" not in sys.argv else 1)


if __name__ == "__main__":
    main()
