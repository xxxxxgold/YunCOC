"""Bug report screenshots: names blocked out, and only the last week's shown."""

import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from farmbot import imagefile, redact
from farmbot.geometry import Rect
from farmbot.vision import TemplateLibrary

FIXTURES = Path(__file__).parent / "fixtures"
TEMPLATES = Path(__file__).parent.parent / "templates"


def screen(name: str) -> np.ndarray:
    if not (FIXTURES / name).is_file():  # (screenshots aren't published: they show players' names)
        pytest.skip(f"screenshot {name} not available")
    return imagefile.read(str(FIXTURES / name))


def blocked(image: np.ndarray, x: int, y: int) -> bool:
    return bool((image[y, x] == redact.FILL).all())


def test_the_name_corner_is_always_blocked_and_scales_with_the_screen():
    for name in ("battle_live.webp", "home_war_button.png", "war_result.png"):  # attack, village, a result
        done = redact.block(screen(name), TemplateLibrary(TEMPLATES))
        assert blocked(done.image, 150, 60) and blocked(done.image, 280, 110) and not blocked(done.image, 600, 500)
    small = np.full((672, 860, 3), 200, np.uint8)
    done = redact.block(small)
    assert blocked(done.image, 205, 80) and not blocked(done.image, 215, 90)  # (290 x 116 at 920 high)


def test_the_original_is_not_changed():
    image = screen("battle_live.webp")
    before = image.copy()
    redact.block(image, TemplateLibrary(TEMPLATES))
    assert (image == before).all()


def test_open_clan_chat_is_blocked():
    done = redact.block(screen("clan_chat.webp"), TemplateLibrary(TEMPLATES))
    assert done.chat and blocked(done.image, 300, 500) and blocked(done.image, 30, 800)
    assert not blocked(done.image, 900, 600)
    assert "clan chat" in done.summary()
    assert not redact.block(screen("battle_live.webp"), TemplateLibrary(TEMPLATES)).chat


windows_ocr = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own OCR")


def _blocked_share(image: np.ndarray, rows: slice, cols: slice) -> float:
    return float((image[rows, cols] == redact.FILL).all(axis=2).mean())


@windows_ocr
def test_a_war_maps_names_are_blocked_and_not_the_rest_of_it():
    image = screen("war_enemy_map.png")
    done = redact.block(image, TemplateLibrary(TEMPLATES))
    assert done.war and blocked(done.image, 400, 55) and blocked(done.image, 760, 55)  # both clans' names
    assert _blocked_share(done.image, slice(220, 236), slice(495, 595)) == 1  # "17. mylovevn" over its base
    assert _blocked_share(done.image, slice(260, 300), slice(520, 570)) == 0  # its base still shows
    assert _blocked_share(done.image, slice(148, 900), slice(130, 1035)) < 0.15  # (not the whole map)
    assert (done.image[880, 1090] == image[880, 1090]).all()  # the War Details button is still there
    assert "war names" in [what for what, _ in done.areas] and "war map" not in [what for what, _ in done.areas]
    assert not redact.block(screen("home_war_button.png"), TemplateLibrary(TEMPLATES)).war


@windows_ocr
def test_names_of_every_colour_on_a_war_map_are_blocked():
    """White on light sand, the picked base's red one, the panel's yellow one
    and the one faint behind the panel's edge."""
    for name, places in (
            ("war_preparation.png", [(250, 360, 405), (733, 845, 870)]),  # "1. chris", "7. dd"
            ("war_home_map.png", [(533, 330, 425)]),  # "5. GS ♥ AFTAL"
            ("war_panel_1star.png", [(330, 690, 790), (655, 520, 650)]),  # red "15. Bác Ba Phi", yellow in the panel
            ("war_panel_2stars.png", [(642, 740, 830)])):  # "16. Lăng Lă hp", behind the panel
        done = redact.block(screen(name), TemplateLibrary(TEMPLATES))
        for y, x0, x1 in places:
            assert _blocked_share(done.image, slice(y - 2, y + 3), slice(x0, x1)) > 0.8, (name, y)


def test_a_war_maps_names_are_blurred_when_its_text_cant_be_read(monkeypatch):
    monkeypatch.setattr(redact, "read_lines", lambda image, zoom: None)
    image = screen("war_enemy_map.png")
    done = redact.block(image, TemplateLibrary(TEMPLATES))
    assert done.war and "war map" in [what for what, _ in done.areas]
    names = (slice(220, 236), slice(495, 595))
    assert np.abs(done.image[names].astype(int) - image[names].astype(int)).mean() > 10
    assert "the war's clan and player names" in done.summary()


def test_the_clan_castle_is_blocked_when_there_is_a_picture_of_it(tmp_path):
    village = screen("home_war_button.png")
    castle = village[100:180, 520:620]  # the Clan Castle under its clan's name
    (tmp_path / "buildings" / "clan_castle").mkdir(parents=True)
    imagefile.write(str(tmp_path / "buildings" / "clan_castle" / "level_9.png"), castle)
    done = redact.block(village, TemplateLibrary(tmp_path))
    assert done.castle and blocked(done.image, 570, 140) and blocked(done.image, 570, 185)
    assert "Clan Castle wasn't found" not in done.summary() and "the Clan Castle" in done.summary()


def test_without_a_picture_the_clan_castle_is_said_not_found(tmp_path):
    done = redact.block(screen("home_war_button.png"), TemplateLibrary(tmp_path))  # (not the castle you marked)
    assert not done.castle and "Clan Castle wasn't found" in done.summary()


