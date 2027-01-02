"""Shows the window in the language chosen (Settings -> App -> Appearance ->
Language): the text the window's code writes in English goes through
:func:`farmbot.i18n.tr` on its way to the screen.

Two ways in, so the window's code stays as it is: Qt's and qfluentwidgets'
text setters (``setText``, ``setToolTip``, ``addItem``...) are wrapped,
and every widget's text is looked at as it shows (text given to a
constructor never passes a setter). Nothing is wrapped in English.

The window never reads its own text back to decide what to do (a button's
English word is kept in its "english" property): what's shown may be
translated.
"""

from __future__ import annotations

import functools
import logging

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QDoubleSpinBox, QLabel, QLineEdit, QMenu,
                               QPlainTextEdit, QSpinBox, QTableWidget, QTextEdit, QWidget)

from farmbot import i18n
from farmbot.i18n import tr

log = logging.getLogger(__name__)

_installed: list[tuple[type, str, object]] = []  # (class, method, the original) to put back


def _wrap(cls: type, name: str, *at: int | str, after=None) -> None:
    """``cls.name`` translates its arguments at the positions (after self)
    or keywords ``at`` before going on, optionally running ``after(self)``."""
    original = cls.__dict__.get(name)
    if original is None or getattr(original, "_translates", False):
        return

    @functools.wraps(original)
    def translating(self, *args, **kwargs):
        call = original.__get__(self, type(self)) if hasattr(original, "__get__") else (lambda *a, **kw: original(self, *a, **kw))
        if name != "setPlaceholderText" and _skip(self):  # (a hint isn't the player's text)
            result = call(*args, **kwargs)
            if after is not None:
                after(self)
            return result
        args = list(args)
        for spot in at:
            if isinstance(spot, int) and spot < len(args) and isinstance(args[spot], str):
                args[spot] = tr(args[spot])
            elif isinstance(spot, int) and spot < len(args) and isinstance(args[spot], (list, tuple)):
                args[spot] = [tr(t) if isinstance(t, str) else t for t in args[spot]]
            elif isinstance(spot, str) and isinstance(kwargs.get(spot), str):
                kwargs[spot] = tr(kwargs[spot])
        result = call(*args, **kwargs)
        if after is not None:
            after(self)
        return result

    translating._translates = True
    setattr(cls, name, translating)
    _installed.append((cls, name, original))


_EDITABLE_COMBO: type | None | object = None
_COMBO_BASE: type | None | object = None
_FLUENT_MOD: object = None


def _fluent_types():
    global _EDITABLE_COMBO, _COMBO_BASE, _FLUENT_MOD
    if _FLUENT_MOD is None:
        try:
            import qfluentwidgets as fw
            from qfluentwidgets.components.widgets.combo_box import ComboBoxBase

            _FLUENT_MOD = fw
            _EDITABLE_COMBO = fw.EditableComboBox
            _COMBO_BASE = ComboBoxBase
        except ImportError:  # pragma: no cover
            _FLUENT_MOD = False
            _EDITABLE_COMBO = False
            _COMBO_BASE = False
    return _FLUENT_MOD or None, _EDITABLE_COMBO or None, _COMBO_BASE or None


def _skip(widget) -> bool:
    """A box the player types into: its items are theirs (names, models)."""
    _, editable_cls, _ = _fluent_types()
    return (editable_cls is not None and isinstance(widget, editable_cls)) or (
        isinstance(widget, QComboBox) and widget.isEditable()
    )


def _qt_setters() -> None:
    _wrap(QLabel, "setText", 0)
    _wrap(QAbstractButton, "setText", 0)
    _wrap(QAction, "setText", 0)
    _wrap(QAction, "setToolTip", 0)
    _wrap(QMenu, "setTitle", 0)
    _wrap(QWidget, "setToolTip", 0)
    _wrap(QWidget, "setWindowTitle", 0)
    _wrap(QLineEdit, "setPlaceholderText", 0)
    _wrap(QTextEdit, "setPlaceholderText", 0)
    _wrap(QPlainTextEdit, "setPlaceholderText", 0)
    _wrap(QSpinBox, "setSuffix", 0)
    _wrap(QSpinBox, "setPrefix", 0)
    _wrap(QDoubleSpinBox, "setSuffix", 0)
    _wrap(QDoubleSpinBox, "setPrefix", 0)
    _wrap(QComboBox, "addItem", 0)  # (text, data): the text only
    _wrap(QComboBox, "addItems", 0)
    _wrap(QComboBox, "setItemText", 1)
    _wrap(QTableWidget, "setHorizontalHeaderLabels", 0)


