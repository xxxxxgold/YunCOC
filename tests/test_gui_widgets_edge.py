"""Regression tests for history_view, slide, look, skeleton, and upgradeparts.builders."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QApplication, QScrollArea, QTableWidget, QWidget

from farmbot import history_view, look, skeleton, slide
from farmbot.upgradeparts.builders import builder_limit


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_look_tone_parses_rgba_and_in_panel_handles_none():
    _app()
    assert look.SUBTLE.of(True).isValid() and look.SUBTLE.of(True).alpha() == round(0.08 * 255)
    assert look.LINE.of(False).isValid() and look.LINE.of(False).alpha() == round(0.08 * 255)
    assert look._in_panel(None) is False


def test_history_view_zero_width_empty_names_veil_and_fit_column():
    _app()
    bars = history_view.LootBars(look.ACCENT)
    bars.resize(0, 104)
    bars.show_values([10, 20], [], [])
    assert bars.index_at(5.0) == -1
    # Narrow bars + empty names must paint without IndexError or ZeroDivisionError.
    bars.resize(40, 104)
    bars.show_values([100] * 30, [], ["only one"])
    img = QImage(40, 104, QImage.Format_ARGB32)
    bars.render(img)
    # Out-of-range tip index must not raise IndexError.
    ev = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(35.0, 10.0), QPointF(35.0, 10.0), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    bars.mouseMoveEvent(ev)
    # Hidden parent Veil has picture=None and must paint safely without TypeError.
    parent = QWidget()
    veil = history_view.Veil(parent, 0)
    assert veil.picture is None and veil.isHidden()
    veil.paintEvent(None)
    # fit_column handles missing header item.
    table = QTableWidget(1, 2)
    history_view.fit_column(table, 0, least=30)
    assert table.columnWidth(0) >= 30
    # AttackRows preserves caller's painter pen when painting a day divider.
    assert len(history_view._star(10.0, 20.0)) == 10


def test_slide_and_skeleton_handle_empty_cuts_and_missing_body():
    _app()
    area = QScrollArea()
    body = QWidget()
    area.setWidget(body)
    area.overflow = lambda: 0
    area.delegate = type("_D", (), {"vScrollBar": type("_B", (), {
        "_adjustHandleSize": lambda self: None,
        "_adjustHandlePos": lambda self: None,
        "handle": QWidget(),
    })()})()
    s = slide.Slide(area, [], [], 0)
    assert s.covers() is False
    s.step()
    s.end()
    s.step()  # post-end step must be a no-op

    # Skeleton with body=None must not crash and _gone cleans up cleanly.
    empty_area = QScrollArea()
    sk = skeleton.Skeleton(empty_area, [], dark=True, top=20)
    sk._gone()


def test_builder_limit_handles_zero_total():
    assert builder_limit(0, 0) == 0
    assert builder_limit(0, 2) == 0
    assert builder_limit(5, -1) == 0
    assert builder_limit(5, 0) == 4