def test_boxes_marked_by_hand_are_blocked():
    image = np.full((920, 1177, 3), 200, np.uint8)
    done = redact.block(image, extra=[Rect(500, 400, 50, 40)])
    assert blocked(done.image, 520, 420) and not blocked(done.image, 560, 420)
    assert "1 area you added" in done.summary()


def test_only_the_last_weeks_error_screens_are_listed_newest_first(tmp_path):
    for name in ("20261112-031838.png", "20261106-120000.png", "20261104-235959.png", "20261110-080000.png",
                 "notes.png", "20261112-031838.jpg"):
        (tmp_path / name).write_bytes(b"")
    now = datetime(2026, 11, 12, 9, 0)
    assert [p.name for p in redact.recent(tmp_path, now)] == [
        "20261112-031838.png", "20261110-080000.png", "20261106-120000.png"]
    assert redact.recent(tmp_path / "missing", now) == []
    assert redact.taken_at(tmp_path / "20261112-031838.png") == datetime(2026, 11, 12, 3, 18, 38)


def test_your_own_clan_castle_marked_once_is_found_after(tmp_path):
    village = screen("home_war_button.png")
    (tmp_path / redact.OWN_CASTLE).mkdir(parents=True)  # your own, with its badge and clan name
    imagefile.write(str(tmp_path / redact.OWN_CASTLE / "mine.png"), village[95:205, 500:640])
    done = redact.block(village, TemplateLibrary(tmp_path))
    assert done.castle and blocked(done.image, 570, 140) and blocked(done.image, 505, 185)
    assert not blocked(done.image, 800, 500)


def test_a_smaller_screen_still_finds_chat_and_a_war_map():
    import cv2

    for name, said in (("clan_chat.webp", "chat"), ("war_enemy_map.png", "war")):
        small = cv2.resize(screen(name), (860, 672), interpolation=cv2.INTER_AREA)
        assert getattr(redact.block(small, TemplateLibrary(TEMPLATES)), said), name


def test_redact_editor_clears_drag_on_mid_drag_delete_undo_and_escape():
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent
    from PySide6.QtWidgets import QApplication

    from farmbot.guiparts.canvas import RedactEditor

    app = QApplication.instance() or QApplication([])  # noqa: F841
    editor = RedactEditor()
    editor.resize(300, 200)
    image = np.full((200, 300, 3), 180, np.uint8)
    editor.set_image(image, [("by hand", Rect(20, 20, 60, 50))])

    def mouse(kind, x, y, button=Qt.LeftButton):
        pt = QPointF(x, y)
        return QMouseEvent(kind, pt, pt, button, button, Qt.NoModifier)

    # Start dragging the box, then delete it mid-drag before move/release arrives.
    c = editor.shown(editor.areas[0][1]).center()
    editor.mousePressEvent(mouse(QEvent.MouseButtonPress, c.x(), c.y()))
    assert editor._drag is not None and editor.selected == 0
    editor.remove_selected()
    assert editor._drag is None and editor.areas == []
    editor.mouseMoveEvent(mouse(QEvent.MouseMove, c.x() + 30, c.y() + 25))
    editor.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, c.x() + 30, c.y() + 25))
    assert editor._drag is None

    # Undo restores the box; start dragging again, hit Escape mid-drag, then move/release.
    editor.undo()
    assert len(editor.areas) == 1
    c = editor.shown(editor.areas[0][1]).center()
    editor.mousePressEvent(mouse(QEvent.MouseButtonPress, c.x(), c.y()))
    assert editor._drag is not None and editor.selected == 0
    editor.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    assert editor._drag is None and editor.selected is None
    editor.mouseMoveEvent(mouse(QEvent.MouseMove, c.x() + 40, c.y() + 30))
    editor.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, c.x() + 40, c.y() + 30))
    assert editor._drag is None

    # Stale drag with out-of-range selected index must not crash on move/release.
    editor.selected = 99
    editor._drag = ("move", editor._to_image(c), Rect(20, 20, 60, 50), False)
    editor.mouseMoveEvent(mouse(QEvent.MouseMove, c.x() + 20, c.y() + 15))
    assert editor._drag is None
    editor._drag = ("move", editor._to_image(c), Rect(20, 20, 60, 50), False)
    editor.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, c.x() + 20, c.y() + 15))
    assert editor._drag is None
    editor.close()


def test_redact_read_text_and_cover_handle_empty_and_tiny_regions():
    assert redact.read_text(np.zeros((0, 0, 3), np.uint8), 1.5) is None
    img = np.full((60, 80, 3), 180, np.uint8)
    assert redact.read_text(img, 0) is None
    out = redact.cover(img.copy(), [("war map", Rect(0, 0, 5, 5))])
    assert out.shape == img.shape


def test_prepared_snapshot_reuses_templates_and_scales(tmp_path):
    import cv2

    tpl = np.random.default_rng(7).integers(0, 255, (32, 32, 3), np.uint8)
    (tmp_path / "buttons").mkdir()
    imagefile.write(tmp_path / "buttons" / "close_chat.png", tpl)
    prep = redact.prepare(TemplateLibrary(tmp_path))
    assert isinstance(prep, redact.Prepared)
    assert len(redact._pictures(prep, redact.CHAT_CLOSE)) == 1
    scaled_a = redact._scaled_template(tpl, 0.8)
    scaled_b = redact._scaled_template(tpl, 0.8)
    assert scaled_a is scaled_b
    canvas = np.full((672, 860, 3), 120, np.uint8)
    canvas[200:232, 240:272] = tpl
    done = redact.block(canvas, prep)
    assert done.chat and blocked(done.image, 100, 300)