def _wrap_after(cls: type, name: str, fix) -> None:
    """Run ``fix(self)`` right after ``cls.name`` (reverted on uninstall)."""
    original = cls.__dict__.get(name)
    if original is None or getattr(original, "_translates", False):
        return

    @functools.wraps(original)
    def wrapped(self, *args, **kwargs):
        call = original.__get__(self, type(self)) if hasattr(original, "__get__") else (lambda *a, **kw: original(self, *a, **kw))
        result = call(*args, **kwargs)
        fix(self)
        return result

    wrapped._translates = True
    setattr(cls, name, wrapped)
    _installed.append((cls, name, original))


def _set_if_changed(current: str, setter) -> None:
    if current:
        translated = i18n.tr(current)
        if translated != current:
            setter(translated)


def _translate_switch(sw) -> None:
    _set_if_changed(sw.getOffText(), sw.setOffText)
    _set_if_changed(sw.getOnText(), sw.setOnText)
    _set_if_changed(sw.getText(), sw.setText)


def _translate_dialog(dlg) -> None:
    for attr in ("titleLabel", "contentLabel", "yesButton", "cancelButton"):
        child = getattr(dlg, attr, None)
        if child is not None and callable(getattr(child, "text", None)):
            _set_if_changed(child.text(), child.setText)


def _translate_menu_action(menu, action) -> None:
    if action is not None and callable(getattr(action, "text", None)):
        _set_if_changed(action.text(), action.setText)


def _translate_last_menu_action(menu) -> None:
    actions = menu.actions()
    if actions:
        _translate_menu_action(menu, actions[-1])


def _fluent_setters() -> None:
    import qfluentwidgets as fw
    from qfluentwidgets.components.widgets.combo_box import ComboBoxBase
    for cls in (fw.CommandButton, fw.NavigationPushButton, fw.NavigationTreeWidget, fw.NavigationItemHeader,
                fw.SplitPushButton, fw.SwitchButton, fw.BreadcrumbItem, fw.ToolTip):
        _wrap(cls, "setText", 0)
    for cls in (fw.SettingCard, fw.CardGroupWidget):
        _wrap(cls, "setTitle", 0)
        _wrap(cls, "setContent", 0)
    _wrap(fw.SettingCard, "__init__", 1, 2, "title", "content")
    _wrap(fw.SettingCardGroup, "__init__", 0, "title")
    _wrap(fw.InfoBar, "__init__", 1, 2, "title", "content")
    _wrap(fw.MessageBox, "__init__", 0, 1, "title", "content", after=_translate_dialog)
    _wrap_after(fw.MessageBoxBase, "__init__", _translate_dialog)
    _wrap_after(fw.SwitchButton, "__init__", _translate_switch)
    _wrap_after(fw.Action, "__init__", lambda act: act.setText(act.text()) if act.text() else None)
    _wrap(fw.RoundMenu, "__init__", 0, "title")
    _wrap(fw.RoundMenu, "setTitle", 0)
    _wrap_after(fw.RoundMenu, "addAction", _translate_last_menu_action)
    _wrap(fw.HeaderCardWidget, "setTitle", 0)
    _wrap(fw.NavigationAvatarWidget, "setName", 0)
    _wrap(fw.SwitchButton, "setOnText", 0)
    _wrap(fw.SwitchButton, "setOffText", 0)
    _wrap(fw.Pivot, "addItem", 1, "text")
    _wrap(fw.Pivot, "insertItem", 2, "text")
    _wrap(fw.Pivot, "setItemText", 1)
    _wrap(fw.NavigationInterface, "addItem", 2, "text", "tooltip")
    _wrap(fw.NavigationInterface, "insertItem", 3, "text")
    _wrap(fw.FluentWindow, "addSubInterface", 2, "text")
    _wrap(ComboBoxBase, "addItem", 0, "text")
    _wrap(ComboBoxBase, "addItems", 0)
    _wrap(ComboBoxBase, "setItemText", 1)
    for cls in (fw.ComboBox, fw.EditableComboBox):
        _wrap(cls, "setPlaceholderText", 0)


