"""Right-side panel: shows/edits lyrics for the selected track."""

from __future__ import annotations

from PySide6.QtCore import QSize, QTimer, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QTextBlockFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QStyle,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import colorscheme

PLACEHOLDER = "No lyrics available. Click \u201cFind Lyrics\u201d to search, or Edit to paste manually."

_SHIFT_DIGITS = ")!@#$%^&*("
_PUNCT_KEYS = {
    Qt.Key_Space: (" ", " "),
    Qt.Key_Period: (".", ">"),
    Qt.Key_Comma: (",", "<"),
    Qt.Key_Minus: ("-", "_"),
    Qt.Key_Equal: ("=", "+"),
    Qt.Key_Slash: ("/", "?"),
    Qt.Key_Backslash: ("\\", "|"),
    Qt.Key_Semicolon: (";", ":"),
    Qt.Key_Apostrophe: ("'", '"'),
    Qt.Key_BracketLeft: ("[", "{"),
    Qt.Key_BracketRight: ("]", "}"),
    Qt.Key_QuoteLeft: ("`", "~"),
}


def _ime_composing() -> bool:
    """True when an input method is actively composing text, in which case
    the platform delivers the committed text separately."""
    ime = QGuiApplication.inputMethod()
    return ime is not None and ime.isVisible()


def _key_text(key, modifiers) -> str:
    """Resolve a printable character from a key code when the platform
    delivers key events with an empty ``text()`` (e.g. some Wayland
    sessions). Returns "" for keys that are not plain characters."""
    shift = bool(modifiers & Qt.ShiftModifier)
    if Qt.Key_A <= key <= Qt.Key_Z:
        if shift:
            return chr(key - Qt.Key_A + ord("A"))
        return chr(key - Qt.Key_A + ord("a"))
    if Qt.Key_0 <= key <= Qt.Key_9:
        digit = key - Qt.Key_0
        if shift:
            return _SHIFT_DIGITS[digit]
        return chr(digit + ord("0"))
    pair = _PUNCT_KEYS.get(key)
    if pair is not None:
        return pair[1] if shift else pair[0]
    return ""


def _theme_icon(names: list[str], standard=None) -> QIcon:
    for name in names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return icon
    if standard is not None:
        return QApplication.style().standardIcon(standard)
    return QIcon()


def _make_pencil_icon(color: QColor) -> QIcon:
    icon = QIcon()
    for size in (16, 22, 24, 32, 48):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(color, max(1, round(size / 7)))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(size * 0.2, size * 0.8, size * 0.5, size * 0.5)
        painter.drawLine(size * 0.5, size * 0.5, size * 0.8, size * 0.2)
        painter.end()
        icon.addPixmap(pm)
    return icon