def _combo_arrow() -> None:
    """Fluent's drop-down paints its arrow at the right end in any
    direction; mirrored, its text sits at the right and the room for the
    arrow at the left, so the arrow went over the text's end. It goes to the
    left there."""
    import qfluentwidgets as fw
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter
    from PySide6.QtWidgets import QPushButton
    original = fw.ComboBox.__dict__.get("paintEvent")
    if original is None or getattr(original, "_mirrored", False):
        return

    @functools.wraps(original)
    def painting(self, event):
        if not self.isRightToLeft():
            return original(self, event)
        QPushButton.paintEvent(self, event)  # (as Fluent's own, the arrow at the other end)
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing)
        if self.isHover:
            painter.setOpacity(0.8)
        elif self.isPressed:
            painter.setOpacity(0.7)
        rect = QRectF(12, self.height() / 2 - 5 + self.arrowAni.y, 10, 10)
        if fw.isDarkTheme():
            fw.FluentIcon.ARROW_DOWN.render(painter, rect)
        else:
            fw.FluentIcon.ARROW_DOWN.render(painter, rect, fill="#646464")

    painting._mirrored = True
    fw.ComboBox.paintEvent = painting
    _installed.append((fw.ComboBox, "paintEvent", original))


def translate(widget: QWidget) -> None:
    """``widget``'s own text, as it is now, in the language in use."""
    _set_if_changed(widget.toolTip(), widget.setToolTip)
    _, _, combo_base = _fluent_types()
    if combo_base is not None and isinstance(widget, combo_base) and not _skip(widget):
        # Fluent's ComboBox subclasses QPushButton (QAbstractButton): translate its items first.
        for i, item in enumerate(list(getattr(widget, "items", []))):
            _set_if_changed(item.text, lambda text, idx=i: widget.setItemText(idx, text))
        if callable(getattr(widget, "text", None)):
            _set_if_changed(widget.text(), widget.setText)
    elif isinstance(widget, QLabel):
        _set_if_changed(widget.text(), widget.setText)
    elif isinstance(widget, QAbstractButton):
        _set_if_changed(widget.text(), widget.setText)
    elif isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)):
        _set_if_changed(widget.placeholderText(), widget.setPlaceholderText)
    elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
        _set_if_changed(widget.suffix(), widget.setSuffix)
        _set_if_changed(widget.prefix(), widget.setPrefix)
    elif isinstance(widget, QComboBox) and not _skip(widget):
        for i in range(widget.count()):
            _set_if_changed(widget.itemText(i), lambda text, idx=i: widget.setItemText(idx, text))
    else:
        _translate_fluent(widget)
    if widget.isWindow():
        _set_if_changed(widget.windowTitle(), widget.setWindowTitle)


def _translate_fluent(widget: QWidget) -> None:
    """qfluentwidgets' widgets that keep their text themselves."""
    fw, _, _ = _fluent_types()
    if fw is None:
        return
    if isinstance(widget, fw.SwitchButton):
        _translate_switch(widget)
    elif isinstance(widget, (fw.MessageBox, fw.MessageBoxBase)):
        _translate_dialog(widget)
    elif isinstance(widget, fw.SettingCard):
        _set_if_changed(widget.titleLabel.text(), widget.titleLabel.setText)
        _set_if_changed(widget.contentLabel.text(), widget.contentLabel.setText)
    elif isinstance(widget, fw.NavigationAvatarWidget):
        _set_if_changed(getattr(widget, "name", ""), widget.setName)
    elif isinstance(widget, (fw.NavigationPushButton, fw.NavigationItemHeader)):
        text = widget.text() if callable(getattr(widget, "text", None)) else ""
        _set_if_changed(text, widget.setText)


def onward(icon):
    """A Fluent icon that points along a line (Next's arrow, Back's, a
    folded row's chevron), mirrored when the window is (Arabic, Persian):
    Next points the way the window reads."""
    if QApplication.layoutDirection() != Qt.LayoutDirection.RightToLeft:
        return icon
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QIcon, QTransform
    from qfluentwidgets import FluentIconBase, Theme

    class Mirrored(FluentIconBase):
        def path(self, theme=Theme.AUTO) -> str:
            return icon.path(theme)

        def render(self, painter, rect, theme=Theme.AUTO, indexes=None, **attributes):  # (how buttons draw it)
            r = QRectF(rect)
            painter.save()
            painter.translate(2 * r.x() + r.width(), 0)
            painter.scale(-1, 1)
            icon.render(painter, rect, theme, indexes, **attributes)
            painter.restore()

        def icon(self, theme=Theme.AUTO, color=None) -> QIcon:
            return QIcon(icon.icon(theme, color).pixmap(64, 64).transformed(QTransform().scale(-1, 1)))

    return Mirrored()


def mirror(label: QLabel) -> None:
    """In a right-to-left window (Arabic, Persian) ``label`` starts at the
    right whatever its text: Qt lines a label up by its text's own
    direction, so a number, a dash or an English word went to the left
    under an Arabic heading on the right. One set to the right goes to the
    left; a centred one stays. (Its text is left as it is: the window reads
    some back.)"""
    align = label.alignment()
    if align & Qt.AlignmentFlag.AlignAbsolute:
        return  # (lined up already, or meant to be on that side whatever the direction)
    side = align & Qt.AlignmentFlag.AlignHorizontal_Mask
    if side == Qt.AlignmentFlag.AlignLeft:
        side = Qt.AlignmentFlag.AlignRight
    elif side == Qt.AlignmentFlag.AlignRight:
        side = Qt.AlignmentFlag.AlignLeft
    else:
        return
    label.setAlignment((align & Qt.AlignmentFlag.AlignVertical_Mask) | side | Qt.AlignmentFlag.AlignAbsolute)


class _OnShow(QObject):
    """Translates each widget as it shows (and, right to left, lines its labels up)."""

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if event.type() == QEvent.Show and isinstance(obj, QWidget):
            try:
                translate(obj)
                if isinstance(obj, QLabel) and QApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft:
                    mirror(obj)
            except Exception:  # never stop the window over its text
                log.debug("Couldn't translate a %s", type(obj).__name__, exc_info=True)
        return False


_filter: _OnShow | None = None


def system_language(folder=None) -> str:
    """The language Windows shows itself in, if COCFARM has it (English if
    not): its display languages in the order the player put them."""
    from PySide6.QtCore import QLocale

    try:
        tags = QLocale.system().uiLanguages()
    except Exception:  # never stop the window over it
        log.debug("Couldn't read Windows' languages", exc_info=True)
        tags = []
    found = i18n.match(tags, [code for code, _name, _own in i18n.available(folder)])
    log.info("Windows' languages: %s -> %s", ", ".join(tags) or "none", found)
    return found


def install(app: QApplication, code: str, folder=None) -> str:
    """Show the window in ``code``'s language from now on (English when it
    has no file, or ``code`` is English). Returns the language in use."""
    global _filter
    used = i18n.use(code or i18n.ENGLISH, folder)
    # Arabic and Persian read right to left: the whole window is mirrored.
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.right_to_left(used)
                           else Qt.LayoutDirection.LeftToRight)
    if used == i18n.ENGLISH:
        uninstall(app, reset_i18n=False)
        return used
    _qt_setters()
    _fluent_setters()
    _combo_arrow()
    if _filter is None:
        _filter = _OnShow(app)
        app.installEventFilter(_filter)
    log.info("Window language: %s", used)
    return used


def uninstall(app: QApplication | None = None, *, reset_i18n: bool = True) -> None:
    """Back to English: the setters as Qt made them, no filter."""
    global _filter
    while _installed:
        cls, name, original = _installed.pop()
        setattr(cls, name, original)
    if _filter is not None:
        app = app or QApplication.instance()
        if app is not None:
            app.removeEventFilter(_filter)
            app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)  # (Arabic and Persian mirrored it)
        _filter = None
    if reset_i18n:
        i18n.use(i18n.ENGLISH)