class _LyricsTextEdit(QTextEdit):
    """Text edit that lets Escape exit edit mode and shows a wrapping
    ghost message instead of Qt's single-line placeholder text."""

    escape_pressed = Signal()

    _LINE_SPACING_PERCENT = 125
    _READONLY_DIM = 0.4

    def __init__(self, parent=None, theme: colorscheme.SchemeColors | None = None):
        super().__init__(parent)
        self._theme = None
        self.document().setDocumentMargin(12)
        self.ghost = QLabel(self)
        self.ghost.setWordWrap(True)
        self.ghost.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.ghost.hide()
        self._apply_text_style()
        if theme is not None:
            self.apply_theme(theme)
        else:
            self.ghost.setStyleSheet(
                "color:#757575; background:transparent; border:none;"
            )

    def apply_theme(self, theme: colorscheme.SchemeColors) -> None:
        """(Re)apply the active scheme's colors (live scheme switch)."""
        if theme is None or theme == self._theme:
            return
        self._theme = theme
        self.setPalette(colorscheme.widget_palette(theme))
        self._apply_text_style()
        ghost_color = colorscheme.dim(theme.text, theme.base, 0.5)
        self.ghost.setStyleSheet(
            f"color:{ghost_color.name()}; background:transparent; border:none;"
        )

    def _apply_text_style(self) -> None:
        """Set the editor stylesheet, dimming the text while read-only."""
        theme = self._theme
        if theme is not None:
            text = theme.text
            base = theme.base
            border = theme.alternate_base
        else:
            pal = self.palette()
            text = pal.color(QPalette.ColorRole.Text)
            base = pal.color(QPalette.ColorRole.Base)
            border = pal.color(QPalette.ColorRole.AlternateBase)
        color = (
            text
            if not self.isReadOnly()
            else colorscheme.dim(text, base, self._READONLY_DIM)
        )
        self.setStyleSheet(
            f"QTextEdit {{ background: {base.name()}; color: {color.name()};"
            f" border: 1px solid {border.name()}; border-radius: 4px; }}"
        )

    def setReadOnly(self, read_only: bool) -> None:
        super().setReadOnly(read_only)
        self._apply_text_style()

    def _apply_line_spacing(self) -> None:
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        fmt = QTextBlockFormat()
        fmt.setLineHeight(
            self._LINE_SPACING_PERCENT,
            QTextBlockFormat.LineHeightTypes.ProportionalHeight.value,
        )
        cursor.setBlockFormat(fmt)

    def setPlainText(self, text: str) -> None:
        super().setPlainText(text)
        self._apply_line_spacing()

    def clear(self) -> None:
        super().clear()
        self._apply_line_spacing()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.escape_pressed.emit()
            event.accept()
            return
        if not event.text() and not self.isReadOnly() and not _ime_composing():
            text = _key_text(event.key(), event.modifiers())
            if text and not (
                event.modifiers()
                & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
            ):
                self.insertPlainText(text)
                event.accept()
                return
        super().keyPressEvent(event)
        # Accept every key so unhandled events never propagate up and get
        # re-forwarded to this editor by the app-level event filter (which
        # would otherwise recurse forever while edit mode is active).
        event.accept()

    def set_ghost_text(self, text: str) -> None:
        if text:
            self.ghost.setText(text)
            self.ghost.show()
        else:
            self.ghost.hide()
        self._position_ghost()

    def _position_ghost(self) -> None:
        if not self.ghost.isVisible():
            return
        margin = self.document().documentMargin()
        viewport = self.viewport().geometry()
        x = viewport.x() + margin
        y = viewport.y() + margin
        self.ghost.setGeometry(
            x, y, viewport.width() - 2 * margin, viewport.height() - margin
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_ghost()


class _ElidedLabel(QLabel):
    """QLabel that cuts long text off with an ellipsis instead of wrapping."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._full_text = text
        self.setWordWrap(False)

    def setText(self, text: str) -> None:
        self._full_text = text
        self._apply()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        elided = self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, self.contentsRect().width()
        )
        super().setText(elided)


class LyricsPanel(QWidget):
    save_requested = Signal(str)
    editing_changed = Signal(bool)

    def __init__(self, parent=None, theme: colorscheme.SchemeColors | None = None):
        super().__init__(parent)
        self.track = None
        self._editing = False

        self.title_label = _ElidedLabel("No track selected")
        self.title_label.setObjectName("lyricsTitle")
        self.title_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.title_label.setContentsMargins(0, 0, 8, 0)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.hide()

        self.text = _LyricsTextEdit(theme=theme)
        self.text.setReadOnly(True)
        self.text.setMinimumWidth(280)

        self.edit_btn = QPushButton()
        self.revert_btn = QPushButton()
        self.save_btn = QPushButton()
        self.save_btn.setEnabled(False)

        edit_icon = _theme_icon(["document-edit", "accessories-text-editor"], None)
        if edit_icon.isNull():
            edit_icon = _make_pencil_icon(QColor("#1565c0"))
        self._edit_icon = edit_icon
        self.edit_btn.setIcon(edit_icon)
        self.edit_btn.setToolTip("Edit lyrics")
        self.revert_btn.setIcon(
            _theme_icon(["edit-undo", "document-revert"], QStyle.SP_BrowserReload)
        )
        self.revert_btn.setToolTip("Revert edits")
        self.save_btn.setIcon(
            _theme_icon(["document-save"], QStyle.SP_DialogSaveButton)
        )
        self.save_btn.setToolTip("Save lyrics to the file")
        for button in (self.edit_btn, self.revert_btn, self.save_btn):
            button.setIconSize(QSize(20, 20))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(0)
        layout.addWidget(self.title_label)
        layout.addWidget(self.status_label)
        layout.addWidget(self.text, stretch=1)

        self.edit_btn.clicked.connect(self.toggle_edit)
        self.revert_btn.clicked.connect(self._revert)
        self.save_btn.clicked.connect(self._save)
        self.text.escape_pressed.connect(self.exit_edit)
        self.text.textChanged.connect(self._update_ghost)

    def apply_theme(self, colors: colorscheme.SchemeColors) -> None:
        """(Re)apply the active scheme's colors to the lyrics editor."""
        self.text.apply_theme(colors)

    @property
    def is_editing(self) -> bool:
        return self._editing

    def _set_edit_button_state(self, editing: bool) -> None:
        if editing:
            self.edit_btn.setIcon(
                _theme_icon(
                    ["dialog-ok-apply", "emblem-check"],
                    QStyle.SP_DialogApplyButton,
                )
            )
            self.edit_btn.setToolTip("Finish editing")
        else:
            self.edit_btn.setIcon(self._edit_icon)
            self.edit_btn.setToolTip("Edit lyrics")

    def set_track(self, track) -> None:
        if track is self.track and self._editing:
            self._update_header(track)
            return
        was_editing = self._editing
        self.track = track
        self._editing = False
        self.text.setReadOnly(True)
        self._set_edit_button_state(False)
        self.revert_btn.setEnabled(False)
        if was_editing:
            self.editing_changed.emit(False)
        if track is None:
            self.title_label.setText("No track selected")
            self.text.clear()
            self.status_label.hide()
            self.save_btn.setEnabled(False)
            self._update_ghost()
            return
        self._update_header(track)
        lyrics = track.found_lyrics or track.existing_lyrics
        if lyrics:
            self.text.setPlainText(lyrics)
        else:
            self.text.clear()
        self.save_btn.setEnabled(bool(lyrics.strip()) if lyrics else False)
        self._update_ghost()

    def _update_header(self, track) -> None:
        if track is None:
            self.title_label.setText("No track selected")
            self.status_label.hide()
            return
        self.title_label.setText(track.display_name)
        if track.error:
            self.status_label.setText(track.error)
            self.status_label.setStyleSheet(
                "color:#c62828; background:#fdecea; border-radius:3px; padding:4px;"
            )
            self.status_label.show()
        else:
            self.status_label.hide()

    def _update_ghost(self) -> None:
        if (
            self.track is not None
            and not self._editing
            and not self.text.toPlainText()
        ):
            self.text.set_ghost_text(PLACEHOLDER)
        else:
            self.text.set_ghost_text("")

    def toggle_edit(self) -> None:
        if self._editing:
            self.exit_edit()
        else:
            self.enter_edit()

    def enter_edit(self) -> None:
        if self.track is None or self._editing:
            return
        self._editing = True
        self.text.setReadOnly(False)
        self.text.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextEditorInteraction
        )
        self._set_edit_button_state(True)
        self.revert_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        top = self.window()
        if top is not None:
            top.activateWindow()
        self.text.setFocus(Qt.OtherFocusReason)
        QTimer.singleShot(0, self.text.setFocus)
        self._update_ghost()
        self.editing_changed.emit(True)

    def exit_edit(self) -> None:
        if not self._editing:
            return
        self._editing = False
        self.text.setReadOnly(True)
        self._set_edit_button_state(False)
        self.revert_btn.setEnabled(False)
        has_lyrics = bool(
            self.track and (self.track.found_lyrics or self.track.existing_lyrics)
        )
        self.save_btn.setEnabled(has_lyrics)
        self._update_ghost()
        self.editing_changed.emit(False)

    def _revert(self) -> None:
        if self.track is None:
            return
        lyrics = self.track.found_lyrics or self.track.existing_lyrics
        self.text.setPlainText(lyrics or "")
        self.exit_edit()

    def _save(self) -> None:
        lyrics = self.text.toPlainText()
        if lyrics.strip():
            self.save_requested.emit(lyrics)
